"""Coherencia de los datos. Devuelve una lista de problemas; vacía significa todo bien."""
from collections import defaultdict

from django.db.models import Count, F

from cuentas.models import Alumno
from oferta.models import Grupo, Periodo, PlanEstudios, SesionHorario
from trayectoria import servicios
from trayectoria.models import Calificacion, InscripcionAsignatura


def _choques(ocupaciones, etiqueta):
    errores = []
    for llave, lista in ocupaciones.items():
        lista.sort()
        for (_, fin), (inicio, _) in zip(lista, lista[1:]):
            if inicio < fin:
                errores.append(f"Choque de horario de {etiqueta}: {llave}")
                break
    return errores


def verificar():
    errores = []
    docentes, aulas, alumnos = defaultdict(list), defaultdict(list), defaultdict(list)
    por_grupo = defaultdict(list)
    for s in SesionHorario.objects.select_related("grupo"):
        tramo = (s.hora_inicio, s.hora_fin)
        docentes[(s.grupo.periodo_id, s.grupo.docente_id, s.dia)].append(tramo)
        if s.aula_id:
            aulas[(s.grupo.periodo_id, s.aula_id, s.dia)].append(tramo)
        por_grupo[s.grupo_id].append((s.dia, tramo))
    for alumno_id, periodo_id, grupo_id in InscripcionAsignatura.objects.values_list(
        "inscripcion__alumno_id", "grupo__periodo_id", "grupo_id"
    ):
        for dia, tramo in por_grupo[grupo_id]:
            alumnos[(periodo_id, alumno_id, dia)].append(tramo)
    errores += _choques(docentes, "docente") + _choques(aulas, "aula") + _choques(alumnos, "alumno")

    for g in Grupo.objects.annotate(n=Count("inscritos")).filter(n__gt=F("cupo")):
        errores.append(f"Cupo rebasado: {g.clave} ({g.n}/{g.cupo})")
    for s in SesionHorario.objects.filter(aula__isnull=False).annotate(n=Count("grupo__inscritos")):
        if s.n > s.aula.capacidad:
            errores.append(f"Aula sin capacidad: grupo {s.grupo_id}")

    actual = Periodo.objects.get(actual=True)
    for c in Calificacion.objects.select_related("inscripcion__grupo__periodo"):
        if not c.np and c.et is not None and c.pp is not None and c.final != servicios.calificacion_final(c.et, c.pp):
            errores.append(f"Final que no cuadra con ET y PP: calificación {c.pk}")
        periodo = c.inscripcion.grupo.periodo
        if c.estado == "cerrada" and periodo.inicio >= actual.inicio:
            errores.append(f"Calificación cerrada en periodo abierto: {c.pk}")

    sin_materias = {"inactivo", "baja_temporal", "baja_definitiva"}
    inscritos_hoy = set(
        InscripcionAsignatura.objects.filter(grupo__periodo=actual).values_list("inscripcion__alumno_id", flat=True)
    )
    for a in Alumno.objects.select_related("oferta__plan"):
        r = servicios.resumen(a)
        if a.estatus == "regular" and r["adeudos"]:
            errores.append(f"{a.matricula}: regular con adeudos")
        if a.estatus == "adeudos" and not r["adeudos"]:
            errores.append(f"{a.matricula}: marcado con adeudos sin tenerlos")
        if a.estatus in sin_materias and a.pk in inscritos_hoy:
            errores.append(f"{a.matricula}: {a.estatus} con materias actuales")
        if r["promedio"] is not None and not 0 <= r["promedio"] <= 10:
            errores.append(f"{a.matricula}: promedio fuera de escala")
        if r["creditos"] > r["creditos_totales"]:
            errores.append(f"{a.matricula}: más créditos que el plan")

    for plan in PlanEstudios.objects.all():
        obligatorias = sum(a.creditos for a in plan.asignaturas.filter(electiva=False))
        electivas = plan.asignaturas.filter(electiva=True)
        total = obligatorias + (3 * electivas[0].creditos if electivas else 0)
        if total != plan.creditos_totales:
            errores.append(f"Créditos del plan {plan}: {total} en lugar de {plan.creditos_totales}")
    return errores
