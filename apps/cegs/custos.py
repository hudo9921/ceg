"""Custo da CEG para o GOM (Lucro por CEG e janela "Custo" da página da CEG).

Dois modos (CEG.custo_modo):
- TOTAL: o GOM informa quanto pagou por tudo (custo_valor).
- ITENS: cada item tem custo por unidade (CEGItemDefinition.custo_unitario); o custo é a soma de custo × unidades
  vendidas (pedidos não cancelados), a mesma base do "vendido".
Nos dois, o valor está na moeda da compra: × câmbio (R$ por 1 unidade; em reais é 1) + taxas extras em R$.
"""
from decimal import Decimal

from django.db.models import Count

ZERO = Decimal('0.00')


def unidades_vendidas(ceg_ids):
    """{item_definition_id: pedidos não cancelados} das CEGs pedidas."""
    from apps.participants.models import Claim
    linhas = (Claim.objects.filter(slot__set__ceg_id__in=ceg_ids).exclude(status=Claim.Status.CANCELLED).order_by()
              .values('slot__item_definition').annotate(n=Count('id')))
    return {r['slot__item_definition']: r['n'] for r in linhas}


def _cambio(ceg):
    return Decimal('1') if ceg.custo_moeda == 'BRL' else ceg.custo_cambio


def custo_na_moeda(ceg, itens, vendidas):
    """Custo antes do câmbio, ou None se não foi informado. `itens`: as definições de item desta CEG."""
    if ceg.custo_modo == 'ITENS':
        com_custo = [i for i in itens if i.custo_unitario is not None]
        if not com_custo:
            return None
        return sum((i.custo_unitario * vendidas.get(i.id, 0) for i in com_custo), ZERO)
    return ceg.custo_valor


def custo_brl(ceg, itens, vendidas):
    """Custo em reais (moeda × câmbio + taxas), ou None se falta o valor ou o câmbio."""
    valor, cambio = custo_na_moeda(ceg, itens, vendidas), _cambio(ceg)
    if valor is None or cambio is None:
        return None
    return (valor * cambio + (ceg.custo_taxas_brl or ZERO)).quantize(Decimal('0.01'))


def custos_brl(cegs):
    """{ceg_id: custo em R$ ou None} para várias CEGs, com 2 consultas."""
    from .models import CEGItemDefinition
    ids = [c.id for c in cegs]
    por_ceg = {}
    for item in CEGItemDefinition.objects.filter(ceg_id__in=ids).only('id', 'ceg_id', 'custo_unitario'):
        por_ceg.setdefault(item.ceg_id, []).append(item)
    vendidas = unidades_vendidas(ids) if any(c.custo_modo == 'ITENS' for c in cegs) else {}
    return {c.id: custo_brl(c, por_ceg.get(c.id, []), vendidas) for c in cegs}
