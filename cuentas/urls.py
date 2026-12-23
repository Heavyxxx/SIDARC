from django.urls import path

from . import views

app_name = "cuentas"
urlpatterns = [
    path("", views.raiz, name="raiz"),
    path("entrar/", views.entrar, name="entrar"),
    path("entrar/demo/", views.entrar_demo, name="demo"),
    path("salir/", views.salir, name="salir"),
]
