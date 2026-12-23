from datetime import timedelta

from django.conf import settings
from django.contrib.auth import authenticate, login, logout
from django.http import Http404
from django.shortcuts import redirect, render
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
        llave = f"{correo}|{request.META.get('REMOTE_ADDR', '')}"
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
                return redirect(_inicio_de(usuario))
            intento.fallos += 1
            intento.save()
            error = ERROR_ACCESO
    return render(request, "cuentas/entrar.html", {"error": error, "correo": correo, "acceso_demo": settings.ACCESO_DEMO})


@require_POST
def entrar_demo(request):
    """Solo en desarrollo y solo a las tres cuentas de demostración."""
    rol = request.POST.get("rol")
    if not settings.ACCESO_DEMO or rol not in Usuario.Rol.values:
        raise Http404
    usuario = Usuario.objects.filter(email=f"{rol}@example.com", rol=rol, is_active=True).first()
    if not usuario or not _inicio_de(usuario):
        raise Http404
    login(request, usuario, backend="django.contrib.auth.backends.ModelBackend")
    return redirect(_inicio_de(usuario))


@require_POST
def salir(request):
    logout(request)
    return redirect("cuentas:entrar")
