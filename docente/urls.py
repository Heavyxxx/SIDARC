from django.urls import path

from . import views

app_name = "docente"
urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("grupos/", views.grupos, name="grupos"),
    path("grupos/<int:pk>/", views.grupo, name="grupo"),
    path("grupos/<int:pk>/asistencia/", views.asistencia, name="asistencia"),
    path("grupos/<int:pk>/calificaciones/", views.captura, name="captura"),
    path("grupos/<int:pk>/cerrar/", views.cerrar, name="cerrar"),
    path("grupos/<int:pk>/lista.csv", views.lista_csv, name="lista_csv"),
    path("grupos/<int:pk>/correccion/<int:inscripcion>/", views.correccion, name="correccion"),
    path("horario/", views.horario, name="horario"),
    path("avisos/", views.avisos, name="avisos"),
]
