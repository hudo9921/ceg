"""
Agendador dos lembretes (apps/avisos/lembretes.py) numa thread do próprio site, sem cron nem serviço a mais.
Iniciado em ceg_project/wsgi.py, então só roda no servidor web (Gunicorn ou runserver), nunca em testes ou comandos.
Cada processo do Gunicorn tem a sua thread; a trava no cache (Redis) faz só uma rodar por minuto, e a chave única de
LembreteEnviado garante que nada sai duas vezes mesmo assim.
Uma vez por dia o mesmo laço roda a retenção da LGPD (purge_personal_data): apaga endereço de pacote entregue, códigos
de acesso e comprovantes vencidos, como a Política de privacidade promete, sem depender de cron no servidor.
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
                _retencao_do_dia(cache)
        except Exception:
            logger.exception('Falha ao enviar lembretes')
        finally:
            close_old_connections()
        time.sleep(INTERVALO)


def _retencao_do_dia(cache):
    from django.core.management import call_command
    from django.utils import timezone
    if cache.add(f'retencao-lgpd:{timezone.localdate():%Y%m%d}', os.getpid(), 26 * 3600):
        try:
            call_command('purge_personal_data', verbosity=0)
        except Exception:
            cache.delete(f'retencao-lgpd:{timezone.localdate():%Y%m%d}')  # tenta de novo no próximo minuto
            raise


def iniciar():
    global _iniciado
    if _iniciado or os.environ.get('LEMBRETES_DESLIGADOS') == '1':
        return
    _iniciado = True
    threading.Thread(target=_laco, name='lembretes', daemon=True).start()
