"""Regras de negócio que não pertencem a um único model (camada de serviço)."""

from django.db import transaction
from django.db.models import Max

from .cifras import normalizar_busca
from .models import Encontro, ItemSequencia, Louvor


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


# --- Sequência do encontro ---------------------------------------------------

class SequenciaErro(Exception):
    """Operação inválida na sequência (mensagem pronta para o usuário)."""


def proxima_ordem(encontro):
    maior = encontro.itens.aggregate(maior=Max("ordem"))["maior"] or 0
    return maior + 1


@transaction.atomic
def adicionar_item(encontro, louvor):
    if not louvor.ativo:
        raise SequenciaErro("Só louvores ativos podem entrar na sequência.")
    return ItemSequencia.objects.create(
        encontro=encontro, louvor=louvor, ordem=proxima_ordem(encontro)
    )


@transaction.atomic
def mover_item(item, direcao):
    """Troca o item de lugar com o vizinho de cima (-1) ou de baixo (+1)."""
    itens = list(item.encontro.itens.select_for_update().order_by("ordem"))
    posicao = next(i for i, atual in enumerate(itens) if atual.pk == item.pk)
    destino = posicao + direcao
    if not 0 <= destino < len(itens):
        return False
    a, b = itens[posicao], itens[destino]
    ordem_a, ordem_b = a.ordem, b.ordem
    # Valor temporário para não violar a ordem única durante a troca.
    a.ordem = itens[-1].ordem + 1
    a.save(update_fields=["ordem"])
    b.ordem = ordem_a
    b.save(update_fields=["ordem"])
    a.ordem = ordem_b
    a.save(update_fields=["ordem"])
    return True


@transaction.atomic
def remover_item(item):
    """Remove o item e renumera a sequência (1, 2, 3...) sem buracos."""
    encontro = item.encontro
    item.delete()
    for numero, restante in enumerate(encontro.itens.order_by("ordem"), start=1):
        if restante.ordem != numero:
            restante.ordem = numero
            restante.save(update_fields=["ordem"])


@transaction.atomic
def duplicar_sequencia(origem, nova_data, titulo, usuario):
    """
    Cria um encontro na nova data com a mesma sequência do encontro de origem.
    Louvores que foram inativados depois ficam de fora (retornados à parte).
    """
    novo = Encontro.objects.create(data=nova_data, titulo=titulo, criado_por=usuario)
    ignorados = []
    ordem = 1
    for item in origem.itens.select_related("louvor").order_by("ordem"):
        if not item.louvor.ativo:
            ignorados.append(item.louvor)
            continue
        ItemSequencia.objects.create(encontro=novo, louvor=item.louvor, ordem=ordem)
        ordem += 1
    return novo, ignorados
