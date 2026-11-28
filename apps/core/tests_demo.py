"""Demonstração local (docs/DEMO.md): nunca roda fora do modo demo e o roteiro monta do zero."""
import shutil
import tempfile

from django.core.management import CommandError, call_command
from django.http import Http404
from django.test import RequestFactory, TestCase, override_settings

from apps.cegs.models import CEG
from apps.conversas.models import Conversa
from apps.core.demo import cenario, construir, vida, views
from apps.goms.models import Gom
from apps.groups.models import Era, GroupMember, KpopGroup
from apps.pagamentos.models import Cobranca
from apps.repasses.models import Repasse


class DemoTravasTests(TestCase):
    def test_comando_recusa_fora_do_modo_demo(self):
        with self.assertRaises(CommandError):
            call_command('seed_demo')
        self.assertFalse(Gom.objects.filter(slug='fake-gom').exists())

    @override_settings(DEMO_MODE=True)
    def test_comando_recusa_banco_que_nao_e_o_demo(self):
        with self.assertRaises(CommandError):
            call_command('seed_demo')

    @override_settings(DEMO_MODE=True)
    def test_views_somem_fora_do_banco_demo(self):
        req = RequestFactory().get('/demo/')
        with self.assertRaises(Http404):
            views.painel(req)

    def test_rota_demo_nao_existe_sem_o_modo(self):
        self.assertEqual(self.client.get('/demo/').status_code, 404)


class DemoRoteiroTests(TestCase):
    def setUp(self):
        self.media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media, ignore_errors=True)
        artistas = {
            'SHINee': (['HARD', 'Poet | Artist', 'Atmos'], ['Taemin', 'Minho', 'Key', 'Onew']),
            'BIGBANG': (['MADE', 'BIGBANG10'], ['G-Dragon', 'Taeyang', 'Daesung']),
            'Byun Baek-hyun': (['Essence of Reverie', 'Hello, World', 'Bambi'], []),
        }
        for nome, (eras, membros) in artistas.items():
            g = KpopGroup.objects.create(name=nome, color_hex='#7C3AED')
            for e in eras:
                Era.objects.create(group=g, name=e)
            for m in membros:
                GroupMember.objects.create(group=g, name=m)

    def test_monta_todas_as_etapas(self):
        with self.settings(MEDIA_ROOT=self.media):
            gom = construir.criar_gom()
            equipe = construir.criar_equipe(gom)
            joiners = construir.criar_joiners(gom)
            ctx = cenario.montar(gom, equipe, joiners)
            avisos = []
            vida.montar(gom, equipe, joiners, ctx, avisos.append)
        self.assertEqual(avisos, [])
        status = set(CEG.objects.filter(gom=gom).values_list('status', flat=True))
        self.assertEqual(status, {'SCHEDULED', 'OPEN', 'CLOSED', 'COMPLETED', 'POLLING'})
        self.assertEqual(Cobranca.objects.filter(gom=gom, status='INFORMADA').count(), 2)
        self.assertTrue(Repasse.objects.filter(gom=gom, status='AGUARDANDO_GOM').exists())
        self.assertTrue(Conversa.objects.filter(gom=gom).exists())
        # Só o GOM da demo aparece na vitrine.
        self.assertEqual(list(Gom.objects.filter(is_active=True).values_list('slug', flat=True)), ['fake-gom'])
