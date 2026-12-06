from django import forms
from django.contrib.auth.forms import AuthenticationForm

MENSAGEM_LOGIN_INVALIDO = "Usuário ou senha inválidos."
MENSAGEM_LOGIN_BLOQUEADO = (
    "Muitas tentativas de acesso. Aguarde 15 minutos e tente novamente."
)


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
