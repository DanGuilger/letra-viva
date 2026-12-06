"""
Leitura do formato ChordPro simplificado usado no cadastro de louvores.

- Cifras ficam entre colchetes no meio da letra: "[G]Sigo o [D]caminho".
- Partes (estrofes, refrão) são separadas por uma linha em branco.
"""

import re
import unicodedata

CIFRA_RE = re.compile(r"\[([^\[\]\n]*)\]")
SEPARADOR_PARTES_RE = re.compile(r"\n[ \t]*\n")
ESPACOS_RE = re.compile(r"[ \t]{2,}")


def normalizar_quebras(texto):
    return (texto or "").replace("\r\n", "\n").replace("\r", "\n")


def dividir_partes(conteudo):
    """Divide o conteúdo em partes pela linha em branco, descartando partes vazias."""
    texto = normalizar_quebras(conteudo).strip()
    if not texto:
        return []
    partes = []
    for bloco in SEPARADOR_PARTES_RE.split(texto):
        linhas = [linha.rstrip() for linha in bloco.split("\n")]
        bloco = "\n".join(linhas).strip("\n")
        if bloco.strip():
            partes.append(bloco)
    return partes


def remover_cifras_linha(linha):
    sem_cifras = CIFRA_RE.sub("", linha)
    # Colchetes soltos (digitação incompleta) também não vão para o público.
    sem_cifras = sem_cifras.replace("[", "").replace("]", "")
    return ESPACOS_RE.sub(" ", sem_cifras).strip()


def remover_cifras(texto):
    """Remove as cifras e descarta linhas que só tinham cifra."""
    linhas = (remover_cifras_linha(linha) for linha in normalizar_quebras(texto).split("\n"))
    return "\n".join(linha for linha in linhas if linha)


def separar_cifras_da_letra(linha):
    """
    Converte uma linha ChordPro em (linha_de_cifras, linha_de_letra),
    com cada cifra posicionada na coluna da sílaba em que aparece.
    """
    pedacos_letra = []
    cifras = []
    coluna = 0
    inicio = 0
    for achado in CIFRA_RE.finditer(linha):
        trecho = linha[inicio:achado.start()]
        pedacos_letra.append(trecho)
        coluna += len(trecho)
        cifra = achado.group(1).strip()
        if cifra:
            cifras.append((coluna, cifra))
        inicio = achado.end()
    pedacos_letra.append(linha[inicio:])
    letra = "".join(pedacos_letra).rstrip()

    linha_cifras = ""
    for posicao, cifra in cifras:
        if len(linha_cifras) < posicao:
            linha_cifras += " " * (posicao - len(linha_cifras))
        elif linha_cifras:
            linha_cifras += " "
        linha_cifras += cifra
    return linha_cifras.rstrip(), letra


def tem_cifra(texto):
    return bool(CIFRA_RE.search(texto or ""))


def normalizar_busca(texto):
    """Minúsculas e sem acentos, para busca que ignora caixa e acentuação."""
    decomposto = unicodedata.normalize("NFKD", texto or "")
    sem_acentos = "".join(c for c in decomposto if not unicodedata.combining(c))
    return ESPACOS_RE.sub(" ", sem_acentos.casefold())
