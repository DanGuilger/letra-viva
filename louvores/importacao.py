"""
Importação do repertório em PDF (letra e cifra juntas) para o formato ChordPro.

Dois layouts são reconhecidos:

1. PDF com índice (como a pasta da Mocidade, exportada de slides): a página 1
   tem um índice com links para a página inicial de cada música. Cada música
   ocupa as páginas até o início da próxima, e cada página vira uma parte.
   Rodapés como "1a parte", "Última parte" e o botão "Índice" são ignorados.
2. PDF corrido (sem índice): regras abaixo.

Como o PDF corrido é lido:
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
from difflib import SequenceMatcher

import pymupdf

from .cifras import normalizar_busca

_RAIZ = r"[A-G](?:#|b|♯|♭)?"
_EXTENSAO = r"(?:maj|min|dim|aug|sus|add|m|M|°|º|\+|-|\*|[0-9]|#|b|♯|♭|\([^()\s]*\))*"
# Acordes como G, Em, C#m7, F7M, G7(13)(9), D7+, C#m5-, F#m**, B♭, F/A, F#/4.
ACORDE_RE = re.compile(rf"^{_RAIZ}{_EXTENSAO}(?:/(?:{_RAIZ}|[0-9]+){_EXTENSAO})?$")
# Marcações aceitas numa linha de cifras: (2x), bis, Intro:, [Intro], |, %.
ANOTACAO_CIFRA_RE = re.compile(
    r"^(\(?\d+\s*x\)?|x\d+|\(?bis\)?|"
    r"\[?(intro|introdução|solo|final|ponte|refrão|riff|instrumental)\]?:?|[|/%-]+)$",
    re.IGNORECASE,
)
# Marcação de repetição colada no acorde: "(4x)Am".
MARCACAO_COLADA_RE = re.compile(r"^(\(\d+\s*x\))(.+)$", re.IGNORECASE)
# Extensão solta, separada do acorde por espaço: "Bb7 4(6)".
EXTENSAO_SOLTA_RE = re.compile(r"^\d+(\([^()\s]*\))*$")
ROTULO_INSTRUMENTAL_RE = re.compile(
    r"^(intro|introdução|solo|final|ponte|instrumental|riff)\s*:\s*(.*)$", re.IGNORECASE
)
AUTOR_RE = re.compile(
    r"^(autor|autora|autoria|composição|letra e música)\s*:\s*(.+)$", re.IGNORECASE
)
NUMERACAO_TITULO_RE = re.compile(r"^\d+\s*[-.–)]\s*")
RODAPE_RE = re.compile(r"^(\d+|p[áa]gina\s+\d+(\s+de\s+\d+)?)$", re.IGNORECASE)
# Rodapés e botões dos slides: "1a parte", "2ª parte", "Ultima  parte", "Índice", "⏩".
RODAPE_SLIDE_RE = re.compile(
    r"^(\d+\s*[aªº°]?\s*parte|[uú]ltima\s+parte|[íi]ndice|⏩+)$", re.IGNORECASE
)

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
    falha: str = ""  # preenchido quando a música não pôde ser extraída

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

def _linhas_da_pagina(pagina, numero, ignorar=None):
    """Linhas visuais da página. Spans cujo texto casa com `ignorar` são descartados."""
    agrupadas = []  # [(y, [(x0, x1, char, tamanho)])]
    for bloco in pagina.get_text("rawdict")["blocks"]:
        if bloco.get("type") != 0:
            continue
        for linha in bloco["lines"]:
            for span in linha["spans"]:
                chars = span.get("chars") or []
                if not chars:
                    continue
                if ignorar and ignorar.match("".join(c["c"] for c in chars).strip()):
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

def _eh_acorde(item):
    """Acorde, inclusive entre parênteses: "(A7)", "(D" e "C7)" em "(D C7)"."""
    if ACORDE_RE.match(item):
        return True
    sem_parenteses = item[1:] if item.startswith("(") else item
    sem_parenteses = sem_parenteses[:-1] if sem_parenteses.endswith(")") and "(" not in sem_parenteses else sem_parenteses
    return sem_parenteses != item and bool(ACORDE_RE.match(sem_parenteses))


def eh_linha_de_cifras(texto):
    """Todos os itens são acordes ou marcações, e há pelo menos um acorde."""
    itens = texto.split()
    acordes = 0
    for item in itens:
        colada = MARCACAO_COLADA_RE.match(item)  # "(4x)Am"
        if _eh_acorde(item) or (colada and _eh_acorde(colada.group(2))):
            acordes += 1
        elif not (ANOTACAO_CIFRA_RE.match(item) or EXTENSAO_SOLTA_RE.match(item)):
            return False
    return acordes > 0


def parece_cifra_misturada(texto):
    itens = texto.split()
    acordes = sum(1 for item in itens if _eh_acorde(item))
    return len(itens) >= 3 and acordes / len(itens) >= 0.5


def _acordes_com_posicao(linha):
    """[(x, acorde)] a partir de uma linha de cifras."""
    resultado = []
    for achado in re.finditer(r"\S+", linha.texto):
        resultado.append((linha.xs[achado.start()], achado.group()))
    return resultado


def juntar_cifras_e_letra(linha_cifras, linha_letra, louvor):
    """
    Encaixa cada acorde na letra pela posição horizontal -> ChordPro.
    Cada acorde vai para o caractere da letra mais próximo; se cair num espaço,
    passa para o início da palavra seguinte.
    """
    texto = linha_letra.texto
    xs = linha_letra.xs
    largura_media = (xs[-1] - xs[0]) / max(1, len(xs) - 1) if len(xs) > 1 else 6
    insercoes = []
    for x, acorde in _acordes_com_posicao(linha_cifras):
        if x > xs[-1] + largura_media:
            if x - xs[-1] > largura_media * 6:
                louvor.marcar("cifra muito além do fim da letra")
            indice = len(texto)
        else:
            indice = min(range(len(xs)), key=lambda i: abs(xs[i] - x))
            while indice < len(texto) and texto[indice] == " ":
                indice += 1
        insercoes.append((indice, acorde))
    # Insere da direita para a esquerda; no mesmo caractere, mantém a ordem da linha.
    ordenadas = sorted(enumerate(insercoes), key=lambda item: (item[1][0], item[0]), reverse=True)
    for _, (indice, acorde) in ordenadas:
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
            if "\ufffd" in linha.texto:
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
        _verificar_tamanho(louvor)
    return louvores


def _verificar_tamanho(louvor):
    linhas_de_letra = [
        linha for linha in louvor.conteudo.split("\n") if re.sub(r"\[[^\]]*\]", "", linha).strip()
    ]
    if len(linhas_de_letra) < 2:
        louvor.marcar("letra muito curta")


# --- Layout com índice (pasta exportada de slides) ---------------------------

MINIMO_LINKS_INDICE = 3
SEMELHANCA_TITULO = 0.6


@dataclass
class EntradaIndice:
    titulo: str
    pagina: int | None  # índice 0-based no documento; None = link quebrado


def _semelhanca(a, b):
    """Semelhança entre títulos, tolerando grafia e palavras em outra ordem."""
    a, b = normalizar_busca(a).strip(), normalizar_busca(b).strip()
    direta = SequenceMatcher(None, a, b).ratio()
    palavras = SequenceMatcher(None, " ".join(sorted(re.findall(r"\w+", a))),
                               " ".join(sorted(re.findall(r"\w+", b)))).ratio()
    return max(direta, palavras)


def _limpar_titulo(texto):
    return " ".join(texto.replace("⏩", " ").split())


def ler_indice(documento):
    """
    Entradas do índice da página 1, na ordem do índice. Cada link aponta para
    a seta "⏩" de uma linha; o título é a linha (da mesma coluna) que começa
    na posição do link. Retorna None se o PDF não tiver índice com links.
    """
    if documento.page_count < 2:
        return None
    pagina = documento[0]
    links = pagina.get_links()
    if sum(1 for link in links if link.get("kind") == pymupdf.LINK_GOTO) < MINIMO_LINKS_INDICE:
        return None

    linhas = []
    for bloco in pagina.get_text("dict")["blocks"]:
        for linha in bloco.get("lines", []):
            texto = _limpar_titulo("".join(span["text"] for span in linha["spans"]))
            if texto:
                linhas.append((pymupdf.Rect(linha["bbox"]), texto))

    entradas, usadas = [], set()
    for link in links:
        area = link["from"]
        candidatas = [
            (i, texto) for i, (caixa, texto) in enumerate(linhas)
            if i not in usadas
            and caixa.y0 - 4 <= (area.y0 + area.y1) / 2 <= caixa.y1 + 4
            and area.x0 - 6 <= caixa.x0 <= area.x1 + 6
        ]
        if not candidatas:
            continue
        i, texto = candidatas[0]
        usadas.add(i)
        alvo = link.get("page") if link.get("kind") == pymupdf.LINK_GOTO else None
        entradas.append(EntradaIndice(texto, alvo if alvo is not None and alvo > 0 else None))
    return entradas


def _linhas_de_conteudo(pagina, numero):
    return [
        linha for linha in _linhas_da_pagina(pagina, numero, ignorar=RODAPE_SLIDE_RE)
        if not RODAPE_SLIDE_RE.match(linha.texto) and _limpar_titulo(linha.texto)
    ]


def _localizar_pelo_titulo(documento, titulo, ocupadas):
    """Página onde a música começa, para links quebrados do índice."""
    melhor, nota = None, 0.0
    for numero in range(1, documento.page_count):
        if numero in ocupadas:
            continue
        for linha in _linhas_de_conteudo(documento[numero], numero)[:3]:
            semelhanca = _semelhanca(linha.texto, titulo)
            if semelhanca > nota:
                melhor, nota = numero, semelhanca
    return melhor if nota >= 0.8 else None


def _converter_pagina(linhas, louvor):
    """Linhas de uma página -> linhas ChordPro (cifra acima da letra vira [G]letra)."""
    saida = []
    pendente = None
    for linha in linhas:
        if eh_linha_de_cifras(linha.texto):
            if pendente is not None:
                saida.append(so_cifras(pendente.texto))
            pendente = linha
            continue
        if "\ufffd" in linha.texto:
            louvor.marcar("caracteres ilegíveis")
        if parece_cifra_misturada(linha.texto):
            louvor.marcar("linha com cifra e letra misturadas")
        if pendente is not None:
            saida.append(juntar_cifras_e_letra(pendente, linha, louvor))
            pendente = None
        else:
            saida.append(" ".join(linha.texto.split()))
    if pendente is not None:
        saida.append(so_cifras(pendente.texto))
    return saida


def _mesma_fonte_do_titulo(linha, titulo):
    return linha.tamanho >= titulo.tamanho * 0.9 and not eh_linha_de_cifras(linha.texto)


def _cabecalho(linhas, titulo_indice, louvor):
    """
    Separa título e autor do começo da primeira página e devolve as linhas de
    conteúdo. O título é a linha (entre as primeiras) mais parecida com o título
    do índice, unida às vizinhas com a mesma fonte (títulos em duas linhas). O
    autor é a linha logo abaixo, menor que o título, se estiver próxima e não
    for cifra.
    """
    candidatas = [(i, _semelhanca(linha.texto, titulo_indice)) for i, linha in enumerate(linhas[:4])]
    if not candidatas:
        louvor.marcar("página inicial sem texto")
        return linhas
    i, nota = max(candidatas, key=lambda c: c[1])
    if nota < SEMELHANCA_TITULO:
        louvor.marcar("título do índice não encontrado na página")
        return linhas

    primeira = ultima = i
    while primeira > 0 and _mesma_fonte_do_titulo(linhas[primeira - 1], linhas[i]):
        primeira -= 1
    while ultima + 1 < len(linhas) and _mesma_fonte_do_titulo(linhas[ultima + 1], linhas[i])             and linhas[ultima + 1].y - linhas[ultima].y <= linhas[i].tamanho * 1.6:
        ultima += 1
    titulo = _limpar_titulo(" ".join(linha.texto for linha in linhas[primeira:ultima + 1]))
    # Título todo em maiúsculas: a grafia do índice costuma ser melhor.
    louvor.titulo = (_limpar_titulo(titulo_indice) if titulo.isupper() else titulo)[:200]

    antes = linhas[:primeira]
    if antes:
        louvor.marcar("texto acima do título")
    inicio = ultima + 1
    if inicio < len(linhas):
        seguinte, base = linhas[inicio], linhas[ultima]
        perto = seguinte.y - base.y <= base.tamanho * 1.6
        if perto and not eh_linha_de_cifras(seguinte.texto) and seguinte.tamanho < linhas[i].tamanho:
            autor = AUTOR_RE.match(seguinte.texto.strip())
            louvor.autor = _limpar_titulo(autor.group(2) if autor else seguinte.texto)[:200]
            inicio += 1
    return antes + linhas[inicio:]


def extrair_por_indice(documento, entradas):
    """Uma música por entrada do índice; cada página da música vira uma parte."""
    ocupadas = {e.pagina for e in entradas if e.pagina is not None}
    for entrada in entradas:
        if entrada.pagina is None:
            entrada.pagina = _localizar_pelo_titulo(documento, entrada.titulo, ocupadas)
            if entrada.pagina is not None:
                ocupadas.add(entrada.pagina)

    louvores = []
    validas = sorted((e for e in entradas if e.pagina is not None), key=lambda e: e.pagina)
    inicios = [e.pagina for e in validas]
    for entrada in entradas:
        louvor = LouvorExtraido(titulo=_limpar_titulo(entrada.titulo)[:200])
        louvores.append(louvor)
        if entrada.pagina is None:
            louvor.falha = "link do índice quebrado e título não encontrado nas páginas"
            continue
        posicao = inicios.index(entrada.pagina)
        fim = inicios[posicao + 1] if posicao + 1 < len(inicios) else documento.page_count

        for numero in range(entrada.pagina, fim):
            linhas = _linhas_de_conteudo(documento[numero], numero)
            if numero == entrada.pagina:
                linhas = _cabecalho(linhas, entrada.titulo, louvor)
            elif linhas and _semelhanca(linhas[0].texto, louvor.titulo) >= 0.85:
                linhas = linhas[1:]  # título repetido no topo da continuação
            if not linhas:
                if not documento[numero].get_text().strip():
                    louvor.marcar(f"página {numero + 1} sem texto")
                continue
            if louvor.linhas:
                louvor.linhas.append("")  # cada página é uma parte
            louvor.linhas.extend(_converter_pagina(linhas, louvor))
        _verificar_tamanho(louvor)
    return louvores


def extrair_louvores(caminho):
    """Retorna (louvores, páginas sem texto), escolhendo o layout do PDF."""
    with pymupdf.open(caminho) as documento:
        entradas = ler_indice(documento)
        if entradas:
            louvores = extrair_por_indice(documento, entradas)
            sem_texto = [n + 1 for n in range(1, documento.page_count) if not documento[n].get_text().strip()]
            return louvores, sem_texto
    linhas, paginas_sem_texto = ler_linhas(caminho)
    return interpretar(linhas), paginas_sem_texto
