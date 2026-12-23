from django.conf import settings

from institucion.servicios import hoy

# Solo se listan las funciones que ya existen.
MENUS = {
    "alumno": [("alumno:inicio", "Inicio", "inicio")],
    "docente": [("docente:inicio", "Inicio", "inicio")],
    "escolar": [("escolar:inicio", "Inicio", "inicio"), ("escolar:parametros", "Parámetros", "ajustes")],
}


def entorno(request):
    usuario = getattr(request, "user", None)
    menu = []
    if usuario and usuario.is_authenticated:
        menu = list(MENUS.get(usuario.rol, []))
        if usuario.rol == "escolar" and not usuario.has_perm("institucion.editar_parametros"):
            menu = [m for m in menu if m[0] != "escolar:parametros"]
    return {"menu": menu, "hoy": hoy(), "fecha_simulada": settings.FECHA_SIMULADA}
