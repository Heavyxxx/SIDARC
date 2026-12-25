"""Apartados de consulta del docente. Todo parte de sus propios grupos."""
from decimal import Decimal

from django.db.models import Count, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, render

from cuentas.permisos import solo_rol
from institucion import servicios as reglas
from oferta.models import EventoCalendario, Periodo, SesionHorario
from tramites import pdf
from trayectoria import servicios
from trayectoria.evaluacion import numero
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
    periodos = Periodo.objects.filter(grupos__in=propios.all(), inicio__lte=reglas.hoy()).distinct().order_by("-inicio")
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
    consulta = list(Calificacion.objects.filter(inscripcion__grupo=g, estado="cerrada").select_related(
        "inscripcion__inscripcion__alumno__usuario").order_by(
        "inscripcion__inscripcion__alumno__usuario__last_name"))
    for c in consulta:
        a = c.inscripcion.inscripcion.alumno
        resultado = "Acreditada" if c.acreditada else ("No acredita: asistencia" if c.por_asistencia else "No acreditada")
        filas.append([a.matricula, f"{a.usuario.last_name} {a.usuario.first_name}", "NP" if c.np else numero(c.final),
                      resultado])
    acreditan = sum(c.acreditada for c in consulta)
    notas = [c.final for c in consulta if not c.np and c.final is not None]
    promedio = f"{sum(notas) / len(notas):.2f}" if notas else "—"
    folio = f"ACTA-{g.periodo.clave}-{g.pk}"
    datos = pdf.generar(
        "Acta de calificaciones",
        [("Unidad de aprendizaje", g.asignatura), ("Grupo", g.clave), ("Periodo", g.periodo),
         ("Docente", request.user.get_full_name()), ("Unidad académica", g.oferta.unidad),
         ("Acta", "Cerrada")],
        [("cifras", [(len(consulta), "Alumnos"), (acreditan, "Acreditan"), (len(consulta) - acreditan, "No acreditan"),
                     (promedio, "Promedio del grupo")]),
         ("tabla", "", filas, [30, 76, 16, 44], {2})],
        folio, reglas.hoy())
    return _entrega(datos, pdf.nombre_archivo("Acta", g.clave, g.asignatura.clave, g.periodo.clave))


def _entrega(datos, nombre):
    respuesta = HttpResponse(datos, content_type="application/pdf")
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return respuesta


@solo_rol("docente")
def horario_pdf(request):
    periodo = _actual()
    sesiones = list(SesionHorario.objects.filter(grupo__docente=request.user.docente, grupo__periodo=periodo)
                    .select_related("grupo__asignatura", "grupo__oferta__unidad", "aula").order_by("hora_inicio", "dia"))
    docente = request.user.docente
    datos = pdf.generar(
        "Horario de clases",
        [("Docente", request.user.get_full_name()), ("Número", docente.numero), ("Periodo", periodo),
         ("Unidades académicas", ", ".join(str(u) for u in docente.unidades.all()))],
        [pdf.semana_pdf(sesiones, lambda s: f"Grupo {s.grupo.clave} · {'En línea' if s.en_linea else s.aula}")],
        f"HOR-{periodo}-{docente.numero}", reglas.hoy(), apaisado=True)
    return _entrega(datos, pdf.nombre_archivo("Horario", docente.numero, periodo))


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
