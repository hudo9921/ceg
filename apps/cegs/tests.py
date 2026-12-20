import json
import threading
from decimal import Decimal
from django.test import TestCase, TransactionTestCase, Client
from django.core.cache import cache
from django.utils import timezone
from datetime import timedelta
from django.contrib.auth.models import User
from apps.groups.models import KpopGroup, Era
from apps.cegs.models import CEG, CEGItemDefinition, CEGSet, ItemSlot, ClaimAttemptLog
from apps.cegs.services import ClaimService, CEGNotOpenYetError, SlotUnavailableError, LAST_CLAIM_DISPUTES
from apps.participants.models import Participant, Claim
from apps.auth_otp.services import OTPService
from apps.analytics.services import AnalyticsService
from apps.participants.testing import conta_de_teste


def _real_png_bytes():
    """PNG válido gerado pelo Pillow (uploads inválidos agora são recusados)."""
    import io
    from PIL import Image
    buf = io.BytesIO()
    Image.new('RGB', (8, 8), 'pink').save(buf, format='PNG')
    return buf.getvalue()



class CEGConcurrencyAndStandbyTests(TransactionTestCase):
    def setUp(self):
        ClaimService.reset_in_memory_counters()
        self.group = KpopGroup.objects.create(name='Test Group', slug='test-group')
        self.era = Era.objects.create(group=self.group, name='Test Era', slug='test-era')

        # CEG Aberta
        self.open_ceg = CEG.objects.create(
            era=self.era,
            title='CEG Open Test',
            slug='ceg-open-test',
            status=CEG.Status.OPEN,
            opens_at=timezone.now() - timedelta(hours=1),
            pix_key='pix@test.com'
        )
        self.item_def = CEGItemDefinition.objects.create(
            ceg=self.open_ceg,
            name='Photocard Leader',
            member_name='Leader',
            default_price=50.00
        )
        self.cset = CEGSet.objects.create(ceg=self.open_ceg, set_number=1)
        self.cset.generate_slots()
        self.slot = self.cset.slots.first()

        # CEG em Standby (futura)
        self.future_ceg = CEG.objects.create(
            era=self.era,
            title='CEG Future Test',
            slug='ceg-future-test',
            status=CEG.Status.SCHEDULED,
            opens_at=timezone.now() + timedelta(hours=2),
            pix_key='pix@test.com'
        )
        self.future_item_def = CEGItemDefinition.objects.create(
            ceg=self.future_ceg,
            name='Photocard Future',
            member_name='Maknae',
            default_price=40.00
        )
        self.future_set = CEGSet.objects.create(ceg=self.future_ceg, set_number=1)
        self.future_set.generate_slots()
        self.future_slot = self.future_set.slots.first()

    def test_standby_prevents_claim_before_opening(self):
        """Verifica que o backend bloqueia qualquer claim feito antes de opens_at"""
        with self.assertRaises(CEGNotOpenYetError):
            ClaimService.claim_slot(
                slot_id=self.future_slot.id,
                name='User Antecipado',
                phone='5511999990001', participant=conta_de_teste(phone='5511999990001', name='User Antecipado')
            )

    def test_successful_single_claim(self):
        """Verifica que um claim normal no slot disponível é concluído com sucesso"""
        claim = ClaimService.claim_slot(
            slot_id=self.slot.id,
            name='Beatriz Kpop',
            phone='5511988887777',
            social_handle='@biakpop',
            username='Bia', participant=conta_de_teste(phone='5511988887777', name='Beatriz Kpop', social_handle='@biakpop', username='Bia')
        )
        self.assertIsNotNone(claim)
        self.assertEqual(claim.status, Claim.Status.PENDING)
        self.assertEqual(claim.total_price, 50.00)
        self.assertEqual(claim.participant.whatsapp, '5511988887777')
        self.assertEqual(claim.participant.name, 'Beatriz Kpop')
        self.assertEqual(claim.participant.username, 'Bia')
        self.assertEqual(claim.participant.display_name, 'Bia')

        # Slot deve estar RESERVED
        self.slot.refresh_from_db()
        self.assertEqual(self.slot.status, ItemSlot.Status.RESERVED)
        self.assertEqual(self.slot.claimed_by.name, 'Beatriz Kpop')
        self.assertEqual(self.slot.claimed_by.display_name, 'Bia')

        # Marca como pago e verifica atualização
        claim.mark_as_paid()
        self.assertEqual(claim.status, Claim.Status.PAID)
        self.slot.refresh_from_db()
        self.assertEqual(self.slot.status, ItemSlot.Status.PAID)

    def test_concurrency_race_condition(self):
        """
        Simula múltiplos participantes disputando o MESMO slot no milissegundo zero.
        Apenas 1 DEVE vencer e o outro DEVE receber erro de contenção/indisponibilidade.
        """
        results = []
        errors = []

        from django.db import connection
        def attempt_claim(user_idx):
            try:
                c = ClaimService.claim_slot(
                    slot_id=self.slot.id,
                    name=f'User {user_idx}',
                    phone=f'551199999000{user_idx}',
                    social_handle=f'@user{user_idx}', participant=conta_de_teste(phone=f'551199999000{user_idx}', name=f'User {user_idx}', social_handle=f'@user{user_idx}')
                )
                results.append(c)
            except Exception as e:
                errors.append(e)
            finally:
                connection.close()

        # Dispara 2 threads concorrentes para o mesmo slot físico
        threads = [threading.Thread(target=attempt_claim, args=(i,)) for i in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        self.assertEqual(len(results), 1, f"Exatamente 1 participante deve conseguir reservar o slot. Erros: {errors}")
        self.assertEqual(len(errors), 1, "O outro deve ter recebido erro de slot indisponível.")
        self.assertIsInstance(errors[0], SlotUnavailableError)

        # Valida que os logs em memória registraram a ordem de claim
        disputes = [d for d in LAST_CLAIM_DISPUTES if d['slot_id'] == self.slot.id]
        self.assertGreaterEqual(len(disputes), 2)
        winner_dispute = [d for d in disputes if d['won'] is True]
        loser_dispute = [d for d in disputes if d['won'] is False]
        self.assertEqual(len(winner_dispute), 1)
        self.assertGreaterEqual(len(loser_dispute), 1)

    def test_claim_order_logging_sequence(self):
        """
        Verifica a atribuição sequencial da ordem de chegada (1º lugar, 2º lugar, 3º lugar)
        e a persistência dos logs no modelo ClaimAttemptLog.
        """
        item_def2 = CEGItemDefinition.objects.create(
            ceg=self.open_ceg,
            name='Photocard Visual',
            member_name='Visual',
            default_price=45.00
        )
        slot2 = self.cset.slots.create(
            item_definition=item_def2,
            price=45.00,
            status=ItemSlot.Status.AVAILABLE
        )

        # 1ª tentativa: Vencedor
        claim1 = ClaimService.claim_slot(
            slot_id=slot2.id,
            name='Participante Primeiro',
            phone='5511911111111',
            social_handle='@primeiro', participant=conta_de_teste(phone='5511911111111', name='Participante Primeiro', social_handle='@primeiro')
        )
        self.assertIsNotNone(claim1)

        # 2ª tentativa: Perde a disputa
        with self.assertRaises(SlotUnavailableError):
            ClaimService.claim_slot(
                slot_id=slot2.id,
                name='Participante Segundo',
                phone='5511922222222',
                social_handle='@segundo', participant=conta_de_teste(phone='5511922222222', name='Participante Segundo', social_handle='@segundo')
            )

        # 3ª tentativa: Também perde a disputa
        with self.assertRaises(SlotUnavailableError):
            ClaimService.claim_slot(
                slot_id=slot2.id,
                name='Participante Terceiro',
                phone='5511933333333',
                social_handle='@terceiro', participant=conta_de_teste(phone='5511933333333', name='Participante Terceiro', social_handle='@terceiro')
            )

        # Consulta o histórico ordenado gravado no banco
        logs = ClaimService.get_slot_dispute_history(slot2.id)
        self.assertEqual(logs.count(), 3)

        first = logs[0]
        self.assertEqual(first.attempt_number, 1)
        self.assertEqual(first.participant_name, 'Participante Primeiro')
        self.assertEqual(first.result, ClaimAttemptLog.Result.SUCCESS)

        second = logs[1]
        self.assertEqual(second.attempt_number, 2)
        self.assertEqual(second.participant_name, 'Participante Segundo')
        self.assertIn(second.result, (ClaimAttemptLog.Result.LOST_RACE, ClaimAttemptLog.Result.WAITING_LIST))

        third = logs[2]
        self.assertEqual(third.attempt_number, 3)
        self.assertEqual(third.participant_name, 'Participante Terceiro')
        self.assertIn(third.result, (ClaimAttemptLog.Result.LOST_RACE, ClaimAttemptLog.Result.WAITING_LIST))


class OTPServiceTests(TestCase):
    def test_otp_send_and_verify_cycle(self):
        phone = '5511987654321'
        success, msg, dev_code = OTPService.send_otp(phone)
        self.assertTrue(success)
        self.assertIsNotNone(dev_code)
        self.assertEqual(len(dev_code), 6)

        # Tentativa com código incorreto
        v_success, v_msg, p = OTPService.verify_otp(phone, '000000')
        self.assertFalse(v_success)
        self.assertIsNone(p)

        # Tentativa com o código correto
        v_success, v_msg, p = OTPService.verify_otp(phone, dev_code)
        self.assertTrue(v_success)
        self.assertIsNotNone(p)
        self.assertEqual(p.whatsapp, phone)

        # Tentar reutilizar o mesmo código já usado deve falhar
        v_success2, v_msg2, _ = OTPService.verify_otp(phone, dev_code)
        self.assertFalse(v_success2)


class ViewsAndAnalyticsIntegrationTests(TestCase):
    def setUp(self):
        cache.clear()
        self.client = Client()
        self.group = KpopGroup.objects.create(name='tripleS', slug='triples')
        self.era = Era.objects.create(group=self.group, name='ASSEMBLE24', slug='assemble24')
        self.ceg = CEG.objects.create(
            era=self.era,
            title='CEG tripleS Test',
            slug='ceg-triples-test',
            status=CEG.Status.OPEN,
            opens_at=timezone.now() - timedelta(hours=1),
            pix_key='triples@pix.com'
        )
        self.item1 = CEGItemDefinition.objects.create(
            ceg=self.ceg,
            name='Photocard Seoyeon',
            member_name='Seoyeon',
            default_price=35.00,
            order_index=1
        )
        self.item2 = CEGItemDefinition.objects.create(
            ceg=self.ceg,
            name='Photocard Hyerin',
            member_name='Hyerin',
            default_price=35.00,
            order_index=2
        )
        self.set1 = CEGSet.objects.create(ceg=self.ceg, set_number=1)
        self.set1.generate_slots()

    def test_home_page_renders_ok(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'CEG tripleS Test')

    def test_ceg_detail_page_renders_ok(self):
        response = self.client.get(f'/ceg/{self.ceg.slug}/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Photocard Seoyeon')
        self.assertContains(response, 'Photocard Hyerin')

    def test_claim_flow_via_post_and_my_claims(self):
        participant = Participant.objects.create(
            name='Mariana Souza',
            username='Mari',
            whatsapp='5511944445555',
            social_handle='@mari_kpop'
        )
        session = self.client.session
        session['participant_id'] = participant.id
        session.save()

        slot = self.set1.slots.first()
        post_data = {
            'name': 'Mariana Souza',
            'whatsapp': '5511944445555',
            'social_handle': '@mari_kpop',
            'notes': 'Por favor caprichar no toploader!'
        }
        response = self.client.post(f'/slots/{slot.id}/claim/', data=post_data, follow=True)
        self.assertEqual(response.status_code, 200)

        # Verifica que o slot agora está reservado
        slot.refresh_from_db()
        self.assertEqual(slot.status, ItemSlot.Status.RESERVED)
        self.assertEqual(slot.claimed_by.name, 'Mariana Souza')

        # Como a sessão está ativa, acessar /me/ deve listar o claim
        me_response = self.client.get('/me/')
        self.assertEqual(me_response.status_code, 200)
        self.assertContains(me_response, 'Mariana Souza')
        self.assertContains(me_response, 'Photocard Seoyeon')
        self.assertContains(me_response, 'triples@pix.com')

    def test_unauthenticated_claim_redirects_to_login(self):
        """Usuário anônimo/não autenticado deve ser redirecionado para a tela de login OTP"""
        slot = self.set1.slots.first()
        response = self.client.post(f'/slots/{slot.id}/claim/', data={'name': 'Anonimo'})
        self.assertEqual(response.status_code, 302)
        self.assertIn(f'/me/login/?next=/ceg/{self.ceg.slug}/', response.url)

        # Via AJAX deve retornar 401 JSON com requires_auth=True
        ajax_response = self.client.post(
            f'/slots/{slot.id}/claim/',
            data={'name': 'Anonimo'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assertEqual(ajax_response.status_code, 401)
        data = ajax_response.json()
        self.assertTrue(data.get('requires_auth'))
        self.assertEqual(data.get('redirect_url'), f'/me/login/?next=/ceg/{self.ceg.slug}/')

        # O slot deve continuar disponível
        slot.refresh_from_db()
        self.assertEqual(slot.status, ItemSlot.Status.AVAILABLE)

    def test_authenticated_participant_auto_fills_missing_fields(self):
        """Participante logado tem seus dados (nome, username, whatsapp, etc.) reaproveitados"""
        participant = Participant.objects.create(
            name='Camila Mendes',
            username='Mimi',
            whatsapp='5511977778888',
            social_handle='@mimi_kpop'
        )
        session = self.client.session
        session['participant_id'] = participant.id
        session.save()

        slot = self.set1.slots.first()
        # Envia apenas as observações, os campos essenciais devem cair no fallback do participante logado
        response = self.client.post(f'/slots/{slot.id}/claim/', data={'notes': 'Toploader rosa'}, follow=True)
        self.assertEqual(response.status_code, 200)

        slot.refresh_from_db()
        self.assertEqual(slot.status, ItemSlot.Status.RESERVED)
        self.assertEqual(slot.claimed_by.id, participant.id)
        self.assertEqual(slot.claimed_by.name, 'Camila Mendes')
        self.assertEqual(slot.claimed_by.username, 'Mimi')
        self.assertEqual(slot.claimed_by.whatsapp, '5511977778888')

    def test_admin_can_view_participants_and_claim_on_behalf(self):
        """Administrador vê lista de participantes cadastrados e pode reservar em nome de um participante"""
        admin_user = User.objects.create_superuser(
            username='admin_test',
            email='admin@test.com',
            password='password123'
        )
        participant = Participant.objects.create(
            name='Lucas Silva',
            username='Lukinha',
            whatsapp='5511966667777',
            social_handle='@luks'
        )

        self.client.force_login(admin_user)

        # 1. Página de detalhe da CEG deve carregar os participantes para o dropdown do admin
        ceg_resp = self.client.get(f'/ceg/{self.ceg.slug}/')
        self.assertEqual(ceg_resp.status_code, 200)
        self.assertIn('all_participants', ceg_resp.context)
        self.assertEqual(len(ceg_resp.context['all_participants']), 1)
        self.assertEqual(ceg_resp.context['all_participants'][0]['name'], 'Lucas Silva')
        self.assertContains(ceg_resp, 'Modo Organizador (Admin)')
        self.assertContains(ceg_resp, 'Selecione um participante cadastrado')

        # 2. Admin reserva slot em nome do Lucas
        slot = self.set1.slots.first()
        claim_data = {
            'name': participant.name,
            'username': participant.username,
            'whatsapp': participant.whatsapp,
            'social_handle': participant.social_handle,
            'notes': 'Reserva efetuada pelo adm'
        }
        response = self.client.post(f'/slots/{slot.id}/claim/', data=claim_data, follow=True)
        self.assertEqual(response.status_code, 200)

        slot.refresh_from_db()
        self.assertEqual(slot.status, ItemSlot.Status.RESERVED)
        self.assertEqual(slot.claimed_by.id, participant.id)
        self.assertEqual(slot.claimed_by.name, 'Lucas Silva')

        # A sessão do admin NÃO deve ser corrompida com participant_id
        self.assertIsNone(self.client.session.get('participant_id'))

    def test_analytics_metrics_calculations(self):
        # Cria um claim e marca como pago
        slot = self.set1.slots.first()
        claim = ClaimService.claim_slot(
            slot_id=slot.id,
            name='Teste Analitica',
            phone='5511999991234', participant=conta_de_teste(phone='5511999991234', name='Teste Analitica')
        )
        claim.mark_as_paid()

        summary = AnalyticsService.get_summary_metrics()
        self.assertGreater(summary['total_paid'], 0)
        self.assertEqual(summary['total_participants'], 1)

        members = AnalyticsService.get_member_popularity()
        self.assertGreater(len(members), 0)
        self.assertEqual(members[0]['member_name'], 'Seoyeon')

        sets_near = AnalyticsService.get_sets_near_completion()
        self.assertEqual(len(sets_near), 1)
        self.assertEqual(sets_near[0]['set_number'], 1)

        # Testa visualização do dashboard de analítica e novos módulos
        admin_user = User.objects.create_superuser(
            username='admin_analytics',
            email='admin_analytics@test.com',
            password='password123'
        )
        self.client.force_login(admin_user)

        response = self.client.get('/analytics/dashboard/')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Seoyeon')
        self.assertContains(response, 'ASSEMBLE24')

        res_cegs = self.client.get('/analytics/cegs/')
        self.assertEqual(res_cegs.status_code, 200)
        self.assertContains(res_cegs, 'ASSEMBLE24')

        res_vendas = self.client.get('/analytics/vendas/')
        self.assertEqual(res_vendas.status_code, 200)
        self.assertContains(res_vendas, 'Seoyeon')

    def test_home_auto_promotes_scheduled_ceg_and_provides_group_filters(self):
        """Verifica que CEGs com opens_at no passado são promovidas automaticamente para OPEN e agrupadas nos filtros da Home"""
        # Cria uma CEG com status SCHEDULED, mas cujo horário de abertura já passou (como ocorreu na foto)
        group2 = KpopGroup.objects.create(name='NewJeans', slug='newjeans-test')
        era2 = Era.objects.create(group=group2, name='How Sweet', slug='how-sweet-test')
        expired_scheduled_ceg = CEG.objects.create(
            era=era2,
            title='CEG NewJeans Passada',
            slug='ceg-newjeans-passada',
            status=CEG.Status.SCHEDULED,
            opens_at=timezone.now() - timedelta(minutes=10),
            pix_key='newjeans@pix.com'
        )
        item_nj = CEGItemDefinition.objects.create(ceg=expired_scheduled_ceg, name='PC Hanni', member_name='Hanni', default_price=30.00)
        set_nj = CEGSet.objects.create(ceg=expired_scheduled_ceg, set_number=1)
        ItemSlot.objects.create(set=set_nj, item_definition=item_nj, status=ItemSlot.Status.AVAILABLE, price=30.00)

        # Ao acessar a Home, a CEG deve ser promovida para OPEN
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)

        expired_scheduled_ceg.refresh_from_db()
        self.assertEqual(expired_scheduled_ceg.status, CEG.Status.OPEN)

        # O HTML deve conter os botões de filtro para os grupos com CEGs abertas
        self.assertContains(response, 'Filtrar Grupo:')
        self.assertContains(response, 'tripleS')
        self.assertContains(response, 'NewJeans')

    def test_home_status_transition_throttled_by_cache(self):
        """Verifica que a sincronização automática de status é throttled por cache para poupar o banco"""
        cache.clear()

        # 1. Primeiro request preenche o throttle no cache
        res1 = self.client.get('/')
        self.assertEqual(res1.status_code, 200)
        self.assertTrue(cache.get('home_ceg_status_sync_throttle'))

        # 2. Cria uma nova CEG com opens_at no passado
        group_throttle = KpopGroup.objects.create(name='aespa', slug='aespa-test')
        era_throttle = Era.objects.create(group=group_throttle, name='Supernova', slug='supernova-test')
        ceg_throttle = CEG.objects.create(
            era=era_throttle,
            title='CEG aespa Passada',
            slug='ceg-aespa-passada',
            status=CEG.Status.SCHEDULED,
            opens_at=timezone.now() - timedelta(minutes=5),
            pix_key='aespa@pix.com'
        )

        # 3. Segundo request com o cache ativo: não executa a query de UPDATE
        res2 = self.client.get('/')
        self.assertEqual(res2.status_code, 200)
        ceg_throttle.refresh_from_db()
        self.assertEqual(ceg_throttle.status, CEG.Status.SCHEDULED)

        # 4. Limpando o cache (simulando expiração dos 30s): a virada é executada
        cache.delete('home_ceg_status_sync_throttle')
        res3 = self.client.get('/')
        self.assertEqual(res3.status_code, 200)
        ceg_throttle.refresh_from_db()
        self.assertEqual(ceg_throttle.status, CEG.Status.OPEN)


class CreationsHubIntegrationTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_superuser(
            username='organizador',
            email='organizador@ceg.com',
            password='password123'
        )
        self.regular_user = User.objects.create_user(
            username='colecionador',
            email='colecionador@ceg.com',
            password='password123'
        )
        self.group = KpopGroup.objects.create(name='TWICE', slug='twice')
        self.era = Era.objects.create(group=self.group, name='With YOU-th', slug='with-you-th')

    def test_creations_hub_requires_staff_access(self):
        # Usuário anônimo deve ser redirecionado para o login admin
        resp_anon = self.client.get('/creations/')
        self.assertEqual(resp_anon.status_code, 302)
        self.assertIn('/entrar/?next=/creations/', resp_anon.url)

        # Usuário logado comum sem is_staff também é redirecionado
        self.client.force_login(self.regular_user)
        resp_reg = self.client.get('/creations/')
        self.assertEqual(resp_reg.status_code, 403)

        # Usuário staff acessa perfeitamente
        self.client.force_login(self.admin_user)
        resp_admin = self.client.get('/creations/')
        self.assertEqual(resp_admin.status_code, 200)
        self.assertContains(resp_admin, 'Hub de Criações')
        self.assertContains(resp_admin, 'Cadastrar CEG Nova')
        self.assertContains(resp_admin, 'Cadastrar Grupo Novo')
        self.assertContains(resp_admin, 'Cadastrar Era Nova')
        self.assertContains(resp_admin, 'Adicionar Novo Set')

    def test_creations_hub_serializes_group_members_for_auto_populate(self):
        from apps.groups.models import GroupMember
        GroupMember.objects.create(group=self.group, name='Nayeon', order=1)
        GroupMember.objects.create(group=self.group, name='Jeongyeon', order=2)
        GroupMember.objects.create(group=self.group, name='Momo', order=3)

        self.client.force_login(self.admin_user)
        resp = self.client.get('/creations/')
        self.assertEqual(resp.status_code, 200)

        # O JSON de grupos deve incluir os integrantes ordenados
        self.assertContains(resp, 'Nayeon')
        self.assertContains(resp, 'Jeongyeon')
        self.assertContains(resp, 'Momo')
        self.assertContains(resp, 'Regulares')
        self.assertContains(resp, 'Broadcast')

    def test_create_group_via_post(self):
        self.client.force_login(self.admin_user)
        post_data = {
            'name': 'LE SSERAFIM',
            'image_url': 'https://example.com/lesserafim.jpg',
            'description': 'Grupo da Source Music com 5 integrantes.'
        }
        response = self.client.post('/creations/group/create/', data=post_data, follow=True)
        self.assertEqual(response.status_code, 200)

        # Grupo criado no banco
        group = KpopGroup.objects.get(name='LE SSERAFIM')
        self.assertEqual(group.slug, 'le-sserafim')
        self.assertContains(response, 'LE SSERAFIM')

    def test_create_era_via_post(self):
        self.client.force_login(self.admin_user)
        post_data = {
            'group_id': self.group.id,
            'name': 'READY TO BE',
            'release_date': '2023-03-10',
            'description': '12º Mini Álbum com o single SET ME FREE'
        }
        response = self.client.post('/creations/era/create/', data=post_data, follow=True)
        self.assertEqual(response.status_code, 200)

        # Era criada vinculada ao TWICE
        era = Era.objects.get(group=self.group, name='READY TO BE')
        self.assertEqual(era.slug, 'ready-to-be')
        self.assertContains(response, 'READY TO BE')

    def test_create_ceg_complete_with_items_and_slots(self):
        self.client.force_login(self.admin_user)

        import json
        items_payload = [
            {'name': 'Photocard POB Nayeon', 'member_name': 'Nayeon', 'item_type': 'PHOTOCARD', 'default_price': '45.00'},
            {'name': 'Photocard POB Momo', 'member_name': 'Momo', 'item_type': 'PHOTOCARD', 'default_price': '45.00'},
            {'name': 'Photocard POB Sana', 'member_name': 'Sana', 'item_type': 'PHOTOCARD', 'default_price': '45.00'},
            {'name': 'Álbum Selado', 'member_name': '', 'item_type': 'ALBUM', 'default_price': '120.00'},
        ]

        post_data = {
            'era_id': self.era.id,
            'title': 'CEG TWICE With YOU-th - Digipack Split',
            'status': 'OPEN',
            'pix_key': 'twice@pix.com',
            'pix_instructions': 'Enviar comprovante com @ no WhatsApp',
            'description': 'Frete internacional incluso. Envio com toploader.',
            'initial_sets_count': '2',
            'items_json': json.dumps(items_payload),
        }

        response = self.client.post('/creations/ceg/create/', data=post_data, follow=True)
        self.assertEqual(response.status_code, 200)

        # Valida que a CEG foi criada no banco
        ceg = CEG.objects.get(title='CEG TWICE With YOU-th - Digipack Split')
        self.assertEqual(ceg.era, self.era)
        self.assertEqual(ceg.status, CEG.Status.OPEN)
        self.assertEqual(ceg.pix_key, 'twice@pix.com')

        # Valida que as 4 definições de itens foram criadas
        self.assertEqual(ceg.item_definitions.count(), 4)
        item_names = set(ceg.item_definitions.values_list('name', flat=True))
        self.assertIn('Photocard POB Nayeon', item_names)
        self.assertIn('Álbum Selado', item_names)

        # Valida que os 2 Sets foram gerados (Set #1 e Set #2)
        self.assertEqual(ceg.sets.count(), 2)
        set1 = ceg.sets.get(set_number=1)
        set2 = ceg.sets.get(set_number=2)

        # Cada Set deve conter 4 slots físicos (total de 8 slots na CEG)
        self.assertEqual(set1.slots.count(), 4)
        self.assertEqual(set2.slots.count(), 4)
        self.assertTrue(all(slot.status == ItemSlot.Status.AVAILABLE for slot in set1.slots.all()))

        # A resposta redireciona para a página da CEG exibindo os itens
        self.assertContains(response, 'CEG TWICE With YOU-th - Digipack Split')
        self.assertContains(response, 'Photocard POB Nayeon')
        self.assertContains(response, 'Photocard POB Momo')

    def test_create_ceg_with_banner_image_and_detail_header(self):
        self.client.force_login(self.admin_user)
        import json
        from django.urls import reverse
        from django.core.files.uploadedfile import SimpleUploadedFile

        tiny_png = _real_png_bytes()
        uploaded_banner = SimpleUploadedFile("ceg_header.png", tiny_png, content_type="image/png")

        post_data = {
            'era_id': self.era.id,
            'title': 'CEG TWICE Header Test',
            'status': 'OPEN',
            'initial_sets_count': '1',
            'banner_file': uploaded_banner,
            'items_json': json.dumps([
                {'name': 'Photocard Nayeon', 'member_name': 'Nayeon', 'item_type': 'PHOTOCARD', 'default_price': '45.00'}
            ]),
        }

        response = self.client.post('/creations/ceg/create/', data=post_data, follow=True)
        self.assertEqual(response.status_code, 200)

        ceg = CEG.objects.get(title='CEG TWICE Header Test')
        self.assertTrue('cegs/banners/' in ceg.banner_url)

        # Acessa a página específica da CEG e valida que a foto aparece no header
        detail_response = self.client.get(reverse('ceg_detail', kwargs={'slug': ceg.slug}))
        self.assertEqual(detail_response.status_code, 200)
        self.assertContains(detail_response, ceg.banner_url)

    def test_create_ceg_with_base64_banner(self):
        self.client.force_login(self.admin_user)
        import json
        from django.urls import reverse

        dummy_b64 = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII="
        post_data = {
            'era_id': self.era.id,
            'title': 'CEG TWICE Base64 Banner Test',
            'status': 'OPEN',
            'initial_sets_count': '1',
            'banner_base64': dummy_b64,
            'items_json': json.dumps([
                {'name': 'Photocard Momo', 'member_name': 'Momo', 'item_type': 'PHOTOCARD', 'default_price': '45.00'}
            ]),
        }

        response = self.client.post('/creations/ceg/create/', data=post_data, follow=True)
        self.assertEqual(response.status_code, 200)

        ceg = CEG.objects.get(title='CEG TWICE Base64 Banner Test')
        self.assertTrue('cegs/banners/' in ceg.banner_url)

        detail_response = self.client.get(reverse('ceg_detail', kwargs={'slug': ceg.slug}))
        self.assertContains(detail_response, ceg.banner_url)

    def test_ceg_detail_falls_back_to_era_banner(self):
        from django.urls import reverse
        self.era.banner_url = "https://example.com/era_banner_default.jpg"
        self.era.save()

        ceg = CEG.objects.create(
            era=self.era,
            title='CEG Without Custom Banner',
            slug='ceg-without-custom-banner',
            status=CEG.Status.OPEN,
            banner_url=''
        )

        detail_response = self.client.get(reverse('ceg_detail', kwargs={'slug': ceg.slug}))
        self.assertEqual(detail_response.status_code, 200)
        self.assertContains(detail_response, "https://example.com/era_banner_default.jpg")

    def test_create_ceg_with_sub_categories_and_types(self):
        self.client.force_login(self.admin_user)

        import json
        items_payload = [
            {'name': 'Photocard Regular Nayeon', 'member_name': 'Nayeon', 'item_type': 'PHOTOCARD', 'sub_category': 'Regulares', 'default_price': '35.00'},
            {'name': 'Photocard POB Momo', 'member_name': 'Momo', 'item_type': 'PHOTOCARD', 'sub_category': 'Pob', 'default_price': '45.00'},
            {'name': 'Photocard LD Sana', 'member_name': 'Sana', 'item_type': 'PHOTOCARD', 'sub_category': 'LD', 'default_price': '50.00'},
            {'name': 'Photocard VCE Jihyo', 'member_name': 'Jihyo', 'item_type': 'PHOTOCARD', 'sub_category': 'VCE', 'default_price': '55.00'},
            {'name': 'Photocard Broadcast Mina', 'member_name': 'Mina', 'item_type': 'PHOTOCARD', 'sub_category': 'Broadcast', 'default_price': '90.00'},
        ]

        post_data = {
            'era_id': self.era.id,
            'title': 'CEG TWICE Subcategories Test',
            'status': 'OPEN',
            'pix_key': 'twice@pix.com',
            'items_json': json.dumps(items_payload),
        }

        response = self.client.post('/creations/ceg/create/', data=post_data, follow=True)
        self.assertEqual(response.status_code, 200)

        ceg = CEG.objects.get(title='CEG TWICE Subcategories Test')
        self.assertEqual(ceg.item_definitions.count(), 5)

        sub_categories = {item.member_name: item.sub_category for item in ceg.item_definitions.all()}
        self.assertEqual(sub_categories['Nayeon'], 'Regulares')
        self.assertEqual(sub_categories['Momo'], 'Pob')
        self.assertEqual(sub_categories['Sana'], 'LD')
        self.assertEqual(sub_categories['Jihyo'], 'VCE')
        self.assertEqual(sub_categories['Mina'], 'Broadcast')

    def test_create_set_for_existing_ceg(self):
        self.client.force_login(self.admin_user)

        # Cria uma CEG com 2 itens
        ceg = CEG.objects.create(
            era=self.era,
            title='CEG Existente Teste',
            slug='ceg-existente-teste',
            status=CEG.Status.OPEN,
            pix_key='pix@test.com'
        )
        item1 = CEGItemDefinition.objects.create(ceg=ceg, name='Photocard Jihyo', default_price=40.00)
        item2 = CEGItemDefinition.objects.create(ceg=ceg, name='Photocard Mina', default_price=40.00)
        set1 = CEGSet.objects.create(ceg=ceg, set_number=1)
        set1.generate_slots()
        self.assertEqual(set1.slots.count(), 2)

        # Adiciona o Set #2 via POST
        post_data = {
            'ceg_id': ceg.id,
            'set_number': '2',
            'notes': 'Set 2 Adicional',
            'is_active': 'on'
        }
        response = self.client.post('/creations/set/create/', data=post_data, follow=True)
        self.assertEqual(response.status_code, 200)

        # Set #2 deve estar criado com os 2 slots físicos gerados automaticamente
        self.assertEqual(ceg.sets.count(), 2)
        set2 = ceg.sets.get(set_number=2)
        self.assertEqual(set2.slots.count(), 2)
        self.assertEqual(set2.notes, 'Set 2 Adicional')

    def test_create_ceg_with_pre_assigned_participant(self):
        """Valida que o admin pode pré-reservar slots para participantes pré-existentes na abertura da CEG"""
        self.client.force_login(self.admin_user)
        participant = Participant.objects.create(
            name='Beatriz VIP',
            username='BiaVIP',
            whatsapp='5511999998888',
            social_handle='@biavip'
        )

        import json
        items_payload = [
            {
                'name': 'Photocard VIP Nayeon',
                'member_name': 'Nayeon',
                'item_type': 'PHOTOCARD',
                'default_price': '50.00',
                'participant_id': str(participant.id)  # Pré-reservado para a Beatriz
            },
            {
                'name': 'Photocard Aberto Momo',
                'member_name': 'Momo',
                'item_type': 'PHOTOCARD',
                'default_price': '50.00',
                'participant_id': ''  # Aberto para claim geral
            }
        ]

        post_data = {
            'era_id': self.era.id,
            'title': 'CEG TWICE Com Pré-Reserva VIP',
            'status': 'OPEN',
            'pix_key': 'twice@pix.com',
            'initial_sets_count': '1',
            'items_json': json.dumps(items_payload),
        }

        response = self.client.post('/creations/ceg/create/', data=post_data, follow=True)
        self.assertEqual(response.status_code, 200)

        ceg = CEG.objects.get(title='CEG TWICE Com Pré-Reserva VIP')
        set1 = ceg.sets.get(set_number=1)

        # O slot da Nayeon deve nascer RESERVADO para Beatriz
        slot_vip = set1.slots.get(item_definition__name='Photocard VIP Nayeon')
        self.assertEqual(slot_vip.status, ItemSlot.Status.RESERVED)
        self.assertEqual(slot_vip.claimed_by, participant)

        # O slot da Momo deve nascer AVAILABLE (livre)
        slot_livre = set1.slots.get(item_definition__name='Photocard Aberto Momo')
        self.assertEqual(slot_livre.status, ItemSlot.Status.AVAILABLE)
        self.assertIsNone(slot_livre.claimed_by)

        # Deve existir um Claim registrado para a Beatriz
        self.assertTrue(Claim.objects.filter(slot=slot_vip, participant=participant).exists())


class CEGFeesAndPaymentToggleTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_superuser(
            username='admin_test',
            email='admin@test.com',
            password='password123'
        )
        self.group = KpopGroup.objects.create(name='LE SSERAFIM', slug='le-sserafim')
        self.era = Era.objects.create(group=self.group, name='Crazy', slug='crazy')
        self.ceg = CEG.objects.create(
            era=self.era,
            title='CEG LE SSERAFIM Crazy Test',
            slug='ceg-le-sserafim-crazy-test',
            status=CEG.Status.OPEN,
            pix_key='val@pix.com'
        )
        self.item_def = CEGItemDefinition.objects.create(
            ceg=self.ceg,
            name='Photocard Chaewon',
            member_name='Chaewon',
            default_price=45.00
        )
        self.cset = CEGSet.objects.create(ceg=self.ceg, set_number=1)
        self.cset.generate_slots()
        self.slot = self.cset.slots.first()
        self.participant = Participant.objects.create(
            name='Deborah Silva',
            whatsapp='5562920058172',
            social_handle='@deborah'
        )

    def test_ceg_fee_fields_default_and_update(self):
        """Verifica que frete_inter e taxa_aduaneira começam nulos e podem ser atualizados."""
        self.assertIsNone(self.ceg.frete_inter)
        self.assertIsNone(self.ceg.taxa_aduaneira)
        self.assertIsNone(self.ceg.prazo_pagamento_item)
        self.assertIsNone(self.ceg.prazo_pagamento_frete_inter)
        self.assertIsNone(self.ceg.prazo_pagamento_taxa_aduaneira)

        self.client.force_login(self.admin_user)
        response = self.client.post(f'/ceg/{self.ceg.slug}/update-fees/', {
            'prazo_pagamento_item': '2026-09-20T23:59',
            'frete_inter': '35.50',
            'taxa_aduaneira': '22.00',
            'prazo_pagamento_frete_inter': '2026-09-25T18:00',
            'prazo_pagamento_taxa_aduaneira': '2026-09-30T18:00',
        }, follow=True)
        self.assertEqual(response.status_code, 200)

        self.ceg.refresh_from_db()
        self.assertEqual(float(self.ceg.frete_inter), 35.50)
        self.assertEqual(float(self.ceg.taxa_aduaneira), 22.00)
        self.assertIsNotNone(self.ceg.prazo_pagamento_item)
        self.assertIsNotNone(self.ceg.prazo_pagamento_frete_inter)
        self.assertIsNotNone(self.ceg.prazo_pagamento_taxa_aduaneira)

    def test_toggle_slot_payment_item_syncs_claim_and_slot_status(self):
        """Alternar is_item_paid deve atualizar slot.status para PAID e sincronizar Claim."""
        # 1. Reserva o slot para a participante
        self.slot.claimed_by = self.participant
        self.slot.status = ItemSlot.Status.RESERVED
        self.slot.save()
        claim = Claim.objects.create(
            slot=self.slot,
            participant=self.participant,
            status=Claim.Status.PENDING,
            total_price=self.slot.price
        )

        self.client.force_login(self.admin_user)

        # 2. Marca o item como pago via endpoint JSON
        res = self.client.post(
            f'/slots/{self.slot.id}/toggle-payment/',
            data=json.dumps({'field': 'item', 'value': True}),
            content_type='application/json'
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data['success'])
        self.assertTrue(data['is_item_paid'])

        self.slot.refresh_from_db()
        claim.refresh_from_db()
        self.assertTrue(self.slot.is_item_paid)
        self.assertEqual(self.slot.status, ItemSlot.Status.PAID)
        self.assertEqual(claim.status, Claim.Status.PAID)
        self.assertIsNotNone(claim.paid_at)

        # 3. Desmarca o item como pago
        res2 = self.client.post(
            f'/slots/{self.slot.id}/toggle-payment/',
            data=json.dumps({'field': 'item', 'value': False}),
            content_type='application/json'
        )
        self.assertEqual(res2.status_code, 200)
        self.slot.refresh_from_db()
        claim.refresh_from_db()
        self.assertFalse(self.slot.is_item_paid)
        self.assertEqual(self.slot.status, ItemSlot.Status.RESERVED)
        self.assertEqual(claim.status, Claim.Status.PENDING)

    def test_toggle_slot_inter_and_taxa_payments(self):
        """Verifica alternância independente de frete_inter e taxa_aduaneira."""
        self.client.force_login(self.admin_user)

        # Alterna frete inter
        res_inter = self.client.post(
            f'/slots/{self.slot.id}/toggle-payment/',
            data=json.dumps({'field': 'inter'}),
            content_type='application/json'
        )
        self.assertTrue(res_inter.json()['is_frete_inter_paid'])
        self.slot.refresh_from_db()
        self.assertTrue(self.slot.is_frete_inter_paid)

        # Alterna taxa aduaneira
        res_taxa = self.client.post(
            f'/slots/{self.slot.id}/toggle-payment/',
            data=json.dumps({'field': 'taxa'}),
            content_type='application/json'
        )
        self.assertTrue(res_taxa.json()['is_taxa_aduaneira_paid'])
        self.slot.refresh_from_db()
        self.assertTrue(self.slot.is_taxa_aduaneira_paid)

    def test_toggle_payment_unauthorized_for_non_staff(self):
        """Usuários sem permissão de staff não podem alterar check marks de pagamento."""
        res = self.client.post(
            f'/slots/{self.slot.id}/toggle-payment/',
            data=json.dumps({'field': 'item', 'value': True}),
            content_type='application/json'
        )
        self.assertEqual(res.status_code, 403)


class ManageSlotViewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_superuser(
            username='admin_manage',
            email='admin_manage@test.com',
            password='password123'
        )
        self.regular_user = User.objects.create_user(
            username='user_regular',
            password='password123'
        )
        self.group = KpopGroup.objects.create(name='tripleS', slug='triples')
        self.era = Era.objects.create(group=self.group, name='Assemble24', slug='assemble24')
        self.ceg = CEG.objects.create(
            era=self.era,
            title='CEG tripleS Test',
            slug='ceg-triples-test',
            status=CEG.Status.OPEN,
            pix_key='pix@triples.com'
        )
        self.item_def = CEGItemDefinition.objects.create(
            ceg=self.ceg,
            name='Photocard Seoyeon',
            member_name='Seoyeon',
            default_price=25.00
        )
        self.set1 = CEGSet.objects.create(ceg=self.ceg, set_number=1)
        self.set1.generate_slots()
        self.slot1 = self.set1.slots.first()

        self.set2 = CEGSet.objects.create(ceg=self.ceg, set_number=2)
        self.set2.generate_slots()
        self.slot2 = self.set2.slots.first()

        self.p1 = Participant.objects.create(
            name='Alice Santos',
            whatsapp='5511999990001',
            social_handle='@alice'
        )
        self.p2 = Participant.objects.create(
            name='Bruna Lima',
            whatsapp='5511999990002',
            social_handle='@bruna'
        )

    def test_update_slot_price_single_slot(self):
        """Atualiza o preço de um único slot sem afetar os outros sets."""
        self.client.force_login(self.admin_user)
        response = self.client.post(
            f'/slots/{self.slot1.id}/manage/',
            data=json.dumps({
                'price': '35.50',
                'apply_to_all_sets': False
            }),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data['success'])
        self.assertEqual(data['slot']['price'], '35.50')

        self.slot1.refresh_from_db()
        self.slot2.refresh_from_db()
        self.assertEqual(float(self.slot1.price), 35.50)
        self.assertEqual(float(self.slot2.price), 25.00)

    def test_update_slot_price_apply_to_all_sets(self):
        """Atualiza o preço do slot e replica para todos os sets da CEG."""
        self.client.force_login(self.admin_user)
        response = self.client.post(
            f'/slots/{self.slot1.id}/manage/',
            data=json.dumps({
                'price': '40,00',
                'apply_to_all_sets': True
            }),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)

        self.slot1.refresh_from_db()
        self.slot2.refresh_from_db()
        self.item_def.refresh_from_db()
        self.assertEqual(float(self.slot1.price), 40.00)
        self.assertEqual(float(self.slot2.price), 40.00)
        self.assertEqual(float(self.item_def.default_price), 40.00)

    def test_remove_claim_frees_slot_and_deletes_claim(self):
        """Remover reserva limpa claimed_by, apaga o Claim e restaura status para AVAILABLE."""
        self.slot1.claimed_by = self.p1
        self.slot1.status = ItemSlot.Status.RESERVED
        self.slot1.is_item_paid = True
        self.slot1.save()
        Claim.objects.create(
            slot=self.slot1,
            participant=self.p1,
            total_price=self.slot1.price,
            status=Claim.Status.PAID
        )

        self.client.force_login(self.admin_user)
        response = self.client.post(
            f'/slots/{self.slot1.id}/manage/',
            data=json.dumps({'remove_claim': True}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data['success'])
        self.assertEqual(data['slot']['status'], ItemSlot.Status.AVAILABLE)
        self.assertIsNone(data['slot']['claimed_by'])
        self.assertFalse(data['slot']['is_item_paid'])

        self.slot1.refresh_from_db()
        self.assertIsNone(self.slot1.claimed_by)
        self.assertEqual(self.slot1.status, ItemSlot.Status.AVAILABLE)
        self.assertFalse(self.slot1.is_item_paid)
        self.assertFalse(Claim.objects.filter(slot=self.slot1).exists())

    def test_change_participant_transfers_claim(self):
        """Trocar participante transfere a reserva para a nova participante."""
        self.slot1.claimed_by = self.p1
        self.slot1.status = ItemSlot.Status.RESERVED
        self.slot1.save()
        claim = Claim.objects.create(
            slot=self.slot1,
            participant=self.p1,
            total_price=self.slot1.price,
            status=Claim.Status.PENDING
        )

        self.client.force_login(self.admin_user)
        response = self.client.post(
            f'/slots/{self.slot1.id}/manage/',
            data=json.dumps({'participant_id': self.p2.id}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data['slot']['claimed_by']['id'], self.p2.id)

        self.slot1.refresh_from_db()
        claim.refresh_from_db()
        self.assertEqual(self.slot1.claimed_by, self.p2)
        self.assertEqual(claim.participant, self.p2)

    def test_assign_participant_to_available_slot(self):
        """Atribuir um participante diretamente a um slot livre."""
        self.assertEqual(self.slot1.status, ItemSlot.Status.AVAILABLE)
        self.assertIsNone(self.slot1.claimed_by)

        self.client.force_login(self.admin_user)
        response = self.client.post(
            f'/slots/{self.slot1.id}/manage/',
            data=json.dumps({'participant_id': self.p1.id}),
            content_type='application/json'
        )
        self.assertEqual(response.status_code, 200)

        self.slot1.refresh_from_db()
        self.assertEqual(self.slot1.claimed_by, self.p1)
        self.assertEqual(self.slot1.status, ItemSlot.Status.RESERVED)
        self.assertTrue(Claim.objects.filter(slot=self.slot1, participant=self.p1).exists())

    def test_manage_slot_forbidden_for_non_staff(self):
        """Usuários não-staff ou anônimos recebem 403 Forbidden."""
        # Anônimo
        res_anon = self.client.post(
            f'/slots/{self.slot1.id}/manage/',
            data=json.dumps({'price': '10.00'}),
            content_type='application/json'
        )
        self.assertEqual(res_anon.status_code, 403)

        # Usuário autenticado sem staff
        self.client.force_login(self.regular_user)
        res_user = self.client.post(
            f'/slots/{self.slot1.id}/manage/',
            data=json.dumps({'price': '10.00'}),
            content_type='application/json'
        )
        self.assertEqual(res_user.status_code, 403)


class CEGAvailabilityCardTests(TestCase):
    def setUp(self):
        self.group = KpopGroup.objects.create(name='TWICE Test', slug='twice-test')
        self.era = Era.objects.create(group=self.group, name='With YOU-th Test', slug='with-youth-test')

        # 1. CEG com Preço Único
        self.ceg_single = CEG.objects.create(
            era=self.era,
            title='CEG Single Price Test',
            slug='ceg-single-price-test',
            status=CEG.Status.OPEN,
            opens_at=timezone.now() - timedelta(hours=1),
            pix_key='pix@test.com'
        )
        self.def_nayeon = CEGItemDefinition.objects.create(
            ceg=self.ceg_single, name='Photocard Nayeon', member_name='Nayeon', default_price=45.00, order_index=1
        )
        self.def_momo = CEGItemDefinition.objects.create(
            ceg=self.ceg_single, name='Photocard Momo', member_name='Momo', default_price=45.00, order_index=2
        )
        self.set1 = CEGSet.objects.create(ceg=self.ceg_single, set_number=1)
        self.set1.generate_slots()
        self.set2 = CEGSet.objects.create(ceg=self.ceg_single, set_number=2)
        self.set2.generate_slots()

        # No Set 1: reserva Momo (sobra Nayeon)
        s1_momo = self.set1.slots.get(item_definition=self.def_momo)
        s1_momo.status = ItemSlot.Status.RESERVED
        s1_momo.save()

        # No Set 2: reserva Nayeon (sobra Momo)
        s2_nayeon = self.set2.slots.get(item_definition=self.def_nayeon)
        s2_nayeon.status = ItemSlot.Status.RESERVED
        s2_nayeon.save()

        # 2. CEG com Preços Variados
        self.ceg_varied = CEG.objects.create(
            era=self.era,
            title='CEG Varied Prices Test',
            slug='ceg-varied-prices-test',
            status=CEG.Status.OPEN,
            opens_at=timezone.now() - timedelta(hours=1),
            pix_key='pix@test.com'
        )
        self.def_pc = CEGItemDefinition.objects.create(
            ceg=self.ceg_varied, name='Photocard Jihyo', member_name='Jihyo', default_price=45.00
        )
        self.def_album = CEGItemDefinition.objects.create(
            ceg=self.ceg_varied, name='Álbum Selado', member_name='', default_price=120.00
        )
        self.set_v1 = CEGSet.objects.create(ceg=self.ceg_varied, set_number=1)
        self.set_v1.generate_slots()

        # 3. CEG 100% Completa
        self.ceg_full = CEG.objects.create(
            era=self.era,
            title='CEG 100 Percent Full Test',
            slug='ceg-full-test',
            status=CEG.Status.OPEN,
            opens_at=timezone.now() - timedelta(hours=1),
            pix_key='pix@test.com'
        )
        self.def_full = CEGItemDefinition.objects.create(
            ceg=self.ceg_full, name='Photocard Sana', member_name='Sana', default_price=50.00
        )
        self.set_full = CEGSet.objects.create(ceg=self.ceg_full, set_number=1)
        self.set_full.generate_slots()
        slot_full = self.set_full.slots.first()
        slot_full.status = ItemSlot.Status.PAID
        slot_full.save()

    def test_single_price_enrichment(self):
        """Verifica que a CEG de preço único é identificada corretamente e lista sets corretos."""
        from apps.cegs.services import enrich_cegs_with_availability
        enrich_cegs_with_availability([self.ceg_single])

        self.assertTrue(self.ceg_single.has_single_price)
        self.assertFalse(self.ceg_single.has_different_prices)
        self.assertEqual(float(self.ceg_single.single_price), 45.00)
        self.assertEqual(self.ceg_single.available_slots_count, 2)
        self.assertEqual(self.ceg_single.reserved_slots_count, 2)
        self.assertEqual(self.ceg_single.total_slots_count, 4)

        # Deve ter 2 itens sobrando: Momo no Set 2 e Nayeon no Set 1
        items = {item['display_name']: item for item in self.ceg_single.grouped_available_items}
        self.assertIn('Nayeon', items)
        self.assertIn('Momo', items)
        self.assertEqual(items['Nayeon']['sets'], [1])
        self.assertEqual(items['Momo']['sets'], [2])
        self.assertEqual(items['Nayeon']['sets_text'], 'Set #1')
        self.assertEqual(items['Momo']['sets_text'], 'Set #2')

    def test_preview_chips_and_remaining_count(self):
        """Verifica que preview_chips limita a 2 chips e calcula preview_remaining_count com precisão."""
        from apps.cegs.services import enrich_cegs_with_availability
        enrich_cegs_with_availability([self.ceg_single])

        self.assertEqual(len(self.ceg_single.preview_chips), 2)
        self.assertEqual(self.ceg_single.preview_remaining_count, 0)

        # CEG com 3 integrantes disponíveis e 5 slots disponíveis
        def_sana = CEGItemDefinition.objects.create(
            ceg=self.ceg_single, name='Photocard Sana', member_name='Sana', default_price=45.00, order_index=3
        )
        set3 = CEGSet.objects.create(ceg=self.ceg_single, set_number=3)
        set3.generate_slots() # slots para Nayeon, Momo e Sana (todos AVAILABLE)

        # Agora temos 2 (dos sets anteriores) + 3 (do set 3) = 5 slots disponíveis
        enrich_cegs_with_availability([self.ceg_single])
        self.assertEqual(self.ceg_single.available_slots_count, 5)
        self.assertEqual(len(self.ceg_single.preview_chips), 2)
        # 5 slots no total - 2 exibidos no preview = 3 vagas restantes no botão
        self.assertEqual(self.ceg_single.preview_remaining_count, 3)

    def test_varied_price_enrichment(self):
        """Verifica que itens com preços diferentes ativam a flag has_different_prices."""
        from apps.cegs.services import enrich_cegs_with_availability
        enrich_cegs_with_availability([self.ceg_varied])

        self.assertFalse(self.ceg_varied.has_single_price)
        self.assertTrue(self.ceg_varied.has_different_prices)
        self.assertIsNone(self.ceg_varied.single_price)
        self.assertEqual(self.ceg_varied.available_slots_count, 2)

    def test_full_ceg_enrichment(self):
        """Verifica que CEG com 100% de ocupação não lista itens sobrando."""
        from apps.cegs.services import enrich_cegs_with_availability
        enrich_cegs_with_availability([self.ceg_full])

        self.assertEqual(self.ceg_full.available_slots_count, 0)
        self.assertEqual(self.ceg_full.progress_percentage, 100)
        self.assertEqual(len(self.ceg_full.grouped_available_items), 0)

    def test_home_view_renders_availability_cards(self):
        """Verifica que a Home renderiza os cards de CEG com chips de integrantes e preço mínimo."""
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')

        # Verifica presença de integrantes nos chips
        self.assertIn('Nayeon', content)
        self.assertIn('Momo', content)

        # Preço formatado deve ser exibido
        self.assertIn('45.00', content)

        # Vagas disponíveis e modal de consulta rápida
        self.assertIn('vagas', content)
        self.assertIn('openBottomSheet', content)

    def test_home_only_shows_cegs_with_vacant_items_in_sets(self):
        """
        Verifica a regra de negócio solicitada:
        A seção de CEGs abertas deve mostrar APENAS CEGs com vagas/itens disponíveis nos sets:
        - Se uma CEG tem 1 set e tem ao menos 1 item disponível: DEVE aparecer.
        - Se uma CEG tem mais de 1 set e em algum desses sets tem ao menos 1 item disponível: DEVE aparecer.
        - Se uma CEG tem 1 set e ele está 100% preenchido: NÃO deve aparecer em active_cegs (vai para full_cegs).
        - Se uma CEG tem múltiplos sets e todos estão 100% preenchidos: NÃO deve aparecer em active_cegs.
        """
        # Cria CEG com 2 sets, onde Set 1 está 100% cheio, mas Set 2 tem 1 vaga disponível
        ceg_multi = CEG.objects.create(
            era=self.era,
            title='CEG Multi Sets Vaga Test',
            slug='ceg-multi-sets-vaga-test',
            status=CEG.Status.OPEN,
            opens_at=timezone.now() - timedelta(hours=1),
            pix_key='multi@test.com'
        )
        def_multi = CEGItemDefinition.objects.create(
            ceg=ceg_multi, name='Photocard Chae', member_name='Chaeyoung', default_price=40.00
        )
        s1 = CEGSet.objects.create(ceg=ceg_multi, set_number=1)
        s1.generate_slots()
        slot_s1 = s1.slots.first()
        slot_s1.status = ItemSlot.Status.PAID
        slot_s1.save()

        s2 = CEGSet.objects.create(ceg=ceg_multi, set_number=2)
        s2.generate_slots() # slot_s2 fica AVAILABLE

        # Cria CEG com 2 sets onde AMBOS estão 100% cheios
        ceg_all_full = CEG.objects.create(
            era=self.era,
            title='CEG Multi Sets 100% Full',
            slug='ceg-multi-sets-all-full',
            status=CEG.Status.OPEN,
            opens_at=timezone.now() - timedelta(hours=1),
            pix_key='full@test.com'
        )
        def_full2 = CEGItemDefinition.objects.create(
            ceg=ceg_all_full, name='Photocard Mina', member_name='Mina', default_price=40.00
        )
        s_f1 = CEGSet.objects.create(ceg=ceg_all_full, set_number=1)
        s_f1.generate_slots()
        sl1 = s_f1.slots.first()
        sl1.status = ItemSlot.Status.PAID
        sl1.save()

        s_f2 = CEGSet.objects.create(ceg=ceg_all_full, set_number=2)
        s_f2.generate_slots()
        sl2 = s_f2.slots.first()
        sl2.status = ItemSlot.Status.PAID
        sl2.save()

        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)

        active_cegs_titles = [c.title for c in response.context['active_cegs']]
        full_cegs_titles = [c.title for c in response.context['full_cegs']]

        # 1. CEG com 1 set e vagas disponíveis
        self.assertIn(self.ceg_varied.title, active_cegs_titles)

        # 2. CEG com múltiplos sets e ao menos 1 set com vaga disponível
        self.assertIn(ceg_multi.title, active_cegs_titles)

        # 3. CEG com 1 set 100% cheio (ceg_full) NÃO deve estar em active_cegs
        self.assertNotIn(self.ceg_full.title, active_cegs_titles)
        self.assertIn(self.ceg_full.title, full_cegs_titles)

        # 4. CEG com múltiplos sets 100% cheios (ceg_all_full) NÃO deve estar em active_cegs
        self.assertNotIn(ceg_all_full.title, active_cegs_titles)
        self.assertIn(ceg_all_full.title, full_cegs_titles)


class DeleteSetViewTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.admin_user = User.objects.create_superuser(
            username='admin_set_del',
            email='admin_set_del@test.com',
            password='password123'
        )
        self.regular_user = User.objects.create_user(
            username='user_regular_del',
            password='password123'
        )
        self.group = KpopGroup.objects.create(name='tripleS Del', slug='triples-del')
        self.era = Era.objects.create(group=self.group, name='Assemble24 Del', slug='assemble24-del')
        self.ceg = CEG.objects.create(era=self.era, title='CEG Set Delete Test', slug='ceg-set-delete-test')

        self.item_def = CEGItemDefinition.objects.create(
            ceg=self.ceg,
            name='Photocard Seoyeon',
            default_price=Decimal('50.00')
        )

        self.set_1 = CEGSet.objects.create(ceg=self.ceg, set_number=1, is_active=True)
        self.slot_1 = ItemSlot.objects.create(set=self.set_1, item_definition=self.item_def, price=Decimal('50.00'))

        self.set_2 = CEGSet.objects.create(ceg=self.ceg, set_number=2, is_active=True)
        self.slot_2 = ItemSlot.objects.create(set=self.set_2, item_definition=self.item_def, price=Decimal('50.00'))

        self.participant = Participant.objects.create(
            name='Participante Claim',
            whatsapp='5511988889999',
            username='part_claim'
        )

    def test_admin_can_delete_empty_set(self):
        """Organizador pode excluir um set sem reservas com a senha correta."""
        self.client.force_login(self.admin_user)
        res = self.client.post(f'/sets/{self.set_2.id}/delete/', data={'password': 'password123'})
        self.assertRedirects(res, f'/ceg/{self.ceg.slug}/')

        self.assertFalse(CEGSet.objects.filter(id=self.set_2.id).exists())
        self.assertFalse(ItemSlot.objects.filter(id=self.slot_2.id).exists())
        # Set 1 permanece intacto
        self.assertTrue(CEGSet.objects.filter(id=self.set_1.id).exists())

    def test_delete_set_wrong_password_rejected(self):
        """Tentar excluir set com senha incorreta é rejeitado com status 403."""
        self.client.force_login(self.admin_user)
        res = self.client.post(f'/sets/{self.set_2.id}/delete/', data={'password': 'wrongpassword'})
        self.assertEqual(res.status_code, 403)
        data = res.json()
        self.assertFalse(data['success'])
        self.assertIn('Senha de administrador incorreta', data['message'])
        self.assertTrue(CEGSet.objects.filter(id=self.set_2.id).exists())

    def test_admin_can_delete_set_with_claims(self):
        """Ao excluir um set que possuía reservas, os slots e claims são removidos em cascata."""
        claim = Claim.objects.create(
            slot=self.slot_2,
            participant=self.participant,
            total_price=self.slot_2.price,
            status=Claim.Status.PENDING
        )
        self.slot_2.claimed_by = self.participant
        self.slot_2.save()

        self.client.force_login(self.admin_user)
        res = self.client.post(f'/sets/{self.set_2.id}/delete/', data={'password': 'password123'})
        self.assertRedirects(res, f'/ceg/{self.ceg.slug}/')

        self.assertFalse(CEGSet.objects.filter(id=self.set_2.id).exists())
        self.assertFalse(ItemSlot.objects.filter(id=self.slot_2.id).exists())
        self.assertFalse(Claim.objects.filter(id=claim.id).exists())

    def test_ajax_delete_set(self):
        """Endpoint suporta requisições JSON/AJAX com senha."""
        self.client.force_login(self.admin_user)
        res = self.client.post(
            f'/sets/{self.set_2.id}/delete/',
            data={'password': 'password123'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data['success'])
        self.assertFalse(CEGSet.objects.filter(id=self.set_2.id).exists())

    def test_non_staff_cannot_delete_set(self):
        """Usuário comum não tem permissão para excluir sets."""
        self.client.force_login(self.regular_user)
        res = self.client.post(f'/sets/{self.set_2.id}/delete/', data={'password': 'password123'})
        self.assertEqual(res.status_code, 403)
        self.assertTrue(CEGSet.objects.filter(id=self.set_2.id).exists())

        res_ajax = self.client.post(
            f'/sets/{self.set_2.id}/delete/',
            data={'password': 'password123'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assertEqual(res_ajax.status_code, 403)
        self.assertTrue(CEGSet.objects.filter(id=self.set_2.id).exists())

    def test_delete_nonexistent_set_404(self):
        """Tentar excluir um set inexistente retorna 404."""
        self.client.force_login(self.admin_user)
        res = self.client.post('/sets/99999/delete/', data={'password': 'password123'})
        self.assertEqual(res.status_code, 404)

    def test_delete_set_notifies_participants_via_whatsapp(self):
        """Ao excluir um set com participantes e notify_participants=True, envia mensagem via WhatsApp com detalhes dos itens e estorno."""
        from apps.auth_otp.providers import LAST_SENT_MESSAGES
        LAST_SENT_MESSAGES.clear()

        # Configura slot reservado e pago
        self.slot_2.claimed_by = self.participant
        self.slot_2.status = ItemSlot.Status.PAID
        self.slot_2.is_item_paid = True
        self.slot_2.save()

        self.client.force_login(self.admin_user)
        res = self.client.post(
            f'/sets/{self.set_2.id}/delete/',
            data={
                'password': 'password123',
                'notify_participants': 'true',
                'custom_message': 'Estorno será efetuado via Pix ainda hoje!'
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data['success'])
        self.assertEqual(data['notified_count'], 1)
        self.assertIn('part_claim', data['notified_names'])

        # Verifica mensagem no provedor
        self.assertIn(self.participant.whatsapp, LAST_SENT_MESSAGES)
        sent_msg = LAST_SENT_MESSAGES[self.participant.whatsapp]
        self.assertIn(self.ceg.title, sent_msg)
        self.assertIn('Set #2', sent_msg)
        self.assertIn('Photocard Seoyeon', sent_msg)
        self.assertIn('Pago ✔', sent_msg)
        self.assertIn('estorno/reembolso via Pix', sent_msg)
        self.assertIn('Estorno será efetuado via Pix ainda hoje!', sent_msg)

        # Verifica criação da notificação interna no painel do participante
        from apps.participants.models import ParticipantNotification
        notif = ParticipantNotification.objects.filter(participant=self.participant).first()
        self.assertIsNotNone(notif)
        self.assertEqual(notif.notification_type, ParticipantNotification.NotificationType.SET_CANCELLED)
        self.assertIn('Set #2 Cancelado', notif.title)
        self.assertIn('Photocard Seoyeon', notif.message)
        self.assertIn('Pago ✔', notif.message)
        self.assertIn('estorno/reembolso via Pix', notif.message)
        self.assertFalse(notif.is_read)

    def test_delete_set_without_notification(self):
        """Quando notify_participants=False, o set é excluído sem disparar mensagens via WhatsApp, mas a notificação interna ainda é gerada."""
        from apps.auth_otp.providers import LAST_SENT_MESSAGES
        from apps.participants.models import ParticipantNotification
        LAST_SENT_MESSAGES.clear()

        self.slot_2.claimed_by = self.participant
        self.slot_2.status = ItemSlot.Status.RESERVED
        self.slot_2.is_item_paid = False
        self.slot_2.save()

        self.client.force_login(self.admin_user)
        res = self.client.post(
            f'/sets/{self.set_2.id}/delete/',
            data={
                'password': 'password123',
                'notify_participants': 'false',
                'custom_message': 'Essa mensagem não deve ser enviada via whats'
            }
        )
        self.assertRedirects(res, f'/ceg/{self.ceg.slug}/')
        self.assertNotIn(self.participant.whatsapp, LAST_SENT_MESSAGES)

        # Notificação interna no painel deve ter sido gerada
        self.assertTrue(ParticipantNotification.objects.filter(participant=self.participant).exists())


class DeleteCEGTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_superuser(
            username='admin_ceg_del',
            email='admin_ceg_del@test.com',
            password='password123'
        )
        self.regular_user = User.objects.create_user(
            username='user_ceg_del',
            password='password123'
        )
        self.group = KpopGroup.objects.create(name='NewJeans', slug='newjeans')
        self.era = Era.objects.create(group=self.group, name='Get Up', slug='get-up')
        self.ceg = CEG.objects.create(era=self.era, title='CEG to Delete', slug='ceg-to-delete')
        self.set = CEGSet.objects.create(ceg=self.ceg, set_number=1)

    def test_admin_can_delete_ceg_with_password(self):
        """Admin com senha correta exclui permanentemente a CEG e seus sets."""
        self.client.force_login(self.admin_user)
        res = self.client.post(
            f'/ceg/{self.ceg.slug}/delete/',
            data={'password': 'password123'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data['success'])
        self.assertFalse(CEG.objects.filter(id=self.ceg.id).exists())
        self.assertFalse(CEGSet.objects.filter(id=self.set.id).exists())

    def test_delete_ceg_wrong_password_rejected(self):
        """Admin com senha incorreta é rejeitado com 403 e a CEG permanece intacta."""
        self.client.force_login(self.admin_user)
        res = self.client.post(
            f'/ceg/{self.ceg.slug}/delete/',
            data={'password': 'wrongpassword'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assertEqual(res.status_code, 403)
        data = res.json()
        self.assertFalse(data['success'])
        self.assertTrue(CEG.objects.filter(id=self.ceg.id).exists())

    def test_non_staff_cannot_delete_ceg(self):
        """Usuário não staff é bloqueado de deletar CEG."""
        self.client.force_login(self.regular_user)
        res = self.client.post(
            f'/ceg/{self.ceg.slug}/delete/',
            data={'password': 'password123'},
            HTTP_X_REQUESTED_WITH='XMLHttpRequest'
        )
        self.assertEqual(res.status_code, 403)
        self.assertTrue(CEG.objects.filter(id=self.ceg.id).exists())


class CEGItemManagementTests(TestCase):
    def setUp(self):
        self.admin_user = User.objects.create_superuser('admin_items', 'admin@items.com', 'password123')
        self.normal_user = User.objects.create_user('normal_user', 'normal@items.com', 'password123')
        self.group = KpopGroup.objects.create(name='LE SSERAFIM', slug='le-sserafim')
        self.era = Era.objects.create(group=self.group, name='CRAZY', slug='crazy')
        self.ceg = CEG.objects.create(
            era=self.era,
            title='CEG Test Items',
            slug='ceg-test-items',
            status=CEG.Status.OPEN,
            opens_at=timezone.now() - timedelta(days=1),
            pix_key='pix@lessera.com'
        )
        from apps.cegs.models import TipoItem
        self.tipo_pob = TipoItem.objects.create(nome='POB Weverse')
        self.tipo_album = TipoItem.objects.create(nome='Álbum Compact')

        self.item_def1 = CEGItemDefinition.objects.create(
            ceg=self.ceg,
            name='Photocard Sakura 1',
            member_name='Sakura',
            item_type=CEGItemDefinition.ItemType.PHOTOCARD,
            default_price=Decimal('65.00')
        )
        self.item_def2 = CEGItemDefinition.objects.create(
            ceg=self.ceg,
            name='Photocard Chaewon 1',
            member_name='Chaewon',
            item_type=CEGItemDefinition.ItemType.PHOTOCARD,
            default_price=Decimal('70.00')
        )

        self.set1 = CEGSet.objects.create(ceg=self.ceg, set_number=1)
        self.set1.generate_slots()
        self.set2 = CEGSet.objects.create(ceg=self.ceg, set_number=2)
        self.set2.generate_slots()

        self.slot1_set1 = self.set1.slots.get(item_definition=self.item_def1)
        self.slot1_set2 = self.set2.slots.get(item_definition=self.item_def1)
        self.slot2_set1 = self.set1.slots.get(item_definition=self.item_def2)
        self.slot2_set2 = self.set2.slots.get(item_definition=self.item_def2)

    def test_manage_slot_edit_item_properties(self):
        """Organizador edita tipo, classificação dinâmica, nome, membro e preço via ManageSlotView."""
        self.client.force_login(self.admin_user)
        payload = {
            'name': 'POB Sakura Exclusive',
            'member_name': 'Miyawaki Sakura',
            'item_type': 'POB',
            'tipo_item_id': self.tipo_pob.id,
            'price': '85.00',
            'apply_to_all_sets': True
        }
        res = self.client.post(
            f'/slots/{self.slot1_set1.id}/manage/',
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data['success'])

        self.item_def1.refresh_from_db()
        self.assertEqual(self.item_def1.name, 'POB Sakura Exclusive')
        self.assertEqual(self.item_def1.member_name, 'Miyawaki Sakura')
        self.assertEqual(self.item_def1.item_type, CEGItemDefinition.ItemType.POB)
        self.assertEqual(self.item_def1.tipo_item, self.tipo_pob)
        self.assertEqual(self.item_def1.default_price, Decimal('85.00'))

        self.slot1_set1.refresh_from_db()
        self.slot1_set2.refresh_from_db()
        self.assertEqual(self.slot1_set1.price, Decimal('85.00'))
        self.assertEqual(self.slot1_set2.price, Decimal('85.00'))

    def test_manage_slot_delete_single_slot(self):
        """Organizador remove apenas uma vaga específica de um Set."""
        self.client.force_login(self.admin_user)
        slot_id = self.slot1_set2.id
        res = self.client.post(
            f'/slots/{slot_id}/manage/',
            data=json.dumps({'action': 'delete_slot'}),
            content_type='application/json'
        )
        self.assertEqual(res.status_code, 200)
        self.assertFalse(ItemSlot.objects.filter(id=slot_id).exists())
        # Set 1 ainda deve manter sua vaga e o item_def ainda existe
        self.assertTrue(ItemSlot.objects.filter(id=self.slot1_set1.id).exists())
        self.assertTrue(CEGItemDefinition.objects.filter(id=self.item_def1.id).exists())

    def test_manage_slot_delete_item_definition(self):
        """Organizador exclui um item inteiro da CEG (todas as vagas em todos os sets)."""
        self.client.force_login(self.admin_user)
        res = self.client.post(
            f'/slots/{self.slot1_set1.id}/manage/',
            data=json.dumps({'action': 'delete_item_definition'}),
            content_type='application/json'
        )
        self.assertEqual(res.status_code, 200)
        self.assertFalse(CEGItemDefinition.objects.filter(id=self.item_def1.id).exists())
        self.assertFalse(ItemSlot.objects.filter(id=self.slot1_set1.id).exists())
        self.assertFalse(ItemSlot.objects.filter(id=self.slot1_set2.id).exists())

    def test_bulk_manage_update_type_and_prefix(self):
        """Edição em massa de tipo de item com substituição inteligente de prefixo."""
        self.client.force_login(self.admin_user)
        payload = {
            'action': 'update_type',
            'slot_ids': [self.slot1_set1.id, self.slot2_set1.id],
            'item_def_ids': [self.item_def1.id, self.item_def2.id],
            'new_item_type': 'POB',
            'new_tipo_item_id': self.tipo_pob.id,
            'update_prefix': True
        }
        res = self.client.post(
            f'/ceg/{self.ceg.slug}/bulk-manage-items/',
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data['success'])

        self.item_def1.refresh_from_db()
        self.item_def2.refresh_from_db()
        self.assertEqual(self.item_def1.item_type, 'POB')
        self.assertEqual(self.item_def1.tipo_item, self.tipo_pob)
        self.assertEqual(self.item_def1.name, 'POB Weverse Sakura 1')
        self.assertEqual(self.item_def2.item_type, 'POB')
        self.assertEqual(self.item_def2.name, 'POB Weverse Chaewon 1')

    def test_bulk_manage_update_type_using_only_tipo_item_id(self):
        """Edição em massa enviando apenas o ID do TipoItem da pool compartilhada."""
        self.client.force_login(self.admin_user)
        payload = {
            'action': 'update_type',
            'slot_ids': [self.slot1_set1.id],
            'item_def_ids': [self.item_def1.id],
            'new_tipo_item_id': self.tipo_album.id,
            'update_prefix': True
        }
        res = self.client.post(
            f'/ceg/{self.ceg.slug}/bulk-manage-items/',
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(res.status_code, 200)
        self.item_def1.refresh_from_db()
        self.assertEqual(self.item_def1.tipo_item, self.tipo_album)
        self.assertEqual(self.item_def1.item_type, CEGItemDefinition.ItemType.ALBUM)
        self.assertEqual(self.item_def1.name, 'Álbum Compact Sakura 1')


    def test_bulk_manage_update_price(self):
        """Alteração de preço em massa em todos os sets."""
        self.client.force_login(self.admin_user)
        payload = {
            'action': 'update_price',
            'slot_ids': [self.slot1_set1.id, self.slot2_set1.id],
            'item_def_ids': [self.item_def1.id, self.item_def2.id],
            'new_price': '75.50',
            'apply_all_sets': True
        }
        res = self.client.post(
            f'/ceg/{self.ceg.slug}/bulk-manage-items/',
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(res.status_code, 200)
        self.slot1_set1.refresh_from_db()
        self.slot1_set2.refresh_from_db()
        self.slot2_set1.refresh_from_db()
        self.slot2_set2.refresh_from_db()
        self.assertEqual(self.slot1_set1.price, Decimal('75.50'))
        self.assertEqual(self.slot1_set2.price, Decimal('75.50'))
        self.assertEqual(self.slot2_set1.price, Decimal('75.50'))
        self.assertEqual(self.slot2_set2.price, Decimal('75.50'))

    def test_bulk_manage_delete_items(self):
        """Exclusão em massa de itens da CEG."""
        self.client.force_login(self.admin_user)
        payload = {
            'action': 'delete_items',
            'slot_ids': [self.slot1_set1.id],
            'item_def_ids': [self.item_def1.id, self.item_def2.id]
        }
        res = self.client.post(
            f'/ceg/{self.ceg.slug}/bulk-manage-items/',
            data=json.dumps(payload),
            content_type='application/json'
        )
        self.assertEqual(res.status_code, 200)
        self.assertFalse(CEGItemDefinition.objects.filter(id__in=[self.item_def1.id, self.item_def2.id]).exists())
        self.assertEqual(ItemSlot.objects.filter(set__ceg=self.ceg).count(), 0)

    def test_bulk_manage_permission_denied_for_non_staff(self):
        """Usuário não staff não pode executar bulk manage."""
        self.client.force_login(self.normal_user)
        res = self.client.post(
            f'/ceg/{self.ceg.slug}/bulk-manage-items/',
            data=json.dumps({'action': 'update_type'}),
            content_type='application/json'
        )
        self.assertEqual(res.status_code, 403)


class UpdateCEGViewTests(TestCase):
    def setUp(self):
        self.staff_user = User.objects.create_user(username='admin_ceg', password='pwd', is_staff=True)
        self.normal_user = User.objects.create_user(username='normal_user', password='pwd', is_staff=False)
        self.group = KpopGroup.objects.create(name='LE SSERAFIM', slug='le-sserafim')
        self.era1 = Era.objects.create(group=self.group, name='Crazy', slug='crazy')
        self.era2 = Era.objects.create(group=self.group, name='Easy', slug='easy')
        self.ceg = CEG.objects.create(
            era=self.era1,
            title='LE SSERAFIM — Crazy Fansign',
            slug='le-sserafim-crazy-fansign',
            status=CEG.Status.OPEN,
            description='Regras originais',
            pix_key='chave@pix.com',
            pix_instructions='Enviar comprovante'
        )

    def test_non_staff_cannot_edit_ceg(self):
        self.client.force_login(self.normal_user)
        res = self.client.post(f'/ceg/{self.ceg.slug}/edit/', {'title': 'Novo Titulo'})
        self.assertNotEqual(res.status_code, 200)
        self.ceg.refresh_from_db()
        self.assertEqual(self.ceg.title, 'LE SSERAFIM — Crazy Fansign')

    def test_staff_can_update_ceg_details(self):
        self.client.force_login(self.staff_user)
        res = self.client.post(f'/ceg/{self.ceg.slug}/edit/', {
            'title': 'LE SSERAFIM — Crazy Global Fansign (Atualizado)',
            'era_id': str(self.era2.id),
            'status': CEG.Status.CLOSED,
            'description': 'Novas regras e prazos estendidos.',
            'pix_key': 'novachave@pix.com',
            'pix_instructions': 'Mandar no zap com urgencia',
            'banner_url': 'https://exemplo.com/banner-novo.jpg'
        })
        self.assertEqual(res.status_code, 302)
        self.ceg.refresh_from_db()
        self.assertEqual(self.ceg.title, 'LE SSERAFIM — Crazy Global Fansign (Atualizado)')
        self.assertEqual(self.ceg.era, self.era2)
        self.assertEqual(self.ceg.status, CEG.Status.CLOSED)
        self.assertEqual(self.ceg.description, 'Novas regras e prazos estendidos.')
        self.assertEqual(self.ceg.pix_key, 'novachave@pix.com')
        self.assertEqual(self.ceg.banner_url, 'https://exemplo.com/banner-novo.jpg')

    def test_staff_can_upload_banner_file_and_remove_banner(self):
        from django.core.files.uploadedfile import SimpleUploadedFile
        self.client.force_login(self.staff_user)
        # 1. Upload de imagem
        image_file = SimpleUploadedFile("banner_teste.jpg", _real_png_bytes(), content_type="image/jpeg")
        res = self.client.post(f'/ceg/{self.ceg.slug}/edit/', {
            'title': self.ceg.title,
            'banner_file': image_file
        })
        self.assertEqual(res.status_code, 302)
        self.ceg.refresh_from_db()
        self.assertTrue(self.ceg.banner_url.startswith('/media/cegs/banners/ceg_'))

        # 2. Remover foto
        res2 = self.client.post(f'/ceg/{self.ceg.slug}/edit/', {
            'title': self.ceg.title,
            'remove_banner': '1'
        })
        self.assertEqual(res2.status_code, 302)
        self.ceg.refresh_from_db()
        self.assertEqual(self.ceg.banner_url, '')


class CEGAvailabilityAndSortingTests(TestCase):
    def setUp(self):
        self.group = KpopGroup.objects.create(name='NewJeans', slug='newjeans')
        self.era = Era.objects.create(group=self.group, name='Get Up', slug='get-up')
        self.ceg_a = CEG.objects.create(
            era=self.era,
            title='CEG A - Barata e Vagas Livres',
            slug='ceg-a',
            status=CEG.Status.OPEN,
            opens_at=timezone.now() - timedelta(hours=2),
            pix_key='a@pix.com'
        )
        self.item_a1 = CEGItemDefinition.objects.create(ceg=self.ceg_a, name='Item A1', default_price=20.00, order_index=1)
        self.item_a2 = CEGItemDefinition.objects.create(ceg=self.ceg_a, name='Item A2', default_price=30.00, order_index=2)
        self.set_a = CEGSet.objects.create(ceg=self.ceg_a, set_number=1)
        self.set_a.generate_slots()

        self.ceg_b = CEG.objects.create(
            era=self.era,
            title='CEG B - Cara e Quase Cheia',
            slug='ceg-b',
            status=CEG.Status.OPEN,
            opens_at=timezone.now() - timedelta(hours=1),
            pix_key='b@pix.com'
        )
        self.item_b1 = CEGItemDefinition.objects.create(ceg=self.ceg_b, name='Item B1', default_price=90.00, order_index=1)
        self.item_b2 = CEGItemDefinition.objects.create(ceg=self.ceg_b, name='Item B2', default_price=100.00, order_index=2)
        self.set_b = CEGSet.objects.create(ceg=self.ceg_b, set_number=1)
        self.set_b.generate_slots()
        # Reserva 1 slot da CEG B
        p = Participant.objects.create(name='Participante Teste', whatsapp='5511999998888')
        slot_b1 = self.set_b.slots.first()
        slot_b1.status = ItemSlot.Status.RESERVED
        slot_b1.claimed_by = p
        slot_b1.save()

    def test_enrich_cegs_computes_prices_and_metrics(self):
        from apps.cegs.services import enrich_cegs_with_availability
        cegs = [self.ceg_a, self.ceg_b]
        enrich_cegs_with_availability(cegs)

        # CEG A
        self.assertEqual(self.ceg_a.min_price, Decimal('20.00'))
        self.assertEqual(self.ceg_a.max_price, Decimal('30.00'))
        self.assertEqual(self.ceg_a.min_price_float, 20.0)
        self.assertEqual(self.ceg_a.max_price_float, 30.0)
        self.assertEqual(self.ceg_a.min_price_str, '20.00')
        self.assertEqual(self.ceg_a.max_price_str, '30.00')
        self.assertEqual(self.ceg_a.available_slots_count, 2)
        self.assertEqual(self.ceg_a.progress_percentage, 0)

        # CEG B
        self.assertEqual(self.ceg_b.min_price, Decimal('90.00'))
        self.assertEqual(self.ceg_b.max_price, Decimal('100.00'))
        self.assertEqual(self.ceg_b.min_price_float, 90.0)
        self.assertEqual(self.ceg_b.max_price_float, 100.0)
        self.assertEqual(self.ceg_b.min_price_str, '90.00')
        self.assertEqual(self.ceg_b.max_price_str, '100.00')
        self.assertEqual(self.ceg_b.available_slots_count, 1)
        self.assertEqual(self.ceg_b.progress_percentage, 50)

    def test_home_page_renders_sort_selector_and_card_data_attributes(self):
        client = Client()
        response = client.get('/')
        self.assertEqual(response.status_code, 200)

        # Verifica presenca das 5 opcoes de ordenacao solicitadas
        self.assertContains(response, 'x-model="sortBy"')
        self.assertContains(response, 'value="recentes"')
        self.assertContains(response, 'value="preco_asc"')
        self.assertContains(response, 'value="preco_desc"')
        self.assertContains(response, 'value="vagas_desc"')
        self.assertContains(response, 'value="vagas_asc"')

        # Verifica que as opcoes de completude foram removidas
        self.assertNotContains(response, 'value="complitude_desc"')
        self.assertNotContains(response, 'value="complitude_asc"')

        # Verifica presenca do filtro de tipos de itens
        self.assertContains(response, 'x-model="selectedTipo"')
        self.assertContains(response, 'value="mista"')

        # Verifica atributos no card HTML
        self.assertContains(response, 'data-price="20.00"')
        self.assertContains(response, 'data-price="90.00"')
        self.assertContains(response, 'data-vagas="2"')
        self.assertContains(response, 'data-vagas="1"')
        self.assertContains(response, 'data-is-mista=')

    def test_ceg_item_types_classification_pure_and_mixed(self):
        from apps.cegs.models import TipoItem
        from apps.cegs.services import enrich_cegs_with_availability

        tipo_pc, _ = TipoItem.objects.get_or_create(nome='Photocard')
        tipo_album, _ = TipoItem.objects.get_or_create(nome='Álbum')

        # Atualiza itens da CEG A para Photocard exclusivo
        self.item_a1.tipo_item = tipo_pc
        self.item_a1.save()
        self.item_a2.tipo_item = tipo_pc
        self.item_a2.save()

        # Atualiza itens da CEG B para ser MISTA (Item B1 = Photocard, Item B2 = Álbum)
        self.item_b1.tipo_item = tipo_pc
        self.item_b1.save()
        self.item_b2.tipo_item = tipo_album
        self.item_b2.save()

        cegs = [self.ceg_a, self.ceg_b]
        enrich_cegs_with_availability(cegs)

        # CEG A: Apenas Photocard
        self.assertFalse(self.ceg_a.is_mista)
        self.assertEqual(self.ceg_a.exclusive_tipo_id, tipo_pc.id)
        self.assertEqual(self.ceg_a.primary_tipo_name, 'Photocard')
        self.assertIn(str(tipo_pc.id), self.ceg_a.tipo_ids_str)

        # CEG B: Mista (Photocard + Álbum)
        self.assertTrue(self.ceg_b.is_mista)
        self.assertIsNone(self.ceg_b.exclusive_tipo_id)
        self.assertEqual(self.ceg_b.primary_tipo_name, 'Mista')
        self.assertIn(str(tipo_pc.id), self.ceg_b.tipo_ids_str)
        self.assertIn(str(tipo_album.id), self.ceg_b.tipo_ids_str)

        # Valida renderização na Home
        client = Client()
        res = client.get('/')
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, 'Mista')
        self.assertContains(res, 'Photocard')


class CEGAvailableSlotsKeepOpenTests(TestCase):
    def setUp(self):
        cache.clear()
        self.group = KpopGroup.objects.create(name='LE SSERAFIM', slug='le-sserafim')
        self.era = Era.objects.create(group=self.group, name='Pureflow', slug='pureflow')
        self.past_closes_at = timezone.now() - timedelta(days=5)

        self.ceg = CEG.objects.create(
            era=self.era,
            title='Pureflow Open with Available Slots',
            slug='pureflow-open-avail',
            status=CEG.Status.OPEN,
            opens_at=timezone.now() - timedelta(days=20),
            closes_at=self.past_closes_at,
            pix_key='pix@test.com'
        )
        self.item_def = CEGItemDefinition.objects.create(
            ceg=self.ceg,
            name='Photocard Chaewon',
            default_price=35.00
        )
        self.cset = CEGSet.objects.create(ceg=self.ceg, set_number=1, is_active=True)
        self.cset.generate_slots()
        self.slot = self.cset.slots.first()

    def test_is_open_for_claims_true_when_available_slots_exist_despite_past_closes_at(self):
        """Verifica que closes_at no passado não bloqueia claims se houver itens sobrando."""
        self.assertTrue(self.ceg.is_open_for_claims)

    def test_home_view_does_not_close_ceg_with_available_slots(self):
        """Verifica que a HomeView mantém aberta CEG com vagas mesmo com closes_at expirado."""
        cache.delete('home_ceg_status_sync_throttle')
        client = Client()
        res = client.get('/')
        self.assertEqual(res.status_code, 200)
        self.ceg.refresh_from_db()
        self.assertEqual(self.ceg.status, CEG.Status.OPEN)
        self.assertContains(res, 'Pureflow Open with Available Slots')

    def test_claim_slot_succeeds_on_available_slot_despite_past_closes_at(self):
        """Verifica que o participante consegue dar claim no slot disponível."""
        claim = ClaimService.claim_slot(
            slot_id=self.slot.id,
            name='Test User',
            phone='5511999887766', participant=conta_de_teste(phone='5511999887766', name='Test User')
        )
        self.assertIsNotNone(claim)
        self.slot.refresh_from_db()
        self.assertEqual(self.slot.status, ItemSlot.Status.RESERVED)

    def test_closes_when_all_slots_taken_and_closes_at_in_past(self):
        """Verifica que fecha quando todos os slots foram preenchidos e closes_at passou."""
        # Reserva o único slot
        ClaimService.claim_slot(
            slot_id=self.slot.id,
            name='Test User',
            phone='5511999887766', participant=conta_de_teste(phone='5511999887766', name='Test User')
        )
        # Agora não há vagas disponíveis
        self.assertFalse(self.ceg.is_open_for_claims)
        cache.delete('home_ceg_status_sync_throttle')
        client = Client()
        client.get('/')
        self.ceg.refresh_from_db()
        self.assertEqual(self.ceg.status, CEG.Status.CLOSED)


class CEGProgrammedClaimUnlockTests(TestCase):
    def setUp(self):
        ClaimService.reset_in_memory_counters()
        self.group = KpopGroup.objects.create(name='Aespa', slug='aespa')
        self.era = Era.objects.create(group=self.group, name='Armageddon', slug='armageddon')
        self.ceg = CEG.objects.create(
            era=self.era,
            title='CEG Standby Dynamic Test',
            slug='ceg-standby-dynamic-test',
            status=CEG.Status.SCHEDULED,
            opens_at=timezone.now() + timedelta(seconds=10),
            pix_key='pix@test.com'
        )
        self.item_def = CEGItemDefinition.objects.create(
            ceg=self.ceg,
            name='Photocard Karina',
            member_name='Karina',
            default_price=45.00
        )
        self.cset = CEGSet.objects.create(ceg=self.ceg, set_number=1)
        self.cset.generate_slots()
        self.slot = self.cset.slots.first()

    def test_countdown_seconds_uses_ceiling(self):
        """Verifica se countdown_seconds utiliza arredondamento para cima garantindo sincronia"""
        self.ceg.opens_at = timezone.now() + timedelta(seconds=5.2)
        self.ceg.save(update_fields=['opens_at'])
        self.assertEqual(self.ceg.countdown_seconds, 6)

    def test_claim_at_zero_second_grace_window(self):
        """Garante que requests no segundo zero (dentro de 1s de margem de clock) sejam aceitas com sucesso"""
        self.ceg.opens_at = timezone.now() + timedelta(milliseconds=500)
        self.ceg.save(update_fields=['opens_at'])
        claim = ClaimService.claim_slot(
            slot_id=self.slot.id,
            name='Winter Fan',
            phone='5511999998888',
            social_handle='@winter_fan', participant=conta_de_teste(phone='5511999998888', name='Winter Fan', social_handle='@winter_fan')
        )
        self.assertIsNotNone(claim)
        self.assertEqual(claim.status, Claim.Status.PENDING)

    def test_detail_template_does_not_shadow_is_standby_on_slots(self):
        """Verifica se os cards de slots no template detail.html não sombreiam isStandby localmente"""
        client = Client()
        response = client.get(f'/ceg/{self.ceg.slug}/')
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')

        # O template deve conter o dispatcher de evento de abertura
        self.assertIn("window.dispatchEvent(new CustomEvent('standby-ended'))", content)
        self.assertIn("@standby-ended.window=\"isStandby = false\"", content)

        # O slot x-data NÃO deve declarar 'isStandby:' internamente (evitando shadow de escopo)
        self.assertNotIn("status: 'AVAILABLE',\n                                 isStandby:", content)
        self.assertNotIn("status: 'AVAILABLE',\r\n                                 isStandby:", content)


class CEGBulkPaymentTests(TestCase):
    def setUp(self):
        self.staff_user = User.objects.create_superuser('staff_user', 'staff@test.com', 'password123')
        self.normal_user = User.objects.create_user('normal_user', 'user@test.com', 'password123')
        self.group = KpopGroup.objects.create(name='LE SSERAFIM', slug='le-sserafim')
        self.era = Era.objects.create(group=self.group, name='EASY', slug='easy')
        self.ceg = CEG.objects.create(
            era=self.era,
            title='CEG Bulk Payment Test',
            slug='ceg-bulk-payment-test',
            status=CEG.Status.OPEN,
            opens_at=timezone.now() - timedelta(hours=1),
            pix_key='pix@test.com'
        )
        self.item_def1 = CEGItemDefinition.objects.create(
            ceg=self.ceg,
            name='Photocard Chaewon',
            member_name='Chaewon',
            default_price=45.00
        )
        self.item_def2 = CEGItemDefinition.objects.create(
            ceg=self.ceg,
            name='Photocard Sakura',
            member_name='Sakura',
            default_price=45.00
        )
        self.cset = CEGSet.objects.create(ceg=self.ceg, set_number=1)
        self.cset.generate_slots()
        self.slot1 = self.cset.slots.get(item_definition=self.item_def1)
        self.slot2 = self.cset.slots.get(item_definition=self.item_def2)

        # Reserva o slot1 para um participante
        self.participant = Participant.objects.create(
            name='Fearnot Teste',
            whatsapp='5511999991111',
            username='fearnot'
        )
        self.claim = Claim.objects.create(
            slot=self.slot1,
            participant=self.participant,
            total_price=Decimal('45.00'),
            status=Claim.Status.PENDING
        )
        self.slot1.claimed_by = self.participant
        self.slot1.status = ItemSlot.Status.RESERVED
        self.slot1.save()

    def test_bulk_payment_requires_staff(self):
        """Usuário comum ou anônimo não pode executar bulk_payment"""
        client = Client()
        url = f'/ceg/{self.ceg.slug}/bulk-manage-items/'

        # Anônimo
        res = client.post(url, json.dumps({
            'action': 'bulk_payment',
            'slot_ids': [self.slot1.id, self.slot2.id],
            'field': 'item',
            'value': True
        }), content_type='application/json')
        self.assertEqual(res.status_code, 403)

        # Não-staff
        client.login(username='normal_user', password='password123')
        res = client.post(url, json.dumps({
            'action': 'bulk_payment',
            'slot_ids': [self.slot1.id, self.slot2.id],
            'field': 'item',
            'value': True
        }), content_type='application/json')
        self.assertEqual(res.status_code, 403)

    def test_bulk_payment_success_item_inter_taxa(self):
        """Staff marca slots selecionados como Item Pago, Inter Pago e Taxa Paga"""
        client = Client()
        client.login(username='staff_user', password='password123')
        url = f'/ceg/{self.ceg.slug}/bulk-manage-items/'

        # 1. Item Pago
        res = client.post(url, json.dumps({
            'action': 'bulk_payment',
            'slot_ids': [self.slot1.id, self.slot2.id],
            'field': 'item',
            'value': True
        }), content_type='application/json')
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data['success'])
        self.assertEqual(data['count'], 2)
        self.assertIn('slots', data)
        self.assertEqual(len(data['slots']), 2)
        slot1_data = next(s for s in data['slots'] if s['id'] == self.slot1.id)
        self.assertTrue(slot1_data['is_item_paid'])
        self.assertEqual(slot1_data['status'], ItemSlot.Status.PAID)

        self.slot1.refresh_from_db()
        self.slot2.refresh_from_db()
        self.assertTrue(self.slot1.is_item_paid)
        self.assertEqual(self.slot1.status, ItemSlot.Status.PAID)
        self.assertTrue(self.slot2.is_item_paid)
        self.assertEqual(self.slot2.status, ItemSlot.Status.PAID)

        # 2. Inter Pago
        res = client.post(url, json.dumps({
            'action': 'bulk_payment',
            'slot_ids': [self.slot1.id, self.slot2.id],
            'field': 'inter',
            'value': True
        }), content_type='application/json')
        self.assertEqual(res.status_code, 200)
        self.slot1.refresh_from_db()
        self.slot2.refresh_from_db()
        self.assertTrue(self.slot1.is_frete_inter_paid)
        self.assertTrue(self.slot2.is_frete_inter_paid)

        # 3. Taxa Paga
        res = client.post(url, json.dumps({
            'action': 'bulk_payment',
            'slot_ids': [self.slot1.id, self.slot2.id],
            'field': 'taxa',
            'value': True
        }), content_type='application/json')
        self.assertEqual(res.status_code, 200)
        self.slot1.refresh_from_db()
        self.slot2.refresh_from_db()
        self.assertTrue(self.slot1.is_taxa_aduaneira_paid)
        self.assertTrue(self.slot2.is_taxa_aduaneira_paid)

        # 4. Reverte Item para Pendente (value=False)
        res = client.post(url, json.dumps({
            'action': 'bulk_payment',
            'slot_ids': [self.slot1.id, self.slot2.id],
            'field': 'item',
            'value': False
        }), content_type='application/json')
        self.assertEqual(res.status_code, 200)
        self.slot1.refresh_from_db()
        self.slot2.refresh_from_db()
        self.assertFalse(self.slot1.is_item_paid)
        # Slot 1 tem claim -> RESERVED
        self.assertEqual(self.slot1.status, ItemSlot.Status.RESERVED)
        self.assertFalse(self.slot2.is_item_paid)
        # Slot 2 não tem claim -> AVAILABLE
        self.assertEqual(self.slot2.status, ItemSlot.Status.AVAILABLE)

    def test_bulk_payment_template_buttons(self):
        """Verifica se a página da CEG renderiza os botões de ação em lote para pagamentos e eventos reativos"""
        client = Client()
        client.login(username='staff_user', password='password123')
        res = client.get(f'/ceg/{self.ceg.slug}/')
        self.assertEqual(res.status_code, 200)
        content = res.content.decode('utf-8')

        self.assertIn("bulkSetPayment('item', true)", content)
        self.assertIn("bulkSetPayment('inter', true)", content)
        self.assertIn("bulkSetPayment('taxa', true)", content)
        self.assertIn("Item Pago", content)
        self.assertIn("Inter Pago", content)
        self.assertIn("Taxa Paga", content)
        self.assertIn("slot-payment-updated", content)
        self.assertIn("@slot-payment-updated.window", content)


class CEGShareGeneratorTests(TestCase):
    def setUp(self):
        self.group = KpopGroup.objects.create(name='IVE', slug='ive')
        self.era = Era.objects.create(group=self.group, name='MINE', slug='mine')
        self.ceg = CEG.objects.create(
            era=self.era,
            title='MINE Soundwave',
            slug='ive-mine-sw',
            status=CEG.Status.OPEN,
            opens_at=timezone.now() - timedelta(hours=1),
            pix_key='pix@test.com'
        )
        self.wonyoung_def = CEGItemDefinition.objects.create(
            ceg=self.ceg,
            name='Photocard Wonyoung',
            member_name='Wonyoung',
            order_index=1,
            default_price=Decimal('50.00')
        )
        self.gaeul_def = CEGItemDefinition.objects.create(
            ceg=self.ceg,
            name='Photocard Gaeul',
            member_name='Gaeul',
            order_index=2,
            default_price=Decimal('50.00')
        )
        self.rei_def = CEGItemDefinition.objects.create(
            ceg=self.ceg,
            name='Photocard Rei',
            member_name='Rei',
            order_index=3,
            default_price=Decimal('50.00')
        )

        # Criamos 2 sets
        self.set1 = CEGSet.objects.create(ceg=self.ceg, set_number=1)
        self.set1.generate_slots()
        self.set2 = CEGSet.objects.create(ceg=self.ceg, set_number=2)
        self.set2.generate_slots()

        # No Set 1: Wonyoung reservada, Gaeul e Rei livres
        slot_wonyoung_1 = self.set1.slots.get(item_definition=self.wonyoung_def)
        slot_wonyoung_1.status = ItemSlot.Status.RESERVED
        slot_wonyoung_1.save()

        # No Set 2: Wonyoung reservada, Gaeul reservada, Rei livre
        slot_wonyoung_2 = self.set2.slots.get(item_definition=self.wonyoung_def)
        slot_wonyoung_2.status = ItemSlot.Status.PAID
        slot_wonyoung_2.save()

        slot_gaeul_2 = self.set2.slots.get(item_definition=self.gaeul_def)
        slot_gaeul_2.status = ItemSlot.Status.RESERVED
        slot_gaeul_2.save()

    def test_share_items_aggregation_in_context(self):
        """Verifica se o backend agrega corretamente as vagas abertas por idol para divulgação"""
        client = Client()
        response = client.get(f'/ceg/{self.ceg.slug}/')
        self.assertEqual(response.status_code, 200)

        share_items = response.context['share_items']
        self.assertIsNotNone(share_items)

        items_by_member = {item['member_name']: item for item in share_items}

        # Wonyoung: 0 disponíveis de 2
        self.assertEqual(items_by_member['Wonyoung']['available_count'], 0)
        self.assertEqual(items_by_member['Wonyoung']['total_count'], 2)

        # Gaeul: 1 disponível de 2
        self.assertEqual(items_by_member['Gaeul']['available_count'], 1)
        self.assertEqual(items_by_member['Gaeul']['total_count'], 2)

        # Rei: 2 disponíveis de 2
        self.assertEqual(items_by_member['Rei']['available_count'], 2)
        self.assertEqual(items_by_member['Rei']['total_count'], 2)

        # Preço exibido
        self.assertEqual(response.context['ceg_price_display'], 'R$ 50.00')

    def test_share_modal_elements_rendered_in_template(self):
        """Verifica se os elementos e botões de compartilhamento estão no HTML"""
        client = Client()
        response = client.get(f'/ceg/{self.ceg.slug}/')
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')

        self.assertIn('Divulgar vagas', content)
        self.assertIn('openShareModal()', content)
        self.assertIn('shareModalOpen', content)
        self.assertIn('shareEmoji', content)
        self.assertIn('copyShareText()', content)
        self.assertNotIn('shareWhatsApp()', content)

    def test_home_view_share_generator_for_admin(self):
        """Verifica se o botão Divulgar e o modal estão disponíveis na Home para admin/staff"""
        admin_user = User.objects.create_user(
            username='admin_home_share',
            email='admin_home_share@example.com',
            password='secretpassword',
            is_staff=True
        )
        self.client.force_login(admin_user)
        response = self.client.get('/')
        self.assertEqual(response.status_code, 200)

        # Contexto deve conter o ceg_share_map com dados da CEG
        self.assertIn('ceg_share_map', response.context)
        self.assertIn(self.ceg.id, response.context['ceg_share_map'])

        content = response.content.decode('utf-8')
        # Script com os dados
        self.assertIn('<script id="ceg-share-map-data"', content)
        # Botão Divulgar e chamada Alpine
        self.assertIn('Divulgar', content)
        self.assertIn(f"openShareModal('{self.ceg.id}')", content)
        # Modal e métodos
        self.assertIn('shareModalOpen', content)
        self.assertIn('copyShareText()', content)

    def test_home_view_share_generator_hidden_for_anonymous(self):
        """Verifica que o botão Divulgar e dados de compartilhamento ficam ocultos para usuários comuns"""
        client = Client()
        response = client.get('/')
        self.assertEqual(response.status_code, 200)
        content = response.content.decode('utf-8')

        # Não deve conter os botões nem o script de dados de staff
        self.assertNotIn('<script id="ceg-share-map-data"', content)
        self.assertNotIn('Divulgar', content)
        self.assertNotIn(f"openShareModal('{self.ceg.id}')", content)
















