from decimal import Decimal

from django.conf import settings
from django.utils import timezone

from .models import ParametroAcademico

# clave: (nombre, valor, mínimo, máximo, por confirmar, origen)
PARAMETROS = {
    "peso_modulo_1": ("A distancia: peso del módulo 1 (%)", 33, 0, 100, True, "Supuesto: sin dato publicado"),
    "peso_modulo_2": ("A distancia: peso del módulo 2 (%)", 33, 0, 100, True, "Supuesto: sin dato publicado"),
    "peso_modulo_3": ("A distancia: peso del módulo 3 (%)", 34, 0, 100, True, "Supuesto: sin dato publicado"),
    "peso_pp": ("Híbrida: peso del problema prototípico (%)", 30, 0, 100, False,
                "Informado por estudiante del proyecto: 30% en todas las materias"),
    "asistencia_condiciona": ("Sin la asistencia mínima no se acredita (1 sí, 0 no)", 1, 0, 1, True,
                              "Lineamientos 2025 piden 80%; la consecuencia no está escrita"),
    "minima_aprobatoria": ("Calificación mínima aprobatoria", 6, 5, 10, True,
                           "Plan 2018 de Ciencias de Datos para Negocios; reglamento de posgrado, art. 50"),
    "redondear_entero": ("Calificación final sin decimales (1 sí, 0 no)", 1, 0, 1, False,
                         "Informado por estudiante del proyecto"),
    "redondeo_sube_desde": ("Redondeo: sube a partir de esta décima (0.6 = de .6 en adelante)", 0.6, 0.1, 0.9, False,
                            "Informado por estudiante del proyecto: .6 sube, .5 o menos baja"),
    "redondear_reprobatorias": ("El redondeo también aplica a reprobatorias, de 5.6 a 6 (1 sí, 0 no)", 1, 0, 1, True,
                                "Sin confirmar si una calificación reprobatoria puede subir a aprobatoria"),
    "max_extraordinarios": ("Exámenes extraordinarios por convocatoria", 3, 1, 10, True,
                            "Valor de ejemplo: los lineamientos revisados no fijan un máximo"),
    "max_intersemestrales": ("Cursos intersemestrales por convocatoria", 2, 1, 6, True,
                             "Valor de ejemplo: los lineamientos revisados no fijan un máximo"),
    "dias_revision": ("Días hábiles para pedir revisión o corrección", 5, 1, 30, True,
                      "Reglamento de posgrado, arts. 54 y 56; no consta para licenciatura"),
    "escala_maxima": ("Calificación máxima de la escala", 10, 10, 100, True, "ALMA 1.4"),
    "asistencia_minima": ("Asistencia mínima (%)", 80, 0, 100, False, "Lineamientos 2025, art. 26"),
    "max_adeudos": ("Máximo de UCA adeudadas para reinscribirse", 3, 0, 20, False, "Lineamientos 2025, art. 61"),
    "max_recursamiento_parcial": ("UCA en recursamiento parcial", 2, 0, 10, False, "Lineamientos 2025, art. 62"),
    "ss_creditos_minimos": ("Servicio social: créditos mínimos (%)", 70, 0, 100, False,
                            "rcastellanos.cdmx.gob.mx/servicio-social, consultada el 23/12/2026"),
    "ss_semestre_minimo": ("Servicio social: semestre mínimo", 7, 1, 12, False,
                           "rcastellanos.cdmx.gob.mx/servicio-social, consultada el 23/12/2026"),
    "cupo_minimo_grupo": ("Estudiantes mínimos por grupo", 15, 1, 100, False, "Lineamientos 2025, art. 20"),
}


def valor(clave):
    registro = ParametroAcademico.objects.filter(clave=clave).values_list("valor", flat=True).first()
    return registro if registro is not None else Decimal(str(PARAMETROS[clave][1]))


def hoy():
    return settings.FECHA_SIMULADA or timezone.localdate()


def ahora_hora():
    return timezone.localtime().time()
