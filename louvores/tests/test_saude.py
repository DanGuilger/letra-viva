"""Endpoint de saúde (/saude/) para o monitoramento de disponibilidade."""

import os
import runpy
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.db import OperationalError
from django.test import TestCase, override_settings
from django.urls import reverse


class SaudeTests(TestCase):
    def test_responde_ok_sem_login(self):
        resposta = self.client.get(reverse("saude"))
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(resposta["Content-Type"], "application/json")
        self.assertEqual(resposta.json(), {"status": "ok"})

    def test_banco_indisponivel_responde_503_sem_detalhes(self):
        erro = OperationalError('could not connect to server: senha "segredo" recusada')
        with mock.patch("louvores.views.saude.Louvor.objects") as objetos, \
                self.assertLogs("louvores.views.saude", level="ERROR"):
            objetos.only.return_value.exists.side_effect = erro
            resposta = self.client.get(reverse("saude"))
        self.assertEqual(resposta.status_code, 503)
        self.assertEqual(resposta.json(), {"status": "indisponivel"})
        self.assertNotIn("segredo", resposta.content.decode())

    def test_somente_get_e_sem_cache(self):
        self.assertEqual(self.client.post(reverse("saude")).status_code, 405)
        resposta = self.client.get(reverse("saude"))
        self.assertIn("no-cache", resposta["Cache-Control"])

    @override_settings(SECURE_SSL_REDIRECT=True, SECURE_REDIRECT_EXEMPT=[r"^saude/$"])
    def test_health_check_por_http_nao_e_redirecionado(self):
        self.assertEqual(self.client.get(reverse("saude")).status_code, 200)
        self.assertEqual(self.client.get(reverse("entrar")).status_code, 301)

    def test_settings_de_producao_isentam_saude_do_https(self):
        caminho = Path(settings.BASE_DIR) / "config" / "settings.py"
        ambiente = {"SECRET_KEY": "chave-de-teste", "ALLOWED_HOSTS": "exemplo.org", "DEBUG": "False"}
        with mock.patch.dict(os.environ, ambiente, clear=True), mock.patch("dotenv.load_dotenv"):
            config = runpy.run_path(str(caminho))
        self.assertTrue(config["SECURE_SSL_REDIRECT"])
        self.assertEqual(config["SECURE_REDIRECT_EXEMPT"], [r"^saude/$"])
