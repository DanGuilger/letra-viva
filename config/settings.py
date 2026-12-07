"""
Configurações do projeto Letra Viva.

Tudo o que muda entre ambientes vem de variáveis de ambiente
(SECRET_KEY, DEBUG, ALLOWED_HOSTS, DATABASE_URL, ...). Em desenvolvimento,
um arquivo .env na raiz é carregado automaticamente (veja .env.example).
"""

import os
import warnings
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env")


def env_bool(nome, padrao=False):
    valor = os.environ.get(nome)
    if valor is None:
        return padrao
    return valor.strip().lower() in {"1", "true", "yes", "sim", "on"}


def env_list(nome, padrao=""):
    return [item.strip() for item in os.environ.get(nome, padrao).split(",") if item.strip()]


DEBUG = env_bool("DEBUG", False)

SECRET_KEY = os.environ.get("SECRET_KEY", "")
if not SECRET_KEY:
    if DEBUG:
        SECRET_KEY = "django-insecure-somente-para-desenvolvimento-local"
    else:
        raise ImproperlyConfigured("Defina a variável de ambiente SECRET_KEY.")

ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1" if DEBUG else "")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")


INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "louvores",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    # Toda view exige login, exceto as marcadas com @login_not_required
    # (login e modo público).
    "django.contrib.auth.middleware.LoginRequiredMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "louvores.seguranca.ContentSecurityPolicyMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"


# Banco: SQLite em desenvolvimento, PostgreSQL em produção via DATABASE_URL.
DATABASES = {
    "default": dj_database_url.parse(
        os.environ.get("DATABASE_URL") or f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
    )
}
if DATABASES["default"]["ENGINE"] == "django.db.backends.postgresql":
    # Sem isto, uma conexão travada com o banco segura a thread por minutos.
    # Curto o bastante para o /saude/ responder dentro dos 5 s do Render.
    DATABASES["default"].setdefault("OPTIONS", {})["connect_timeout"] = 3


# Mesmo PBKDF2 do Django (pbkdf2_sha256, mesmas iterações), calculado numa
# thread de baixa prioridade para logins simultâneos não travarem o resto
# (ver louvores/senhas.py). Único da lista: dois hashers com o mesmo nome de
# algoritmo fariam o Django usar o último para verificar.
PASSWORD_HASHERS = ["louvores.senhas.PBKDF2BaixaPrioridade"]

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 8},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]


LANGUAGE_CODE = "pt-br"
TIME_ZONE = "America/Sao_Paulo"
USE_I18N = True
USE_TZ = True


STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

# Em desenvolvimento e nos testes o staticfiles/ ainda não existe (só após collectstatic).
warnings.filterwarnings("ignore", message=r"No directory at: .*staticfiles")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"


# Autenticação
LOGIN_URL = "entrar"
LOGIN_REDIRECT_URL = "painel"
LOGOUT_REDIRECT_URL = "entrar"

# Bloqueio de login: 5 falhas -> 15 minutos, por usuário e por IP.
LOGIN_MAX_TENTATIVAS = 5
LOGIN_BLOQUEIO_SEGUNDOS = 15 * 60

# O contador de tentativas de login usa o cache. Em produção há vários
# processos do Gunicorn, e um cache em memória daria a cada um o próprio
# contador (força bruta distribuída escaparia do bloqueio). Por isso, com
# DEBUG=False o padrão é o cache em banco, compartilhado entre os processos
# (exige `manage.py createcachetable`). O cache em memória fica para
# desenvolvimento ou quando CACHE_BACKEND=locmem é definido explicitamente.
CACHE_BACKEND = os.environ.get("CACHE_BACKEND", "").strip().lower() or (
    "locmem" if DEBUG else "db"
)
if CACHE_BACKEND not in {"db", "locmem"}:
    raise ImproperlyConfigured("CACHE_BACKEND deve ser 'db' ou 'locmem'.")

if CACHE_BACKEND == "db":
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.db.DatabaseCache",
            "LOCATION": "letraviva_cache",
        }
    }
else:
    CACHES = {
        "default": {
            "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
            "LOCATION": "letraviva",
        }
    }

# Cache em memória de cada processo, só para o fragmento da letra do modo
# público (1,5 s): 40 celulares consultando a cada 2 s viram ~1 consulta ao
# banco por processo a cada ciclo. Não precisa ser compartilhado: no pior caso
# um processo mostra a parte anterior por 1,5 s a mais.
CACHES["publico"] = {
    "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
    "LOCATION": "letraviva-publico",
}
PUBLICO_CACHE_SEGUNDOS = 1.5

# Sessão e cookies
SESSION_COOKIE_AGE = 8 * 60 * 60  # 8 horas de inatividade
SESSION_SAVE_EVERY_REQUEST = True
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_HTTPONLY = True
CSRF_COOKIE_SAMESITE = "Lax"

SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"

# Endurecimento de produção (DEBUG=False)
if not DEBUG:
    SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", True)
    # O health check da plataforma pode chegar por HTTP interno, sem redirecionar.
    SECURE_REDIRECT_EXEMPT = [r"^saude/$"]
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.environ.get("SECURE_HSTS_SECONDS", "31536000"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool("SECURE_HSTS_INCLUDE_SUBDOMAINS", True)
    SECURE_HSTS_PRELOAD = env_bool("SECURE_HSTS_PRELOAD", False)
    # Plataformas como Render/Railway terminam o TLS no proxy.
    if env_bool("BEHIND_PROXY", True):
        SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
