"""Base comum dos testes: usuário de teste, senha e caminhos de apoio."""

from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache, caches
from django.test import TestCase

SENHA = "senha-forte-123"
PDF_EXEMPLO = Path(settings.BASE_DIR) / "docs" / "exemplo_repertorio.pdf"
PDF_EXEMPLO_INDICE = Path(settings.BASE_DIR) / "docs" / "exemplo_repertorio_indice.pdf"


class BaseTestCase(TestCase):
    def setUp(self):
        cache.clear()
        caches["publico"].clear()
        self.usuario = User.objects.create_user("ana", password=SENHA, first_name="Ana")

    def entrar(self):
        self.client.force_login(self.usuario)
