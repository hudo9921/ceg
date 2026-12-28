"""Equipe das GOMs: e-mail de recuperação, aceite dos Termos e "Esqueci a senha" (apps/goms/equipe_legal.py)."""
import re

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.test import TestCase
from django.urls import reverse

from apps.core import legal
from apps.goms.models import AceiteTermosEquipe, GomInvite
from apps.goms.services import create_gom

User = get_user_model()


class ConviteComEmailETermosTests(TestCase):
    def setUp(self):
        root = User.objects.create_superuser('root', 'r@x.com', 'Senha-Forte-123')
        self.gom, self.token = create_gom(name='Kpop Store', slug='', created_by=root)
        self.url = reverse('gom_invite_accept', args=[self.token])
        self.dados = {'username': 'dona', 'password1': 'Uma-Senha-Boa-987', 'password2': 'Uma-Senha-Boa-987',
                      'email': 'Dona@Exemplo.com', 'termos': 'on'}

    def test_convite_pede_email_e_aceite(self):
        res = self.client.post(self.url, {**self.dados, 'termos': ''})
        self.assertContains(res, 'Marque o aceite')
        self.assertFalse(User.objects.filter(username='dona').exists())
        res = self.client.post(self.url, {**self.dados, 'email': 'r@x.com'})
        self.assertContains(res, 'já está em outra conta')

    def test_convite_grava_email_e_versao(self):
        self.client.post(self.url, self.dados)
        dona = User.objects.get(username='dona')
        self.assertEqual(dona.email, 'dona@exemplo.com')
        self.assertEqual(AceiteTermosEquipe.objects.get(user=dona).versao, legal.VERSAO)


class EquipeSemAceiteTests(TestCase):
    def setUp(self):
        root = User.objects.create_superuser('root', 'r@x.com', 'Senha-Forte-123')
        self.gom, _ = create_gom(name='Kpop Store', slug='', created_by=root)
        self.admin = User.objects.create_user('juno', '', 'Senha-Forte-123', is_staff=True)
        AceiteTermosEquipe.objects.filter(user=self.admin).delete()
        User.objects.filter(pk=self.admin.pk).update(email='')
        self.client.force_login(self.admin)

    def test_painel_pede_email_e_aceite_antes(self):
        res = self.client.get(reverse('backoffice_home'))
        self.assertRedirects(res, f"{reverse('equipe_termos')}?next={reverse('backoffice_home')}", fetch_redirect_response=False)
        self.assertEqual(self.client.post('/gom/trocar/', {}).status_code, 403)
        self.assertEqual(self.client.get('/termos/').status_code, 200)  # dá para ler antes de aceitar

    def test_aceite_libera_o_painel(self):
        res = self.client.post(reverse('equipe_termos'), {'email': 'juno@exemplo.com', 'termos': 'on',
                                                          'next': reverse('backoffice_home')})
        self.assertRedirects(res, reverse('backoffice_home'), fetch_redirect_response=False)
        self.admin.refresh_from_db()
        self.assertEqual(self.admin.email, 'juno@exemplo.com')
        self.assertNotEqual(self.client.get(reverse('backoffice_home')).status_code, 302)

    def test_versao_nova_pede_de_novo(self):
        self.client.post(reverse('equipe_termos'), {'email': 'juno@exemplo.com', 'termos': 'on'})
        AceiteTermosEquipe.objects.filter(user=self.admin).update(versao='2000-01-01')
        self.assertEqual(self.client.get(reverse('backoffice_home')).status_code, 302)


class EsqueciSenhaTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user('lisa', 'lisa@exemplo.com', 'Senha-Antiga-123', is_staff=True)

    def test_link_chega_e_troca_a_senha(self):
        res = self.client.post(reverse('equipe_senha_pedir'), {'email': 'LISA@exemplo.com'})
        self.assertRedirects(res, reverse('equipe_senha_enviada'), fetch_redirect_response=False)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('autenticador', mail.outbox[0].body)
        link = re.search(r'https?://[^/]+(/entrar/esqueci/[^\s]+)', mail.outbox[0].body).group(1)
        form = self.client.get(link, follow=True)
        self.assertContains(form, 'Crie a senha nova')
        res = self.client.post(form.redirect_chain[-1][0], {'new_password1': 'Senha-Nova-Boa-456',
                                                            'new_password2': 'Senha-Nova-Boa-456'})
        self.assertRedirects(res, reverse('equipe_senha_pronta'), fetch_redirect_response=False)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('Senha-Nova-Boa-456'))

    def test_email_desconhecido_tem_a_mesma_resposta_e_nao_manda_nada(self):
        res = self.client.post(reverse('equipe_senha_pedir'), {'email': 'ninguem@exemplo.com'})
        self.assertRedirects(res, reverse('equipe_senha_enviada'), fetch_redirect_response=False)
        self.assertEqual(len(mail.outbox), 0)

    def test_limite_de_pedidos_por_ip(self):
        for _ in range(8):
            self.client.post(reverse('equipe_senha_pedir'), {'email': 'lisa@exemplo.com'})
        self.assertEqual(len(mail.outbox), 5)
