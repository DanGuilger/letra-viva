"""Endpoint de saúde para o monitoramento de disponibilidade (health check)."""

import logging
import time

from django.contrib.auth.decorators import login_not_required
from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

logger = logging.getLogger(__name__)


@login_not_required
@require_GET
@never_cache
def saude(request):
    """
    200 {"status": "ok"} quando o banco responde; 503 quando não responde.

    O Render consulta esta rota com limite de 5 s, então ela faz o mínimo:
    um SELECT 1 na conexão persistente (sem ORM, sem sessão, sem template),
    e a conexão nova tem connect_timeout curto (settings). O cabeçalho
    Server-Timing informa quanto levou a ida e volta até o banco, para medir
    a latência entre o servidor e o banco. Não expõe detalhes do erro.
    """
    inicio = time.perf_counter()
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except DatabaseError:
        logger.exception("Health check: banco de dados indisponível")
        return JsonResponse({"status": "indisponivel"}, status=503)
    resposta = JsonResponse({"status": "ok"})
    resposta["Server-Timing"] = f"db;dur={(time.perf_counter() - inicio) * 1000:.1f}"
    return resposta
