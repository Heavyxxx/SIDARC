"""Reinscripción y trámites por fechas. Toda regla se valida aquí, nunca solo en la pantalla."""
from django.core.exceptions import ValidationError
from django.db import transaction

from institucion import servicios as reglas
from institucion.models import Bitacora
from oferta.models import Grupo, Periodo
from trayectoria import servicios
from trayectoria.models import InscripcionAsignatura, InscripcionPeriodo

from .models import Convocatoria, CursoIngles, InscripcionEspecial

RECURSAMIENTO = "-REC"
ACTIVOS = ("regular", "adeudos")


def periodo_siguiente():
    actual = Periodo.objects.filter(actual=True).first()
    return Periodo.objects.filter(inicio__gt=actual.inicio).order_by("inicio").first() if actual else None


def convocatoria(alumno, tipo):
    """La abierta o la próxima; si ya pasaron todas, la última."""
    hoy = reglas.hoy()
    propias = Convocatoria.objects.filter(tipo=tipo, unidad=alumno.oferta.unidad).select_related("periodo")
    return propias.filter(cierra__gte=hoy).order_by("abre").first() or propias.order_by("-cierra").first()


def _exigir_abierta(c, alumno):
    if not c or c.unidad_id != alumno.oferta.unidad_id:
        raise ValidationError("Esa convocatoria no es de tu unidad académica.")
    if c.estado(reglas.hoy()) != "abierta":
        raise ValidationError("Esta convocatoria no está abierta.")
    if alumno.estatus not in ACTIVOS:
        raise ValidationError(f"Tu estatus es {alumno.get_estatus_display().lower()}: acude a control escolar.")


# ---------- reinscripción y recursamiento ----------

def semestre_siguiente(alumno):
    actual = Periodo.objects.get(actual=True)
    ultima = alumno.inscripciones.filter(periodo__inicio__lte=actual.inicio).order_by("-periodo__inicio").first()
    return ultima.semestre + 1 if ultima else 1


def reinscripcion_de(alumno):
    siguiente = periodo_siguiente()
    return alumno.inscripciones.filter(periodo=siguiente).first() if siguiente else None


def requisitos(alumno):
    """[(texto, se cumple)] para mostrarlos como lista de verificación."""
    adeudos = len(servicios.resumen(alumno)["adeudos"])
    maximo = int(reglas.valor("max_adeudos"))
    c = convocatoria(alumno, "reinscripcion")
    return [
        ("La reinscripción está abierta", bool(c and c.estado(reglas.hoy()) == "abierta")),
        (f"Tu estatus permite inscribirte ({alumno.get_estatus_display().lower()})", alumno.estatus in ACTIVOS),
        (f"Debes {adeudos} de un máximo de {maximo} materias", adeudos <= maximo),
        (f"Tu plan tiene {alumno.oferta.plan.semestres} semestres",
         semestre_siguiente(alumno) <= alumno.oferta.plan.semestres),
    ]


def _horas(grupo):
    return [(s.dia, s.hora_inicio, s.hora_fin) for s in grupo.sesiones.all()]


def _chocan(a, b):
    return any(d1 == d2 and i1 < f2 and i2 < f1 for d1, i1, f1 in _horas(a) for d2, i2, f2 in _horas(b))


def propuesta(alumno):
    """Las materias del semestre que sigue y lo que puede recursar."""
    siguiente = periodo_siguiente()
    if not siguiente:
        return {"periodo": None, "materias": [], "recursar": []}
    base = (Grupo.objects.filter(periodo=siguiente, oferta=alumno.oferta)
            .select_related("asignatura", "docente__usuario").prefetch_related("sesiones"))
    materias = list(base.filter(asignatura__semestre=semestre_siguiente(alumno))
                    .exclude(clave__endswith=RECURSAMIENTO).order_by("asignatura__clave"))
    recursar = []
    for g in base.filter(clave__endswith=RECURSAMIENTO,
                         asignatura__in=servicios.resumen(alumno)["adeudos"]).order_by("asignatura__clave"):
        veces = InscripcionAsignatura.objects.filter(
            inscripcion__alumno=alumno, grupo__asignatura=g.asignatura, tipo="recursamiento").count()
        choque = any(_chocan(g, m) for m in materias)
        lleno = g.inscritos.count() >= g.cupo
        motivo = ("Ya la recursaste dos veces." if veces >= 2 else "Choca con tu horario." if choque
                  else "Ya no hay lugar." if lleno else "")
        recursar.append({"grupo": g, "motivo": motivo})
    return {"periodo": siguiente, "materias": materias, "recursar": recursar}


@transaction.atomic
def reinscribir(alumno, ids_recursamiento, usuario):
    c = convocatoria(alumno, "reinscripcion")
    _exigir_abierta(c, alumno)
    alumno = type(alumno).objects.select_for_update().select_related("oferta__plan", "oferta__unidad").get(pk=alumno.pk)
    if reinscripcion_de(alumno):
        raise ValidationError("Ya estás reinscrito en el siguiente periodo.")
    if not all(cumple for _, cumple in requisitos(alumno)):
        raise ValidationError("Todavía no cumples los requisitos para reinscribirte.")
    p = propuesta(alumno)
    if not p["materias"]:
        raise ValidationError("Aún no hay grupos publicados para tu semestre.")
    disponibles = {r["grupo"].pk: r["grupo"] for r in p["recursar"] if not r["motivo"]}
    elegidos = set(ids_recursamiento)
    if elegidos - set(disponibles):
        raise ValidationError("Alguna materia a recursar ya no está disponible.")
    maximo = int(reglas.valor("max_recursamiento_parcial"))
    if len(elegidos) > maximo:
        raise ValidationError(f"Puedes agregar como máximo {maximo} materias en recursamiento.")
    extra = [disponibles[k] for k in elegidos]
    if any(_chocan(a, b) for n, a in enumerate(extra) for b in extra[n + 1:]):
        raise ValidationError("Las materias a recursar que elegiste chocan entre sí.")
    todos = p["materias"] + extra
    list(Grupo.objects.select_for_update().filter(pk__in=[g.pk for g in todos]))
    llenos = [g for g in todos if g.inscritos.count() >= g.cupo]
    if llenos:
        raise ValidationError(f"Ya no hay lugar en {llenos[0].asignatura}. Acude a control escolar.")
    inscripcion = InscripcionPeriodo.objects.create(
        alumno=alumno, periodo=p["periodo"], semestre=semestre_siguiente(alumno))
    InscripcionAsignatura.objects.bulk_create(
        InscripcionAsignatura(inscripcion=inscripcion, grupo=g,
                              tipo="recursamiento" if g.pk in elegidos else "ordinario") for g in todos)
    Bitacora.objects.create(usuario=usuario, unidad=alumno.oferta.unidad, objeto=f"Alumno {alumno.matricula}",
                            accion="reinscripción", valor_nuevo=f"{p['periodo']}: {len(todos)} materias")
    return inscripcion


@transaction.atomic
def deshacer_reinscripcion(alumno, usuario):
    """Solo para volver a demostrar el recorrido."""
    inscripcion = reinscripcion_de(alumno)
    if inscripcion:
        inscripcion.delete()
        Bitacora.objects.create(usuario=usuario, unidad=alumno.oferta.unidad, objeto=f"Alumno {alumno.matricula}",
                                accion="deshizo reinscripción (demo)")


# ---------- extraordinarios, intersemestrales e inglés ----------

def _maximo(tipo):
    return int(reglas.valor("max_extraordinarios" if tipo == "extraordinario" else "max_intersemestrales"))


def adeudos_para(alumno, c):
    """Cada materia que debe, con lo que ya pidió en esta convocatoria o en la otra vía."""
    pedidas = {i.asignatura_id: i for i in alumno.especiales.filter(
        convocatoria__periodo=c.periodo, asignatura__isnull=False).select_related("convocatoria")}
    return [{"asignatura": a, "inscripcion": pedidas.get(a.pk)} for a in servicios.resumen(alumno)["adeudos"]]


@transaction.atomic
def pedir(alumno, c, usuario, asignatura_id=None, curso_id=None):
    _exigir_abierta(c, alumno)
    type(alumno).objects.select_for_update().get(pk=alumno.pk)  # una solicitud a la vez
    if c.tipo == "ingles":
        curso = CursoIngles.objects.select_for_update().filter(pk=curso_id, convocatoria=c).first()
        if not curso:
            raise ValidationError("Elige uno de los grupos de inglés.")
        if alumno.especiales.filter(convocatoria=c).exists():
            raise ValidationError("Ya tienes un grupo de inglés. Cancélalo para elegir otro.")
        if curso.inscritos.count() >= curso.cupo:
            raise ValidationError("Ese grupo ya no tiene lugar.")
        datos, texto = {"curso": curso}, f"Inglés {curso.nivel}"
    elif c.tipo in ("extraordinario", "intersemestral"):
        fila = next((f for f in adeudos_para(alumno, c) if f["asignatura"].pk == asignatura_id), None)
        if not fila:
            raise ValidationError("Solo puedes pedirlo para una materia que debas.")
        if fila["inscripcion"]:
            raise ValidationError("Ya la tienes pedida como "
                                  f"{fila['inscripcion'].convocatoria.get_tipo_display().lower()}.")
        if alumno.especiales.filter(convocatoria=c).count() >= _maximo(c.tipo):
            raise ValidationError(f"El máximo en esta convocatoria es {_maximo(c.tipo)}.")
        datos, texto = {"asignatura": fila["asignatura"]}, str(fila["asignatura"])
    else:
        raise ValidationError("Este trámite no se pide así.")
    nueva = InscripcionEspecial.objects.create(alumno=alumno, convocatoria=c, creada=reglas.hoy(), **datos)
    Bitacora.objects.create(usuario=usuario, unidad=c.unidad, objeto=f"Alumno {alumno.matricula}",
                            accion=f"pidió {c.tipo}", valor_nuevo=texto)
    return nueva


@transaction.atomic
def cancelar(alumno, pk, usuario):
    i = alumno.especiales.select_related("convocatoria", "asignatura", "curso").filter(pk=pk).first()
    if not i:
        raise ValidationError("Esa inscripción no existe.")
    _exigir_abierta(i.convocatoria, alumno)
    texto = str(i.asignatura) if i.asignatura else f"Inglés {i.curso.nivel}"
    Bitacora.objects.create(usuario=usuario, unidad=i.convocatoria.unidad, objeto=f"Alumno {alumno.matricula}",
                            accion=f"canceló {i.convocatoria.tipo}", valor_anterior=texto)
    i.delete()
