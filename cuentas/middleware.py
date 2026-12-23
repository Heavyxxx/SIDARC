from django.utils.cache import add_never_cache_headers


class SinCacheMiddleware:
    """Tras cerrar sesión, el botón Atrás no debe mostrar páginas privadas."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        respuesta = self.get_response(request)
        if request.user.is_authenticated:
            add_never_cache_headers(respuesta)
        return respuesta
