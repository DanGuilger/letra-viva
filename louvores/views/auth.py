"""Login com bloqueio após tentativas repetidas."""

from django.contrib.auth.views import LoginView

from ..forms import MENSAGEM_LOGIN_BLOQUEADO, EntrarForm
from ..seguranca import esta_bloqueado, ip_do_cliente, limpar_falhas, registrar_falha


class EntrarView(LoginView):
    template_name = "registration/login.html"
    authentication_form = EntrarForm
    redirect_authenticated_user = True

    def _usuario_ip(self):
        return self.request.POST.get("username", ""), ip_do_cliente(self.request)

    def post(self, request, *args, **kwargs):
        usuario, ip = self._usuario_ip()
        if esta_bloqueado(usuario, ip):
            # Não chega a verificar a senha enquanto o bloqueio durar.
            contexto = self.get_context_data(
                form=self.get_form_class()(request),
                erro_geral=MENSAGEM_LOGIN_BLOQUEADO,
            )
            return self.render_to_response(contexto, status=429)
        return super().post(request, *args, **kwargs)

    def form_invalid(self, form):
        registrar_falha(*self._usuario_ip())
        return super().form_invalid(form)

    def form_valid(self, form):
        limpar_falhas(*self._usuario_ip())
        return super().form_valid(form)
