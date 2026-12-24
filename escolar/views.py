from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect, render

from cuentas.models import Alumno
from cuentas.permisos import solo_rol
from institucion import servicios as reglas
from institucion.models import Bitacora, ParametroAcademico
from oferta.models import EventoCalendario, Grupo, Periodo
from tramites.models import MovimientoEscolar, SolicitudDocumento
from trayectoria import evaluacion
from trayectoria.models import CorreccionCalificacion


@solo_rol("escolar")
def inicio(request):
    # Todo se filtra por las unidades asignadas a esta persona.
    unidades = request.user.escolar.unidades.all()
    periodo = Periodo.objects.filter(actual=True).first()
    hoy = reglas.hoy()
    alumnos = Alumno.objects.filter(oferta__unidad__in=unidades)
    grupos = Grupo.objects.filter(periodo=periodo, oferta__unidad__in=unidades)
    conteo = dict(alumnos.values_list("estatus").annotate(n=Count("id")).order_by())
    estatus = [(etiqueta, conteo.get(clave, 0), clave) for clave, etiqueta in Alumno.Estatus.choices]
    por_unidad = unidades.annotate(
        alumnos_total=Count("ofertaacademica__alumnos", distinct=True),
        grupos_total=Count("ofertaacademica__grupos", filter=Q(ofertaacademica__grupos__periodo=periodo), distinct=True),
    )
    movimientos = (
        MovimientoEscolar.objects.filter(estado="pendiente", alumno__oferta__unidad__in=unidades)
        .select_related("alumno__usuario", "alumno__oferta__unidad")
        .order_by("solicitado")
    )
    minimo = reglas.valor("cupo_minimo_grupo")
    pequenos = (
        grupos.annotate(inscritos_total=Count("inscritos"))
        .filter(inscritos_total__lt=minimo)
        .select_related("asignatura", "oferta__unidad")
    )
    return render(request, "escolar/inicio.html", {
        "periodo": periodo,
        "unidades": por_unidad,
        "estatus": estatus,
        "total_alumnos": alumnos.count(),
        "total_grupos": grupos.count(),
        "actas_abiertas": grupos.filter(acta="abierta").count(),
        "movimientos": movimientos[:8],
        "total_movimientos": movimientos.count(),
        "pequenos": pequenos[:8],
        "minimo": minimo,
        "fechas": EventoCalendario.objects.filter(Q(unidad=None) | Q(unidad__in=unidades), fin__gte=hoy)[:4],
    })


@solo_rol("escolar")
def parametros(request):
    if not request.user.has_perm("institucion.editar_parametros"):
        raise PermissionDenied
    for clave, (nombre, inicial, minimo, maximo, pc, origen) in reglas.PARAMETROS.items():
        ParametroAcademico.objects.get_or_create(clave=clave, defaults={
            "nombre": nombre, "valor": inicial, "minimo": minimo, "maximo": maximo,
            "por_confirmar": pc, "origen": origen})
    registros = list(ParametroAcademico.objects.all())
    errores = []
    if request.method == "POST":
        nuevos = {}
        for p in registros:
            try:
                nuevo = Decimal(request.POST.get(p.clave, "").strip().replace(",", ".")).quantize(Decimal("0.01"))
                if not nuevo.is_finite() or not p.minimo <= nuevo <= p.maximo:
                    raise InvalidOperation
            except InvalidOperation:
                errores.append(f"{p.nombre}: escribe un número entre {p.minimo:g} y {p.maximo:g}.")
                continue
            nuevos[p.clave] = nuevo
        actuales = {p.clave: p.valor for p in registros}
        actuales.update(nuevos)
        if not errores and sum(actuales[f"peso_modulo_{n}"] for n in (1, 2, 3)) != 100:
            errores.append("Los pesos de los tres módulos deben sumar 100.")
        for clave in ("redondear_entero", "asistencia_condiciona"):
            if not errores and actuales[clave] not in (0, 1):
                errores.append(f"{next(p.nombre for p in registros if p.clave == clave)}: solo 0 o 1.")
        if not errores:
            with transaction.atomic():
                for p in registros:
                    if nuevos[p.clave] != p.valor:
                        Bitacora.objects.create(
                            usuario=request.user, objeto=f"Parámetro {p.clave}", accion="cambio",
                            valor_anterior=str(p.valor), valor_nuevo=str(nuevos[p.clave]),
                        )
                        p.valor = nuevos[p.clave]
                        p.save()
            messages.success(request, "Parámetros guardados.")
            return redirect("escolar:parametros")
    for p in registros:
        p.mostrado = request.POST.get(p.clave) if errores else f"{p.valor.normalize():f}"
    return render(request, "escolar/parametros.html", {"parametros": registros, "errores": errores})


@solo_rol("escolar")
def correcciones(request):
    propias = CorreccionCalificacion.objects.filter(
        calificacion__inscripcion__grupo__oferta__unidad__in=request.user.escolar.unidades.all()
    ).select_related(
        "calificacion__inscripcion__grupo__asignatura", "calificacion__inscripcion__inscripcion__alumno__usuario",
        "solicitante",
    )
    if request.method == "POST":
        identificador = request.POST.get("id", "")
        correccion = get_object_or_404(propias, pk=identificador if identificador.isdigit() else 0)
        decision = request.POST.get("decision")
        respuesta = request.POST.get("respuesta", "")
        if decision not in ("aprobar", "rechazar") or (decision == "rechazar" and not respuesta.strip()):
            messages.error(request, "Para rechazar escribe el motivo.")
        else:
            try:
                evaluacion.resolver_correccion(correccion, decision == "aprobar", respuesta, request.user)
                messages.success(request, "Corrección resuelta y registrada en la bitácora.")
            except ValidationError as e:
                messages.error(request, e.message)
        return redirect("escolar:correcciones")
    return render(request, "escolar/correcciones.html", {
        "pendientes": propias.filter(estado="pendiente").order_by("creada"),
        "resueltas": propias.exclude(estado="pendiente").order_by("-creada")[:10],
    })


@solo_rol("escolar")
def solicitudes(request):
    propias = SolicitudDocumento.objects.filter(
        alumno__oferta__unidad__in=request.user.escolar.unidades.all()
    ).select_related("alumno__usuario", "alumno__oferta__unidad")
    if request.method == "POST":
        identificador = request.POST.get("id", "")
        solicitud = get_object_or_404(propias, pk=identificador if identificador.isdigit() else 0, estado="pendiente")
        decision = request.POST.get("decision")
        respuesta = request.POST.get("respuesta", "").strip()[:300]
        if decision not in ("lista", "rechazada") or (decision == "rechazada" and not respuesta):
            messages.error(request, "Para rechazar escribe el motivo.")
        else:
            with transaction.atomic():
                solicitud.estado, solicitud.respuesta, solicitud.resuelto = decision, respuesta, reglas.hoy()
                solicitud.save()
                Bitacora.objects.create(usuario=request.user, unidad=solicitud.alumno.oferta.unidad,
                                        objeto=f"Solicitud de documento {solicitud.pk}",
                                        accion="resolvió", valor_anterior="pendiente", valor_nuevo=decision)
            messages.success(request, "Solicitud resuelta. El alumno ya puede verla.")
        return redirect("escolar:solicitudes")
    return render(request, "escolar/solicitudes.html", {
        "pendientes": propias.filter(estado="pendiente").order_by("solicitado", "pk"),
        "resueltas": propias.exclude(estado="pendiente")[:10],
    })
