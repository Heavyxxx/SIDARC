from django.urls import path

from . import consulta, views

app_name = "docente"
urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("grupos/", views.grupos, name="grupos"),
    path("grupos/<int:pk>/", views.grupo, name="grupo"),
    path("grupos/<int:pk>/asistencia/", views.asistencia, name="asistencia"),
    path("grupos/<int:pk>/calificaciones/", views.captura, name="captura"),
    path("grupos/<int:pk>/cerrar/", views.cerrar, name="cerrar"),
    path("grupos/<int:pk>/reiniciar/", views.reiniciar, name="reiniciar"),
    path("grupos/<int:pk>/lista.csv", views.lista_csv, name="lista_csv"),
    path("grupos/<int:pk>/plantilla.xlsx", views.plantilla, name="plantilla"),
    path("grupos/<int:pk>/correccion/<int:inscripcion>/", views.correccion, name="correccion"),
    path("horario/", views.horario, name="horario"),
    path("avisos/", views.avisos, name="avisos"),
]
urlpatterns += [
    path("seguimiento/", consulta.seguimiento, name="seguimiento"),
    path("actas/", consulta.actas, name="actas"),
    path("actas/<int:pk>.pdf", consulta.acta_pdf, name="acta_pdf"),
    path("horario.pdf", consulta.horario_pdf, name="horario_pdf"),
    path("correcciones/", consulta.correcciones, name="correcciones"),
    path("calendario/", consulta.calendario, name="calendario"),
    path("perfil/", consulta.perfil, name="perfil"),
]
