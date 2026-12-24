from datetime import timedelta

from django.contrib import messages
from django.db import transaction
from django.db.models import Q
from django.shortcuts import redirect, render

from cuentas.models import DatosEmergencia
from cuentas.permisos import solo_rol
from institucion import servicios as reglas
from institucion.models import Bitacora
from oferta.agenda import agenda, semana
from oferta.models import EventoCalendario, Grupo, Periodo
from tramites.models import Aviso
from trayectoria import servicios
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
            estado, texto = "lograda", f"{c.final}"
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
    for mov in alumno.movimientos.filter(estado="pendiente"):
        pendientes.append(f"Tu solicitud de {mov.get_tipo_display().lower()} está en revisión.")
    if alumno.estatus in ("inactivo", "baja_temporal", "baja_definitiva"):
        pendientes.append(f"Tu estatus es {alumno.get_estatus_display().lower()}: no tienes materias en este periodo.")

    avisos = Aviso.objects.filter(
        Q(rol="") | Q(rol="alumno"),
        Q(unidad=None) | Q(unidad=unidad),
        Q(grupo=None) | Q(grupo__in=grupos),
        publicado__lte=hoy,
    )[:4]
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
            Bitacora.objects.create(usuario=request.user, objeto=f"Alumno {alumno.matricula}",
                                    accion="actualizó contacto y emergencia")
        messages.success(request, "Tus datos se guardaron.")
        return redirect("alumno:perfil")
    return render(request, "alumno/perfil.html", {"alumno": alumno, "form": form})
