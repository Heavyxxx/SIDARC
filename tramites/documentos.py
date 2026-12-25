"""Qué documentos se descargan al momento, cuándo están disponibles y qué contienen."""
import uuid

from institucion import servicios as reglas
from oferta.models import Periodo, SesionHorario
from trayectoria import servicios
from trayectoria.evaluacion import numero
from trayectoria.models import InscripcionAsignatura

from .models import Documento
from .pdf import generar, nombre_archivo, semana_pdf

# clave: (grupo, nombre, detalle)
INMEDIATOS = {
    "estudios": ("Escolares", "Comprobante de estudios", "Acredita que cursas el periodo actual."),
    "inscripcion": ("Escolares", "Comprobante de inscripción", "Materias, grupos y horario del periodo."),
    "historial": ("Escolares", "Historial académico", "Todas tus calificaciones de actas cerradas."),
    "creditos": ("Escolares", "Constancia de créditos y promedio", "Tu avance resumido en una hoja."),
    "boleta": ("Escolares", "Boleta de calificaciones", "El último periodo con actas cerradas."),
    "horario": ("Escolares", "Horario de clases", "Tu semana en una hoja apaisada."),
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
               "creditos": sin_actas, "boleta": sin_actas, "horario": sin_materias,
               "ss_presentacion": requisito_servicio(alumno)}
    return [{"clave": c, "grupo": g, "nombre": n, "detalle": d, "motivo": motivos[c]}
            for c, (g, n, d) in INMEDIATOS.items()]


def _resultado(c):
    if c.acreditada:
        return "Acreditada"
    if c.por_asistencia:
        return "No acredita: asistencia"
    return "No presentó" if c.np else "No acreditada"


def _tabla_notas(subtitulo, lista):
    filas = [["Clave", "Unidad de aprendizaje", "Créditos", "Final", "Resultado"]]
    filas += [[c.inscripcion.grupo.asignatura.clave, c.inscripcion.grupo.asignatura,
               c.inscripcion.grupo.asignatura.creditos, "NP" if c.np else numero(c.final), _resultado(c)]
              for c in sorted(lista, key=lambda c: c.inscripcion.grupo.asignatura.clave)]
    return ("tabla", subtitulo, filas, [24, 76, 17, 14, 39], {2, 3})


def _horarios(grupos):
    sesiones = {}
    for s in SesionHorario.objects.filter(grupo__in=grupos).order_by("dia", "hora_inicio"):
        sesiones.setdefault(s.grupo_id, []).append(f"{DIAS[s.dia]} {s.hora_inicio:%H:%M}-{s.hora_fin:%H:%M}")
    return sesiones


def comprobante_reinscripcion(alumno, inscripcion, fecha):
    """Se guarda en la carpeta; si ya existe el de ese periodo, se entrega el mismo."""
    tipo = f"reinscripcion_{inscripcion.periodo.clave}_{inscripcion.pk}"
    previo = Documento.objects.filter(alumno=alumno, tipo=tipo).exclude(archivo=None).first()
    nombre = nombre_archivo("Comprobante de reinscripcion", alumno.matricula, inscripcion.periodo.clave)
    if previo:
        return nombre, bytes(previo.archivo)
    lista = list(inscripcion.asignaturas.select_related("grupo__asignatura", "grupo__docente__usuario")
                 .order_by("grupo__asignatura__clave"))
    horarios = _horarios([i.grupo for i in lista])
    filas = [["Unidad de aprendizaje", "Grupo", "Tipo", "Horario"]]
    filas += [[i.grupo.asignatura, i.grupo.clave, i.get_tipo_display(), ", ".join(horarios.get(i.grupo_id, []))]
              for i in lista]
    creditos = sum(i.grupo.asignatura.creditos for i in lista)
    folio = f"SIM-{fecha:%Y}-{uuid.uuid4().hex[:10].upper()}"
    pdf = generar(
        "Comprobante de reinscripción",
        [("Nombre", alumno.usuario.get_full_name()), ("Matrícula", alumno.matricula),
         ("Unidad académica", alumno.oferta.unidad), ("Licenciatura", alumno.oferta.plan.licenciatura),
         ("Periodo", inscripcion.periodo), ("Semestre", f"{inscripcion.semestre}º")],
        [("cifras", [(len(lista), "Unidades de aprendizaje"), (creditos, "Créditos inscritos")]),
         ("tabla", "Carga del periodo", filas, [66, 24, 34, 52], set())],
        folio, fecha)
    Documento.objects.create(alumno=alumno, tipo=tipo, folio=folio, archivo=pdf)
    return nombre, pdf


def emitir(alumno, clave, fecha):
    """Devuelve (nombre de archivo, PDF) y deja registro del folio emitido."""
    periodo, actuales = _actuales(alumno)
    titulo = "Historial académico" if clave == "historial" else INMEDIATOS[clave][1]
    plan = alumno.oferta.plan
    datos = [("Nombre", alumno.usuario.get_full_name()), ("Matrícula", alumno.matricula),
             ("Unidad académica", alumno.oferta.unidad), ("Licenciatura", plan.licenciatura),
             ("Plan de estudios", plan.anio), ("Modalidad", alumno.modalidad)]
    if actuales:
        datos += [("Periodo", periodo), ("Semestre", f"{actuales[0].inscripcion.semestre}º"),
                  ("Estatus", alumno.get_estatus_display())]
    resumen = servicios.resumen(alumno)
    promedio = resumen["promedio"] if resumen["promedio"] is not None else "—"
    cifras = ("cifras", [(promedio, "Promedio general"),
                         (f"{resumen['creditos']} / {resumen['creditos_totales']}", "Créditos acreditados"),
                         (f"{resumen['avance']}%", "Avance del plan")])
    bloques = []
    apaisado = False
    if clave == "estudios":
        bloques = [("texto", f"Se hace constar que la persona identificada arriba cursa el periodo {periodo} "
                             f"con {len(actuales)} unidades de aprendizaje inscritas."), cifras]
    elif clave == "inscripcion":
        sesiones = {}
        for s in SesionHorario.objects.filter(grupo__in=[i.grupo for i in actuales]).order_by("dia", "hora_inicio"):
            sesiones.setdefault(s.grupo_id, []).append(f"{DIAS[s.dia]} {s.hora_inicio:%H:%M}-{s.hora_fin:%H:%M}")
        filas = [["Unidad de aprendizaje", "Grupo", "Docente", "Horario"]]
        filas += [[i.grupo.asignatura, i.grupo.clave, i.grupo.docente, ", ".join(sesiones.get(i.grupo_id, []))]
                  for i in actuales]
        bloques = [("tabla", "Unidades de aprendizaje inscritas", filas, [60, 22, 46, 48], set())]
    elif clave == "horario":
        apaisado = True
        lista = list(SesionHorario.objects.filter(grupo__in=[i.grupo for i in actuales])
                     .select_related("grupo__asignatura", "aula").order_by("hora_inicio", "dia"))
        bloques = [semana_pdf(lista, lambda s: f"Grupo {s.grupo.clave} · {'En línea' if s.en_linea else s.aula}")]
    elif clave == "creditos":
        bloques = [("texto", "Se hace constar el avance académico de la persona identificada arriba, "
                             "calculado con sus actas cerradas."), cifras]
    elif clave == "boleta":
        ultimas = list(servicios.historial(alumno))
        ultimo = ultimas[-1].inscripcion.grupo.periodo
        bloques = [_tabla_notas(f"Calificaciones del periodo {ultimo}",
                                [c for c in ultimas if c.inscripcion.grupo.periodo == ultimo])]
    elif clave == "ss_presentacion":
        bloques = [("texto", f"A quien corresponda: se presenta a la persona identificada arriba, que ha acreditado "
                             f"el {resumen['avance']}% de los créditos de su plan y puede iniciar su servicio social "
                             f"de 480 horas, en un periodo no menor a seis meses."), cifras]
    else:
        periodos = {}
        for c in servicios.historial(alumno):
            periodos.setdefault(c.inscripcion.grupo.periodo, []).append(c)
        bloques = [cifras] + [_tabla_notas(f"Periodo {p}", lista) for p, lista in periodos.items()]
    folio = f"SIM-{fecha:%Y}-{uuid.uuid4().hex[:10].upper()}"
    if apaisado:  # ocho datos llenan justo dos renglones
        datos = [d for d in datos if d[0] != "Estatus"]
    pdf = generar(titulo, datos, bloques, folio, fecha, apaisado)
    Documento.objects.create(alumno=alumno, tipo=clave, folio=folio, archivo=pdf)
    return nombre_archivo(titulo, alumno.matricula), pdf
