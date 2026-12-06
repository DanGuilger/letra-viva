"""Louvores: cadastro, edição, título duplicado, busca e importação do PDF."""

from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from louvores import servicos
from louvores.forms import LouvorForm
from louvores.importacao import eh_linha_de_cifras, extrair_louvores
from louvores.models import MENSAGEM_TITULO_DUPLICADO, Louvor

from .base import PDF_EXEMPLO, PDF_EXEMPLO_INDICE, BaseTestCase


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


class ImportarPdfComIndiceTests(TestCase):
    """PDF no layout da pasta original: índice com links e uma página por parte."""

    def extrair(self):
        louvores, _ = extrair_louvores(PDF_EXEMPLO_INDICE)
        return {louvor.titulo: louvor for louvor in louvores}

    def importar(self, *extra):
        saida = StringIO()
        call_command("importar_pdf", str(PDF_EXEMPLO_INDICE), *extra, stdout=saida)
        return saida.getvalue()

    def test_reconhece_notacoes_reais_de_cifra(self):
        for linha in ["C7M   G", "G(#5)/Ab  Bb7 4(6)  G/D#", "(2x)   G9   C  C11", "Introdução: Em D4 C Bm(b13)",
                      "F   (G)", "D7+ C#m5- B♭ F#/4 F#m**", "[Intro] G D", "C  G  Dm  (4x)Am"]:
            self.assertTrue(eh_linha_de_cifras(linha), linha)
        for linha in ["Em fraternidade", "A Prece", "(2x)", "(Segunda parte 1x)"]:
            self.assertFalse(eh_linha_de_cifras(linha), linha)

    def test_uma_musica_por_entrada_do_indice(self):
        louvores, _ = extrair_louvores(PDF_EXEMPLO_INDICE)
        self.assertEqual(
            [louvor.titulo for louvor in louvores],
            ["Estrada de Aurora", "Farol da Esperança", "Ciranda do Bem", "Vento Sereno", "Ponte de Luz"],
        )
        self.assertFalse(any(louvor.falha for louvor in louvores))

    def test_titulo_em_duas_linhas_autor_e_link_quebrado(self):
        louvores = self.extrair()
        self.assertEqual(louvores["Farol da Esperança"].autor, "Autor fictício H")
        self.assertEqual(louvores["Ciranda do Bem"].autor, "")
        # O link de "Vento Sereno" no índice é quebrado: a página é achada pelo título.
        self.assertIn("[E]Vento se[B]reno, sopra de [A]leve", louvores["Vento Sereno"].conteudo)

    def test_cada_pagina_vira_uma_parte_sem_rodapes(self):
        louvores = self.extrair()
        estrada = louvores["Estrada de Aurora"].conteudo.split("\n\n")
        self.assertEqual(len(estrada), 2)
        self.assertEqual(len(louvores["Ciranda do Bem"].conteudo.split("\n\n")), 3)
        for louvor in louvores.values():
            texto = louvor.conteudo.lower()
            self.assertNotIn("parte", texto)
            self.assertNotIn("índice", texto)
        # Título repetido no topo da página de continuação não entra na letra.
        self.assertTrue(louvores["Ciranda do Bem"].conteudo.split("\n\n")[1].startswith("[C]Mão com"))

    def test_cifras_alinhadas_com_espacos_viram_chordpro(self):
        louvores = self.extrair()
        estrada = louvores["Estrada de Aurora"].conteudo
        self.assertIn("[C]Na estrada de au[F7M]rora eu [G]vou", estrada)
        self.assertIn("[Am]Levo a canção que o [G7(13)(9)]dia me deu", estrada)
        self.assertIn("[(2x)][C]Passo a [G]passo, céu a [C]céu", estrada)
        ciranda = louvores["Ciranda do Bem"].conteudo
        self.assertIn("[Intro:]  [G]  [D]  [Em]  [C]", ciranda)
        self.assertIn("[(2x)G]Roda a ciranda outra [D]vez", ciranda)

    def test_comando_importa_marca_revisao_e_nao_duplica(self):
        Louvor.objects.create(titulo="VENTO SERENO", conteudo="x")
        saida = self.importar()
        self.assertIn("4 louvor(es) importado(s), 1 marcado(s) para revisão, 1 duplicado(s)", saida)
        self.assertTrue(Louvor.objects.get(titulo="Ponte de Luz").revisar)
        estrada = Louvor.objects.get(titulo="Estrada de Aurora")
        self.assertEqual(estrada.autor, "Autor fictício G")
        self.assertEqual(estrada.parte_publica(0).split("\n")[2], "Passo a passo, céu a céu")
        self.importar()
        self.assertEqual(Louvor.objects.count(), 5)

    def test_simular_nao_grava(self):
        self.assertIn("[simulação] 5 louvor(es) importado(s)", self.importar("--simular"))
        self.assertEqual(Louvor.objects.count(), 0)
