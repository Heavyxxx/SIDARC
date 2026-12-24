from datetime import timedelta

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.http import Http404, JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_POST

from .models import IntentoAcceso, Usuario

ERROR_ACCESO = "Correo o contraseña incorrectos."
ERROR_BLOQUEO = "Demasiados intentos. Espera {} minutos y vuelve a intentar."


def _inicio_de(usuario):
    if usuario.rol in Usuario.Rol.values and hasattr(usuario, usuario.rol):
        return f"{usuario.rol}:inicio"
    return None


def _direccion(request):
    """En Render todas las peticiones llegan desde su intermediario: la del visitante viene aparte."""
    if settings.EN_RENDER:
        reenviada = (request.META.get("HTTP_CF_CONNECTING_IP")
                     or request.META.get("HTTP_X_FORWARDED_FOR", "").split(",")[0].strip())
        if reenviada:
            return reenviada[:45]
    return request.META.get("REMOTE_ADDR", "")


def _con_animacion(request):
    """La pantalla de acceso pide JSON para saludar antes de cambiar de página."""
    return request.headers.get("X-Requested-With") == "sidarc-entrada"


def _bienvenida(request, usuario):
    destino = _inicio_de(usuario)
    if not _con_animacion(request):
        return redirect(destino)
    nombre = usuario.first_name.split()[0] if usuario.first_name else ""
    return JsonResponse({"destino": reverse(destino), "nombre": nombre, "rol": usuario.rol})


def raiz(request):
    if request.user.is_authenticated and _inicio_de(request.user):
        return redirect(_inicio_de(request.user))
    return redirect("cuentas:entrar")


@sensitive_post_parameters("password")
@never_cache
@csrf_protect
def entrar(request):
    if request.user.is_authenticated and _inicio_de(request.user):
        return redirect(_inicio_de(request.user))
    error = None
    correo = ""
    if request.method == "POST":
        correo = request.POST.get("correo", "").strip().lower()[:254]
        llave = f"{correo}|{_direccion(request)}"
        intento, _ = IntentoAcceso.objects.get_or_create(llave=llave)
        ventana = timedelta(minutes=settings.BLOQUEO_MINUTOS)
        if timezone.now() - intento.ultimo > ventana:
            intento.fallos = 0
        if intento.fallos >= settings.INTENTOS_MAXIMOS:
            error = ERROR_BLOQUEO.format(settings.BLOQUEO_MINUTOS)
        else:
            usuario = authenticate(request, username=correo, password=request.POST.get("password", ""))
            if usuario and _inicio_de(usuario):
                intento.delete()
                login(request, usuario)
                return _bienvenida(request, usuario)
            intento.fallos += 1
            intento.save()
            error = ERROR_ACCESO
    if error and _con_animacion(request):
        return JsonResponse({"error": error})
    return render(request, "cuentas/entrar.html", {"error": error, "correo": correo, "acceso_demo": settings.ACCESO_DEMO})


@require_POST
def entrar_demo(request):
    """Solo con ACCESO_DEMO y solo a las tres cuentas de demostración."""
    rol = request.POST.get("rol")
    if not settings.ACCESO_DEMO or rol not in Usuario.Rol.values:
        raise Http404
    usuario = Usuario.objects.filter(email=f"{rol}@example.com", rol=rol, is_active=True).first()
    if not usuario or not _inicio_de(usuario):
        raise Http404
    login(request, usuario, backend="django.contrib.auth.backends.ModelBackend")
    return _bienvenida(request, usuario)


@require_POST
def salir(request):
    logout(request)
    return redirect("cuentas:entrar")
