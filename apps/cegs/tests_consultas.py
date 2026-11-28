"""
Páginas do painel não carregam o catálogo inteiro nem fazem uma consulta por linha (otimização de 2026-11-28).
"""
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext

from apps.cegs.models import CEG, CEGItemDefinition, CEGSet
from apps.groups.models import Era, KpopGroup

User = get_user_model()


class CatalogoNaoVazaTests(TestCase):
    def setUp(self):
        self.staff = User.objects.create_user('staff-c', password='x', is_staff=True)
        self.grupo = KpopGroup.objects.create(name='IVE', slug='ive')
        self.era = Era.objects.create(group=self.grupo, name='Wonderful')
        Era.objects.create(group=self.grupo, name='Switch')
        outro = KpopGroup.objects.create(name='Grupo Sem CEG', slug='sem-ceg')
        Era.objects.create(group=outro, name='Era Fora')
        self.ceg = CEG.objects.create(era=self.era, title='IVE Wonderful POB', slug='ive-wonderful')
        self.client.force_login(self.staff)

    def test_editar_ceg_mostra_so_eras_do_grupo(self):
        res = self.client.get(f'/ceg/{self.ceg.slug}/')
        self.assertContains(res, 'IVE — Switch')
        self.assertNotContains(res, 'Era Fora')

    def test_filtros_da_auditoria_so_com_grupos_do_gom(self):
        res = self.client.get('/auditoria/')
        self.assertContains(res, 'Wonderful')
        self.assertNotContains(res, 'Grupo Sem CEG')
        self.assertNotContains(res, 'Era Fora')


class AlocadorConsultasTests(TestCase):
    def _consultas(self):
        with CaptureQueriesContext(connection) as q:
            self.assertEqual(self.client.get('/cegs/alocar-joiners/').status_code, 200)
        return len(q.captured_queries)

    def _ceg(self, era, n):
        ceg = CEG.objects.create(era=era, title=f'CEG {n}', slug=f'ceg-{n}')
        CEGSet.objects.create(ceg=ceg, set_number=1)
        CEGItemDefinition.objects.create(ceg=ceg, name='PC', order_index=1)

    def test_lista_de_cegs_nao_consulta_por_ceg(self):
        self.client.force_login(User.objects.create_user('staff-a', password='x', is_staff=True))
        era = Era.objects.create(group=KpopGroup.objects.create(name='IVE', slug='ive'), name='Wonderful')
        self._ceg(era, 1)
        uma = self._consultas()
        for n in range(2, 6):
            self._ceg(era, n)
        self.assertEqual(self._consultas(), uma)


class VitrineFormGrupoTests(TestCase):
    """Formulário da Pronta Entrega escolhe o grupo pela busca do catálogo, sem listar o catálogo inteiro."""

    def setUp(self):
        from apps.goms.models import Gom, GomMembership
        self.gom = Gom.objects.create(name='Loja V', slug='loja-v')
        self.editor = User.objects.create_user('vitrine-v', password='x')
        GomMembership.objects.create(user=self.editor, gom=self.gom, role='ADMIN', permissions=['vitrine.editar'])
        KpopGroup.objects.create(name='Grupo Do Catalogo', slug='grupo-cat')
        self.client.force_login(self.editor)

    def test_form_nao_lista_o_catalogo(self):
        res = self.client.get('/vitrine/novo/')
        self.assertEqual(res.status_code, 200)
        self.assertNotContains(res, 'Grupo Do Catalogo')

    def test_quem_edita_vitrine_pode_buscar_grupo(self):
        res = self.client.get('/creations/catalogo/buscar/', {'q': 'catalogo'})
        self.assertEqual(res.status_code, 200)
        self.assertEqual([g['name'] for g in res.json()['grupos']], ['Grupo Do Catalogo'])
