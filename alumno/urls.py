from django.urls import path

from . import views

app_name = "alumno"
urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("horario/", views.horario, name="horario"),
    path("calificaciones/", views.calificaciones, name="calificaciones"),
    path("kardex/", views.kardex, name="kardex"),
    path("plan/", views.plan, name="plan"),
    path("perfil/", views.perfil, name="perfil"),
]
