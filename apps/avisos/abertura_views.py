"""
"Me avisa quando abrir" na página da CEG em contagem (apps/avisos/lembretes.py manda o push).
"Pôr na agenda" usa o .ics que já existe (apps/cegs/agenda.py, rota agenda_ics).
"""
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.cegs.models import CEG
from apps.participants.session_auth import get_session_participant

from .models import Inscricao, PedidoAvisoAbertura


def _ceg_publica(slug):
    ceg = get_object_or_404(CEG.objects.select_related('gom'), slug=slug)
    if not ceg.gom.is_active:
        raise Http404
    return ceg


@require_POST
def alternar(request, slug):
    """Liga/desliga o aviso desta CEG para o joiner logado. Responde se o aparelho tem push (senão o aviso não chega)."""
    participant = get_session_participant(request)
    if participant is None:
        return JsonResponse({'success': False, 'requires_auth': True}, status=401)
    ceg = _ceg_publica(slug)
    if not ceg.opens_at or ceg.opens_at <= timezone.now():
        return JsonResponse({'success': False, 'message': 'Esta CEG já abriu.'}, status=400)
    pedido = PedidoAvisoAbertura.objects.filter(participant=participant, ceg=ceg).first()
    if pedido:
        pedido.delete()
        ligado = False
    else:
        PedidoAvisoAbertura.objects.create(participant=participant, ceg=ceg)
        ligado = True
    return JsonResponse({'success': True, 'ligado': ligado,
                         'tem_push': Inscricao.objects.filter(participant=participant).exists()})
