"""Acessibilidade dos formulários e da sequência (RNF04)."""

import datetime

from django.urls import reverse

from louvores import servicos
from louvores.models import Encontro, Louvor

from .base import BaseTestCase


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
