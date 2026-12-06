"""Painel do grupo de música: busca no repertório e sequência do encontro."""

from django.shortcuts import render

from ..models import Encontro, Louvor
from ..servicos import buscar_louvores

LIMITE_SEM_BUSCA = 10


def _encontro_selecionado(request):
    encontros = Encontro.objects.all()
    escolhido = request.GET.get("encontro", "")
    if escolhido.isdigit():
        encontro = encontros.filter(pk=int(escolhido)).first()
        if encontro:
            return encontro
    return encontros.first()  # o de data mais recente


def _contexto_busca(request):
    termo = request.GET.get("q", "").strip()[:100]
    resultados = buscar_louvores(termo)
    total_ativos = Louvor.objects.filter(ativo=True).count()
    if not termo:
        resultados = resultados[:LIMITE_SEM_BUSCA]
    return {
        "termo": termo,
        "resultados": resultados,
        "total_ativos": total_ativos,
        "total_inativos": Louvor.objects.filter(ativo=False).count(),
        "limite_sem_busca": LIMITE_SEM_BUSCA,
    }


def painel(request):
    contexto = _contexto_busca(request)
    encontro = _encontro_selecionado(request)
    contexto["encontro"] = encontro
    if request.headers.get("HX-Request") and request.headers.get("HX-Target") == "resultados":
        return render(request, "louvores/_resultados.html", contexto)
    contexto["encontros"] = Encontro.objects.all()[:20]
    contexto["itens"] = list(encontro.itens.select_related("louvor")) if encontro else []
    return render(request, "louvores/painel.html", contexto)
