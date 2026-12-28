"""Cartão "Você deve" da home: o mesmo total e as mesmas contagens da aba Pagar do /me/."""
from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone

from apps.cegs.models import CEG, Caixa, CEGItemDefinition, CEGSet, ItemIndividual, ItemSlot, PacoteNacional
from apps.goms.models import Gom
from apps.groups.models import Era, KpopGroup
from apps.participants.charges import resumo_em_aberto
from apps.participants.models import Claim, Participant


class ResumoPagarTests(TestCase):
    def setUp(self):
        self.ana = Participant.objects.create(name='Ana', whatsapp='5511911110001', email='ana@x.com')
        self.gom = Gom.objects.create(name='Loja R', slug='loja-r')
        era = Era.objects.create(group=KpopGroup.objects.create(name='Grupo R', slug='grupo-r'), name='Era R')
        caixa = Caixa.objects.create(gom=self.gom, nome='Caixa R')
        ceg = CEG.objects.create(gom=self.gom, era=era, title='CEG R', status=CEG.Status.CLOSED, caixa=caixa,
                                 prazo_pagamento_item=timezone.now() - timedelta(hours=2))
        idef = CEGItemDefinition.objects.create(ceg=ceg, name='PC', default_price=Decimal('30'))
        st = CEGSet.objects.create(ceg=ceg, set_number=1, is_active=True)
        for i, (status, frete, frete_pago) in enumerate([(Claim.Status.PENDING, Decimal('5'), False),
                                                         (Claim.Status.PAID, Decimal('5'), True),
                                                         (Claim.Status.PAID, Decimal('4'), False)]):
            slot = ItemSlot.objects.create(set=st, item_definition=idef, price=Decimal('30'), unit_number=i + 1,
                                           status=ItemSlot.Status.RESERVED, claimed_by=self.ana, frete_inter_valor=frete,
                                           is_frete_inter_paid=frete_pago)
            Claim.objects.create(slot=slot, participant=self.ana, status=status, total_price=Decimal('30'))
        ItemIndividual.objects.create(gom=self.gom, caixa=caixa, nome='Álbum', comprador=self.ana, preco_produto=Decimal('80'), produto_pago=False)
        PacoteNacional.objects.create(gom=self.gom, identificador='PAC-R', participant=self.ana,
                                      valor_frete_nacional=Decimal('22'))

    def test_bate_com_a_aba_pagar(self):
        s = self.client.session; s['participant_id'] = self.ana.pk; s.save()
        pagar = self.client.get('/me/').context['charges']
        resumo = resumo_em_aberto(self.ana)
        for chave in ('total', 'count', 'overdue_count', 'urgent_count'):
            self.assertEqual(resumo[chave], pagar[chave], chave)
        self.assertEqual(resumo['total'], Decimal('30') + Decimal('9') + Decimal('80') + Decimal('22'))
        self.assertEqual(resumo['overdue_count'], 1)

    def test_home_mostra_o_cartao_e_some_quando_paga(self):
        s = self.client.session; s['participant_id'] = self.ana.pk; s.save()
        self.assertContains(self.client.get('/'), 'Você deve')
        Claim.objects.update(status=Claim.Status.PAID)
        ItemSlot.objects.update(is_frete_inter_paid=True)
        ItemIndividual.objects.update(produto_pago=True)
        PacoteNacional.objects.update(is_frete_pago=True)
        self.assertNotContains(self.client.get('/'), 'Você deve')

    def test_visitante_nao_ve(self):
        self.assertNotContains(self.client.get('/'), 'Você deve')
