from django.conf import settings
from django.db import models


class MovimientoEscolar(models.Model):
    class Tipo(models.TextChoices):
        CARRERA = "cambio_carrera", "Cambio de carrera"
        MODALIDAD = "cambio_modalidad", "Cambio de modalidad"
        TURNO = "cambio_turno", "Cambio de turno"
        GRUPO = "cambio_grupo", "Cambio de grupo"
        UNIDAD = "cambio_unidad", "Cambio de unidad académica"
        RECURSAMIENTO_TOTAL = "recursamiento_total", "Recursamiento total"
        RECURSAMIENTO_PARCIAL = "recursamiento_parcial", "Recursamiento parcial"
        BAJA_TEMPORAL = "baja_temporal", "Baja temporal"
        REINCORPORACION = "reincorporacion", "Reincorporación"
        BAJA_DEFINITIVA = "baja_definitiva", "Baja definitiva"

    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "En revisión"
        APROBADO = "aprobado", "Aprobado"
        RECHAZADO = "rechazado", "Rechazado"

    alumno = models.ForeignKey("cuentas.Alumno", on_delete=models.CASCADE, related_name="movimientos")
    periodo = models.ForeignKey("oferta.Periodo", on_delete=models.PROTECT)
    tipo = models.CharField(max_length=30, choices=Tipo.choices)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDIENTE)
    motivo = models.TextField()
    solicitado = models.DateField()
    respuesta = models.CharField(max_length=300, blank=True)
    resuelto = models.DateField(null=True, blank=True)
    # De dónde venía y a dónde pide ir (solo en los cambios).
    origen = models.ForeignKey("oferta.OfertaAcademica", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    destino = models.ForeignKey("oferta.OfertaAcademica", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    grupo_destino = models.CharField(max_length=20, blank=True)

    def destino_texto(self):
        if not self.destino:
            return ""
        d = self.destino
        return f"{d.plan.licenciatura} · {d.unidad} · {d.modalidad} · {d.turno.nombre} · grupo {self.grupo_destino}"

    def resumen(self):
        return f"{self.get_tipo_display()}: {self.destino_texto()}" if self.destino else self.get_tipo_display()


class Documento(models.Model):
    alumno = models.ForeignKey("cuentas.Alumno", on_delete=models.CASCADE, related_name="documentos")
    tipo = models.CharField(max_length=60)
    folio = models.CharField(max_length=30, unique=True)
    emitido = models.DateTimeField(auto_now_add=True)
    archivo = models.BinaryField(null=True)  # copia exacta de lo entregado

    class Meta:
        ordering = ["-emitido", "-pk"]


class SolicitudDocumento(models.Model):
    """Documentos que necesitan revisión de control escolar."""

    class Tipo(models.TextChoices):
        CERTIFICADO = "certificado_parcial", "Certificado parcial de estudios"
        CREDENCIAL = "credencial", "Reposición de credencial"
        PRESENTACION = "carta_presentacion", "Carta de presentación de prácticas profesionales"
        PRACTICAS_TERMINO = "practicas_termino", "Constancia de prácticas profesionales"
        SS_TERMINO = "ss_termino", "Carta de término de servicio social"

    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "En revisión"
        LISTA = "lista", "Lista para recoger"
        RECHAZADA = "rechazada", "Rechazada"

    alumno = models.ForeignKey("cuentas.Alumno", on_delete=models.CASCADE, related_name="solicitudes")
    tipo = models.CharField(max_length=30, choices=Tipo.choices)
    motivo = models.CharField(max_length=300)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDIENTE)
    respuesta = models.CharField(max_length=300, blank=True)
    solicitado = models.DateField()
    resuelto = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["-solicitado", "-pk"]
        constraints = [models.UniqueConstraint(fields=["alumno", "tipo"], condition=models.Q(estado="pendiente"),
                                               name="una_solicitud_pendiente_por_tipo")]


class Aviso(models.Model):
    """Sin destino = para toda la unidad o universidad, según `unidad` y `rol`."""

    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    titulo = models.CharField(max_length=120)
    cuerpo = models.TextField()
    publicado = models.DateField()
    rol = models.CharField(max_length=10, blank=True)
    unidad = models.ForeignKey("institucion.UnidadAcademica", null=True, blank=True, on_delete=models.CASCADE)
    grupo = models.ForeignKey("oferta.Grupo", null=True, blank=True, on_delete=models.CASCADE)

    class Meta:
        ordering = ["-publicado"]


class Convocatoria(models.Model):
    """Trámites que solo se abren unos días. Cada unidad maneja sus fechas."""

    class Tipo(models.TextChoices):
        REINSCRIPCION = "reinscripcion", "Reinscripción"
        EXTRAORDINARIO = "extraordinario", "Exámenes extraordinarios"
        INTERSEMESTRAL = "intersemestral", "Cursos intersemestrales"
        INGLES = "ingles", "Inglés"
        MOVIMIENTOS = "movimientos", "Movimientos escolares"

    tipo = models.CharField(max_length=20, choices=Tipo.choices)
    unidad = models.ForeignKey("institucion.UnidadAcademica", on_delete=models.CASCADE, related_name="convocatorias")
    periodo = models.ForeignKey("oferta.Periodo", on_delete=models.PROTECT)
    abre = models.DateField()
    cierra = models.DateField()
    detalle = models.CharField(max_length=200, blank=True)
    por_confirmar = models.BooleanField(default=True)

    class Meta:
        ordering = ["abre", "tipo"]
        constraints = [models.UniqueConstraint(fields=["tipo", "unidad", "periodo"], name="una_convocatoria_por_periodo")]

    def estado(self, hoy):
        if hoy < self.abre:
            return "proxima"
        return "abierta" if hoy <= self.cierra else "cerrada"


class CursoIngles(models.Model):
    convocatoria = models.ForeignKey(Convocatoria, on_delete=models.CASCADE, related_name="cursos")
    nivel = models.CharField(max_length=20)
    horario = models.CharField(max_length=80)
    cupo = models.PositiveSmallIntegerField(default=25)

    class Meta:
        ordering = ["nivel", "horario"]


class InscripcionEspecial(models.Model):
    """Extraordinario, intersemestral o inglés que pidió un alumno."""

    alumno = models.ForeignKey("cuentas.Alumno", on_delete=models.CASCADE, related_name="especiales")
    convocatoria = models.ForeignKey(Convocatoria, on_delete=models.PROTECT, related_name="inscripciones")
    asignatura = models.ForeignKey("oferta.Asignatura", null=True, blank=True, on_delete=models.PROTECT)
    curso = models.ForeignKey(CursoIngles, null=True, blank=True, on_delete=models.PROTECT, related_name="inscritos")
    creada = models.DateField()

    class Meta:
        ordering = ["-creada", "-pk"]
