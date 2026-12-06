from django.contrib.auth.views import LogoutView
from django.urls import path

from .views import auth, louvores, painel

urlpatterns = [
    path("", painel.painel, name="painel"),
    path("entrar/", auth.EntrarView.as_view(), name="entrar"),
    path("sair/", LogoutView.as_view(), name="sair"),
    # Louvores
    path("louvores/novo/", louvores.louvor_novo, name="louvor_novo"),
    path("louvores/<int:pk>/editar/", louvores.louvor_editar, name="louvor_editar"),
    path("louvores/previa/", louvores.louvor_previa, name="louvor_previa"),
    path("louvores/inativos/", louvores.louvores_inativos, name="louvores_inativos"),
]
