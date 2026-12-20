import json
from decimal import Decimal
from django.shortcuts import render, redirect, get_object_or_404
from django.views import View
from django.contrib import messages
from django.contrib.auth.mixins import AccessMixin
from django.http import JsonResponse
from django.utils import timezone
from django.conf import settings
from .models import Participant, Claim, ParticipantNotification, clean_phone_number
from .charges import attach_pix_state, build_charges
from .models import UF_CHOICES
from .items_panel import build_items, repasses_por_vaga, repasses_recebidos, stage_options
from apps.goms.arquivo import corte_avisos

from .gom_panel import gom_pix_defaults, goms_summary, mercari_pix_by_gom, shipping_configs_by_gom
from .services import BulkParticipantService
from apps.auth_otp.models import WhatsAppOTP
from apps.auth_otp.services import OTPService
from .session_auth import (
    login_participant, logout_participant, safe_next_url, get_client_ip, can_expose_dev_otp,
)
from apps.core.permissions import StaffRequiredMixin


class BulkParticipantCreateView(StaffRequiredMixin, View):
    """
    Interface para cadastro de participantes em massa.
    Permite colar linhas (Excel, Sheets, CSV, TSV) ou usar grade dinâmica interativa,
    com suporte robusto a números brasileiros (DDD 9 dígitos) e internacionais (+DDI).
    """
    gom_permission = 'pedidos.editar'

    def get(self, request):
        known = Participant.objects.for_gom(request.active_gom)
        recent_participants = known.order_by('-created_at')[:25]
        total_participants = known.count()
        with_twitter = known.exclude(social_handle='').count()

        return render(request, 'participants/bulk_create.html', {
            'recent_participants': recent_participants,
            'total_participants': total_participants,
            'with_twitter': with_twitter,
        })

    def post(self, request):
        is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest' or request.content_type == 'application/json'

        if request.content_type == 'application/json':
            try:
                data = json.loads(request.body.decode('utf-8'))
            except Exception:
                return JsonResponse({'success': False, 'message': 'JSON inválido.'}, status=400)
            action = data.get('action', 'save')
            raw_text = data.get('raw_text', '')
            items = data.get('items', [])
            default_ddi = str(data.get('default_ddi', '55')).strip() or '55'
            update_existing = bool(data.get('update_existing', True))
        else:
            action = request.POST.get('action', 'save')
            raw_text = request.POST.get('raw_text', '')
            items_json = request.POST.get('items_json', '')
            items = json.loads(items_json) if items_json else []
            default_ddi = str(request.POST.get('default_ddi', '55')).strip() or '55'
            update_existing = request.POST.get('update_existing', 'true').lower() in ('true', '1', 'yes', 'on')

        # Ação 1: Apenas pré-visualizar / parsear linhas coladas
        if action == 'parse':
            parsed_items = BulkParticipantService.parse_pasted_text(raw_text, default_ddi=default_ddi)
            # Verifica quais já existem no banco
            for item in parsed_items:
                if item.get('whatsapp'):
                    existing = Participant.objects.filter(whatsapp=item['whatsapp']).first()
                    item['already_exists'] = bool(existing)
                    item['existing_name'] = existing.name if existing else ''
                    item['existing_handle'] = existing.social_handle if existing else ''
                else:
                    item['already_exists'] = False
                    item['existing_name'] = ''
                    item['existing_handle'] = ''
            return JsonResponse({'success': True, 'items': parsed_items, 'total': len(parsed_items)})

        # Ação 2: Salvar no banco (direto do texto colado ou do array de itens)
        if not items and raw_text:
            items = BulkParticipantService.parse_pasted_text(raw_text, default_ddi=default_ddi)

        if not items:
            msg = "Nenhum participante válido foi informado para cadastro."
            if is_ajax:
                return JsonResponse({'success': False, 'message': msg}, status=400)
            messages.error(request, msg)
            return redirect('bulk_participant_create')

        report = BulkParticipantService.bulk_create_or_update(
            items=items,
            update_existing=update_existing,
            default_ddi=default_ddi,
            gom=request.active_gom,
        )

        created_c = report['created_count']
        updated_c = report['updated_count']
        errors_c = report['errors_count']

        success_msg = f"Sucesso: {created_c} novo(s) participante(s) cadastrado(s)"
        if updated_c:
            success_msg += f" e {updated_c} atualizado(s)"
        success_msg += "."

        if errors_c:
            success_msg += f" ({errors_c} linha(s) ignorada(s) por dados incompletos)."

        if is_ajax:
            return JsonResponse({
                'success': True,
                'message': success_msg,
                'created_count': created_c,
                'updated_count': updated_c,
                'errors_count': errors_c,
                'errors': report['errors'],
            })

        messages.success(request, success_msg)
        return redirect('bulk_participant_create')




class LoginOtpView(View):
    def get(self, request):
        next_url = safe_next_url(request, request.GET.get('next', ''), default='')
        if request.session.get('participant_id'):
            return redirect(next_url or 'my_claims')
        phone = request.GET.get('phone', '').strip()
        step = request.GET.get('step', 'phone')

        formatted_phone_display = ""
        if phone:
            cleaned = clean_phone_number(phone)
            dummy = Participant(whatsapp=cleaned)
            formatted_phone_display = dummy.formatted_phone

        dev_code = None
        if can_expose_dev_otp() and step == 'verify' and phone:
            cleaned = clean_phone_number(phone)
            latest = WhatsAppOTP.objects.filter(phone=cleaned, is_used=False).first()
            if latest and latest.is_valid():
                dev_code = latest.code

        return render(request, 'participants/login_otp.html', {
            'phone': phone,
            'formatted_phone': formatted_phone_display,
            'step': step,
            'next_url': next_url,
            'dev_code': dev_code,
        })

    def post(self, request):
        action = request.POST.get('action')
        phone = request.POST.get('phone', '').strip()
        next_url = safe_next_url(
            request, request.POST.get('next', '') or request.GET.get('next', ''), default=''
        )
        is_ajax = request.headers.get('X-Requested-With') == 'XMLHttpRequest'

        if action == 'send_otp':
            success, msg, dev_code = OTPService.send_otp(phone, ip_address=get_client_ip(request))
            if is_ajax:
                payload = {'success': success, 'message': msg}
                if can_expose_dev_otp():
                    payload['dev_code'] = dev_code
                return JsonResponse(payload)
            if success:
                messages.success(request, msg)
                query = f"step=verify&phone={clean_phone_number(phone)}"
                if next_url:
                    from urllib.parse import quote
                    query += f"&next={quote(next_url)}"
                return redirect(f"/me/login/?{query}")
            else:
                messages.error(request, msg)
                return render(request, 'participants/login_otp.html', {'phone': phone, 'step': 'phone', 'next_url': next_url})

        elif action == 'verify_otp':
            code = request.POST.get('code', '').strip()
            success, msg, participant = OTPService.verify_otp(phone, code)

            target_redirect = next_url or '/me/'

            if is_ajax:
                if success and participant:
                    login_participant(request, participant)
                    return JsonResponse({'success': True, 'message': msg, 'redirect_url': target_redirect})
                return JsonResponse({'success': False, 'message': msg})

            if success and participant:
                login_participant(request, participant)
                messages.success(request, f"Bem-vindo(a), {participant.display_name}!")
                return redirect(target_redirect)
            else:
                messages.error(request, msg)
                return render(request, 'participants/login_otp.html', {
                    'phone': phone,
                    'step': 'verify',
                    'next_url': next_url
                })

        return redirect('login_otp')


class ProfileUpdateView(View):
    def post(self, request):
        participant_id = request.session.get('participant_id')
        if not participant_id:
            return redirect('login_otp')

        try:
            participant = Participant.objects.get(id=participant_id)
        except Participant.DoesNotExist:
            request.session.pop('participant_id', None)
            return redirect('login_otp')

        name = request.POST.get('name', '').strip()
        username = request.POST.get('username', '').strip()
        social_handle = request.POST.get('social_handle', '').strip()

        if not name:
            messages.error(request, "O nome do participante é obrigatório.")
            return redirect('my_claims')

        # Se informou o @ sem o prefixo '@', adiciona automaticamente para padronização
        if social_handle and not social_handle.startswith('@'):
            social_handle = f"@{social_handle}"

        participant.name = name
        participant.username = username
        participant.social_handle = social_handle
        participant.save(update_fields=['name', 'username', 'social_handle'])

        messages.success(request, f"✨ Perfil atualizado com sucesso, {participant.display_name}!")
        return redirect('my_claims')


class MyClaimsView(View):
    def get(self, request):
        participant_id = request.session.get('participant_id')
        if not participant_id:
            return redirect('login_otp')

        try:
            participant = Participant.objects.get(id=participant_id)
        except Participant.DoesNotExist:
            request.session.pop('participant_id', None)
            return redirect('login_otp')

        # O que é de GOM arquivado ou desativado some do painel (apps/goms/arquivo.py); a exportação LGPD traz tudo.
        claims = participant.claims.filter(slot__set__ceg__gom__is_active=True).select_related(
            'slot__set__ceg__era__group',
            'slot__set__ceg__caixa',
            'slot__set__ceg__gom',
            'slot__item_definition__tipo_item',
            'slot__pacote_nacional'
        ).order_by('-claimed_at')

        claims_list = list(claims)
        total_claims_count = len(claims_list)
        pending_claims_count = sum(1 for c in claims_list if c.status == Claim.Status.PENDING)
        paid_claims_count = sum(1 for c in claims_list if c.status == Claim.Status.PAID)

        # Itens Individuais (Mercari) vinculados ao participante
        itens_individuais = participant.itens_individuais.filter(gom__is_active=True).select_related('caixa', 'pacote_nacional', 'gom').order_by('-created_at')
        itens_individuais_list = list(itens_individuais)
        itens_individuais_count = len(itens_individuais_list)

        # Pacotes Nacionais de envio do participante
        pacotes_nacionais = list(participant.pacotes_nacionais.filter(gom__is_active=True).select_related('gom').prefetch_related(
            'slots__item_definition__tipo_item',
            'slots__set__ceg__era__group',
            'itens_individuais__tipo_item'
        ).order_by('-created_at'))
        itens_frete_unpaid_count = sum(1 for it in itens_individuais_list if it.frete_inter and it.frete_inter > 0 and not it.frete_inter_pago)
        itens_taxa_unpaid_count = sum(1 for it in itens_individuais_list if it.taxa_aduaneira and it.taxa_aduaneira > 0 and not it.taxa_aduaneira_paga)

        # Contagens de frete inter e taxa não pagos (considerando valor efetivo do slot ou da CEG)
        inter_unpaid_count = sum(
            1 for c in claims_list
            if c.slot.frete_inter and c.slot.frete_inter > 0 and not c.slot.is_frete_inter_paid
        )
        taxa_unpaid_count = sum(
            1 for c in claims_list
            if c.slot.taxa_aduaneira and c.slot.taxa_aduaneira > 0 and not c.slot.is_taxa_aduaneira_paid
        )

        # Agrupamento de reservas por CEG para facilitar o pagamento e visualização
        cegs_dict = {}
        groups_dict = {}
        caixas_dict = {}
        itens_sem_caixa_count = 0

        sem_caixa_dict = {
            'id': 'NONE',
            'nome': 'Itens Fora de Caixas (Sem Remessa)',
            'slug': '',
            'origem': '',
            'origem_display': '',
            'status': '',
            'status_display': 'Sem Remessa',
            'codigo_rastreio': '',
            'tracking_url': '',
            'prazo_frete': None,
            'prazo_taxa': None,
            'items_count': 0,
            'cegs_ids': set(),
            'cegs_names': set(),
            'mercari_count': 0,
            'total_items_pending': Decimal('0.00'),
            'total_frete_pending': Decimal('0.00'),
            'total_taxa_pending': Decimal('0.00'),
            'total_geral_pendente': Decimal('0.00'),
            'pix_key': '',
            'pix_instructions': '',
            'gom_ids': set(),  # se tiver itens de mais de um GOM, não há chave Pix única
        }

        for claim in claims_list:
            ceg = claim.slot.set.ceg
            group = ceg.era.group

            if ceg.caixa:
                c = ceg.caixa
                if c.id not in caixas_dict:
                    caixas_dict[c.id] = {
                        'id': str(c.id),
                        'caixa_obj': c,
                        'gom_id': str(c.gom_id),
                        'gom_name': c.gom.name,
                        'nome': c.nome,
                        'slug': c.slug,
                        'origem': c.origem,
                        'origem_display': c.get_origem_display(),
                        'status': c.status,
                        'status_display': c.get_status_display(),
                        'codigo_rastreio': c.codigo_rastreio,
                        'tracking_url': c.tracking_url,
                        'prazo_frete': c.prazo_frete,
                        'prazo_taxa': c.prazo_taxa,
                        'items_count': 0,
                        'cegs_ids': set(),
                        'cegs_names': set(),
                        'mercari_count': 0,
                        'total_items_pending': Decimal('0.00'),
                        'total_frete_pending': Decimal('0.00'),
                        'total_taxa_pending': Decimal('0.00'),
                        'total_geral_pendente': Decimal('0.00'),
                        'pix_key': '',
                        'pix_instructions': '',
                    }
                caixas_dict[c.id]['items_count'] += 1
                caixas_dict[c.id]['cegs_ids'].add(ceg.id)
                caixas_dict[c.id]['cegs_names'].add(ceg.title)
                if not caixas_dict[c.id]['pix_key'] and ceg.pix_key:
                    caixas_dict[c.id]['pix_key'] = ceg.pix_key
                    caixas_dict[c.id]['pix_instructions'] = ceg.pix_instructions
                target_caixa = caixas_dict[c.id]
            else:
                itens_sem_caixa_count += 1
                sem_caixa_dict['items_count'] += 1
                sem_caixa_dict['gom_ids'].add(ceg.gom_id)
                sem_caixa_dict['cegs_ids'].add(ceg.id)
                sem_caixa_dict['cegs_names'].add(ceg.title)
                if not sem_caixa_dict['pix_key'] and ceg.pix_key:
                    sem_caixa_dict['pix_key'] = ceg.pix_key
                    sem_caixa_dict['pix_instructions'] = ceg.pix_instructions
                target_caixa = sem_caixa_dict

            if group.id not in groups_dict:
                groups_dict[group.id] = {
                    'id': group.id,
                    'name': group.name,
                    'total_items': 0,
                }
            groups_dict[group.id]['total_items'] += 1

            if ceg.id not in cegs_dict:
                cegs_dict[ceg.id] = {
                    'ceg': ceg,
                    'group': group,
                    'gom': ceg.gom,
                    'gom_id': str(ceg.gom_id),
                    'caixa': ceg.caixa,
                    'caixa_id': str(ceg.caixa_id) if ceg.caixa_id else '',
                    'claims': [],
                    'total_pending': Decimal('0.00'),
                    'total_paid': Decimal('0.00'),
                    'count_pending': 0,
                    'count_paid': 0,
                    'count_inter_unpaid': 0,
                    'count_taxa_unpaid': 0,
                    'count_inter_paid': 0,
                    'count_taxa_paid': 0,
                    'count_any_unpaid': 0,
                    'total_frete_inter': Decimal('0.00'),
                    'total_frete_inter_pendente': Decimal('0.00'),
                    'total_frete_inter_pago': Decimal('0.00'),
                    'total_taxa_aduaneira': Decimal('0.00'),
                    'total_taxa_aduaneira_pendente': Decimal('0.00'),
                    'total_taxa_aduaneira_paga': Decimal('0.00'),
                    'tipos_dict': {},
                }
            ceg_data = cegs_dict[ceg.id]
            ceg_data['claims'].append(claim)

            # Preço do Item
            if claim.status == Claim.Status.PENDING:
                ceg_data['total_pending'] += claim.total_price
                ceg_data['count_pending'] += 1
                target_caixa['total_items_pending'] += claim.total_price
            elif claim.status == Claim.Status.PAID:
                ceg_data['total_paid'] += claim.total_price
                ceg_data['count_paid'] += 1

            # Frete Inter e Taxa Aduaneira efetivos do Slot
            slot = claim.slot
            slot_frete = slot.frete_inter or Decimal('0.00')
            slot_taxa = slot.taxa_aduaneira or Decimal('0.00')

            if slot_frete > 0:
                ceg_data['total_frete_inter'] += slot_frete
                if slot.is_frete_inter_paid:
                    ceg_data['total_frete_inter_pago'] += slot_frete
                    ceg_data['count_inter_paid'] += 1
                else:
                    ceg_data['total_frete_inter_pendente'] += slot_frete
                    ceg_data['count_inter_unpaid'] += 1
                    target_caixa['total_frete_pending'] += slot_frete

            if slot_taxa > 0:
                ceg_data['total_taxa_aduaneira'] += slot_taxa
                if slot.is_taxa_aduaneira_paid:
                    ceg_data['total_taxa_aduaneira_paga'] += slot_taxa
                    ceg_data['count_taxa_paid'] += 1
                else:
                    ceg_data['total_taxa_aduaneira_pendente'] += slot_taxa
                    ceg_data['count_taxa_unpaid'] += 1
                    target_caixa['total_taxa_pending'] += slot_taxa

            # Resumo detalhado por Tipo de Item para exibição no Acordeão
            item_def = slot.item_definition
            if item_def.tipo_item:
                tipo_key = f"ti_{item_def.tipo_item.id}"
                tipo_nome = item_def.tipo_item.nome
            elif item_def.item_type:
                tipo_key = f"it_{item_def.item_type}"
                tipo_nome = item_def.get_item_type_display()
            else:
                tipo_key = "outros"
                tipo_nome = "Outros"

            if tipo_key not in ceg_data['tipos_dict']:
                ceg_data['tipos_dict'][tipo_key] = {
                    'tipo_nome': tipo_nome,
                    'count': 0,
                    'frete_unitario': slot_frete,
                    'taxa_unitaria': slot_taxa,
                    'frete_total': Decimal('0.00'),
                    'taxa_total': Decimal('0.00'),
                    'frete_pendente': Decimal('0.00'),
                    'taxa_pendente': Decimal('0.00'),
                    'frete_pago': Decimal('0.00'),
                    'taxa_paga': Decimal('0.00'),
                    'count_frete_unpaid': 0,
                    'count_taxa_unpaid': 0,
                    'prazo_frete': slot.prazo_frete_inter_efetivo,
                    'prazo_taxa': slot.prazo_taxa_aduaneira_efetivo,
                }
            td = ceg_data['tipos_dict'][tipo_key]
            td['count'] += 1
            td['frete_total'] += slot_frete
            td['taxa_total'] += slot_taxa
            if slot_frete > 0:
                if not slot.is_frete_inter_paid:
                    td['frete_pendente'] += slot_frete
                    td['count_frete_unpaid'] += 1
                else:
                    td['frete_pago'] += slot_frete
            if slot_taxa > 0:
                if not slot.is_taxa_aduaneira_paid:
                    td['taxa_pendente'] += slot_taxa
                    td['count_taxa_unpaid'] += 1
                else:
                    td['taxa_paga'] += slot_taxa

        # Consolidação de Totais e Tipos de Itens por CEG
        for c_data in cegs_dict.values():
            c_data['count_any_unpaid'] = sum(
                1 for cl in c_data['claims']
                if cl.status == Claim.Status.PENDING
                or (cl.slot.frete_inter and cl.slot.frete_inter > 0 and not cl.slot.is_frete_inter_paid)
                or (cl.slot.taxa_aduaneira and cl.slot.taxa_aduaneira > 0 and not cl.slot.is_taxa_aduaneira_paid)
            )
            c_data['total_devido_frete_taxa'] = c_data['total_frete_inter_pendente'] + c_data['total_taxa_aduaneira_pendente']
            c_data['total_geral_pendente'] = c_data['total_pending'] + c_data['total_devido_frete_taxa']
            tipos_resumo = sorted(c_data['tipos_dict'].values(), key=lambda x: x['tipo_nome'])
            c_data['tipos_resumo'] = tipos_resumo

            fretes_set = {t['frete_unitario'] for t in tipos_resumo if t['frete_unitario'] > 0}
            taxas_set = {t['taxa_unitaria'] for t in tipos_resumo if t['taxa_unitaria'] > 0}
            c_data['has_multiple_fretes'] = len(fretes_set) > 1
            c_data['has_multiple_taxas'] = len(taxas_set) > 1
            c_data['single_frete_inter'] = next(iter(fretes_set)) if len(fretes_set) == 1 else None
            c_data['single_taxa_aduaneira'] = next(iter(taxas_set)) if len(taxas_set) == 1 else None
            c_data['has_any_rates'] = bool(fretes_set or taxas_set or c_data['total_frete_inter'] > 0 or c_data['total_taxa_aduaneira'] > 0)

            # Chaves Pix específicas por categoria e instruções
            ceg = c_data['ceg']
            c_data['pix_key_item'] = ceg.get_pix_key_item()
            c_data['pix_instructions_item'] = ceg.get_pix_instructions_item()
            c_data['pix_key_frete'] = ceg.get_pix_key_frete()
            c_data['pix_instructions_frete'] = ceg.get_pix_instructions_frete()
            c_data['pix_key_taxa'] = ceg.get_pix_key_taxa()
            c_data['pix_instructions_taxa'] = ceg.get_pix_instructions_taxa()

            active_ceg_keys = []
            if c_data['count_pending'] > 0 and c_data['pix_key_item']:
                active_ceg_keys.append(c_data['pix_key_item'])
            if c_data['count_inter_unpaid'] > 0 and c_data['pix_key_frete']:
                active_ceg_keys.append(c_data['pix_key_frete'])
            if c_data['count_taxa_unpaid'] > 0 and c_data['pix_key_taxa']:
                active_ceg_keys.append(c_data['pix_key_taxa'])
            c_data['has_distinct_pix_keys'] = len(set(active_ceg_keys)) > 1

        # Chave Pix padrão de CADA GOM (nunca a de outro GOM): apps/participants/gom_panel.py
        gom_pix = gom_pix_defaults(list(cegs_dict.values()), itens_individuais_list)

        for item in itens_individuais_list:
            qtd = item.quantidade or 1
            if item.caixa:
                c = item.caixa
                if c.id not in caixas_dict:
                    caixas_dict[c.id] = {
                        'id': str(c.id),
                        'caixa_obj': c,
                        'gom_id': str(c.gom_id),
                        'gom_name': c.gom.name,
                        'nome': c.nome,
                        'slug': c.slug,
                        'origem': c.origem,
                        'origem_display': c.get_origem_display(),
                        'status': c.status,
                        'status_display': c.get_status_display(),
                        'codigo_rastreio': c.codigo_rastreio,
                        'tracking_url': c.tracking_url,
                        'prazo_frete': c.prazo_frete,
                        'prazo_taxa': c.prazo_taxa,
                        'items_count': 0,
                        'cegs_ids': set(),
                        'cegs_names': set(),
                        'mercari_count': 0,
                        'total_items_pending': Decimal('0.00'),
                        'total_frete_pending': Decimal('0.00'),
                        'total_taxa_pending': Decimal('0.00'),
                        'total_geral_pendente': Decimal('0.00'),
                        'pix_key': '',
                        'pix_instructions': '',
                    }
                caixas_dict[c.id]['items_count'] += qtd
                caixas_dict[c.id]['mercari_count'] += qtd
                target_caixa = caixas_dict[c.id]
            else:
                itens_sem_caixa_count += qtd
                sem_caixa_dict['items_count'] += qtd
                sem_caixa_dict['gom_ids'].add(item.gom_id)
                sem_caixa_dict['mercari_count'] += qtd
                target_caixa = sem_caixa_dict

            # Pendências financeiras do item avulso
            if item.preco_produto and not item.produto_pago:
                target_caixa['total_items_pending'] += item.preco_produto
            if item.frete_inter and not item.frete_inter_pago:
                target_caixa['total_frete_pending'] += item.frete_inter
            if item.taxa_aduaneira and not item.taxa_aduaneira_paga:
                target_caixa['total_taxa_pending'] += item.taxa_aduaneira

        caixas_list = []
        for c_id, c_data in caixas_dict.items():
            c_data['cegs_count'] = len(c_data['cegs_ids'])
            c_data['cegs_names_list'] = sorted(list(c_data['cegs_names']))
            if not c_data['pix_key']:
                c_data['pix_key'], c_data['pix_instructions'] = gom_pix.get(c_data['caixa_obj'].gom_id, ('', ''))
            c_data['total_geral_pendente'] = (
                c_data['total_items_pending'] +
                c_data['total_frete_pending'] +
                c_data['total_taxa_pending']
            )

            # Chaves Pix específicas para a Caixa
            caixa_obj = c_data.get('caixa_obj')
            if caixa_obj:
                c_data['pix_key_frete'] = caixa_obj.get_pix_key_frete() or c_data['pix_key']
                c_data['pix_instructions_frete'] = caixa_obj.get_pix_instructions_frete() or c_data['pix_instructions']
                c_data['pix_key_taxa'] = caixa_obj.get_pix_key_taxa() or c_data['pix_key']
                c_data['pix_instructions_taxa'] = caixa_obj.get_pix_instructions_taxa() or c_data['pix_instructions']
            else:
                c_data['pix_key_frete'] = c_data['pix_key']
                c_data['pix_instructions_frete'] = c_data['pix_instructions']
                c_data['pix_key_taxa'] = c_data['pix_key']
                c_data['pix_instructions_taxa'] = c_data['pix_instructions']
            c_data['pix_key_item'] = c_data['pix_key']
            c_data['pix_instructions_item'] = c_data['pix_instructions']

            caixa_active_keys = []
            if c_data['total_items_pending'] > 0 and c_data['pix_key_item']:
                caixa_active_keys.append(c_data['pix_key_item'])
            if c_data['total_frete_pending'] > 0 and c_data['pix_key_frete']:
                caixa_active_keys.append(c_data['pix_key_frete'])
            if c_data['total_taxa_pending'] > 0 and c_data['pix_key_taxa']:
                caixa_active_keys.append(c_data['pix_key_taxa'])
            c_data['has_distinct_pix_keys'] = len(set(caixa_active_keys)) > 1

            caixas_list.append(c_data)

        caixas_list.sort(key=lambda x: x['nome'])

        sem_caixa_dict['cegs_count'] = len(sem_caixa_dict['cegs_ids'])
        sem_caixa_dict['cegs_names_list'] = sorted(list(sem_caixa_dict['cegs_names']))
        sem_caixa_dict['mixed_goms'] = len(sem_caixa_dict['gom_ids']) > 1
        if sem_caixa_dict['mixed_goms']:
            # Itens de GOMs diferentes: sem chave única; o joiner paga por CEG/GOM.
            sem_caixa_dict['pix_key'] = sem_caixa_dict['pix_instructions'] = ''
        elif not sem_caixa_dict['pix_key'] and sem_caixa_dict['gom_ids']:
            only_gom = next(iter(sem_caixa_dict['gom_ids']))
            sem_caixa_dict['pix_key'], sem_caixa_dict['pix_instructions'] = gom_pix.get(only_gom, ('', ''))
        sem_caixa_dict['total_geral_pendente'] = (
            sem_caixa_dict['total_items_pending'] +
            sem_caixa_dict['total_frete_pending'] +
            sem_caixa_dict['total_taxa_pending']
        )
        sem_caixa_dict['pix_key_frete'] = sem_caixa_dict['pix_key']
        sem_caixa_dict['pix_instructions_frete'] = sem_caixa_dict['pix_instructions']
        sem_caixa_dict['pix_key_taxa'] = sem_caixa_dict['pix_key']
        sem_caixa_dict['pix_instructions_taxa'] = sem_caixa_dict['pix_instructions']
        if not sem_caixa_dict['mixed_goms'] and sem_caixa_dict['gom_ids']:
            # Um único GOM: frete e taxa usam as chaves padrão do GOM para cada tipo.
            only_gom_id = next(iter(sem_caixa_dict['gom_ids']))
            sem_gom = (next((c['ceg'].gom for c in cegs_dict.values() if c['ceg'].gom_id == only_gom_id), None)
                       or next((it.gom for it in itens_individuais_list if it.gom_id == only_gom_id), None))
            if sem_gom is not None:
                for kind in ('frete', 'taxa'):
                    key, inst = sem_gom.pix_for(kind)
                    if key:
                        sem_caixa_dict[f'pix_key_{kind}'], sem_caixa_dict[f'pix_instructions_{kind}'] = key, inst
        sem_caixa_dict['pix_key_item'] = sem_caixa_dict['pix_key']
        sem_caixa_dict['pix_instructions_item'] = sem_caixa_dict['pix_instructions']
        sem_caixa_dict['has_distinct_pix_keys'] = False

        caixas_com_pendencias = [
            c_data for c_data in caixas_list
            if c_data['total_geral_pendente'] > 0
        ]
        if sem_caixa_dict['total_geral_pendente'] > 0:
            caixas_com_pendencias.append(sem_caixa_dict)

        total_geral_pendente_caixas = sum(c['total_geral_pendente'] for c in caixas_com_pendencias)

        # Consolidação Mercari / Itens Avulsos
        mercari_items_pending = []
        mercari_total_produtos_pendente = Decimal('0.00')
        mercari_total_frete_pendente = Decimal('0.00')
        mercari_total_taxa_pendente = Decimal('0.00')

        for it in itens_individuais_list:
            prod_pending = it.preco_produto if (it.preco_produto and not it.produto_pago) else Decimal('0.00')
            frete_pending = it.frete_inter if (it.frete_inter and not it.frete_inter_pago) else Decimal('0.00')
            taxa_pending = it.taxa_aduaneira if (it.taxa_aduaneira and not it.taxa_aduaneira_paga) else Decimal('0.00')
            total_it_pending = prod_pending + frete_pending + taxa_pending

            if total_it_pending > 0:
                mercari_total_produtos_pendente += prod_pending
                mercari_total_frete_pendente += frete_pending
                mercari_total_taxa_pendente += taxa_pending
                mercari_items_pending.append({
                    'item': it,
                    'prod_pending': prod_pending,
                    'frete_pending': frete_pending,
                    'taxa_pending': taxa_pending,
                    'total_pending': total_it_pending,
                })

        mercari_total_geral_pendente = (
            mercari_total_produtos_pendente +
            mercari_total_frete_pendente +
            mercari_total_taxa_pendente
        )

        mercari_pendencias = {
            'items': mercari_items_pending,
            'items_count': len(mercari_items_pending),
            'total_produtos_pendente': mercari_total_produtos_pendente,
            'total_frete_pendente': mercari_total_frete_pendente,
            'total_taxa_pendente': mercari_total_taxa_pendente,
            'total_geral_pendente': mercari_total_geral_pendente,
            # Cada GOM com a própria chave; com um GOM só, a chave fica no topo como antes.
            'por_gom': mercari_pix_by_gom(mercari_items_pending, gom_pix),
        }
        mercari_pendencias['pix_key'] = (mercari_pendencias['por_gom'][0]['pix_key']
                                         if len(mercari_pendencias['por_gom']) == 1 else '')
        mercari_pendencias['pix_instructions'] = (mercari_pendencias['por_gom'][0]['pix_instructions']
                                                  if len(mercari_pendencias['por_gom']) == 1 else '')
        total_geral_pendente_mercari = mercari_total_geral_pendente

        total_pending_all = sum(c['total_pending'] for c in cegs_dict.values())
        total_paid_all = sum(c['total_paid'] for c in cegs_dict.values())

        cegs_filter_list = [
            {
                'id': c_data['ceg'].id,
                'title': c_data['ceg'].title,
                'group_id': c_data['group'].id,
                'group_name': c_data['group'].name,
                'gom_id': c_data['gom_id'],
                'gom_name': c_data['gom'].name,
                'caixa_id': c_data['caixa_id'],
                'items_count': len(c_data['claims']),
                'count_pending': c_data['count_pending'],
                'count_paid': c_data['count_paid'],
                'count_inter_unpaid': c_data['count_inter_unpaid'],
                'count_taxa_unpaid': c_data['count_taxa_unpaid'],
                'count_any_unpaid': c_data['count_any_unpaid'],
                'search_text': ' '.join(filter(None, [
                    c_data['ceg'].title,
                    c_data['group'].name,
                    c_data.get('caixa').nome if c_data.get('caixa') else '',
                    c_data.get('caixa').codigo_rastreio if c_data.get('caixa') else '',
                    ' '.join([
                        f"{cl.slot.item_definition.name} {cl.slot.item_definition.member_name or ''} set {cl.slot.set.set_number}"
                        for cl in c_data['claims']
                    ])
                ])).lower(),
            }
            for c_data in cegs_dict.values()
        ]
        groups_filter_list = sorted(groups_dict.values(), key=lambda g: g['name'])

        mercari_filter_list = [
            {
                'id': it.id,
                'gom_id': str(it.gom_id),
                'caixa_id': str(it.caixa_id) if it.caixa_id else '',
                'status': it.status,
                'frete_inter': float(it.frete_inter or 0),
                'frete_inter_pago': it.frete_inter_pago,
                'taxa_aduaneira': float(it.taxa_aduaneira or 0),
                'taxa_aduaneira_paga': it.taxa_aduaneira_paga,
                'search_text': f"{it.nome} {it.caixa.nome if it.caixa else ''} {it.caixa.codigo_rastreio if it.caixa else ''}".lower(),
            }
            for it in itens_individuais_list
        ]

        total_any_unpaid_count = sum(c['count_any_unpaid'] for c in cegs_dict.values())

        cegs_com_pendencias = [
            c_data for c_data in cegs_dict.values()
            if c_data['total_geral_pendente'] > 0
        ]
        total_geral_pendente_todas_cegs = sum(c['total_geral_pendente'] for c in cegs_com_pendencias)

        is_placeholder_name = participant.name.startswith('Participante ')

        # Notificações do participante
        avisos = participant.notifications.exclude(gom__is_active=False)  # sem avisos de GOM arquivado
        corte = corte_avisos(participant)
        if corte:  # avisos de antes do arquivamento do GOM falam de itens do arquivo
            avisos = avisos.filter(created_at__gt=corte)
        notifications = list(avisos[:25])
        unread_notifications_count = sum(1 for n in notifications if not n.is_read)

        itens_frete_unpaid_total = sum(it.frete_inter for it in itens_individuais_list if it.frete_inter and not it.frete_inter_pago)
        itens_taxa_unpaid_total = sum(it.taxa_aduaneira for it in itens_individuais_list if it.taxa_aduaneira and not it.taxa_aduaneira_paga)
        cegs_frete_unpaid_total = sum(c['total_frete_inter_pendente'] for c in cegs_dict.values())
        cegs_taxa_unpaid_total = sum(c['total_taxa_aduaneira_pendente'] for c in cegs_dict.values())

        # ----------------------------------------------------
        # Acompanhamento de Prazos Próximos (Semáforo de Pagamentos)
        # ----------------------------------------------------
        now = timezone.now()
        prazos_proximos = []

        def get_urgencia_info(prazo):
            delta = prazo - now
            dias = delta.days
            horas = int(delta.total_seconds() // 3600)
            if delta.total_seconds() < 0:
                return ('VENCIDO', '🔴 Vencido', 'bg-red-50 text-red-700 border-red-200 dark:bg-red-950/50 dark:text-red-300 dark:border-red-800/60', dias, horas)
            elif delta.total_seconds() <= 86400:
                return ('HOJE', '🔴 Vence Hoje / Em 24h', 'bg-rose-50 text-rose-700 border-rose-200 dark:bg-rose-950/50 dark:text-rose-300 dark:border-rose-800/60', dias, horas)
            elif dias <= 3:
                return ('EM_BREVE', f'🟡 Vence em {dias}d', 'bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:border-amber-800/60', dias, horas)
            else:
                return ('NORMAL', f'🟢 Vence em {dias}d', 'bg-blue-50 text-blue-700 border-blue-200 dark:bg-blue-950/50 dark:text-blue-300 dark:border-blue-800/60', dias, horas)

        for c_data in cegs_dict.values():
            ceg = c_data['ceg']
            caixa = c_data.get('caixa')

            # a) Prazo de Pagamento de Item
            if c_data['count_pending'] > 0 and ceg.prazo_pagamento_item:
                urg, badge, u_cls, d_rest, h_rest = get_urgencia_info(ceg.prazo_pagamento_item)
                prazos_proximos.append({
                    'tipo': 'ITEM',
                    'tipo_label': 'Item',
                    'origem': ceg.title,
                    'ceg_id': str(ceg.id),
                    'ceg_slug': ceg.slug,
                    'remessa_nome': caixa.nome if caixa else None,
                    'valor': c_data['total_pending'],
                    'itens_count': c_data['count_pending'],
                    'prazo': ceg.prazo_pagamento_item,
                    'pix_key': ceg.get_pix_key_item(),
                    'pix_instructions': ceg.get_pix_instructions_item(),
                    'urgencia': urg,
                    'urgencia_badge': badge,
                    'urgencia_class': u_cls,
                    'horas_restantes': h_rest,
                    'dias_restantes': d_rest,
                })

            # b) Prazo de Frete Internacional
            prazo_frete = (caixa.prazo_frete if caixa and caixa.prazo_frete else ceg.prazo_pagamento_frete_inter)
            if c_data['total_frete_inter_pendente'] > 0 and prazo_frete:
                urg, badge, u_cls, d_rest, h_rest = get_urgencia_info(prazo_frete)
                prazos_proximos.append({
                    'tipo': 'FRETE',
                    'tipo_label': 'Frete Inter',
                    'origem': ceg.title,
                    'ceg_id': str(ceg.id),
                    'ceg_slug': ceg.slug,
                    'remessa_nome': caixa.nome if caixa else None,
                    'valor': c_data['total_frete_inter_pendente'],
                    'itens_count': c_data['count_inter_unpaid'],
                    'prazo': prazo_frete,
                    'pix_key': ceg.get_pix_key_frete(),
                    'pix_instructions': ceg.get_pix_instructions_frete(),
                    'urgencia': urg,
                    'urgencia_badge': badge,
                    'urgencia_class': u_cls,
                    'horas_restantes': h_rest,
                    'dias_restantes': d_rest,
                })

            # c) Prazo de Taxa Aduaneira
            prazo_taxa = (caixa.prazo_taxa if caixa and caixa.prazo_taxa else ceg.prazo_pagamento_taxa_aduaneira)
            if c_data['total_taxa_aduaneira_pendente'] > 0 and prazo_taxa:
                urg, badge, u_cls, d_rest, h_rest = get_urgencia_info(prazo_taxa)
                prazos_proximos.append({
                    'tipo': 'TAXA',
                    'tipo_label': 'Taxa Aduaneira',
                    'origem': ceg.title,
                    'ceg_id': str(ceg.id),
                    'ceg_slug': ceg.slug,
                    'remessa_nome': caixa.nome if caixa else None,
                    'valor': c_data['total_taxa_aduaneira_pendente'],
                    'itens_count': c_data['count_taxa_unpaid'],
                    'prazo': prazo_taxa,
                    'pix_key': ceg.get_pix_key_taxa(),
                    'pix_instructions': ceg.get_pix_instructions_taxa(),
                    'urgencia': urg,
                    'urgencia_badge': badge,
                    'urgencia_class': u_cls,
                    'horas_restantes': h_rest,
                    'dias_restantes': d_rest,
                })

        for item in itens_individuais_list:
            if item.frete_inter and not item.frete_inter_pago:
                p_frete = item.prazo_frete_inter or (item.caixa.prazo_frete if item.caixa else None)
                if p_frete:
                    urg, badge, u_cls, d_rest, h_rest = get_urgencia_info(p_frete)
                    prazos_proximos.append({
                        'tipo': 'FRETE',
                        'tipo_label': 'Frete Inter (Mercari)',
                        'origem': item.nome,
                        'ceg_id': None,
                        'ceg_slug': None,
                        'remessa_nome': item.caixa.nome if item.caixa else None,
                        'valor': item.frete_inter,
                        'itens_count': 1,
                        'prazo': p_frete,
                        'pix_key': (item.caixa.get_pix_key_frete() if item.caixa else item.gom.pix_for('frete')[0]),
                        'pix_instructions': (item.caixa.get_pix_instructions_frete() if item.caixa else default_pix_instructions),
                        'urgencia': urg,
                        'urgencia_badge': badge,
                        'urgencia_class': u_cls,
                        'horas_restantes': h_rest,
                        'dias_restantes': d_rest,
                    })

            if item.taxa_aduaneira and not item.taxa_aduaneira_paga:
                p_taxa = item.prazo_taxa_aduaneira or (item.caixa.prazo_taxa if item.caixa else None)
                if p_taxa:
                    urg, badge, u_cls, d_rest, h_rest = get_urgencia_info(p_taxa)
                    prazos_proximos.append({
                        'tipo': 'TAXA',
                        'tipo_label': 'Taxa Aduaneira (Mercari)',
                        'origem': item.nome,
                        'ceg_id': None,
                        'ceg_slug': None,
                        'remessa_nome': item.caixa.nome if item.caixa else None,
                        'valor': item.taxa_aduaneira,
                        'itens_count': 1,
                        'prazo': p_taxa,
                        'pix_key': (item.caixa.get_pix_key_taxa() if item.caixa else item.gom.pix_for('taxa')[0]),
                        'pix_instructions': (item.caixa.get_pix_instructions_taxa() if item.caixa else default_pix_instructions),
                        'urgencia': urg,
                        'urgencia_badge': badge,
                        'urgencia_class': u_cls,
                        'horas_restantes': h_rest,
                        'dias_restantes': d_rest,
                    })

        prazos_proximos.sort(key=lambda x: x['prazo'])
        prazos_urgentes_count = sum(1 for p in prazos_proximos if p['urgencia'] in ['VENCIDO', 'HOJE', 'EM_BREVE'])

        for c_data in cegs_dict.values():
            ceg_id_str = str(c_data['ceg'].id)
            ceg_prazos = [p for p in prazos_proximos if p.get('ceg_id') == ceg_id_str]
            c_data['prazo_destaque'] = ceg_prazos[0] if ceg_prazos else None

        from apps.cegs.models import PacoteNacional, ConfiguracaoEnvio, AuditLog

        itens_caixinha_prontos = []
        itens_caixinha_bloqueados = []

        for claim in claims_list:
            slot = claim.slot
            pode, motivo = slot.check_packaging_eligibility()
            ceg = slot.set.ceg
            era = getattr(ceg, 'era', None)
            group = getattr(era, 'group', None) if era else None
            img_url = (
                slot.item_definition.image_url
                or (ceg.banner_url if ceg else '')
                or (era.banner_url if era else '')
                or (group.image_url if group else '')
                or ''
            )
            item_data = {
                'uid': f"slot_{slot.id}",
                'type': 'slot',
                'id': slot.id,
                'titulo': slot.item_definition.name,
                'integrante': slot.item_definition.member_name or '',
                'origem': ceg.title,
                'set_number': slot.set.set_number,
                'tipo_item': slot.item_definition.tipo_item_nome,
                'imagem': img_url,
                'preco': slot.price,
                'motivo_bloqueio': motivo,
                'pode_empacotar': pode,
                'gom_id': ceg.gom_id,
                'gom_name': ceg.gom.name,
                'chegou_em': ceg.caixa.data_recebimento if ceg.caixa_id else None,
            }
            if pode:
                itens_caixinha_prontos.append(item_data)
            else:
                if not slot.pacote_nacional or slot.pacote_nacional.status not in [PacoteNacional.Status.ENVIADO, PacoteNacional.Status.ENTREGUE]:
                    itens_caixinha_bloqueados.append(item_data)

        for item in itens_individuais_list:
            pode, motivo = item.check_packaging_eligibility()
            item_data = {
                'uid': f"mercari_{item.id}",
                'type': 'mercari',
                'id': item.id,
                'titulo': item.nome,
                'integrante': '',
                'origem': 'Mercari / Pedido Individual',
                'tipo_item': item.tipo_item_nome,
                'imagem': item.image_display_url,
                'preco': item.preco_produto or 0,
                'motivo_bloqueio': motivo,
                'pode_empacotar': pode,
                'gom_id': item.gom_id,
                'gom_name': item.gom.name,
                'chegou_em': item.caixa.data_recebimento if item.caixa_id else None,
            }
            if pode:
                itens_caixinha_prontos.append(item_data)
            else:
                if not item.pacote_nacional or item.pacote_nacional.status not in [PacoteNacional.Status.ENVIADO, PacoteNacional.Status.ENTREGUE]:
                    itens_caixinha_bloqueados.append(item_data)

        goms_list = goms_summary(list(cegs_dict.values()), itens_individuais_list, pacotes_nacionais,
                                 mercari_items_pending)
        goms_by_id = {c['ceg'].gom_id: c['ceg'].gom for c in cegs_dict.values()}
        goms_by_id.update({it.gom_id: it.gom for it in itens_individuais_list})

        pacotes_em_andamento = [p for p in pacotes_nacionais if p.status != PacoteNacional.Status.ENTREGUE]
        pacotes_recebidos = [p for p in pacotes_nacionais if p.status == PacoteNacional.Status.ENTREGUE]

        claims_preview_dict = {
            str(claim.id): {
                'title': claim.slot.item_definition.name,
                'member': claim.slot.item_definition.member_name or '',
                'image': claim.slot.item_definition.image_url or '',
                'ceg': claim.slot.set.ceg.title,
                'set': claim.slot.set.set_number,
                'price': f"{claim.total_price:.2f}",
                'claimedAt': claim.claimed_at.strftime('%d/%m/%Y %H:%M'),
                'lifecycle': {
                    'stage': claim.lifecycle.get('stage', 1),
                    'code': claim.lifecycle.get('code', ''),
                    'label': claim.lifecycle.get('label', ''),
                    'icon': claim.lifecycle.get('icon', ''),
                    'badgeClass': claim.lifecycle.get('badge_class', ''),
                    'detail': claim.lifecycle.get('detail', ''),
                },
                'pixKey': claim.slot.set.ceg.get_pix_key_item(),
                'cegId': str(claim.slot.set.ceg.id),
                'isItemPaid': bool(claim.status == Claim.Status.PAID or claim.slot.is_item_paid),
                'freteInter': f"{(claim.slot.frete_inter or 0):.2f}",
                'isFretePaid': bool(claim.slot.is_frete_inter_paid),
                'taxaAduaneira': f"{(claim.slot.taxa_aduaneira or 0):.2f}",
                'isTaxaPaid': bool(claim.slot.is_taxa_aduaneira_paid),
                'pacoteId': claim.slot.pacote_nacional.identificador if claim.slot.pacote_nacional else '',
                'pacoteTracking': claim.slot.pacote_nacional.codigo_rastreio if (claim.slot.pacote_nacional and claim.slot.pacote_nacional.codigo_rastreio) else '',
                'pacoteUrl': claim.slot.pacote_nacional.tracking_url if (claim.slot.pacote_nacional and claim.slot.pacote_nacional.tracking_url) else '',
            }
            for claim in claims_list
        }

        return render(request, 'participants/my_claims.html', {
            'participant': participant,
            'claims_preview_dict': claims_preview_dict,
            'cegs_groups': list(cegs_dict.values()),
            'groups_filter_list': groups_filter_list,
            'cegs_filter_list': cegs_filter_list,
            'mercari_filter_list': mercari_filter_list,
            'caixas_list': caixas_list,
            'itens_sem_caixa_count': itens_sem_caixa_count,
            'total_claims_count': total_claims_count,
            'pending_claims_count': pending_claims_count,
            'paid_claims_count': paid_claims_count,
            'inter_unpaid_count': inter_unpaid_count,
            'taxa_unpaid_count': taxa_unpaid_count,
            'total_pending_all': total_pending_all,
            'total_paid_all': total_paid_all,
            'cegs_frete_unpaid_total': cegs_frete_unpaid_total,
            'cegs_taxa_unpaid_total': cegs_taxa_unpaid_total,
            'itens_individuais': itens_individuais_list,
            'itens_individuais_count': itens_individuais_count,
            'itens_frete_unpaid_count': itens_frete_unpaid_count,
            'itens_taxa_unpaid_count': itens_taxa_unpaid_count,
            'itens_frete_unpaid_total': itens_frete_unpaid_total,
            'itens_taxa_unpaid_total': itens_taxa_unpaid_total,
            'is_placeholder_name': is_placeholder_name,
            'notifications': notifications,
            'unread_notifications_count': unread_notifications_count,
            'pacotes_nacionais': pacotes_nacionais,
            'pacotes_em_andamento': pacotes_em_andamento,
            'pacotes_recebidos': pacotes_recebidos,
            'itens_caixinha_prontos': itens_caixinha_prontos,
            'enderecos': list(participant.enderecos.all()),
            'ufs': [uf for uf, _label in UF_CHOICES],
            'itens_caixinha_bloqueados': itens_caixinha_bloqueados,
            'total_caixinha_disponivel': len(itens_caixinha_prontos),
            # Multi-GOM: resumo por GOM (filtro/visão por GOM) e envio de cada GOM na Caixinha
            'goms_list': goms_list,
            'envio_por_gom': shipping_configs_by_gom(itens_caixinha_prontos, goms_by_id),
            'prazos_proximos': prazos_proximos,
            # Seção Pagar (P3): cobranças em aberto agrupadas por GOM, com a chave Pix de cada uma.
            'charges': attach_pix_state(build_charges(
                list(cegs_dict.values()), mercari_items_pending, pacotes_nacionais,
                vitrine=participant.reservas_vitrine.filter(status='RESERVADA').select_related('item__gom')), participant),
            # Seção Meus itens (P3b): claims + avulsos numa lista, com etapa para agrupar e filtrar.
            'items_panel': build_items(claims_list, itens_individuais_list, repasses_por_vaga(participant)),
            # Repasse: pedidos para este joiner aceitar (apps/repasses).
            'repasses_recebidos': repasses_recebidos(participant),
            'item_stages': stage_options(),
            'pacote_steps': PacoteNacional.JOINER_STEPS,
            'prazos_urgentes_count': prazos_urgentes_count,
            'total_any_unpaid_count': total_any_unpaid_count,
            'cegs_com_pendencias': cegs_com_pendencias,
            'total_geral_pendente_todas_cegs': total_geral_pendente_todas_cegs,
            'caixas_com_pendencias': caixas_com_pendencias,
            'total_geral_pendente_caixas': total_geral_pendente_caixas,
            'mercari_pendencias': mercari_pendencias,
            'total_geral_pendente_mercari': total_geral_pendente_mercari,
            'total_geral_pendente_global': total_geral_pendente_todas_cegs + total_geral_pendente_mercari,
        })


    def post(self, request):
        return ProfileUpdateView.as_view()(request)


class MarkNotificationReadView(View):
    """Marca uma notificação como lida pelo participante."""
    def post(self, request, notification_id):
        participant_id = request.session.get('participant_id')
        if not participant_id:
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'success': False, 'error': 'Não autenticado'}, status=401)
            return redirect('login_otp')

        try:
            notif = ParticipantNotification.objects.get(id=notification_id, participant_id=participant_id)
            notif.mark_as_read()
        except ParticipantNotification.DoesNotExist:
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'success': False, 'error': 'Notificação não encontrada'}, status=404)
            return redirect('my_claims')

        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            unread_count = ParticipantNotification.objects.filter(participant_id=participant_id, is_read=False).count()
            return JsonResponse({'success': True, 'unread_count': unread_count})

        messages.success(request, "Aviso marcado como lido.")
        return redirect('my_claims')


class MarkAllNotificationsReadView(View):
    """Marca todas as notificações do participante como lidas."""
    def post(self, request):
        participant_id = request.session.get('participant_id')
        if not participant_id:
            if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
                return JsonResponse({'success': False, 'error': 'Não autenticado'}, status=401)
            return redirect('login_otp')

        ParticipantNotification.objects.filter(participant_id=participant_id, is_read=False).update(
            is_read=True,
            read_at=timezone.now()
        )

        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            return JsonResponse({'success': True, 'unread_count': 0})

        messages.success(request, "Todos os avisos foram marcados como lidos.")
        return redirect('my_claims')


class LogoutView(View):
    def get(self, request):
        logout_participant(request)
        messages.info(request, "Você encerrou sua sessão com sucesso.")
        return redirect('home')


class ConfirmarEntregaPacoteView(View):
    """
    Permite que o participante autenticado marque seu pacote como entregue
    e envie uma nota (1 a 5 estrelas) e feedback/comentário.
    """
    def post(self, request, pacote_id):
        participant_id = request.session.get('participant_id')
        if not participant_id:
            messages.error(request, "Você precisa estar conectado com seu WhatsApp para confirmar a entrega.")
            return redirect('login_otp')

        participant = get_object_or_404(Participant, id=participant_id)
        from apps.cegs.models import PacoteNacional
        pacote = get_object_or_404(PacoteNacional, id=pacote_id, participant=participant)

        rating_str = request.POST.get('rating', '').strip()
        feedback_texto = request.POST.get('feedback', '').strip()

        rating = None
        if rating_str:
            try:
                rating = int(rating_str)
            except ValueError:
                pass

        pacote.marcar_como_entregue(by='JOINER', rating=rating, feedback=feedback_texto)

        messages.success(
            request,
            f"🎉 Entrega do pacote {pacote.identificador} confirmada com sucesso! Muito obrigado pela sua avaliação e feedback!"
        )
        return redirect('my_claims')


class SolicitarEnvioNacionalView(View):
    """
    Permite que o participante solicite o envio nacional dos itens disponíveis em sua caixinha.
    Não coleta endereço no sistema: o endereço é preenchido no Google Forms oficial da GOM.
    Cria um PacoteNacional com status SOLICITADO e vincula os itens selecionados.
    """

    def post(self, request):
        participant_id = request.session.get('participant_id')
        if not participant_id:
            messages.error(request, "Você precisa estar conectado com seu WhatsApp para solicitar o envio.")
            return redirect('login_otp')

        participant = get_object_or_404(Participant, id=participant_id)
        from apps.cegs.models import PacoteNacional, ItemSlot, ItemIndividual, AuditLog

        selected_uids = [u.strip() for u in request.POST.get('selected_uids', '').split(',') if u.strip()]
        observacoes = request.POST.get('observacoes', '').strip()

        if not selected_uids:
            messages.error(request, "Por favor, selecione ao menos um item da sua caixinha para solicitar o envio.")
            return redirect('my_claims')

        # Resolve os itens válidos primeiro e agrupa por GOM: cada GOM envia o próprio pacote.
        por_gom = {}
        for uid in selected_uids:
            obj = None
            if uid.startswith('slot_'):
                obj = ItemSlot.objects.select_related('set__ceg__caixa', 'pacote_nacional').filter(
                    id=uid.replace('slot_', ''), claimed_by=participant).first()
                gom_id = obj.set.ceg.gom_id if obj else None
            elif uid.startswith('mercari_'):
                obj = ItemIndividual.objects.select_related('caixa', 'pacote_nacional').filter(
                    id=uid.replace('mercari_', ''), comprador=participant).first()
                gom_id = obj.gom_id if obj else None
            if obj is not None and obj.pode_empacotar:
                por_gom.setdefault(gom_id, []).append(obj)

        total = sum(len(objs) for objs in por_gom.values())
        if total == 0:
            messages.error(request, "Nenhum dos itens selecionados pôde ser solicitado (itens já empacotados, com pendências financeiras ou em trânsito).")
            return redirect('my_claims')

        # Forma de envio por GOM (C3): obrigatória quando o GOM tem formas ativas; validada antes de criar nada.
        from apps.cegs.models import MetodoEnvio
        metodos = {}
        for gom_id in por_gom:
            ativos = list(MetodoEnvio.objects.filter(gom_id=gom_id, ativo=True))
            if not ativos:
                continue
            escolhido = next((m for m in ativos if str(m.id) == request.POST.get(f'metodo_{gom_id}', '')), None)
            if escolhido is None:
                messages.error(request, "Escolha como você quer receber antes de pedir o envio.")
                return redirect('my_claims')
            metodos[gom_id] = escolhido

        # Endereço (S2): obrigatório se algum GOM vai mandar pelo correio (forma que pede endereço ou sem formas).
        precisa_endereco = any(metodos.get(gid) is None or metodos[gid].pede_endereco for gid in por_gom)
        endereco = participant.enderecos.filter(pk=request.POST.get('endereco_id') or 0).first()
        if precisa_endereco and endereco is None:
            messages.error(request, "Escolha (ou cadastre) o endereço de entrega antes de pedir o envio.")
            return redirect('/me/?tab=envios#enderecos')

        identificadores = []
        for gom_id, objs in por_gom.items():
            metodo = metodos.get(gom_id)
            vai_pelo_correio = metodo is None or metodo.pede_endereco
            pacote = PacoteNacional.objects.create(
                gom_id=gom_id,
                participant=participant,
                status=PacoteNacional.Status.SOLICITADO,
                observacoes_joiner=observacoes,
                solicitado_em=timezone.now(),
                metodo_envio=metodo,
                metodo_nome=metodo.nome if metodo else '',
                endereco_destinatario=endereco.texto_completo() if vai_pelo_correio and endereco else '',
                cep_destinatario=endereco.cep_formatado if vai_pelo_correio and endereco else '',
            )
            for obj in objs:
                obj.pacote_nacional = pacote
                obj.save(update_fields=['pacote_nacional'])
            identificadores.append(pacote.identificador)
            try:
                AuditLog.objects.create(
                    gom_id=gom_id,
                    event_type=AuditLog.EventType.PACKAGE_REQUESTED,
                    participant=participant,
                    participant_name=participant.name,
                    participant_phone=participant.whatsapp,
                    pacote_nacional=pacote,
                    action_label=f"Solicitação de envio nacional ({len(objs)} itens) via Minha Caixinha",
                    new_value=pacote.identificador,
                )
            except Exception:
                pass

        pacotes_txt = ', '.join(identificadores)
        messages.success(
            request,
            f"🎉 Solicitação de envio ({total} item(ns)) realizada com sucesso! Pacote(s): {pacotes_txt}. "
            "A GOM foi notificada e em breve cotará seu frete nacional."
        )
        return redirect('/me/?tab=caixinha')


class CancelarSolicitacaoEnvioView(View):
    """
    Permite que o participante cancele uma solicitação de envio pendente (status SOLICITADO),
    liberando os itens de volta para a sua Minha Caixinha.
    """

    def post(self, request, pacote_id):
        participant_id = request.session.get('participant_id')
        if not participant_id:
            messages.error(request, "Você precisa estar conectado para cancelar.")
            return redirect('login_otp')

        participant = get_object_or_404(Participant, id=participant_id)
        from apps.cegs.models import PacoteNacional
        pacote = get_object_or_404(PacoteNacional, id=pacote_id, participant=participant)

        if pacote.status != PacoteNacional.Status.SOLICITADO:
            messages.error(request, "Apenas solicitações aguardando cotação da GOM podem ser canceladas pelo joiner.")
            return redirect('/me/?tab=caixinha')

        identificador = pacote.identificador
        pacote.slots.update(pacote_nacional=None)
        pacote.itens_individuais.update(pacote_nacional=None)
        pacote.delete()

        messages.success(request, f"Solicitação {identificador} cancelada com sucesso. Seus itens voltaram para a sua caixinha.")
        return redirect('/me/?tab=caixinha')

