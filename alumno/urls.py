from django.urls import path

from . import views

app_name = "alumno"
urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("horario/", views.horario, name="horario"),
    path("calificaciones/", views.calificaciones, name="calificaciones"),
    path("kardex/", views.kardex, name="kardex"),
    path("plan/", views.plan, name="plan"),
    path("documentos/", views.documentos, name="documentos"),
    path("documentos/descargar/", views.descargar, name="descargar"),
    path("documentos/<int:pk>/", views.documento, name="documento"),
    path("perfil/", views.perfil, name="perfil"),
]
