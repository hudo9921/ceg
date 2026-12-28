"""Duplicar CEG (apps/cegs/duplicar.py): cópia em Rascunho com itens, fotos e preços; sem reservas, datas nem caixa."""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.cegs.models import CEG, Caixa, CEGItemDefinition, CEGSet, ItemSlot
from apps.goms.models import Gom, GomMembership
from apps.groups.models import Era, KpopGroup
from apps.participants.models import Participant

User = get_user_model()


@override_settings(STAFF_2FA_REQUIRED=False)
class DuplicarCegTests(TestCase):
    def setUp(self):
        self.gom = Gom.objects.create(name='Loja D', slug='loja-d')
        era = Era.objects.create(group=KpopGroup.objects.create(name='Grupo D', slug='grupo-d'), name='Era D')
        self.ceg = CEG.objects.create(
            gom=self.gom, era=era, title='CEG D', status=CEG.Status.CLOSED, description='Regras da D',
            caixa=Caixa.objects.create(gom=self.gom, nome='Caixa D'), frete_inter=Decimal('7.50'), pix_key='pix@d',
            opens_at=timezone.now() - timedelta(days=3), prazo_pagamento_item=timezone.now() - timedelta(days=1))
        CEGItemDefinition.objects.create(ceg=self.ceg, name='PC A', member_name='A', default_price=Decimal('30'),
                                         image_url='https://x/a.jpg', custo_unitario=Decimal('12'), order_index=1)
        CEGItemDefinition.objects.create(ceg=self.ceg, name='Álbum', default_price=Decimal('90'), is_avulso=True,
                                         quantidade_avulsa=3, order_index=2)
        for n in (1, 2):
            CEGSet.objects.create(ceg=self.ceg, set_number=n, is_active=True).generate_slots()
        self.ceg.get_or_create_avulso_set().generate_slots()
        ItemSlot.objects.filter(set__ceg=self.ceg).update(
            claimed_by=Participant.objects.create(name='Ana', whatsapp='5511911110001'), status=ItemSlot.Status.RESERVED)
        self.dono = User.objects.create_user('dona-d', password='x')
        GomMembership.objects.create(user=self.dono, gom=self.gom, role='OWNER')

    def test_copia_em_rascunho_sem_reservas_datas_nem_caixa(self):
        self.client.force_login(self.dono)
        res = self.client.post(reverse('duplicar_ceg', args=[self.ceg.slug]))
        nova = CEG.objects.exclude(pk=self.ceg.pk).get()
        self.assertRedirects(res, reverse('ceg_detail', args=[nova.slug]), fetch_redirect_response=False)
        self.assertEqual((nova.title, nova.status, nova.gom, nova.era), ('CEG D (cópia)', CEG.Status.DRAFT, self.gom, self.ceg.era))
        self.assertEqual((nova.description, nova.frete_inter, nova.pix_key), ('Regras da D', Decimal('7.50'), 'pix@d'))
        self.assertIsNone(nova.caixa)
        self.assertIsNone(nova.opens_at)
        self.assertIsNone(nova.prazo_pagamento_item)
        pc = nova.item_definitions.get(name='PC A')
        self.assertEqual((pc.image_url, pc.custo_unitario, pc.member_name), ('https://x/a.jpg', Decimal('12'), 'A'))
        self.assertEqual(nova.sets.filter(is_avulso=False).count(), 1)
        slots = ItemSlot.objects.filter(set__ceg=nova)
        self.assertEqual(slots.count(), 1 + 3)
        self.assertFalse(slots.filter(claimed_by__isnull=False).exists())

    def test_so_quem_edita_ceg_e_so_da_propria_gom(self):
        outra = User.objects.create_user('dona-outra-d', password='x')
        GomMembership.objects.create(user=outra, gom=Gom.objects.create(name='Outra D', slug='outra-d'), role='OWNER')
        self.client.force_login(outra)
        self.assertEqual(self.client.post(reverse('duplicar_ceg', args=[self.ceg.slug])).status_code, 404)
        self.assertEqual(self.client.get(reverse('duplicar_ceg', args=[self.ceg.slug])).status_code, 405)
        self.assertEqual(CEG.objects.count(), 1)
