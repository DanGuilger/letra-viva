"""Testes do Letra Viva: cifras, sequência, permissões, XSS, busca e login."""

import datetime
from io import StringIO
from pathlib import Path

from django.conf import settings
from django.contrib.auth.models import User
from django.core.cache import cache
from django.core.management import call_command
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from . import cifras, servicos
from .forms import LouvorForm
from .importacao import eh_linha_de_cifras
from .models import MENSAGEM_TITULO_DUPLICADO, Encontro, ItemSequencia, Louvor

SENHA = "senha-forte-123"
PDF_EXEMPLO = Path(settings.BASE_DIR) / "docs" / "exemplo_repertorio.pdf"


class BaseTestCase(TestCase):
    def setUp(self):
        cache.clear()
        self.usuario = User.objects.create_user("ana", password=SENHA, first_name="Ana")

    def entrar(self):
        self.client.force_login(self.usuario)


class CifrasTests(TestCase):
    def test_remove_cifras(self):
        self.assertEqual(cifras.remover_cifras("[G]Sigo o [D]caminho"), "Sigo o caminho")

    def test_remove_cifra_no_meio_da_palavra(self):
        self.assertEqual(cifras.remover_cifras("Sigo o ca[D]minho"), "Sigo o caminho")

    def test_colchete_solto_nao_vaza_para_o_publico(self):
        resultado = cifras.remover_cifras("Sigo o caminho [G")
        self.assertNotIn("[", resultado)
        self.assertNotIn("]", cifras.remover_cifras("Sigo] o caminho"))

    def test_linha_so_de_cifras_some_no_modo_publico(self):
        self.assertEqual(cifras.remover_cifras("[G] [D]\nSigo"), "Sigo")

    def test_divide_partes_por_linha_em_branco(self):
        conteudo = "[G]Um\n[D]Dois\r\n\r\n[C]Três\n   \n\n[A]Quatro\n"
        self.assertEqual(cifras.dividir_partes(conteudo), ["[G]Um\n[D]Dois", "[C]Três", "[A]Quatro"])

    def test_metodos_do_louvor(self):
        louvor = Louvor(titulo="Caminho de Luz", conteudo="[G]Sigo o [D]caminho\n\n[Em]Mesmo [C]quando")
        self.assertEqual(len(louvor.partes()), 2)
        self.assertEqual(louvor.parte_publica(0), "Sigo o caminho")
        self.assertEqual(louvor.parte_musico(1), [("Em    C", "Mesmo quando")])
        self.assertEqual(louvor.parte_musico(0), [("G      D", "Sigo o caminho")])
        with self.assertRaises(IndexError):
            louvor.parte_publica(5)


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



class LouvorFormTests(BaseTestCase):
    def test_titulo_duplicado_case_insensitive_e_recusado(self):
        Louvor.objects.create(titulo="Caminho de Luz", conteudo="[G]Sigo")
        form = LouvorForm(data={"titulo": "caminho DE luz", "autor": "", "conteudo": "x"})
        self.assertFalse(form.is_valid())
        self.assertIn(MENSAGEM_TITULO_DUPLICADO, form.errors["titulo"])

    def test_titulo_duplicado_com_acento_maiusculo(self):
        Louvor.objects.create(titulo="Mãos que Acolhem", conteudo="x")
        form = LouvorForm(data={"titulo": "MÃOS QUE ACOLHEM", "conteudo": "x"})
        self.assertFalse(form.is_valid())

    def test_editar_mantendo_o_proprio_titulo_e_permitido(self):
        louvor = Louvor.objects.create(titulo="Semente de Paz", conteudo="x")
        form = LouvorForm(
            data={"titulo": "Semente de Paz", "conteudo": "y", "ativo": "on"}, instance=louvor
        )
        self.assertTrue(form.is_valid(), form.errors)


class LouvorViewsTests(BaseTestCase):
    def setUp(self):
        super().setUp()
        self.entrar()

    def test_cadastrar_louvor(self):
        resposta = self.client.post(
            reverse("louvor_novo"),
            {"titulo": "Juntos na Estrada", "autor": "Autor fictício", "conteudo": "[C]Vamos"},
            follow=True,
        )
        self.assertTrue(Louvor.objects.filter(titulo="Juntos na Estrada").exists())
        self.assertContains(resposta, "foi salvo e já aparece no repertório")

    def test_cadastro_duplicado_mostra_mensagem_e_nao_salva(self):
        Louvor.objects.create(titulo="Caminho de Luz", conteudo="x")
        resposta = self.client.post(
            reverse("louvor_novo"), {"titulo": "CAMINHO DE LUZ", "conteudo": "y"}
        )
        self.assertContains(resposta, "Já existe um louvor com este título.")
        self.assertEqual(Louvor.objects.count(), 1)

    def test_inativar_louvor(self):
        louvor = Louvor.objects.create(titulo="Luz da Manhã", conteudo="x")
        self.client.post(
            reverse("louvor_editar", args=[louvor.pk]), {"titulo": "Luz da Manhã", "conteudo": "x"}
        )
        louvor.refresh_from_db()
        self.assertFalse(louvor.ativo)

    def test_previa_sem_cifras(self):
        resposta = self.client.post(reverse("louvor_previa"), {"conteudo": "[G]Sigo o [D]caminho"})
        self.assertContains(resposta, "Sigo o caminho")
        self.assertNotContains(resposta, "[")


class BuscaTests(BaseTestCase):
    def setUp(self):
        super().setUp()
        Louvor.objects.create(titulo="Caminho de Luz", conteudo="[G]Sigo o [D]caminho")
        Louvor.objects.create(titulo="Luz da Manhã", conteudo="[A]Amanhe[E]ceu")
        Louvor.objects.create(titulo="Mãos que Acolhem", conteudo="[D]Mãos que a[A]colhem")
        Louvor.objects.create(titulo="Antigo", conteudo="luz guardada", ativo=False)

    def test_busca_ignora_caixa_e_acentos(self):
        self.assertEqual([l.titulo for l in servicos.buscar_louvores("MAOS")], ["Mãos que Acolhem"])
        self.assertEqual(len(servicos.buscar_louvores("luz")), 2)  # o inativo fica de fora

    def test_busca_por_trecho_ignora_cifras(self):
        self.assertEqual([l.titulo for l in servicos.buscar_louvores("amanheceu")], ["Luz da Manhã"])

    def test_busca_com_injecao_sql_nao_quebra_nem_retorna_tudo(self):
        self.entrar()
        resposta = self.client.get(reverse("painel"), {"q": "' OR 1=1 --"})
        self.assertEqual(resposta.status_code, 200)
        self.assertEqual(len(resposta.context["resultados"]), 0)



class SequenciaTests(BaseTestCase):
    def setUp(self):
        super().setUp()
        self.encontro = Encontro.objects.create(data=datetime.date(2026, 12, 13), criado_por=self.usuario)
        self.louvores = [
            Louvor.objects.create(titulo=t, conteudo="a")
            for t in ["Caminho de Luz", "Mãos que Acolhem", "Juntos na Estrada"]
        ]
        for louvor in self.louvores:
            servicos.adicionar_item(self.encontro, louvor)

    def titulos(self):
        return [i.louvor.titulo for i in self.encontro.itens.select_related("louvor")]

    def test_codigo_publico_gerado(self):
        self.assertTrue(self.encontro.codigo_publico)
        self.assertGreaterEqual(len(self.encontro.codigo_publico), 10)

    def test_ordem_duplicada_viola_constraint(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            ItemSequencia.objects.create(encontro=self.encontro, louvor=self.louvores[0], ordem=1)

    def test_subir_descer_e_remover(self):
        segundo = self.encontro.itens.get(ordem=2)
        servicos.mover_item(segundo, -1)
        self.assertEqual(self.titulos(), ["Mãos que Acolhem", "Caminho de Luz", "Juntos na Estrada"])
        primeiro = self.encontro.itens.get(ordem=1)
        self.assertFalse(servicos.mover_item(primeiro, -1))
        servicos.remover_item(self.encontro.itens.get(ordem=2))
        self.assertEqual(list(self.encontro.itens.values_list("ordem", flat=True)), [1, 2])

    def test_louvor_inativo_nao_entra(self):
        inativo = Louvor.objects.create(titulo="Antigo", conteudo="a", ativo=False)
        with self.assertRaises(servicos.SequenciaErro):
            servicos.adicionar_item(self.encontro, inativo)

    def test_views_da_sequencia(self):
        self.entrar()
        novo = Louvor.objects.create(titulo="Semente de Paz", conteudo="a")
        self.client.post(reverse("item_adicionar", args=[self.encontro.pk]), {"louvor": novo.pk})
        self.assertEqual(self.titulos()[-1], "Semente de Paz")
        item = self.encontro.itens.get(louvor=novo)
        self.client.post(reverse("item_subir", args=[self.encontro.pk, item.pk]))
        self.assertEqual(self.titulos()[2], "Semente de Paz")
        self.client.post(reverse("item_remover", args=[self.encontro.pk, item.pk]))
        self.assertNotIn("Semente de Paz", self.titulos())

    def test_alteracao_por_get_nao_e_aceita(self):
        self.entrar()
        item = self.encontro.itens.first()
        resposta = self.client.get(reverse("item_remover", args=[self.encontro.pk, item.pk]))
        self.assertEqual(resposta.status_code, 405)

    def test_criar_encontro(self):
        self.entrar()
        resposta = self.client.post(reverse("encontro_novo"), {"data": "2026-12-20", "titulo": "Natal"})
        self.assertEqual(resposta.status_code, 302)
        self.assertTrue(Encontro.objects.filter(titulo="Natal", criado_por=self.usuario).exists())

    def test_painel_mostra_sequencia(self):
        self.entrar()
        resposta = self.client.get(reverse("painel"), {"encontro": self.encontro.pk})
        self.assertContains(resposta, "Encontro de 13/12/2026")
        self.assertContains(resposta, "Adicionar à sequência")


class ExibicaoTests(BaseTestCase):
    def setUp(self):
        super().setUp()
        self.encontro = Encontro.objects.create(data=datetime.date(2026, 12, 13), criado_por=self.usuario)
        self.a = Louvor.objects.create(titulo="Caminho de Luz", conteudo="[G]Um\n\n[D]Dois\n\n[C]Três")
        self.b = Louvor.objects.create(titulo="Semente de Paz", conteudo="[A]Único")
        servicos.adicionar_item(self.encontro, self.a)
        servicos.adicionar_item(self.encontro, self.b)

    def posicao(self):
        self.encontro.refresh_from_db()
        return (self.encontro.item_atual.louvor.titulo, self.encontro.parte_atual)

    def test_avancar_e_voltar_respeitam_limites(self):
        self.encontro.iniciar()
        self.assertFalse(self.encontro.voltar())  # não fica negativo
        self.assertEqual(self.posicao(), ("Caminho de Luz", 0))
        self.encontro.avancar()
        self.encontro.avancar()
        self.assertEqual(self.posicao(), ("Caminho de Luz", 2))
        self.encontro.avancar()  # fim do louvor -> parte 0 do próximo
        self.assertEqual(self.posicao(), ("Semente de Paz", 0))
        self.assertFalse(self.encontro.avancar())  # não passa do último
        self.assertEqual(self.posicao(), ("Semente de Paz", 0))
        self.encontro.voltar()  # volta para a última parte do anterior
        self.assertEqual(self.posicao(), ("Caminho de Luz", 2))

    def test_modo_musico_mostra_cifras_e_posicao(self):
        self.entrar()
        self.client.post(reverse("encontro_iniciar", args=[self.encontro.pk]))
        self.client.post(reverse("encontro_avancar", args=[self.encontro.pk]))
        resposta = self.client.get(reverse("encontro_musico", args=[self.encontro.pk]))
        self.assertContains(resposta, "Louvor 1 de 2")
        self.assertContains(resposta, "Parte 2 de 3")
        self.assertContains(resposta, "Agora:")
        self.assertContains(resposta, '<div class="cifrado-cifras">D</div>', html=True)

    def test_encerrar(self):
        self.entrar()
        self.encontro.iniciar()
        self.client.post(reverse("encontro_encerrar", args=[self.encontro.pk]))
        self.encontro.refresh_from_db()
        self.assertTrue(self.encontro.encerrado)
        self.assertIsNone(self.encontro.item_atual)

    def test_iniciar_sem_itens_nao_inicia(self):
        self.entrar()
        vazio = Encontro.objects.create(data=datetime.date(2026, 12, 20), criado_por=self.usuario)
        self.client.post(reverse("encontro_iniciar", args=[vazio.pk]))
        vazio.refresh_from_db()
        self.assertIsNone(vazio.item_atual)

    def test_views_do_musico_exigem_login(self):
        for nome in ["encontro_musico", "encontro_avancar", "encontro_voltar", "encontro_encerrar"]:
            resposta = self.client.post(reverse(nome, args=[self.encontro.pk]))
            self.assertEqual(resposta.status_code, 302, nome)
            self.assertIn(reverse("entrar"), resposta.headers["Location"])


class PublicoTests(BaseTestCase):
    def setUp(self):
        super().setUp()
        self.encontro = Encontro.objects.create(data=datetime.date(2026, 12, 13), criado_por=self.usuario)
        self.louvor = Louvor.objects.create(
            titulo="Caminho de Luz", conteudo="[G]Sigo o [D]caminho de luz\n\n[C]Segunda parte"
        )
        servicos.adicionar_item(self.encontro, self.louvor)
        self.encontro.iniciar()
        self.url = reverse("publico", args=[self.encontro.codigo_publico])
        self.url_letra = reverse("publico_letra", args=[self.encontro.codigo_publico])

    def test_modo_publico_sem_login_e_sem_cifras(self):
        resposta = self.client.get(self.url)
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, "Sigo o caminho de luz")
        self.assertContains(resposta, "Parte 1 de 2")
        self.assertNotContains(resposta, "[")
        self.assertContains(resposta, 'hx-trigger="every 2s"')

    def test_fragmento_so_traz_a_letra(self):
        resposta = self.client.get(self.url_letra)
        self.assertEqual(resposta.status_code, 200)
        conteudo = resposta.content.decode()
        self.assertNotIn("<html", conteudo)
        self.assertNotIn("[", conteudo)
        self.assertIn("Sigo o caminho de luz", conteudo)

    def test_fragmento_204_quando_nada_mudou(self):
        primeira = self.client.get(self.url_letra)
        versao = primeira.context["versao"]
        self.assertEqual(self.client.get(self.url_letra, {"v": versao}).status_code, 204)
        self.encontro.avancar()
        segunda = self.client.get(self.url_letra, {"v": versao})
        self.assertEqual(segunda.status_code, 200)
        self.assertContains(segunda, "Segunda parte")

    def test_encontro_encerrado(self):
        self.encontro.encerrar()
        self.assertContains(self.client.get(self.url), "Encontro encerrado")
        resposta = self.client.get(self.url_letra)
        self.assertEqual(resposta.status_code, 286)  # HTMX para o polling
        self.assertContains(resposta, "Encontro encerrado", status_code=286)

    def test_modo_publico_somente_leitura(self):
        self.assertEqual(self.client.post(self.url).status_code, 405)
        self.assertEqual(self.client.post(self.url_letra).status_code, 405)

    def test_codigo_inexistente_404(self):
        self.assertEqual(self.client.get(reverse("publico", args=["nao-existe"])).status_code, 404)

    def test_qrcode_png(self):
        self.entrar()
        resposta = self.client.get(reverse("encontro_qrcode", args=[self.encontro.pk]))
        self.assertEqual(resposta["Content-Type"], "image/png")
        self.assertTrue(resposta.content.startswith(b"\x89PNG"))


class ImportarPdfTests(TestCase):
    def importar(self, *extra):
        saida = StringIO()
        call_command("importar_pdf", str(PDF_EXEMPLO), *extra, stdout=saida)
        return saida.getvalue()

    def test_reconhece_linha_de_cifras(self):
        self.assertTrue(eh_linha_de_cifras("G  D/F#  Em7  C#m7(b5)  Bb"))
        self.assertFalse(eh_linha_de_cifras("E a esperança de um bem"))
        self.assertFalse(eh_linha_de_cifras("A paz"))

    def test_importa_titulos_cifras_e_partes(self):
        saida = self.importar()
        self.assertIn("5 louvor(es) importado(s), 1 marcado(s) para revisão", saida)
        caminho = Louvor.objects.get(titulo="Caminho de Luz")
        self.assertEqual(caminho.autor, "Autor fictício A")
        self.assertIn("[G]Sigo o ca[D]minho de luz", caminho.conteudo)
        self.assertIn("[C]E a espe[D]rança de um [G]bem", caminho.conteudo)
        self.assertEqual(len(caminho.partes()), 3)
        self.assertFalse(caminho.revisar)
        self.assertFalse(Louvor.objects.filter(titulo__icontains="Repertório").exists())

    def test_marca_revisar_quando_incompleto(self):
        self.importar()
        self.assertTrue(Louvor.objects.get(titulo="Vento Novo").revisar)

    def test_nao_cria_duplicados(self):
        Louvor.objects.create(titulo="CAMINHO DE LUZ", conteudo="x")
        saida = self.importar()
        self.assertIn("já existe, ignorado: Caminho de Luz", saida)
        self.assertEqual(Louvor.objects.filter(titulo__iexact="caminho de luz").count(), 1)
        self.importar()  # rodar de novo não duplica nada
        self.assertEqual(Louvor.objects.count(), 5)

    def test_simular_nao_grava(self):
        self.importar("--simular")
        self.assertEqual(Louvor.objects.count(), 0)


class DuplicarTests(BaseTestCase):
    def test_duplicar_sequencia_para_nova_data(self):
        self.entrar()
        origem = Encontro.objects.create(data=datetime.date(2026, 12, 13), criado_por=self.usuario)
        for titulo in ["Caminho de Luz", "Juntos na Estrada", "Antigo"]:
            servicos.adicionar_item(origem, Louvor.objects.create(titulo=titulo, conteudo="a"))
        Louvor.objects.filter(titulo="Antigo").update(ativo=False)

        resposta = self.client.post(
            reverse("encontro_duplicar", args=[origem.pk]), {"data": "2026-12-20", "titulo": ""}
        )
        novo = Encontro.objects.exclude(pk=origem.pk).get()
        self.assertRedirects(resposta, f"{reverse('painel')}?encontro={novo.pk}", fetch_redirect_response=False)
        self.assertEqual(novo.data, datetime.date(2026, 12, 20))
        self.assertNotEqual(novo.codigo_publico, origem.codigo_publico)
        self.assertEqual(
            [(i.ordem, i.louvor.titulo) for i in novo.itens_ordenados()],
            [(1, "Caminho de Luz"), (2, "Juntos na Estrada")],
        )
        self.assertEqual(origem.itens.count(), 3)  # a origem não muda


class AcessibilidadeTests(BaseTestCase):
    def setUp(self):
        super().setUp()
        self.entrar()

    def test_erro_de_campo_tem_palavra_icone_e_ligacao_aria(self):
        Louvor.objects.create(titulo="Caminho de Luz", conteudo="x")
        resposta = self.client.post(reverse("louvor_novo"), {"titulo": "caminho de luz", "conteudo": "y"})
        self.assertContains(resposta, "<strong>Erro:</strong>")
        self.assertContains(resposta, 'id="id_titulo_error"')
        self.assertContains(resposta, 'aria-invalid="true"')
        self.assertContains(resposta, 'aria-describedby="id_titulo_error"')
        self.assertContains(resposta, 'class="alerta-icone"')

    def test_sucesso_tem_palavra(self):
        resposta = self.client.post(
            reverse("louvor_novo"), {"titulo": "Luz da Manhã", "conteudo": "a"}, follow=True
        )
        self.assertContains(resposta, "<strong>Sucesso:</strong>")
        self.assertContains(resposta, 'role="status"')

    def test_todos_os_campos_tem_label_for(self):
        resposta = self.client.get(reverse("louvor_novo"))
        for campo in ["id_titulo", "id_autor", "id_conteudo"]:
            self.assertContains(resposta, f'for="{campo}"')
        self.assertContains(resposta, 'lang="pt-BR"')

    def test_item_atual_marcado_com_agora_no_painel(self):
        encontro = Encontro.objects.create(data=datetime.date(2026, 12, 13), criado_por=self.usuario)
        servicos.adicionar_item(encontro, Louvor.objects.create(titulo="Semente de Paz", conteudo="a"))
        encontro.iniciar()
        resposta = self.client.get(reverse("painel"), {"encontro": encontro.pk})
        self.assertContains(resposta, "Agora:")
        self.assertContains(resposta, 'aria-current="step"')


class SeedDemoTests(TestCase):
    fixtures = ["demo"]

    def test_seed_ficticio_carrega_e_funciona(self):
        self.assertEqual(Louvor.objects.count(), 5)
        self.assertTrue(Louvor.objects.get(titulo="Luz da Manhã").revisar)
        encontro = Encontro.objects.get()
        self.assertEqual([i.louvor.titulo for i in encontro.itens_ordenados()],
                         ["Caminho de Luz", "Mãos que Acolhem", "Juntos na Estrada", "Semente de Paz"])
        self.assertFalse(User.objects.get(username="demo").has_usable_password())
        encontro.iniciar()
        resposta = self.client.get(reverse("publico", args=[encontro.codigo_publico]))
        self.assertContains(resposta, "Abro os olhos, chega o dia")
