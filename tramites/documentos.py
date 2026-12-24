"""Qué documentos se descargan al momento, cuándo están disponibles y qué contienen."""
import uuid

from institucion import servicios as reglas
from oferta.models import Periodo, SesionHorario
from trayectoria import servicios
from trayectoria.models import InscripcionAsignatura

from .models import Documento
from .pdf import generar

# clave: (grupo, nombre, detalle)
INMEDIATOS = {
    "estudios": ("Escolares", "Comprobante de estudios", "Acredita que cursas el periodo actual."),
    "inscripcion": ("Escolares", "Comprobante de inscripción", "Materias, grupos y horario del periodo."),
    "historial": ("Escolares", "Historial académico", "Todas tus calificaciones de actas cerradas."),
    "creditos": ("Escolares", "Constancia de créditos y promedio", "Tu avance resumido en una hoja."),
    "boleta": ("Escolares", "Boleta de calificaciones", "El último periodo con actas cerradas."),
    "ss_presentacion": ("Servicio social", "Carta de presentación de servicio social",
                        "Para entregar en la institución donde harás tu servicio."),
}
DIAS = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]


def _actuales(alumno):
    periodo = Periodo.objects.filter(actual=True).first()
    lista = InscripcionAsignatura.objects.filter(
        inscripcion__alumno=alumno, inscripcion__periodo=periodo
    ).select_related("grupo__asignatura", "grupo__docente__usuario", "inscripcion").order_by("grupo__asignatura__clave")
    return periodo, list(lista)


def requisito_servicio(alumno):
    """None si ya puede iniciar el servicio social; si no, qué le falta."""
    _, actuales = _actuales(alumno)
    avance = servicios.resumen(alumno)["avance"]
    creditos, semestre = reglas.valor("ss_creditos_minimos"), reglas.valor("ss_semestre_minimo")
    actual = actuales[0].inscripcion.semestre if actuales else 0
    if avance >= creditos and actual >= semestre:
        return None
    return f"Se abre en {semestre:.0f}º semestre con {creditos:.0f}% de créditos. Vas en {actual}º con {avance}%."


def tiene_practicas(alumno):
    return InscripcionAsignatura.objects.filter(
        inscripcion__alumno=alumno, grupo__asignatura__nombre__icontains="Práctica Profesional").exists()


def bloqueos_solicitud(alumno):
    """Solicitudes que todavía no corresponden, con su motivo."""
    bloqueos = {}
    if requisito_servicio(alumno):
        bloqueos["ss_termino"] = "cuando curses el servicio social"
    if not tiene_practicas(alumno):
        bloqueos["carta_presentacion"] = bloqueos["practicas_termino"] = "cuando inscribas Práctica Profesional"
    return bloqueos


def catalogo(alumno):
    """Cada documento con su motivo de no disponibilidad, si lo hay."""
    _, actuales = _actuales(alumno)
    sin_materias = None if actuales else "Necesitas materias inscritas en el periodo actual."
    sin_actas = None if servicios.historial(alumno).exists() else "Aún no tienes actas cerradas."
    motivos = {"estudios": sin_materias, "inscripcion": sin_materias, "historial": sin_actas,
               "creditos": sin_actas, "boleta": sin_actas, "ss_presentacion": requisito_servicio(alumno)}
    return [{"clave": c, "grupo": g, "nombre": n, "detalle": d, "motivo": motivos[c]}
            for c, (g, n, d) in INMEDIATOS.items()]


def emitir(alumno, clave, fecha):
    """Devuelve (nombre de archivo, PDF) y deja registro del folio emitido."""
    periodo, actuales = _actuales(alumno)
    nombre = INMEDIATOS[clave][1]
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
    elif clave == "creditos":
        parrafo = f"Se hace constar el avance de {quien}."
        tablas.append(("", [["Créditos acreditados", "Créditos del plan", "Avance", "Promedio general"],
                            [resumen["creditos"], resumen["creditos_totales"], f"{resumen['avance']}%",
                             resumen["promedio"]]], [44, 44, 42, 44]))
    elif clave == "boleta":
        ultimas = list(servicios.historial(alumno))
        ultimo = ultimas[-1].inscripcion.grupo.periodo
        parrafo = f"Boleta del periodo {ultimo} de {quien}."
        filas = [["Clave", "Unidad de aprendizaje", "Créditos", "Final"]]
        filas += [[c.inscripcion.grupo.asignatura.clave, c.inscripcion.grupo.asignatura,
                   c.inscripcion.grupo.asignatura.creditos, "NP" if c.np else c.final]
                  for c in ultimas if c.inscripcion.grupo.periodo == ultimo]
        tablas.append(("", filas, [34, 102, 20, 18]))
    elif clave == "ss_presentacion":
        parrafo = (f"A quien corresponda: se presenta a {quien}, que ha acreditado el {resumen['avance']}% "
                   f"de los créditos de su plan y puede iniciar su servicio social de 480 horas, "
                   f"en un periodo no menor a seis meses.")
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
    Documento.objects.create(alumno=alumno, tipo=clave, folio=folio, archivo=pdf)
    return f"{clave}-{alumno.matricula}-SIMULACION.pdf", pdf
