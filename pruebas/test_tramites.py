"""Redondeo, subida de archivos e inscripciones por fechas."""
import io
from datetime import date, time
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse
from openpyxl import Workbook, load_workbook

from institucion.models import Bitacora
from oferta.models import Asignatura, Grupo, Periodo, SesionHorario
from tramites.models import Convocatoria, CursoIngles, InscripcionEspecial
from trayectoria import evaluacion
from trayectoria.models import Calificacion, InscripcionAsignatura, InscripcionPeriodo

from .test_evaluacion import ConGrupo


class RedondeoTests(ConGrupo):
    def test_desde_punto_6_sube_y_punto_5_baja(self):
        regla = evaluacion.regla_redondeo()
        for entra, sale in (("8.7", "9"), ("8.6", "9"), ("8.59", "8"), ("8.5", "8"), ("8.4", "8"), ("5.6", "6"),
                            ("5.5", "5"), ("9.6", "10"), ("10", "10"), ("0", "0")):
            with self.subTest(nota=entra):
                self.assertEqual(evaluacion.redondear(Decimal(entra), regla), Decimal(sale))

    def test_se_puede_impedir_que_una_reprobatoria_suba(self):
        regla = (True, Decimal("0.6"), False, Decimal(6))
        self.assertEqual(evaluacion.redondear(Decimal("5.9"), regla), 5)
        self.assertEqual(evaluacion.redondear(Decimal("6.6"), regla), 7)


class ArchivoTests(ConGrupo):
    def subir(self, nombre, contenido, usuario=None):
        self.client.force_login(usuario or self.docente)
        return self.client.post(self.ruta + "calificaciones/",
                                {"accion": "archivo", "archivo": SimpleUploadedFile(nombre, contenido)})

    def test_csv_se_muestra_pero_no_se_guarda_solo(self):
        r = self.subir("notas.csv", "Matrícula;Calificación final\nMAT-uno;8,7\nOTRA-1;9\n".encode("latin-1"))
        self.assertContains(r, 'value="8.7"')
        self.assertContains(r, "Todavía no está guardado")
        self.assertContains(r, "1 renglones que no pude usar")
        self.assertEqual(Calificacion.objects.count(), 0)

    def test_excel_por_nombre_y_np(self):
        libro = Workbook()
        libro.active.append(["Nombre", "Calificación final", "NP"])
        libro.active.append(["Prueba Alumnouno", None, "X"])
        salida = io.BytesIO()
        libro.save(salida)
        r = self.subir("lista.xlsx", salida.getvalue())
        self.assertTrue(r.context["filas"][0]["np"])

    def test_la_plantilla_se_puede_llenar_y_volver_a_subir(self):
        self.client.force_login(self.docente)
        r = self.client.get(self.ruta + "plantilla.xlsx")
        libro = load_workbook(io.BytesIO(r.content))
        libro.active["C2"] = 9.6
        salida = io.BytesIO()
        libro.save(salida)
        self.assertContains(self.subir("plantilla.xlsx", salida.getvalue()), 'value="9.6"')

    def test_plantilla_vacia_avisa_que_falta_llenarla(self):
        self.client.force_login(self.docente)
        vacia = self.client.get(self.ruta + "plantilla.xlsx").content
        r = self.client.post(self.ruta + "calificaciones/", {
            "accion": "archivo", "archivo": SimpleUploadedFile("p.xlsx", vacia)}, follow=True)
        self.assertContains(r, "sin calificaciones")
        self.assertContains(r, 'data-tipo="vacio"')

    def test_el_ejemplo_lleno_se_lee_completo_y_solo_existe_en_demo(self):
        self.client.force_login(self.docente)
        for demo, llena in ((True, True), (False, False)):
            with self.subTest(demo=demo), self.settings(ACCESO_DEMO=demo):
                datos = self.client.get(self.ruta + "plantilla.xlsx?ejemplo=1").content
                hoja = load_workbook(io.BytesIO(datos)).active
                self.assertEqual(hoja["C2"].value is not None, llena)
                if llena:
                    r = self.subir("e.xlsx", datos)
                    self.assertEqual(r.context["archivo"]["con_error"], 0)

    def test_archivos_malos_y_docente_ajeno(self):
        for nombre, contenido in (("a.pdf", b"x"), ("a.xlsx", b"no es excel"), ("a.csv", b"Matricula,Final\nX,9\n")):
            with self.subTest(nombre=nombre):
                self.assertEqual(self.subir(nombre, contenido).status_code, 302)
        ajeno = self.lados["dos"]["docente"]
        self.assertEqual(self.subir("a.csv", b"x", ajeno).status_code, 404)
        self.assertEqual(self.client.get(self.ruta + "plantilla.xlsx").status_code, 404)


class InscripcionTests(ConGrupo):
    def setUp(self):
        super().setUp()
        self.usuario = self.alumno.usuario
        oferta = self.grupo.oferta
        self.siguiente = Periodo.objects.create(clave="2027-1", inicio=date(2027, 3, 9), fin_clases=date(2027, 6, 26))
        self.materia2 = Asignatura.objects.create(plan=oferta.plan, clave="X2", nombre="Materia Dos", creditos=8,
                                                  semestre=2)
        self.futuro = Grupo.objects.create(clave="uno-201", periodo=self.siguiente, asignatura=self.materia2,
                                           oferta=oferta, docente=self.grupo.docente)
        SesionHorario.objects.create(grupo=self.futuro, dia=0, hora_inicio=time(7), hora_fin=time(9))
        self.conv = {}
        for tipo in Convocatoria.Tipo.values:
            self.conv[tipo] = Convocatoria.objects.create(
                tipo=tipo, unidad=oferta.unidad, periodo=self.siguiente if tipo == "reinscripcion" else self.periodo,
                abre=date(2026, 10, 1), cierra=date(2026, 10, 30))

    def pedir(self, **datos):
        self.client.force_login(self.usuario)
        return self.client.post(reverse("alumno:inscripciones"), datos, follow=True)

    def reinscribir(self):
        return self.pedir(accion="reinscribir", confirmo="1")

    def test_reinscripcion_llega_a_la_lista_del_docente(self):
        self.client.force_login(self.usuario)
        self.assertContains(self.client.get(reverse("alumno:inscripciones") + "?ver=reinscripcion"), "Confirmar reinscripción")
        self.reinscribir()
        inscripcion = InscripcionPeriodo.objects.get(alumno=self.alumno, periodo=self.siguiente)
        self.assertEqual(inscripcion.semestre, 2)
        self.assertTrue(Bitacora.objects.filter(accion="reinscripción").exists())
        pdf = self.client.get(reverse("alumno:comprobante"))
        self.assertEqual(pdf.content[:4], b"%PDF")
        self.reinscribir()  # dos veces no
        self.assertEqual(InscripcionPeriodo.objects.filter(alumno=self.alumno).count(), 2)
        self.client.force_login(self.docente)
        self.assertContains(self.client.get(f"/docente/grupos/{self.futuro.pk}/"), "MAT-uno")

    def test_no_se_califica_un_periodo_que_no_empieza(self):
        self.reinscribir()
        fila = InscripcionAsignatura.objects.get(grupo=self.futuro)
        with self.assertRaises(ValidationError):
            evaluacion.calificar(fila, {}, np=True)

    def test_fuera_de_fechas_o_sin_cupo_no_se_inscribe(self):
        Grupo.objects.filter(pk=self.futuro.pk).update(cupo=0)
        self.reinscribir()
        Grupo.objects.filter(pk=self.futuro.pk).update(cupo=30)
        Convocatoria.objects.filter(tipo="reinscripcion").update(cierra=date(2026, 10, 2))
        self.reinscribir()
        self.assertFalse(InscripcionPeriodo.objects.filter(periodo=self.siguiente).exists())

    def test_extraordinario_solo_de_lo_que_debe_y_no_doble(self):
        materia = self.grupo.asignatura
        self.pedir(accion="pedir", tipo="extraordinario", asignatura=materia.pk)
        self.assertEqual(InscripcionEspecial.objects.count(), 0)  # todavía no la debe
        evaluacion.calificar(self.inscripcion, {self.grupo.rubros.get().pk: "4"})
        evaluacion.cerrar_acta(self.grupo, self.docente)
        self.pedir(accion="pedir", tipo="extraordinario", asignatura=materia.pk)
        self.pedir(accion="pedir", tipo="intersemestral", asignatura=materia.pk)
        self.assertEqual(InscripcionEspecial.objects.get().convocatoria.tipo, "extraordinario")
        self.pedir(accion="cancelar", id=InscripcionEspecial.objects.get().pk)
        self.assertEqual(InscripcionEspecial.objects.count(), 0)

    def test_un_solo_grupo_de_ingles_y_nadie_cancela_lo_ajeno(self):
        a = CursoIngles.objects.create(convocatoria=self.conv["ingles"], nivel="A1", horario="Sábado")
        b = CursoIngles.objects.create(convocatoria=self.conv["ingles"], nivel="A2", horario="Sábado")
        self.pedir(accion="pedir", tipo="ingles", curso=a.pk)
        self.pedir(accion="pedir", tipo="ingles", curso=b.pk)
        self.assertEqual(InscripcionEspecial.objects.get().curso, a)
        self.usuario = self.lados["dos"]["alumno"]
        self.pedir(accion="cancelar", id=InscripcionEspecial.objects.get().pk)
        self.assertEqual(InscripcionEspecial.objects.count(), 1)

    def test_control_escolar_solo_mueve_las_fechas_de_sus_unidades(self):
        c = self.conv["reinscripcion"]
        url = reverse("escolar:convocatorias")
        self.client.force_login(self.lados["dos"]["escolar"])
        self.assertEqual(self.client.post(url, {"id": c.pk, "accion": "cerrar"}).status_code, 404)
        self.client.force_login(self.escolar)
        self.client.post(url, {"id": c.pk, "accion": "cerrar"})
        c.refresh_from_db()
        self.assertEqual(c.estado(date(2026, 10, 7)), "cerrada")
        self.assertTrue(Bitacora.objects.filter(accion="cambió fechas").exists())
        self.client.force_login(self.usuario)
        self.assertEqual(self.client.get(url).status_code, 403)
