from django.contrib.auth.views import LogoutView
from django.urls import path

from .views import auth, painel

urlpatterns = [
    path("", painel.painel, name="painel"),
    path("entrar/", auth.EntrarView.as_view(), name="entrar"),
    path("sair/", LogoutView.as_view(), name="sair"),
]
