from django.urls import include, path

urlpatterns = [
    path("", include("cuentas.urls")),
    path("alumno/", include("alumno.urls")),
    path("docente/", include("docente.urls")),
    path("escolar/", include("escolar.urls")),
]
