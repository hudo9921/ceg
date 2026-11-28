"""
/demo/ (docs/DEMO.md): troca de conta sem senha e o botão que reinicia a contagem da CEG do segundo zero.
Só existe com DEMO_MODE (ceg_project/urls.py), e cada view confere de novo antes de fazer qualquer coisa.
"""
from datetime import timedelta

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.models import User
from django.db import connection, transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.cegs.models import CEG, ItemSlot
from apps.participants.models import Claim, Participant
from apps.participants.session_auth import get_session_participant, login_participant, logout_participant

from . import dados


def _so_na_demo():
    if not settings.DEMO_MODE or not str(connection.settings_dict.get('NAME', '')).endswith('demo.sqlite3'):
        raise Http404


def _ceg_ao_vivo():
    return CEG.objects.filter(gom__slug=dados.GOM_SLUG, title__startswith='SHINee HARD').first()


def painel(request):
    _so_na_demo()
    ceg = _ceg_ao_vivo()
    contexto = {
        'equipe': [{'username': u, 'nome': n, 'papel': 'Dona' if papel == 'OWNER' else 'Ajudante (só logística)'}
                   for u, n, papel, _p in dados.EQUIPE],
        'roteiro': Participant.objects.filter(whatsapp__in=[dados.telefone(1), dados.telefone(2)]).order_by('whatsapp'),
        'joiners': Participant.objects.filter(known_by_goms__slug=dados.GOM_SLUG).order_by('name'),
        'ceg_ao_vivo': ceg,
        'staff_atual': request.user if request.user.is_authenticated else None,
        'joiner_atual': get_session_participant(request),
    }
    return render(request, 'core/demo.html', contexto)


@require_POST
def entrar(request):
    _so_na_demo()
    tipo, alvo = request.POST.get('tipo'), request.POST.get('alvo', '')
    logout(request)
    logout_participant(request)
    if tipo == 'gom':
        user = User.objects.filter(username=alvo, is_active=True).first()
        if user is None:
            raise Http404
        login(request, user, backend='django.contrib.auth.backends.ModelBackend')
        return redirect('/painel/')
    if tipo == 'joiner':
        p = Participant.objects.filter(pk=alvo or 0, known_by_goms__slug=dados.GOM_SLUG).first()
        if p is None:
            raise Http404
        login_participant(request, p)
        return redirect('/me/')
    return redirect('demo_painel')


@require_POST
def reiniciar_contagem(request):
    """A CEG do SHINee volta a ser agendada, sem nenhum claim, abrindo em N minutos."""
    _so_na_demo()
    ceg = _ceg_ao_vivo()
    if ceg is None:
        raise Http404
    minutos = max(1, min(30, int(request.POST.get('minutos') or 3)))
    with transaction.atomic():
        slots = ItemSlot.objects.filter(set__ceg=ceg)
        Claim.objects.filter(slot__in=slots).delete()
        slots.update(status=ItemSlot.Status.AVAILABLE, claimed_by=None, claimed_at=None, is_item_paid=False)
        ceg.status = CEG.Status.SCHEDULED
        ceg.opens_at = timezone.now() + timedelta(minutes=minutos)
        ceg.save(update_fields=['status', 'opens_at', 'updated_at'])
    try:
        from apps.cegs.services import ClaimService
        ClaimService.reset_in_memory_counters()
    except Exception:
        pass
    messages.success(request, f'{ceg.title} abre em {minutos} min, sem nenhum claim.')
    return redirect('demo_painel')
