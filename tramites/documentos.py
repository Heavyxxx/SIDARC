"""Qué documentos se descargan al momento, cuándo están disponibles y qué contienen."""
import uuid

from oferta.models import Periodo, SesionHorario
from trayectoria import servicios
from trayectoria.models import InscripcionAsignatura

from .models import Documento
from .pdf import generar

INMEDIATOS = {
    "estudios": ("Comprobante de estudios", "Acredita que cursas el periodo actual."),
    "inscripcion": ("Comprobante de inscripción", "Tus materias, grupos y horario del periodo."),
    "historial": ("Historial académico", "Calificaciones de actas cerradas, promedio y créditos."),
}
DIAS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]


def _actuales(alumno):
    periodo = Periodo.objects.filter(actual=True).first()
    lista = InscripcionAsignatura.objects.filter(
        inscripcion__alumno=alumno, inscripcion__periodo=periodo
    ).select_related("grupo__asignatura", "grupo__docente__usuario", "inscripcion").order_by("grupo__asignatura__clave")
    return periodo, list(lista)


def catalogo(alumno):
    """Cada documento con su motivo de no disponibilidad, si lo hay."""
    _, actuales = _actuales(alumno)
    sin_materias = None if actuales else "Necesitas materias inscritas en el periodo actual."
    motivos = {
        "estudios": sin_materias,
        "inscripcion": sin_materias,
        "historial": None if servicios.historial(alumno).exists() else "Aún no tienes actas cerradas.",
    }
    return [{"clave": c, "nombre": n, "detalle": d, "motivo": motivos[c]} for c, (n, d) in INMEDIATOS.items()]


def emitir(alumno, clave, fecha):
    """Devuelve (nombre de archivo, PDF) y deja registro del folio emitido."""
    periodo, actuales = _actuales(alumno)
    nombre = INMEDIATOS[clave][0]
    plan = alumno.oferta.plan
    quien = (f"{alumno.usuario.get_full_name()}, con matrícula {alumno.matricula}, de la licenciatura en "
             f"{plan.licenciatura}, plan {plan.anio}, unidad académica {alumno.oferta.unidad}")
    resumen = servicios.resumen(alumno)
    tablas = []
    if clave == "estudios":
        parrafo = (f"Se hace constar que {quien}, cursa el periodo {periodo} en el semestre "
                   f"{actuales[0].inscripcion.semestre} con {len(actuales)} unidades de aprendizaje inscritas.")
        tablas.append(("", [["Créditos acreditados", "Créditos del plan", "Avance"],
                            [resumen["creditos"], resumen["creditos_totales"], f"{resumen['avance']}%"]], [58, 58, 58]))
    elif clave == "inscripcion":
        parrafo = f"Inscripción de {quien}, en el periodo {periodo}."
        sesiones = {}
        for s in SesionHorario.objects.filter(grupo__in=[i.grupo for i in actuales]).order_by("dia", "hora_inicio"):
            sesiones.setdefault(s.grupo_id, []).append(f"{DIAS[s.dia]} {s.hora_inicio:%H:%M}-{s.hora_fin:%H:%M}")
        filas = [["Unidad de aprendizaje", "Grupo", "Docente", "Horario"]]
        filas += [[i.grupo.asignatura, i.grupo.clave, i.grupo.docente, ", ".join(sesiones.get(i.grupo_id, []))]
                  for i in actuales]
        tablas.append(("", filas, [58, 22, 46, 48]))
    else:
        parrafo = (f"Historial de {quien}. Promedio general: {resumen['promedio'] or 'sin calificaciones'}. "
                   f"Créditos: {resumen['creditos']} de {resumen['creditos_totales']} ({resumen['avance']}%).")
        periodos = {}
        for c in servicios.historial(alumno):
            periodos.setdefault(c.inscripcion.grupo.periodo, []).append(c)
        for p, lista in periodos.items():
            filas = [["Clave", "Unidad de aprendizaje", "Créditos", "Final"]]
            filas += [[c.inscripcion.grupo.asignatura.clave, c.inscripcion.grupo.asignatura,
                       c.inscripcion.grupo.asignatura.creditos, "NP" if c.np else c.final]
                      for c in sorted(lista, key=lambda c: c.inscripcion.grupo.asignatura.clave)]
            tablas.append((f"Periodo {p}", filas, [34, 102, 20, 18]))
    folio = f"SIM-{fecha:%Y}-{uuid.uuid4().hex[:10].upper()}"
    pdf = generar(nombre, parrafo, tablas, folio, fecha)
    Documento.objects.create(alumno=alumno, tipo=clave, folio=folio)
    return f"{clave}-{alumno.matricula}-SIMULACION.pdf", pdf
