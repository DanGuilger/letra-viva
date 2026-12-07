"""Endpoint de saúde para o monitoramento de disponibilidade (health check)."""

import logging

from django.contrib.auth.decorators import login_not_required
from django.db import DatabaseError
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from ..models import Louvor

logger = logging.getLogger(__name__)


@login_not_required
@require_GET
@never_cache
def saude(request):
    """
    200 {"status": "ok"} quando o banco responde; 503 quando não responde.
    Não expõe detalhes do erro nem dados do sistema.
    """
    try:
        Louvor.objects.only("pk").exists()  # consulta mínima pelo ORM
    except DatabaseError:
        logger.exception("Health check: banco de dados indisponível")
        return JsonResponse({"status": "indisponivel"}, status=503)
    return JsonResponse({"status": "ok"})
