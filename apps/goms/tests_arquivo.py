"""Arquivo de GOM (apps/goms/arquivo.py): o GOM antigo some para público e joiners, a equipe continua vendo."""
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase, override_settings

from apps.cegs.models import CEG, ItemSlot, MetodoEnvio, PacoteNacional
from apps.core.tests import RouteFixtures
from apps.participants.models import Claim

from .arquivo import arquivar
from .models import AceiteRegras, Gom, GomInvite, GomMembership
from .services import accept_invite, remove_member

SEGREDOS = ('CEG Matriz', 'PC Mercari', 'PAC-MATRIZ')


@override_settings(STAFF_2FA_REQUIRED=False)
class ArquivoGomTests(RouteFixtures, TestCase):
    def setUp(self):
        super().setUp()
        self.gom = self.ceg.gom
        self.gom.default_pix_key = 'pix@val.com'
        self.gom.regras = 'Pague em 3 dias.'
        self.gom.save()
        MetodoEnvio.objects.create(gom=self.gom, nome='PAC')
        AceiteRegras.objects.create(participant=self.joiner, gom=self.gom, texto_hash='abc')
        self.slot.claimed_by, self.slot.status = self.joiner, ItemSlot.Status.RESERVED
        self.slot.save()
        Claim.objects.create(slot=self.slot, participant=self.joiner, total_price=self.slot.price)
        self.dona = get_user_model().objects.create_user('dona-antiga', password='x')
        GomMembership.objects.create(user=self.dona, gom=self.gom, role='OWNER')

    def _como_joiner(self):
        session = self.client.session
        session['participant_id'] = self.joiner.id
        session.save()

    def test_gom_novo_herda_configuracoes_e_o_arquivo_guarda_os_dados(self):
        novo, convites = arquivar(self.gom, equipe=[('Val', 'OWNER'), ('Juno', 'ADMIN')])
        self.gom.refresh_from_db()
        self.assertEqual((self.gom.slug, self.gom.is_active, self.gom.arquivado), ('valcegs-arquivo', False, True))
        self.assertEqual(self.gom.continua_em, novo)
        self.assertEqual((novo.slug, novo.name, novo.default_pix_key, novo.regras),
                         ('valcegs', 'ValCegs', 'pix@val.com', 'Pague em 3 dias.'))
        self.assertTrue(novo.is_active)
        self.assertEqual(list(novo.metodos_envio.values_list('nome', flat=True)), ['PAC'])
        self.assertTrue(AceiteRegras.objects.filter(gom=novo, participant=self.joiner).exists())
        self.assertFalse(CEG.objects.filter(gom=novo).exists())
        self.assertEqual(CEG.objects.get(pk=self.ceg.pk).gom_id, self.gom.pk)
        self.assertEqual([(n, p) for n, p, _ in convites], [('Val', 'OWNER'), ('Juno', 'ADMIN')])
        with self.assertRaises(ValueError):
            arquivar(self.gom)

    def test_joiner_nao_ve_mais_os_itens_do_arquivo(self):
        PacoteNacional.objects.filter(pk=self.pacote.pk).update(status=PacoteNacional.Status.SOLICITADO)
        self._como_joiner()
        antes = self.client.get('/me/').content.decode()
        self.assertIn('CEG Matriz', antes)  # a página mostrava antes de arquivar
        arquivar(self.gom)
        depois = self.client.get('/me/')
        self.assertEqual(depois.status_code, 200)
        corpo = depois.content.decode()
        for segredo in SEGREDOS:
            self.assertNotIn(segredo, corpo)
        self.assertEqual(depois.context['notifications'], [])
        self.assertNotIn('CEG Matriz', self.client.get('/me/colecao/').content.decode())

    def test_publico_nao_ve_o_arquivo(self):
        arquivar(self.gom)
        self.assertNotIn('CEG Matriz', self.client.get('/').content.decode())
        self.assertEqual(self.client.get(f'/ceg/{self.ceg.slug}/').status_code, 404)
        self.assertNotIn('Item Matriz', self.client.get('/vitrine/').content.decode())
        self.assertEqual(self.client.get('/gom/valcegs-arquivo/').status_code, 404)
        self._como_joiner()
        self.assertEqual(self.client.post(f'/ceg/{self.ceg.slug}/bulk-claim/', '{}',
                                          content_type='application/json').status_code, 404)

    def test_equipe_continua_vendo_o_arquivo(self):
        arquivar(self.gom)
        self.client.force_login(self.dona)
        res = self.client.get(f'/ceg/{self.ceg.slug}/')
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Você está no')

    def test_quem_entra_no_gom_novo_ganha_o_arquivo_e_sai_dos_dois(self):
        novo, convites = arquivar(self.gom, equipe=[('Val', 'OWNER'), ('Juno', 'ADMIN')])
        val = get_user_model().objects.create_user('Val', password='x')
        juno = get_user_model().objects.create_user('Juno', password='x')
        convite = {c.name: c for c in GomInvite.objects.filter(gom=novo)}
        accept_invite(convite['Val'].pk, val)
        m_juno = accept_invite(convite['Juno'].pk, juno)
        self.assertEqual(GomMembership.objects.get(user=val, gom=self.gom).role, 'OWNER')
        self.assertEqual(GomMembership.objects.get(user=juno, gom=self.gom).role, 'ADMIN')
        self.client.force_login(juno)
        self.assertEqual(self.client.get(f'/ceg/{self.ceg.slug}/').status_code, 404)  # entra no GOM novo primeiro
        self.client.post('/gom/trocar/', {'gom_id': self.gom.pk})
        self.assertEqual(self.client.get(f'/ceg/{self.ceg.slug}/').status_code, 200)
        remove_member(m_juno, val)
        self.assertFalse(GomMembership.objects.get(user=juno, gom=self.gom).is_active)

    def test_aviso_de_gom_arquivado_nao_vai_por_push_nem_aparece(self):
        from unittest import mock

        from apps.participants.models import ParticipantNotification
        novo, _ = arquivar(self.gom)
        self._como_joiner()
        with mock.patch('apps.avisos.push.para_joiner') as push:
            ParticipantNotification.objects.create(participant=self.joiner, gom=self.gom, title='Velho', message='x')
            push.assert_not_called()
            ParticipantNotification.objects.create(participant=self.joiner, gom=novo, title='Novo', message='x')
            ParticipantNotification.objects.create(participant=self.joiner, title='Plataforma', message='x')
            self.assertEqual(push.call_count, 2)
        titulos = [n.title for n in self.client.get('/me/').context['notifications']]
        self.assertEqual(sorted(titulos), ['Novo', 'Plataforma'])

    def test_comando_so_mostra_sem_confirmar(self):
        out = StringIO()
        call_command('arquivar_gom', 'valcegs', '--equipe', 'Val:OWNER', 'Lisa:ADMIN', stdout=out)
        self.assertIn('Nada foi feito', out.getvalue())
        self.assertFalse(Gom.objects.get(pk=self.gom.pk).arquivado)
        call_command('arquivar_gom', 'valcegs', '--equipe', 'Val:OWNER', 'Lisa:ADMIN', '--site', 'https://site.test',
                     '--confirmar', stdout=out)
        self.assertTrue(Gom.objects.get(pk=self.gom.pk).arquivado)
        self.assertIn('Lisa: https://site.test/convite/', out.getvalue())
