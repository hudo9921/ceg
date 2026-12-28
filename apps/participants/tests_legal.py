"""Termos, Política, idade mínima e retenção (apps/core/legal.py; decisões de 2026-12-28)."""
from unittest import mock

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone

from apps.core import legal
from apps.core.privacy import export_participant_data
from apps.participants.models import Participant


def _ano(idade):
    """Ano de nascimento cuja idade mínima no ano atual é `idade`."""
    return timezone.localdate().year - idade - 1


class CadastroComIdadeETermosTests(TestCase):
    def setUp(self):
        self.p = Participant.objects.create(name='', whatsapp='', email='nova@exemplo.com')
        Participant.objects.filter(pk=self.p.pk).update(nick='', tag='', ano_nascimento=None, termos_versao='')
        s = self.client.session; s['participant_id'] = self.p.pk; s.save()

    def _post(self, **extra):
        dados = {'name': 'Bia', 'whatsapp': '11 91234-5678', 'nick': 'bia.k', 'ano_nascimento': _ano(25), 'termos': '1'}
        dados.update(extra)
        return self.client.post('/me/cadastro/', {k: v for k, v in dados.items() if v is not None})

    def test_sem_aceite_nao_entra(self):
        res = self._post(termos=None)
        self.assertContains(res, 'marque que leu e aceita')
        self.p.refresh_from_db()
        self.assertEqual(self.p.termos_versao, '')

    def test_menor_de_13_nao_cria_conta(self):
        self.assertContains(self._post(ano_nascimento=_ano(12)), 'é preciso ter 13 anos ou mais')

    def test_adolescente_precisa_da_autorizacao(self):
        self.assertContains(self._post(ano_nascimento=_ano(15)), 'autorização do responsável')
        self.assertRedirects(self._post(ano_nascimento=_ano(15), autorizacao='1'), '/me/', fetch_redirect_response=False)
        self.p.refresh_from_db()
        self.assertTrue(self.p.autorizacao_responsavel)

    def test_adulto_grava_ano_versao_e_hora_do_aceite(self):
        self.assertRedirects(self._post(autorizacao='1'), '/me/', fetch_redirect_response=False)
        self.p.refresh_from_db()
        self.assertEqual((self.p.ano_nascimento, self.p.termos_versao), (_ano(25), legal.VERSAO))
        self.assertIsNotNone(self.p.termos_aceitos_em)
        self.assertFalse(self.p.autorizacao_responsavel)  # adulto não guarda a declaração

    def test_versao_nova_pede_aceite_de_novo(self):
        self._post()
        Participant.objects.filter(pk=self.p.pk).update(termos_versao='2000-01-01')
        self.assertRedirects(self.client.get('/me/'), '/me/cadastro/?next=/me/', fetch_redirect_response=False)
        self.assertContains(self.client.get('/me/cadastro/'), 'Confira seus dados')
        # As páginas legais continuam abertas para quem ainda não aceitou.
        self.assertEqual(self.client.get('/termos/').status_code, 200)
        self.assertEqual(self.client.get('/privacidade/').status_code, 200)


@override_settings(PRIVACIDADE_EMAIL='Privacidade <privacidade@exemplo.com>')
class PaginasLegaisTests(TestCase):
    def test_politica_e_termos_publicos_com_contato_versao_e_cookies(self):
        politica = self.client.get('/privacidade/')
        self.assertContains(politica, 'privacidade@exemplo.com')
        self.assertContains(politica, 'sessionid')
        self.assertContains(politica, 'Não usamos cookies de análise')
        self.assertContains(politica, 'Estados Unidos')
        termos = self.client.get('/termos/')
        self.assertContains(termos, 'não recebe o seu')
        self.assertContains(termos, 'privacidade@exemplo.com')
        self.assertContains(self.client.get('/'), '/termos/')  # rodapé

    def test_exportacao_traz_conta_idade_e_aceite(self):
        p = Participant.objects.create(name='Ana', whatsapp='5511922220009', email='ana@exemplo.com')
        perfil = export_participant_data(Participant.objects.get(pk=p.pk))
        self.assertEqual(perfil['perfil']['email'], 'ana@exemplo.com')
        self.assertEqual(perfil['perfil']['termos_e_politica_versao_aceita'], legal.VERSAO)
        for chave in ('repasses', 'cobrancas_pix', 'avisos_no_celular'):
            self.assertIn(chave, perfil)


class RetencaoDiariaTests(TestCase):
    def test_limpeza_roda_uma_vez_por_dia(self):
        from apps.avisos.agendador import _retencao_do_dia
        cache.clear()
        with mock.patch('django.core.management.call_command') as chamar:
            _retencao_do_dia(cache)
            _retencao_do_dia(cache)
        chamar.assert_called_once_with('purge_personal_data', verbosity=0)
