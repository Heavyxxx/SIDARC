import csv
import random
from datetime import date

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from cuentas.permisos import solo_rol
from institucion import servicios as reglas
from oferta.agenda import agenda, semana
from oferta.models import EventoCalendario, Grupo, Periodo
from tramites.models import Aviso
from trayectoria import evaluacion, importar, servicios
from trayectoria.models import Asistencia, Calificacion, CorreccionCalificacion, InscripcionAsignatura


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
    ).order_by("-publicado", "-pk")[:4]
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


def _grupo(request, pk):
    """Un grupo ajeno no existe para este docente: 404."""
    return get_object_or_404(
        request.user.docente.grupos.select_related("asignatura", "periodo", "oferta__unidad", "oferta__modalidad"),
        pk=pk,
    )


def _inscritos(grupo):
    return grupo.inscritos.select_related("inscripcion__alumno__usuario").order_by(
        "inscripcion__alumno__usuario__last_name", "inscripcion__alumno__usuario__first_name"
    )


def _filas(grupo, rubros):
    consulta = servicios.con_asistencia(_inscritos(grupo))
    calificaciones = {
        c.inscripcion_id: c
        for c in Calificacion.objects.filter(inscripcion__grupo=grupo).prefetch_related("notas")
    }
    pendientes = {
        c.calificacion_id
        for c in CorreccionCalificacion.objects.filter(calificacion__inscripcion__grupo=grupo, estado="pendiente")
    }
    for i in consulta:
        c = calificaciones.get(i.pk)
        notas = {n.rubro_id: n.valor for n in c.notas.all()} if c else {}
        yield {
            "inscripcion": i,
            "alumno": i.inscripcion.alumno,
            "calificacion": c,
            "valores": [(r, f"{notas[r.pk].normalize():f}" if r.pk in notas else "") for r in rubros],
            "np": bool(c and c.np),
            "asistencia": servicios.porcentaje(i.presentes, i.clases),
            "en_revision": bool(c and c.pk in pendientes),
        }


@solo_rol("docente")
def grupos(request):
    periodo = Periodo.objects.filter(actual=True).first()
    lista = (request.user.docente.grupos.filter(periodo=periodo)
             .select_related("asignatura", "oferta__unidad", "oferta__modalidad")
             .annotate(alumnos=Count("inscritos", distinct=True),
                       capturadas=Count("inscritos__calificacion", distinct=True))
             .prefetch_related("sesiones").order_by("clave"))
    proximos = (request.user.docente.grupos.filter(periodo__inicio__gt=reglas.hoy())
                .select_related("asignatura", "periodo")
                .annotate(alumnos=Count("inscritos", distinct=True))
                .prefetch_related("sesiones").order_by("periodo__inicio", "clave"))
    return render(request, "docente/grupos.html", {"periodo": periodo, "grupos": lista, "proximos": proximos})


@solo_rol("docente")
def horario(request):
    periodo = Periodo.objects.filter(actual=True).first()
    propios = request.user.docente.grupos.filter(periodo=periodo)
    return render(request, "docente/horario.html", {"periodo": periodo, **semana(propios, reglas.hoy())})


@solo_rol("docente")
def grupo(request, pk):
    g = _grupo(request, pk)
    minima = reglas.valor("asistencia_minima")
    return render(request, "docente/grupo.html", {
        "grupo": g, "filas": list(_filas(g, list(g.rubros.all()))), "minima": minima, "pestana": "lista",
    })


@solo_rol("docente")
def asistencia(request, pk):
    g = _grupo(request, pk)
    fechas = evaluacion.fechas_de_clase(g)
    pedida = request.POST.get("fecha") or request.GET.get("fecha")
    fecha = next((f for f in fechas if f.isoformat() == pedida), fechas[0] if fechas else None)
    if request.method == "POST":
        try:
            elegida = date.fromisoformat(request.POST.get("fecha", ""))
            presentes = {int(x) for x in request.POST.getlist("presente")}
            evaluacion.guardar_asistencia(g, elegida, presentes, request.user)
        except (ValueError, ValidationError) as e:
            messages.error(request, getattr(e, "message", "No se pudo guardar la asistencia."))
        else:
            messages.success(request, "Asistencia guardada.")
        return redirect(f"{request.path}?fecha={fecha.isoformat() if fecha else ''}")
    previas = dict(Asistencia.objects.filter(inscripcion__grupo=g, fecha=fecha).values_list("inscripcion_id", "presente"))
    filas = [{"inscripcion": i, "alumno": i.inscripcion.alumno, "presente": previas.get(i.pk, True)}
             for i in _inscritos(g)]
    return render(request, "docente/asistencia.html", {
        "grupo": g, "filas": filas, "fechas": fechas, "fecha": fecha, "registrada": bool(previas),
        "pestana": "asistencia",
    })


@solo_rol("docente")
def captura(request, pk):
    g = _grupo(request, pk)
    if g.periodo.inicio > reglas.hoy():
        messages.error(request, "Este periodo todavía no empieza: por ahora solo puedes ver la lista.")
        return redirect("docente:grupo", pk=g.pk)
    errores = {}
    archivo = None
    if request.method == "POST" and g.acta == "abierta":
        accion = request.POST.get("accion")
        if accion == "archivo":
            try:
                archivo = _leer_archivo(request, g)
            except ValidationError as e:
                messages.error(request, e.message, extra_tags="vacio" if e.code == "vacio" else "")
                return redirect("docente:captura", pk=g.pk)
        elif accion == "forma":
            try:
                evaluacion.cambiar_captura(g, request.POST.get("captura"), request.user)
            except ValidationError as e:
                messages.error(request, e.message)
            return redirect("docente:captura", pk=g.pk)
        else:
            errores = _guardar_borrador(request, g)
        if accion != "archivo" and not errores:
            if accion == "cerrar":
                return redirect("docente:cerrar", pk=g.pk)
            messages.success(request, "Borrador guardado. Tus alumnos todavía no lo ven.")
            return redirect("docente:captura", pk=g.pk)
    rubros = list(g.rubros.all())
    filas = list(_filas(g, rubros))
    if errores:  # conserva lo tecleado
        for f in filas:
            i = f["inscripcion"].pk
            f["valores"] = [(r, request.POST.get(f"n_{i}_{r.pk}", "")) for r in rubros]
            f["np"] = f"np_{i}" in request.POST
            f["error"] = errores.get(i)
    if archivo:  # lo del archivo se muestra para revisar; todavía no está guardado
        for f in filas:
            dato = archivo["leidas"].get(f["inscripcion"].pk)
            if not dato:
                continue
            valores, np = dato
            f["valores"] = [(r, valores.get(r.pk, "")) for r in rubros]
            f["np"], f["importada"] = np, True
            if not np:
                try:
                    if not all(valores.values()):
                        raise ValidationError("Faltan calificaciones en esta fila.")
                    for v in valores.values():
                        evaluacion.leer_nota(v)
                except ValidationError as e:
                    f["error"] = e.message
        archivo["con_error"] = sum(bool(f.get("error")) for f in filas)
        archivo["sin_dato"] = len(filas) - len(archivo["leidas"])
    entero, desde, reprobatorias, minima = evaluacion.regla_redondeo()
    return render(request, "docente/captura.html", {
        "grupo": g, "rubros": rubros, "filas": filas, "errores": errores, "pestana": "captura",
        "por_modulos": evaluacion.es_por_modulos(g), "formas": Grupo.Captura.choices,
        "bloqueada": any(f["calificacion"] for f in filas),
        "demo": settings.ACCESO_DEMO,
        "reiniciable": settings.ACCESO_DEMO and g.periodo.actual and (
            g.acta == "cerrada" or any(f["calificacion"] for f in filas)),
        "escala": reglas.valor("escala_maxima"), "aprobatoria": minima, "archivo": archivo,
        "entero": entero, "desde": desde, "reprobatorias": reprobatorias,
    })


def _leer_archivo(request, grupo):
    subido = request.FILES.get("archivo")
    if not subido:
        raise ValidationError("Elige primero el archivo de Excel o CSV.")
    personas = [(i.pk, i.inscripcion.alumno.matricula,
                 f"{i.inscripcion.alumno.usuario.first_name} {i.inscripcion.alumno.usuario.last_name}")
                for i in _inscritos(grupo)]
    leidas, sueltas = importar.interpretar(importar.leer(subido), personas, list(grupo.rubros.all()))
    if not leidas:
        raise ValidationError("No encontré a ningún alumno de este grupo con calificación en el archivo.")
    return {"nombre": subido.name[:80], "leidas": leidas, "sueltas": sueltas[:8], "total_sueltas": len(sueltas)}


def _con_ejemplo(grupo, filas):
    """Rellena solo los huecos, siempre igual para el mismo grupo."""
    azar = random.Random(grupo.pk)

    def nota():
        return f"{azar.randint(65, 100) / 10:g}"

    return [(m, n, valores if np else [v or nota() for v in valores], np) for m, n, valores, np in filas]


@solo_rol("docente")
def plantilla(request, pk):
    g = _grupo(request, pk)
    rubros = list(g.rubros.all())
    filas = [(f["alumno"].matricula, f"{f['alumno'].usuario.last_name} {f['alumno'].usuario.first_name}",
              [v for _, v in f["valores"]], f["np"]) for f in sorted(
        _filas(g, rubros), key=lambda f: (f["alumno"].usuario.last_name, f["alumno"].usuario.first_name))]
    sufijo = ""
    if settings.ACCESO_DEMO and request.GET.get("ejemplo"):  # para probar la subida sin teclear
        filas, sufijo = _con_ejemplo(g, filas), "-ejemplo"
    datos = importar.plantilla(g, rubros, filas, int(reglas.valor("escala_maxima")))
    respuesta = HttpResponse(datos, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    respuesta["Content-Disposition"] = f'attachment; filename="calificaciones-{g.clave}-{g.asignatura.clave}{sufijo}.xlsx"'
    return respuesta


def _guardar_borrador(request, grupo):
    """Todo o nada: si una fila está mal, no se guarda ninguna."""
    rubros = list(grupo.rubros.all())
    errores = {}
    with transaction.atomic():
        for i in grupo.inscritos.all():
            np = f"np_{i.pk}" in request.POST
            notas = {r.pk: request.POST.get(f"n_{i.pk}_{r.pk}", "").strip() for r in rubros}
            if not np and not any(notas.values()):
                Calificacion.objects.filter(inscripcion=i, estado="borrador").delete()
                continue
            try:
                if not np and not all(notas.values()):
                    raise ValidationError("Faltan calificaciones en esta fila.")
                evaluacion.calificar(i, {} if np else notas, np=np)
            except ValidationError as e:
                errores[i.pk] = e.message
        if errores:
            transaction.set_rollback(True)
    return errores


@solo_rol("docente")
def cerrar(request, pk):
    g = _grupo(request, pk)
    if g.acta == "cerrada" or g.periodo.inicio > reglas.hoy():
        return redirect("docente:captura", pk=g.pk)
    if request.method == "POST":
        try:
            evaluacion.cerrar_acta(g, request.user)
        except ValidationError as e:
            messages.error(request, e.message)
            return redirect("docente:cerrar", pk=g.pk)
        messages.success(request, "Acta cerrada. Tus alumnos ya pueden ver su calificación.")
        return redirect("docente:captura", pk=g.pk)
    return render(request, "docente/cerrar.html", {
        "grupo": g, "r": evaluacion.resumen_cierre(g), "pestana": "captura",
        "asistencia_minima": reglas.valor("asistencia_minima"),
    })


@solo_rol("docente")
@require_POST
def reiniciar(request, pk):
    g = _grupo(request, pk)
    try:
        evaluacion.reiniciar_acta(g, request.user)
    except ValidationError as e:
        messages.error(request, e.message)
    else:
        messages.success(request, "Calificaciones reiniciadas. El acta está abierta otra vez.")
    return redirect("docente:captura", pk=g.pk)


@solo_rol("docente")
def lista_csv(request, pk):
    g = _grupo(request, pk)

    def limpio(texto):  # evita que Excel interprete un nombre como fórmula
        return f"'{texto}" if texto[:1] in "=+-@" else texto

    respuesta = HttpResponse(content_type="text/csv; charset=utf-8")
    respuesta["Content-Disposition"] = f'attachment; filename="lista-{g.clave}-{g.asignatura.clave}.csv"'
    respuesta.write("\ufeff")
    escritor = csv.writer(respuesta)
    escritor.writerow(["Matrícula", "Nombre"] + [r.nombre for r in g.rubros.all()])
    for i in _inscritos(g):
        a = i.inscripcion.alumno
        escritor.writerow([a.matricula, limpio(f"{a.usuario.last_name} {a.usuario.first_name}")])
    return respuesta


@solo_rol("docente")
def correccion(request, pk, inscripcion):
    g = _grupo(request, pk)
    c = get_object_or_404(Calificacion, inscripcion_id=inscripcion, inscripcion__grupo=g, estado="cerrada")
    rubros = list(g.rubros.all())
    error = None
    if request.method == "POST":
        try:
            evaluacion.solicitar_correccion(
                c, {r.pk: request.POST.get(f"r_{r.pk}", "") for r in rubros},
                request.POST.get("motivo", ""), request.user,
            )
        except ValidationError as e:
            error = e.message
        else:
            messages.success(request, "Solicitud enviada a control escolar.")
            return redirect("docente:captura", pk=g.pk)
    actuales = {n.rubro_id: n.valor for n in c.notas.all()}
    return render(request, "docente/correccion.html", {
        "grupo": g, "calificacion": c, "alumno": c.inscripcion.inscripcion.alumno, "error": error,
        "rubros": [(r, actuales.get(r.pk), request.POST.get(f"r_{r.pk}", "")) for r in rubros],
        "motivo": request.POST.get("motivo", ""), "historial": c.correcciones.order_by("-creada"),
        "pestana": "captura",
    })


@solo_rol("docente")
def avisos(request):
    periodo = Periodo.objects.filter(actual=True).first()
    propios = request.user.docente.grupos.filter(periodo=periodo).select_related("asignatura").order_by("clave")
    error = None
    if request.method == "POST":
        destino = propios.filter(pk=request.POST.get("grupo") or 0).first()
        titulo = request.POST.get("titulo", "").strip()[:120]
        cuerpo = request.POST.get("cuerpo", "").strip()[:1000]
        if destino and titulo and cuerpo:
            Aviso.objects.create(autor=request.user, titulo=titulo, cuerpo=cuerpo, publicado=reglas.hoy(), grupo=destino)
            messages.success(request, "Aviso publicado.")
            return redirect("docente:avisos")
        error = "Elige uno de tus grupos y escribe título y mensaje."
    return render(request, "docente/avisos.html", {
        "grupos": propios, "error": error,
        "enviados": Aviso.objects.filter(autor=request.user).select_related("grupo__asignatura").order_by("-publicado", "-pk"),
    })
