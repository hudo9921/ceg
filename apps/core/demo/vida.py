"""
Acontecimentos recentes da demonstração (docs/DEMO.md §2): Pix na fila "Recebi", conversas, repasse e avisos.
Usa os mesmos serviços do site, então os contadores do menu, os avisos e o "Agora há pouco" saem como no uso real.
"""
from datetime import timedelta

from apps.cegs.models import AuditLog, ItemSlot
from apps.conversas import services as conversas
from apps.conversas.models import Conversa, Mensagem
from apps.pagamentos import services as pagamentos
from apps.pagamentos.models import Cobranca
from apps.repasses import services as repasses

from .construir import agora, dias


def _cobrar(p, gom, ceg_id):
    chave = f'item:ceg:{ceg_id}'
    grupos = [g['key'] for g in pagamentos.open_groups(p, gom) if g['key'] == chave]
    return pagamentos.create_cobrancas(p, gom, grupos) if grupos else []


def montar(gom, equipe, joiners, ctx, avisar):
    dona = equipe['fake.gom']
    marina = ctx['marina']
    # Os avisos gerados pelo histórico (claims antigos) ficam como lidos e de ontem; só os daqui para baixo são novidade.
    from django.utils import timezone
    from apps.cegs.models import GOMNotification
    GOMNotification.objects.filter(gom=gom).update(is_read=True, read_at=timezone.now(), created_at=dias(1))
    devedores = list(ItemSlot.objects.filter(set__ceg=ctx['c3'], is_item_paid=False)
                     .exclude(claimed_by=marina).values_list('claimed_by', flat=True).distinct())
    pessoas = {p.id: p for p in joiners}

    # Dois Pix avisados esperando o "Recebi" e um que o GOM não encontrou.
    for i, pid in enumerate(devedores[:3]):
        try:
            cobs = _cobrar(pessoas[pid], gom, ctx['c3'].id)
        except pagamentos.CobrancaError as exc:
            avisar(f'cobrança não criada: {exc}')
            continue
        for cob in cobs:
            if i < 2:
                pagamentos.informar(cob)
                Cobranca.objects.filter(pk=cob.pk).update(criada_em=dias(0, minutos=50 - i * 15),
                                                          informada_em=dias(0, minutos=35 - i * 15))
            else:
                pagamentos.recusar(cob, dona, 'Não achei o Pix no extrato. Confere o valor?')

    # Conversas.
    pacote = marina.pacotes_nacionais.filter(gom=gom).first()
    if pacote:
        c = conversas.abrir(marina, gom, Conversa.Tipo.PACOTE, pacote)
        conversas.enviar(c, 'joiner', 'Oi! Meu pacote já foi postado? Queria acompanhar.')
        conversas.enviar(c, 'gom', 'Oi, Marina! Postei ontem, o rastreio já está em Envios.', user=dona)
        conversas.enviar(c, 'joiner', 'Achei! Obrigada <3')
    geral = conversas.abrir(joiners[6], gom, Conversa.Tipo.GERAL)
    conversas.enviar(geral, 'joiner', 'Oi! Vai ter CEG do álbum novo do Taemin? Quero entrar.')
    vit = conversas.abrir(joiners[3], gom, Conversa.Tipo.GERAL)
    conversas.enviar(vit, 'joiner', 'Reservei o PC do Key na Vitrine. Posso retirar no sábado?')
    for i, m in enumerate(Mensagem.objects.filter(conversa__gom=gom).order_by('id')):
        Mensagem.objects.filter(pk=m.pk).update(criada_em=dias(0, minutos=90 - i * 9))

    # Repasse esperando o GOM aprovar.
    try:
        slot = (ItemSlot.objects.filter(set__ceg=ctx['c2'], is_item_paid=False, claimed_by__isnull=False)
                .exclude(claimed_by=marina).first())
        destino = next(p for p in joiners[12:] if slot is None or p.id != slot.claimed_by_id)
        if slot:
            rep = repasses.criar(slot.claimed_by, slot, whatsapp=destino.whatsapp, recado='Não vou conseguir pagar, passo para você!')
            repasses.responder(rep, destino, aceitar=True)
    except repasses.RepasseError as exc:
        avisar(f'repasse não criado: {exc}')

    # Pedido de envio recente e um claim de agora há pouco no "Agora há pouco".
    AuditLog.objects.filter(gom=gom, event_type=AuditLog.EventType.PAYMENT_ITEM, created_at__gt=agora() - timedelta(minutes=5)) \
        .update(created_at=dias(0, minutos=20))
