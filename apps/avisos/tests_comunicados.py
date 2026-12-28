"""Comunicado da GOM e "lembrar quem não pagou" (apps/avisos/comunicados.py): só quem tem item, só quem deve,
intervalos contra repetição, permissão joiners.avisar e nada de outra GOM."""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.avisos import comunicados
from apps.avisos.models import Comunicado
from apps.cegs.models import CEG, Caixa, CEGItemDefinition, CEGSet, ItemSlot
from apps.goms import permissions as perms
from apps.goms.models import Gom, GomMembership
from apps.groups.models import Era, KpopGroup
from apps.participants.models import Participant, ParticipantNotification

User = get_user_model()


@override_settings(STAFF_2FA_REQUIRED=False)
class ComunicadoTests(TestCase):
    def setUp(self):
        self.gom = Gom.objects.create(name='Loja C', slug='loja-c')
        era = Era.objects.create(group=KpopGroup.objects.create(name='Grupo C', slug='grupo-c'), name='Era C')
        self.caixa = Caixa.objects.create(gom=self.gom, nome='Caixa C')
        self.ceg = CEG.objects.create(gom=self.gom, era=era, title='CEG C', slug='ceg-c', status=CEG.Status.CLOSED,
                                      caixa=self.caixa, prazo_pagamento_item=timezone.now() - timedelta(days=1))
        self.ana = Participant.objects.create(name='Ana', whatsapp='5511911110001')
        self.bia = Participant.objects.create(name='Bia', whatsapp='5511911110002')
        self.fora = Participant.objects.create(name='Fora', whatsapp='5511911110003')
        idef = CEGItemDefinition.objects.create(ceg=self.ceg, name='PC', default_price=Decimal('30'))
        st = CEGSet.objects.create(ceg=self.ceg, set_number=1, is_active=True)
        for i, (p, pago) in enumerate([(self.ana, False), (self.ana, False), (self.bia, True)]):
            ItemSlot.objects.create(set=st, item_definition=idef, price=Decimal('30'), unit_number=i + 1,
                                    status=ItemSlot.Status.RESERVED, claimed_by=p, is_item_paid=pago)
        self.dono = User.objects.create_user('dona-c', password='x')
        GomMembership.objects.create(user=self.dono, gom=self.gom, role='OWNER')
        self.url = reverse('avisar_ceg', args=[self.ceg.slug])

    def avisos(self, p, categoria):
        return list(ParticipantNotification.objects.filter(participant=p, categoria=categoria))

    def test_comunicado_vai_para_quem_tem_item_e_segura_repeticao(self):
        self.client.force_login(self.dono)
        self.assertContains(self.client.get(self.url), '2 pessoas')
        res = self.client.post(self.url, {'acao': 'comunicado', 'titulo': 'Chegou no Brasil', 'texto': 'Agora é a alfândega.'})
        self.assertRedirects(res, self.url, fetch_redirect_response=False)
        for p in (self.ana, self.bia):
            [aviso] = self.avisos(p, 'comunicados')
            self.assertEqual(aviso.title, 'Loja C: Chegou no Brasil')
            self.assertEqual(aviso.url, '/ceg/ceg-c/')
        self.assertEqual(self.avisos(self.fora, 'comunicados'), [])
        self.assertEqual(Comunicado.objects.get().destinatarios, 2)
        res = self.client.post(self.url, {'acao': 'comunicado', 'titulo': 'De novo', 'texto': 'x'})
        self.assertContains(res, 'Espere uns minutos', status_code=400)

    def test_lembrete_so_para_quem_deve_com_o_valor_dele_uma_vez_por_dia(self):
        self.client.force_login(self.dono)
        self.client.post(self.url, {'acao': 'lembrar', 'tipo': 'item'})
        [aviso] = self.avisos(self.ana, 'lembretes')
        self.assertIn('R$ 60,00 (2 itens)', aviso.message)
        self.assertIn('venceu', aviso.message)
        self.assertNotIn('Bia', aviso.message)
        self.assertEqual(self.avisos(self.bia, 'lembretes'), [])
        res = self.client.post(self.url, {'acao': 'lembrar', 'tipo': 'item'})
        self.assertContains(res, '24 h depois', status_code=400)
        self.assertEqual(len(self.avisos(self.ana, 'lembretes')), 1)
        # Um dia depois pode de novo.
        Comunicado.objects.update(criado_em=timezone.now() - timedelta(hours=25))
        self.client.post(self.url, {'acao': 'lembrar', 'tipo': 'item'})
        self.assertEqual(len(self.avisos(self.ana, 'lembretes')), 2)

    def test_caixa_avisa_quem_tem_item_nas_cegs_dela(self):
        self.client.force_login(self.dono)
        url = reverse('avisar_caixa', args=[self.caixa.slug])
        page = self.client.get(url)
        self.assertNotContains(page, 'value="item"')  # na caixa só frete e taxa
        self.client.post(url, {'acao': 'comunicado', 'titulo': 'Caixa enviada', 'texto': 'Saiu da Coreia.'})
        self.assertEqual(len(self.avisos(self.ana, 'comunicados')), 1)
        self.assertEqual(self.avisos(self.ana, 'comunicados')[0].url, f'/caixas/{self.caixa.slug}/')

    def test_precisa_da_permissao_e_ser_da_gom(self):
        so_criacao = User.objects.create_user('criacao-c', password='x')
        GomMembership.objects.create(user=so_criacao, gom=self.gom, role='ADMIN', permissions=perms.PRESETS['criacao'][2])
        self.client.force_login(so_criacao)
        self.assertEqual(self.client.get(self.url).status_code, 403)
        outra = Gom.objects.create(name='Outra', slug='outra-c')
        dona_outra = User.objects.create_user('dona-outra', password='x')
        GomMembership.objects.create(user=dona_outra, gom=outra, role='OWNER')
        self.client.force_login(dona_outra)
        self.assertEqual(self.client.post(self.url, {'acao': 'comunicado', 'titulo': 'x', 'texto': 'y'}).status_code, 404)
        self.assertFalse(ParticipantNotification.objects.filter(categoria='comunicados').exists())

    def test_botao_aparece_na_ceg_para_quem_pode(self):
        self.client.force_login(self.dono)
        self.assertContains(self.client.get(reverse('ceg_detail', args=[self.ceg.slug])), self.url)
