from django.db import models

from institucion.models import Aula, Modalidad, Turno, UnidadAcademica


class Licenciatura(models.Model):
    clave = models.CharField(max_length=10, unique=True)
    nombre = models.CharField(max_length=120)
    area = models.CharField(max_length=100)
    es_ejemplo = models.BooleanField(default=False)

    def __str__(self):
        return self.nombre


class PlanEstudios(models.Model):
    licenciatura = models.ForeignKey(Licenciatura, on_delete=models.CASCADE, related_name="planes")
    anio = models.PositiveSmallIntegerField()
    semestres = models.PositiveSmallIntegerField()
    creditos_totales = models.PositiveSmallIntegerField()

    def __str__(self):
        return f"{self.licenciatura} ({self.anio})"


class Asignatura(models.Model):
    """Unidad Curricular de Aprendizaje (UCA)."""

    plan = models.ForeignKey(PlanEstudios, on_delete=models.CASCADE, related_name="asignaturas")
    clave = models.CharField(max_length=20)
    nombre = models.CharField(max_length=120)
    creditos = models.PositiveSmallIntegerField()
    semestre = models.PositiveSmallIntegerField()
    electiva = models.BooleanField(default=False)
    es_ejemplo = models.BooleanField(default=False)

    class Meta:
        ordering = ["semestre", "clave"]
        constraints = [models.UniqueConstraint(fields=["plan", "clave"], name="clave_unica_por_plan")]

    def __str__(self):
        return self.nombre


class OfertaAcademica(models.Model):
    plan = models.ForeignKey(PlanEstudios, on_delete=models.PROTECT)
    unidad = models.ForeignKey(UnidadAcademica, on_delete=models.PROTECT)
    modalidad = models.ForeignKey(Modalidad, on_delete=models.PROTECT)
    turno = models.ForeignKey(Turno, on_delete=models.PROTECT)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["plan", "unidad", "modalidad", "turno"], name="oferta_unica")]

    def __str__(self):
        return f"{self.plan.licenciatura} · {self.unidad}"


class Periodo(models.Model):
    clave = models.CharField(max_length=10, unique=True)
    inicio = models.DateField()
    fin_clases = models.DateField()
    actual = models.BooleanField(default=False)
    cerrado = models.BooleanField(default=False)
    fechas_por_confirmar = models.BooleanField(default=False)

    class Meta:
        ordering = ["inicio"]

    def __str__(self):
        return self.clave


class EventoCalendario(models.Model):
    periodo = models.ForeignKey(Periodo, on_delete=models.CASCADE, related_name="eventos")
    unidad = models.ForeignKey(UnidadAcademica, null=True, blank=True, on_delete=models.CASCADE)
    titulo = models.CharField(max_length=120)
    inicio = models.DateField()
    fin = models.DateField()
    por_confirmar = models.BooleanField(default=False)

    class Meta:
        ordering = ["inicio"]


class Grupo(models.Model):
    class Acta(models.TextChoices):
        ABIERTA = "abierta", "Abierta"
        CERRADA = "cerrada", "Cerrada"

    clave = models.CharField(max_length=20)
    periodo = models.ForeignKey(Periodo, on_delete=models.PROTECT, related_name="grupos")
    asignatura = models.ForeignKey(Asignatura, on_delete=models.PROTECT)
    oferta = models.ForeignKey(OfertaAcademica, on_delete=models.PROTECT, related_name="grupos")
    docente = models.ForeignKey("cuentas.Docente", on_delete=models.PROTECT, related_name="grupos")
    cupo = models.PositiveSmallIntegerField(default=30)
    acta = models.CharField(max_length=10, choices=Acta.choices, default=Acta.ABIERTA)

    class Captura(models.TextChoices):
        FINAL = "final", "Solo la calificación final"
        DESGLOSE = "desglose", "Mi evaluación y problema prototípico por separado"

    # Solo aplica en híbrida; a distancia manda la institución (tres módulos).
    captura = models.CharField(max_length=10, choices=Captura.choices, default=Captura.FINAL)

    class Meta:
        ordering = ["clave", "asignatura__clave"]
        constraints = [models.UniqueConstraint(fields=["periodo", "clave", "asignatura"], name="grupo_unico")]

    def __str__(self):
        return f"{self.clave} {self.asignatura}"


class SesionHorario(models.Model):
    DIAS = [(0, "Lunes"), (1, "Martes"), (2, "Miércoles"), (3, "Jueves"), (4, "Viernes"), (5, "Sábado")]

    grupo = models.ForeignKey(Grupo, on_delete=models.CASCADE, related_name="sesiones")
    dia = models.PositiveSmallIntegerField(choices=DIAS)
    hora_inicio = models.TimeField()
    hora_fin = models.TimeField()
    en_linea = models.BooleanField(default=False)
    aula = models.ForeignKey(Aula, null=True, blank=True, on_delete=models.PROTECT)

    class Meta:
        ordering = ["dia", "hora_inicio"]
