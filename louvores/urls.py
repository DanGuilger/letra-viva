from django.contrib.auth.views import LogoutView
from django.urls import path

from .views import auth, encontros, exibicao, louvores, painel, publico, saude

urlpatterns = [
    path("", painel.painel, name="painel"),
    path("saude/", saude.saude, name="saude"),
    path("entrar/", auth.EntrarView.as_view(), name="entrar"),
    path("sair/", LogoutView.as_view(), name="sair"),
    # Louvores
    path("louvores/novo/", louvores.louvor_novo, name="louvor_novo"),
    path("louvores/<int:pk>/editar/", louvores.louvor_editar, name="louvor_editar"),
    path("louvores/previa/", louvores.louvor_previa, name="louvor_previa"),
    path("louvores/inativos/", louvores.louvores_inativos, name="louvores_inativos"),
    # Encontros e sequência
    path("encontros/novo/", encontros.encontro_novo, name="encontro_novo"),
    path("encontros/<int:pk>/duplicar/", encontros.encontro_duplicar, name="encontro_duplicar"),
    path("encontros/<int:pk>/itens/adicionar/", encontros.item_adicionar, name="item_adicionar"),
    path("encontros/<int:pk>/itens/<int:item_pk>/subir/", encontros.item_subir, name="item_subir"),
    path("encontros/<int:pk>/itens/<int:item_pk>/descer/", encontros.item_descer, name="item_descer"),
    path("encontros/<int:pk>/itens/<int:item_pk>/remover/", encontros.item_remover, name="item_remover"),
    # Modo músico
    path("encontros/<int:pk>/iniciar/", exibicao.encontro_iniciar, name="encontro_iniciar"),
    path("encontros/<int:pk>/musico/", exibicao.encontro_musico, name="encontro_musico"),
    path("encontros/<int:pk>/avancar/", exibicao.encontro_avancar, name="encontro_avancar"),
    path("encontros/<int:pk>/voltar/", exibicao.encontro_voltar, name="encontro_voltar"),
    path("encontros/<int:pk>/encerrar/", exibicao.encontro_encerrar, name="encontro_encerrar"),
    path("encontros/<int:pk>/qrcode.png", publico.encontro_qrcode, name="encontro_qrcode"),
    # Modo público (sem login)
    path("p/<str:codigo>/", publico.publico, name="publico"),
    path("p/<str:codigo>/letra/", publico.publico_letra, name="publico_letra"),
]
