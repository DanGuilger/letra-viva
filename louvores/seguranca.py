"""Peças de segurança: Content-Security-Policy e bloqueio de login por tentativas."""

from django.conf import settings
from django.core.cache import cache

CSP_PADRAO = (
    "default-src 'self'; "
    "img-src 'self' data:; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)


class ContentSecurityPolicyMiddleware:
    """Aplica uma CSP restritiva (default-src 'self') em todas as respostas."""

    def __init__(self, get_response):
        self.get_response = get_response
        self.politica = getattr(settings, "CONTENT_SECURITY_POLICY", CSP_PADRAO)

    def __call__(self, request):
        response = self.get_response(request)
        response.headers.setdefault("Content-Security-Policy", self.politica)
        return response


# --- Bloqueio de login ---------------------------------------------------

def _limite():
    return getattr(settings, "LOGIN_MAX_TENTATIVAS", 5)


def _duracao():
    return getattr(settings, "LOGIN_BLOQUEIO_SEGUNDOS", 15 * 60)


def ip_do_cliente(request):
    # REMOTE_ADDR não pode ser forjado pelo cliente. Atrás de proxy reverso,
    # configure o proxy para repassar o IP real no REMOTE_ADDR.
    return request.META.get("REMOTE_ADDR", "desconhecido")


def _chaves(usuario, ip):
    usuario = (usuario or "").strip().casefold()
    return [f"login-falhas:usuario:{usuario}", f"login-falhas:ip:{ip}"]


def esta_bloqueado(usuario, ip):
    limite = _limite()
    return any(cache.get(chave, 0) >= limite for chave in _chaves(usuario, ip))


def registrar_falha(usuario, ip):
    for chave in _chaves(usuario, ip):
        falhas = cache.get(chave, 0) + 1
        cache.set(chave, falhas, _duracao())


def limpar_falhas(usuario, ip):
    cache.delete_many(_chaves(usuario, ip))
