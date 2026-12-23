from django.conf import settings
from django.db import models


class InscripcionPeriodo(models.Model):
    alumno = models.ForeignKey("cuentas.Alumno", on_delete=models.CASCADE, related_name="inscripciones")
    periodo = models.ForeignKey("oferta.Periodo", on_delete=models.PROTECT)
    semestre = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["alumno", "periodo"], name="una_inscripcion_por_periodo")]


class InscripcionAsignatura(models.Model):
    class Tipo(models.TextChoices):
        ORDINARIO = "ordinario", "Ordinario"
        RECURSAMIENTO = "recursamiento", "Recursamiento"

    inscripcion = models.ForeignKey(InscripcionPeriodo, on_delete=models.CASCADE, related_name="asignaturas")
    grupo = models.ForeignKey("oferta.Grupo", on_delete=models.PROTECT, related_name="inscritos")
    tipo = models.CharField(max_length=15, choices=Tipo.choices, default=Tipo.ORDINARIO)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["inscripcion", "grupo"], name="grupo_una_vez")]


class Asistencia(models.Model):
    inscripcion = models.ForeignKey(InscripcionAsignatura, on_delete=models.CASCADE, related_name="asistencias")
    fecha = models.DateField()
    presente = models.BooleanField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["inscripcion", "fecha"], name="una_asistencia_por_dia")]


class Rubro(models.Model):
    """Lo que se evalúa en un grupo. En híbrida lo define el docente; a distancia son los tres módulos."""

    grupo = models.ForeignKey("oferta.Grupo", on_delete=models.CASCADE, related_name="rubros")
    nombre = models.CharField(max_length=60)
    peso = models.DecimalField(max_digits=5, decimal_places=2)
    orden = models.PositiveSmallIntegerField()

    class Meta:
        ordering = ["orden"]
        constraints = [models.UniqueConstraint(fields=["grupo", "nombre"], name="rubro_unico_por_grupo")]


class NotaRubro(models.Model):
    calificacion = models.ForeignKey("Calificacion", on_delete=models.CASCADE, related_name="notas")
    rubro = models.ForeignKey(Rubro, on_delete=models.PROTECT, related_name="notas")
    valor = models.DecimalField(max_digits=5, decimal_places=2)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["calificacion", "rubro"], name="una_nota_por_rubro")]


class Calificacion(models.Model):
    class Estado(models.TextChoices):
        BORRADOR = "borrador", "Borrador"
        CERRADA = "cerrada", "Cerrada"

    inscripcion = models.OneToOneField(InscripcionAsignatura, on_delete=models.CASCADE, related_name="calificacion")
    final = models.DecimalField(max_digits=5, decimal_places=1, null=True, blank=True)
    np = models.BooleanField("No presentó", default=False)
    # Se fija al calificar: cambiar la mínima después no reescribe la historia.
    acreditada = models.BooleanField(default=False)
    por_asistencia = models.BooleanField("No acredita por asistencia", default=False)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.BORRADOR)


class CorreccionCalificacion(models.Model):
    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        APROBADA = "aprobada", "Aprobada"
        RECHAZADA = "rechazada", "Rechazada"

    calificacion = models.ForeignKey(Calificacion, on_delete=models.PROTECT, related_name="correcciones")
    solicitante = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    resolutor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    final_anterior = models.DecimalField(max_digits=5, decimal_places=1, null=True)
    final_propuesta = models.DecimalField(max_digits=5, decimal_places=1)
    motivo = models.TextField()
    notas = models.JSONField(default=dict)  # {id de rubro: valor propuesto}
    respuesta = models.TextField(blank=True)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDIENTE)
    creada = models.DateTimeField(auto_now_add=True)
