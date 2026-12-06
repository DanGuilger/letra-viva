"""Regras de negócio que não pertencem a um único model (camada de serviço)."""

from .cifras import normalizar_busca
from .models import Louvor


def _texto_busca(louvor):
    letra = louvor.letra_sem_cifras().replace("\n", " ")
    return normalizar_busca(f"{louvor.titulo} {letra}")


def buscar_louvores(termo):
    """
    Louvores ativos cujo título ou letra contém `termo`, ignorando
    maiúsculas/minúsculas e acentos. O volume (cerca de 100 louvores) permite
    filtrar em Python, sem SQL bruto e sem campo auxiliar.
    """
    ativos = Louvor.objects.filter(ativo=True).order_by("titulo")
    alvo = normalizar_busca(termo).strip()
    if not alvo:
        return list(ativos)
    return [louvor for louvor in ativos if alvo in _texto_busca(louvor)]


def titulo_em_uso(titulo, excluir_pk=None):
    """Verifica título duplicado sem diferenciar maiúsculas e minúsculas."""
    alvo = (titulo or "").strip().casefold()
    titulos = Louvor.objects.exclude(pk=excluir_pk).values_list("titulo", flat=True)
    return any(t.strip().casefold() == alvo for t in titulos)
