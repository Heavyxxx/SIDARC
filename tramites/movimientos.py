"""Movimientos escolares (Lineamientos de licenciatura 2025, arts. 45 a 59). Toda regla se valida aquí."""
import calendar

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count

from institucion import servicios as reglas
from institucion.models import Bitacora
from oferta.models import Grupo, OfertaAcademica, Periodo
from trayectoria import servicios

from . import inscripciones
from .models import MovimientoEscolar

PROMEDIO_CAMBIO_CARRERA = 8  # art. 51
MAXIMO_BAJAS = 2             # art. 55
CAMBIOS = inscripciones.CAMBIOS

# tipo, icono y para qué sirve. Recursamiento parcial no está: se elige al reinscribirse (art. 62).
CATALOGO = [
    ("cambio_grupo", "grupos", "Otro grupo de tu mismo turno"),
    ("cambio_turno", "horario", "Otro turno en tu sede"),
    ("cambio_unidad", "inicio", "Tu carrera en otra sede"),
    ("cambio_modalidad", "inscripcion", "Híbrida o a distancia"),
    ("cambio_carrera", "plan", "Otra carrera de la misma área"),
    ("recursamiento_total", "kardex", "Cursar de nuevo el semestre"),
    ("baja_temporal", "salir", "Pausar tus estudios hasta un año"),
    ("reincorporacion", "ok", "Volver después de una pausa"),
    ("baja_definitiva", "alerta", "Dejar la universidad"),
]
TIPOS = [t for t, _, _ in CATALOGO]


def semestre_actual(alumno):
    return inscripciones.semestre_siguiente(alumno, sin_movimientos=True) - 1


def _limite_baja(periodo):
    """Un mes contado desde que empieza el semestre (art. 54)."""
    d = periodo.inicio
    anio, mes = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    return d.replace(year=anio, month=mes, day=min(d.day, calendar.monthrange(anio, mes)[1]))


def destinos(alumno, tipo):
    """Los grupos del siguiente periodo a los que podría moverse, con su cupo."""
    siguiente = inscripciones.periodo_siguiente()
    if tipo not in CAMBIOS or not siguiente:
        return []
    propia = alumno.oferta
    carrera = propia.plan.licenciatura
    ofertas = OfertaAcademica.objects.select_related("plan__licenciatura", "unidad", "modalidad", "turno")
    if tipo == "cambio_grupo":
        ofertas = ofertas.filter(pk=propia.pk)
    elif tipo == "cambio_turno":
        ofertas = ofertas.filter(plan=propia.plan, unidad=propia.unidad, modalidad=propia.modalidad).exclude(turno=propia.turno)
    elif tipo == "cambio_unidad":
        ofertas = ofertas.filter(plan=propia.plan, modalidad=propia.modalidad).exclude(unidad=propia.unidad)
    elif tipo == "cambio_modalidad":
        ofertas = ofertas.filter(plan__licenciatura=carrera).exclude(modalidad=propia.modalidad)
    else:
        ofertas = ofertas.filter(plan__licenciatura__area=carrera.area).exclude(plan__licenciatura=carrera)
    # Quien cambia de carrera empieza en primer semestre (art. 53).
    semestre = 1 if tipo == "cambio_carrera" else inscripciones.semestre_siguiente(alumno, sin_movimientos=True)
    lista = []
    for o in ofertas.order_by("plan__licenciatura__nombre", "unidad__nombre", "turno__hora_inicio"):
        secciones = {}
        for g in (Grupo.objects.filter(periodo=siguiente, oferta=o, asignatura__semestre=semestre)
                  .exclude(clave__endswith=inscripciones.RECURSAMIENTO)
                  .annotate(total=Count("inscritos")).prefetch_related("sesiones").order_by("clave")):
            secciones.setdefault(g.clave, []).append(g)
        claves = list(secciones)
        if tipo == "cambio_grupo":
            claves = claves[1:]  # el primero es el que ya le toca
        for clave in claves:
            grupos = secciones[clave]
            horas = [s.hora_inicio for g in grupos for s in g.sesiones.all()]
            fin = [s.hora_fin for g in grupos for s in g.sesiones.all()]
            if not horas:
                continue
            titulo = {"cambio_grupo": f"Grupo {clave}", "cambio_turno": f"Turno {o.turno.nombre.lower()}",
                      "cambio_unidad": o.unidad.nombre, "cambio_modalidad": o.modalidad.nombre,
                      "cambio_carrera": o.plan.licenciatura.nombre}[tipo]
            lugar = o.unidad.nombre if tipo in ("cambio_modalidad", "cambio_carrera") else f"Grupo {clave}"
            lista.append({
                "valor": f"{o.pk}:{clave}", "oferta": o, "clave": clave, "titulo": titulo,
                "detalle": f"{lugar} · {min(horas):%H:%M} a {max(fin):%H:%M}",
                "libres": max(min(g.cupo - g.total for g in grupos), 0),
            })
    return lista


def requisitos(alumno, tipo, opciones=None):
    """[(texto, se cumple)] para la pantalla; las mismas se exigen al enviar."""
    hoy = reglas.hoy()
    actual = Periodo.objects.get(actual=True)
    semestre = semestre_actual(alumno)
    estatus = alumno.get_estatus_display().lower()
    c = inscripciones.convocatoria(alumno, "movimientos")
    lista = [("El trámite de movimientos está abierto", bool(c and c.estado(hoy) == "abierta"))]
    if tipo == "baja_temporal":
        limite = _limite_baja(actual)
        lista = [(f"Se pide en el primer mes del semestre (hasta el {limite.day}/{limite.month})",
                  actual.inicio <= hoy <= limite)]
        previas = alumno.movimientos.filter(tipo="baja_temporal", estado="aprobado").count()
        lista.append((f"Llevas {previas} de {MAXIMO_BAJAS} bajas temporales", previas < MAXIMO_BAJAS))
    if tipo == "reincorporacion":
        lista.append((f"Estás en baja temporal o inactivo (tu estatus es {estatus})",
                      alumno.estatus in ("baja_temporal", "inactivo")))
    else:
        if tipo != "recursamiento_total":
            lista.append((f"A partir del tercer semestre (vas en el {semestre}º)", semestre >= 3))
        if tipo == "baja_definitiva":
            lista.append(("Sigues inscrito en la universidad", alumno.estatus not in ("baja_definitiva", "egresado")))
        elif tipo == "cambio_carrera":
            promedio = servicios.resumen(alumno)["promedio"]
            lista.append((f"Ser estudiante regular (estás {estatus})", alumno.estatus == "regular"))
            lista.append((f"Promedio de {PROMEDIO_CAMBIO_CARRERA} o más (tienes {promedio or 'sin dato'})",
                          bool(promedio and promedio >= PROMEDIO_CAMBIO_CARRERA)))
        else:
            lista.append((f"Tu estatus permite pedirlo ({estatus})", alumno.estatus in inscripciones.ACTIVOS))
    if tipo == "recursamiento_total":
        lista.append(("Tienes materias sin acreditar", bool(servicios.resumen(alumno)["adeudos"])))
    if tipo in CAMBIOS:
        opciones = destinos(alumno, tipo) if opciones is None else opciones
        lista.append(("Hay un grupo con lugar para el siguiente periodo", any(o["libres"] for o in opciones)))
    if _repetida(alumno, tipo):
        lista.append(("Ya tienes una solicitud de cambio para este periodo" if tipo in CAMBIOS
                      else "Ya enviaste esta solicitud", False))
    return lista


def _repetida(alumno, tipo):
    """Un solo cambio por periodo (POR CONFIRMAR) y una solicitud en revisión por tipo."""
    if tipo in CAMBIOS:
        return alumno.movimientos.filter(tipo__in=CAMBIOS, estado__in=("pendiente", "aprobado"),
                                         periodo=inscripciones.periodo_siguiente()).exists()
    return alumno.movimientos.filter(tipo=tipo, estado="pendiente").exists()


@transaction.atomic
def solicitar(alumno, tipo, destino, motivo, usuario):
    if tipo not in TIPOS:
        raise ValidationError("Ese movimiento no existe.")
    type(alumno).objects.select_for_update().get(pk=alumno.pk)  # una solicitud a la vez
    opciones = destinos(alumno, tipo)
    faltan = [texto for texto, ok in requisitos(alumno, tipo, opciones) if not ok]
    if faltan:
        raise ValidationError(f"No cumples un requisito: {faltan[0]}.")
    motivo = motivo.strip()
    if not 10 <= len(motivo) <= 500:
        raise ValidationError("Explica tu motivo en 10 a 500 caracteres.")
    elegido = None
    if tipo in CAMBIOS:
        elegido = next((o for o in opciones if o["valor"] == destino and o["libres"]), None)
        if not elegido:
            raise ValidationError("Elige una de las opciones con lugar.")
    bajas = tipo in ("baja_temporal", "baja_definitiva")
    periodo = Periodo.objects.get(actual=True) if bajas else inscripciones.periodo_siguiente()
    if not periodo:
        raise ValidationError("Todavía no hay un siguiente periodo publicado.")
    m = MovimientoEscolar.objects.create(
        alumno=alumno, periodo=periodo, tipo=tipo, motivo=motivo, solicitado=reglas.hoy(), origen=alumno.oferta,
        destino=elegido["oferta"] if elegido else None, grupo_destino=elegido["clave"] if elegido else "")
    Bitacora.objects.create(usuario=usuario, unidad=alumno.oferta.unidad, objeto=f"Alumno {alumno.matricula}",
                            accion="solicitó movimiento", valor_nuevo=m.resumen())
    return m


@transaction.atomic
def cancelar(alumno, pk, usuario):
    m = alumno.movimientos.filter(pk=pk, estado="pendiente").first()
    if not m:
        raise ValidationError("Solo puedes cancelar una solicitud en revisión.")
    Bitacora.objects.create(usuario=usuario, unidad=alumno.oferta.unidad, objeto=f"Alumno {alumno.matricula}",
                            accion="canceló movimiento", valor_anterior=m.resumen())
    m.delete()


def resolver(m, decision, respuesta, usuario):
    """Se llama dentro de una transacción. Aprueba o rechaza y aplica el efecto."""
    alumno = m.alumno
    if decision == "aprobado" and m.destino_id:
        for g in Grupo.objects.filter(periodo=m.periodo, oferta=m.destino, clave=m.grupo_destino).annotate(total=Count("inscritos")):
            if g.total >= g.cupo:
                raise ValidationError(f"Ya no hay lugar en el grupo {g.clave}: no se puede aprobar (art. 50).")
    m.estado, m.respuesta, m.resuelto = decision, respuesta, reglas.hoy()
    m.save(update_fields=["estado", "respuesta", "resuelto"])
    unidad = (m.origen or alumno.oferta).unidad

    def anotar(objeto, accion, antes, despues):
        Bitacora.objects.create(usuario=usuario, unidad=unidad, objeto=objeto, accion=accion,
                                valor_anterior=antes, valor_nuevo=despues)

    anotar(f"Movimiento {m.pk} ({alumno.matricula})", "resolvió", "pendiente",
           f"{decision} · {respuesta}" if respuesta else decision)
    if decision != "aprobado":
        return
    estatus = {"baja_temporal": "baja_temporal", "baja_definitiva": "baja_definitiva",
               "reincorporacion": "regular"}.get(m.tipo)
    if estatus:
        anotar(f"Estatus de {alumno.matricula}", "cambio", alumno.estatus, estatus)
        alumno.estatus = estatus
        alumno.save(update_fields=["estatus"])
    # Si ya se había reinscrito, su carga del siguiente periodo se ajusta.
    inscripcion = inscripciones.reinscripcion_de(alumno)
    if not inscripcion:
        return
    if m.tipo in ("baja_temporal", "baja_definitiva"):
        inscripcion.delete()
    elif m.tipo in CAMBIOS or m.tipo == "recursamiento_total":
        inscripciones.rehacer(alumno, inscripcion)
    else:
        return
    alumno.documentos.filter(tipo__startswith="reinscripcion").delete()
    anotar(f"Alumno {alumno.matricula}", "ajustó reinscripción", "", m.resumen())
