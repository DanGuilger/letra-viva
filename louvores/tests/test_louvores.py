"""Louvores: cadastro, edição, título duplicado, busca e importação do PDF."""

from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from louvores import servicos
from louvores.forms import LouvorForm
from louvores.importacao import eh_linha_de_cifras
from louvores.models import MENSAGEM_TITULO_DUPLICADO, Louvor

from .base import PDF_EXEMPLO, BaseTestCase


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
