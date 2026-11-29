"""
Relatórios → Lucro por CEG: vendido e recebido (itens) contra o custo que o GOM pagou pelos itens.
Frete internacional e taxa ficam de fora: são repassados ao joiner pela caixa.

Filtros (GET, também no CSV): grupo, período da criação da CEG (atalhos ou de/até), situação, com/sem custo, busca e
ordem. Os totais e o resumo por grupo seguem os filtros. Custo: apps/cegs/custos.py (total ou por item).
"""
import csv
from datetime import date, timedelta
from decimal import Decimal

from django import forms
from django.contrib import messages
from django.db.models import Count, Q, Sum
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods

from apps.cegs.custos import custos_brl
from apps.cegs.models import CEG
from apps.core.permissions import staff_required
from apps.groups.models import KpopGroup
from apps.participants.models import Claim

ZERO = Decimal('0.00')

PERIODOS = [('30d', 'Últimos 30 dias'), ('90d', 'Últimos 90 dias'), ('ano', 'Este ano'), ('tudo', 'Tudo')]
SITUACOES = [('andamento', 'Em andamento'), ('encerradas', 'Encerradas'), ('canceladas', 'Canceladas')]
SITUACAO_STATUS = {
    'andamento': [CEG.Status.DRAFT, CEG.Status.POLLING, CEG.Status.SCHEDULED, CEG.Status.OPEN],
    'encerradas': [CEG.Status.CLOSED, CEG.Status.COMPLETED],
    'canceladas': [CEG.Status.CANCELLED],
}
ORDENS = [('recentes', 'Mais recentes'), ('lucro', 'Maior lucro'), ('prejuizo', 'Menor lucro'),
          ('margem', 'Maior margem'), ('vendido', 'Mais vendido')]


class CustoForm(forms.ModelForm):
    class Meta:
        model = CEG
        fields = ['custo_moeda', 'custo_valor', 'custo_cambio', 'custo_taxas_brl', 'custo_obs']

    def clean(self):
        data = super().clean()
        if data.get('custo_valor') is not None and data.get('custo_moeda') != 'BRL' and not data.get('custo_cambio'):
            self.add_error('custo_cambio', 'Informe o câmbio para converter para reais.')
        return data


def _data(texto):
    try:
        return date.fromisoformat(texto) if texto else None
    except ValueError:
        return None


def ler_filtros(GET):
    f = {k: GET.get(k, '').strip() for k in ('grupo', 'periodo', 'de', 'ate', 'situacao', 'custo', 'q', 'ordem')}
    f['de_d'], f['ate_d'] = _data(f['de']), _data(f['ate'])
    if f['de_d'] or f['ate_d']:
        f['periodo'] = 'datas'
    elif f['periodo'] not in dict(PERIODOS):
        f['periodo'] = 'tudo'
    if f['ordem'] not in dict(ORDENS):
        f['ordem'] = 'recentes'
    f['ativos'] = any(f[k] for k in ('grupo', 'situacao', 'custo', 'q')) or f['periodo'] != 'tudo'
    return f


def _cegs(gom, f):
    qs = CEG.objects.for_gom(gom).select_related('era__group')
    if f['grupo'].isdigit():
        qs = qs.filter(era__group_id=int(f['grupo']))
    hoje = timezone.localdate()
    inicio = {'30d': hoje - timedelta(days=30), '90d': hoje - timedelta(days=90), 'ano': hoje.replace(month=1, day=1)}
    if f['periodo'] in inicio:
        qs = qs.filter(created_at__date__gte=inicio[f['periodo']])
    if f['de_d']:
        qs = qs.filter(created_at__date__gte=f['de_d'])
    if f['ate_d']:
        qs = qs.filter(created_at__date__lte=f['ate_d'])
    if f['situacao'] in SITUACAO_STATUS:
        qs = qs.filter(status__in=SITUACAO_STATUS[f['situacao']])
    if f['q']:
        qs = qs.filter(Q(title__icontains=f['q']) | Q(era__name__icontains=f['q']) | Q(era__group__name__icontains=f['q']))
    return list(qs.order_by('-created_at'))


def _rows(gom, f):
    cegs = _cegs(gom, f)
    claims = (Claim.objects.for_gom(gom).filter(slot__set__ceg__in=[c.id for c in cegs])
              .exclude(status=Claim.Status.CANCELLED).order_by()
              .values('slot__set__ceg').annotate(
                  vendido=Sum('total_price'), itens=Count('id'),
                  recebido=Sum('total_price', filter=Q(status=Claim.Status.PAID))))
    by_ceg = {c['slot__set__ceg']: c for c in claims}
    custos = custos_brl(cegs)
    rows = []
    for ceg in cegs:
        agg = by_ceg.get(ceg.id, {})
        vendido, recebido = agg.get('vendido') or ZERO, agg.get('recebido') or ZERO
        custo = custos[ceg.id]
        lucro = vendido - custo if custo is not None else None
        rows.append({'ceg': ceg, 'itens': agg.get('itens', 0), 'vendido': vendido, 'recebido': recebido,
                     'custo': custo, 'lucro': lucro,
                     'margem': round(lucro / vendido * 100) if lucro is not None and vendido else None})
    if f['custo'] == 'com':
        rows = [r for r in rows if r['custo'] is not None]
    elif f['custo'] == 'sem':
        rows = [r for r in rows if r['custo'] is None]
    chave = {'lucro': lambda r: -(r['lucro'] if r['lucro'] is not None else Decimal('-1e18')),
             'prejuizo': lambda r: r['lucro'] if r['lucro'] is not None else Decimal('1e18'),
             'margem': lambda r: -(r['margem'] if r['margem'] is not None else -10**9),
             'vendido': lambda r: -r['vendido']}.get(f['ordem'])
    if chave:
        rows.sort(key=chave)
    return rows


def _totais(rows):
    tot = {'vendido': ZERO, 'recebido': ZERO, 'custo': ZERO, 'lucro': ZERO, 'ceg_count': len(rows)}
    vendido_com_custo = ZERO
    for r in rows:
        tot['vendido'] += r['vendido']
        tot['recebido'] += r['recebido']
        if r['custo'] is not None:
            tot['custo'] += r['custo']
            tot['lucro'] += r['lucro']
            vendido_com_custo += r['vendido']
    tot['sem_custo'] = sum(1 for r in rows if r['custo'] is None and r['vendido'])
    tot['margem'] = round(tot['lucro'] / vendido_com_custo * 100) if vendido_com_custo else None
    return tot


def _por_grupo(rows):
    """Vendido e lucro (só CEGs com custo) por grupo, maior vendido primeiro; `barra` = % do maior vendido."""
    grupos = {}
    for r in rows:
        g = r['ceg'].era.group
        d = grupos.setdefault(g.id, {'id': g.id, 'nome': g.name, 'vendido': ZERO, 'lucro': ZERO, 'cegs': 0, 'com_custo': 0})
        d['vendido'] += r['vendido']
        d['cegs'] += 1
        if r['lucro'] is not None:
            d['lucro'] += r['lucro']
            d['com_custo'] += 1
    lista = sorted(grupos.values(), key=lambda d: -d['vendido'])
    maior = max((d['vendido'] for d in lista), default=ZERO)
    for d in lista:
        d['barra'] = round(d['vendido'] / maior * 100) if maior else 0
    return lista


def _csv(rows):
    res = HttpResponse(content_type='text/csv; charset=utf-8')
    res['Content-Disposition'] = f'attachment; filename="lucro-por-ceg-{timezone.localdate():%Y-%m-%d}.csv"'
    res.write('﻿')
    w = csv.writer(res, delimiter=';')
    w.writerow(['CEG', 'Grupo', 'Criada em', 'Situação', 'Itens vendidos', 'Vendido (R$)', 'Recebido (R$)',
                'Custo (R$)', 'Lucro (R$)', 'Margem (%)', 'Custo informado por', 'Anotação'])

    def br(v):
        return '' if v is None else f'{v:.2f}'.replace('.', ',')
    for r in rows:
        c = r['ceg']
        w.writerow([c.title, c.era.group.name, timezone.localtime(c.created_at).strftime('%d/%m/%Y'), c.get_status_display(),
                    r['itens'], br(r['vendido']), br(r['recebido']), br(r['custo']), br(r['lucro']),
                    '' if r['margem'] is None else r['margem'],
                    '' if r['custo'] is None else c.get_custo_modo_display(), c.custo_obs])
    return res


@staff_required('analytics.ver')
@require_http_methods(['GET', 'POST'])
def lucro_cegs(request):
    gom = request.active_gom
    if request.method == 'POST':
        ceg = get_object_or_404(CEG.objects.for_gom(gom), pk=request.POST.get('ceg_id'))
        form = CustoForm(request.POST, instance=ceg)
        if form.is_valid():
            form.instance.custo_modo = 'TOTAL'
            form.save()
            messages.success(request, f'Custo de "{ceg.title}" salvo.')
        else:
            erros = '; '.join(' '.join(v) for v in form.errors.values())
            messages.error(request, f'Não salvou o custo: {erros}')
        return redirect(f"{request.get_full_path()}#ceg-{ceg.id}")

    f = ler_filtros(request.GET)
    rows = _rows(gom, f)
    if request.GET.get('formato') == 'csv':
        return _csv(rows)
    grupos = KpopGroup.objects.filter(eras__cegs__gom=gom).distinct().order_by('name')
    return render(request, 'analytics/lucro.html', {
        'rows': rows, 'tot': _totais(rows), 'por_grupo': _por_grupo(rows), 'moedas': CEG.CUSTO_MOEDAS,
        'f': f, 'grupos': grupos, 'periodos': PERIODOS, 'situacoes': SITUACOES, 'ordens': ORDENS,
        'query': request.GET.urlencode(),
    })
