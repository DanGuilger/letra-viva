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


# --- Layout com índice (como a pasta exportada de slides) --------------------

SAIDA_INDICE = RAIZ / "docs" / "exemplo_repertorio_indice.pdf"
LARGURA, ALTURA = 720, 540  # slide 4:3 deitado

# (título no índice, título na página, autor, [páginas em ChordPro], link quebrado?)
# "{(2x) }" no início põe a marcação separada na linha de cifras; "{(2x)}" a cola
# no primeiro acorde, como "(2x)G". Letras inventadas para este projeto.
REPERTORIO_INDICE = [
    ("Estrada de Aurora", "Estrada de Aurora", "Autor fictício G", [
        "[C]Na estrada de au[F7M]rora eu [G]vou\n"
        "[Am]Levo a canção que o [G7(13)(9)]dia me deu\n"
        "{(2x) }[C]Passo a [G]passo, céu a [C]céu",
        "[F]Quando a [G]noite cair\n"
        "[C]Sigo can[Am]tando até o sol [F]vir",
    ], False),
    ("Farol da Esperança", "Farol da\nEsperança", "Autor fictício H", [
        "[D]Há um farol no alto do [Bm]mar\n"
        "[G]Brilha pra [A]quem quer voltar\n"
        "[D]Farol da espe[A]rança, vem me gui[D]ar",
    ], False),
    ("Ciranda do Bem", "Ciranda do Bem", "", [
        "Intro: G D Em C\n"
        "[G]Roda a ci[D]randa, roda o [C]bem\n"
        "[G]Quem chega [D]logo é al[G]guém",
        "[C]Mão com [G]mão, [D]pé com pé\n"
        "[C]Cada [D]um do jeito que [G]é",
        "{(2x)}[G]Roda a ciranda outra [D]vez",
    ], False),
    ("Vento Sereno", "Vento Sereno", "Autor fictício J", [
        "[E]Vento se[B]reno, sopra de [A]leve\n"
        "[E]Leva a sau[B]dade pra [E]longe",
    ], True),
    ("Ponte de Luz", "Ponte de Luz", "Autor fictício K", [
        "[A]Uma ponte de [E]luz",
    ], False),
]
RODAPES = ["1a parte", "2ª parte", "3a parte"]


def _linha_de_cifras(letra, acordes, x_letra, fonte, tamanho):
    """Monta a linha de cifras com espaços, como no PDF original."""
    largura_espaco = fonte.text_length(" ", fontsize=tamanho)
    texto, x_atual = "", 8.0
    for indice, acorde in acordes:
        alvo = x_letra + fonte.text_length(letra[:indice], fontsize=tamanho)
        if texto:
            texto += " "
            x_atual += largura_espaco
        espacos = max(0, round((alvo - x_atual) / largura_espaco))
        texto += " " * espacos + acorde
        x_atual += espacos * largura_espaco + fonte.text_length(acorde, fontsize=tamanho)
    return texto


def _pagina_de_louvor(doc, titulo, autor, chordpro, rodape, repetir_titulo):
    fonte = pymupdf.Font("hebo")
    pagina = doc.new_page(width=LARGURA, height=ALTURA)
    pagina.insert_text((LARGURA - 70, 24), "Índice", fontsize=12, fontname="helv")
    pagina.insert_link({"kind": pymupdf.LINK_GOTO, "page": 0,
                        "from": pymupdf.Rect(LARGURA - 72, 10, LARGURA - 20, 28)})
    y = 56
    if titulo:
        for parte_titulo in titulo.split("\n"):
            largura = fonte.text_length(parte_titulo, fontsize=32)
            pagina.insert_text(((LARGURA - largura) / 2, y), parte_titulo, fontsize=32, fontname="hebo")
            y += 36
        if autor:
            largura = fonte.text_length(autor, fontsize=16)
            pagina.insert_text(((LARGURA - largura) / 2, y - 12), autor, fontsize=16, fontname="hebo")
            y += 12
        y += 24
    elif repetir_titulo:
        pagina.insert_text((40, y), repetir_titulo, fontsize=32, fontname="hebo")
        y += 60
    for linha in chordpro.split("\n"):
        if linha.lower().startswith("intro:"):
            pagina.insert_text((8, y), linha, fontsize=22, fontname="hebo")
            y += 30
            continue
        marcacao = ""
        if linha.startswith("{"):
            marcacao, linha = linha[1:linha.index("}")], linha[linha.index("}") + 1:]
        letra, acordes = separar(linha)
        x_letra = (LARGURA - fonte.text_length(letra, fontsize=22)) / 2
        cifras = _linha_de_cifras(letra, acordes, x_letra, fonte, 22)
        if marcacao:
            # A marcação ocupa o lugar de espaços de mesma largura, sem deslocar os acordes.
            ocupa = round(fonte.text_length(marcacao, fontsize=22) / fonte.text_length(" ", fontsize=22))
            recuo = len(cifras) - len(cifras.lstrip(" "))
            if marcacao.endswith(" "):
                cifras = marcacao + cifras[ocupa:]  # marcação separada, no começo
            else:
                cifras = " " * max(0, recuo - ocupa) + marcacao + cifras.lstrip(" ")  # colada
        pagina.insert_text((8, y), cifras, fontsize=22, fontname="hebo")
        pagina.insert_text((x_letra, y + 26), letra, fontsize=22, fontname="hebo")
        y += 60
    pagina.insert_text((LARGURA - 110, ALTURA - 18), rodape, fontsize=16, fontname="helv")
    return pagina


def gerar_com_indice(caminho=SAIDA_INDICE):
    caminho = Path(caminho)
    caminho.parent.mkdir(parents=True, exist_ok=True)
    doc = pymupdf.open()
    doc.new_page(width=LARGURA, height=ALTURA)  # página 1: índice, preenchida no fim
    inicios = []
    for titulo_indice, titulo, autor, paginas, _quebrado in REPERTORIO_INDICE:
        inicios.append(doc.page_count)
        for numero, chordpro in enumerate(paginas):
            ultima = numero == len(paginas) - 1 and len(paginas) > 1
            rodape = "Ultima  parte" if ultima else RODAPES[numero]
            _pagina_de_louvor(
                doc, titulo if numero == 0 else "", autor if numero == 0 else "", chordpro, rodape,
                titulo_indice if numero == 1 and titulo_indice == "Ciranda do Bem" else "",
            )
    # Índice em duas colunas; cada link cobre o início da linha, como no original.
    indice = doc[0]  # buscar de novo: a referência antiga não vale após criar páginas
    for posicao, (titulo_indice, _t, _a, _p, quebrado) in enumerate(REPERTORIO_INDICE):
        coluna, linha = divmod(posicao, 3)
        x, y = 20 + coluna * 340, 40 + linha * 22
        indice.insert_text((x, y), titulo_indice, fontsize=14, fontname="hebo")
        area = pymupdf.Rect(x - 3, y - 13, x + 12, y + 3)
        if quebrado:
            indice.insert_link({"kind": pymupdf.LINK_URI, "uri": "#", "from": area})
        else:
            indice.insert_link({"kind": pymupdf.LINK_GOTO, "page": inicios[posicao], "from": area})
    doc.set_metadata({"title": "Repertório de exemplo com índice (fictício)", "author": "Letra Viva"})
    doc.save(str(caminho), garbage=4, deflate=True)
    return caminho


if __name__ == "__main__":
    destino = gerar(sys.argv[1] if len(sys.argv) > 1 else SAIDA_PADRAO)
    print(f"PDF de exemplo gerado em {destino}")
    destino_indice = gerar_com_indice(sys.argv[2] if len(sys.argv) > 2 else SAIDA_INDICE)
    print(f"PDF de exemplo com índice gerado em {destino_indice}")
