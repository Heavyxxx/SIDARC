"""En la demostración, apagar el servidor cierra las sesiones: al volver se empieza en el acceso."""
import uuid

from django.conf import settings
from django.contrib.auth import logout
from django.contrib.auth.signals import user_logged_in

ARRANQUE = uuid.uuid4().hex


def marcar_arranque(sender, request, user, **kwargs):
    request.session["arranque"] = ARRANQUE


user_logged_in.connect(marcar_arranque, dispatch_uid="sidarc-arranque")


class SesionPorArranque:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if (settings.SESION_TERMINA_AL_REINICIAR and request.user.is_authenticated
                and request.session.get("arranque") != ARRANQUE):
            logout(request)
        return self.get_response(request)
