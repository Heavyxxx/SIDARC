from decimal import Decimal

from django.conf import settings
from django.utils import timezone

from .models import ParametroAcademico

# clave: (nombre, valor, mínimo, máximo, por confirmar, origen)
PARAMETROS = {
    "peso_et": ("Peso de la Evaluación Total (%)", 70, 0, 100, True, "ALMA 1.4"),
    "peso_pp": ("Peso del Problema Prototípico (%)", 30, 0, 100, True, "ALMA 1.4"),
    "minima_aprobatoria": ("Calificación mínima aprobatoria", 7, 5, 10, True,
                           "ALMA 1.4. La normativa de titulación sugiere que podría ser 6"),
    "escala_maxima": ("Calificación máxima de la escala", 10, 10, 100, True, "ALMA 1.4"),
    "asistencia_minima": ("Asistencia mínima (%)", 80, 0, 100, False, "Lineamientos 2025, art. 26"),
    "max_adeudos": ("Máximo de UCA adeudadas para reinscribirse", 3, 0, 20, False, "Lineamientos 2025, art. 61"),
    "max_recursamiento_parcial": ("UCA en recursamiento parcial", 2, 0, 10, False, "Lineamientos 2025, art. 62"),
    "cupo_minimo_grupo": ("Estudiantes mínimos por grupo", 15, 1, 100, False, "Lineamientos 2025, art. 20"),
}


def valor(clave):
    registro = ParametroAcademico.objects.filter(clave=clave).values_list("valor", flat=True).first()
    return registro if registro is not None else Decimal(PARAMETROS[clave][1])


def hoy():
    return settings.FECHA_SIMULADA or timezone.localdate()


def ahora_hora():
    return timezone.localtime().time()
