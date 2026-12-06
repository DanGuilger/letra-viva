"""Cadastro, edição e prévia de louvores."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .. import cifras
from ..forms import LIMITE_CONTEUDO, LouvorForm
from ..models import Louvor


def _partes_publicas(conteudo):
    conteudo = (conteudo or "")[:LIMITE_CONTEUDO]
    return [cifras.remover_cifras(parte) for parte in cifras.dividir_partes(conteudo)]


def _renderizar_form(request, form, louvor):
    conteudo = form.data.get("conteudo") if form.is_bound else form.initial.get("conteudo")
    contexto = {"form": form, "louvor": louvor, "partes": _partes_publicas(conteudo)}
    return render(request, "louvores/louvor_form.html", contexto)


def _avisar_salvo(request, louvor):
    messages.success(request, f'"{louvor.titulo}" foi salvo e já aparece no repertório.')


def louvor_novo(request):
    form = LouvorForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        _avisar_salvo(request, form.save())
        # Volta ao formulário em branco para agilizar o cadastro em série.
        return redirect("louvor_novo")
    return _renderizar_form(request, form, None)


def louvor_editar(request, pk):
    louvor = get_object_or_404(Louvor, pk=pk)
    form = LouvorForm(request.POST or None, instance=louvor)
    if request.method == "POST" and form.is_valid():
        _avisar_salvo(request, form.save())
        return redirect("louvor_editar", pk=louvor.pk)
    return _renderizar_form(request, form, louvor)


@require_POST
def louvor_previa(request):
    """Fragmento HTMX: como a letra aparece no modo público (sem cifras)."""
    partes = _partes_publicas(request.POST.get("conteudo", ""))
    return render(request, "louvores/_previa.html", {"partes": partes})


def louvores_inativos(request):
    inativos = Louvor.objects.filter(ativo=False).order_by("titulo")
    return render(request, "louvores/louvores_inativos.html", {"louvores": inativos})
