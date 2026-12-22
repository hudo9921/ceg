"""Primeiros passos do Início do GOM: se marca pelos dados, dá para pular e voltar, e cada um só vê o que pode fazer."""
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from .models import Gom, GomMembership
from .services import set_permissions

User = get_user_model()
HOME = reverse('backoffice_home')
ACAO = reverse('gom_primeiros_passos')


class PrimeirosPassosTests(TestCase):
    def setUp(self):
        self.gom = Gom.objects.create(name='Loja Nova', slug='loja-nova')
        self.owner = User.objects.create_user('dona-nova', password='x')
        GomMembership.objects.create(user=self.owner, gom=self.gom, role='OWNER')
        self.client.force_login(self.owner)

    def card(self):
        return self.client.get(HOME).context['primeiros_passos']

    def passo(self, chave):
        return next(p for p in self.card()['passos'] if p['chave'] == chave)

    def test_new_gom_gets_welcome_card_with_all_steps(self):
        page = self.client.get(HOME)
        self.assertContains(page, 'Boas-vindas! Vamos deixar o Loja Nova pronto')
        card = page.context['primeiros_passos']
        self.assertEqual(card['total'], 8)
        self.assertEqual(card['feitos'], 0)

    def test_steps_tick_themselves_from_the_data(self):
        self.gom.default_pix_key = 'pix@loja.com'
        self.gom.regras = 'Pagamento em 24h.'
        self.gom.save()
        self.assertTrue(self.passo('pix')['feito'])
        self.assertTrue(self.passo('regras')['feito'])
        self.assertFalse(self.passo('perfil')['feito'])
        self.assertNotContains(self.client.get(HOME), 'Boas-vindas!')

    def test_skip_and_undo(self):
        self.client.post(ACAO, {'acao': 'pular', 'passo': 'equipe'})
        self.assertTrue(self.passo('equipe')['pulado'])
        self.assertEqual(self.card()['resolvidos'], 1)
        self.client.post(ACAO, {'acao': 'voltar', 'passo': 'equipe'})
        self.assertFalse(self.passo('equipe')['pulado'])

    def test_page_step_is_marked_as_seen(self):
        self.client.post(ACAO, {'acao': 'visto', 'passo': 'pagina'})
        self.assertTrue(self.passo('pagina')['feito'])

    def test_skip_all_hides_the_card(self):
        self.client.post(ACAO, {'acao': 'dispensar'})
        self.assertIsNone(self.card())
        self.assertNotContains(self.client.get(HOME), 'Primeiros passos')

    def test_admin_only_sees_and_skips_what_they_can_do(self):
        admin = User.objects.create_user('admin-nova', password='x')
        membership = GomMembership.objects.create(user=admin, gom=self.gom, role='ADMIN')
        set_permissions(membership, ['pedidos.ver', 'pix.alterar'], self.owner)
        self.client.force_login(admin)
        chaves = [p['chave'] for p in self.card()['passos']]
        self.assertEqual(chaves, ['pix'])
        self.client.post(ACAO, {'acao': 'pular', 'passo': 'regras'})  # sem gom.regras: ignorado
        self.gom.refresh_from_db()
        self.assertEqual(self.gom.passos_pulados, [])

    def test_unknown_step_is_ignored_and_get_is_refused(self):
        self.client.post(ACAO, {'acao': 'pular', 'passo': 'qualquer-coisa'})
        self.gom.refresh_from_db()
        self.assertEqual(self.gom.passos_pulados, [])
        self.assertEqual(self.client.get(ACAO).status_code, 405)

    def test_outsider_cannot_touch_the_steps(self):
        self.client.force_login(User.objects.create_user('fora', password='x'))
        self.client.post(ACAO, {'acao': 'dispensar'})
        self.gom.refresh_from_db()
        self.assertEqual(self.gom.passos_pulados, [])
