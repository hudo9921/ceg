"""Nota das entregas na página pública da GOM: média com 3 avaliações ou mais, e a GOM pode esconder."""
from django.test import TestCase

from apps.cegs.models import PacoteNacional
from apps.goms.models import Gom
from apps.participants.models import Participant


class NotaDaGomTests(TestCase):
    def setUp(self):
        self.gom = Gom.objects.create(name='Loja N', slug='loja-n')
        self.outra = Gom.objects.create(name='Outra N', slug='outra-n')
        self.ana = Participant.objects.create(name='Ana', whatsapp='5511911110001')

    def _avaliar(self, gom, *notas):
        for n in notas:
            PacoteNacional.objects.create(gom=gom, identificador='', participant=self.ana, feedback_rating=n)

    def test_mostra_media_a_partir_de_3_e_so_da_propria_gom(self):
        self._avaliar(self.gom, 5, 4)
        self._avaliar(self.outra, 1, 1, 1)
        self.assertNotContains(self.client.get('/gom/loja-n/'), 'entregas avaliadas')
        self._avaliar(self.gom, 5)
        res = self.client.get('/gom/loja-n/')
        self.assertContains(res, '3 entregas avaliadas')
        self.assertEqual(round(res.context['nota']['media'], 2), round(14 / 3, 2))

    def test_gom_pode_esconder(self):
        self._avaliar(self.gom, 5, 5, 5)
        Gom.objects.filter(pk=self.gom.pk).update(pagina_mostrar_nota=False)
        self.assertNotContains(self.client.get('/gom/loja-n/'), 'entregas avaliadas')
