"""Quem tem itens prontos para empacotar (botão "Montar pacote" em Envios e atalhos da Consulta 360°).

As regras espelham `check_packaging_eligibility` de ItemSlot e ItemIndividual, mas em consulta única:
sem pacote, produto pago e, se veio numa caixa, caixa já no Brasil com frete internacional e taxa quitados.
"""
from django.db.models import Count, Q
from django.db.models.functions import Coalesce

from apps.participants.models import Participant

from .models import Caixa, ItemIndividual, ItemSlot

NO_BRASIL = [Caixa.Status.ENTREGUE, Caixa.Status.FINALIZADA]


def _caixa_ok(caixa, frete, frete_pago, taxa, taxa_paga):
    sem_divida = ((Q(**{f'{frete}__isnull': True}) | Q(**{f'{frete}__lte': 0}) | Q(**{frete_pago: True}))
                  & (Q(**{f'{taxa}__isnull': True}) | Q(**{f'{taxa}__lte': 0}) | Q(**{taxa_paga: True})))
    return Q(**{f'{caixa}__isnull': True}) | (Q(**{f'{caixa}__status__in': NO_BRASIL}) & sem_divida)


SLOT_PRONTO = (
    Q(claimed_by__isnull=False, pacote_nacional__isnull=True)
    & (Q(is_item_paid=True) | Q(status=ItemSlot.Status.PAID))
    & _caixa_ok('set__ceg__caixa', 'frete_ef', 'is_frete_inter_paid', 'taxa_ef', 'is_taxa_aduaneira_paid')
)
AVULSO_PRONTO = (
    Q(comprador__isnull=False, pacote_nacional__isnull=True, produto_pago=True)
    & _caixa_ok('caixa', 'frete_inter', 'frete_inter_pago', 'taxa_aduaneira', 'taxa_aduaneira_paga')
)


def joiners_prontos(gom):
    """Joiners deste GOM com itens prontos, mais itens primeiro: [Participant com `.prontos`]."""
    contagem = {}
    slots = _slots_prontos(gom)
    for campo, qs in (('claimed_by', slots),
                      ('comprador', ItemIndividual.objects.for_gom(gom).filter(AVULSO_PRONTO))):
        for row in qs.order_by().values(campo).annotate(n=Count('id')):
            contagem[row[campo]] = contagem.get(row[campo], 0) + row['n']
    joiners = list(Participant.objects.for_gom(gom).filter(id__in=contagem))
    for p in joiners:
        p.prontos = contagem[p.id]
    return sorted(joiners, key=lambda p: (-p.prontos, p.display_name.lower()))


def _slots_prontos(gom):
    # Frete e taxa do slot: o valor rateado pela caixa ou, sem ele, o da CEG (como ItemSlot.frete_inter).
    return ItemSlot.objects.for_gom(gom).annotate(
        frete_ef=Coalesce('frete_inter_valor', 'set__ceg__frete_inter'),
        taxa_ef=Coalesce('taxa_aduaneira_valor', 'set__ceg__taxa_aduaneira'),
    ).filter(SLOT_PRONTO)


def itens_prontos(gom, participant_ids):
    """Itens prontos de cada joiner da página: {participant_id: [{'img', 'nome', 'origem'}]}."""
    itens = {pid: [] for pid in participant_ids}
    slots = _slots_prontos(gom).filter(claimed_by__in=participant_ids).select_related(
        'item_definition', 'set__ceg').order_by('set__ceg__title', 'id')
    for s in slots:
        itens[s.claimed_by_id].append({'img': s.item_definition.image_url or s.set.ceg.banner_url or '',
                                       'nome': s.item_definition.name, 'origem': s.set.ceg.title})
    avulsos = ItemIndividual.objects.for_gom(gom).filter(AVULSO_PRONTO, comprador__in=participant_ids).order_by('id')
    for i in avulsos:
        itens[i.comprador_id].append({'img': i.image_display_url, 'nome': i.nome, 'origem': 'Pedido individual'})
    return itens
