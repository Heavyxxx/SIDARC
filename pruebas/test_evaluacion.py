from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError

from institucion.models import Bitacora, ParametroAcademico
from oferta.models import SesionHorario
from trayectoria import evaluacion, servicios
from trayectoria.models import Asistencia, Calificacion, CorreccionCalificacion, InscripcionAsignatura, InscripcionPeriodo

from .test_acceso import Base


class ConGrupo(Base):
    def setUp(self):
        lado = self.lados["uno"]
        self.grupo, self.docente, self.escolar = lado["grupo"], lado["docente"], lado["escolar"]
        self.alumno = lado["alumno"].alumno
        periodo = InscripcionPeriodo.objects.create(alumno=self.alumno, periodo=self.periodo, semestre=1)
        self.inscripcion = InscripcionAsignatura.objects.create(inscripcion=periodo, grupo=self.grupo)
        evaluacion.crear_rubros(self.grupo)
        SesionHorario.objects.create(grupo=self.grupo, dia=2, hora_inicio="07:00", hora_fin="09:00")
        self.ruta = f"/docente/grupos/{self.grupo.pk}/"

    def campo(self, n=0):
        return f"n_{self.inscripcion.pk}_{self.grupo.rubros.all()[n].pk}"


class ReglasTests(ConGrupo):
    def test_por_defecto_el_docente_solo_pone_la_final(self):
        self.assertEqual([(r.nombre, r.peso) for r in self.grupo.rubros.all()], [("Calificación final", 100)])

    def test_desglose_respeta_30_de_problema_prototipico(self):
        evaluacion.cambiar_captura(self.grupo, "desglose", self.docente)
        r = list(self.grupo.rubros.all())
        self.assertEqual([x.peso for x in r], [70, 30])
        c = evaluacion.calificar(self.inscripcion, {r[0].pk: "8", r[1].pk: "10"})
        self.assertEqual(c.final, Decimal("9"))  # 8.6 sube

    def test_no_se_cambia_la_forma_con_notas_ni_por_otro_docente(self):
        with self.assertRaises(ValidationError):
            evaluacion.cambiar_captura(self.grupo, "desglose", self.lados["dos"]["docente"])
        evaluacion.calificar(self.inscripcion, {self.grupo.rubros.get().pk: "7"})
        with self.assertRaises(ValidationError):
            evaluacion.cambiar_captura(self.grupo, "desglose", self.docente)

    def test_a_distancia_son_tres_modulos(self):
        modalidad = self.grupo.oferta.modalidad
        modalidad.esquema = "modulos"
        modalidad.save()
        self.assertEqual([p for _, p in evaluacion.rubros_para(self.grupo)], [33, 33, 34])
        with self.assertRaises(ValidationError):
            evaluacion.cambiar_captura(self.grupo, "desglose", self.docente)

    def _cerrar_con_asistencia(self, presentes):
        for n, presente in enumerate(presentes):
            Asistencia.objects.create(inscripcion=self.inscripcion, fecha=date(2026, 9, 2 + 7 * n), presente=presente)
        evaluacion.calificar(self.inscripcion, {self.grupo.rubros.get().pk: "9"})
        evaluacion.cerrar_acta(self.grupo, self.docente)
        return Calificacion.objects.get()

    def test_con_80_por_ciento_acredita(self):
        self.assertTrue(self._cerrar_con_asistencia([True] * 4 + [False]).acreditada)

    def test_bajo_80_por_ciento_no_acredita(self):
        c = self._cerrar_con_asistencia([True] * 3 + [False] * 2)
        self.assertEqual((c.acreditada, c.por_asistencia), (False, True))

    def test_la_regla_de_asistencia_se_puede_apagar(self):
        ParametroAcademico.objects.filter(clave="asistencia_condiciona").update(valor=0)
        self.assertTrue(self._cerrar_con_asistencia([False] * 4).acreditada)


class RecorridoTests(ConGrupo):
    """Capturar, cerrar, ver en kárdex, pedir corrección y resolverla."""

    def entrar_como(self, usuario):
        self.client.force_login(usuario)

    def test_recorrido_completo(self):
        alumno = self.alumno.usuario
        self.entrar_como(self.docente)
        self.client.post(self.ruta + "calificaciones/", {self.campo(): "8", "accion": "guardar"})
        self.entrar_como(alumno)
        r = self.client.get("/alumno/calificaciones/")
        self.assertContains(r, "Sin publicar")  # el borrador no se ve
        self.assertContains(self.client.get("/alumno/kardex/"), "Todavía no tienes")

        self.entrar_como(self.docente)
        self.assertContains(self.client.get(self.ruta + "cerrar/"), "Revisa antes de cerrar")
        self.client.post(self.ruta + "cerrar/")
        self.assertEqual(servicios.resumen(self.alumno)["promedio"], Decimal("8.00"))
        self.client.post(self.ruta + "calificaciones/", {self.campo(): "10", "accion": "guardar"})
        self.assertEqual(Calificacion.objects.get().final, Decimal("8.0"))  # cerrada: no se toca

        rubro = self.grupo.rubros.get().pk
        url = f"{self.ruta}correccion/{self.inscripcion.pk}/"
        self.client.post(url, {f"r_{rubro}": "9.6", "motivo": "Error de captura"})
        correccion = CorreccionCalificacion.objects.get()

        self.entrar_como(self.lados["dos"]["escolar"])
        r = self.client.post("/escolar/correcciones/", {"id": correccion.pk, "decision": "aprobar"})
        self.assertEqual(r.status_code, 404)  # otra unidad

        self.entrar_como(self.escolar)
        self.client.post("/escolar/correcciones/", {"id": correccion.pk, "decision": "aprobar"})
        self.assertEqual(servicios.resumen(self.alumno)["promedio"], Decimal("10.00"))
        self.assertTrue(Bitacora.objects.filter(accion="corrección aprobada", valor_nuevo="10").exists())
        self.entrar_como(alumno)
        self.assertContains(self.client.get("/alumno/kardex/"), ">10</td>")

    def test_una_fila_mala_no_guarda_nada(self):
        self.entrar_como(self.docente)
        for malo in ("11", "-1", "abc", "NaN"):
            r = self.client.post(self.ruta + "calificaciones/", {self.campo(): malo, "accion": "guardar"})
            self.assertContains(r, "No se guardó nada")
        self.assertEqual(Calificacion.objects.count(), 0)

    def test_no_se_cierra_con_faltantes(self):
        self.entrar_como(self.docente)
        self.client.post(self.ruta + "cerrar/")
        self.grupo.refresh_from_db()
        self.assertEqual(self.grupo.acta, "abierta")

    def test_docente_no_toca_grupos_ajenos(self):
        self.entrar_como(self.lados["dos"]["docente"])
        for sufijo in ("", "asistencia/", "calificaciones/", "cerrar/", "lista.csv",
                       f"correccion/{self.inscripcion.pk}/"):
            with self.subTest(sufijo=sufijo):
                self.assertEqual(self.client.get(self.ruta + sufijo).status_code, 404)
                self.assertEqual(self.client.post(self.ruta + sufijo).status_code, 404)

    def test_asistencia_solo_en_dias_de_clase(self):
        self.entrar_como(self.docente)
        url = self.ruta + "asistencia/"
        self.client.post(url, {"fecha": "2026-10-06", "presente": [self.inscripcion.pk]})  # martes
        self.client.post(url, {"fecha": "2026-10-14", "presente": [self.inscripcion.pk]})  # futuro
        self.assertEqual(Asistencia.objects.count(), 0)
        self.client.post(url, {"fecha": "2026-10-07", "presente": [self.inscripcion.pk]})
        self.assertTrue(Asistencia.objects.get().presente)

    def test_alumno_edita_emergencia_sin_dejar_datos_en_bitacora(self):
        self.entrar_como(self.alumno.usuario)
        self.client.post("/alumno/perfil/", {"telefono_propio": "00 1", "tipo_sangre": "O+", "alergias": "Secreto",
                                             "contacto": "Persona", "telefono": "00 2"})
        self.alumno.refresh_from_db()
        self.assertEqual((self.alumno.telefono, self.alumno.emergencia.alergias), ("00 1", "Secreto"))
        registro = Bitacora.objects.get()
        self.assertNotIn("Secreto", registro.valor_anterior + registro.valor_nuevo)

    def test_docente_no_avisa_a_grupos_ajenos(self):
        self.entrar_como(self.docente)
        r = self.client.post("/docente/avisos/", {"grupo": self.lados["dos"]["grupo"].pk, "titulo": "x", "cuerpo": "y"})
        self.assertContains(r, "Elige uno de tus grupos")
