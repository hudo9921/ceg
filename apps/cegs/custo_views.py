"""Janela "Custo" da página da CEG: o GOM informa o que pagou (total ou por item) e vê o lucro na hora.

Mesma permissão do relatório Lucro por CEG (analytics.ver): custo e margem são dados do dono.
"""
from django.contrib import messages
from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views import View

from apps.core.permissions import StaffRequiredMixin

from .custos import unidades_vendidas
from .envios_views import parse_decimal
from .models import CEG, CEGItemDefinition


SEM_CENTAVOS = ('KRW', 'JPY')


def no_formulario(valor, moeda):
    """Valor como o GOM digita e como o formulário relê: won/iene sem centavos ("3000"), o resto com vírgula ("6,50").

    Mandar "3000.00" em won faria a releitura achar 300 mil (ponto = milhar nessas moedas).
    """
    if valor is None:
        return ''
    if moeda in SEM_CENTAVOS:
        return str(int(valor))
    return f'{valor:.2f}'.replace('.', ',')


def contexto_custo(ceg):
    """Dados da janela: itens com unidades vendidas e o vendido da CEG (pedidos não cancelados)."""
    from apps.participants.models import Claim
    m = ceg.custo_moeda
    vendidas = unidades_vendidas([ceg.id])
    itens = [{'id': i.id, 'nome': i.name, 'integrante': i.member_name, 'vendidas': vendidas.get(i.id, 0),
              'custo': no_formulario(i.custo_unitario, m)}
             for i in CEGItemDefinition.objects.filter(ceg=ceg).order_by('order_index', 'id')]
    agg = Claim.objects.filter(slot__set__ceg=ceg).exclude(status=Claim.Status.CANCELLED).aggregate(
        vendido=Sum('total_price'), recebido=Sum('total_price', filter=Q(status=Claim.Status.PAID)), n=Count('id'))
    cambio = ceg.custo_cambio
    return {
        'itens': itens,
        'vendido': str(agg['vendido'] or 0),
        'modo': ceg.custo_modo,
        'moeda': m,
        'valor': no_formulario(ceg.custo_valor, m),
        'cambio': '' if cambio is None else format(cambio.normalize(), 'f').replace('.', ','),
        'taxas': no_formulario(ceg.custo_taxas_brl, 'BRL'),
        'obs': ceg.custo_obs,
        'moedas': CEG.CUSTO_MOEDAS,
    }


def valor_na_moeda(texto, moeda):
    """Won e iene não têm centavos: "186.000" e "186,000" são 186 mil. Nas outras, como parse_decimal."""
    if texto and moeda in SEM_CENTAVOS:
        texto = str(texto).replace('.', '').replace(',', '')
    return parse_decimal(texto)


class SalvarCustoCEGView(StaffRequiredMixin, View):
    gom_permission = 'analytics.ver'

    def post(self, request, slug):
        ceg = get_object_or_404(CEG.objects.for_gom(request.active_gom), slug=slug)
        P = request.POST
        modo = P.get('custo_modo') if P.get('custo_modo') in dict(CEG.CUSTO_MODOS) else 'TOTAL'
        moeda = P.get('custo_moeda') if P.get('custo_moeda') in dict(CEG.CUSTO_MOEDAS) else 'BRL'
        cambio = parse_decimal(P.get('custo_cambio'))
        itens = list(CEGItemDefinition.objects.filter(ceg=ceg))
        custos_itens = {i.id: valor_na_moeda(P.get(f'item_{i.id}'), moeda) for i in itens}
        valor = valor_na_moeda(P.get('custo_valor'), moeda)

        tem_valor = any(v is not None for v in custos_itens.values()) if modo == 'ITENS' else valor is not None
        if tem_valor and moeda != 'BRL' and not cambio:
            messages.error(request, 'Não salvou o custo: informe o câmbio para converter para reais.')
            return redirect(reverse('ceg_detail', args=[ceg.slug]) + '?custo=1')

        ceg.custo_modo, ceg.custo_moeda = modo, moeda
        ceg.custo_cambio = None if moeda == 'BRL' else cambio
        ceg.custo_taxas_brl = parse_decimal(P.get('custo_taxas_brl'))
        ceg.custo_obs = P.get('custo_obs', '').strip()[:200]
        ceg.custo_valor = valor
        ceg.save(update_fields=['custo_modo', 'custo_moeda', 'custo_cambio', 'custo_taxas_brl', 'custo_obs',
                                'custo_valor', 'updated_at'])
        mudaram = [i for i in itens if i.custo_unitario != custos_itens[i.id]]
        for i in mudaram:
            i.custo_unitario = custos_itens[i.id]
        CEGItemDefinition.objects.bulk_update(mudaram, ['custo_unitario'])

        custo = ceg.custo_brl
        messages.success(request, f'Custo salvo: R$ {no_formulario(custo, "BRL")}.' if custo is not None else 'Custo salvo.')
        return redirect('ceg_detail', slug=ceg.slug)

