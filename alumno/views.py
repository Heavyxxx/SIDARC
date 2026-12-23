from django.db.models import Q
from django.shortcuts import render

from cuentas.permisos import solo_rol
from institucion import servicios as reglas
from oferta.agenda import agenda
from oferta.models import EventoCalendario, Grupo, Periodo
from tramites.models import Aviso
from trayectoria import servicios
from trayectoria.models import InscripcionAsignatura


@solo_rol("alumno")
def inicio(request):
    # Todo parte del alumno de la sesión: no se aceptan identificadores del navegador.
    alumno = request.user.alumno
    unidad = alumno.oferta.unidad
    hoy = reglas.hoy()
    periodo = Periodo.objects.filter(actual=True).first()
    inscripciones = InscripcionAsignatura.objects.filter(
        inscripcion__alumno=alumno, inscripcion__periodo=periodo
    ).select_related("grupo__asignatura", "grupo__docente__usuario", "inscripcion")
    grupos = Grupo.objects.filter(inscritos__in=inscripciones)

    minima = reglas.valor("asistencia_minima")
    materias = []
    for i in servicios.con_asistencia(inscripciones).order_by("grupo__asignatura__clave"):
        pct = servicios.porcentaje(i.presentes, i.clases)
        materias.append({"inscripcion": i, "asistencia": pct, "en_riesgo": pct is not None and pct < minima})

    resumen = servicios.resumen(alumno)
    pendientes = []
    for m in materias:
        if m["en_riesgo"]:
            pendientes.append(
                f"Asistencia de {m['asistencia']}% en {m['inscripcion'].grupo.asignatura}: el mínimo es {minima:.0f}%."
            )
    for a in resumen["adeudos"]:
        pendientes.append(f"Adeudas {a}.")
    for mov in alumno.movimientos.filter(estado="pendiente"):
        pendientes.append(f"Tu solicitud de {mov.get_tipo_display().lower()} está en revisión.")
    if alumno.estatus in ("inactivo", "baja_temporal", "baja_definitiva"):
        pendientes.append(f"Tu estatus es {alumno.get_estatus_display().lower()}: no tienes materias en este periodo.")

    avisos = Aviso.objects.filter(
        Q(rol="") | Q(rol="alumno"),
        Q(unidad=None) | Q(unidad=unidad),
        Q(grupo=None) | Q(grupo__in=grupos),
        publicado__lte=hoy,
    )[:4]
    fechas = EventoCalendario.objects.filter(Q(unidad=None) | Q(unidad=unidad), fin__gte=hoy)[:4]
    actual = inscripciones.first()
    return render(request, "alumno/inicio.html", {
        "alumno": alumno,
        "periodo": periodo,
        "semestre": actual.inscripcion.semestre if actual else None,
        "materias": materias,
        "resumen": resumen,
        "pendientes": pendientes,
        "avisos": avisos,
        "fechas": fechas,
        **agenda(grupos, hoy, reglas.ahora_hora()),
    })
