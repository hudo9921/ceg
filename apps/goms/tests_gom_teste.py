"""Comando gom_teste: cria a GOM de teste com as 5 CEGs, dá itens aos testadores e reabre a CEG do claim."""
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase

from apps.cegs.models import CEG, ItemSlot, ItemVitrine
from apps.goms.models import Gom
from apps.groups.models import Era, GroupMember, KpopGroup
from apps.participants.models import Claim, Participant


class GomTesteTests(TestCase):
    def setUp(self):
        get_user_model().objects.create_user('hudo-t', password='x')
        g = KpopGroup.objects.create(name='Grupo N', slug='grupo-n', popularity_rank=1)
        Era.objects.create(group=g, name='Era N', slug='era-n')
        for i, nome in enumerate(['Haewon', 'Lily', 'Sullyoon', 'Bae', 'Jinni']):
            GroupMember.objects.create(group=g, name=nome, order=i, is_former=(nome == 'Jinni'))

    def rodar(self, *args):
        call_command('gom_teste', *args, stdout=StringIO(), stderr=StringIO())

    def test_cria_dá_itens_e_reabre(self):
        self.rodar('criar', '--dono', 'hudo-t', '--abre-em', '15')
        gom = Gom.objects.get(slug='hudo-teste')
        self.assertEqual(gom.memberships.get().role, 'OWNER')
        cegs = CEG.objects.for_gom(gom)
        self.assertEqual(sorted(cegs.values_list('status', flat=True)),
                         ['CLOSED', 'CLOSED', 'OPEN', 'POLLING', 'SCHEDULED'])
        self.assertEqual(ItemVitrine.objects.filter(gom=gom).count(), 3)
        self.assertTrue(all('[TESTE]' in c.title and c.pix_key == 'pix-de-teste@example.com' for c in cegs))
        # Os itens levam o nome das integrantes atuais do grupo do catálogo (ex-integrante fica de fora).
        self.assertEqual(sorted(cegs.first().item_definitions.values_list('member_name', flat=True)),
                         sorted(['Haewon', 'Lily', 'Sullyoon', 'Bae']))
        with self.assertRaises(CommandError):
            self.rodar('criar', '--dono', 'hudo-t')

        ana = Participant.objects.create(name='Ana', whatsapp='5511911110001', nick='ana', tag='1234')
        self.rodar('dar', 'ana#1234', 'ninguem#0000')
        claims = Claim.objects.filter(participant=ana).select_related('slot')
        self.assertEqual(sorted(c.lifecycle['code'] for c in claims),
                         sorted(['PENDING_PAYMENT', 'IN_TRANSIT', 'READY_CAIXINHA']))
        res = self.client.get(f'/gom/hudo-teste/')
        self.assertContains(res, 'GOM DE TESTE')

        ceg = cegs.get(status='SCHEDULED')
        ItemSlot.objects.filter(set__ceg=ceg).update(status='RESERVED', claimed_by=ana)
        self.rodar('reabrir', '--abre-em', '5')
        self.assertFalse(ItemSlot.objects.filter(set__ceg=ceg).exclude(status='AVAILABLE').exists())

    def test_nao_mexe_em_gom_de_verdade(self):
        Gom.objects.create(name='Hudo', slug='hudo-teste', bio='Loja de verdade')
        with self.assertRaises(CommandError):
            self.rodar('dar', 'ana#1234')
        with self.assertRaises(CommandError):
            self.rodar('reabrir')
