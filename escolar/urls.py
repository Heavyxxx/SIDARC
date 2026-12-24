from django.urls import path

from . import views

app_name = "escolar"
urlpatterns = [path("", views.inicio, name="inicio")]
urlpatterns.append(path("parametros/", views.parametros, name="parametros"))
urlpatterns.append(path("correcciones/", views.correcciones, name="correcciones"))
urlpatterns.append(path("solicitudes/", views.solicitudes, name="solicitudes"))
