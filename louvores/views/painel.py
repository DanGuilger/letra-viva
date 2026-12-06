"""Painel do grupo de música: busca no repertório."""

from django.shortcuts import render

from ..models import Louvor
from ..servicos import buscar_louvores

LIMITE_SEM_BUSCA = 10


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
    if request.headers.get("HX-Request") and request.headers.get("HX-Target") == "resultados":
        return render(request, "louvores/_resultados.html", contexto)
    return render(request, "louvores/painel.html", contexto)
