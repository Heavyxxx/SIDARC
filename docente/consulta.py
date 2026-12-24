"""Apartados de consulta del docente. Todo parte de sus propios grupos."""
from datetime import datetime
from decimal import Decimal

from django.db.models import Count, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, render

from cuentas.permisos import solo_rol
from institucion import servicios as reglas
from oferta.models import EventoCalendario, Periodo
from tramites import pdf
from trayectoria import servicios
from trayectoria.models import Calificacion, CorreccionCalificacion, InscripcionAsignatura


def _actual():
    return Periodo.objects.filter(actual=True).first()


@solo_rol("docente")
def seguimiento(request):
    """Quién necesita atención: asistencia bajo el mínimo, calificación no aprobatoria o NP."""
    grupos = request.user.docente.grupos.filter(periodo=_actual()).select_related("asignatura").order_by("clave")
    elegido = request.GET.get("grupo", "")
    revisados = grupos.filter(pk=elegido) if elegido.isdigit() else grupos
    minima = reglas.valor("asistencia_minima")
    aprobatoria = reglas.valor("minima_aprobatoria")
    consulta = servicios.con_asistencia(InscripcionAsignatura.objects.filter(grupo__in=revisados)).select_related(
        "grupo__asignatura", "inscripcion__alumno__usuario").order_by(
        "grupo__clave", "inscripcion__alumno__usuario__last_name")
    calificaciones = {c.inscripcion_id: c for c in Calificacion.objects.filter(inscripcion__grupo__in=revisados)}
    filas = []
    for i in consulta:
        pct = servicios.porcentaje(i.presentes, i.clases)
        c = calificaciones.get(i.pk)
        motivos = []
        if pct is not None and pct < minima:
            motivos.append("Asistencia baja")
        if c and c.np:
            motivos.append("No presentó")
        elif c and c.final is not None and c.final < aprobatoria:
            motivos.append("No aprobatoria")
        if motivos:
            filas.append({"i": i, "alumno": i.inscripcion.alumno, "asistencia": pct, "c": c, "motivos": motivos})
    return render(request, "docente/seguimiento.html", {
        "grupos": grupos, "elegido": elegido, "filas": filas, "minima": minima, "aprobatoria": aprobatoria,
    })


def _con_resumen(grupos):
    cerrada = Q(inscritos__calificacion__estado="cerrada")
    return grupos.select_related("asignatura", "periodo", "oferta__unidad").annotate(
        alumnos=Count("inscritos", distinct=True),
        capturadas=Count("inscritos__calificacion", distinct=True),
        aprobados=Count("inscritos__calificacion", filter=cerrada & Q(inscritos__calificacion__acreditada=True),
                        distinct=True),
    )


@solo_rol("docente")
def actas(request):
    propios = request.user.docente.grupos
    periodos = Periodo.objects.filter(grupos__in=propios.all()).distinct().order_by("-inicio")
    pedido = request.GET.get("periodo")
    periodo = next((p for p in periodos if p.clave == pedido), periodos.first())
    grupos = _con_resumen(propios.filter(periodo=periodo)).order_by("clave") if periodo else []
    return render(request, "docente/actas.html", {"periodos": periodos, "periodo": periodo, "grupos": grupos})


@solo_rol("docente")
def acta_pdf(request, pk):
    g = get_object_or_404(
        request.user.docente.grupos.select_related("asignatura", "periodo", "oferta__unidad"), pk=pk)
    if g.acta != "cerrada":
        raise Http404("El acta sigue abierta.")
    filas = [["Matrícula", "Nombre", "Final", "Resultado"]]
    consulta = Calificacion.objects.filter(inscripcion__grupo=g, estado="cerrada").select_related(
        "inscripcion__inscripcion__alumno__usuario").order_by(
        "inscripcion__inscripcion__alumno__usuario__last_name")
    for c in consulta:
        a = c.inscripcion.inscripcion.alumno
        final = "NP" if c.np else f"{c.final}"
        resultado = "Acreditada" if c.acreditada else ("Por asistencia" if c.por_asistencia else "No acreditada")
        filas.append([a.matricula, f"{a.usuario.last_name} {a.usuario.first_name}", final, resultado])
    folio = f"ACTA-{g.periodo.clave}-{g.pk}"
    datos = pdf.generar(
        "Acta de calificaciones",
        f"{g.asignatura} · Grupo {g.clave} · {g.oferta.unidad} · Periodo {g.periodo.clave}. "
        f"Docente: {request.user.get_full_name()}.",
        [("", filas, [32, 82, 20, 36])], folio, datetime.combine(reglas.hoy(), datetime.min.time()),
    )
    respuesta = HttpResponse(datos, content_type="application/pdf")
    respuesta["Content-Disposition"] = f'attachment; filename="{folio}.pdf"'
    return respuesta


@solo_rol("docente")
def correcciones(request):
    propias = CorreccionCalificacion.objects.filter(
        calificacion__inscripcion__grupo__docente=request.user.docente,
    ).select_related(
        "calificacion__inscripcion__grupo__asignatura", "calificacion__inscripcion__inscripcion__alumno__usuario",
    ).order_by("-creada")
    return render(request, "docente/correcciones.html", {"correcciones": propias})


@solo_rol("docente")
def calendario(request):
    unidades = request.user.docente.unidades.all()
    eventos = EventoCalendario.objects.filter(
        Q(unidad=None) | Q(unidad__in=unidades), fin__gte=reglas.hoy()).select_related("periodo", "unidad")
    return render(request, "docente/calendario.html", {"eventos": eventos})


@solo_rol("docente")
def perfil(request):
    docente = request.user.docente
    grupos = list(_con_resumen(docente.grupos.filter(periodo=_actual())).prefetch_related("sesiones"))
    minutos = sum(
        (s.hora_fin.hour * 60 + s.hora_fin.minute) - (s.hora_inicio.hour * 60 + s.hora_inicio.minute)
        for g in grupos for s in g.sesiones.all())
    return render(request, "docente/perfil.html", {
        "docente": docente, "periodo": _actual(), "grupos": grupos,
        "horas": Decimal(minutos) / 60, "alumnos": sum(g.alumnos for g in grupos),
    })
