"""Modo público (sem login, somente leitura) e QR Code de acesso."""

from io import BytesIO

import qrcode
from django.contrib.auth.decorators import login_not_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from ..models import Encontro

# Status especial do HTMX: faz o navegador parar o polling.
HTMX_PARAR_POLLING = 286


def _versao(encontro, estado):
    """Identifica o que está na tela; muda quando a letra exibida muda."""
    if encontro.encerrado:
        return "encerrado"
    if not estado["ativo"]:
        return "aguardando"
    atualizado = int(estado["louvor"].atualizado_em.timestamp())
    return f"{encontro.item_atual_id}-{encontro.parte_atual}-{atualizado}"


def _contexto(encontro):
    estado = encontro.estado_exibicao()
    return {
        "encontro": encontro,
        "versao": _versao(encontro, estado),
        "ativo": estado["ativo"],
        "louvor": estado.get("louvor"),
        "letra_publica": estado.get("letra_publica", ""),
        "numero_louvor": estado.get("numero_louvor"),
        "numero_parte": estado.get("numero_parte"),
        "total_partes": estado.get("total_partes"),
    }


def _sequencia_publica(encontro):
    """
    Letra (sem cifras) de todas as partes da sequência, para o modo
    "Navegar sozinho". Só leitura: navegar no celular não muda o encontro.
    """
    sequencia = []
    for item in encontro.itens_ordenados():
        louvor = item.louvor
        partes = [louvor.parte_publica(i) for i in range(louvor.total_partes)]
        sequencia.append({"ordem": item.ordem, "titulo": louvor.titulo, "partes": partes or [""]})
    return sequencia


@login_not_required
@require_GET
@never_cache
def publico(request, codigo):
    encontro = get_object_or_404(Encontro, codigo_publico=codigo)
    contexto = {**_contexto(encontro), "sequencia": _sequencia_publica(encontro)}
    return render(request, "louvores/publico.html", contexto)


@login_not_required
@require_GET
@never_cache
def publico_letra(request, codigo):
    """Fragmento HTMX com só a letra da parte atual (HTML mínimo)."""
    encontro = get_object_or_404(Encontro, codigo_publico=codigo)
    contexto = _contexto(encontro)
    if request.GET.get("v") == contexto["versao"]:
        return HttpResponse(status=204)  # nada mudou: o HTMX não troca o conteúdo
    status = HTMX_PARAR_POLLING if encontro.encerrado else 200
    return render(request, "louvores/_letra_publica.html", contexto, status=status)


def encontro_qrcode(request, pk):
    encontro = get_object_or_404(Encontro, pk=pk)
    url = request.build_absolute_uri(reverse("publico", args=[encontro.codigo_publico]))
    imagem = qrcode.make(url, box_size=8, border=2)
    buffer = BytesIO()
    imagem.save(buffer)
    return HttpResponse(buffer.getvalue(), content_type="image/png")
