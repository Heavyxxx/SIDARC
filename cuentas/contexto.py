from django.conf import settings
from django.urls import reverse

from institucion.servicios import hoy
from trayectoria import servicios

# Solo se listan las funciones que ya existen.
MENUS = {
    "alumno": [
        ("alumno:inicio", "Inicio", "inicio", "Mi semana", "Tu día de un vistazo"),
        ("alumno:horario", "Horario", "horario", "Mi semana", "Clases y aulas"),
        ("alumno:calificaciones", "Calificaciones", "notas", "Mi trayectoria", "Lo de este periodo"),
        ("alumno:inscripciones", "Inscripciones", "inscripcion", "Trámites", "Por fechas"),
        ("alumno:movimientos", "Movimientos", "ajustes", "Trámites", "Cambios y bajas"),
        ("alumno:documentos", "Documentos", "documento", "Trámites", "Descarga y solicita"),
        ("alumno:kardex", "Kárdex", "kardex", "Mi trayectoria", "Todo tu historial"),
        ("alumno:plan", "Mi plan", "plan", "Mi trayectoria", "Lo que te falta"),
        ("alumno:perfil", "Perfil", "perfil", "Trámites", "Datos y emergencia"),
    ],
    "docente": [
        ("docente:inicio", "Inicio", "inicio", "Mi día", "Clases y actas"),
        ("docente:grupos", "Mis grupos", "grupos", "Mis clases", "Listas y calificaciones"),
        ("docente:horario", "Horario", "horario", "Mi día", "Tu semana"),
        ("docente:seguimiento", "Seguimiento", "alerta", "Mis clases", "Quién necesita apoyo"),
        ("docente:actas", "Actas", "kardex", "Mis clases", "Por periodo, con PDF"),
        ("docente:correcciones", "Correcciones", "notas", "Mis clases", "Tus solicitudes"),
        ("docente:avisos", "Avisos", "aviso", "Mis clases", "Mensajes a tus grupos"),
        ("docente:calendario", "Calendario", "plan", "Personal", "Fechas escolares"),
        ("docente:perfil", "Mi perfil", "perfil", "Personal", "Carga y datos"),
    ],
    "escolar": [
        ("escolar:inicio", "Inicio", "inicio", "Panorama", "Tus unidades"),
        ("escolar:alumnos", "Alumnos", "perfil", "Personas y grupos", "Expedientes"),
        ("escolar:grupos", "Grupos y actas", "grupos", "Personas y grupos", "Cupos y avance"),
        ("escolar:movimientos", "Movimientos", "ajustes", "Por resolver", "Solicitudes de alumnos"),
        ("escolar:docentes", "Docentes", "grupos", "Personas y grupos", "Carga"),
        ("escolar:correcciones", "Correcciones", "notas", "Por resolver", "Calificaciones"),
        ("escolar:solicitudes", "Documentos", "documento", "Por resolver", "Solicitudes"),
        ("escolar:reportes", "Reportes", "kardex", "Panorama", "Aprobación"),
        ("escolar:convocatorias", "Convocatorias", "inscripcion", "Universidad", "Inscripciones abiertas"),
        ("escolar:calendario", "Calendario", "horario", "Universidad", "Fechas"),
        ("escolar:avisos", "Avisos", "aviso", "Universidad", "Comunicados"),
        ("escolar:bitacora", "Bitácora", "plan", "Universidad", "Quién cambió qué"),
        ("escolar:parametros", "Parámetros", "ajustes", "Universidad", "Reglas académicas"),
    ],
}


def _yo(usuario):
    """Identidad de quien entró, para el menú, la barra y la despedida."""
    perfil = getattr(usuario, usuario.rol, None) if usuario.rol in MENUS else None
    if not perfil:
        return None
    inicio = reverse(f"{usuario.rol}:inicio")
    yo = {
        "nombre": usuario.first_name, "completo": usuario.get_full_name(),
        "iniciales": f"{usuario.first_name[:1]}{usuario.last_name[:1]}".upper(),
        "inicio": inicio, "url": inicio, "avance": 100,
    }
    if usuario.rol != "alumno":
        unidades = ", ".join(str(u) for u in perfil.unidades.all())
        if usuario.rol == "docente":
            yo.update(clave=f"{perfil.numero} · Docente", detalle=unidades)
        else:
            yo.update(clave="Control escolar", detalle=unidades)
        return yo
    resumen = servicios.resumen(perfil)
    inscripcion = perfil.inscripciones.filter(periodo__actual=True).first()
    semestre = inscripcion.semestre if inscripcion else None
    listas = perfil.solicitudes.filter(estado="lista").count()
    yo.update(
        url=reverse("alumno:perfil"), matricula=perfil.matricula,
        clave=f"{perfil.matricula} · {semestre}º semestre" if semestre else perfil.matricula,
        detalle=perfil.oferta.plan.licenciatura,
        avance=resumen["avance"], promedio=resumen["promedio"], listas=listas or None,
    )
    return yo


def entorno(request):
    usuario = getattr(request, "user", None)
    menu = []
    if usuario and usuario.is_authenticated:
        menu = list(MENUS.get(usuario.rol, []))
        if usuario.rol == "escolar" and not usuario.has_perm("institucion.editar_parametros"):
            menu = [m for m in menu if m[0] != "escolar:parametros"]
    for n, (ruta, texto, icono, *resto) in enumerate(menu):
        url = reverse(ruta)
        inicio = ruta.endswith(":inicio")
        activo = request.path == url if inicio else request.path.startswith(url)
        grupo, detalle = resto or ("", "")
        menu[n] = {"url": url, "texto": texto, "icono": icono, "activo": activo, "grupo": grupo, "detalle": detalle}
    yo = _yo(usuario) if usuario and usuario.is_authenticated else None
    if yo and usuario.rol == "alumno":
        pistas = {reverse("alumno:kardex"): yo["promedio"], reverse("alumno:plan"): f"{yo['avance']}%",
                  reverse("alumno:documentos"): yo["listas"]}
        for m in menu:
            m["pista"] = pistas.get(m["url"])
    return {"yo": yo, "menu": menu, "hoy": hoy(), "fecha_simulada": settings.FECHA_SIMULADA}
