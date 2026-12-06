from django.contrib.auth.views import LogoutView
from django.urls import path

from .views import auth, encontros, louvores, painel

urlpatterns = [
    path("", painel.painel, name="painel"),
    path("entrar/", auth.EntrarView.as_view(), name="entrar"),
    path("sair/", LogoutView.as_view(), name="sair"),
    # Louvores
    path("louvores/novo/", louvores.louvor_novo, name="louvor_novo"),
    path("louvores/<int:pk>/editar/", louvores.louvor_editar, name="louvor_editar"),
    path("louvores/previa/", louvores.louvor_previa, name="louvor_previa"),
    path("louvores/inativos/", louvores.louvores_inativos, name="louvores_inativos"),
    # Encontros e sequência
    path("encontros/novo/", encontros.encontro_novo, name="encontro_novo"),
    path("encontros/<int:pk>/itens/adicionar/", encontros.item_adicionar, name="item_adicionar"),
    path("encontros/<int:pk>/itens/<int:item_pk>/subir/", encontros.item_subir, name="item_subir"),
    path("encontros/<int:pk>/itens/<int:item_pk>/descer/", encontros.item_descer, name="item_descer"),
    path("encontros/<int:pk>/itens/<int:item_pk>/remover/", encontros.item_remover, name="item_remover"),
]
