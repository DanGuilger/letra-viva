#!/usr/bin/env bash
# Build do Letra Viva no Render (Build Command: ./build.sh).
# Exige as variáveis de ambiente do serviço: SECRET_KEY, DATABASE_URL,
# ALLOWED_HOSTS e, opcionalmente, CSRF_TRUSTED_ORIGINS.
set -o errexit
set -o nounset
set -o pipefail

pip install -r requirements.txt
python manage.py collectstatic --noinput
python manage.py migrate --noinput
# Tabela do cache compartilhado usado pelo bloqueio de login em produção.
python manage.py createcachetable
