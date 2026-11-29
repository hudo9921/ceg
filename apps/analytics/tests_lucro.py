"""Lucro por CEG: custo em moeda estrangeira × câmbio + taxas contra o vendido dos itens."""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.cegs.models import CEG, CEGItemDefinition, CEGSet, ItemSlot
from apps.goms.models import Gom, GomMembership
from apps.goms.services import set_permissions
from apps.groups.models import Era, KpopGroup
from apps.participants.models import Claim, Participant

User = get_user_model()


class LucroTests(TestCase):
    def setUp(self):
        self.gom = Gom.objects.create(name='Loja L', slug='loja-l')
        self.owner = User.objects.create_user('dono-l', password='x')
        GomMembership.objects.create(user=self.owner, gom=self.gom, role='OWNER')
        self.client.force_login(self.owner)
        era = Era.objects.create(group=KpopGroup.objects.create(name='aespa', slug='aespa-l'), name='Rich', slug='rich-l')
        self.ceg = CEG.objects.create(era=era, gom=self.gom, title='CEG L', slug='ceg-l', status=CEG.Status.OPEN)
        idef = CEGItemDefinition.objects.create(ceg=self.ceg, name='PC', default_price=40)
        cset = CEGSet.objects.create(ceg=self.ceg, set_number=1)
        joiner = Participant.objects.create(whatsapp='5511911110000', name='J')
        for i, status in enumerate(('PAID', 'PENDING', 'CANCELLED')):
            slot = ItemSlot.objects.create(set=cset, item_definition=idef, unit_number=i + 1, price=Decimal('40'), claimed_by=joiner,
                                           status=ItemSlot.Status.RESERVED)
            Claim.objects.create(slot=slot, participant=joiner, status=status, total_price=Decimal('40'))

    def test_custo_in_won_converts_and_profit(self):
        self.client.post(reverse('lucro_cegs'), {'ceg_id': self.ceg.id, 'custo_moeda': 'KRW', 'custo_valor': '10000',
                                                 'custo_cambio': '0.004', 'custo_taxas_brl': '5', 'custo_obs': ''})
        self.ceg.refresh_from_db()
        self.assertEqual(self.ceg.custo_brl, Decimal('45.00'))
        row = self.client.get(reverse('lucro_cegs')).context['rows'][0]
        self.assertEqual((row['vendido'], row['recebido'], row['lucro'], row['margem']),
                         (Decimal('80'), Decimal('40'), Decimal('35.00'), 44))

    def test_foreign_currency_needs_rate(self):
        self.client.post(reverse('lucro_cegs'), {'ceg_id': self.ceg.id, 'custo_moeda': 'JPY', 'custo_valor': '5000'})
        self.ceg.refresh_from_db()
        self.assertIsNone(self.ceg.custo_valor)

    def test_other_gom_ceg_cannot_be_edited(self):
        other = CEG.objects.create(era=self.ceg.era, gom=Gom.objects.create(name='X', slug='x-l'), title='Alheia', slug='alheia-l')
        res = self.client.post(reverse('lucro_cegs'), {'ceg_id': other.id, 'custo_moeda': 'BRL', 'custo_valor': '1'})
        self.assertEqual(res.status_code, 404)

    def test_needs_reports_permission(self):
        admin = User.objects.create_user('adm-l', password='x')
        set_permissions(GomMembership.objects.create(user=admin, gom=self.gom, role='ADMIN'), ['ceg.editar'], self.owner)
        self.client.force_login(admin)
        self.assertEqual(self.client.get(reverse('lucro_cegs')).status_code, 403)


class CustoPorItemTests(LucroTests):
    """Janela "Custo" da página da CEG (apps/cegs/custo_views.py): total ou por item, mesma conta no relatório."""

    def _salvar(self, **dados):
        return self.client.post(reverse('salvar_custo_ceg', args=[self.ceg.slug]), dados)

    def test_por_item_multiplica_pelas_unidades_vendidas(self):
        idef = self.ceg.item_definitions.get()
        # 2 pedidos não cancelados × ₩ 3.000 × 0,004 + R$ 1 = R$ 25. "3.000" em won é três mil.
        self._salvar(custo_modo='ITENS', custo_moeda='KRW', custo_cambio='0,004', custo_taxas_brl='1',
                     **{f'item_{idef.id}': '3.000'})
        self.ceg.refresh_from_db()
        idef.refresh_from_db()
        self.assertEqual((self.ceg.custo_modo, idef.custo_unitario, self.ceg.custo_brl), ('ITENS', Decimal('3000'), Decimal('25.00')))
        row = self.client.get(reverse('lucro_cegs')).context['rows'][0]
        self.assertEqual((row['custo'], row['lucro']), (Decimal('25.00'), Decimal('55.00')))

    def test_total_em_won_com_ponto_de_milhar_e_modo_guardado(self):
        self._salvar(custo_modo='TOTAL', custo_moeda='KRW', custo_valor='10.000', custo_cambio='0.004')
        self.ceg.refresh_from_db()
        self.assertEqual((self.ceg.custo_valor, self.ceg.custo_brl), (Decimal('10000'), Decimal('40.00')))

    def test_trocar_de_modo_nao_apaga_o_outro(self):
        idef = self.ceg.item_definitions.get()
        self._salvar(custo_modo='ITENS', custo_moeda='BRL', custo_valor='99', **{f'item_{idef.id}': '10'})
        self.assertEqual(CEG.objects.get(pk=self.ceg.pk).custo_brl, Decimal('20.00'))
        self._salvar(custo_modo='TOTAL', custo_moeda='BRL', custo_valor='99', **{f'item_{idef.id}': '10'})
        self.assertEqual(CEG.objects.get(pk=self.ceg.pk).custo_brl, Decimal('99.00'))

    def test_reabrir_e_salvar_sem_mexer_nao_muda_o_custo(self):
        # Regressão: o formulário recebia "3000.00" e, em won (ponto = milhar), relia como 300 mil.
        idef = self.ceg.item_definitions.get()
        url = reverse('ceg_detail', args=[self.ceg.slug])
        for moeda, cambio in (('KRW', '0,004'), ('USD', '5,4321')):
            self._salvar(custo_modo='ITENS', custo_moeda=moeda, custo_cambio=cambio, custo_taxas_brl='1,50',
                         **{f'item_{idef.id}': '3.000' if moeda == 'KRW' else '2,75'})
            antes = CEG.objects.get(pk=self.ceg.pk).custo_brl
            ctx = self.client.get(url).context['custo_ctx']
            self._salvar(custo_modo=ctx['modo'], custo_moeda=ctx['moeda'], custo_cambio=ctx['cambio'], custo_taxas_brl=ctx['taxas'],
                         custo_valor=ctx['valor'], **{f"item_{it['id']}": it['custo'] for it in ctx['itens']})
            self.assertEqual(CEG.objects.get(pk=self.ceg.pk).custo_brl, antes, moeda)

    def test_moeda_estrangeira_sem_cambio_nao_salva(self):
        idef = self.ceg.item_definitions.get()
        self._salvar(custo_modo='ITENS', custo_moeda='JPY', **{f'item_{idef.id}': '500'})
        idef.refresh_from_db()
        self.assertIsNone(idef.custo_unitario)

    def test_pagina_da_ceg_mostra_custo_so_para_quem_ve_relatorios(self):
        url = reverse('ceg_detail', args=[self.ceg.slug])
        ctx = self.client.get(url).context['custo_ctx']
        self.assertEqual((Decimal(ctx['vendido']), ctx['itens'][0]['vendidas']), (Decimal('80'), 2))
        admin = User.objects.create_user('adm-c', password='x')
        set_permissions(GomMembership.objects.create(user=admin, gom=self.gom, role='ADMIN'), ['ceg.editar'], self.owner)
        self.client.force_login(admin)
        self.assertIsNone(self.client.get(url).context['custo_ctx'])
        self.assertEqual(self._salvar(custo_modo='TOTAL', custo_moeda='BRL', custo_valor='1').status_code, 403)

    def test_outro_gom_nao_salva(self):
        other = CEG.objects.create(era=self.ceg.era, gom=Gom.objects.create(name='Y', slug='y-l'), title='Alheia', slug='alheia-c')
        res = self.client.post(reverse('salvar_custo_ceg', args=[other.slug]), {'custo_modo': 'TOTAL', 'custo_valor': '1'})
        self.assertEqual(res.status_code, 404)


class LucroFiltrosTests(LucroTests):
    def setUp(self):
        super().setUp()
        from datetime import timedelta
        from django.utils import timezone
        era2 = Era.objects.create(group=KpopGroup.objects.create(name='IVE', slug='ive-l'), name='Wave', slug='wave-l')
        self.velha = CEG.objects.create(era=era2, gom=self.gom, title='CEG Velha', slug='ceg-velha', status=CEG.Status.CLOSED,
                                        custo_valor=Decimal('10'))
        CEG.objects.filter(pk=self.velha.pk).update(created_at=timezone.now() - timedelta(days=200))

    def _ids(self, query=''):
        return [r['ceg'].id for r in self.client.get(reverse('lucro_cegs') + query).context['rows']]

    def test_filtros(self):
        self.assertEqual(self._ids(), [self.ceg.id, self.velha.id])
        self.assertEqual(self._ids(f'?grupo={self.velha.era.group_id}'), [self.velha.id])
        self.assertEqual(self._ids('?periodo=90d'), [self.ceg.id])
        self.assertEqual(self._ids('?situacao=encerradas'), [self.velha.id])
        self.assertEqual(self._ids('?custo=sem'), [self.ceg.id])
        self.assertEqual(self._ids('?q=velha'), [self.velha.id])
        self.assertEqual(self._ids('?periodo=90d&periodo=tudo'), [self.ceg.id, self.velha.id])

    def test_datas_ordem_e_totais_seguem_filtro(self):
        from django.utils import timezone
        hoje = timezone.localdate().isoformat()
        self.assertEqual(self._ids(f'?de={hoje}'), [self.ceg.id])
        self.assertEqual(self._ids('?ordem=vendido'), [self.ceg.id, self.velha.id])
        tot = self.client.get(reverse('lucro_cegs') + '?situacao=encerradas').context['tot']
        self.assertEqual((tot['vendido'], tot['custo'], tot['ceg_count']), (Decimal('0'), Decimal('10.00'), 1))

    def test_csv_com_filtro(self):
        res = self.client.get(reverse('lucro_cegs') + '?situacao=andamento&formato=csv')
        linhas = res.content.decode('utf-8-sig').strip().splitlines()
        self.assertEqual(len(linhas), 2)
        self.assertIn('CEG L;aespa', linhas[1])
        self.assertIn('80,00', linhas[1])

    def test_post_no_relatorio_volta_para_os_filtros_e_vira_total(self):
        self.ceg.custo_modo = 'ITENS'
        self.ceg.save()
        res = self.client.post(reverse('lucro_cegs') + '?grupo=1', {'ceg_id': self.ceg.id, 'custo_moeda': 'BRL', 'custo_valor': '5'})
        self.assertIn('?grupo=1', res.url)
        self.ceg.refresh_from_db()
        self.assertEqual((self.ceg.custo_modo, self.ceg.custo_brl), ('TOTAL', Decimal('5.00')))
