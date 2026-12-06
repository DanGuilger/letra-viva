"""
Gera docs/exemplo_repertorio.pdf, um repertório FICTÍCIO no mesmo estilo do PDF
real (cifra na linha de cima, letra na de baixo), para testar o importar_pdf.

Todas as letras são inventadas para este projeto.

Uso:  python scripts/gerar_pdf_exemplo.py [caminho_de_saida.pdf]
"""

import re
import sys
from pathlib import Path

import pymupdf

RAIZ = Path(__file__).resolve().parent.parent
SAIDA_PADRAO = RAIZ / "docs" / "exemplo_repertorio.pdf"

MARGEM = 56
TAM_TITULO, TAM_AUTOR, TAM_LETRA, TAM_CIFRA = 18, 10, 12, 11
FONTE_LETRA, FONTE_CIFRA, FONTE_TITULO, FONTE_AUTOR = "helv", "hebo", "hebo", "heit"
ALTURA_PAGINA = 842

# (título, autor, conteúdo em ChordPro). Letras inventadas.
REPERTORIO = [
    (
        "1 - Caminho de Luz",
        "Autor fictício A",
        """Intro: G D Em C

[G]Sigo o ca[D]minho de luz
[Em]Mesmo quando a [C]noite vem
[G]Levo no [D]peito a paz
[C]E a espe[D]rança de um [G]bem

[C]Passo a [D]passo eu vou
[Em]Com a mão de quem [C]me quer
[G]Cada [D]dia é recome[G]çar""",
    ),
    (
        "2 - Estrela do Amanhecer",
        "Autor fictício D",
        """[D]Quando o sol des[A]ponta no ja[Bm]nela
[G]Uma estrela [A]fica a me guiar
[D]Traz um canto [A]novo, luz sin[Bm]gela
[G]Faz meu cora[A]ção recome[D]çar

[G]Brilha, [A]brilha
[F#m]Estrela do ama[Bm]nhecer
[G]Mostra o [A]rumo
[D]Para eu não me per[A]der""",
    ),
    (
        "3 - Rio de Esperança",
        "",
        """[Am]Corre um rio [F]dentro de nós
[C]Leva a [G]dor para o mar
[Am]Cada pedra [F]vira voz
[C]Cada [G]margem um lu[Am]gar

[F]Rio de espe[G]rança
[C]Lava o meu o[Am]lhar
[F]Rio de bo[G]nança
[E]Ensina a perdo[Am]ar""",
    ),
    (
        "4 - Canção da Partilha",
        "Autor fictício E",
        """[E]Pão repar[B]tido na [C#m]mesa
[A]Ninguém fica [B]sem lugar
[E]Quem tem pouco [B]traz certeza
[A]Que o pouco [B]vai so[E]brar""",
    ),
    (
        "5 - Vento Novo",
        "Autor fictício F",
        """[C]Sopra um [G]vento novo""",
    ),
]

CIFRA_RE = re.compile(r"\[([^\]]+)\]")


def separar(linha_chordpro):
    """ChordPro -> (letra, [(indice, acorde)])."""
    letra, acordes, inicio = [], [], 0
    for achado in CIFRA_RE.finditer(linha_chordpro):
        letra.append(linha_chordpro[inicio:achado.start()])
        acordes.append((len("".join(letra)), achado.group(1)))
        inicio = achado.end()
    letra.append(linha_chordpro[inicio:])
    return "".join(letra), acordes


class Escritor:
    def __init__(self):
        self.doc = pymupdf.open()
        self.pagina = None
        self.y = 0
        self.numero = 0
        # pymupdf.get_text_length mede errado após letras acentuadas; Font.text_length acerta.
        self.medida_letra = pymupdf.Font(FONTE_LETRA)

    def nova_pagina(self):
        if self.pagina is not None:
            self._rodape()
        self.pagina = self.doc.new_page(width=595, height=ALTURA_PAGINA)
        self.numero += 1
        self.y = MARGEM + 10

    def _rodape(self):
        self.pagina.insert_text(
            (595 / 2, ALTURA_PAGINA - 30), str(self.numero), fontsize=9, fontname=FONTE_LETRA
        )

    def texto(self, x, conteudo, tamanho, fonte):
        self.pagina.insert_text((x, self.y), conteudo, fontsize=tamanho, fontname=fonte)

    def louvor(self, titulo, autor, conteudo):
        self.nova_pagina()
        self.texto(MARGEM, titulo, TAM_TITULO, FONTE_TITULO)
        self.y += 18
        if autor:
            self.texto(MARGEM, f"Autor: {autor}", TAM_AUTOR, FONTE_AUTOR)
            self.y += 16
        self.y += 14
        for parte in conteudo.split("\n\n"):
            for linha in parte.split("\n"):
                if linha.lower().startswith("intro:"):
                    self.texto(MARGEM, linha, TAM_CIFRA, FONTE_CIFRA)
                    self.y += 20
                    continue
                letra, acordes = separar(linha)
                for indice, acorde in acordes:
                    x = MARGEM + self.medida_letra.text_length(letra[:indice], fontsize=TAM_LETRA)
                    self.texto(x, acorde, TAM_CIFRA, FONTE_CIFRA)
                if acordes:
                    self.y += 14
                self.texto(MARGEM, letra, TAM_LETRA, FONTE_LETRA)
                self.y += 20
            self.y += 20  # espaço extra entre partes

    def capa(self):
        self.nova_pagina()
        self.y = 300
        self.texto(MARGEM, "Repertório de exemplo", 26, FONTE_TITULO)
        self.y += 30
        self.texto(MARGEM, "Material fictício para testar o comando importar_pdf.", TAM_LETRA, FONTE_LETRA)

    def salvar(self, caminho):
        self._rodape()
        self.doc.set_metadata({"title": "Repertório de exemplo (fictício)", "author": "Letra Viva"})
        self.doc.save(caminho, garbage=4, deflate=True)


def gerar(caminho=SAIDA_PADRAO):
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    escritor = Escritor()
    escritor.capa()
    for titulo, autor, conteudo in REPERTORIO:
        escritor.louvor(titulo, autor, conteudo)
    escritor.salvar(str(caminho))
    return caminho


if __name__ == "__main__":
    destino = gerar(sys.argv[1] if len(sys.argv) > 1 else SAIDA_PADRAO)
    print(f"PDF de exemplo gerado em {destino}")
