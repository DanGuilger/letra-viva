"""Segurança: views protegidas, CSRF, XSS e autenticação com bloqueio."""

import datetime
from pathlib import Path

from django.conf import settings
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
