"""Los apartados nuevos: abren, respetan permisos y sus acciones quedan registradas."""
from datetime import date

from django.contrib.auth.models import Permission
from django.test import override_settings
from django.urls import reverse

from cuentas.models import Alumno, DatosEmergencia
from institucion.models import Bitacora
from oferta.models import EventoCalendario
from tramites.models import Aviso, MovimientoEscolar
from trayectoria.models import Calificacion, InscripcionAsignatura, InscripcionPeriodo

from .test_acceso import Base

DOCENTE = ["seguimiento", "actas", "correcciones", "calendario", "perfil"]
ESCOLAR = ["alumnos", "docentes", "grupos", "movimientos", "calendario", "avisos", "reportes", "bitacora", "convocatorias"]


class ApartadosTests(Base):
    def como(self, rol, lado="uno"):
        self.client.force_login(self.lados[lado][rol])

    def test_cada_rol_abre_solo_los_suyos(self):
        rutas = {"docente": [f"docente:{n}" for n in DOCENTE], "escolar": [f"escolar:{n}" for n in ESCOLAR]}
        for rol in ("alumno", "docente", "escolar"):
            self.como(rol)
            for dueno, nombres in rutas.items():
                for nombre in nombres:
                    with self.subTest(rol=rol, ruta=nombre):
                        esperado = 200 if rol == dueno else 403
                        self.assertEqual(self.client.get(reverse(nombre)).status_code, esperado)

    def test_listas_y_expediente_solo_de_sus_unidades(self):
        self.como("escolar")
        for ruta, propio, ajeno in (("alumnos", "MAT-uno", "MAT-dos"), ("docentes", "D-uno", "D-dos"),
                                    ("grupos", "GRUPO-uno", "GRUPO-dos"), ("movimientos", "MAT-uno", "MAT-dos")):
            r = self.client.get(reverse(f"escolar:{ruta}"))
            self.assertContains(r, propio)
            self.assertNotContains(r, ajeno)
        ajeno = Alumno.objects.get(matricula="MAT-dos")
        self.assertEqual(self.client.get(reverse("escolar:alumno", args=[ajeno.pk])).status_code, 404)

    def test_datos_medicos_solo_con_permiso(self):
        a = Alumno.objects.get(matricula="MAT-uno")
        DatosEmergencia.objects.create(alumno=a, tipo_sangre="O+", alergias="ALERGIA-X", contacto="C", telefono="0")
        self.como("escolar")
        url = reverse("escolar:alumno", args=[a.pk])
        self.assertNotContains(self.client.get(url), "ALERGIA-X")
        self.lados["uno"]["escolar"].user_permissions.add(Permission.objects.get(codename="ver_datos_medicos"))
        self.assertContains(self.client.get(url), "ALERGIA-X")

    def test_cupo_no_baja_de_los_inscritos_y_queda_en_bitacora(self):
        g = self.lados["uno"]["grupo"]
        self.como("escolar")
        self.client.post(reverse("escolar:grupos"), {"id": g.pk, "cupo": "0"})
        g.refresh_from_db()
        self.assertEqual(g.cupo, 30)
        self.client.post(reverse("escolar:grupos"), {"id": g.pk, "cupo": "25"})
        g.refresh_from_db()
        self.assertEqual(g.cupo, 25)
        self.assertEqual(Bitacora.objects.get().unidad, g.oferta.unidad)
        otro = self.lados["dos"]["grupo"]
        self.assertEqual(self.client.post(reverse("escolar:grupos"), {"id": otro.pk, "cupo": "5"}).status_code, 404)

    def test_aprobar_baja_cambia_estatus_y_no_alcanza_otra_unidad(self):
        m = MovimientoEscolar.objects.get(alumno__matricula="MAT-uno")
        m.tipo = "baja_temporal"
        m.save()
        ajeno = MovimientoEscolar.objects.get(alumno__matricula="MAT-dos")
        self.como("escolar")
        url = reverse("escolar:movimientos")
        self.assertEqual(self.client.post(url, {"id": ajeno.pk, "decision": "aprobado"}).status_code, 404)
        self.client.post(url, {"id": m.pk, "decision": "aprobado"})
        self.assertEqual(Alumno.objects.get(matricula="MAT-uno").estatus, "baja_temporal")
        self.assertTrue(Bitacora.objects.filter(accion="resolvió").exists())

    def test_aviso_y_fecha_llegan_al_alumno_de_la_unidad(self):
        self.como("escolar")
        unidad = self.lados["uno"]["grupo"].oferta.unidad
        self.client.post(reverse("escolar:avisos"), {"rol": "alumno", "unidad": "todas", "titulo": "NUEVO-AVISO",
                                                      "cuerpo": "x"})
        self.client.post(reverse("escolar:calendario"), {"titulo": "NUEVA-FECHA", "inicio": "2026-10-08",
                                                          "unidad": unidad.pk})
        self.assertEqual(Aviso.objects.filter(titulo="NUEVO-AVISO").count(), 1)
        self.assertEqual(EventoCalendario.objects.get().fin, date(2026, 10, 8))
        self.como("alumno")
        r = self.client.get(reverse("alumno:inicio"))
        self.assertContains(r, "NUEVO-AVISO")
        self.assertContains(r, "NUEVA-FECHA")
        self.como("alumno", "dos")
        r = self.client.get(reverse("alumno:inicio"))
        self.assertNotContains(r, "NUEVO-AVISO")
        self.assertNotContains(r, "NUEVA-FECHA")

    def test_fecha_general_requiere_permiso(self):
        self.como("escolar")
        self.client.post(reverse("escolar:calendario"), {"titulo": "F", "inicio": "2026-10-08", "unidad": "todas"})
        self.assertFalse(EventoCalendario.objects.exists())

    def test_acta_pdf_solo_cerrada_y_propia(self):
        g = self.lados["uno"]["grupo"]
        self.como("docente")
        url = reverse("docente:acta_pdf", args=[g.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        g.acta = "cerrada"
        g.save()
        r = self.client.get(url)
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertIn(b"SIMULACION SIN VALIDEZ OFICIAL", r.content)
        self.como("docente", "dos")
        self.assertEqual(self.client.get(url).status_code, 404)

    @override_settings(ACCESO_DEMO=True)
    def test_reiniciar_acta_en_demo(self):
        g = self.lados["uno"]["grupo"]
        ins = InscripcionPeriodo.objects.create(alumno=Alumno.objects.get(matricula="MAT-uno"), periodo=g.periodo,
                                                semestre=1)
        ia = InscripcionAsignatura.objects.create(inscripcion=ins, grupo=g)
        Calificacion.objects.create(inscripcion=ia, final=8, acreditada=True, estado="cerrada")
        g.acta = "cerrada"
        g.save()
        url = reverse("docente:reiniciar", args=[g.pk])
        self.como("docente", "dos")
        self.assertEqual(self.client.post(url).status_code, 404)
        self.como("docente")
        self.assertEqual(self.client.get(url).status_code, 405)
        with override_settings(ACCESO_DEMO=False):
            self.client.post(url)
        self.assertTrue(Calificacion.objects.exists())
        self.client.post(url)
        g.refresh_from_db()
        self.assertEqual(g.acta, "abierta")
        self.assertFalse(Calificacion.objects.exists())
        self.assertTrue(Bitacora.objects.filter(accion="reinicio (demo)").exists())
