from django.urls import path

from . import gestion, views

app_name = "escolar"
urlpatterns = [path("", views.inicio, name="inicio")]
urlpatterns.append(path("parametros/", views.parametros, name="parametros"))
urlpatterns.append(path("correcciones/", views.correcciones, name="correcciones"))
urlpatterns.append(path("solicitudes/", views.solicitudes, name="solicitudes"))
urlpatterns += [
    path("alumnos/", gestion.alumnos, name="alumnos"),
    path("alumnos/<int:pk>/", gestion.alumno, name="alumno"),
    path("docentes/", gestion.docentes, name="docentes"),
    path("grupos/", gestion.grupos, name="grupos"),
    path("movimientos/", gestion.movimientos, name="movimientos"),
    path("convocatorias/", gestion.convocatorias, name="convocatorias"),
    path("calendario/", gestion.calendario, name="calendario"),
    path("avisos/", gestion.avisos, name="avisos"),
    path("reportes/", gestion.reportes, name="reportes"),
    path("bitacora/", gestion.bitacora, name="bitacora"),
]
