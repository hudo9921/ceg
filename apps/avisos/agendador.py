"""
Agendador dos lembretes (apps/avisos/lembretes.py) numa thread do próprio site, sem cron nem serviço a mais.
Iniciado em ceg_project/wsgi.py, então só roda no servidor web (Gunicorn ou runserver), nunca em testes ou comandos.
Cada processo do Gunicorn tem a sua thread; a trava no cache (Redis) faz só uma rodar por minuto, e a chave única de
LembreteEnviado garante que nada sai duas vezes mesmo assim.
"""
import logging
import os
import threading
import time

logger = logging.getLogger(__name__)

INTERVALO = 60
_iniciado = False


def _laco():
    from django.core.cache import cache
    from django.db import close_old_connections

    from .lembretes import rodar
    time.sleep(20)  # deixa o processo terminar de subir
    while True:
        try:
            if cache.add('lembretes:rodando', os.getpid(), INTERVALO - 5):
                close_old_connections()
                rodar()
        except Exception:
            logger.exception('Falha ao enviar lembretes')
        finally:
            close_old_connections()
        time.sleep(INTERVALO)


def iniciar():
    global _iniciado
    if _iniciado or os.environ.get('LEMBRETES_DESLIGADOS') == '1':
        return
    _iniciado = True
    threading.Thread(target=_laco, name='lembretes', daemon=True).start()
