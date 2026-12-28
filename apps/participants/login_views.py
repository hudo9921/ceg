"""
Entrada do joiner por código no e-mail (/me/login/) e "Complete seu cadastro" (/me/cadastro/).

Fluxo: e-mail → código de 6 números → entrou. Conta nova (primeira vez com esse e-mail) completa nome, telefone,
usuário e @ antes de usar o site (CadastroPendenteMiddleware). Regras e limites em apps/auth_otp/email_login.py.
"""
from urllib.parse import quote

from django.contrib import messages
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views import View

from apps.auth_otp.email_login import cadastro_completo, confirmar_codigo, enviar_codigo, normalizar_email
from apps.core import legal

from . import nick as nicks
from .models import clean_phone_number
from .session_auth import (
    can_expose_dev_otp, get_client_ip, get_session_participant, login_participant, safe_next_url,
)

DEV_CODE_KEY = 'dev_login_code'  # só em desenvolvimento (can_expose_dev_otp)


class LoginView(View):
    template = 'participants/login_otp.html'

    def get(self, request):
        next_url = safe_next_url(request, request.GET.get('next', ''), default='')
        if get_session_participant(request):
            return redirect(next_url or 'my_claims')
        email = normalizar_email(request.GET.get('email', ''))
        step = 'verify' if email and request.GET.get('step') == 'verify' else 'email'
        dev_code = request.session.get(DEV_CODE_KEY) if can_expose_dev_otp() and step == 'verify' else None
        return render(request, self.template, {'email': email, 'step': step, 'next_url': next_url,
                                               'dev_code': dev_code})

    def post(self, request):
        action = request.POST.get('action')
        email = request.POST.get('email', '').strip()
        next_url = safe_next_url(request, request.POST.get('next', '') or request.GET.get('next', ''), default='')

        if action == 'send_code':
            ok, msg, codigo = enviar_codigo(email, ip=get_client_ip(request))
            if not ok:
                messages.error(request, msg)
                return render(request, self.template, {'email': email, 'step': 'email', 'next_url': next_url})
            if can_expose_dev_otp():
                request.session[DEV_CODE_KEY] = codigo
            messages.success(request, msg)
            query = f'step=verify&email={quote(normalizar_email(email))}'
            if next_url:
                query += f'&next={quote(next_url)}'
            return redirect(f'/me/login/?{query}')

        if action == 'verify_code':
            ok, msg, participant = confirmar_codigo(email, request.POST.get('code', ''))
            if not ok:
                messages.error(request, msg)
                return render(request, self.template, {'email': normalizar_email(email), 'step': 'verify',
                                                       'next_url': next_url, 'codigo_errado': True})
            request.session.pop(DEV_CODE_KEY, None)
            login_participant(request, participant)
            if not cadastro_completo(participant):
                destino = '/me/cadastro/' + (f'?next={quote(next_url)}' if next_url else '')
                return redirect(destino)
            messages.success(request, f'Bem-vindo(a), {participant.display_name}!')
            return redirect(next_url or '/me/')

        return redirect('login_otp')


class CadastroView(View):
    """Primeira entrada: nome, telefone e nick obrigatórios; apelido e @ opcionais. O telefone é só contato.
    Contas de antes do nick#tag também passam por aqui uma vez, só para escolher o nick."""
    template = 'participants/cadastro.html'

    def _contexto(self, request, participant, dados=None, erros=None):
        sugestao = participant.nick or (participant.username if nicks.NICK_RE.match(participant.username or '') else '')
        dados = dados or {'name': participant.name, 'username': participant.username, 'nick': sugestao,
                          'whatsapp': participant.whatsapp, 'social_handle': participant.social_handle,
                          'ano_nascimento': str(participant.ano_nascimento or ''),
                          'autorizacao': participant.autorizacao_responsavel,
                          'termos': legal.aceitou_versao_atual(participant)}
        # Conta de antes do nick#tag: só falta escolher o nick (a tela mostra o motivo).
        so_nick = bool(participant.name and participant.whatsapp and not participant.nick)
        # Conta pronta que só precisa aceitar a versão nova dos Termos e da Política (ou dizer o ano de nascimento).
        so_termos = bool(participant.name and participant.whatsapp and participant.nick)
        return {'p': participant, 'dados': dados, 'erros': erros or {}, 'so_nick': so_nick, 'so_termos': so_termos,
                'regra_nick': nicks.REGRA, 'anos': legal.anos_para_escolher(), 'idade_minima': legal.IDADE_MINIMA,
                'next_url': safe_next_url(request, request.GET.get('next') or request.POST.get('next', ''), default='')}

    def get(self, request):
        participant = get_session_participant(request)
        if participant is None:
            return redirect('login_otp')
        return render(request, self.template, self._contexto(request, participant))

    def post(self, request):
        participant = get_session_participant(request)
        if participant is None:
            return redirect('login_otp')
        dados = {k: request.POST.get(k, '').strip()
                 for k in ('name', 'username', 'nick', 'whatsapp', 'social_handle', 'ano_nascimento')}
        dados['autorizacao'] = request.POST.get('autorizacao') == '1'
        dados['termos'] = request.POST.get('termos') == '1'
        erros = {}
        ano, erro_idade = legal.validar_idade(dados['ano_nascimento'], dados['autorizacao'])
        if erro_idade:
            erros['idade'] = erro_idade
        if not dados['termos']:
            erros['termos'] = 'Para usar o site, marque que leu e aceita os Termos de uso e a Política de privacidade.'
        nick, erro_nick = nicks.validar(dados['nick'])
        if erro_nick:
            erros['nick'] = erro_nick
        if not dados['name']:
            erros['name'] = 'Diga seu nome.'
        telefone = clean_phone_number(dados['whatsapp'])
        if not telefone or len(telefone) < 10:
            erros['whatsapp'] = 'Telefone com DDD (de fora do Brasil, comece com + e o código do país).'
        if erros:
            return render(request, self.template, self._contexto(request, participant, dados, erros))
        participant.name, participant.username = dados['name'], dados['username']
        participant.whatsapp, participant.social_handle = telefone, dados['social_handle']
        participant.ano_nascimento = ano
        participant.autorizacao_responsavel = legal.idade_minima_no_ano(ano) < legal.MAIORIDADE and dados['autorizacao']
        if not legal.aceitou_versao_atual(participant):
            participant.termos_versao, participant.termos_aceitos_em = legal.VERSAO, timezone.now()
        nicks.definir(participant, nick)
        participant.save(update_fields=['name', 'username', 'whatsapp', 'social_handle', 'nick', 'tag', 'ano_nascimento',
                                        'autorizacao_responsavel', 'termos_versao', 'termos_aceitos_em'])
        messages.success(request, f'Cadastro pronto! Seu código é {nicks.codigo(participant)}.')
        contexto = self._contexto(request, participant)
        return redirect(contexto['next_url'] or '/me/')
