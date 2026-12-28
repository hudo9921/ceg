"""Lembretes por push: abertura (só quem pediu, 1 h e 5 min antes) e prazo de pagamento (5 dias e 1 dia antes),
sem repetir, sem nome de outra pessoa e respeitando a preferência "lembretes"."""
from datetime import timedelta
from decimal import Decimal
from unittest import mock

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.avisos import lembretes
from apps.avisos.models import PedidoAvisoAbertura
from apps.cegs.models import CEG, CEGItemDefinition, CEGSet, ItemSlot
from apps.goms.models import Gom
from apps.groups.models import Era, KpopGroup
from apps.participants.models import Participant, ParticipantNotification


class Base(TestCase):
    def setUp(self):
        self.agora = timezone.now()
        self.gom = Gom.objects.create(name='Loja L', slug='loja-l')
        self.era = Era.objects.create(group=KpopGroup.objects.create(name='Grupo L', slug='grupo-l'), name='Era L')
        self.ana = Participant.objects.create(name='Ana', whatsapp='5511911110001')
        self.bia = Participant.objects.create(name='Bia', whatsapp='5511911110002')

    def avisos(self, p):
        return list(ParticipantNotification.objects.filter(participant=p, categoria='lembretes'))


class AberturaTests(Base):
    def setUp(self):
        super().setUp()
        self.ceg = CEG.objects.create(gom=self.gom, era=self.era, title='CEG Abre', slug='ceg-abre',
                                      status=CEG.Status.SCHEDULED, opens_at=self.agora + timedelta(minutes=50))
        PedidoAvisoAbertura.objects.create(participant=self.ana, ceg=self.ceg)

    def test_so_quem_pediu_recebe_1h_e_5min_sem_repetir(self):
        lembretes.rodar(self.agora)
        lembretes.rodar(self.agora + timedelta(minutes=1))
        self.assertEqual(len(self.avisos(self.ana)), 1)
        self.assertIn('abre em', self.avisos(self.ana)[0].title)
        self.assertEqual(self.avisos(self.ana)[0].url, '/ceg/ceg-abre/')
        self.assertEqual(self.avisos(self.bia), [])
        lembretes.rodar(self.agora + timedelta(minutes=46))
        lembretes.rodar(self.agora + timedelta(minutes=47))
        self.assertEqual(len(self.avisos(self.ana)), 2)
        self.assertIn('4 min', self.avisos(self.ana)[0].title)

    def test_chegou_tarde_manda_so_o_de_5min(self):
        lembretes.rodar(self.agora + timedelta(minutes=47))
        lembretes.rodar(self.agora + timedelta(minutes=48))
        self.assertEqual(len(self.avisos(self.ana)), 1)

    def test_horario_mudou_avisa_de_novo(self):
        lembretes.rodar(self.agora)
        CEG.objects.filter(pk=self.ceg.pk).update(opens_at=self.agora + timedelta(minutes=55))
        lembretes.rodar(self.agora + timedelta(minutes=1))
        self.assertEqual(len(self.avisos(self.ana)), 2)

    def test_botao_liga_e_desliga(self):
        s = self.client.session; s['participant_id'] = self.bia.pk; s.save()
        url = reverse('aviso_abertura', args=[self.ceg.slug])
        r = self.client.post(url)
        self.assertEqual((r.json()['ligado'], r.json()['tem_push']), (True, False))
        self.assertTrue(PedidoAvisoAbertura.objects.filter(participant=self.bia, ceg=self.ceg).exists())
        self.assertFalse(self.client.post(url).json()['ligado'])
        self.assertEqual(self.client.get(reverse('agenda_ics', args=[self.ceg.slug])).status_code, 200)

    def test_pagina_mostra_botao_para_joiner(self):
        s = self.client.session; s['participant_id'] = self.ana.pk; s.save()
        res = self.client.get(reverse('ceg_detail', args=[self.ceg.slug]))
        self.assertContains(res, 'Vou te avisar')
        self.assertContains(res, 'Pôr na agenda')


class PagamentoTests(Base):
    def setUp(self):
        super().setUp()
        self.ceg = CEG.objects.create(gom=self.gom, era=self.era, title='CEG Paga', slug='ceg-paga',
                                      status=CEG.Status.OPEN, prazo_pagamento_item=self.agora + timedelta(days=4, hours=12))
        idef = CEGItemDefinition.objects.create(ceg=self.ceg, name='PC', default_price=Decimal('30'))
        st = CEGSet.objects.create(ceg=self.ceg, set_number=1, is_active=True)
        for i, (p, pago) in enumerate([(self.ana, False), (self.ana, False), (self.bia, True)]):
            ItemSlot.objects.create(set=st, item_definition=idef, price=Decimal('30'), unit_number=i + 1,
                                    status=ItemSlot.Status.RESERVED, claimed_by=p, is_item_paid=pago)

    def test_5_dias_e_1_dia_so_para_quem_deve(self):
        lembretes.rodar(self.agora)
        lembretes.rodar(self.agora + timedelta(hours=1))
        avisos = self.avisos(self.ana)
        self.assertEqual(len(avisos), 1)
        self.assertIn('R$ 60,00 (2 itens)', avisos[0].message)
        self.assertNotIn('Bia', avisos[0].message)
        self.assertEqual(self.avisos(self.bia), [])
        lembretes.rodar(self.agora + timedelta(days=3, hours=13))
        self.assertEqual(len(self.avisos(self.ana)), 2)
        lembretes.rodar(self.agora + timedelta(days=3, hours=14))
        self.assertEqual(len(self.avisos(self.ana)), 2)

    def test_quem_desligou_lembretes_nao_recebe_push(self):
        from apps.avisos import preferencias
        preferencias.salvar(['lembretes'], participant=self.ana)
        with mock.patch('apps.avisos.push.enviar') as enviar:
            lembretes.rodar(self.agora)
        enviar.assert_not_called()
        self.assertEqual(len(self.avisos(self.ana)), 1)  # na central do site continua aparecendo

    def test_gom_arquivado_nao_lembra(self):
        Gom.objects.filter(pk=self.gom.pk).update(is_active=False)
        lembretes.rodar(self.agora)
        self.assertEqual(self.avisos(self.ana), [])
