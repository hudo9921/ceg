"""Montar pacote (Envios): lista quem tem itens prontos e abre a Consulta 360° já empacotando."""
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse

from apps.cegs.empacotar import joiners_prontos
from apps.cegs.models import Caixa, ItemIndividual, ItemSlot, PacoteNacional
from apps.cegs import tests_envios_nacionais as envios_base
from apps.participants.models import Participant


class MontarPacoteTests(TestCase):
    def setUp(self):
        envios_base.EnviosNacionaisTests.setUp(self)  # mesmos joiner, caixa e itens, sem rodar aqueles testes
        self.client.force_login(self.staff_user)
        self.outra = Participant.objects.create(name='Bia', whatsapp='5511911112222')
        transito = Caixa.objects.create(nome='Caixa JP', origem='JP', status=Caixa.Status.ENVIADA)
        base = {'comprador': self.outra, 'tipo_item': self.tipo_pc, 'preco_produto': Decimal('10')}
        ItemIndividual.objects.create(nome='Pronto sem caixa', produto_pago=True, **base)
        ItemIndividual.objects.create(nome='Não pago', produto_pago=False, **base)
        ItemIndividual.objects.create(nome='Caixa longe', produto_pago=True, caixa=transito, **base)
        pac = PacoteNacional.objects.create(participant=self.outra, status=PacoteNacional.Status.EM_PREPARACAO)
        ItemIndividual.objects.create(nome='Já embalado', produto_pago=True, pacote_nacional=pac, **base)

    def _esperado(self):
        conta = {}
        for slot in ItemSlot.objects.filter(claimed_by__isnull=False):
            if slot.pode_empacotar:
                conta[slot.claimed_by_id] = conta.get(slot.claimed_by_id, 0) + 1
        for item in ItemIndividual.objects.all():
            if item.pode_empacotar:
                conta[item.comprador_id] = conta.get(item.comprador_id, 0) + 1
        return conta

    def test_conta_igual_as_regras_de_cada_item(self):
        prontos = {p.id: p.prontos for p in joiners_prontos(self.ceg.gom)}
        self.assertEqual(prontos, self._esperado())
        # Maria: slot1 quitado + Momo (frete e taxa pagos); slot2 deve frete. Bia: só o sem caixa.
        self.assertEqual(prontos, {self.participant.id: 2, self.outra.id: 1})

    def test_envios_mostra_o_botao_com_link_que_abre_empacotando(self):
        page = self.client.get(reverse('envios_nacionais')).content.decode()
        self.assertIn('Montar pacote (2)', page)
        self.assertIn(f'participant_id={self.participant.id}&empacotar=1', page)
        self.assertNotIn('Empacotar pelo joiner', page)

    def test_consulta_360_mostra_atalhos_so_sem_joiner_escolhido(self):
        url = reverse('consulta_joiner')
        self.assertEqual(len(self.client.get(url).context['joiners_prontos']), 2)
        self.assertEqual(self.client.get(f'{url}?participant_id={self.outra.id}&empacotar=1').context['joiners_prontos'], [])

    def test_outro_gom_nao_ve(self):
        from apps.goms.models import Gom
        self.assertEqual(joiners_prontos(Gom.objects.create(name='Outro', slug='outro-mp')), [])
