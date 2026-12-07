"""Encontros: sequência, modo músico, modo público e duplicação."""

import datetime
import re
import time
from unittest import mock

from django.db import IntegrityError, transaction
from django.urls import reverse

from louvores import servicos
from louvores.models import Encontro, ItemSequencia, Louvor

from .base import BaseTestCase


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


class FragmentoEmCacheTests(BaseTestCase):
    """40 celulares pedindo a letra a cada 2 s não podem virar 40 consultas por ciclo."""

    def setUp(self):
        super().setUp()
        self.encontro = Encontro.objects.create(data=datetime.date(2026, 12, 13), criado_por=self.usuario)
        self.louvor = Louvor.objects.create(
            titulo="Caminho de Luz", conteudo="[G]Sigo o [D]caminho de luz\n\n[C]Segunda parte\n\n[D]Terceira"
        )
        servicos.adicionar_item(self.encontro, self.louvor)
        self.encontro.iniciar()
        self.url_letra = reverse("publico_letra", args=[self.encontro.codigo_publico])

    def versao(self, resposta):
        return re.search(r'"v": "([^"]+)"', resposta.content.decode()).group(1)

    def test_celulares_seguintes_nao_consultam_o_banco(self):
        versao = self.versao(self.client.get(self.url_letra))
        with self.assertNumQueries(0):
            for _ in range(40):
                self.assertEqual(self.client.get(self.url_letra, {"v": versao}).status_code, 204)
            self.assertContains(self.client.get(self.url_letra), "Sigo o caminho de luz")

    def test_avancar_aparece_na_hora_no_mesmo_processo(self):
        versao = self.versao(self.client.get(self.url_letra))
        self.entrar()
        self.client.post(reverse("encontro_avancar", args=[self.encontro.pk]))
        resposta = self.client.get(self.url_letra, {"v": versao})
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, "Segunda parte")

    def test_mudanca_de_outro_processo_aparece_quando_o_cache_expira(self):
        versao = self.versao(self.client.get(self.url_letra))
        # Outro processo grava sem passar pelos sinais deste: o cache local fica velho...
        Encontro.objects.filter(pk=self.encontro.pk).update(parte_atual=1)
        self.assertEqual(self.client.get(self.url_letra, {"v": versao}).status_code, 204)
        # ...só até expirar (1,5 s).
        daqui_a_2s = time.time() + 2
        with mock.patch("django.core.cache.backends.locmem.time.time", return_value=daqui_a_2s):
            resposta = self.client.get(self.url_letra, {"v": versao})
        self.assertEqual(resposta.status_code, 200)
        self.assertContains(resposta, "Segunda parte")

    def test_encontro_encerrado_continua_parando_o_polling(self):
        self.client.get(self.url_letra)
        self.encontro.encerrar()
        self.assertEqual(self.client.get(self.url_letra).status_code, 286)

    def test_codigo_inexistente_continua_404(self):
        self.assertEqual(self.client.get(reverse("publico_letra", args=["nao-existe"])).status_code, 404)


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


class ModoPublicoNavegacaoTests(BaseTestCase):
    """Modo público: "Acompanhar o telão" (padrão) e "Navegar sozinho"."""

    def setUp(self):
        super().setUp()
        self.encontro = Encontro.objects.create(data=datetime.date(2026, 12, 13), criado_por=self.usuario)
        self.a = Louvor.objects.create(titulo="Caminho de Luz", conteudo="[G]Um [D]verso\n\n[C]Dois")
        self.b = Louvor.objects.create(titulo="Semente de Paz", conteudo="[A]Planto no [E]chão")
        servicos.adicionar_item(self.encontro, self.a)
        servicos.adicionar_item(self.encontro, self.b)
        self.url = reverse("publico", args=[self.encontro.codigo_publico])

    def test_padrao_e_acompanhar_o_telao(self):
        self.encontro.iniciar()
        resposta = self.client.get(self.url)
        # Seletor com os dois modos; o telão é o padrão e o estado aparece em texto.
        self.assertContains(resposta, 'data-modo="telao" aria-pressed="true">Acompanhar o telão</button>', html=False)
        self.assertContains(resposta, 'data-modo="livre" aria-pressed="false">Navegar sozinho</button>', html=False)
        self.assertContains(resposta, "Acompanhando o telão")
        self.assertContains(resposta, 'hx-trigger="every 2s"')
        self.assertContains(resposta, "js/publico.js")
        # Sem JavaScript, o seletor fica oculto e a página segue acompanhando o telão.
        self.assertContains(resposta, 'id="modo-barra" data-codigo="%s" hidden' % self.encontro.codigo_publico)
        self.assertContains(resposta, 'id="palco-livre" hidden')

    def test_navegar_sozinho_traz_toda_a_sequencia_sem_cifras(self):
        resposta = self.client.get(self.url)
        conteudo = resposta.content.decode()
        self.assertNotIn("[", conteudo)
        self.assertContains(resposta, 'data-titulo="Caminho de Luz"')
        self.assertContains(resposta, '<div class="livre-parte">Um verso</div>', html=True)
        self.assertContains(resposta, '<div class="livre-parte">Dois</div>', html=True)
        self.assertContains(resposta, '<div class="livre-parte">Planto no chão</div>', html=True)
        self.assertContains(resposta, "1. Caminho de Luz")
        self.assertContains(resposta, "2. Semente de Paz")
        for texto in ["Anterior", "Próxima parte", "Voltar a acompanhar o telão", "Sequência do encontro"]:
            self.assertContains(resposta, texto)

    def test_fragmento_informa_a_posicao_do_telao(self):
        self.encontro.iniciar()
        self.encontro.avancar()
        resposta = self.client.get(reverse("publico_letra", args=[self.encontro.codigo_publico]))
        self.assertContains(resposta, 'data-louvor="1" data-parte="2"')

    def test_navegar_sozinho_e_so_leitura(self):
        self.encontro.iniciar()
        antes = (self.encontro.item_atual_id, self.encontro.parte_atual)
        self.client.get(self.url)
        self.assertEqual(self.client.post(self.url).status_code, 405)
        self.encontro.refresh_from_db()
        self.assertEqual((self.encontro.item_atual_id, self.encontro.parte_atual), antes)

    def test_sem_sequencia_nao_mostra_seletor(self):
        vazio = Encontro.objects.create(data=datetime.date(2026, 12, 20), criado_por=self.usuario)
        resposta = self.client.get(reverse("publico", args=[vazio.codigo_publico]))
        self.assertNotContains(resposta, "Navegar sozinho")
        self.assertNotContains(resposta, "js/publico.js")
