"""Coherencia de los datos. Devuelve una lista de problemas; vacía significa todo bien."""
from collections import defaultdict

from django.db.models import Count, F

from cuentas.models import Alumno
from institucion import servicios as reglas
from oferta.models import Grupo, Periodo, PlanEstudios, SesionHorario
from trayectoria import evaluacion, servicios
from trayectoria.models import Calificacion, InscripcionAsignatura, NotaRubro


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
    rubros_por_grupo = {}
    for g in Grupo.objects.select_related("oferta__modalidad").prefetch_related("rubros"):
        rubros = list(g.rubros.all())
        rubros_por_grupo[g.pk] = {r.pk for r in rubros}
        if sum(r.peso for r in rubros) != 100:
            errores.append(f"Los rubros no suman 100: grupo {g.pk}")
        if evaluacion.es_por_modulos(g) and len(rubros) != 3:
            errores.append(f"Grupo a distancia sin sus tres módulos: {g.pk}")
    redondear = reglas.valor("redondear_entero") == 1
    notas_de = defaultdict(list)
    for calificacion_id, rubro_id, valor, peso in NotaRubro.objects.values_list(
        "calificacion_id", "rubro_id", "valor", "rubro__peso"
    ):
        notas_de[calificacion_id].append((rubro_id, valor, peso))
    for c in Calificacion.objects.select_related("inscripcion__grupo__periodo"):
        notas = notas_de[c.pk]
        if c.np:
            if c.final is not None or notas or c.acreditada:
                errores.append(f"NP con número: calificación {c.pk}")
        elif {r for r, _, _ in notas} != rubros_por_grupo[c.inscripcion.grupo_id]:
            errores.append(f"Faltan o sobran rubros: calificación {c.pk}")
        elif c.final != evaluacion.calcular_final(((v, p) for _, v, p in notas), redondear):
            errores.append(f"Final que no cuadra con sus rubros: calificación {c.pk}")
        periodo = c.inscripcion.grupo.periodo
        if c.estado == "cerrada" and c.inscripcion.grupo.acta != "cerrada":
            errores.append(f"Calificación cerrada con acta abierta: {c.pk}")
        if periodo.inicio > actual.inicio:
            errores.append(f"Calificación en un periodo futuro: {c.pk}")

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
