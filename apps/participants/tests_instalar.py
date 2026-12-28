"""Cartão "Instale o app": só depois da 1ª reserva; o botão do topo de Minha conta aparece sempre (o JS esconde
quando o aparelho não permite ou o app já está instalado)."""
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.cegs.models import CEG, CEGItemDefinition, CEGSet, ItemSlot
from apps.groups.models import Era, KpopGroup
from apps.participants.models import Claim, Participant


class InstalarAppTests(TestCase):
    def setUp(self):
        self.p = Participant.objects.create(name='Ana', whatsapp='5511922220001')
        s = self.client.session; s['participant_id'] = self.p.pk; s.save()

    def test_sem_reserva_so_o_botao(self):
        res = self.client.get(reverse('my_claims'))
        self.assertContains(res, 'Instalar app')
        self.assertNotContains(res, 'Instale o app no celular')

    def test_depois_da_primeira_reserva_mostra_o_cartao(self):
        era = Era.objects.create(group=KpopGroup.objects.create(name='G'), name='E')
        ceg = CEG.objects.create(era=era, title='C', status=CEG.Status.OPEN)
        idef = CEGItemDefinition.objects.create(ceg=ceg, name='PC', default_price=Decimal('10'))
        slot = ItemSlot.objects.create(set=CEGSet.objects.create(ceg=ceg, set_number=1), item_definition=idef,
                                       price=Decimal('10'), status=ItemSlot.Status.RESERVED, claimed_by=self.p)
        Claim.objects.create(slot=slot, participant=self.p, total_price=Decimal('10'))
        self.assertContains(self.client.get(reverse('my_claims')), 'Instale o app no celular')
