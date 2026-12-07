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
        with mock.patch("louvores.views.saude.connection") as conexao, \
                self.assertLogs("louvores.views.saude", level="ERROR"):
            conexao.cursor.side_effect = erro
            resposta = self.client.get(reverse("saude"))
        self.assertEqual(resposta.status_code, 503)
        self.assertEqual(resposta.json(), {"status": "indisponivel"})
        self.assertNotIn("segredo", resposta.content.decode())

    def test_uma_consulta_minima_e_server_timing(self):
        # Leve: um SELECT 1, sem ORM nem sessão; informa a ida e volta até o banco.
        with self.assertNumQueries(1) as consultas:
            resposta = self.client.get(reverse("saude"))
        self.assertEqual(consultas.captured_queries[0]["sql"], "SELECT 1")
        self.assertRegex(resposta["Server-Timing"], r"^db;dur=\d+\.\d$")
        self.assertNotIn("sessionid", resposta.cookies)

    def test_postgres_com_connect_timeout_curto(self):
        caminho = Path(settings.BASE_DIR) / "config" / "settings.py"
        ambiente = {
            "SECRET_KEY": "chave-de-teste", "ALLOWED_HOSTS": "exemplo.org", "DEBUG": "False",
            "DATABASE_URL": "postgres://usuario:senha@exemplo.org:5432/banco?sslmode=require",
        }
        with mock.patch.dict(os.environ, ambiente, clear=True), mock.patch("dotenv.load_dotenv"):
            config = runpy.run_path(str(caminho))
        opcoes = config["DATABASES"]["default"]["OPTIONS"]
        self.assertEqual(opcoes["connect_timeout"], 3)
        self.assertEqual(opcoes["sslmode"], "require")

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


class GunicornConfigTests(TestCase):
    """O Start Command do Render usa gunicorn.conf.py; os valores dele importam."""

    def carregar(self, **ambiente):
        with mock.patch.dict(os.environ, ambiente, clear=True):
            return runpy.run_path(str(Path(settings.BASE_DIR) / "gunicorn.conf.py"))

    def test_threads_para_o_health_check_nao_esperar_na_fila(self):
        config = self.carregar(PORT="10000")
        self.assertEqual(config["worker_class"], "gthread")
        self.assertEqual((config["workers"], config["threads"]), (2, 8))
        self.assertEqual(config["bind"], "0.0.0.0:10000")
        self.assertGreater(config["timeout"], 60)
        self.assertTrue(config["preload_app"])

    def test_ajuste_por_variavel_de_ambiente(self):
        config = self.carregar(PORT="8080", GUNICORN_WORKERS="1", GUNICORN_THREADS="4")
        self.assertEqual((config["workers"], config["threads"], config["bind"]), (1, 4, "0.0.0.0:8080"))
