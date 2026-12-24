from django.conf import settings
from django.urls import reverse

from institucion.servicios import hoy

# Solo se listan las funciones que ya existen.
MENUS = {
    "alumno": [
        ("alumno:inicio", "Inicio", "inicio", "Mi semana", "Tu día de un vistazo"),
        ("alumno:horario", "Horario", "horario", "Mi semana", "Clases y aulas"),
        ("alumno:calificaciones", "Calificaciones", "notas", "Mi trayectoria", "Lo de este periodo"),
        ("alumno:documentos", "Documentos", "documento", "Trámites", "Descarga y solicita"),
        ("alumno:kardex", "Kárdex", "kardex", "Mi trayectoria", "Todo tu historial"),
        ("alumno:plan", "Mi plan", "plan", "Mi trayectoria", "Lo que te falta"),
        ("alumno:perfil", "Perfil", "perfil", "Trámites", "Datos y emergencia"),
    ],
    "docente": [
        ("docente:inicio", "Inicio", "inicio"), ("docente:grupos", "Mis grupos", "grupos"),
        ("docente:horario", "Horario", "horario"), ("docente:avisos", "Avisos", "aviso"),
    ],
    "escolar": [
        ("escolar:inicio", "Inicio", "inicio"), ("escolar:correcciones", "Correcciones", "notas"), ("escolar:solicitudes", "Documentos", "documento"),
        ("escolar:parametros", "Parámetros", "ajustes"),
    ],
}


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
    mas = menu[4:]
    return {"menu": menu, "menu_barra": menu[:4], "menu_mas": mas, "mas_activo": any(m["activo"] for m in mas), "hoy": hoy(), "fecha_simulada": settings.FECHA_SIMULADA}
