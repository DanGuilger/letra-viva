import secrets

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower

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
