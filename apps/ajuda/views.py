"""Como funciona (público), mandar problema/sugestão (logado) e a lista da plataforma."""
from django.contrib import messages
from django.core.cache import cache
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import urlencode
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods, require_POST

from apps.core.permissions import deny_staff_access, is_platform_admin_request
from apps.participants.session_auth import get_session_participant

from .models import Sugestao

LIMITE_POR_DIA = 10


def como_funciona(request):
    return render(request, 'ajuda/como_funciona.html', {'nav_ajuda': True})


def _pagina_de_origem(request, valor):
    valor = (valor or '').strip()[:300]
    if valor.startswith('/') and url_has_allowed_host_and_scheme(valor, allowed_hosts={request.get_host()}):
        return valor
    return ''


@never_cache
@require_http_methods(['GET', 'POST'])
def sugerir(request):
    participant = get_session_participant(request)
    user = request.user if request.user.is_authenticated else None
    if participant is None and user is None:
        return redirect(f"{reverse('login_otp')}?{urlencode({'next': request.get_full_path()})}")
    pagina = _pagina_de_origem(request, request.POST.get('pagina') or request.GET.get('de'))
    tipo = request.POST.get('tipo') or request.GET.get('tipo') or Sugestao.Tipo.PROBLEMA
    erro, texto = '', (request.POST.get('texto') or '').strip()
    if request.method == 'POST':
        chave = f"sugestoes:{'p' + str(participant.pk) if participant else 'u' + str(user.pk)}"
        if tipo not in Sugestao.Tipo.values:
            erro = 'Escolha se é um problema ou uma sugestão.'
        elif len(texto) < 10:
            erro = 'Conte um pouco mais (pelo menos 10 letras).'
        elif len(texto) > 2000:
            erro = 'O texto vai até 2.000 letras.'
        else:
            cache.add(chave, 0, 24 * 3600)
            if cache.incr(chave) > LIMITE_POR_DIA:
                erro = 'Você já mandou muitas hoje. Obrigado! Tente de novo amanhã.'
        if not erro:
            Sugestao.objects.create(tipo=tipo, texto=texto, pagina=pagina, participant=participant,
                                    user=None if participant else user,
                                    aparelho=request.headers.get('user-agent', '')[:200])
            messages.success(request, 'Recebido, obrigado! A gente lê tudo.')
            return redirect(pagina or 'home')
    return render(request, 'ajuda/sugerir.html', {'tipo': tipo, 'texto': texto, 'pagina': pagina, 'erro': erro,
                                                  'tipos': Sugestao.Tipo.choices}, status=400 if erro else 200)


@never_cache
def plataforma_sugestoes(request):
    if not is_platform_admin_request(request):
        return deny_staff_access(request)
    situacao = request.GET.get('situacao') or Sugestao.Situacao.NOVA
    qs = Sugestao.objects.select_related('participant', 'user')
    if situacao != 'todas':
        qs = qs.filter(situacao=situacao)
    from django.db.models import Count
    contagem = dict(Sugestao.objects.values_list('situacao').annotate(n=Count('id')))
    return render(request, 'ajuda/plataforma_sugestoes.html', {
        'itens': qs[:100], 'situacao': situacao, 'situacoes': Sugestao.Situacao.choices,
        'filtros': [(v, r, contagem.get(v, 0)) for v, r in Sugestao.Situacao.choices]})


@require_POST
def plataforma_sugestao_situacao(request, pk):
    if not is_platform_admin_request(request):
        return deny_staff_access(request)
    s = get_object_or_404(Sugestao, pk=pk)
    nova = request.POST.get('situacao')
    if nova in Sugestao.Situacao.values:
        s.situacao = nova
        s.save(update_fields=['situacao'])
    voltar = request.POST.get('voltar', '')
    voltar = voltar if voltar in Sugestao.Situacao.values or voltar == 'todas' else Sugestao.Situacao.NOVA
    return redirect(f"{reverse('plataforma_sugestoes')}?situacao={voltar}")
