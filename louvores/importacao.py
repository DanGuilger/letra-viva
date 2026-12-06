"""
Importação do repertório em PDF (letra e cifra juntas) para o formato ChordPro.

Como o PDF é lido:
- Cada linha visual é montada a partir dos caracteres do PyMuPDF (rawdict),
  com a posição horizontal de cada caractere.
- Título: linha com fonte bem maior que a do corpo do texto.
- Autor: linha logo após o título no formato "Autor: Fulano".
- Linha de cifras: todos os itens da linha são acordes (G, Em, C#m7, F/A...).
  Cada acorde é encaixado na letra da linha de baixo pela posição horizontal,
  virando "[G]Sigo o [D]caminho".
- Partes: espaço vertical maior que o normal entre linhas, ou troca de página.

Quando algo parece incompleto, o louvor é marcado com `revisar=True` e o
motivo aparece no relatório do comando.
"""

import re
import statistics
from dataclasses import dataclass, field

import pymupdf

ACORDE_RE = re.compile(
    r"^[A-G][#b]?"
    r"(?:m|maj|min|dim|aug|sus|add|M|°|º|\+|-)?"
    r"[0-9]*"
    r"(?:\([^)\s]*\))?"
    r"(?:(?:sus|add|maj|M|b|#|\+|-)?[0-9]+)*"
    r"(?:/[A-G][#b]?)?$"
)
ROTULO_INSTRUMENTAL_RE = re.compile(
    r"^(intro|introdução|solo|final|ponte|instrumental|riff)\s*:\s*(.*)$", re.IGNORECASE
)
AUTOR_RE = re.compile(
    r"^(autor|autora|autoria|composição|letra e música)\s*:\s*(.+)$", re.IGNORECASE
)
NUMERACAO_TITULO_RE = re.compile(r"^\d+\s*[-.–)]\s*")
RODAPE_RE = re.compile(r"^(\d+|p[áa]gina\s+\d+(\s+de\s+\d+)?)$", re.IGNORECASE)

FATOR_TITULO = 1.2  # título: fonte pelo menos 20% maior que o corpo
FATOR_PARTE = 1.5  # nova parte: espaço vertical 50% maior que o normal


@dataclass
class Linha:
    pagina: int
    y: float
    texto: str
    xs: list  # posição x inicial de cada caractere de `texto`
    tamanho: float


@dataclass
class LouvorExtraido:
    titulo: str
    autor: str = ""
    linhas: list = field(default_factory=list)  # ChordPro; "" separa partes
    motivos_revisao: list = field(default_factory=list)

    @property
    def conteudo(self):
        texto = "\n".join(self.linhas)
        texto = re.sub(r"\n{3,}", "\n\n", texto)
        return texto.strip()

    @property
    def tem_cifras(self):
        return "[" in self.conteudo

    @property
    def parece_louvor(self):
        """Capas e textos soltos com fonte grande não têm cifra nem várias linhas."""
        linhas = [linha for linha in self.conteudo.split("\n") if linha.strip()]
        return self.tem_cifras or len(linhas) >= 2

    @property
    def revisar(self):
        return bool(self.motivos_revisao)

    def marcar(self, motivo):
        if motivo not in self.motivos_revisao:
            self.motivos_revisao.append(motivo)


# --- Leitura das linhas do PDF -----------------------------------------------

def _linhas_da_pagina(pagina, numero):
    agrupadas = []  # [(y, [(x0, x1, char, tamanho)])]
    for bloco in pagina.get_text("rawdict")["blocks"]:
        if bloco.get("type") != 0:
            continue
        for linha in bloco["lines"]:
            for span in linha["spans"]:
                chars = span.get("chars") or []
                if not chars:
                    continue
                y = span["origin"][1]
                grupo = next((g for g in agrupadas if abs(g[0] - y) <= 1.5), None)
                if grupo is None:
                    grupo = (y, [])
                    agrupadas.append(grupo)
                for c in chars:
                    grupo[1].append((c["bbox"][0], c["bbox"][2], c["c"], span["size"]))

    linhas = []
    for y, chars in sorted(agrupadas, key=lambda g: g[0]):
        chars.sort(key=lambda c: c[0])
        texto, xs = [], []
        fim_anterior = None
        tamanho = max(c[3] for c in chars)
        for x0, x1, caractere, tam in chars:
            # Espaço "implícito": texto posicionado com folga, sem caractere de espaço.
            if fim_anterior is not None and x0 - fim_anterior > tam * 0.25 and texto and texto[-1] != " ":
                texto.append(" ")
                xs.append(fim_anterior)
            texto.append(caractere)
            xs.append(x0)
            fim_anterior = x1
        conteudo = "".join(texto)
        # Remove espaços das pontas mantendo xs alinhado.
        inicio = len(conteudo) - len(conteudo.lstrip())
        conteudo_limpo = conteudo.strip()
        if not conteudo_limpo:
            continue
        linhas.append(Linha(numero, y, conteudo_limpo, xs[inicio:inicio + len(conteudo_limpo)], tamanho))
    return linhas


def ler_linhas(caminho):
    with pymupdf.open(caminho) as documento:
        linhas, paginas_sem_texto = [], []
        for numero, pagina in enumerate(documento, start=1):
            da_pagina = _linhas_da_pagina(pagina, numero)
            if not da_pagina:
                paginas_sem_texto.append(numero)
            linhas.extend(da_pagina)
    return linhas, paginas_sem_texto


# --- Interpretação ------------------------------------------------------------

def eh_linha_de_cifras(texto):
    itens = texto.split()
    return bool(itens) and all(ACORDE_RE.match(item) for item in itens)


def parece_cifra_misturada(texto):
    itens = texto.split()
    acordes = sum(1 for item in itens if ACORDE_RE.match(item))
    return len(itens) >= 3 and acordes / len(itens) >= 0.5


def _acordes_com_posicao(linha):
    """[(x, acorde)] a partir de uma linha de cifras."""
    resultado = []
    for achado in re.finditer(r"\S+", linha.texto):
        resultado.append((linha.xs[achado.start()], achado.group()))
    return resultado


def juntar_cifras_e_letra(linha_cifras, linha_letra, louvor):
    """Encaixa cada acorde na letra pela posição horizontal -> ChordPro."""
    texto = linha_letra.texto
    xs = linha_letra.xs
    insercoes = []
    largura_media = (xs[-1] - xs[0]) / max(1, len(xs) - 1) if len(xs) > 1 else 6
    for x, acorde in _acordes_com_posicao(linha_cifras):
        indice = next((i for i, xi in enumerate(xs) if xi >= x - 1.0), None)
        if indice is None:
            if x - xs[-1] > largura_media * 6:
                louvor.marcar("cifra muito além do fim da letra")
            indice = len(texto)
        insercoes.append((indice, acorde))
    for indice, acorde in sorted(insercoes, key=lambda item: item[0], reverse=True):
        texto = f"{texto[:indice]}[{acorde}]{texto[indice:]}"
    return texto


def so_cifras(texto):
    return "  ".join(f"[{acorde}]" for acorde in texto.split())


def _espaco_normal(linhas):
    espacos = [
        b.y - a.y
        for a, b in zip(linhas, linhas[1:])
        if a.pagina == b.pagina and b.y > a.y
    ]
    return statistics.median(espacos) if espacos else 0


def interpretar(linhas):
    """Transforma as linhas do PDF em louvores extraídos."""
    linhas = [linha for linha in linhas if not RODAPE_RE.match(linha.texto)]
    if not linhas:
        return []

    tamanhos = [linha.tamanho for linha in linhas for _ in linha.texto]
    corpo = statistics.mode(round(t, 1) for t in tamanhos)
    espaco = _espaco_normal([linha for linha in linhas if linha.tamanho < corpo * FATOR_TITULO])

    louvores = []
    atual = None
    anterior = None
    pendente_cifras = None  # linha de cifras esperando a letra de baixo

    def descarregar_cifras():
        nonlocal pendente_cifras
        if pendente_cifras is not None and atual is not None:
            atual.linhas.append(so_cifras(pendente_cifras.texto))
        pendente_cifras = None

    for linha in linhas:
        if linha.tamanho >= corpo * FATOR_TITULO:
            descarregar_cifras()
            titulo = NUMERACAO_TITULO_RE.sub("", " ".join(linha.texto.split()))
            atual = LouvorExtraido(titulo=titulo[:200])
            if len(titulo) > 200:
                atual.marcar("título longo demais (cortado)")
            louvores.append(atual)
            anterior = linha
            continue
        if atual is None:
            continue  # capa ou texto antes do primeiro título

        autor = AUTOR_RE.match(linha.texto)
        if autor and not atual.linhas and not atual.autor:
            atual.autor = autor.group(2).strip()[:200]
            anterior = linha
            continue

        nova_parte = anterior is not None and atual.linhas and (
            linha.pagina != anterior.pagina
            or (espaco and linha.y - anterior.y > espaco * FATOR_PARTE)
        )
        if nova_parte:
            descarregar_cifras()
            atual.linhas.append("")

        rotulo = ROTULO_INSTRUMENTAL_RE.match(linha.texto)
        if rotulo and eh_linha_de_cifras(rotulo.group(2)):
            descarregar_cifras()
            atual.linhas.append(so_cifras(rotulo.group(2)))
        elif eh_linha_de_cifras(linha.texto):
            descarregar_cifras()
            pendente_cifras = linha
        else:
            if "�" in linha.texto:
                atual.marcar("caracteres ilegíveis")
            if parece_cifra_misturada(linha.texto):
                atual.marcar("linha com cifra e letra misturadas")
            if pendente_cifras is not None:
                atual.linhas.append(juntar_cifras_e_letra(pendente_cifras, linha, atual))
                pendente_cifras = None
            else:
                atual.linhas.append(linha.texto)
        anterior = linha
    descarregar_cifras()

    for louvor in louvores:
        linhas_de_letra = [
            linha for linha in louvor.conteudo.split("\n") if re.sub(r"\[[^\]]*\]", "", linha).strip()
        ]
        if len(linhas_de_letra) < 2:
            louvor.marcar("letra muito curta")
    return louvores


def extrair_louvores(caminho):
    linhas, paginas_sem_texto = ler_linhas(caminho)
    return interpretar(linhas), paginas_sem_texto
