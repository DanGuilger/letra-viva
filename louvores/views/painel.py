"""Painel do grupo de música."""

from django.shortcuts import render


def painel(request):
    return render(request, "louvores/painel.html")
