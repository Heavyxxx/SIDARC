"""Única fuente de promedio, créditos, avance y asistencia. Ninguna pantalla calcula por su cuenta."""
from decimal import ROUND_HALF_UP, Decimal

from django.db.models import Count, Q

from institucion import servicios as reglas

from .models import Calificacion


def calificacion_final(et, pp):
    total = reglas.valor("peso_et") + reglas.valor("peso_pp")
    bruto = (et * reglas.valor("peso_et") + pp * reglas.valor("peso_pp")) / total
    return bruto.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)


def historial(alumno):
    """Calificaciones con acta cerrada, de la más antigua a la más reciente."""
    return (
        Calificacion.objects.filter(inscripcion__inscripcion__alumno=alumno, estado=Calificacion.Estado.CERRADA)
        .select_related("inscripcion__grupo__asignatura", "inscripcion__grupo__periodo")
        .order_by("inscripcion__grupo__periodo__inicio")
    )


def resumen(alumno):
    """Cuenta el último intento de cada UCA. Los NP no entran al promedio."""
    ultimo = {}
    for c in historial(alumno):
        ultimo[c.inscripcion.grupo.asignatura_id] = c
    con_numero = [c.final for c in ultimo.values() if not c.np and c.final is not None]
    promedio = None
    if con_numero:
        promedio = (sum(con_numero) / len(con_numero)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    creditos = sum(c.inscripcion.grupo.asignatura.creditos for c in ultimo.values() if c.acreditada)
    totales = alumno.oferta.plan.creditos_totales
    return {
        "promedio": promedio,
        "creditos": creditos,
        "creditos_totales": totales,
        "avance": round(creditos * 100 / totales, 1) if totales else 0,
        "adeudos": [c.inscripcion.grupo.asignatura for c in ultimo.values() if not c.acreditada],
    }


def con_asistencia(inscripciones):
    return inscripciones.annotate(
        clases=Count("asistencias"),
        presentes=Count("asistencias", filter=Q(asistencias__presente=True)),
    )


def porcentaje(presentes, clases):
    return round(presentes * 100 / clases) if clases else None
