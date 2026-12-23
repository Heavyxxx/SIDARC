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


DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"]


def semana(grupos, hoy):
    """Rejilla semanal (filas por hora) y la misma información por día para celular."""
    sesiones = list(
        SesionHorario.objects.filter(grupo__in=grupos)
        .select_related("grupo__asignatura", "grupo__docente__usuario", "aula")
        .order_by("hora_inicio", "dia")
    )
    colores = {}
    for s in sorted(sesiones, key=lambda s: s.grupo.asignatura.clave):
        colores.setdefault(s.grupo_id, len(colores) % 7)
    for s in sesiones:
        s.color = colores[s.grupo_id]
    tramos = sorted({(s.hora_inicio, s.hora_fin) for s in sesiones})
    filas = [
        {"inicio": i, "fin": f,
         "celdas": [[s for s in sesiones if s.dia == d and (s.hora_inicio, s.hora_fin) == (i, f)] for d in range(6)]}
        for i, f in tramos
    ]
    dias = [
        {"nombre": nombre, "hoy": hoy.weekday() == d, "sesiones": [s for s in sesiones if s.dia == d]}
        for d, nombre in enumerate(DIAS)
    ]
    return {"filas": filas, "dias": dias, "hay_clases": bool(sesiones)}
