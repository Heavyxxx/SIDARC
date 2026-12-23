from functools import wraps

from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied


def solo_rol(rol):
    """Valida en el servidor el rol y que exista el perfil correspondiente."""

    def decorador(vista):
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            if request.user.rol != rol or not hasattr(request.user, rol):
                raise PermissionDenied
            return vista(request, *args, **kwargs)

        return envoltura

    return decorador
