from django import forms
from django.contrib.auth.forms import AuthenticationForm

from .models import MENSAGEM_TITULO_DUPLICADO, Encontro, Louvor
from .servicos import titulo_em_uso

MENSAGEM_LOGIN_INVALIDO = "Usuário ou senha inválidos."
MENSAGEM_LOGIN_BLOQUEADO = (
    "Muitas tentativas de acesso. Aguarde 15 minutos e tente novamente."
)
LIMITE_CONTEUDO = 20000


class EntrarForm(AuthenticationForm):
    """Login com mensagem genérica: não revela se o usuário existe."""

    error_messages = {
        "invalid_login": MENSAGEM_LOGIN_INVALIDO,
        "inactive": MENSAGEM_LOGIN_INVALIDO,
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Usuário"
        self.fields["password"].label = "Senha"
        self.fields["username"].widget.attrs.update({"autocomplete": "username"})
        for campo in self.fields.values():
            campo.widget.attrs["class"] = "form-control"


class LouvorForm(forms.ModelForm):
    class Meta:
        model = Louvor
        fields = ["titulo", "autor", "conteudo", "ativo", "revisar"]
        labels = {
            "titulo": "Título",
            "autor": "Autor",
            "conteudo": "Letra com cifras",
            "ativo": "Ativo no repertório",
            "revisar": "Precisa de revisão (importado do PDF)",
        }
        help_texts = {
            "ativo": "Louvores não são excluídos: desmarque para tirar das buscas.",
            "revisar": "Desmarque depois de conferir a letra e as cifras.",
        }
        error_messages = {
            "titulo": {"required": "Informe o título do louvor."},
            "conteudo": {"required": "Informe a letra do louvor."},
        }
        widgets = {
            "conteudo": forms.Textarea(attrs={"rows": 12, "spellcheck": "false"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["conteudo"].max_length = LIMITE_CONTEUDO
        self.fields["conteudo"].widget.attrs["maxlength"] = LIMITE_CONTEUDO
        if self.instance.pk is None:
            # No cadastro o louvor nasce ativo e sem marcação de revisão.
            del self.fields["ativo"]
            del self.fields["revisar"]
        _estilizar(self)

    def clean_titulo(self):
        titulo = " ".join(self.cleaned_data["titulo"].split())
        if titulo_em_uso(titulo, excluir_pk=self.instance.pk):
            raise forms.ValidationError(MENSAGEM_TITULO_DUPLICADO, code="duplicado")
        return titulo

    def clean_conteudo(self):
        conteudo = self.cleaned_data["conteudo"].replace("\r\n", "\n").strip()
        if not conteudo:
            raise forms.ValidationError("Informe a letra do louvor.", code="required")
        return conteudo


def _estilizar(form):
    for campo in form.fields.values():
        if isinstance(campo.widget, forms.CheckboxInput):
            campo.widget.attrs["class"] = "form-check-input"
        else:
            campo.widget.attrs["class"] = "form-control"
        if campo.required:
            campo.widget.attrs["aria-required"] = "true"


class EncontroForm(forms.ModelForm):
    class Meta:
        model = Encontro
        fields = ["data", "titulo"]
        labels = {"data": "Data", "titulo": "Título (opcional)"}
        help_texts = {"titulo": "Ex.: Encontro de Natal."}
        error_messages = {"data": {"required": "Informe a data do encontro."}}
        widgets = {"data": forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        _estilizar(self)
