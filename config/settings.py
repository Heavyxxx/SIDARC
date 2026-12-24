import os
from datetime import date
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")

SECRET_KEY = os.environ["SECRET_KEY"]
DEBUG = os.getenv("DEBUG", "0") == "1"
ALLOWED_HOSTS = os.getenv("ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")

# Publicado en Render: él mismo pone estas variables, no hay que escribirlas.
EN_RENDER = os.getenv("RENDER") == "true"
CSRF_TRUSTED_ORIGINS = []
if os.getenv("RENDER_EXTERNAL_HOSTNAME"):
    ALLOWED_HOSTS.append(os.environ["RENDER_EXTERNAL_HOSTNAME"])
    CSRF_TRUSTED_ORIGINS.append(f"https://{os.environ['RENDER_EXTERNAL_HOSTNAME']}")
if EN_RENDER:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")


def _ruta_base_datos():
    """OneDrive bloquea SQLite al sincronizar: en ese caso la base va fuera."""
    if os.getenv("SQLITE_PATH"):
        return Path(os.environ["SQLITE_PATH"])
    if "onedrive" in str(BASE_DIR).lower() and os.getenv("LOCALAPPDATA"):
        carpeta = Path(os.environ["LOCALAPPDATA"]) / "SIDARC"
        carpeta.mkdir(parents=True, exist_ok=True)
        return carpeta / "db.sqlite3"
    return BASE_DIR / "db.sqlite3"


INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "cuentas",
    "institucion",
    "oferta",
    "trayectoria",
    "tramites",
    "alumno",
    "docente",
    "escolar",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "cuentas.sesiones.SesionPorArranque",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "cuentas.middleware.SinCacheMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "plantillas"],
        "APP_DIRS": False,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "cuentas.contexto.entorno",
            ],
        },
    }
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": _ruta_base_datos(),
        # Con varias personas a la vez, cada escritura espera su turno en lugar de fallar.
        "OPTIONS": {"transaction_mode": "IMMEDIATE", "timeout": 20},
    }
}

AUTH_USER_MODEL = "cuentas.Usuario"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LOGIN_URL = "cuentas:entrar"

SESSION_COOKIE_AGE = int(os.getenv("SESION_MINUTOS", "20")) * 60
SESSION_SAVE_EVERY_REQUEST = True
SESSION_EXPIRE_AT_BROWSER_CLOSE = True
# Solo en desarrollo: al reiniciar el servidor hay que volver a entrar.
SESION_TERMINA_AL_REINICIAR = DEBUG
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG

INTENTOS_MAXIMOS = 5
BLOQUEO_MINUTOS = 10

LANGUAGE_CODE = "es-mx"
TIME_ZONE = "America/Mexico_City"
USE_I18N = True
USE_TZ = True

STATIC_URL = "estaticos/"
STATICFILES_DIRS = [BASE_DIR / "estaticos"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    # Publicado: WhiteNoise sirve los archivos comprimidos y con huella en el nombre.
    "staticfiles": {"BACKEND": "cuentas.estaticos.Versionados" if DEBUG
                    else "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}
# Sin esto, con DEBUG=0 los errores del servidor no aparecen en el registro.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"consola": {"class": "logging.StreamHandler"}},
    "loggers": {"django.request": {"handlers": ["consola"], "level": "ERROR", "propagate": False}},
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

FECHA_SIMULADA = date.fromisoformat(os.environ["FECHA_SIMULADA"]) if os.getenv("FECHA_SIMULADA") else None
# Botones de entrada sin contraseña a las tres cuentas de prueba y de repetir la demo.
# En desarrollo vienen activos; publicado solo si se pide con ACCESO_DEMO=1.
ACCESO_DEMO = os.getenv("ACCESO_DEMO", "1" if DEBUG else "0") == "1"
DEMO_PASSWORD = os.getenv("DEMO_PASSWORD", "Sidarc-Demo-2027")
