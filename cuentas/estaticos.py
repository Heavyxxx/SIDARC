import os

from django.contrib.staticfiles import finders
from django.contrib.staticfiles.storage import StaticFilesStorage


class Versionados(StaticFilesStorage):
    """Agrega la fecha del archivo a su dirección: el navegador nunca usa una copia vieja."""

    def url(self, name):
        direccion = super().url(name)
        ruta = finders.find(name)
        return f"{direccion}?v={int(os.path.getmtime(ruta))}" if ruta else direccion
