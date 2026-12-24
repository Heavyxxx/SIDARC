from datetime import date, time
from unittest.mock import patch

from django.conf import settings
from django.contrib.auth.models import Permission
from django.test import TestCase, override_settings
from django.urls import reverse

from cuentas.models import Alumno, Docente, IntentoAcceso, PersonalEscolar, Usuario
from institucion.models import Bitacora, Modalidad, ParametroAcademico, Turno, UnidadAcademica
from institucion.servicios import PARAMETROS
from oferta.models import (Asignatura, Grupo, Licenciatura, OfertaAcademica, Periodo, PlanEstudios)
from tramites.models import Aviso, Documento, MovimientoEscolar, SolicitudDocumento
from trayectoria.models import InscripcionAsignatura, InscripcionPeriodo

CLAVE = "Clave-de-Prueba-91"


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"], FECHA_SIMULADA=date(2026, 10, 7))
class Base(TestCase):
    @classmethod
    def setUpTestData(cls):
        for clave, (nombre, valor, minimo, maximo, pc, origen) in PARAMETROS.items():
            ParametroAcademico.objects.create(clave=clave, nombre=nombre, valor=valor, minimo=minimo,
                                              maximo=maximo, por_confirmar=pc, origen=origen)
        modalidad = Modalidad.objects.create(clave="PH", nombre="Híbrida")
        lic = Licenciatura.objects.create(clave="X", nombre="Carrera X", area="A")
        plan = PlanEstudios.objects.create(licenciatura=lic, anio=2023, semestres=8, creditos_totales=80)
        materia = Asignatura.objects.create(plan=plan, clave="X1", nombre="Materia X", creditos=8, semestre=1)
        cls.periodo = Periodo.objects.create(clave="2026-2", inicio=date(2026, 8, 31), fin_clases=date(2026, 12, 19),
                                             actual=True)
        cls.lados = {}
        for n in ("uno", "dos"):
            unidad = UnidadAcademica.objects.create(clave=n, nombre=f"Unidad {n}", estado="E")
            turno = Turno.objects.create(unidad=unidad, nombre="M", hora_inicio=time(7), hora_fin=time(11))
            oferta = OfertaAcademica.objects.create(plan=plan, unidad=unidad, modalidad=modalidad, turno=turno)
            d = cls.usuario(f"docente-{n}@example.com", "docente", f"Docente{n}")
            docente = Docente.objects.create(usuario=d, numero=f"D-{n}")
            docente.unidades.add(unidad)
            grupo = Grupo.objects.create(clave=f"GRUPO-{n}", periodo=cls.periodo, asignatura=materia, oferta=oferta,
                                         docente=docente)
            a = cls.usuario(f"alumno-{n}@example.com", "alumno", f"Alumno{n}")
            alumno = Alumno.objects.create(usuario=a, matricula=f"MAT-{n}", curp=f"FALSA-{n}", telefono="0",
                                           oferta=oferta, modalidad=modalidad, ingreso=cls.periodo)
            MovimientoEscolar.objects.create(alumno=alumno, periodo=cls.periodo, tipo="cambio_grupo",
                                             motivo="m", solicitado=date(2026, 10, 1))
            e = cls.usuario(f"escolar-{n}@example.com", "escolar", f"Escolar{n}")
            PersonalEscolar.objects.create(usuario=e).unidades.add(unidad)
            Aviso.objects.create(autor=e, titulo=f"AVISO-{n}", cuerpo="c", publicado=date(2026, 10, 1), unidad=unidad)
            cls.lados[n] = {"alumno": a, "docente": d, "escolar": e, "grupo": grupo}

    @staticmethod
    def usuario(correo, rol, nombre):
        return Usuario.objects.create_user(correo, CLAVE, rol=rol, first_name=nombre, last_name="Prueba")

    def entrar(self, correo, clave=CLAVE):
        return self.client.post(reverse("cuentas:entrar"), {"correo": correo, "password": clave})


class AccesoTests(Base):
    def test_cada_rol_llega_a_su_entorno(self):
        for rol in ("alumno", "docente", "escolar"):
            with self.subTest(rol=rol):
                self.assertRedirects(self.entrar(f"{rol}-uno@example.com"), f"/{rol}/")
                self.client.post(reverse("cuentas:salir"))

    def test_next_no_cambia_el_destino(self):
        r = self.client.post("/entrar/?next=https://malo.example", {"correo": "alumno-uno@example.com",
                                                                     "password": CLAVE})
        self.assertRedirects(r, "/alumno/")

    def test_error_no_revela_si_el_usuario_existe(self):
        existe = self.entrar("alumno-uno@example.com", "mala")
        no_existe = self.entrar("nadie@example.com", "mala")
        for r in (existe, no_existe):
            self.assertContains(r, "Correo o contraseña incorrectos.")
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_limite_de_intentos(self):
        for _ in range(settings.INTENTOS_MAXIMOS):
            self.entrar("alumno-uno@example.com", "mala")
        self.assertContains(self.entrar("alumno-uno@example.com"), "Demasiados intentos")
        self.assertNotIn("_auth_user_id", self.client.session)
        self.assertEqual(IntentoAcceso.objects.count(), 1)

    def test_cerrar_sesion(self):
        self.entrar("alumno-uno@example.com")
        self.assertEqual(self.client.get("/salir/").status_code, 405)
        self.assertRedirects(self.client.post("/salir/"), "/entrar/")
        self.assertRedirects(self.client.get("/alumno/"), "/entrar/?next=/alumno/")

    def test_acceso_exige_csrf(self):
        from django.test import Client
        r = Client(enforce_csrf_checks=True).post("/entrar/", {"correo": "a@example.com", "password": "x"})
        self.assertEqual(r.status_code, 403)

    def test_sesion_expira_por_inactividad(self):
        self.assertTrue(settings.SESSION_SAVE_EVERY_REQUEST)
        self.assertLessEqual(settings.SESSION_COOKIE_AGE, 3600)


class EntradaRapidaTests(Base):
    def test_apagada_no_existe(self):
        with self.settings(ACCESO_DEMO=False):
            self.assertEqual(self.client.post("/entrar/demo/", {"rol": "alumno"}).status_code, 404)
            self.assertNotContains(self.client.get("/entrar/"), "Entrada rápida")

    def test_encendida_solo_entra_a_cuentas_demo(self):
        with self.settings(ACCESO_DEMO=True):
            self.assertContains(self.client.get("/entrar/"), "Entrada rápida")
            # no hay cuentas @example.com "alumno@" en estos datos de prueba
            self.assertEqual(self.client.post("/entrar/demo/", {"rol": "alumno"}).status_code, 404)
            usuario = self.lados["uno"]["alumno"]
            usuario.email = "alumno@example.com"
            usuario.save()
            self.assertEqual(self.client.get("/entrar/demo/").status_code, 405)
            self.assertRedirects(self.client.post("/entrar/demo/", {"rol": "alumno"}), "/alumno/")


class PermisosTests(Base):
    RUTAS = {
        "alumno": [f"/alumno/{r}" for r in ("", "horario/", "calificaciones/", "kardex/", "plan/", "perfil/")],
        "docente": [f"/docente/{r}" for r in ("", "grupos/", "horario/", "avisos/")],
        "escolar": ["/escolar/", "/escolar/correcciones/", "/escolar/parametros/"],
    }

    def test_sin_sesion_manda_al_login(self):
        for rutas in self.RUTAS.values():
            for ruta in rutas:
                self.assertRedirects(self.client.get(ruta), f"/entrar/?next={ruta}")

    def test_ningun_rol_entra_a_otro(self):
        for rol in self.RUTAS:
            self.client.force_login(self.lados["uno"][rol])
            for otro, rutas in self.RUTAS.items():
                if otro != rol:
                    for ruta in rutas:
                        with self.subTest(rol=rol, ruta=ruta):
                            self.assertEqual(self.client.get(ruta).status_code, 403)
                            self.assertEqual(self.client.post(ruta).status_code, 403)

    def test_cada_quien_ve_solo_lo_suyo(self):
        casos = {
            "alumno": (["MAT-uno", "AVISO-uno"], ["MAT-dos", "AVISO-dos", "Alumnodos"]),
            "docente": (["D-uno", "AVISO-uno", "GRUPO-uno"], ["D-dos", "AVISO-dos", "GRUPO-dos"]),
            "escolar": (["Unidad uno", "MAT-uno"], ["Unidad dos", "MAT-dos", "GRUPO-dos"]),
        }
        for rol, (si, no) in casos.items():
            self.client.force_login(self.lados["uno"][rol])
            # Cambiar parámetros en la URL no debe cambiar lo que se ve.
            r = self.client.get(f"/{rol}/?alumno=2&unidad=2&id=2")
            for texto in si:
                self.assertContains(r, texto)
            for texto in no:
                self.assertNotContains(r, texto)

    def test_parametros_requiere_permiso(self):
        usuario = self.lados["uno"]["escolar"]
        self.client.force_login(usuario)
        self.assertEqual(self.client.get("/escolar/parametros/").status_code, 403)
        usuario.user_permissions.add(Permission.objects.get(codename="editar_parametros"))
        self.assertEqual(self.client.get("/escolar/parametros/").status_code, 200)

    def test_parametros_valida_y_deja_bitacora(self):
        usuario = self.lados["uno"]["escolar"]
        usuario.user_permissions.add(Permission.objects.get(codename="editar_parametros"))
        self.client.force_login(usuario)
        datos = {p.clave: str(p.valor) for p in ParametroAcademico.objects.all()}
        for malo in ("abc", "NaN", "-3"):
            self.assertContains(self.client.post("/escolar/parametros/", {**datos, "minima_aprobatoria": malo}),
                                "No se guardó nada")
        self.assertContains(self.client.post("/escolar/parametros/", {**datos, "peso_modulo_1": "60"}), "deben sumar 100")
        self.assertEqual(Bitacora.objects.count(), 0)
        r = self.client.post("/escolar/parametros/", {**datos, "minima_aprobatoria": "7"})
        self.assertRedirects(r, "/escolar/parametros/")
        self.assertEqual(Bitacora.objects.get().valor_nuevo, "7.00")


class EntradaAnimadaTests(Base):
    CABECERA = {"X-Requested-With": "sidarc-entrada"}

    def pedir(self, correo, clave):
        return self.client.post("/entrar/", {"correo": correo, "password": clave}, headers=self.CABECERA)

    def test_datos_correctos_devuelven_destino_y_abren_sesion(self):
        r = self.pedir("docente-uno@example.com", CLAVE)
        self.assertEqual(r.json(), {"destino": "/docente/", "nombre": "Docenteuno", "rol": "docente"})
        self.assertIn("_auth_user_id", self.client.session)

    def test_datos_incorrectos_no_abren_sesion(self):
        r = self.pedir("docente-uno@example.com", "mala")
        self.assertEqual(r.json(), {"error": "Correo o contraseña incorrectos."})
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_el_bloqueo_tambien_aplica(self):
        for _ in range(settings.INTENTOS_MAXIMOS):
            self.pedir("docente-uno@example.com", "mala")
        self.assertIn("Demasiados intentos", self.pedir("docente-uno@example.com", CLAVE).json()["error"])
        self.assertNotIn("_auth_user_id", self.client.session)


class ReinicioTests(Base):
    def test_al_reiniciar_el_servidor_se_vuelve_al_acceso(self):
        with self.settings(SESION_TERMINA_AL_REINICIAR=True):
            self.entrar("alumno-uno@example.com")
            self.assertEqual(self.client.get("/alumno/").status_code, 200)
            with patch("cuentas.sesiones.ARRANQUE", "otro-arranque"):
                self.assertRedirects(self.client.get("/"), "/entrar/")
                self.assertNotIn("_auth_user_id", self.client.session)

    def test_los_archivos_llevan_version(self):
        self.assertRegex(self.client.get("/entrar/").content.decode(), r"js/login\.js\?v=\d+")


class DocumentosTests(Base):
    def setUp(self):
        for lado in self.lados.values():
            inscripcion = InscripcionPeriodo.objects.create(alumno=lado["alumno"].alumno, periodo=self.periodo,
                                                            semestre=1)
            InscripcionAsignatura.objects.create(inscripcion=inscripcion, grupo=lado["grupo"])

    def entrar(self, correo, clave=CLAVE):
        self.client.logout()
        return super().entrar(correo, clave)

    def test_descarga_pdf_marcado_como_simulacion(self):
        self.entrar("alumno-uno@example.com")
        r = self.client.post("/alumno/documentos/descargar/", {"documento": "estudios"})
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertTrue(r.content.startswith(b"%PDF"))
        self.assertIn(b"SIMULACION SIN VALIDEZ OFICIAL", r.content)

    def test_solo_alumnos_y_solo_por_post(self):
        self.entrar("docente-uno@example.com")
        self.assertEqual(self.client.post("/alumno/documentos/descargar/", {"documento": "estudios"}).status_code, 403)
        self.entrar("alumno-uno@example.com")
        self.assertEqual(self.client.get("/alumno/documentos/descargar/").status_code, 405)
        self.assertEqual(self.client.post("/alumno/documentos/descargar/", {"documento": "otro"}).status_code, 404)

    def test_solicitud_y_resolucion_solo_en_la_unidad_propia(self):
        self.entrar("alumno-dos@example.com")
        datos = {"tipo": "credencial", "motivo": "La perdí"}
        self.client.post("/alumno/documentos/", datos)
        self.assertContains(self.client.post("/alumno/documentos/", datos), "Ya tienes una solicitud")
        solicitud = SolicitudDocumento.objects.get()
        self.entrar("escolar-uno@example.com")
        r = self.client.post("/escolar/solicitudes/", {"id": solicitud.pk, "decision": "lista"})
        self.assertEqual(r.status_code, 404)
        self.entrar("escolar-dos@example.com")
        self.client.post("/escolar/solicitudes/", {"id": solicitud.pk, "decision": "lista"})
        solicitud.refresh_from_db()
        self.assertEqual(solicitud.estado, "lista")
        self.assertTrue(Bitacora.objects.filter(accion="resolvió").exists())


class CarpetaTests(DocumentosTests):
    # reutiliza la preparación sin repetir las pruebas de la clase base
    test_descarga_pdf_marcado_como_simulacion = test_solo_alumnos_y_solo_por_post = None
    test_solicitud_y_resolucion_solo_en_la_unidad_propia = None

    def test_queda_guardado_y_nadie_mas_lo_descarga(self):
        self.entrar("alumno-uno@example.com")
        original = self.client.post("/alumno/documentos/descargar/", {"documento": "estudios"}).content
        doc = Documento.objects.get()
        self.assertEqual(self.client.get(f"/alumno/documentos/{doc.pk}/").content, original)
        self.assertContains(self.client.get("/alumno/documentos/"), doc.folio)
        self.entrar("alumno-dos@example.com")
        self.assertEqual(self.client.get(f"/alumno/documentos/{doc.pk}/").status_code, 404)

    def test_servicio_social_respeta_la_regla(self):
        self.entrar("alumno-uno@example.com")
        datos = {"documento": "ss_presentacion"}
        self.assertEqual(self.client.post("/alumno/documentos/descargar/", datos).status_code, 404)
        r = self.client.post("/alumno/documentos/", {"tipo": "ss_termino", "motivo": "x"})
        self.assertContains(r, "Elige el documento")
        ParametroAcademico.objects.filter(clave="ss_creditos_minimos").update(valor=0)
        ParametroAcademico.objects.filter(clave="ss_semestre_minimo").update(valor=1)
        self.assertEqual(self.client.post("/alumno/documentos/descargar/", datos).status_code, 200)
