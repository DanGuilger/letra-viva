"""Cifras e partes: formato ChordPro, modo público e modo músico."""

from django.test import TestCase

from louvores import cifras
from louvores.models import Louvor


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
