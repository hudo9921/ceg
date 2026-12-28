"""Tela "Avisar joiners" de uma CEG ou caixa (apps/avisos/comunicados.py). Permissão `joiners.avisar`."""
from django.contrib import messages
from django.utils import timezone
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from apps.core.permissions import staff_required

from . import comunicados
from .models import Comunicado

PERM = 'joiners.avisar'


def _tela(request, alvo, voltar):
    if request.method == 'POST':
        try:
            if request.POST.get('acao') == 'lembrar':
                n = comunicados.lembrar_quem_nao_pagou(alvo, request.POST.get('tipo', ''), request.user)
                messages.success(request, f'Lembrete enviado para {n} pessoa{"s" if n != 1 else ""}.')
            else:
                n = comunicados.enviar_comunicado(alvo, request.user, request.POST.get('titulo'), request.POST.get('texto'))
                messages.success(request, f'Comunicado enviado para {n} pessoa{"s" if n != 1 else ""}.')
        except comunicados.ComunicadoError as exc:
            messages.error(request, str(exc))
            return render(request, 'avisos/avisar.html', _contexto(alvo, voltar, request.POST), status=400)
        return redirect(request.path)
    return render(request, 'avisos/avisar.html', _contexto(alvo, voltar))


def _contexto(alvo, voltar, dados=None):
    return {
        'alvo': alvo, 'voltar': voltar, 'dados': dados or {}, 'now_ref': timezone.now(),
        'pessoas': len(comunicados.destinatarios(alvo)),
        'pendencias': comunicados.pendencias(alvo),
        'historico': Comunicado.objects.filter(**alvo.filtro()).select_related('enviado_por')[:15],
    }


@never_cache
@staff_required(PERM)
@require_http_methods(['GET', 'POST'])
def avisar_ceg(request, slug):
    from apps.cegs.models import CEG
    ceg = get_object_or_404(CEG.objects.for_gom(request.active_gom).select_related('gom', 'caixa'), slug=slug)
    return _tela(request, comunicados.Alvo(ceg=ceg), f'/ceg/{ceg.slug}/')


@never_cache
@staff_required(PERM)
@require_http_methods(['GET', 'POST'])
def avisar_caixa(request, slug):
    from apps.cegs.models import Caixa
    caixa = get_object_or_404(Caixa.objects.for_gom(request.active_gom).select_related('gom'), slug=slug)
    return _tela(request, comunicados.Alvo(caixa=caixa), f'/caixas/{caixa.slug}/')
