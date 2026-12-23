from django.conf import settings
from django.urls import reverse

from institucion.servicios import hoy

# Solo se listan las funciones que ya existen.
MENUS = {
    "alumno": [
        ("alumno:inicio", "Inicio", "inicio"), ("alumno:horario", "Horario", "horario"),
        ("alumno:calificaciones", "Calificaciones", "notas"), ("alumno:kardex", "Kárdex", "kardex"),
        ("alumno:plan", "Mi plan", "plan"), ("alumno:perfil", "Perfil", "perfil"),
    ],
    "docente": [
        ("docente:inicio", "Inicio", "inicio"), ("docente:grupos", "Mis grupos", "grupos"),
        ("docente:horario", "Horario", "horario"), ("docente:avisos", "Avisos", "aviso"),
    ],
    "escolar": [
        ("escolar:inicio", "Inicio", "inicio"), ("escolar:correcciones", "Correcciones", "notas"),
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
    for n, (ruta, texto, icono) in enumerate(menu):
        url = reverse(ruta)
        inicio = ruta.endswith(":inicio")
        activo = request.path == url if inicio else request.path.startswith(url)
        menu[n] = {"url": url, "texto": texto, "icono": icono, "activo": activo}
    mas = menu[4:]
    return {"menu": menu, "menu_barra": menu[:4], "menu_mas": mas, "mas_activo": any(m["activo"] for m in mas), "hoy": hoy(), "fecha_simulada": settings.FECHA_SIMULADA}
