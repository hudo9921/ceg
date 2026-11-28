import re
import json
from decimal import Decimal, InvalidOperation
from django.shortcuts import render, redirect, get_object_or_404
from django.views import View
from django.contrib import messages
from django.utils import timezone
from django.db.models import Count, Q, Avg, Prefetch
from django.views.decorators.csrf import ensure_csrf_cookie
from django.utils.decorators import method_decorator
from apps.core.permissions import StaffRequiredMixin, staff_required
from apps.participants.models import Participant, ParticipantNotification
from apps.participants.session_auth import safe_next_url

from .models import PacoteNacional, ItemSlot, ItemIndividual, Caixa, ConfiguracaoEnvio
from apps.groups.models import KpopGroup, Era


def parse_decimal(val_str, default=None):
    """Valor em reais: "6,50", "6.50", "R$ 1.234,56". Com vírgula, o ponto é milhar; sem vírgula, é o decimal."""
    if not val_str:
        return default
    try:
        val_str = str(val_str).replace('R$', '').replace(' ', '')
        val_str = val_str.replace('.', '').replace(',', '.') if ',' in val_str else val_str
        d = Decimal(val_str)
        return d if d >= 0 else default
    except (InvalidOperation, ValueError):
        return default


@method_decorator(ensure_csrf_cookie, name='dispatch')
class ConsultaJoinerView(StaffRequiredMixin, View):
    """
    Visão 360º dedicada de um Joiner (Participante):
    - Dados cadastrais (Nome, WhatsApp, redes sociais, endereço/anotações)
    - Busca inteligente por nome, telefone (WhatsApp) ou forma que quer ser chamado (@user)
    - Resumo financeiro de pendências em R$ (itens, frete inter, taxas, nacional) e histórico pago
    - Todos os slots de CEGs e itens individuais Mercari / JP
    - Alternância rápida de pagamento (Item, Inter, Taxa) com 1 clique e recálculo reativo em R$
    - Lista de todos os pacotes nacionais enviados/preparados para ele e feedbacks recebidos
    - Ferramenta de empacotamento de novos itens do participante
    """
    gom_permission = 'pedidos.ver'

    def get(self, request):
        q = request.GET.get('q', '').strip()
        participant_id = request.GET.get('participant_id', '').strip()

        # Participantes ativos que têm slots ou compras avulsas
        gom = request.active_gom
        # Contagens só com itens deste GOM (o joiner pode comprar de vários GOMs).
        own_slot = Q(reserved_slots__set__ceg__gom=gom)
        own_item = Q(itens_individuais__gom=gom)
        participants_with_counts = Participant.objects.for_gom(gom).annotate(
            total_slots=Count('reserved_slots', filter=own_slot, distinct=True),
            total_mercari=Count('itens_individuais', filter=own_item, distinct=True),
            unpacked_slots=Count('reserved_slots', filter=own_slot & Q(reserved_slots__pacote_nacional__isnull=True), distinct=True),
            unpacked_mercari=Count('itens_individuais', filter=own_item & Q(itens_individuais__pacote_nacional__isnull=True), distinct=True),
        ).filter(Q(total_slots__gt=0) | Q(total_mercari__gt=0)).order_by('name')

        # Prefetch filtrado: get_financial_summary() passa a somar só o que é deste GOM.
        all_participants_qs = Participant.objects.for_gom(gom).prefetch_related(
            Prefetch('reserved_slots', queryset=ItemSlot.objects.for_gom(gom).select_related('set__ceg')),
            Prefetch('itens_individuais', queryset=ItemIndividual.objects.for_gom(gom)),
            Prefetch('pacotes_nacionais', queryset=PacoteNacional.objects.for_gom(gom)),
        ).order_by('name')

        q_filter = None
        if q:
            clean_digits = re.sub(r'\D', '', q)
            q_filter = Q(name__icontains=q) | Q(username__icontains=q) | Q(social_handle__icontains=q)
            if clean_digits:
                q_filter |= Q(whatsapp__icontains=clean_digits)

        # Se passou 'q' e não passou 'participant_id', verifica se há 1 match único para auto-selecionar
        if q and not participant_id and q_filter:
            matches = list(all_participants_qs.filter(q_filter)[:2])
            if len(matches) == 1:
                participant_id = str(matches[0].id)

        all_participants = list(all_participants_qs)

        # Pré-computa resumo financeiro de todos os participantes para busca e cards rápidos
        participants_search_data = []
        for p in all_participants:
            fin = p.get_financial_summary()
            p.fin_summary = fin
            participants_search_data.append({
                'id': p.id,
                'name': p.name,
                'username': p.username or '',
                'social_handle': p.social_handle or '',
                'whatsapp': p.whatsapp or '',
                'formatted_phone': p.formatted_phone,
                'display_name': p.display_name,
                'deve_itens': float(fin['deve_itens']),
                'deve_frete': float(fin['deve_frete']),
                'deve_taxa': float(fin['deve_taxa']),
                'deve_frete_nacional': float(fin['deve_frete_nacional']),
                'total_devido': float(fin['total_devido']),
                'pago_itens': float(fin['pago_itens']),
                'pago_frete': float(fin['pago_frete']),
                'pago_taxa': float(fin['pago_taxa']),
                'pago_frete_nacional': float(fin['pago_frete_nacional']),
                'total_pago_historico': float(fin['total_pago_historico']),
                'total_itens': fin['total_itens_count'],
                'unpaid_itens': fin['unpaid_itens_count'],
            })

        selected_participant = None
        items_data = []
        pacotes = []
        groups_list = []
        eras_list = []
        caixas_list = []

        stats = {
            'total_items': 0,
            'unpacked_count': 0,
            'ready_to_pack_count': 0,
            'packed_count': 0,
            'enviados_count': 0,
            'entregues_count': 0,
            'item_paid_count': 0,
            'item_unpaid_count': 0,
            'inter_unpaid_count': 0,
            'taxa_unpaid_count': 0,
            # Valores monetários em R$
            'deve_itens': 0.0,
            'deve_frete': 0.0,
            'deve_taxa': 0.0,
            'deve_frete_nacional': 0.0,
            'total_devido': 0.0,
            'pago_itens': 0.0,
            'pago_frete': 0.0,
            'pago_taxa': 0.0,
            'pago_frete_nacional': 0.0,
            'total_pago_historico': 0.0,
        }

        if participant_id:
            selected_participant = Participant.objects.for_gom(gom).filter(id=participant_id).first()

            if selected_participant:
                # 1. Slots de CEG
                slots = ItemSlot.objects.for_gom(gom).filter(claimed_by=selected_participant).select_related(
                    'set__ceg__era__group',
                    'set__ceg__caixa',
                    'item_definition__tipo_item',
                    'pacote_nacional'
                ).order_by('-id')

                # 2. Itens individuais Mercari / JP
                itens_individuais = ItemIndividual.objects.for_gom(gom).filter(comprador=selected_participant).select_related(
                    'caixa',
                    'tipo_item',
                    'pacote_nacional'
                ).order_by('-created_at')

                # 3. Pacotes nacionais deste joiner
                pacotes = list(PacoteNacional.objects.for_gom(gom).filter(participant=selected_participant).prefetch_related(
                    'slots__item_definition',
                    'slots__set__ceg',
                    'itens_individuais'
                ).order_by('-created_at'))

                groups_map = {}
                eras_map = {}
                caixas_map = {}

                # Montagem uniforme dos itens de CEG
                for slot in slots:
                    ceg = slot.set.ceg
                    group = ceg.era.group
                    era = ceg.era
                    caixa = ceg.caixa

                    groups_map[group.id] = {'id': group.id, 'nome': group.name}
                    eras_map[era.id] = {'id': era.id, 'nome': era.name, 'group_id': group.id}
                    if caixa:
                        caixas_map[caixa.id] = {
                            'id': caixa.id,
                            'nome': caixa.nome,
                            'origem': caixa.origem,
                            'origem_display': caixa.get_origem_display(),
                        }

                    is_item_paid = slot.is_item_paid or slot.status == ItemSlot.Status.PAID
                    is_frete_inter_paid = slot.is_frete_inter_paid
                    is_taxa_aduaneira_paid = slot.is_taxa_aduaneira_paid
                    frete_inter_val = float(slot.frete_inter or 0)
                    taxa_aduaneira_val = float(slot.taxa_aduaneira or 0)

                    stats['total_items'] += 1
                    if slot.pacote_nacional:
                        if slot.pacote_nacional.status == PacoteNacional.Status.ENTREGUE:
                            stats['entregues_count'] += 1
                        elif slot.pacote_nacional.status == PacoteNacional.Status.ENVIADO:
                            stats['enviados_count'] += 1
                        else:
                            stats['packed_count'] += 1
                    else:
                        stats['unpacked_count'] += 1

                    preco_val = float(slot.price or 0)
                    if is_item_paid:
                        stats['item_paid_count'] += 1
                        stats['pago_itens'] += preco_val
                    else:
                        stats['item_unpaid_count'] += 1
                        stats['deve_itens'] += preco_val

                    if frete_inter_val > 0:
                        if is_frete_inter_paid:
                            stats['pago_frete'] += frete_inter_val
                        else:
                            stats['inter_unpaid_count'] += 1
                            stats['deve_frete'] += frete_inter_val

                    if taxa_aduaneira_val > 0:
                        if is_taxa_aduaneira_paid:
                            stats['pago_taxa'] += taxa_aduaneira_val
                        else:
                            stats['taxa_unpaid_count'] += 1
                            stats['deve_taxa'] += taxa_aduaneira_val

                    pode_empacotar, motivo_bloqueio = slot.check_packaging_eligibility()
                    if pode_empacotar:
                        stats['ready_to_pack_count'] += 1

                    items_data.append({
                        'uid': f"slot_{slot.id}",
                        'type': 'slot',
                        'id': slot.id,
                        'nome': slot.item_definition.name,
                        'integrante': slot.item_definition.member_name or '',
                        'tipo_item': slot.item_definition.tipo_item_nome,
                        'ceg_titulo': ceg.title,
                        'ceg_slug': ceg.slug,
                        'link_pedido': '',
                        'group_id': group.id,
                        'group_name': group.name,
                        'era_id': era.id,
                        'era_name': era.name,
                        'caixa_id': caixa.id if caixa else '',
                        'caixa_nome': caixa.nome if caixa else 'Sem Caixa Atrelada',
                        'caixa_origem': caixa.origem if caixa else '',
                        'caixa_status': caixa.get_status_display() if caixa else '',
                        'image_url': slot.item_definition.image_url or ceg.banner_url or '',
                        'preco': float(slot.price),
                        'is_item_paid': is_item_paid,
                        'frete_inter_valor': frete_inter_val,
                        'is_frete_inter_paid': is_frete_inter_paid,
                        'taxa_aduaneira_valor': taxa_aduaneira_val,
                        'is_taxa_aduaneira_paid': is_taxa_aduaneira_paid,
                        'is_frete_nacional_paid': slot.is_frete_nacional_paid,
                        'pode_empacotar': pode_empacotar,
                        'motivo_bloqueio': motivo_bloqueio,
                        'pacote_id': slot.pacote_nacional.id if slot.pacote_nacional else None,
                        'pacote_identificador': slot.pacote_nacional.identificador if slot.pacote_nacional else '',
                        'pacote_status': slot.pacote_nacional.status if slot.pacote_nacional else '',
                        'pacote_status_display': slot.pacote_nacional.get_status_display() if slot.pacote_nacional else '',
                        'pacote_rastreio': slot.pacote_nacional.codigo_rastreio if slot.pacote_nacional else '',
                    })

                # Montagem uniforme dos itens individuais Mercari / JP
                for item in itens_individuais:
                    caixa = item.caixa
                    if caixa:
                        caixas_map[caixa.id] = {
                            'id': caixa.id,
                            'nome': caixa.nome,
                            'origem': caixa.origem,
                            'origem_display': caixa.get_origem_display(),
                        }

                    groups_map['mercari'] = {'id': 'mercari', 'nome': 'Mercari / Avulsos (JP)'}

                    is_item_paid = item.produto_pago
                    is_frete_inter_paid = item.frete_inter_pago
                    is_taxa_aduaneira_paid = item.taxa_aduaneira_paga
                    frete_inter_val = float(item.frete_inter or 0)
                    taxa_aduaneira_val = float(item.taxa_aduaneira or 0)

                    stats['total_items'] += 1
                    if item.pacote_nacional:
                        if item.pacote_nacional.status == PacoteNacional.Status.ENTREGUE:
                            stats['entregues_count'] += 1
                        elif item.pacote_nacional.status == PacoteNacional.Status.ENVIADO:
                            stats['enviados_count'] += 1
                        else:
                            stats['packed_count'] += 1
                    else:
                        stats['unpacked_count'] += 1

                    preco_val = float(item.preco_produto or 0)
                    if is_item_paid:
                        stats['item_paid_count'] += 1
                        stats['pago_itens'] += preco_val
                    else:
                        stats['item_unpaid_count'] += 1
                        stats['deve_itens'] += preco_val

                    if frete_inter_val > 0:
                        if is_frete_inter_paid:
                            stats['pago_frete'] += frete_inter_val
                        else:
                            stats['inter_unpaid_count'] += 1
                            stats['deve_frete'] += frete_inter_val

                    if taxa_aduaneira_val > 0:
                        if is_taxa_aduaneira_paid:
                            stats['pago_taxa'] += taxa_aduaneira_val
                        else:
                            stats['taxa_unpaid_count'] += 1
                            stats['deve_taxa'] += taxa_aduaneira_val

                    pode_empacotar, motivo_bloqueio = item.check_packaging_eligibility()
                    if pode_empacotar:
                        stats['ready_to_pack_count'] += 1

                    items_data.append({
                        'uid': f"mercari_{item.id}",
                        'type': 'mercari',
                        'id': item.id,
                        'nome': item.nome,
                        'integrante': '',
                        'tipo_item': item.tipo_item_nome,
                        'ceg_titulo': 'Pedido Mercari / Individual',
                        'ceg_slug': '',
                        'link_pedido': item.link_pedido or '',
                        'group_id': 'mercari',
                        'group_name': 'Mercari / Avulsos (JP)',
                        'era_id': '',
                        'era_name': '',
                        'caixa_id': caixa.id if caixa else '',
                        'caixa_nome': caixa.nome if caixa else 'Sem Caixa Atrelada',
                        'caixa_origem': caixa.origem if caixa else 'JP',
                        'caixa_status': caixa.get_status_display() if caixa else '',
                        'image_url': item.image_display_url,
                        'preco': float(item.preco_produto or 0),
                        'is_item_paid': is_item_paid,
                        'frete_inter_valor': frete_inter_val,
                        'is_frete_inter_paid': is_frete_inter_paid,
                        'taxa_aduaneira_valor': taxa_aduaneira_val,
                        'is_taxa_aduaneira_paid': is_taxa_aduaneira_paid,
                        'is_frete_nacional_paid': False,
                        'pode_empacotar': pode_empacotar,
                        'motivo_bloqueio': motivo_bloqueio,
                        'pacote_id': item.pacote_nacional.id if item.pacote_nacional else None,
                        'pacote_identificador': item.pacote_nacional.identificador if item.pacote_nacional else '',
                        'pacote_status': item.pacote_nacional.status if item.pacote_nacional else '',
                        'pacote_status_display': item.pacote_nacional.get_status_display() if item.pacote_nacional else '',
                        'pacote_rastreio': item.pacote_nacional.codigo_rastreio if item.pacote_nacional else '',
                    })

                for pac in pacotes:
                    fn_val = float(pac.valor_frete_nacional or 0)
                    if fn_val > 0:
                        if pac.is_frete_pago:
                            stats['pago_frete_nacional'] += fn_val
                        else:
                            stats['deve_frete_nacional'] += fn_val

                stats['total_devido'] = (
                    stats['deve_itens'] +
                    stats['deve_frete'] +
                    stats['deve_taxa'] +
                    stats['deve_frete_nacional']
                )
                stats['total_pago_historico'] = (
                    stats['pago_itens'] +
                    stats['pago_frete'] +
                    stats['pago_taxa'] +
                    stats['pago_frete_nacional']
                )

                groups_list = sorted(groups_map.values(), key=lambda x: str(x['nome']))
                eras_list = sorted(eras_map.values(), key=lambda x: str(x['nome']))
                caixas_list = sorted(caixas_map.values(), key=lambda x: str(x['nome']))

        return render(request, 'cegs/consulta_joiner.html', {
            'selected_participant': selected_participant,
            'participants_with_counts': participants_with_counts,
            'all_participants': all_participants,
            'participants_search_data_json': json.dumps(participants_search_data),
            'items_data': items_data,
            'items_data_json': json.dumps(items_data),
            'pacotes': pacotes,
            'groups_list': groups_list,
            'eras_list': eras_list,
            'caixas_list': caixas_list,
            'stats': stats,
            'search_q': q,
            # Etapas do resumo do joiner (filtro `filterPacote` + contador em statsData).
            'joiner_stage_chips': [
                ('ALL', 'Todos', 'total_items'), ('READY_TO_PACK', 'Prontos', 'ready_to_pack_count'),
                ('UNPACKED', 'Sem pacote', 'unpacked_count'), ('PACKED', 'Embalando', 'packed_count'),
                ('ENVIADO', 'Enviados', 'enviados_count'), ('ENTREGUE', 'Entregues', 'entregues_count'),
            ],
        })


@method_decorator(ensure_csrf_cookie, name='dispatch')
class EnviosNacionaisDashboardView(StaffRequiredMixin, View):
    """
    Painel Logístico Global de Envios Nacionais e Pacotes:
    - Lista todos os pacotes montados na loja (sem exigir seleção de joiner)
    - Filtros por:
      - Status (Em Preparação, Enviados, Entregues)
      - Joiner (Destinatário)
      - Avaliação / Feedback (Com Feedback / Sem Feedback)
      - Busca por código de rastreio ou identificador (PAC-XXXX)
    - Visualização dos feedbacks e avaliações por estrelas (1 a 5)
    - Ações de despacho, marcação de entrega, edição e exclusão de pacotes
    """
    gom_permission = ('envios.pacotes', 'gom.envio')

    def get(self, request):
        status_filter = request.GET.get('status', '').strip()
        participant_filter = request.GET.get('participant_id', '').strip()
        feedback_filter = request.GET.get('feedback', '').strip()
        search_query = request.GET.get('q', '').strip()

        qs = PacoteNacional.objects.for_gom(request.active_gom).select_related('participant', 'metodo_envio').prefetch_related(
            'slots__item_definition__tipo_item',
            'slots__set__ceg__era__group',
            'itens_individuais__tipo_item'
        )

        # Filtros
        if status_filter in [PacoteNacional.Status.SOLICITADO, PacoteNacional.Status.EM_PREPARACAO, PacoteNacional.Status.ENVIADO, PacoteNacional.Status.ENTREGUE]:
            qs = qs.filter(status=status_filter)

        if participant_filter:
            qs = qs.filter(participant_id=participant_filter)

        if feedback_filter == 'com_feedback':
            qs = qs.filter(feedback_rating__isnull=False)
        elif feedback_filter == 'sem_feedback':
            qs = qs.filter(feedback_rating__isnull=True)

        if search_query:
            qs = qs.filter(
                Q(identificador__icontains=search_query) |
                Q(codigo_rastreio__icontains=search_query) |
                Q(transportadora__icontains=search_query) |
                Q(participant__name__icontains=search_query) |
                Q(participant__username__icontains=search_query) |
                Q(participant__social_handle__icontains=search_query)
            )

        pacotes = list(qs.order_by('-created_at'))

        # Métricas Globais em uma única query agregada
        metrics = PacoteNacional.objects.for_gom(request.active_gom).aggregate(
            total_pacotes=Count('id'),
            solicitados_count=Count('id', filter=Q(status=PacoteNacional.Status.SOLICITADO)),
            em_preparacao_count=Count('id', filter=Q(status=PacoteNacional.Status.EM_PREPARACAO)),
            enviados_count=Count('id', filter=Q(status=PacoteNacional.Status.ENVIADO)),
            entregues_count=Count('id', filter=Q(status=PacoteNacional.Status.ENTREGUE)),
            com_feedback_count=Count('id', filter=Q(feedback_rating__isnull=False)),
            media_rating_val=Avg('feedback_rating', filter=Q(feedback_rating__isnull=False)),
        )
        media_val = metrics.get('media_rating_val')
        media_feedback = round(media_val, 1) if media_val is not None else None

        # Lista de participantes para filtro (apenas campos necessários)
        all_participants = Participant.objects.for_gom(request.active_gom).only('id', 'name', 'username', 'social_handle').order_by('name')

        stats = {
            'total_pacotes': metrics['total_pacotes'],
            'solicitados_count': metrics['solicitados_count'],
            'em_preparacao_count': metrics['em_preparacao_count'],
            'enviados_count': metrics['enviados_count'],
            'entregues_count': metrics['entregues_count'],
            'com_feedback_count': metrics['com_feedback_count'],
            'media_feedback': media_feedback,
        }

        return render(request, 'cegs/envios_nacionais.html', {
            'pacotes': pacotes,
            'view_mode': 'lista' if request.GET.get('view') == 'lista' else 'quadro',
            'lanes': _envios_lanes(pacotes),
            'stats': stats,
            'all_participants': all_participants,
            'status_filter': status_filter,
            'participant_filter': participant_filter,
            'feedback_filter': feedback_filter,
            'search_query': search_query,
            'configuracao_envio': ConfiguracaoEnvio.get_for_gom(request.active_gom),
        })


ENTREGUES_NO_QUADRO = 12


def _envios_lanes(pacotes):
    """Colunas do quadro de Envios: uma por etapa, na ordem do trabalho. Entregues: só os mais recentes."""
    S = PacoteNacional.Status
    lanes = [
        {'status': S.SOLICITADO, 'label': 'Pedidos', 'hint': 'Informe o frete', 'tone': 'ui-warn'},
        {'status': S.EM_PREPARACAO, 'label': 'Em preparação', 'hint': 'Embale e despache', 'tone': 'ui-warn'},
        {'status': S.ENVIADO, 'label': 'Enviados', 'hint': 'A caminho do joiner', 'tone': 'ui-ok'},
        {'status': S.ENTREGUE, 'label': 'Entregues', 'hint': 'Recentes', 'tone': 'ui-muted'},
    ]
    for p in pacotes:
        thumbs = [(s.item_definition.image_url or s.set.ceg.banner_url, s.item_definition.name, s.set.ceg.title)
                  for s in p.slots.all()]
        thumbs += [(i.image_display_url, i.nome, 'Pedido individual') for i in p.itens_individuais.all()]
        p.board_thumbs, p.board_more = thumbs[:5], max(0, len(thumbs) - 5)
    for lane in lanes:
        items = [p for p in pacotes if p.status == lane['status']]
        lane['count'] = len(items)
        lane['pacotes'] = items[:ENTREGUES_NO_QUADRO] if lane['status'] == S.ENTREGUE else items
        lane['hidden'] = lane['count'] - len(lane['pacotes'])
    return lanes


class EmpacotarItensView(StaffRequiredMixin, View):
    """
    Agrupa itens selecionados de um participante em um PacoteNacional (novo ou existente).
    Garante que apenas itens com permissão e sem bloqueios sejam empacotados.
    """
    gom_permission = 'envios.pacotes'

    def post(self, request):
        participant_id = request.POST.get('participant_id', '').strip()
        participant = get_object_or_404(Participant.objects.for_gom(request.active_gom), id=participant_id)
        next_url = safe_next_url(request, request.POST.get('next'), f"/consulta-joiner/?participant_id={participant.id}")

        action_type = request.POST.get('action_type', 'novo_pacote').strip()
        selected_uids = [u.strip() for u in request.POST.get('selected_uids', '').split(',') if u.strip()]

        if not selected_uids:
            messages.error(request, "Nenhum item foi selecionado para empacotamento.")
            return redirect(next_url)

        pacote = None

        if action_type == 'adicionar_existente':
            pacote_id = request.POST.get('pacote_id', '').strip()
            pacote = get_object_or_404(PacoteNacional.objects.for_gom(request.active_gom), id=pacote_id, participant=participant)
            if pacote.status in [PacoteNacional.Status.ENVIADO, PacoteNacional.Status.ENTREGUE]:
                messages.error(request, "Não é possível adicionar itens a um pacote que já foi enviado nacionalmente ou entregue.")
                return redirect(next_url)
        else:
            identificador = request.POST.get('identificador', '').strip()
            transportadora = request.POST.get('transportadora', 'Correios').strip()
            codigo_rastreio = request.POST.get('codigo_rastreio', '').strip().upper()
            valor_frete_str = request.POST.get('valor_frete_nacional', '').strip()
            is_frete_pago = request.POST.get('is_frete_pago') == 'on' or request.POST.get('is_frete_pago') == 'true'
            observacoes = request.POST.get('observacoes', '').strip()

            valor_frete = parse_decimal(valor_frete_str, default=None)

            pacote = PacoteNacional.objects.create(
                gom=request.active_gom,
                participant=participant,
                identificador=identificador,
                transportadora=transportadora or 'Correios',
                codigo_rastreio=codigo_rastreio,
                valor_frete_nacional=valor_frete,
                is_frete_pago=is_frete_pago,
                observacoes=observacoes,
                status=PacoteNacional.Status.EM_PREPARACAO
            )

        slots_vinculados = 0
        mercari_vinculados = 0

        for uid in selected_uids:
            if uid.startswith('slot_'):
                slot_id = uid.replace('slot_', '')
                try:
                    slot = ItemSlot.objects.for_gom(request.active_gom).select_related('set__ceg__caixa', 'pacote_nacional').get(id=slot_id, claimed_by=participant)
                    if not slot.pode_empacotar:
                        continue
                    slot.pacote_nacional = pacote
                    slot.save(update_fields=['pacote_nacional'])
                    slots_vinculados += 1
                except ItemSlot.DoesNotExist:
                    continue
            elif uid.startswith('mercari_'):
                item_id = uid.replace('mercari_', '')
                try:
                    item = ItemIndividual.objects.for_gom(request.active_gom).select_related('caixa', 'pacote_nacional').get(id=item_id, comprador=participant)
                    if not item.pode_empacotar:
                        continue
                    item.pacote_nacional = pacote
                    item.save(update_fields=['pacote_nacional'])
                    mercari_vinculados += 1
                except ItemIndividual.DoesNotExist:
                    continue

        total = slots_vinculados + mercari_vinculados

        if total == 0:
            if action_type != 'adicionar_existente':
                pacote.delete()
            messages.error(request, "Nenhum dos itens selecionados pôde ser empacotado (itens bloqueados, não quitados ou não recebidos no Brasil).")
            return redirect(next_url)

        marcar_enviado = request.POST.get('marcar_enviado') in ('1', 'on', 'true')
        if marcar_enviado:
            rastreio = request.POST.get('codigo_rastreio', '').strip().upper()
            transp = request.POST.get('transportadora', '').strip()
            pacote.marcar_como_enviado(codigo_rastreio=rastreio, transportadora=transp, actor=request.user)
            messages.success(
                request,
                f"✨ Pacote {pacote.identificador} criado com {total} item(ns) e despachado com sucesso!"
            )
        else:
            messages.success(
                request,
                f"📦 {total} item(ns) empacotados com sucesso no pacote {pacote.identificador}!"
            )

        return redirect(next_url)


class MarcarPacoteEnviadoView(StaffRequiredMixin, View):
    """
    Marca um pacote como enviado nacionalmente, preenche/atualiza o código de rastreio
    e envia notificação ao participante.
    """
    gom_permission = 'envios.pacotes'

    def post(self, request, pacote_id):
        pacote = get_object_or_404(PacoteNacional.objects.for_gom(request.active_gom), id=pacote_id)
        codigo_rastreio = request.POST.get('codigo_rastreio', '').strip().upper()
        transportadora = request.POST.get('transportadora', '').strip()
        next_url = safe_next_url(request, request.POST.get('next'), f"/consulta-joiner/?participant_id={pacote.participant_id}")

        pacote.marcar_como_enviado(codigo_rastreio=codigo_rastreio, transportadora=transportadora, actor=request.user)

        messages.success(
            request,
            f"🚀 Pacote {pacote.identificador} despachado com sucesso! O comprador {pacote.participant.display_name} foi notificado."
        )
        return redirect(next_url)


class MarcarPacoteEntregueAdminView(StaffRequiredMixin, View):
    """
    Permite que o operador staff marque o pacote como entregue manualmente
    diretamente pelo painel administrativo.
    """
    gom_permission = 'envios.pacotes'

    def post(self, request, pacote_id):
        pacote = get_object_or_404(PacoteNacional.objects.for_gom(request.active_gom), id=pacote_id)
        next_url = safe_next_url(request, request.POST.get('next'), f"/envios/")

        pacote.marcar_como_entregue(by='ADMIN', actor=request.user)

        messages.success(
            request,
            f"🎉 Pacote {pacote.identificador} de {pacote.participant.display_name} marcado como ENTREGUE com sucesso!"
        )
        return redirect(next_url)


class InformarFreteView(StaffRequiredMixin, View):
    """"Informar frete" de um pedido de envio: só o valor; o resto (etapa, aviso, cobrança) é PacoteNacional.informar_frete."""
    gom_permission = 'envios.pacotes'

    def post(self, request, pacote_id):
        pacote = get_object_or_404(PacoteNacional.objects.for_gom(request.active_gom), id=pacote_id)
        next_url = safe_next_url(request, request.POST.get('next'), '/envios/')
        if pacote.status != PacoteNacional.Status.SOLICITADO:
            messages.error(request, f"O pacote {pacote.identificador} não está esperando frete. Use Editar para corrigir o valor.")
            return redirect(next_url)
        valor = parse_decimal(request.POST.get('valor_frete_nacional', '').strip())
        if valor is None:
            messages.error(request, "Informe o valor do frete (ex.: 22,50). Use 0 se não houver frete.")
            return redirect(next_url)
        pacote.informar_frete(valor.quantize(Decimal('0.01')), actor=request.user)
        if valor > 0:
            messages.success(request, f"Frete do {pacote.identificador} informado. {pacote.participant.display_name} foi avisado(a) e paga em Pagar.")
        else:
            messages.success(request, f"{pacote.identificador} sem frete: já está em preparação.")
        return redirect(next_url)


class AtualizarPacoteView(StaffRequiredMixin, View):
    """
    Atualiza detalhes do pacote nacional (código de rastreio, frete, transportadora, status e notas).
    """
    gom_permission = 'envios.pacotes'

    def post(self, request, pacote_id):
        pacote = get_object_or_404(PacoteNacional.objects.for_gom(request.active_gom), id=pacote_id)
        next_url = safe_next_url(request, request.POST.get('next'), f"/consulta-joiner/?participant_id={pacote.participant_id}")

        status = request.POST.get('status', pacote.status).strip()
        codigo_rastreio = request.POST.get('codigo_rastreio', '').strip().upper()
        transportadora = request.POST.get('transportadora', pacote.transportadora).strip()
        valor_frete_str = request.POST.get('valor_frete_nacional', '').strip()
        is_frete_pago = request.POST.get('is_frete_pago') in ('1', 'on', 'true')
        observacoes = request.POST.get('observacoes', '').strip()

        pacote.status = status
        pacote.codigo_rastreio = codigo_rastreio
        pacote.transportadora = transportadora or 'Correios'
        pacote.valor_frete_nacional = parse_decimal(valor_frete_str, default=pacote.valor_frete_nacional)
        pacote.is_frete_pago = is_frete_pago
        pacote.observacoes = observacoes

        if status == PacoteNacional.Status.ENVIADO and not pacote.data_envio:
            pacote.data_envio = timezone.now()
        elif status == PacoteNacional.Status.ENTREGUE and not pacote.data_entrega:
            pacote.data_entrega = timezone.now()

        pacote.save()

        messages.success(request, f"Detalhes do pacote {pacote.identificador} atualizados com sucesso.")
        return redirect(next_url)


class DesempacotarItemView(StaffRequiredMixin, View):
    """
    Remove um item (slot ou individual) de seu pacote nacional.
    """
    gom_permission = 'envios.pacotes'

    def post(self, request):
        item_uid = request.POST.get('item_uid', '').strip()
        participant_id = request.POST.get('participant_id', '').strip()
        next_url = safe_next_url(request, request.POST.get('next'), f"/consulta-joiner/?participant_id={participant_id}")

        if item_uid.startswith('slot_'):
            slot_id = item_uid.replace('slot_', '')
            slot = get_object_or_404(ItemSlot.objects.for_gom(request.active_gom), id=slot_id)
            if slot.pacote_nacional and slot.pacote_nacional.status in [PacoteNacional.Status.ENVIADO, PacoteNacional.Status.ENTREGUE]:
                messages.error(request, "Não é possível desempacotar um item que já foi enviado nacionalmente ou entregue.")
                return redirect(next_url)
            slot.pacote_nacional = None
            slot.save(update_fields=['pacote_nacional'])
            messages.success(request, f"Item '{slot.item_definition.name}' removido do pacote.")
        elif item_uid.startswith('mercari_'):
            item_id = item_uid.replace('mercari_', '')
            item = get_object_or_404(ItemIndividual.objects.for_gom(request.active_gom), id=item_id)
            if item.pacote_nacional and item.pacote_nacional.status in [PacoteNacional.Status.ENVIADO, PacoteNacional.Status.ENTREGUE]:
                messages.error(request, "Não é possível desempacotar um item que já foi enviado nacionalmente ou entregue.")
                return redirect(next_url)
            item.pacote_nacional = None
            item.save(update_fields=['pacote_nacional'])
            messages.success(request, f"Item '{item.nome}' removido do pacote.")

        return redirect(next_url)


class ExcluirPacoteView(StaffRequiredMixin, View):
    """
    Exclui um pacote nacional e desassocia todos os itens contidos nele.
    """
    gom_permission = 'envios.pacotes'

    def post(self, request, pacote_id):
        pacote = get_object_or_404(PacoteNacional.objects.for_gom(request.active_gom), id=pacote_id)
        participant_id = pacote.participant_id
        identificador = pacote.identificador
        next_url = safe_next_url(request, request.POST.get('next'), f"/consulta-joiner/?participant_id={participant_id}")

        if pacote.status in [PacoteNacional.Status.ENVIADO, PacoteNacional.Status.ENTREGUE]:
            messages.error(request, "Não é possível excluir um pacote que já foi enviado nacionalmente ou entregue.")
            return redirect(next_url)

        pacote.slots.update(pacote_nacional=None)
        pacote.itens_individuais.update(pacote_nacional=None)
        pacote.delete()

        messages.success(request, f"Pacote {identificador} excluído com sucesso. Os itens retornaram para a fila.")
        return redirect(next_url)


@staff_required('envios.pacotes')
def pacote_endereco(request, pacote_id):
    """Endereço do pacote só quando a equipe toca em "Ver endereço" (S2): cada visualização vai para a Auditoria."""
    from django.http import JsonResponse

    from apps.core.privacy import log_pii_access

    pacote = get_object_or_404(PacoteNacional.objects.for_gom(request.active_gom).select_related('participant'),
                               pk=pacote_id)
    if not pacote.endereco_destinatario:
        return JsonResponse({'success': False, 'message': 'Este pacote não tem endereço (retirada ou pedido antigo).'})
    log_pii_access(request, pacote.participant, 'endereço do pacote em Envios', pacote=pacote)
    return JsonResponse({'success': True, 'texto': pacote.endereco_destinatario})


@staff_required('envios.pacotes')
def imprimir_pacotes(request):
    """
    Lista de embalagem para imprimir (uma folha por pacote): etiqueta com destinatário e endereço, e os itens para
    conferir. `?ids=1,2` imprime pacotes escolhidos; `?status=EM_PREPARACAO` imprime todos daquela etapa.
    Cada endereço impresso vai para a Auditoria (log_pii_access), como o "Ver endereço".
    """
    from apps.core.privacy import log_pii_access

    qs = (PacoteNacional.objects.for_gom(request.active_gom)
          .select_related('participant', 'metodo_envio')
          .prefetch_related('slots__item_definition', 'slots__set__ceg', 'itens_individuais'))
    ids = [int(x) for x in request.GET.get('ids', '').split(',') if x.strip().isdigit()]
    status = request.GET.get('status', '')
    if ids:
        qs = qs.filter(pk__in=ids)
    elif status in PacoteNacional.Status.values:
        qs = qs.filter(status=status)
    else:
        qs = qs.none()
    pacotes = list(qs.order_by('created_at'))
    for p in pacotes:
        p.linhas_impressao = (
            [{'img': s.item_definition.image_url or s.set.ceg.banner_url, 'nome': s.item_definition.name,
              'origem': f'{s.set.ceg.title} · set {s.set.set_number}'} for s in p.slots.all()]
            + [{'img': i.image_display_url, 'nome': i.nome, 'origem': 'Pedido individual'} for i in p.itens_individuais.all()])
        if p.endereco_destinatario:
            log_pii_access(request, p.participant, 'endereço impresso na lista de embalagem', pacote=p)
    return render(request, 'cegs/imprimir_pacotes.html', {'pacotes': pacotes, 'gom': request.active_gom})


ETAPAS_EXPORTAR = {
    'abertos': ('SOLICITADO', 'EM_PREPARACAO'),
    'SOLICITADO': ('SOLICITADO',),
    'EM_PREPARACAO': ('EM_PREPARACAO',),
    'ENVIADO': ('ENVIADO',),
}


def separar_endereco(texto):
    """
    Desfaz Endereco.texto_completo() (nome / rua, número — complemento / bairro — cidade/UF / CEP) em colunas.
    Endereço antigo em texto livre: tudo vai para "Endereço completo" e as colunas ficam vazias.
    """
    import re
    vazio = dict.fromkeys(('nome', 'rua', 'numero', 'complemento', 'bairro', 'cidade', 'uf', 'cep'), '')
    linhas = [x.strip() for x in (texto or '').splitlines() if x.strip()]
    m_cep = re.fullmatch(r'CEP\s*([\d.\-\s]+)', linhas[-1]) if linhas else None
    m_cid = re.fullmatch(r'(.*?)\s+—\s+(.+)/([A-Z]{2})', linhas[2]) if len(linhas) == 4 else None
    m_rua = re.fullmatch(r'(.+),\s*([^,—]+?)(?:\s+—\s+(.*))?', linhas[1]) if len(linhas) == 4 else None
    if not (m_cep and m_cid and m_rua):
        return vazio
    return {'nome': linhas[0], 'rua': m_rua.group(1), 'numero': m_rua.group(2), 'complemento': m_rua.group(3) or '',
            'bairro': m_cid.group(1), 'cidade': m_cid.group(2), 'uf': m_cid.group(3),
            'cep': re.sub(r'\D', '', m_cep.group(1))}


@staff_required('envios.pacotes')
def exportar_pacotes(request):
    """
    Planilha (CSV com ;, abre no Excel e no Google Planilhas) dos pacotes para colar no Melhor Envio, Correios ou
    transportadora: destinatário e endereço em colunas, itens, frete e rastreio. `?etapa=abertos|SOLICITADO|
    EM_PREPARACAO|ENVIADO` ou `?ids=1,2`. Cada endereço exportado vai para a Auditoria (log_pii_access).
    """
    import csv

    from django.http import HttpResponse
    from django.utils import timezone

    from apps.core.privacy import log_pii_access

    qs = (PacoteNacional.objects.for_gom(request.active_gom)
          .select_related('participant', 'metodo_envio')
          .prefetch_related('slots__item_definition', 'itens_individuais'))
    ids = [int(x) for x in request.GET.get('ids', '').split(',') if x.strip().isdigit()]
    etapa = request.GET.get('etapa', 'abertos')
    qs = qs.filter(pk__in=ids) if ids else qs.filter(status__in=ETAPAS_EXPORTAR.get(etapa, ()))

    resposta = HttpResponse(content_type='text/csv; charset=utf-8')
    nome = f"pacotes-{etapa if not ids else 'selecionados'}-{timezone.localdate():%Y-%m-%d}.csv"
    resposta['Content-Disposition'] = f'attachment; filename="{nome}"'
    resposta.write('﻿')  # BOM: o Excel abre os acentos certos
    w = csv.writer(resposta, delimiter=';')
    w.writerow(['Pacote', 'Etapa', 'Forma de envio', 'Joiner', 'Destinatário', 'CEP', 'Rua', 'Número', 'Complemento',
                'Bairro', 'Cidade', 'UF', 'Endereço completo', 'Qtd. itens', 'Itens', 'Frete nacional (R$)',
                'Frete pago', 'Rastreio', 'Observações do joiner'])
    for p in qs.order_by('created_at'):
        itens = [s.item_definition.name for s in p.slots.all()] + [i.nome for i in p.itens_individuais.all()]
        end = separar_endereco(p.endereco_destinatario)
        if p.endereco_destinatario:
            log_pii_access(request, p.participant, 'endereço exportado na planilha de envios', pacote=p)
        frete = f'{p.valor_frete_nacional:.2f}'.replace('.', ',') if p.valor_frete_nacional is not None else ''
        w.writerow([p.identificador, p.get_status_display(), p.metodo_nome or (p.metodo_envio.nome if p.metodo_envio else ''),
                    p.participant.display_name, end['nome'], end['cep'] or ''.join(ch for ch in (p.cep_destinatario or '') if ch.isdigit()),
                    end['rua'], end['numero'], end['complemento'], end['bairro'], end['cidade'], end['uf'],
                    p.endereco_destinatario.replace('\n', ' / ') if p.endereco_destinatario else 'Sem endereço (retirada)',
                    len(itens), ', '.join(itens), frete, 'Sim' if p.is_frete_pago else 'Não', p.codigo_rastreio or '',
                    (p.observacoes_joiner or '').replace('\n', ' ')])
    return resposta
