"""Apartados de gestión de control escolar. Todo se limita a las unidades asignadas."""
import csv
from datetime import date, timedelta

from django.contrib import messages
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Avg, Count, Min, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render

from cuentas.models import Alumno, DatosEmergencia, Docente
from cuentas.permisos import solo_rol
from institucion import servicios as reglas
from institucion.models import Bitacora
from oferta.models import EventoCalendario, Grupo, Periodo
from tramites import movimientos as tramites_mov
from tramites.models import Aviso, Convocatoria, InscripcionEspecial, MovimientoEscolar
from trayectoria import servicios
from trayectoria.models import Calificacion, InscripcionPeriodo


def _unidades(request):
    return request.user.escolar.unidades.all()


def _actual():
    return Periodo.objects.filter(actual=True).first()


def _numero(texto):
    return int(texto) if str(texto).isdigit() else 0


def _anotar(request, unidad, objeto, accion, antes="", despues=""):
    Bitacora.objects.create(usuario=request.user, unidad=unidad, objeto=objeto[:120], accion=accion,
                            valor_anterior=antes, valor_nuevo=despues)


def _pagina(request, consulta, tam=25):
    pagina = Paginator(consulta, tam).get_page(request.GET.get("pagina"))
    filtros = request.GET.copy()
    filtros.pop("pagina", None)
    return pagina, filtros.urlencode()


# ---------- alumnos ----------

@solo_rol("escolar")
def alumnos(request):
    unidades = _unidades(request)
    lista = Alumno.objects.filter(oferta__unidad__in=unidades).select_related(
        "usuario", "oferta__unidad", "oferta__plan__licenciatura").order_by(
        "usuario__last_name", "usuario__first_name")
    q = request.GET.get("q", "").strip()[:60]
    unidad = request.GET.get("unidad", "")
    estatus = request.GET.get("estatus", "")
    for palabra in q.split():
        lista = lista.filter(Q(matricula__icontains=palabra) | Q(usuario__first_name__icontains=palabra)
                             | Q(usuario__last_name__icontains=palabra))
    if unidad.isdigit():
        lista = lista.filter(oferta__unidad_id=unidad)
    if estatus in Alumno.Estatus.values:
        lista = lista.filter(estatus=estatus)
    pagina, filtros = _pagina(request, lista)
    return render(request, "escolar/alumnos.html", {
        "pagina": pagina, "filtros": filtros, "q": q, "unidad": unidad, "estatus": estatus,
        "unidades": unidades, "estados": Alumno.Estatus.choices,
    })


@solo_rol("escolar")
def alumno(request, pk):
    a = get_object_or_404(
        Alumno.objects.filter(oferta__unidad__in=_unidades(request)).select_related(
            "usuario", "oferta__unidad", "oferta__plan__licenciatura", "oferta__turno", "modalidad", "ingreso"),
        pk=pk)
    if request.method == "POST":
        nuevo = request.POST.get("estatus", "")
        motivo = request.POST.get("motivo", "").strip()[:300]
        if nuevo not in Alumno.Estatus.values or nuevo == a.estatus or not motivo:
            messages.error(request, "Elige un estatus distinto y escribe el motivo.")
        else:
            with transaction.atomic():
                _anotar(request, a.oferta.unidad, f"Estatus de {a.matricula}", "cambio", a.estatus,
                        f"{nuevo} · {motivo}")
                a.estatus = nuevo
                a.save(update_fields=["estatus"])
            messages.success(request, "Estatus actualizado y registrado en la bitácora.")
        return redirect("escolar:alumno", pk=a.pk)
    periodos = {}
    for c in servicios.historial(a):
        periodos.setdefault(c.inscripcion.grupo.periodo.clave, []).append(c)
    actual = a.inscripciones.filter(periodo=_actual()).first()
    cursando = actual.asignaturas.select_related("grupo__asignatura", "grupo__docente__usuario") if actual else []
    medicos = request.user.has_perm("cuentas.ver_datos_medicos")
    return render(request, "escolar/alumno.html", {
        "a": a, "resumen": servicios.resumen(a), "periodos": list(periodos.items())[::-1],
        "inscripcion": actual, "cursando": cursando, "estados": Alumno.Estatus.choices,
        "movimientos": a.movimientos.order_by("-solicitado"), "solicitudes": a.solicitudes.all(),
        "ve_medicos": medicos,
        "emergencia": DatosEmergencia.objects.filter(alumno=a).first() if medicos else None,
    })


# ---------- docentes y grupos ----------

@solo_rol("escolar")
def docentes(request):
    unidades = _unidades(request)
    propios = Q(grupos__periodo=_actual(), grupos__oferta__unidad__in=unidades)
    lista = Docente.objects.filter(unidades__in=unidades).distinct().select_related("usuario").annotate(
        total=Count("grupos", filter=propios, distinct=True),
        abiertas=Count("grupos", filter=propios & Q(grupos__acta="abierta"), distinct=True),
    ).order_by("usuario__last_name", "usuario__first_name")
    q = request.GET.get("q", "").strip()[:60]
    for palabra in q.split():
        lista = lista.filter(Q(numero__icontains=palabra) | Q(usuario__first_name__icontains=palabra)
                             | Q(usuario__last_name__icontains=palabra))
    pagina, filtros = _pagina(request, lista)
    return render(request, "escolar/docentes.html", {"pagina": pagina, "filtros": filtros, "q": q,
                                                      "periodo": _actual()})


@solo_rol("escolar")
def grupos(request):
    unidades = _unidades(request)
    propios = Grupo.objects.filter(periodo=_actual(), oferta__unidad__in=unidades)
    if request.method == "POST":
        g = get_object_or_404(propios.select_related("oferta__unidad", "asignatura"),
                              pk=_numero(request.POST.get("id")))
        cupo = _numero(request.POST.get("cupo"))
        inscritos = g.inscritos.count()
        aula = g.sesiones.aggregate(m=Min("aula__capacidad"))["m"]
        if not cupo or cupo < inscritos:
            messages.error(request, f"{g.clave}: el cupo no puede ser menor que sus {inscritos} inscritos.")
        elif aula and cupo > aula:
            messages.error(request, f"{g.clave}: su aula solo admite {aula} personas.")
        elif cupo != g.cupo:
            with transaction.atomic():
                _anotar(request, g.oferta.unidad, f"Cupo {g.clave} {g.asignatura.clave}", "cambio",
                        str(g.cupo), str(cupo))
                g.cupo = cupo
                g.save(update_fields=["cupo"])
            messages.success(request, f"{g.clave}: cupo actualizado.")
        destino = request.get_full_path()
        return redirect(destino)
    lista = propios.select_related("asignatura", "oferta__unidad", "docente__usuario").annotate(
        total=Count("inscritos", distinct=True),
        capturadas=Count("inscritos__calificacion", distinct=True),
    ).order_by("oferta__unidad__nombre", "clave", "asignatura__clave")
    q = request.GET.get("q", "").strip()[:60]
    unidad = request.GET.get("unidad", "")
    acta = request.GET.get("acta", "")
    if q:
        lista = lista.filter(Q(clave__icontains=q) | Q(asignatura__nombre__icontains=q))
    if unidad.isdigit():
        lista = lista.filter(oferta__unidad_id=unidad)
    if acta in Grupo.Acta.values:
        lista = lista.filter(acta=acta)
    pagina, filtros = _pagina(request, lista)
    return render(request, "escolar/grupos.html", {
        "pagina": pagina, "filtros": filtros, "q": q, "unidad": unidad, "acta": acta,
        "unidades": unidades, "actas": Grupo.Acta.choices, "periodo": _actual(),
    })


# ---------- movimientos ----------

@solo_rol("escolar")
def movimientos(request):
    unidades = _unidades(request)
    # Resuelve la unidad de la que sale, aunque el cambio ya se haya aplicado.
    propios = MovimientoEscolar.objects.filter(
        Q(origen__unidad__in=unidades) | Q(origen=None, alumno__oferta__unidad__in=unidades)).select_related(
        "alumno__usuario", "alumno__oferta__unidad", "alumno__oferta__plan", "periodo", "origen__unidad",
        "origen__turno", "origen__plan__licenciatura", "destino__plan__licenciatura", "destino__unidad", "destino__modalidad",
        "destino__turno")
    if request.method == "POST":
        decision = request.POST.get("decision")
        respuesta = request.POST.get("respuesta", "").strip()[:300]
        try:
            with transaction.atomic():
                m = get_object_or_404(propios.select_for_update(of=("self",)),
                                      pk=_numero(request.POST.get("id")), estado="pendiente")
                if decision not in ("aprobado", "rechazado") or (decision == "rechazado" and not respuesta):
                    messages.error(request, "Para rechazar escribe el motivo.")
                    return redirect("escolar:movimientos")
                tramites_mov.resolver(m, decision, respuesta, request.user)
            messages.success(request, "Movimiento resuelto y registrado en la bitácora.")
        except ValidationError as e:
            messages.error(request, e.message)
        return redirect("escolar:movimientos")
    pendientes = list(propios.filter(estado="pendiente").order_by("solicitado", "pk"))
    for m in pendientes:
        r = servicios.resumen(m.alumno)
        m.promedio, m.adeudos = r["promedio"], len(r["adeudos"])
        m.semestre = tramites_mov.semestre_actual(m.alumno)
    return render(request, "escolar/movimientos.html", {
        "pendientes": pendientes,
        "resueltos": propios.exclude(estado="pendiente").order_by("-solicitado", "-pk")[:10],
    })


# ---------- convocatorias ----------

def _inscritos_en(c):
    """Quiénes entraron a una convocatoria, siempre de su unidad."""
    if c.tipo == "movimientos":
        filas = MovimientoEscolar.objects.filter(periodo=c.periodo, origen__unidad=c.unidad).select_related(
            "alumno__usuario").order_by("alumno__usuario__last_name")
        return [(m.alumno, f"{m.get_tipo_display()} · {m.get_estado_display()}") for m in filas]
    if c.tipo == "reinscripcion":
        filas = InscripcionPeriodo.objects.filter(periodo=c.periodo, alumno__oferta__unidad=c.unidad).select_related(
            "alumno__usuario").annotate(materias=Count("asignaturas")).order_by("alumno__usuario__last_name")
        return [(i.alumno, f"{i.semestre}º semestre · {i.materias} materias") for i in filas]
    filas = c.inscripciones.select_related("alumno__usuario", "asignatura", "curso").order_by(
        "alumno__usuario__last_name")
    return [(i.alumno, str(i.asignatura) if i.asignatura else f"{i.curso.nivel} · {i.curso.horario}") for i in filas]


@solo_rol("escolar")
def convocatorias(request):
    propias = Convocatoria.objects.filter(unidad__in=_unidades(request)).select_related("unidad", "periodo")
    if request.method == "POST":
        c = get_object_or_404(propias, pk=_numero(request.POST.get("id")))
        abre, cierra = _fecha(request.POST.get("abre", "")), _fecha(request.POST.get("cierra", ""))
        if request.POST.get("accion") == "cerrar":
            abre, cierra = min(c.abre, reglas.hoy() - timedelta(days=1)), reglas.hoy() - timedelta(days=1)
        elif request.POST.get("accion") == "abrir":
            abre, cierra = reglas.hoy(), max(c.cierra, reglas.hoy() + timedelta(days=7))
        if not abre or not cierra or cierra < abre:
            messages.error(request, "Revisa las fechas: el cierre no puede ser antes de la apertura.")
        elif (abre, cierra) != (c.abre, c.cierra):
            with transaction.atomic():
                _anotar(request, c.unidad, f"Convocatoria: {c.get_tipo_display()} {c.periodo}", "cambió fechas",
                        f"{c.abre} a {c.cierra}", f"{abre} a {cierra}")
                c.abre, c.cierra = abre, cierra
                c.save(update_fields=["abre", "cierra"])
            messages.success(request, f"{c.get_tipo_display()} en {c.unidad}: fechas actualizadas.")
        return redirect("escolar:convocatorias")
    hoy = reglas.hoy()
    orden = list(Convocatoria.Tipo.values)
    lista = sorted(propias, key=lambda c: (c.unidad.nombre, orden.index(c.tipo)))
    for c in lista:
        c.como = c.estado(hoy)
        c.total = len(_inscritos_en(c))
    elegida = next((c for c in lista if str(c.pk) == request.GET.get("ver")), None)
    return render(request, "escolar/convocatorias.html", {
        "convocatorias": lista, "elegida": elegida, "inscritos": _inscritos_en(elegida) if elegida else [],
    })


# ---------- calendario y avisos ----------

def _fecha(texto):
    try:
        return date.fromisoformat(texto)
    except ValueError:
        return None


@solo_rol("escolar")
def calendario(request):
    unidades = _unidades(request)
    general = request.user.has_perm("institucion.editar_parametros")
    periodo = _actual()
    if request.method == "POST":
        if "borrar" in request.POST:
            # Las fechas de toda la universidad no se borran desde aquí.
            e = get_object_or_404(EventoCalendario, pk=_numero(request.POST["borrar"]), unidad__in=unidades)
            _anotar(request, e.unidad, f"Fecha: {e.titulo}", "eliminó", f"{e.inicio} a {e.fin}")
            e.delete()
            messages.success(request, "Fecha eliminada.")
            return redirect("escolar:calendario")
        titulo = request.POST.get("titulo", "").strip()[:120]
        inicio = _fecha(request.POST.get("inicio", ""))
        fin = _fecha(request.POST.get("fin", "")) or inicio
        elegida = request.POST.get("unidad", "")
        unidad = unidades.filter(pk=_numero(elegida)).first()
        if not titulo or not inicio or fin < inicio or not (unidad or (elegida == "todas" and general)):
            messages.error(request, "Escribe el nombre, una fecha válida y a quién aplica.")
        else:
            EventoCalendario.objects.create(periodo=periodo, unidad=unidad, titulo=titulo, inicio=inicio, fin=fin)
            _anotar(request, unidad, f"Fecha: {titulo}", "publicó", despues=f"{inicio} a {fin}")
            messages.success(request, "Fecha publicada en el calendario.")
        return redirect("escolar:calendario")
    eventos = EventoCalendario.objects.filter(
        Q(unidad=None) | Q(unidad__in=unidades), fin__gte=reglas.hoy()).select_related("unidad", "periodo")
    return render(request, "escolar/calendario.html", {
        "eventos": eventos, "unidades": unidades, "general": general, "hoy": reglas.hoy(),
    })


DIRIGIDO = [("", "Alumnos y docentes"), ("alumno", "Solo alumnos"), ("docente", "Solo docentes")]


@solo_rol("escolar")
def avisos(request):
    unidades = _unidades(request)
    propios = Aviso.objects.filter(autor=request.user, grupo=None, unidad__in=unidades)
    if request.method == "POST":
        if "borrar" in request.POST:
            aviso = get_object_or_404(propios, pk=_numero(request.POST["borrar"]))
            _anotar(request, aviso.unidad, f"Aviso: {aviso.titulo}", "eliminó", aviso.cuerpo)
            aviso.delete()
            messages.success(request, "Aviso eliminado.")
            return redirect("escolar:avisos")
        titulo = request.POST.get("titulo", "").strip()[:120]
        cuerpo = request.POST.get("cuerpo", "").strip()[:1000]
        rol = request.POST.get("rol", "")
        elegida = request.POST.get("unidad", "")
        destinos = list(unidades) if elegida == "todas" else list(unidades.filter(pk=_numero(elegida)))
        if not titulo or not cuerpo or not destinos or rol not in dict(DIRIGIDO):
            messages.error(request, "Escribe título y mensaje, y elige a quién va.")
        else:
            with transaction.atomic():
                for u in destinos:
                    Aviso.objects.create(autor=request.user, titulo=titulo, cuerpo=cuerpo, publicado=reglas.hoy(),
                                         rol=rol, unidad=u)
                    _anotar(request, u, f"Aviso: {titulo}", "publicó", despues=dict(DIRIGIDO)[rol])
            messages.success(request, "Aviso publicado.")
        return redirect("escolar:avisos")
    return render(request, "escolar/avisos.html", {
        "unidades": unidades, "dirigido": DIRIGIDO,
        "enviados": propios.select_related("unidad").order_by("-publicado", "-pk")[:20],
    })


# ---------- reportes y bitácora ----------

def _indicadores(notas, *campos):
    filas = notas.values(*campos).annotate(
        total=Count("id"), acreditadas=Count("id", filter=Q(acreditada=True)),
        sin_presentar=Count("id", filter=Q(np=True)), promedio=Avg("final", filter=Q(np=False)),
    ).order_by(*campos)
    for f in filas:
        f["aprobacion"] = round(f["acreditadas"] * 100 / f["total"], 1)
        f["no"] = f["total"] - f["acreditadas"]
    return list(filas)


@solo_rol("escolar")
def reportes(request):
    notas = Calificacion.objects.filter(
        estado="cerrada", inscripcion__grupo__oferta__unidad__in=_unidades(request))
    periodos = list(Periodo.objects.filter(grupos__inscritos__calificacion__in=notas).distinct().order_by("-inicio"))
    # Por omisión, el último periodo terminado: el actual tiene actas a medias.
    pedido = request.GET.get("periodo")
    periodo = next((p for p in periodos if p.clave == pedido),
                   next((p for p in periodos if not p.actual), periodos[0] if periodos else None))
    notas = notas.filter(inscripcion__grupo__periodo=periodo)
    materia = "inscripcion__grupo__asignatura__nombre"
    materias = sorted(_indicadores(notas, materia), key=lambda f: (-f["no"], f[materia]))
    for f in materias:
        f["materia"] = f[materia]
    if request.GET.get("formato") == "csv" and periodo:
        respuesta = HttpResponse(content_type="text/csv; charset=utf-8")
        respuesta["Content-Disposition"] = f'attachment; filename="reporte-{periodo.clave}.csv"'
        respuesta.write("\ufeff")
        escritor = csv.writer(respuesta)
        escritor.writerow(["SIMULACIÓN, SIN VALIDEZ OFICIAL"])
        escritor.writerow(["Materia", "Calificaciones", "Acreditadas", "No acreditadas", "NP", "% aprobación",
                           "Promedio"])
        for f in materias:
            escritor.writerow([f["materia"], f["total"], f["acreditadas"], f["no"], f["sin_presentar"], f["aprobacion"],
                               f"{f['promedio']:.2f}" if f["promedio"] is not None else ""])
        return respuesta
    unidad = "inscripcion__grupo__oferta__unidad__nombre"
    por_unidad = _indicadores(notas, unidad)
    for f in por_unidad:
        f["unidad"] = f[unidad]
    return render(request, "escolar/reportes.html", {
        "periodos": periodos, "periodo": periodo, "por_unidad": por_unidad, "materias": materias[:12],
        "total_materias": len(materias),
    })


@solo_rol("escolar")
def bitacora(request):
    registros = Bitacora.objects.filter(
        Q(unidad__in=_unidades(request)) | Q(unidad=None, objeto__startswith="Parámetro")
    ).select_related("usuario", "unidad").order_by("-cuando", "-pk")
    pagina, filtros = _pagina(request, registros, 20)
    return render(request, "escolar/bitacora.html", {"pagina": pagina, "filtros": filtros})
