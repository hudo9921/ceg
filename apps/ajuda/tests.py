"""Como funciona (público) e problema/sugestão (logado, com limite por dia; só a plataforma lê)."""
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.ajuda.models import Sugestao
from apps.participants.models import Participant

User = get_user_model()


class ComoFuncionaTests(TestCase):
    def test_publica_com_passos_termos_e_perguntas_e_ligada_no_rodape(self):
        res = self.client.get('/como-funciona/')
        for trecho in ('Passo a passo', 'Segundo Zero', 'Minha caixinha', 'Repasse', 'Posso cancelar uma reserva?'):
            self.assertContains(res, trecho)
        self.assertContains(self.client.get('/'), '/como-funciona/')
        self.assertContains(self.client.get('/me/login/'), '/como-funciona/')


@override_settings(STAFF_2FA_REQUIRED=False)
class SugerirTests(TestCase):
    def setUp(self):
        cache.clear()
        self.ana = Participant.objects.create(name='Ana', whatsapp='5511911110001', email='ana@x.com')

    def _entrar(self):
        s = self.client.session; s['participant_id'] = self.ana.pk; s.save()

    def test_visitante_vai_para_o_login(self):
        res = self.client.get('/ajuda/sugerir/?tipo=ideia')
        self.assertEqual(res.status_code, 302)
        self.assertEqual(res['Location'], '/me/login/?next=%2Fajuda%2Fsugerir%2F%3Ftipo%3Dideia')

    def test_joiner_manda_com_a_pagina_de_origem(self):
        self._entrar()
        res = self.client.post('/ajuda/sugerir/', {'tipo': 'problema', 'texto': 'O botão Gerar Pix ficou carregando.',
                                                   'pagina': '/me/?tab=pagar'}, HTTP_USER_AGENT='Teste/1.0')
        self.assertRedirects(res, '/me/?tab=pagar', fetch_redirect_response=False)
        s = Sugestao.objects.get()
        self.assertEqual((s.tipo, s.pagina, s.participant, s.aparelho), ('problema', '/me/?tab=pagar', self.ana, 'Teste/1.0'))

    def test_pagina_externa_nao_vira_redirecionamento(self):
        self._entrar()
        res = self.client.post('/ajuda/sugerir/', {'tipo': 'ideia', 'texto': 'Filtro por integrante, por favor.',
                                                   'pagina': 'https://malicioso.example/'})
        self.assertRedirects(res, '/', fetch_redirect_response=False)
        self.assertEqual(Sugestao.objects.get().pagina, '')

    def test_texto_curto_e_limite_por_dia(self):
        self._entrar()
        self.assertContains(self.client.post('/ajuda/sugerir/', {'tipo': 'ideia', 'texto': 'oi'}), 'Conte um pouco mais', status_code=400)
        for _ in range(12):
            self.client.post('/ajuda/sugerir/', {'tipo': 'ideia', 'texto': 'Uma ideia comprida o bastante.'})
        self.assertEqual(Sugestao.objects.count(), 10)

    def test_so_a_plataforma_le_e_muda_a_situacao(self):
        s = Sugestao.objects.create(tipo='ideia', texto='Modo escuro mais escuro.', participant=self.ana)
        equipe = User.objects.create_user('equipe-s', password='x', is_staff=True)
        self.client.force_login(equipe)
        self.assertEqual(self.client.get('/plataforma/sugestoes/').status_code, 403)
        self.assertEqual(self.client.post(f'/plataforma/sugestoes/{s.pk}/', {'situacao': 'feita'}).status_code, 403)
        root = User.objects.create_superuser('root-s', 'r@x.com', 'x')
        self.client.force_login(root)
        self.assertContains(self.client.get('/plataforma/sugestoes/'), 'Modo escuro mais escuro.')
        self.client.post(f'/plataforma/sugestoes/{s.pk}/', {'situacao': 'feita', 'voltar': 'nova'})
        s.refresh_from_db()
        self.assertEqual(s.situacao, 'feita')
