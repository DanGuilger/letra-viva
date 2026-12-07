"""
Hash de senha em baixa prioridade de CPU.

No plano gratuito do Render a CPU é uma fração de núcleo, e cada login gasta
~3 s dela no PBKDF2. Quatro músicos entrando juntos tomavam a CPU de todo o
resto: o /saude/ chegava a 5 s (limite do health check do Render) e o modo
público travava.

O algoritmo, o formato e as iterações são os do PBKDF2PasswordHasher do Django
(pbkdf2_sha256): as senhas já gravadas continuam válidas e nada é recalculado.
Muda só ONDE o cálculo roda: numa thread própria por processo, um hash por vez,
com prioridade mínima (nice 19). O Linux então dá a CPU primeiro ao /saude/ e
ao modo público, e o hash usa a sobra: o login fica mais lento sob carga, mas
o resto do sistema não para.
"""

import os
import threading
from concurrent.futures import ThreadPoolExecutor

from django.contrib.auth.hashers import PBKDF2PasswordHasher

PRIORIDADE_DO_HASH = 19  # nice máximo: só usa a CPU que ninguém mais quer

_trava = threading.Lock()
_executor = None
_pid_do_executor = None


def _baixar_prioridade_da_thread():
    # No Linux o nice vale por thread: só a thread do hash fica em baixa prioridade.
    if hasattr(os, "setpriority") and hasattr(threading, "get_native_id"):
        try:
            os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), PRIORIDADE_DO_HASH)
        except OSError:
            pass


def executor_de_hash():
    """Executor do processo atual (recriado após o fork do Gunicorn)."""
    global _executor, _pid_do_executor
    with _trava:
        if _executor is None or _pid_do_executor != os.getpid():
            _executor = ThreadPoolExecutor(
                max_workers=1,
                thread_name_prefix="hash-senha",
                initializer=_baixar_prioridade_da_thread,
            )
            _pid_do_executor = os.getpid()
        return _executor


class PBKDF2BaixaPrioridade(PBKDF2PasswordHasher):
    """PBKDF2 do Django (mesmo algoritmo e formato), calculado em baixa prioridade."""

    def encode(self, password, salt, iterations=None):
        calcular = super().encode
        return executor_de_hash().submit(calcular, password, salt, iterations).result()
