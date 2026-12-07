"""Seed fictício de demonstração."""

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse

from louvores.models import Encontro, Louvor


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
