from decimal import Decimal

from django.core.exceptions import ValidationError

from institucion.models import Bitacora, ParametroAcademico
from trayectoria import evaluacion, servicios
from trayectoria.models import InscripcionAsignatura, InscripcionPeriodo

from .test_acceso import Base


class EvaluacionTests(Base):
    def setUp(self):
        self.grupo = self.lados["uno"]["grupo"]
        self.docente = self.lados["uno"]["docente"]
        self.alumno = self.lados["uno"]["alumno"].alumno
        periodo = InscripcionPeriodo.objects.create(alumno=self.alumno, periodo=self.periodo, semestre=1)
        self.inscripcion = InscripcionAsignatura.objects.create(inscripcion=periodo, grupo=self.grupo)

    def definir(self, rubros, usuario=None):
        evaluacion.definir_rubros(self.grupo, rubros, usuario or self.docente)
        return {r.nombre: r.pk for r in self.grupo.rubros.all()}

    def test_el_docente_define_sus_rubros_y_se_calcula_la_final(self):
        r = self.definir([("Examen", 60), ("Proyecto", 40)])
        c = evaluacion.calificar(self.inscripcion, {r["Examen"]: "8", r["Proyecto"]: "9.5"})
        self.assertEqual(c.final, Decimal("8.6"))
        self.assertEqual(Bitacora.objects.count(), 1)
        self.assertIsNone(servicios.resumen(self.alumno)["promedio"])  # un borrador no cuenta

    def test_redondeo_configurable(self):
        ParametroAcademico.objects.filter(clave="redondear_entero").update(valor=1)
        r = self.definir([("Global", 100)])
        self.assertEqual(evaluacion.calificar(self.inscripcion, {r["Global"]: "8.5"}).final, Decimal("9"))

    def test_rubros_invalidos_o_de_otro_docente(self):
        for malos in ([], [("A", 50)], [("A", 50), ("a", 50)], [("A", 120), ("B", -20)]):
            with self.assertRaises(ValidationError):
                self.definir(malos)
        with self.assertRaises(ValidationError):
            self.definir([("Global", 100)], self.lados["dos"]["docente"])

    def test_no_se_cambian_rubros_con_notas_capturadas(self):
        r = self.definir([("Global", 100)])
        evaluacion.calificar(self.inscripcion, {r["Global"]: "7"})
        with self.assertRaises(ValidationError):
            self.definir([("Otro", 100)])

    def test_captura_incompleta_fuera_de_escala_y_np(self):
        r = self.definir([("A", 50), ("B", 50)])
        for notas in ({r["A"]: "8"}, {r["A"]: "8", r["B"]: "11"}, {r["A"]: "8", r["B"]: "NaN"}):
            with self.assertRaises(ValidationError):
                evaluacion.calificar(self.inscripcion, notas)
        c = evaluacion.calificar(self.inscripcion, {}, np=True)
        self.assertIsNone(c.final)

    def test_a_distancia_los_modulos_son_fijos(self):
        modalidad = self.grupo.oferta.modalidad
        modalidad.esquema = "modulos"
        modalidad.save()
        self.assertEqual([p for _, p in evaluacion.rubros_de_modulos()], [33, 33, 34])
        with self.assertRaises(ValidationError):
            self.definir([("Global", 100)])
