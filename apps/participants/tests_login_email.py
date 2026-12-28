"""Login por código no e-mail, cadastro da conta nova e "a equipe não cria conta" (apps/auth_otp/email_login.py)."""
import json
import re
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.utils import timezone

from apps.auth_otp.email_login import MAX_TENTATIVAS_CODIGO, confirmar_codigo, enviar_codigo
from apps.auth_otp.models import EmailOTP
from apps.cegs.models import CEG, CEGItemDefinition, CEGSet, ItemSlot
from apps.groups.models import Era, KpopGroup

from .models import Claim, Participant


def _codigo():
    return re.search(r'([0-9]{6})', mail.outbox[-1].body).group(1)


class LoginPorEmailTests(TestCase):
    def _entrar(self, email, next_url=''):
        self.client.post('/me/login/', {'action': 'send_code', 'email': email})
        return self.client.post('/me/login/', {'action': 'verify_code', 'email': email, 'code': _codigo(),
                                               'next': next_url})

    def test_email_novo_cria_conta_e_pede_cadastro(self):
        res = self._entrar('Nova@Exemplo.com ')
        self.assertRedirects(res, '/me/cadastro/', fetch_redirect_response=False)
        conta = Participant.objects.get(email='nova@exemplo.com')
        Participant.objects.filter(pk=conta.pk).update(nick='', tag='')  # conta real nasce sem nick
        self.assertEqual(self.client.session['participant_id'], conta.id)
        self.assertRedirects(self.client.get('/me/'), '/me/cadastro/?next=/me/', fetch_redirect_response=False)
        self.assertEqual(self.client.post('/ceg/x/bulk-claim/', '{}', content_type='application/json').status_code, 403)

        res = self.client.post('/me/cadastro/', {'name': '', 'whatsapp': '123'})
        self.assertEqual(set(res.context['erros']), {'name', 'whatsapp', 'nick', 'idade', 'termos'})
        res = self.client.post('/me/cadastro/', {'name': 'Bia', 'whatsapp': '11 91234-5678', 'nick': 'bia á', 'social_handle': 'bia', 'ano_nascimento': '1998', 'termos': '1'})
        self.assertEqual(set(res.context['erros']), {'nick'})
        res = self.client.post('/me/cadastro/', {'name': 'Bia', 'whatsapp': '11 91234-5678', 'nick': 'Bia.K', 'social_handle': 'bia', 'ano_nascimento': '1998', 'termos': '1'})
        self.assertRedirects(res, '/me/', fetch_redirect_response=False)
        conta.refresh_from_db()
        self.assertEqual((conta.whatsapp, conta.social_handle, conta.nick), ('5511912345678', '@bia', 'Bia.K'))
        self.assertRegex(conta.tag, r'^\d{4}$')
        self.assertEqual(self.client.get('/me/').status_code, 200)

    def test_conta_existente_entra_direto(self):
        conta = Participant.objects.create(name='Bia', whatsapp='5511912345678', email='bia@exemplo.com')
        res = self._entrar('bia@exemplo.com', next_url='/ceg/alguma/')
        self.assertRedirects(res, '/ceg/alguma/', fetch_redirect_response=False)
        self.assertEqual(self.client.session['participant_id'], conta.id)
        self.assertEqual(Participant.objects.filter(email='bia@exemplo.com').count(), 1)

    def test_conta_antiga_so_com_whatsapp_perde_a_sessao(self):
        antiga = Participant.objects.create(name='Antiga', whatsapp='5511900000001')
        Participant.objects.filter(pk=antiga.pk).update(email=None)
        session = self.client.session
        session['participant_id'] = antiga.id
        session.save()
        self.assertRedirects(self.client.get('/me/'), '/me/login/', fetch_redirect_response=False)
        self.assertNotIn('participant_id', self.client.session)

    def test_codigo_errado_esgota_e_so_o_hash_fica_no_banco(self):
        ok, _, codigo = enviar_codigo('bia@exemplo.com')
        self.assertTrue(ok)
        self.assertNotIn(codigo, EmailOTP.objects.get().code_hash)
        errado = '000000' if codigo != '000000' else '111111'
        for _ in range(MAX_TENTATIVAS_CODIGO):
            ok, _, _ = confirmar_codigo('bia@exemplo.com', errado)
            self.assertFalse(ok)
        ok, msg, conta = confirmar_codigo('bia@exemplo.com', codigo)
        self.assertFalse(ok)
        self.assertIsNone(conta)

    def test_limite_de_codigos_e_codigo_vencido(self):
        for _ in range(3):
            self.assertTrue(enviar_codigo('bia@exemplo.com')[0])
        ok, msg, _ = enviar_codigo('bia@exemplo.com')
        self.assertFalse(ok)
        EmailOTP.objects.all().delete()
        _, _, codigo = enviar_codigo('outra@exemplo.com')
        EmailOTP.objects.update(expires_at=timezone.now() - timedelta(minutes=1))
        self.assertFalse(confirmar_codigo('outra@exemplo.com', codigo)[0])

    def test_email_invalido(self):
        self.assertFalse(enviar_codigo('sem-arroba')[0])
        self.assertEqual(len(mail.outbox), 0)


class EquipeNaoCriaContaTests(TestCase):
    def setUp(self):
        era = Era.objects.create(group=KpopGroup.objects.create(name='IVE'), name='Switch')
        self.ceg = CEG.objects.create(era=era, title='CEG IVE', status=CEG.Status.OPEN,
                                      opens_at=timezone.now() - timedelta(minutes=1))
        item = CEGItemDefinition.objects.create(ceg=self.ceg, name='PC Yujin', default_price=Decimal('40'))
        cset = CEGSet.objects.create(ceg=self.ceg, set_number=1, is_active=True)
        self.slot = ItemSlot.objects.create(set=cset, item_definition=item, price=Decimal('40'))
        staff = get_user_model().objects.create_superuser('dona', 'd@x.com', 'x')
        self.client.force_login(staff)

    def _reservar(self, **extra):
        body = {'slot_ids': [self.slot.id], **extra}
        return self.client.post(f'/ceg/{self.ceg.slug}/bulk-claim/', json.dumps(body), content_type='application/json')

    def test_telefone_sem_conta_nao_cria_ninguem(self):
        res = self._reservar(whatsapp='11 97777-0000', name='Fulana')
        self.assertEqual(res.status_code, 400)
        self.assertIn('Nenhuma conta', res.json()['message'])
        self.assertFalse(Participant.objects.filter(whatsapp='5511977770000').exists())

    def test_sem_joiner_escolhido_nao_reserva_para_a_equipe(self):
        res = self._reservar()
        self.assertEqual(res.status_code, 400)
        self.assertFalse(Claim.objects.exists())

    def test_reserva_para_a_conta_do_telefone(self):
        conta = Participant.objects.create(name='Fulana', whatsapp='5511977770000', email='fulana@exemplo.com')
        res = self._reservar(whatsapp='(11) 97777-0000')
        self.assertTrue(res.json()['success'])
        self.assertEqual(Claim.objects.get().participant, conta)

    def test_telefone_repetido_pede_para_escolher(self):
        a = Participant.objects.create(name='A', whatsapp='5511977770000', email='a@exemplo.com')
        Participant.objects.create(name='B', whatsapp='5511977770000', email='b@exemplo.com')
        self.assertIn('Mais de uma conta', self._reservar(whatsapp='11977770000').json()['message'])
        res = self.client.get('/api/participants/lookup/', {'phone': '11977770000'})
        self.assertFalse(res.json()['found'])
        res = self._reservar(whatsapp='11977770000', participant_id=a.id)
        self.assertTrue(res.json()['success'])
        self.assertEqual(Claim.objects.get().participant, a)

    def test_id_de_conta_desconhecida_sem_telefone_nao_vale(self):
        outra = Participant.objects.create(name='Outra', whatsapp='5511966660000', email='o@exemplo.com')
        outra.known_by_goms.clear()
        res = self._reservar(participant_id=outra.id)
        self.assertEqual(res.status_code, 400)
        self.assertFalse(Claim.objects.exists())
