from django.conf import settings
from django.db import models


class UnidadAcademica(models.Model):
    clave = models.CharField(max_length=10, unique=True)
    nombre = models.CharField(max_length=100)
    estado = models.CharField(max_length=60)
    a_distancia = models.BooleanField(default=False)
    activa = models.BooleanField(default=True)

    class Meta:
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Modalidad(models.Model):
    clave = models.CharField(max_length=10, unique=True)
    nombre = models.CharField(max_length=60)

    class Esquema(models.TextChoices):
        DOCENTE = "docente", "Cada docente define sus rubros"
        MODULOS = "modulos", "Tres módulos fijados por la institución"

    esquema = models.CharField(max_length=10, choices=Esquema.choices, default=Esquema.DOCENTE)

    def __str__(self):
        return self.nombre


class Turno(models.Model):
    """Los horarios cambian según la sede, por eso el turno es por unidad."""

    unidad = models.ForeignKey(UnidadAcademica, on_delete=models.CASCADE, related_name="turnos")
    nombre = models.CharField(max_length=40)
    hora_inicio = models.TimeField()
    hora_fin = models.TimeField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["unidad", "nombre"], name="turno_unico_por_unidad")]

    def __str__(self):
        return f"{self.nombre} ({self.hora_inicio:%H:%M} a {self.hora_fin:%H:%M})"


class Aula(models.Model):
    unidad = models.ForeignKey(UnidadAcademica, on_delete=models.CASCADE, related_name="aulas")
    nombre = models.CharField(max_length=30)
    capacidad = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["unidad", "nombre"], name="aula_unica_por_unidad")]

    def __str__(self):
        return self.nombre


class ParametroAcademico(models.Model):
    """Reglas configurables. Las no confirmadas por la universidad se marcan."""

    clave = models.SlugField(max_length=60, unique=True)
    nombre = models.CharField(max_length=120)
    valor = models.DecimalField(max_digits=6, decimal_places=2)
    minimo = models.DecimalField(max_digits=6, decimal_places=2, default=0)
    maximo = models.DecimalField(max_digits=6, decimal_places=2, default=100)
    por_confirmar = models.BooleanField(default=False)
    origen = models.CharField(max_length=200)
    actualizado = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["nombre"]
        permissions = [("editar_parametros", "Puede editar parámetros académicos")]

    def __str__(self):
        return self.nombre


class Bitacora(models.Model):
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    cuando = models.DateTimeField(auto_now_add=True)
    unidad = models.ForeignKey("UnidadAcademica", null=True, blank=True, on_delete=models.SET_NULL)
    objeto = models.CharField(max_length=120)
    accion = models.CharField(max_length=60)
    valor_anterior = models.TextField(blank=True)
    valor_nuevo = models.TextField(blank=True)

    class Meta:
        ordering = ["-cuando"]
