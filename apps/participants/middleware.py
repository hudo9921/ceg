"""
Sessão do joiner depois do login por e-mail (apps/participants/login_views.py):
- conta antiga, só com WhatsApp (sem e-mail), não entra mais: a sessão dela é encerrada;
- conta sem nome, telefone, nick ou ano de nascimento, ou que ainda não aceitou a versão atual dos Termos e da
  Política (apps/core/legal.py), vai para /me/cadastro/ antes de usar o site.
"""
from urllib.parse import quote

from django.http import JsonResponse
from django.shortcuts import redirect

from apps.auth_otp.email_login import cadastro_completo

from .session_auth import SESSION_KEY, get_session_participant, logout_participant

LIVRES = ('/me/cadastro/', '/me/logout/', '/me/login/', '/static/', '/media/', '/sw.js', '/manifest.webmanifest',
          '/privacidade', '/termos', '/como-funciona')


class CadastroPendenteMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.session.get(SESSION_KEY):
            participant = get_session_participant(request)
            if participant is not None and not participant.email:
                logout_participant(request)  # conta antiga (WhatsApp): agora só se entra pelo e-mail
            elif participant is not None and not cadastro_completo(participant):
                if not request.path.startswith(LIVRES):
                    if request.method != 'GET':
                        return JsonResponse({'success': False, 'message': 'Complete seu cadastro antes de continuar.',
                                             'redirect_url': '/me/cadastro/'}, status=403)
                    return redirect(f'/me/cadastro/?next={quote(request.get_full_path())}')
        return self.get_response(request)
