"""Segurança: views protegidas, CSRF, XSS e autenticação com bloqueio."""

import datetime
import os
import runpy
from pathlib import Path
from unittest import mock, skipUnless

from django.conf import settings
from django.core.exceptions import ImproperlyConfigured
from django.test import TestCase
from django.urls import reverse

from louvores import servicos
from louvores.models import Encontro, Louvor

from .base import SENHA, BaseTestCase


class PermissoesTests(BaseTestCase):
    def setUp(self):
        super().setUp()
        self.louvor = Louvor.objects.create(titulo="Caminho de Luz", conteudo="[G]Sigo")
        self.encontro = Encontro.objects.create(data=datetime.date(2026, 12, 13), criado_por=self.usuario)
        self.item = servicos.adicionar_item(self.encontro, self.louvor)

    def test_views_protegidas_redirecionam_para_login(self):
        e, i = self.encontro.pk, self.item.pk
        protegidas = [
            ("get", reverse("painel")),
            ("get", reverse("louvor_novo")),
            ("get", reverse("louvor_editar", args=[self.louvor.pk])),
            ("post", reverse("louvor_previa")),
            ("get", reverse("louvores_inativos")),
            ("get", reverse("encontro_novo")),
            ("get", reverse("encontro_duplicar", args=[e])),
            ("post", reverse("item_adicionar", args=[e])),
            ("post", reverse("item_subir", args=[e, i])),
            ("post", reverse("item_descer", args=[e, i])),
            ("post", reverse("item_remover", args=[e, i])),
            ("post", reverse("encontro_iniciar", args=[e])),
            ("get", reverse("encontro_musico", args=[e])),
            ("post", reverse("encontro_avancar", args=[e])),
            ("post", reverse("encontro_voltar", args=[e])),
            ("post", reverse("encontro_encerrar", args=[e])),
            ("get", reverse("encontro_qrcode", args=[e])),
        ]
        for metodo, url in protegidas:
            with self.subTest(url=url):
                resposta = getattr(self.client, metodo)(url)
                self.assertEqual(resposta.status_code, 302)
                self.assertTrue(resposta.headers["Location"].startswith(reverse("entrar")))
        self.assertEqual(self.encontro.itens.count(), 1)  # nada foi alterado

    def test_publico_e_login_abertos(self):
        self.assertEqual(self.client.get(reverse("entrar")).status_code, 200)
        url = reverse("publico", args=[self.encontro.codigo_publico])
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_post_sem_csrf_e_recusado(self):
        cliente = self.client_class(enforce_csrf_checks=True)
        cliente.force_login(self.usuario)
        resposta = cliente.post(reverse("encontro_avancar", args=[self.encontro.pk]))
        self.assertEqual(resposta.status_code, 403)


class XssTests(BaseTestCase):
    SCRIPT = "<script>alert(1)</script>"

    def setUp(self):
        super().setUp()
        self.entrar()
        self.louvor = Louvor.objects.create(
            titulo=f"Título {self.SCRIPT}", autor=self.SCRIPT, conteudo=f"[G]{self.SCRIPT} [D]paz"
        )
        self.encontro = Encontro.objects.create(data=datetime.date(2026, 12, 13), criado_por=self.usuario)
        servicos.adicionar_item(self.encontro, self.louvor)
        self.encontro.iniciar()

    def assertEscapado(self, resposta):
        conteudo = resposta.content.decode()
        self.assertNotIn(self.SCRIPT, conteudo)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", conteudo)

    def test_modo_musico_escapa(self):
        self.assertEscapado(self.client.get(reverse("encontro_musico", args=[self.encontro.pk])))

    def test_modo_publico_escapa(self):
        self.client.logout()
        self.assertEscapado(self.client.get(reverse("publico", args=[self.encontro.codigo_publico])))
        self.assertEscapado(self.client.get(reverse("publico_letra", args=[self.encontro.codigo_publico])))

    def test_painel_edicao_e_previa_escapam(self):
        self.assertEscapado(self.client.get(reverse("painel"), {"q": "paz"}))
        self.assertEscapado(self.client.get(reverse("louvor_editar", args=[self.louvor.pk])))
        self.assertEscapado(self.client.post(reverse("louvor_previa"), {"conteudo": self.SCRIPT}))

    def test_templates_nao_usam_safe_nem_desligam_autoescape(self):
        for template in (Path(settings.BASE_DIR) / "templates").rglob("*.html"):
            texto = template.read_text(encoding="utf-8")
            with self.subTest(template=template.name):
                self.assertNotIn("|safe", texto)
                self.assertNotIn("autoescape off", texto)


class AutenticacaoTests(BaseTestCase):
    def test_painel_sem_sessao_redireciona_para_login(self):
        resposta = self.client.get(reverse("painel"))
        self.assertEqual(resposta.status_code, 302)
        self.assertTrue(resposta.headers["Location"].startswith(reverse("entrar")))

    def test_login_valido_entra_no_painel(self):
        resposta = self.client.post(reverse("entrar"), {"username": "ana", "password": SENHA})
        self.assertRedirects(resposta, reverse("painel"))

    def test_login_aceita_um_envio_so(self):
        # Cliques repetidos em "Entrar" saturavam a CPU do plano gratuito com hashes de
        # senha e derrubavam o health check (502); o formulário trava após o primeiro envio.
        resposta = self.client.get(reverse("entrar"))
        self.assertContains(resposta, "data-envio-unico")
        self.assertContains(resposta, 'data-texto-enviando="Entrando…"')
        self.assertContains(resposta, "js/app.js")

    def test_login_invalido_mostra_mensagem_generica(self):
        resposta = self.client.post(reverse("entrar"), {"username": "ninguem", "password": "x"})
        self.assertContains(resposta, "Usuário ou senha inválidos.")

    def test_bloqueio_apos_cinco_tentativas(self):
        for _ in range(5):
            self.client.post(reverse("entrar"), {"username": "ana", "password": "errada"})
        resposta = self.client.post(reverse("entrar"), {"username": "ana", "password": SENHA})
        self.assertEqual(resposta.status_code, 429)
        self.assertContains(resposta, "Muitas tentativas", status_code=429)
        self.assertNotIn("_auth_user_id", self.client.session)

    def test_bloqueio_por_ip_vale_para_outros_usuarios(self):
        for i in range(5):
            self.client.post(reverse("entrar"), {"username": f"u{i}", "password": "x"})
        resposta = self.client.post(reverse("entrar"), {"username": "ana", "password": SENHA})
        self.assertEqual(resposta.status_code, 429)

    def test_logout_invalida_sessao(self):
        self.entrar()
        self.client.post(reverse("sair"))
        resposta = self.client.get(reverse("painel"))
        self.assertEqual(resposta.status_code, 302)

    def test_csp_presente(self):
        resposta = self.client.get(reverse("entrar"))
        self.assertIn("default-src 'self'", resposta.headers["Content-Security-Policy"])


class CacheProducaoTests(TestCase):
    """O bloqueio de login precisa de um cache compartilhado entre os processos."""

    def carregar_settings(self, **ambiente):
        """Executa config/settings.py com o ambiente dado, sem ler o .env local."""
        caminho = Path(settings.BASE_DIR) / "config" / "settings.py"
        base = {"SECRET_KEY": "chave-de-teste", "ALLOWED_HOSTS": "exemplo.org"}
        with mock.patch.dict(os.environ, {**base, **ambiente}, clear=True), \
                mock.patch("dotenv.load_dotenv"):
            return runpy.run_path(str(caminho))

    def test_producao_sem_cache_backend_usa_database_cache(self):
        config = self.carregar_settings(DEBUG="False")
        cache_padrao = config["CACHES"]["default"]
        self.assertEqual(cache_padrao["BACKEND"], "django.core.cache.backends.db.DatabaseCache")
        self.assertEqual(cache_padrao["LOCATION"], "letraviva_cache")

    def test_desenvolvimento_usa_cache_em_memoria(self):
        config = self.carregar_settings(DEBUG="True")
        self.assertEqual(
            config["CACHES"]["default"]["BACKEND"], "django.core.cache.backends.locmem.LocMemCache"
        )

    def test_producao_com_locmem_explicito(self):
        config = self.carregar_settings(DEBUG="False", CACHE_BACKEND="locmem")
        self.assertEqual(
            config["CACHES"]["default"]["BACKEND"], "django.core.cache.backends.locmem.LocMemCache"
        )

    def test_cache_backend_invalido_e_recusado(self):
        with self.assertRaises(ImproperlyConfigured):
            self.carregar_settings(DEBUG="False", CACHE_BACKEND="redis")


class SenhaBaixaPrioridadeTests(TestCase):
    """O hash do login roda em baixa prioridade sem mudar o formato das senhas."""

    def test_mesmo_formato_do_pbkdf2_do_django(self):
        from django.contrib.auth.hashers import PBKDF2PasswordHasher, check_password, make_password

        from louvores.senhas import PBKDF2BaixaPrioridade

        padrao, nosso = PBKDF2PasswordHasher(), PBKDF2BaixaPrioridade()
        self.assertEqual(nosso.algorithm, "pbkdf2_sha256")
        self.assertEqual(nosso.iterations, padrao.iterations)
        self.assertEqual(nosso.encode("abc12345", "sal", 1000), padrao.encode("abc12345", "sal", 1000))
        # Senhas gravadas antes (pelo hasher padrão) continuam valendo, sem recálculo.
        antigo = padrao.encode("senha-antiga-1", padrao.salt())
        self.assertTrue(check_password("senha-antiga-1", antigo))
        self.assertFalse(nosso.must_update(antigo))
        self.assertTrue(make_password("x").startswith("pbkdf2_sha256$"))

    def test_hash_roda_na_thread_propria(self):
        import threading

        from louvores import senhas

        nome = senhas.executor_de_hash().submit(lambda: threading.current_thread().name).result()
        self.assertTrue(nome.startswith("hash-senha"))

    @skipUnless(hasattr(os, "getpriority"), "nice por thread só no Linux")
    def test_thread_do_hash_tem_prioridade_minima(self):
        import threading

        from louvores import senhas

        prioridade = senhas.executor_de_hash().submit(
            lambda: os.getpriority(os.PRIO_PROCESS, threading.get_native_id())
        ).result()
        self.assertEqual(prioridade, senhas.PRIORIDADE_DO_HASH)
        # A thread que atende o pedido não é afetada.
        self.assertEqual(os.getpriority(os.PRIO_PROCESS, threading.get_native_id()), 0)

    def test_executor_novo_depois_do_fork(self):
        from louvores import senhas

        antes = senhas.executor_de_hash()
        self.assertIs(senhas.executor_de_hash(), antes)
        with mock.patch("louvores.senhas.os.getpid", return_value=-1):
            self.assertIsNot(senhas.executor_de_hash(), antes)
