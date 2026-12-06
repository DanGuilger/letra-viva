"""Modo músico: controle da exibição por botões e atalhos de teclado."""

from django.contrib import messages
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from ..models import Encontro
from .encontros import url_painel


def _encontro_travado(pk):
    # Trava a linha para cliques em sequência não pularem partes.
    return get_object_or_404(Encontro.objects.select_for_update(), pk=pk)


@require_POST
def encontro_iniciar(request, pk):
    encontro = get_object_or_404(Encontro, pk=pk)
    if not encontro.iniciar():
        messages.error(request, "Adicione ao menos um louvor à sequência antes de iniciar a exibição.")
        return redirect(url_painel(encontro))
    return redirect("encontro_musico", pk=encontro.pk)


def encontro_musico(request, pk):
    encontro = get_object_or_404(Encontro, pk=pk)
    contexto = {"encontro": encontro, **encontro.estado_exibicao()}
    return render(request, "louvores/musico.html", contexto)


@require_POST
@transaction.atomic
def encontro_avancar(request, pk):
    encontro = _encontro_travado(pk)
    if encontro.em_exibicao:
        encontro.avancar()
    return redirect("encontro_musico", pk=encontro.pk)


@require_POST
@transaction.atomic
def encontro_voltar(request, pk):
    encontro = _encontro_travado(pk)
    if encontro.em_exibicao:
        encontro.voltar()
    return redirect("encontro_musico", pk=encontro.pk)


@require_POST
def encontro_encerrar(request, pk):
    encontro = get_object_or_404(Encontro, pk=pk)
    encontro.encerrar()
    messages.success(request, f"Exibição do {encontro} encerrada.")
    return redirect(url_painel(encontro))
