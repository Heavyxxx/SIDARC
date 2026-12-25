from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST
from tramites.pdf import nombre_archivo

from cuentas.models import DatosEmergencia
from cuentas.permisos import solo_rol
from institucion import servicios as reglas
from institucion.models import Bitacora
from oferta.agenda import agenda, semana
from oferta.models import EventoCalendario, Grupo, Periodo
from tramites import documentos as papeles
from tramites import inscripciones as tramites
from tramites import movimientos as tramites_mov
from tramites.models import Aviso, Convocatoria, MovimientoEscolar, SolicitudDocumento
from trayectoria import servicios
from trayectoria.evaluacion import numero
from trayectoria.models import Calificacion, InscripcionAsignatura

from .forms import ContactoForm


def _mapa(alumno, inscripciones):
    """Estado de cada UCA del plan. Lo usan el mapa curricular y el bordado del inicio."""
    ultimo = {c.inscripcion.grupo.asignatura_id: c for c in servicios.historial(alumno)}
    en_curso = {i.grupo.asignatura_id for i in inscripciones}
    semestres, electivas = {}, []
    for a in alumno.oferta.plan.asignaturas.all():
        c = ultimo.get(a.pk)
        if c and c.acreditada:
            estado, texto = "lograda", numero(c.final)
        elif a.pk in en_curso:
            estado, texto = "curso", "En curso"
        elif c:
            estado, texto = "debe", "Por acreditar"
        else:
            estado, texto = "falta", "Pendiente"
        materia = {"asignatura": a, "estado": estado, "texto": texto}
        (electivas if a.electiva else semestres.setdefault(a.semestre, [])).append(materia)
    return sorted(semestres.items()), electivas


def _saludo(hora):
    if hora.hour < 12:
        return "Buenos días"
    return "Buenas tardes" if hora.hour < 19 else "Buenas noches"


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
    for doc in alumno.solicitudes.filter(estado="lista"):
        pendientes.append(f"{doc.get_tipo_display()}: ya puedes recogerlo en control escolar.")
    reinscripcion = tramites.convocatoria(alumno, "reinscripcion")
    if reinscripcion and reinscripcion.estado(hoy) == "abierta" and alumno.estatus in tramites.ACTIVOS:
        if not tramites.reinscripcion_de(alumno):
            pendientes.insert(0, f"Reinscríbete a {reinscripcion.periodo}: cierra el "
                                 f"{reinscripcion.cierra.day}/{reinscripcion.cierra.month}.")
    for mov in alumno.movimientos.filter(estado="pendiente"):
        pendientes.append(f"Tu solicitud de {mov.get_tipo_display().lower()} está en revisión.")
    if alumno.estatus in ("inactivo", "baja_temporal", "baja_definitiva"):
        pendientes.append(f"Tu estatus es {alumno.get_estatus_display().lower()}: no tienes materias en este periodo.")

    avisos = Aviso.objects.filter(
        Q(rol="") | Q(rol="alumno"),
        Q(unidad=None) | Q(unidad=unidad),
        Q(grupo=None) | Q(grupo__in=grupos),
        publicado__lte=hoy,
    ).order_by("-publicado", "-pk")[:4]
    fechas = EventoCalendario.objects.filter(Q(unidad=None) | Q(unidad=unidad), fin__gte=hoy)[:4]
    actual = inscripciones.first()
    ahora = reglas.ahora_hora()
    dia = agenda(grupos, hoy, ahora)
    for s in dia["clases_hoy"]:
        s.momento = "hecha" if s.hora_fin <= ahora else "ahora" if s.hora_inicio <= ahora else "luego"
    semestres, _ = _mapa(alumno, inscripciones)
    return render(request, "alumno/inicio.html", {
        "alumno": alumno,
        "periodo": periodo,
        "semestre": actual.inscripcion.semestre if actual else None,
        "materias": materias,
        "resumen": resumen,
        "pendientes": pendientes,
        "avisos": avisos,
        "fechas": fechas,
        "saludo": _saludo(ahora),
        "bordado": semestres,
        "manana": hoy + timedelta(days=1),
        **dia,
    })


def _actuales(alumno):
    periodo = Periodo.objects.filter(actual=True).first()
    inscripciones = InscripcionAsignatura.objects.filter(
        inscripcion__alumno=alumno, inscripcion__periodo=periodo
    ).select_related("grupo__asignatura", "grupo__docente__usuario", "grupo__oferta__modalidad")
    return periodo, inscripciones


@solo_rol("alumno")
def horario(request):
    periodo, inscripciones = _actuales(request.user.alumno)
    grupos = Grupo.objects.filter(inscritos__in=inscripciones)
    return render(request, "alumno/horario.html", {"periodo": periodo, **semana(grupos, reglas.hoy())})


@solo_rol("alumno")
def calificaciones(request):
    periodo, inscripciones = _actuales(request.user.alumno)
    materias = []
    consulta = (servicios.con_asistencia(inscripciones).order_by("grupo__asignatura__clave")
                .prefetch_related("grupo__rubros"))
    notas = {
        c.inscripcion_id: c for c in Calificacion.objects.filter(
            inscripcion__in=inscripciones, estado=Calificacion.Estado.CERRADA  # los borradores no se muestran
        ).prefetch_related("notas")
    }
    for i in consulta:
        c = notas.get(i.pk)
        valores = {n.rubro_id: n.valor for n in c.notas.all()} if c else {}
        materias.append({
            "inscripcion": i,
            "calificacion": c,
            "rubros": [(r, valores.get(r.pk)) for r in i.grupo.rubros.all()],
            "asistencia": servicios.porcentaje(i.presentes, i.clases),
        })
    return render(request, "alumno/calificaciones.html", {
        "hay_boleta": servicios.historial(request.user.alumno).exists(),
        "periodo": periodo,
        "materias": materias,
        "publicadas": len(notas),
        "minima": reglas.valor("minima_aprobatoria"),
        "asistencia_minima": reglas.valor("asistencia_minima"),
    })


@solo_rol("alumno")
def kardex(request):
    alumno = request.user.alumno
    periodos = {}
    for c in servicios.historial(alumno):
        periodos.setdefault(c.inscripcion.grupo.periodo, []).append(c)
    bloques = []
    for periodo, lista in periodos.items():
        numeros = [c.final for c in lista if not c.np]
        bloques.append({
            "periodo": periodo,
            "calificaciones": sorted(lista, key=lambda c: c.inscripcion.grupo.asignatura.clave),
            "promedio": sum(numeros) / len(numeros) if numeros else None,
            "creditos": sum(c.inscripcion.grupo.asignatura.creditos for c in lista if c.acreditada),
        })
    return render(request, "alumno/kardex.html", {
        "alumno": alumno, "bloques": bloques, "resumen": servicios.resumen(alumno),
    })


@solo_rol("alumno")
def plan(request):
    alumno = request.user.alumno
    _, inscripciones = _actuales(alumno)
    semestres, electivas = _mapa(alumno, inscripciones)
    return render(request, "alumno/plan.html", {
        "alumno": alumno, "semestres": semestres, "electivas": electivas,
        "resumen": servicios.resumen(alumno),
    })


@solo_rol("alumno")
def perfil(request):
    alumno = request.user.alumno
    datos = DatosEmergencia.objects.filter(alumno=alumno).first() or DatosEmergencia(alumno=alumno)
    form = ContactoForm(request.POST or None, instance=datos, initial={"telefono_propio": alumno.telefono})
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            form.save()
            alumno.telefono = form.cleaned_data["telefono_propio"]
            alumno.save(update_fields=["telefono"])
            # Sin valores: los datos médicos no se copian a la bitácora.
            Bitacora.objects.create(usuario=request.user, unidad=alumno.oferta.unidad, objeto=f"Alumno {alumno.matricula}",
                                    accion="actualizó contacto y emergencia")
        messages.success(request, "Tus datos se guardaron.")
        return redirect("alumno:perfil")
    return render(request, "alumno/perfil.html", {"alumno": alumno, "form": form})


def _emitidos(alumno):
    lista = list(alumno.documentos.exclude(archivo=None).defer("archivo")[:6])
    for d in lista:
        d.nombre = ("Comprobante de reinscripción" if d.tipo.startswith("reinscripcion")
                    else papeles.INMEDIATOS.get(d.tipo, ("", d.tipo, ""))[1])
    return lista


@solo_rol("alumno")
def documentos(request):
    alumno = request.user.alumno
    error, elegido, motivo = None, "", ""
    bloqueos = papeles.bloqueos_solicitud(alumno)
    if request.method == "POST":
        elegido = request.POST.get("tipo", "")
        motivo = request.POST.get("motivo", "").strip()[:300]
        if elegido not in SolicitudDocumento.Tipo.values or elegido in bloqueos or not motivo:
            error = "Elige el documento y escribe para qué lo necesitas."
        else:
            try:
                with transaction.atomic():
                    SolicitudDocumento.objects.create(alumno=alumno, tipo=elegido, motivo=motivo, solicitado=reglas.hoy())
            except IntegrityError:
                error = "Ya tienes una solicitud de ese documento en revisión."
            else:
                messages.success(request, "Solicitud enviada. Aquí verás en qué va.")
                return redirect("alumno:documentos")
    return render(request, "alumno/documentos.html", {
        "inmediatos": papeles.catalogo(alumno),
        "tipos": [(v, n) for v, n in SolicitudDocumento.Tipo.choices if v not in bloqueos],
        "bloqueados": [(n, bloqueos[v]) for v, n in SolicitudDocumento.Tipo.choices if v in bloqueos],
        "emitidos": _emitidos(alumno),
        "solicitudes": alumno.solicitudes.all()[:10],
        "error": error, "elegido": elegido, "motivo": motivo,
    })


@require_POST
@solo_rol("alumno")
def descargar(request):
    # El alumno sale de la sesión: no hay forma de pedir el documento de otra persona.
    alumno = request.user.alumno
    clave = request.POST.get("documento", "")
    if clave not in {d["clave"] for d in papeles.catalogo(alumno) if not d["motivo"]}:
        raise Http404
    nombre, pdf = papeles.emitir(alumno, clave, reglas.hoy())
    respuesta = HttpResponse(pdf, content_type="application/pdf")
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return respuesta


@solo_rol("alumno")
def documento(request, pk):
    """Vuelve a entregar la copia guardada; la de otra persona no existe para quien pregunta."""
    doc = get_object_or_404(request.user.alumno.documentos.exclude(archivo=None), pk=pk)
    respuesta = HttpResponse(bytes(doc.archivo), content_type="application/pdf")
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre_archivo(doc.tipo.replace("_", " "), request.user.alumno.matricula, doc.folio[-4:])}"'
    return respuesta


@solo_rol("alumno")
def inscripciones(request):
    # Como en todo lo del alumno, la persona sale de la sesión.
    alumno = request.user.alumno
    if request.method == "POST":
        _tramitar(request, alumno)
        accion = request.POST.get("accion")
        tipo = "reinscripcion" if accion in ("reinscribir", "deshacer") else request.POST.get("tipo", "")
        destino = reverse("alumno:inscripciones")
        return redirect(f"{destino}?ver={tipo}" if tipo in Convocatoria.Tipo.values else destino)
    hoy = reglas.hoy()
    abiertas = {}
    for tipo in ("reinscripcion", "extraordinario", "intersemestral", "ingles"):
        c = tramites.convocatoria(alumno, tipo)
        if c:
            estado = c.estado(hoy)
            abiertas[tipo] = {"c": c, "estado": estado, "abierta": estado == "abierta",
                              "dias": (c.cierra - hoy).days, "faltan": (c.abre - hoy).days}
    reinscripcion = tramites.reinscripcion_de(alumno)
    contexto = {"alumno": alumno, "ventanas": abiertas, "reinscripcion": reinscripcion,
                "demo": settings.ACCESO_DEMO, "activo": alumno.estatus in tramites.ACTIVOS}
    if reinscripcion:
        contexto["inscritas"] = (reinscripcion.asignaturas.select_related("grupo__asignatura", "grupo__docente__usuario")
                                 .prefetch_related("grupo__sesiones").order_by("grupo__asignatura__clave"))
    elif "reinscripcion" in abiertas:
        contexto["requisitos"] = tramites.requisitos(alumno)
        contexto["cumple"] = all(ok for _, ok in contexto["requisitos"])
        contexto.update(tramites.propuesta(alumno), semestre=tramites.semestre_siguiente(alumno),
                        maximo_recursar=int(reglas.valor("max_recursamiento_parcial")))
    for tipo in ("extraordinario", "intersemestral"):
        if tipo in abiertas:
            abiertas[tipo]["materias"] = tramites.adeudos_para(alumno, abiertas[tipo]["c"])
    if "ingles" in abiertas:
        c = abiertas["ingles"]["c"]
        abiertas["ingles"]["cursos"] = list(c.cursos.annotate(total=Count("inscritos")))
        for curso in abiertas["ingles"]["cursos"]:
            curso.libres = max(curso.cupo - curso.total, 0)
        abiertas["ingles"]["mio"] = alumno.especiales.filter(convocatoria=c).select_related("curso").first()
    ver = request.GET.get("ver")
    if ver in abiertas:  # una sola cosa a la vez
        contexto.update(ver=ver, ventana=abiertas[ver])
    return render(request, "alumno/inscripciones.html", contexto)


def _numero(texto):
    return int(texto) if str(texto).isdigit() else 0


def _tramitar(request, alumno):
    accion = request.POST.get("accion")
    try:
        if accion == "reinscribir":
            if not request.POST.get("confirmo"):
                raise ValidationError("Marca que revisaste tus materias antes de confirmar.")
            tramites.reinscribir(alumno, [_numero(x) for x in request.POST.getlist("recursar")], request.user)
            messages.success(request, "Reinscripción lista. Ya puedes descargar tu comprobante.")
        elif accion == "deshacer" and settings.ACCESO_DEMO:
            tramites.deshacer_reinscripcion(alumno, request.user)
            alumno.documentos.filter(tipo__startswith="reinscripcion").delete()
            messages.success(request, "Reinscripción deshecha: puedes volver a hacer el recorrido.")
        elif accion == "pedir":
            c = tramites.convocatoria(alumno, request.POST.get("tipo"))
            tramites.pedir(alumno, c, request.user, _numero(request.POST.get("asignatura")),
                           _numero(request.POST.get("curso")))
            messages.success(request, "Quedaste inscrito.")
        elif accion == "cancelar":
            tramites.cancelar(alumno, _numero(request.POST.get("id")), request.user)
            messages.success(request, "Inscripción cancelada.")
    except ValidationError as e:
        messages.error(request, e.message)


@solo_rol("alumno")
def comprobante(request):
    alumno = request.user.alumno
    inscripcion = tramites.reinscripcion_de(alumno)
    if not inscripcion:
        raise Http404
    nombre, pdf = papeles.comprobante_reinscripcion(alumno, inscripcion, reglas.hoy())
    respuesta = HttpResponse(pdf, content_type="application/pdf")
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    return respuesta


@solo_rol("alumno")
def movimientos(request):
    alumno = request.user.alumno
    demo = settings.ACCESO_DEMO
    if request.method == "POST":
        accion, tipo = request.POST.get("accion"), request.POST.get("tipo", "")
        destino = reverse("alumno:movimientos")
        try:
            if accion == "pedir":
                tramites_mov.solicitar(alumno, tipo, request.POST.get("destino", ""),
                                       request.POST.get("motivo", ""), request.user)
                messages.success(request, "Solicitud enviada a control escolar.")
            elif accion == "cancelar":
                tramites_mov.cancelar(alumno, _numero(request.POST.get("id")), request.user)
                messages.success(request, "Solicitud cancelada.")
            elif accion == "reiniciar" and demo:
                tramites.deshacer_reinscripcion(alumno, request.user)
                alumno.movimientos.all().delete()
                messages.success(request, "Solicitudes borradas: puedes volver a hacer el recorrido.")
        except ValidationError as e:
            messages.error(request, e.message)
            if accion == "pedir" and tipo in tramites_mov.TIPOS:
                destino = f"{destino}?tipo={tipo}"
        return redirect(destino)

    nombres = dict(MovimientoEscolar.Tipo.choices)
    elegido = request.GET.get("tipo")
    contexto = {"alumno": alumno, "demo": demo,
                "ventana": tramites.convocatoria(alumno, "movimientos"),
                "solicitudes": alumno.movimientos.select_related(
                    "destino__plan__licenciatura", "destino__unidad", "destino__modalidad", "destino__turno")
                .order_by("-solicitado", "-pk")}
    if elegido in tramites_mov.TIPOS:
        opciones = tramites_mov.destinos(alumno, elegido)
        requisitos = tramites_mov.requisitos(alumno, elegido, opciones)
        contexto.update(tipo=elegido, nombre=nombres[elegido], opciones=opciones, requisitos=requisitos,
                        cumple=all(ok for _, ok in requisitos), cambio=elegido in tramites_mov.CAMBIOS)
    else:
        catalogo = []
        for tipo, icono, para in tramites_mov.CATALOGO:
            disponible = all(ok for _, ok in tramites_mov.requisitos(alumno, tipo))
            catalogo.append({"tipo": tipo, "icono": icono, "para": para, "nombre": nombres[tipo],
                             "disponible": disponible})
        contexto["catalogo"] = sorted(catalogo, key=lambda x: not x["disponible"])
    return render(request, "alumno/movimientos.html", contexto)
