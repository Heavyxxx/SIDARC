"""Captura, cierre de actas y correcciones. Toda regla de calificación vive aquí."""
from datetime import timedelta
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal, InvalidOperation

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction

from cuentas.models import Alumno
from institucion import servicios as reglas
from institucion.models import Bitacora, Modalidad
from oferta.models import Grupo

from . import servicios
from .models import Calificacion, CorreccionCalificacion, InscripcionAsignatura, NotaRubro, Rubro

FINAL = "Calificación final"
DOCENTE = "Evaluación del docente"
PROTOTIPICO = "Problema prototípico"


def es_por_modulos(grupo):
    return grupo.oferta.modalidad.esquema == Modalidad.Esquema.MODULOS


def rubros_para(grupo, captura=None):
    """Los rubros los fija el sistema; el docente solo captura."""
    if es_por_modulos(grupo):
        return [(f"Módulo {n}", reglas.valor(f"peso_modulo_{n}")) for n in (1, 2, 3)]
    if (captura or grupo.captura) == Grupo.Captura.DESGLOSE:
        pp = reglas.valor("peso_pp")
        return [(DOCENTE, 100 - pp), (PROTOTIPICO, pp)]
    return [(FINAL, Decimal(100))]


def crear_rubros(grupo):
    Rubro.objects.bulk_create(
        Rubro(grupo=grupo, nombre=n, peso=p, orden=i) for i, (n, p) in enumerate(rubros_para(grupo), 1) if p > 0
    )


def _exigir_docente(grupo, usuario):
    if usuario.pk != grupo.docente.usuario_id:
        raise ValidationError("Solo el docente del grupo puede hacer esto.")


def _exigir_abierta(grupo):
    if grupo.acta == Grupo.Acta.CERRADA:
        raise ValidationError("El acta ya está cerrada.")


@transaction.atomic
def cambiar_captura(grupo, captura, usuario):
    _exigir_docente(grupo, usuario)
    _exigir_abierta(grupo)
    if es_por_modulos(grupo) or captura not in Grupo.Captura.values:
        raise ValidationError("Esta forma de captura no está disponible.")
    if captura == grupo.captura:
        return
    if Calificacion.objects.filter(inscripcion__grupo=grupo).exists():
        raise ValidationError("Borra las calificaciones capturadas antes de cambiar la forma de captura.")
    grupo.captura = captura
    grupo.save(update_fields=["captura"])
    grupo.rubros.all().delete()
    crear_rubros(grupo)


def regla_redondeo():
    """(sin decimales, décima desde la que sube, aplica a reprobatorias, mínima aprobatoria)."""
    return (reglas.valor("redondear_entero") == 1, reglas.valor("redondeo_sube_desde"),
            reglas.valor("redondear_reprobatorias") == 1, reglas.valor("minima_aprobatoria"))


def redondear(total, regla=None):
    """8.6 sube a 9; 8.5 se queda en 8."""
    entero, desde, reprobatorias, minima = regla or regla_redondeo()
    if not entero:
        return total.quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    base = total.to_integral_value(rounding=ROUND_FLOOR)
    sube = total - base >= desde and (reprobatorias or total >= minima)
    return base + 1 if sube else base


def calcular_final(valores_y_pesos, regla=None):
    return redondear(sum(Decimal(v) * Decimal(p) for v, p in valores_y_pesos) / 100, regla)


def _exigir_iniciado(grupo):
    if grupo.periodo.inicio > reglas.hoy():
        raise ValidationError("Este periodo todavía no empieza.")


def leer_nota(dato):
    maximo = reglas.valor("escala_maxima")
    try:
        valor = Decimal(str(dato).strip().replace(",", "."))
        if not valor.is_finite() or not 0 <= valor <= maximo:
            raise InvalidOperation
    except InvalidOperation:
        raise ValidationError(f"Cada calificación va de 0 a {numero(maximo)}.")
    return valor.quantize(Decimal("0.01"))


@transaction.atomic
def calificar(inscripcion, notas, np=False):
    """Guarda un borrador. `notas` es {rubro_id: valor}. NP no lleva número."""
    _exigir_iniciado(inscripcion.grupo)
    calificacion, _ = Calificacion.objects.get_or_create(inscripcion=inscripcion)
    if calificacion.estado == Calificacion.Estado.CERRADA:
        raise ValidationError("El acta está cerrada: solicita una corrección.")
    rubros = list(inscripcion.grupo.rubros.all())
    valores = {}
    if not np:
        if not rubros or set(notas) != {r.pk for r in rubros}:
            raise ValidationError("Faltan calificaciones en esta fila.")
        valores = {k: leer_nota(v) for k, v in notas.items()}
    calificacion.notas.all().delete()
    NotaRubro.objects.bulk_create(
        NotaRubro(calificacion=calificacion, rubro_id=k, valor=v) for k, v in valores.items()
    )
    calificacion.np = np
    calificacion.final = None if np else calcular_final((valores[r.pk], r.peso) for r in rubros)
    calificacion.acreditada = False  # solo cuenta al cerrar el acta
    calificacion.save()
    return calificacion


def sin_asistencia(grupo):
    """Inscripciones que no llegan al mínimo (sin registros no se penaliza)."""
    if reglas.valor("asistencia_condiciona") != 1:
        return set()
    minima = reglas.valor("asistencia_minima")
    return {
        i.pk for i in servicios.con_asistencia(InscripcionAsignatura.objects.filter(grupo=grupo))
        if i.clases and i.presentes * 100 < minima * i.clases
    }


def _acredita(c):
    return not c.np and not c.por_asistencia and c.final >= reglas.valor("minima_aprobatoria")


def actualizar_estatus(alumno):
    if alumno.estatus in (Alumno.Estatus.REGULAR, Alumno.Estatus.ADEUDOS):
        nuevo = Alumno.Estatus.ADEUDOS if servicios.resumen(alumno)["adeudos"] else Alumno.Estatus.REGULAR
        if nuevo != alumno.estatus:
            alumno.estatus = nuevo
            alumno.save(update_fields=["estatus"])


@transaction.atomic
def reiniciar_acta(grupo, usuario):
    """Solo para demostrar: deja el acta abierta y sin calificaciones. En producción no existe."""
    _exigir_docente(grupo, usuario)
    if not settings.ACCESO_DEMO:
        raise ValidationError("El reinicio solo existe en modo demostración.")
    if not grupo.periodo.actual:
        raise ValidationError("Los periodos anteriores no se reinician: son el historial.")
    propias = Calificacion.objects.filter(inscripcion__grupo=grupo)
    total = propias.count()
    CorreccionCalificacion.objects.filter(calificacion__in=propias).delete()
    propias.delete()
    anterior = grupo.acta
    grupo.acta = Grupo.Acta.ABIERTA
    grupo.save(update_fields=["acta"])
    for i in grupo.inscritos.select_related("inscripcion__alumno"):
        actualizar_estatus(i.inscripcion.alumno)
    Bitacora.objects.create(usuario=usuario, unidad=grupo.oferta.unidad,
                            objeto=f"Acta {grupo.clave} {grupo.asignatura.clave}", accion="reinicio (demo)",
                            valor_anterior=f"{anterior}, {total} calificaciones", valor_nuevo="abierta, sin calificaciones")


def resumen_cierre(grupo):
    inscritos = list(grupo.inscritos.select_related("inscripcion__alumno__usuario", "calificacion"))
    faltan = [i for i in inscritos if not hasattr(i, "calificacion")]
    bajos = sin_asistencia(grupo)
    minima = reglas.valor("minima_aprobatoria")
    capturados = [i for i in inscritos if hasattr(i, "calificacion")]
    return {
        "inscritos": len(inscritos),
        "faltan": faltan,
        "np": sum(i.calificacion.np for i in capturados),
        "aprobados": sum(not i.calificacion.np and i.calificacion.final >= minima and i.pk not in bajos
                         for i in capturados),
        "reprobados": sum(not i.calificacion.np and i.calificacion.final < minima for i in capturados),
        "por_asistencia": [i for i in capturados if i.pk in bajos and not i.calificacion.np
                           and i.calificacion.final >= minima],
    }


@transaction.atomic
def cerrar_acta(grupo, usuario):
    grupo = Grupo.objects.select_for_update().get(pk=grupo.pk)
    _exigir_docente(grupo, usuario)
    _exigir_abierta(grupo)
    _exigir_iniciado(grupo)
    inscritos = list(grupo.inscritos.select_related("calificacion", "inscripcion__alumno__oferta__plan"))
    if not inscritos or any(not hasattr(i, "calificacion") for i in inscritos):
        raise ValidationError("Falta capturar a algún alumno (marca NP si no presentó).")
    bajos = sin_asistencia(grupo)
    for i in inscritos:
        c = i.calificacion
        c.por_asistencia = not c.np and i.pk in bajos
        c.acreditada = _acredita(c)
        c.estado = Calificacion.Estado.CERRADA
        c.save()
    grupo.acta = Grupo.Acta.CERRADA
    grupo.save(update_fields=["acta"])
    for i in inscritos:
        actualizar_estatus(i.inscripcion.alumno)
    Bitacora.objects.create(usuario=usuario, unidad=grupo.oferta.unidad, objeto=f"Acta {grupo.clave} {grupo.asignatura.clave}",
                            accion="cierre", valor_anterior="abierta", valor_nuevo="cerrada")


def numero(valor):
    """9.0 se escribe 9; 8.5 se queda como está."""
    return f"{valor.normalize():f}"


def _texto(c):
    return "NP" if c.np else numero(c.final)


@transaction.atomic
def solicitar_correccion(calificacion, notas, motivo, usuario):
    grupo = calificacion.inscripcion.grupo
    _exigir_docente(grupo, usuario)
    if calificacion.estado != Calificacion.Estado.CERRADA:
        raise ValidationError("El acta sigue abierta: corrige la captura directamente.")
    if calificacion.correcciones.filter(estado=CorreccionCalificacion.Estado.PENDIENTE).exists():
        raise ValidationError("Ya hay una corrección en revisión para este alumno.")
    if not motivo.strip():
        raise ValidationError("Escribe el motivo de la corrección.")
    rubros = list(grupo.rubros.all())
    if set(notas) != {r.pk for r in rubros}:
        raise ValidationError("Faltan calificaciones.")
    valores = {k: leer_nota(v) for k, v in notas.items()}
    return CorreccionCalificacion.objects.create(
        calificacion=calificacion, solicitante=usuario, motivo=motivo.strip(),
        notas={str(k): str(v) for k, v in valores.items()},
        final_anterior=calificacion.final,
        final_propuesta=calcular_final((valores[r.pk], r.peso) for r in rubros),
    )


@transaction.atomic
def resolver_correccion(correccion, aprobar, respuesta, usuario):
    correccion = CorreccionCalificacion.objects.select_for_update().get(pk=correccion.pk)
    c = correccion.calificacion
    alumno = c.inscripcion.inscripcion.alumno
    unidad = c.inscripcion.grupo.oferta.unidad
    if usuario.rol != "escolar" or not usuario.escolar.unidades.filter(pk=unidad.pk).exists():
        raise ValidationError("No tienes asignada esta unidad académica.")
    if correccion.estado != CorreccionCalificacion.Estado.PENDIENTE:
        raise ValidationError("Esta corrección ya fue resuelta.")
    anterior = _texto(c)
    if aprobar:
        c.notas.all().delete()
        NotaRubro.objects.bulk_create(
            NotaRubro(calificacion=c, rubro_id=int(k), valor=Decimal(v)) for k, v in correccion.notas.items()
        )
        c.np = False
        c.final = correccion.final_propuesta
        c.por_asistencia = c.inscripcion_id in sin_asistencia(c.inscripcion.grupo)
        c.acreditada = _acredita(c)
        c.save()
        actualizar_estatus(alumno)
    correccion.estado = "aprobada" if aprobar else "rechazada"
    correccion.resolutor = usuario
    correccion.respuesta = respuesta.strip()
    correccion.save()
    Bitacora.objects.create(usuario=usuario, unidad=unidad, objeto=f"Calificación {c.pk} ({alumno.matricula})",
                            accion=f"corrección {correccion.estado}", valor_anterior=anterior, valor_nuevo=_texto(c))


@transaction.atomic
def guardar_asistencia(grupo, fecha, presentes, usuario):
    """`presentes` son ids de inscripción; el resto del grupo queda ausente."""
    _exigir_docente(grupo, usuario)
    _exigir_abierta(grupo)
    if fecha not in fechas_de_clase(grupo):
        raise ValidationError("Ese día no hubo clase de este grupo.")
    from .models import Asistencia
    Asistencia.objects.filter(inscripcion__grupo=grupo, fecha=fecha).delete()
    Asistencia.objects.bulk_create(
        Asistencia(inscripcion=i, fecha=fecha, presente=i.pk in presentes) for i in grupo.inscritos.all()
    )


def fechas_de_clase(grupo):
    """Días de clase transcurridos, del más reciente al más antiguo."""
    dias = set(grupo.sesiones.values_list("dia", flat=True))
    fin = min(reglas.hoy(), grupo.periodo.fin_clases)
    total = (fin - grupo.periodo.inicio).days
    fechas = (grupo.periodo.inicio + timedelta(days=n) for n in range(total, -1, -1))
    return [f for f in fechas if f.weekday() in dias]
