"""Nick#tag (apps/participants/nick.py): regras, troca de nick, conta antiga escolhendo o nick e privacidade do código."""
from django.test import TestCase
from django.urls import reverse

from . import nick as nicks
from .models import Participant


def conta(nome, email, nick='', tag=''):
    p = Participant.objects.create(name=nome, whatsapp='5511900001111', email=email)
    Participant.objects.filter(pk=p.pk).update(nick=nick, tag=tag)
    p.refresh_from_db()
    return p


class RegrasTests(TestCase):
    def test_validar(self):
        self.assertEqual(nicks.validar('@Bia.K_2'), ('Bia.K_2', None))
        for ruim in ('', 'ab', 'bia k', 'biá', 'x' * 21):
            with self.subTest(ruim=ruim):
                self.assertIsNotNone(nicks.validar(ruim)[1])

    def test_mesmo_nick_com_tags_diferentes_e_maiusculas_iguais(self):
        a = conta('A', 'a@t.local')
        nicks.definir(a, 'bia')
        a.save()
        b = conta('B', 'b@t.local')
        nicks.definir(b, 'BIA')
        b.save()
        self.assertNotEqual(a.tag, b.tag)
        self.assertEqual(nicks.achar(f'Bia#{b.tag}'), b)
        self.assertEqual(nicks.achar(f' bia # {a.tag} '), a)
        self.assertIsNone(nicks.achar('bia'))

    def test_trocar_nick_mantem_a_tag_quando_livre(self):
        a = conta('A', 'a@t.local', 'bia', '4821')
        nicks.definir(a, 'bia.k')
        self.assertEqual((a.nick, a.tag), ('bia.k', '4821'))
        conta('C', 'c@t.local', 'cris', '4821')
        nicks.definir(a, 'Cris')
        self.assertEqual(a.nick, 'Cris')
        self.assertNotEqual(a.tag, '4821')

    def test_conta_sem_email_nao_e_achada(self):
        a = conta('A', 'a@t.local', 'velha', '1234')
        Participant.objects.filter(pk=a.pk).update(email=None)
        self.assertIsNone(nicks.achar('velha#1234'))


class ContaAntigaTests(TestCase):
    def test_conta_sem_nick_escolhe_antes_de_usar_o_site(self):
        a = conta('Ana', 'ana@t.local')
        session = self.client.session
        session['participant_id'] = a.id
        session.save()
        self.assertRedirects(self.client.get('/me/'), '/me/cadastro/?next=/me/', fetch_redirect_response=False)
        page = self.client.get('/me/cadastro/')
        self.assertContains(page, 'Escolha seu nick')
        res = self.client.post('/me/cadastro/', {'name': 'Ana', 'whatsapp': '11900001111', 'nick': 'ana_k', 'ano_nascimento': '1998', 'termos': '1'})
        self.assertRedirects(res, '/me/', fetch_redirect_response=False)
        a.refresh_from_db()
        self.assertContains(self.client.get('/me/'), f'ana_k#{a.tag}')


class PrivacidadeDoCodigoTests(TestCase):
    def test_codigo_nao_aparece_para_outras_pessoas(self):
        from apps.participants.tests_vazamento import Base
        base = Base(methodName='setUp')
        base.client = self.client
        base.setUp()
        Participant.objects.filter(pk=base.ana.pk).update(nick='ana.secreta', tag='4321')
        from apps.repasses.models import Repasse
        Repasse.objects.create(gom=base.gom, slot=base.slot, de=base.ana, publico=True, status=Repasse.Status.DISPONIVEL)
        base.entrar(base.bia)
        for url in (reverse('ceg_detail', args=[base.ceg.slug]), reverse('repasses_disponiveis')):
            with self.subTest(url=url):
                self.assertNotContains(self.client.get(url), 'ana.secreta')
