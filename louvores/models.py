import secrets

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone

from . import cifras

MENSAGEM_TITULO_DUPLICADO = (
    "Já existe um louvor com este título. Altere o título ou edite o louvor existente."
)


class Louvor(models.Model):
    titulo = models.CharField("título", max_length=200)
    autor = models.CharField("autor", max_length=200, blank=True)
    conteudo = models.TextField(
        "letra com cifras",
        help_text=(
            "Coloque as cifras entre colchetes, ex.: [G]. "
            "Deixe uma linha em branco entre as partes."
        ),
    )
    ativo = models.BooleanField("ativo", default=True)
    revisar = models.BooleanField(
        "revisar",
        default=False,
        help_text="Importado do PDF com extração duvidosa.",
    )
    criado_em = models.DateTimeField(auto_now_add=True)
    atualizado_em = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "louvor"
        verbose_name_plural = "louvores"
        ordering = ["titulo"]
        indexes = [models.Index(fields=["titulo"], name="louvor_titulo_idx")]
        constraints = [
            models.UniqueConstraint(
                Lower("titulo"),
                name="louvor_titulo_unico_ci",
                violation_error_message=MENSAGEM_TITULO_DUPLICADO,
            ),
        ]

    def __str__(self):
        return self.titulo

    def partes(self):
        """Lista de partes (texto ChordPro), separadas por linha em branco."""
        return cifras.dividir_partes(self.conteudo)

    @property
    def total_partes(self):
        return len(self.partes())

    def _parte(self, indice):
        partes = self.partes()
        if not 0 <= indice < len(partes):
            raise IndexError(f"O louvor '{self.titulo}' não tem a parte {indice}.")
        return partes[indice]

    def parte_publica(self, indice):
        """Parte `indice` só com a letra, sem cifras (modo público)."""
        return cifras.remover_cifras(self._parte(indice))

    def parte_musico(self, indice):
        """
        Parte `indice` para o modo músico: lista de pares
        (linha_de_cifras, linha_de_letra), com as cifras acima da letra.
        """
        return [
            cifras.separar_cifras_da_letra(linha)
            for linha in self._parte(indice).split("\n")
        ]

    def letra_sem_cifras(self):
        return "\n\n".join(cifras.remover_cifras(parte) for parte in self.partes())


def gerar_codigo_publico():
    return secrets.token_urlsafe(8)


class Encontro(models.Model):
    data = models.DateField("data")
    titulo = models.CharField("título", max_length=200, blank=True)
    codigo_publico = models.CharField(
        "código público", max_length=32, unique=True, editable=False
    )
    item_atual = models.ForeignKey(
        "ItemSequencia",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        verbose_name="item atual",
    )
    parte_atual = models.PositiveIntegerField("parte atual", default=0)
    encerrado_em = models.DateTimeField("encerrado em", null=True, blank=True)
    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="encontros",
        verbose_name="criado por",
    )
    criado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "encontro"
        verbose_name_plural = "encontros"
        ordering = ["-data", "-criado_em"]

    def __str__(self):
        rotulo = f"Encontro de {self.data:%d/%m/%Y}"
        return f"{rotulo} · {self.titulo}" if self.titulo else rotulo

    # --- Controle da exibição ------------------------------------------------

    CAMPOS_EXIBICAO = ["item_atual", "parte_atual", "encerrado_em"]

    def itens_ordenados(self):
        return list(self.itens.select_related("louvor").order_by("ordem"))

    @property
    def em_exibicao(self):
        return self.item_atual_id is not None and self.encerrado_em is None

    @property
    def encerrado(self):
        return self.encerrado_em is not None

    def iniciar(self):
        """Começa (ou recomeça) a exibição na parte 0 do primeiro louvor."""
        itens = self.itens_ordenados()
        if not itens:
            return False
        self.item_atual = itens[0]
        self.parte_atual = 0
        self.encerrado_em = None
        self.save(update_fields=self.CAMPOS_EXIBICAO)
        return True

    def encerrar(self):
        self.item_atual = None
        self.parte_atual = 0
        self.encerrado_em = timezone.now()
        self.save(update_fields=self.CAMPOS_EXIBICAO)

    def _posicao(self, itens):
        for indice, item in enumerate(itens):
            if item.pk == self.item_atual_id:
                return indice
        return None

    def avancar(self):
        """
        Vai para a próxima parte. Ao fim de um louvor, vai para a parte 0 do
        próximo item. Na última parte do último louvor, não faz nada.
        Retorna True se a posição mudou.
        """
        itens = self.itens_ordenados()
        if not itens:
            return False
        posicao = self._posicao(itens)
        if posicao is None:
            return self.iniciar()
        total_partes = max(1, itens[posicao].louvor.total_partes)
        if self.parte_atual + 1 < total_partes:
            self.parte_atual += 1
        elif posicao + 1 < len(itens):
            self.item_atual = itens[posicao + 1]
            self.parte_atual = 0
        else:
            return False
        self.save(update_fields=["item_atual", "parte_atual"])
        return True

    def voltar(self):
        """
        Volta uma parte. Na parte 0, vai para a última parte do louvor anterior.
        Na parte 0 do primeiro louvor, não faz nada (nunca fica negativo).
        """
        itens = self.itens_ordenados()
        posicao = self._posicao(itens)
        if posicao is None:
            return False
        if self.parte_atual > 0:
            self.parte_atual -= 1
        elif posicao > 0:
            anterior = itens[posicao - 1]
            self.item_atual = anterior
            self.parte_atual = max(1, anterior.louvor.total_partes) - 1
        else:
            return False
        self.save(update_fields=["item_atual", "parte_atual"])
        return True

    def estado_exibicao(self):
        """Tudo o que as telas de exibição precisam sobre a posição atual."""
        itens = self.itens_ordenados()
        posicao = self._posicao(itens)
        if posicao is None or self.encerrado:
            return {"itens": itens, "ativo": False}
        item = itens[posicao]
        louvor = item.louvor
        total_partes = max(1, louvor.total_partes)
        parte = min(self.parte_atual, total_partes - 1)
        return {
            "itens": itens,
            "ativo": True,
            "item": item,
            "louvor": louvor,
            "numero_louvor": posicao + 1,
            "total_louvores": len(itens),
            "numero_parte": parte + 1,
            "total_partes": total_partes,
            "linhas_musico": louvor.parte_musico(parte) if louvor.total_partes else [],
            "letra_publica": louvor.parte_publica(parte) if louvor.total_partes else "",
            "e_inicio": posicao == 0 and parte == 0,
            "e_fim": posicao == len(itens) - 1 and parte == total_partes - 1,
        }

    def save(self, *args, **kwargs):
        if not self.codigo_publico:
            codigo = gerar_codigo_publico()
            while Encontro.objects.filter(codigo_publico=codigo).exists():
                codigo = gerar_codigo_publico()
            self.codigo_publico = codigo
        super().save(*args, **kwargs)


class ItemSequencia(models.Model):
    encontro = models.ForeignKey(
        Encontro, on_delete=models.CASCADE, related_name="itens"
    )
    louvor = models.ForeignKey(
        Louvor, on_delete=models.PROTECT, related_name="itens_sequencia"
    )
    ordem = models.PositiveIntegerField("ordem", validators=[MinValueValidator(1)])

    class Meta:
        verbose_name = "item da sequência"
        verbose_name_plural = "itens da sequência"
        ordering = ["ordem"]
        constraints = [
            models.UniqueConstraint(
                fields=["encontro", "ordem"], name="item_ordem_unica_por_encontro"
            ),
            models.CheckConstraint(
                condition=Q(ordem__gt=0), name="item_ordem_positiva"
            ),
        ]

    def __str__(self):
        return f"{self.ordem}. {self.louvor}"
