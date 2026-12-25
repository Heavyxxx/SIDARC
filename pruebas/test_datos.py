from datetime import date
from decimal import Decimal

from django.core.management import call_command
from django.test import TestCase, override_settings

from cuentas.models import Alumno, Docente, Usuario
from institucion.verificacion import verificar
from oferta.models import Asignatura
from trayectoria import servicios


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"], FECHA_SIMULADA=date(2026, 12, 16))
class SembradoTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("sembrar_datos", verbosity=0, stdout=open(__import__("os").devnull, "w"))

    def test_volumen_y_coherencia(self):
        self.assertEqual(Alumno.objects.count(), 600)
        self.assertEqual(Docente.objects.count(), 44)
        self.assertEqual(verificar(), [])

    def test_todas_las_pantallas_demo_abren(self):
        for rol, rutas in {
            "alumno": ["horario", "calificaciones", "kardex", "plan", "perfil"],
            "docente": ["grupos", "horario", "avisos"],
            "escolar": ["correcciones", "parametros"],
        }.items():
            usuario = Usuario.objects.get(email=f"{rol}@example.com")
            self.client.force_login(usuario)
            for ruta in rutas:
                with self.subTest(ruta=ruta):
                    self.assertEqual(self.client.get(f"/{rol}/{ruta}/").status_code, 200)
            if rol == "docente":
                grupo = usuario.docente.grupos.filter(periodo__actual=True).first()
                for sufijo in ("", "asistencia/", "calificaciones/", "cerrar/", "lista.csv"):
                    self.assertEqual(self.client.get(f"/docente/grupos/{grupo.pk}/{sufijo}").status_code, 200)

    def test_cada_modalidad_evalua_a_su_manera(self):
        from trayectoria.models import Rubro
        def formas(clave):
            filas = {}
            for r in Rubro.objects.filter(grupo__oferta__modalidad__clave=clave):
                filas.setdefault(r.grupo_id, []).append(r.nombre)
            return {tuple(v) for v in filas.values()}
        self.assertEqual(formas("DIST"), {("Módulo 1", "Módulo 2", "Módulo 3")})
        self.assertGreater(len(formas("PH")), 1)

    def test_la_demo_cierra_el_recorrido(self):
        alumno = Usuario.objects.get(email="alumno@example.com").alumno
        docente = Usuario.objects.get(email="docente@example.com").docente
        self.client.force_login(alumno.usuario)
        self.client.post("/alumno/inscripciones/", {"accion": "reinscribir", "confirmo": "1"})
        self.assertTrue(docente.grupos.filter(inscritos__inscripcion__alumno=alumno,
                                              periodo__clave="2027-1").exists())
        self.assertEqual(verificar(), [])

    def test_plan_real(self):
        materias = Asignatura.objects.filter(plan__licenciatura__clave="LCDN")
        self.assertEqual(materias.count(), 52)  # 46 obligatorias y 6 electivas a elegir 3
        self.assertEqual(sum(m.creditos for m in materias.filter(electiva=False)) + 24, 412)

    def test_promedio_coincide_con_el_calculo_manual(self):
        alumno = Usuario.objects.get(email="alumno@example.com").alumno
        finales = [c.final for c in servicios.historial(alumno)]
        esperado = (sum(finales) / len(finales)).quantize(Decimal("0.01"))
        self.assertEqual(servicios.resumen(alumno)["promedio"], esperado)

    def test_las_tres_pantallas_demo_tienen_contenido(self):
        for rol in ("alumno", "docente", "escolar"):
            self.client.force_login(Usuario.objects.get(email=f"{rol}@example.com"))
            r = self.client.get(f"/{rol}/")
            self.assertEqual(r.status_code, 200)
            if rol != "escolar":
                self.assertTrue(r.context["clases_hoy"])
        self.assertTrue(self.client.get("/escolar/").context["total_movimientos"])
