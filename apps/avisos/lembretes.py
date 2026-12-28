"""
Lembretes por push (decisões de 2026-12-28, docs/SITE_ONLY_PLAN.md "Lembretes"):

- **Abertura:** só para quem tocou em "Me avisa quando abrir" na CEG. Push 1 h e 5 min antes de `opens_at`.
- **Prazo de pagamento:** ligado para todo joiner (dá para desligar em Avisos, categoria "lembretes").
  Push 5 dias e 1 dia antes do prazo do item, do frete internacional e da taxa de cada CEG com valor em aberto.

Tudo vira uma ParticipantNotification (aparece na central do /me/ e vai por push pelo sinal de apps/avisos/signals.py).
Só push, nunca e-mail: a cota de e-mail (~500/dia) é dos códigos de login.

Cada lembrete tem uma chave única (LembreteEnviado): rodar de novo, ou em vários processos ao mesmo tempo, não
repete. Se o GOM muda o prazo ou o horário de abertura, a chave muda e o lembrete do novo horário sai.
Quem roda: o agendador em thread (agendador.py) a cada minuto, ou `python manage.py enviar_lembretes`.
"""
import logging
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.utils import timezone

logger = logging.getLogger(__name__)

CATEGORIA = 'lembretes'
MARCOS_ABERTURA = (('5min', timedelta(minutes=5)), ('1h', timedelta(hours=1)))
MARCOS_PAGAMENTO = (('1d', timedelta(days=1)), ('5d', timedelta(days=5)))


def _marco(falta, marcos):
    """O menor marco que já chegou (ex.: faltam 40 min → '1h'; faltam 3 min → '5min')."""
    for nome, limite in marcos:
        if falta <= limite:
            return nome
    return None


def _marcar(chave):
    """True se esta chave ainda não tinha sido enviada (e marca agora)."""
    from .models import LembreteEnviado
    try:
        with transaction.atomic():
            LembreteEnviado.objects.create(chave=chave[:160])
        return True
    except IntegrityError:
        return False


def _avisar(participant, gom, titulo, texto, url):
    from apps.participants.models import ParticipantNotification
    ParticipantNotification.objects.create(
        participant=participant, gom=gom, title=titulo[:200], message=texto, url=url,
        notification_type=ParticipantNotification.NotificationType.GENERAL, categoria=CATEGORIA,
    )


def _quando(dt):
    local = timezone.localtime(dt)
    return local.strftime('%d/%m às %H:%M')


def _brl(v):
    return 'R$ ' + f'{v:,.2f}'.replace(',', 'X').replace('.', ',').replace('X', '.')


def aberturas(agora):
    from apps.cegs.models import CEG

    from .models import PedidoAvisoAbertura
    enviados = 0
    pedidos = (PedidoAvisoAbertura.objects
               .filter(ceg__opens_at__gt=agora, ceg__opens_at__lte=agora + timedelta(hours=1),
                       ceg__gom__is_active=True)
               .exclude(ceg__status__in=[CEG.Status.CLOSED, CEG.Status.CANCELLED])
               .select_related('ceg', 'ceg__gom', 'participant'))
    for pedido in pedidos:
        ceg = pedido.ceg
        falta = ceg.opens_at - agora
        marco = _marco(falta, MARCOS_ABERTURA)
        if not marco:
            continue
        base = f'abre:{ceg.pk}:{int(ceg.opens_at.timestamp())}:{pedido.participant_id}'
        if not _marcar(f'{base}:{marco}'):
            continue
        if marco == '5min':
            _marcar(f'{base}:1h')  # chegou tarde para o de 1 h: não manda os dois em seguida
        minutos = max(1, int((falta.total_seconds() + 59) // 60))
        quando = f'em {minutos} min' if minutos < 60 else 'em 1 hora'
        _avisar(pedido.participant, ceg.gom, f'{ceg.title} abre {quando}',
                f'Abre {_quando(ceg.opens_at)}. Monte sua lista antes para pegar rápido no segundo zero.',
                f'/ceg/{ceg.slug}/')
        enviados += 1
    return enviados


def _prazos_de_ceg(agora):
    """[(tipo, ceg, prazo)] com prazo entre agora e 5 dias, para CEGs ativas."""
    from django.db.models import Q

    from apps.cegs.models import CEG
    fim = agora + timedelta(days=5)
    cegs = (CEG.objects.filter(gom__is_active=True).exclude(status=CEG.Status.CANCELLED)
            .filter(Q(prazo_pagamento_item__range=(agora, fim)) | Q(prazo_pagamento_frete_inter__range=(agora, fim))
                    | Q(prazo_pagamento_taxa_aduaneira__range=(agora, fim))
                    | Q(caixa__prazo_frete__range=(agora, fim)) | Q(caixa__prazo_taxa__range=(agora, fim)))
            .select_related('gom', 'caixa').distinct())
    for ceg in cegs:
        caixa = ceg.caixa
        prazos = {
            'item': ceg.prazo_pagamento_item,
            'frete': (caixa.prazo_frete if caixa and caixa.prazo_frete else ceg.prazo_pagamento_frete_inter),
            'taxa': (caixa.prazo_taxa if caixa and caixa.prazo_taxa else ceg.prazo_pagamento_taxa_aduaneira),
        }
        for tipo, prazo in prazos.items():
            if prazo and agora < prazo <= fim:
                yield tipo, ceg, prazo


def _em_aberto(tipo, ceg):
    """{participant: (quantidade, valor)} do que falta pagar deste tipo nesta CEG."""
    from apps.cegs.models import ItemSlot
    vagas = ItemSlot.objects.filter(set__ceg=ceg, claimed_by__isnull=False).select_related('claimed_by')
    vagas = vagas.filter(**{'item': {'is_item_paid': False}, 'frete': {'is_frete_inter_paid': False},
                            'taxa': {'is_taxa_aduaneira_paid': False}}[tipo])
    contas = defaultdict(lambda: [0, Decimal('0')])
    for v in vagas:
        if tipo == 'item':
            valor = v.price or Decimal('0')
        elif tipo == 'frete':
            valor = v.frete_inter if v.frete_inter is not None else (ceg.frete_inter or Decimal('0'))
        else:
            valor = v.taxa_aduaneira if v.taxa_aduaneira is not None else (ceg.taxa_aduaneira or Decimal('0'))
        if valor and valor > 0:
            contas[v.claimed_by][0] += 1
            contas[v.claimed_by][1] += valor
    return contas


NOMES = {'item': 'item', 'frete': 'frete internacional', 'taxa': 'taxa'}


def pagamentos(agora):
    enviados = 0
    for tipo, ceg, prazo in _prazos_de_ceg(agora):
        marco = _marco(prazo - agora, MARCOS_PAGAMENTO)
        if not marco:
            continue
        for participant, (qtd, valor) in _em_aberto(tipo, ceg).items():
            base = f'pag:{tipo}:{ceg.pk}:{int(prazo.timestamp())}:{participant.pk}'
            if not _marcar(f'{base}:{marco}'):
                continue
            if marco == '1d':
                _marcar(f'{base}:5d')
            itens = f'{qtd} ite{"ns" if qtd != 1 else "m"}'
            _avisar(participant, ceg.gom, f'Pague até {_quando(prazo)}',
                    f"{NOMES[tipo].capitalize()} de '{ceg.title}': {_brl(valor)} ({itens}).",
                    '/me/?tab=pagar')
            enviados += 1
    return enviados


def rodar(agora=None):
    agora = agora or timezone.now()
    total = {'abertura': aberturas(agora), 'pagamento': pagamentos(agora)}
    if any(total.values()):
        logger.info('Lembretes enviados: %s', total)
    return total
