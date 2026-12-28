"""
Equipe das GOMs: aceite dos Termos e e-mail de recuperação (decisão de 2026-12-28).

- Quem entra no painel (contas que pedem 2FA, apps.core.two_factor.requires_two_factor) precisa de um e-mail e do
  aceite da versão atual dos Termos e da Política (apps/core/legal.VERSAO). Falta algo: o painel manda para
  /painel/termos/ antes de qualquer outra tela. O convite (views.invite_accept) já pede os dois.
- "Esqueci a senha" (/entrar/esqueci/...): o Django manda um link de uso único para o e-mail da conta (vale 1 hora,
  PASSWORD_RESET_TIMEOUT). Trocar a senha NÃO pula o autenticador: o 2FA continua pedido no próximo login.
  A resposta é a mesma exista ou não a conta (não revela quem é da equipe) e há limite de pedidos por IP.
"""
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.urls import reverse, reverse_lazy
from django.utils import timezone

from apps.core import legal

from .forms import EquipeTermosForm, _style

LIMITE_PEDIDOS = 5          # pedidos de recuperação por IP
JANELA_PEDIDOS = 60 * 60    # em 1 hora


def da_equipe(user):
    """Conta do painel: staff, plataforma ou membro ativo de uma GOM (as mesmas de requires_two_factor)."""
    if not (user and user.is_authenticated and user.is_active):
        return False
    if user.is_staff or user.is_superuser:
        return True
    from .access import is_gom_member
    return is_gom_member(user)


def aceitou(user):
    aceite = getattr(user, 'aceite_termos', None)
    return bool(user.email) and aceite is not None and aceite.versao == legal.VERSAO


def registrar_aceite(user):
    from .models import AceiteTermosEquipe
    AceiteTermosEquipe.objects.update_or_create(user=user, defaults={'versao': legal.VERSAO, 'aceito_em': timezone.now()})


class EquipeTermosMiddleware:
    """Depois do 2FA (o middleware dele vem antes e cuida de quem não confirmou o código): conta da equipe sem e-mail
    ou sem o aceite atual vai para /painel/termos/."""
    LIVRES = ('/painel/termos/', '/entrar/', '/admin/logout/', '/admin/seguranca/2fa/', '/static/', '/media/',
              '/termos/', '/privacidade/', '/health/', '/sw.js', '/manifest.webmanifest')

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        user = getattr(request, 'user', None)
        if (user is not None and user.is_authenticated and not request.path.startswith(self.LIVRES)
                and da_equipe(user) and not aceitou(user)):
            url = f"{reverse('equipe_termos')}?next={request.get_full_path()}"
            if request.headers.get('x-requested-with') == 'XMLHttpRequest' or request.method != 'GET':
                return JsonResponse({'success': False, 'message': 'Aceite os Termos de uso para continuar.',
                                     'redirect': url}, status=403)
            return redirect(url)
        return self.get_response(request)


def equipe_termos(request):
    from apps.participants.session_auth import safe_next_url
    if not request.user.is_authenticated:
        return redirect('backoffice_login')
    if not da_equipe(request.user):
        raise PermissionDenied('Esta página é só para a equipe dos GOMs.')
    destino = safe_next_url(request, request.GET.get('next') or request.POST.get('next', ''), reverse('backoffice_home'))
    form = EquipeTermosForm(request.POST or None, user=request.user, initial={'email': request.user.email})
    if request.method == 'POST' and form.is_valid():
        user = request.user
        if user.email != form.cleaned_data['email']:
            user.email = form.cleaned_data['email']
            user.save(update_fields=['email'])
        registrar_aceite(user)
        messages.success(request, 'Tudo certo. Obrigado por aceitar os termos.')
        return redirect(destino)
    return render(request, 'goms/equipe_termos.html', {'form': form, 'next': destino, 'versao': legal.VERSAO})


class EsqueciSenhaView(auth_views.PasswordResetView):
    template_name = 'goms/senha/pedir.html'
    email_template_name = 'goms/senha/email.txt'
    subject_template_name = 'goms/senha/assunto.txt'
    success_url = reverse_lazy('equipe_senha_enviada')

    def get_form(self, form_class=None):
        return _style(super().get_form(form_class))

    def form_valid(self, form):
        from apps.participants.session_auth import get_client_ip
        chave = f'senha-pedidos:{get_client_ip(self.request) or "sem-ip"}'
        cache.add(chave, 0, JANELA_PEDIDOS)
        if cache.incr(chave) > LIMITE_PEDIDOS:
            return redirect(self.success_url)  # mesma resposta; só não manda mais e-mails
        return super().form_valid(form)


class SenhaEnviadaView(auth_views.PasswordResetDoneView):
    template_name = 'goms/senha/enviada.html'


class NovaSenhaView(auth_views.PasswordResetConfirmView):
    template_name = 'goms/senha/nova.html'
    success_url = reverse_lazy('equipe_senha_pronta')

    def get_form(self, form_class=None):
        return _style(super().get_form(form_class))


class SenhaProntaView(auth_views.PasswordResetCompleteView):
    template_name = 'goms/senha/pronta.html'
