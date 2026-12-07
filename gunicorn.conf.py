"""
Configuração do Gunicorn em produção (Render, plano gratuito: 512 MB e CPU
fracionada). Start Command: gunicorn config.wsgi --config gunicorn.conf.py

Workers com threads (gthread): enquanto uma thread espera o banco ou calcula
o hash de um login, as outras continuam atendendo, inclusive o /saude/ que o
Render consulta com limite de 5 s. Com workers síncronos, poucos pedidos
lentos ocupavam todos os processos e o Render tirava o serviço do ar (502).
"""

import os

bind = f"0.0.0.0:{os.environ.get('PORT', '10000')}"

worker_class = "gthread"
# 2 processos de ~70 MB cabem com folga nos 512 MB; as threads dão a
# concorrência (o trabalho é quase todo espera de rede até o banco).
workers = int(os.environ.get("GUNICORN_WORKERS", "2"))
threads = int(os.environ.get("GUNICORN_THREADS", "8"))

# Tempo sem sinal de vida até o processo ser reiniciado. Folgado para que
# um processo ocupado sob carga (logins levam ~3 s de CPU no plano gratuito,
# e vários juntos somam bem mais) fique lento, mas não seja morto.
timeout = 120
graceful_timeout = 30
keepalive = 5

# Carrega o Django antes do fork: os processos dividem a memória do código.
preload_app = True
# Recicla cada processo de tempos em tempos (com variação, um de cada vez)
# para a memória não crescer ao longo de dias.
max_requests = 2000
max_requests_jitter = 200

# Batimento dos workers em memória, não no disco do contêiner.
if os.path.isdir("/dev/shm"):
    worker_tmp_dir = "/dev/shm"
