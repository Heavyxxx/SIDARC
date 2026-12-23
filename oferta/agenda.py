from datetime import timedelta

from .models import SesionHorario


def agenda(grupos, fecha, hora):
    """Clases de `fecha` y la siguiente clase dentro del periodo (máximo 7 días)."""
    sesiones = list(
        SesionHorario.objects.filter(grupo__in=grupos)
        .select_related("grupo__asignatura", "grupo__periodo", "aula")
        .order_by("hora_inicio")
    )

    def del_dia(dia):
        return [
            s for s in sesiones
            if s.dia == dia.weekday() and s.grupo.periodo.inicio <= dia <= s.grupo.periodo.fin_clases
        ]

    hoy = del_dia(fecha)
    proxima, cuando = None, None
    for n in range(8):
        dia = fecha + timedelta(days=n)
        pendientes = [s for s in del_dia(dia) if n or s.hora_fin > hora]
        if pendientes:
            proxima, cuando = pendientes[0], dia
            break
    return {"clases_hoy": hoy, "proxima": proxima, "proxima_fecha": cuando}
