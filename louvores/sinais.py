"""Limpa o cache do modo público quando algo que aparece no telão muda."""

from django.core.cache import caches
from django.db.models.signals import post_delete, post_save


def limpar_cache_publico(**kwargs):
    # O cache é por processo e dura 1,5 s; limpar aqui faz o próprio processo
    # que gravou a mudança (avançar, voltar, editar letra) mostrá-la na hora.
    caches["publico"].clear()


def conectar():
    from .models import Encontro, ItemSequencia, Louvor

    for modelo in (Encontro, ItemSequencia, Louvor):
        post_save.connect(limpar_cache_publico, sender=modelo, dispatch_uid=f"publico-save-{modelo.__name__}")
        post_delete.connect(limpar_cache_publico, sender=modelo, dispatch_uid=f"publico-delete-{modelo.__name__}")
