from django.db.models import Count, Q
from django.shortcuts import render

from cuentas.permisos import solo_rol
from institucion import servicios as reglas
from oferta.agenda import agenda
from oferta.models import EventoCalendario, Periodo
from tramites.models import Aviso
from trayectoria import servicios
from trayectoria.models import InscripcionAsignatura


@solo_rol("docente")
def inicio(request):
    docente = request.user.docente
    hoy = reglas.hoy()
    periodo = Periodo.objects.filter(actual=True).first()
    grupos = docente.grupos.filter(periodo=periodo)
    actas = (
        grupos.filter(acta="abierta")
        .select_related("asignatura")
        .prefetch_related("rubros")
        .annotate(
            alumnos=Count("inscritos", distinct=True),
            capturadas=Count("inscritos__calificacion", distinct=True),
        )
    )
    minima = reglas.valor("asistencia_minima")
    riesgo = []
    consulta = servicios.con_asistencia(
        InscripcionAsignatura.objects.filter(grupo__in=grupos)
    ).select_related("grupo__asignatura", "inscripcion__alumno__usuario")
    for i in consulta:
        pct = servicios.porcentaje(i.presentes, i.clases)
        if pct is not None and pct < minima:
            riesgo.append({"inscripcion": i, "asistencia": pct})
    riesgo.sort(key=lambda r: r["asistencia"])

    unidades = docente.unidades.all()
    avisos = Aviso.objects.filter(
        Q(rol="") | Q(rol="docente"),
        Q(unidad=None) | Q(unidad__in=unidades),
        Q(grupo=None) | Q(grupo__in=grupos),
        publicado__lte=hoy,
    )[:4]
    fechas = EventoCalendario.objects.filter(Q(unidad=None) | Q(unidad__in=unidades), fin__gte=hoy)[:4]
    return render(request, "docente/inicio.html", {
        "docente": docente,
        "periodo": periodo,
        "actas": actas,
        "riesgo": riesgo[:10],
        "total_riesgo": len(riesgo),
        "minima": minima,
        "avisos": avisos,
        "fechas": fechas,
        **agenda(grupos, hoy, reglas.ahora_hora()),
    })
