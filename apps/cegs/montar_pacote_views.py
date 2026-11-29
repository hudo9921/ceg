"""Montar pacote (Envios): todos os joiners com itens prontos, com fotos, busca e páginas.

O GOM escolhe um joiner e cai na Consulta 360° com os prontos selecionados (?empacotar=1); nada é empacotado aqui.
"""
import re
from urllib.parse import urlencode

from django.core.paginator import Paginator
from django.shortcuts import render
from django.views import View

from apps.core.permissions import StaffRequiredMixin

from .empacotar import itens_prontos, joiners_prontos
from .models import PacoteNacional

POR_PAGINA = 24
FOTOS_NO_CARD = 8


def _bate(p, q, digitos):
    texto = ' '.join(filter(None, [p.name, p.username, p.social_handle])).lower()
    return q.lower() in texto or bool(digitos and digitos in (p.whatsapp or ''))


class MontarPacoteView(StaffRequiredMixin, View):
    gom_permission = 'envios.pacotes'

    def get(self, request):
        gom = request.active_gom
        q = request.GET.get('q', '').strip()
        todos = joiners_prontos(gom)
        joiners = [p for p in todos if _bate(p, q, re.sub(r'\D', '', q))] if q else todos

        page_obj = Paginator(joiners, POR_PAGINA).get_page(request.GET.get('page'))
        ids = [p.id for p in page_obj]
        itens = itens_prontos(gom, ids)
        abertos = {}
        for pac in PacoteNacional.objects.for_gom(gom).filter(
                participant_id__in=ids,
                status__in=[PacoteNacional.Status.SOLICITADO, PacoteNacional.Status.EM_PREPARACAO]).order_by('created_at'):
            abertos.setdefault(pac.participant_id, pac)
        for p in page_obj:
            p.itens = itens[p.id][:FOTOS_NO_CARD]
            p.mais = max(0, len(itens[p.id]) - FOTOS_NO_CARD)
            p.pacote_aberto = abertos.get(p.id)

        return render(request, 'cegs/montar_pacote.html', {
            'page_obj': page_obj,
            'q': q,
            'total_joiners': len(todos),
            'total_itens': sum(p.prontos for p in todos),
            'total_filtered': len(joiners),
            'pagination_query': urlencode({'q': q}) if q else '',
        })
