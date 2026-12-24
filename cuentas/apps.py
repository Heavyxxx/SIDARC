from django.apps import AppConfig


class CuentasConfig(AppConfig):
    name = "cuentas"

    def ready(self):
        from . import sesiones  # noqa: F401  (conecta la marca de arranque)
