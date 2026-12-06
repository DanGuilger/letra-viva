"""Criação de encontros e montagem da sequência."""

from urllib.parse import urlencode

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from .. import servicos
from ..forms import EncontroForm
from ..models import Encontro, ItemSequencia, Louvor


def url_painel(encontro, termo=""):
    parametros = {"encontro": encontro.pk}
    if termo:
        parametros["q"] = termo
    return f"{reverse('painel')}?{urlencode(parametros)}"


def _termo(request):
    return request.POST.get("q", "").strip()[:100]


def encontro_novo(request):
    form = EncontroForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        encontro = form.save(commit=False)
        encontro.criado_por = request.user
        encontro.save()
        messages.success(request, f"{encontro} criado. Agora monte a sequência.")
        return redirect(url_painel(encontro))
    return render(request, "louvores/encontro_form.html", {"form": form})


@require_POST
def item_adicionar(request, pk):
    encontro = get_object_or_404(Encontro, pk=pk)
    louvor = get_object_or_404(Louvor, pk=request.POST.get("louvor"))
    try:
        servicos.adicionar_item(encontro, louvor)
    except servicos.SequenciaErro as erro:
        messages.error(request, str(erro))
    else:
        messages.success(request, f'"{louvor.titulo}" entrou na sequência.')
    return redirect(url_painel(encontro, _termo(request)))


def _item(pk, item_pk):
    return get_object_or_404(ItemSequencia.objects.select_related("louvor", "encontro"),
                             pk=item_pk, encontro_id=pk)


@require_POST
def item_subir(request, pk, item_pk):
    item = _item(pk, item_pk)
    servicos.mover_item(item, -1)
    return redirect(url_painel(item.encontro, _termo(request)))


@require_POST
def item_descer(request, pk, item_pk):
    item = _item(pk, item_pk)
    servicos.mover_item(item, +1)
    return redirect(url_painel(item.encontro, _termo(request)))


@require_POST
def item_remover(request, pk, item_pk):
    item = _item(pk, item_pk)
    encontro, titulo = item.encontro, item.louvor.titulo
    servicos.remover_item(item)
    messages.success(request, f'"{titulo}" saiu da sequência.')
    return redirect(url_painel(encontro, _termo(request)))


def encontro_duplicar(request, pk):
    origem = get_object_or_404(Encontro, pk=pk)
    form = EncontroForm(request.POST or None, initial={"titulo": origem.titulo})
    if request.method == "POST" and form.is_valid():
        novo, ignorados = servicos.duplicar_sequencia(
            origem, form.cleaned_data["data"], form.cleaned_data["titulo"], request.user
        )
        messages.success(request, f"Sequência de {origem} duplicada para {novo}.")
        if ignorados:
            nomes = ", ".join(louvor.titulo for louvor in ignorados)
            messages.error(request, f"Ficaram de fora por estarem inativos: {nomes}.")
        return redirect(url_painel(novo))
    contexto = {"form": form, "origem": origem, "itens": origem.itens_ordenados()}
    return render(request, "louvores/encontro_duplicar.html", contexto)
