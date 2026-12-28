"""
WSGI config for ceg_project project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/5.2/howto/deployment/wsgi/
"""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'ceg_project.settings')

application = get_wsgi_application()

# Lembretes por push (abertura de CEG e prazo de pagamento): thread só no servidor web (apps/avisos/agendador.py).
from apps.avisos.agendador import iniciar as iniciar_lembretes  # noqa: E402

iniciar_lembretes()
