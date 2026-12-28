from django.test import TestCase, Client
from django.contrib.auth import get_user_model
from django.utils import timezone
from apps.cegs.models import CEG, CEGItemDefinition, CEGSet, ItemSlot, ClaimAttemptLog, AuditLog
from apps.groups.models import KpopGroup, Era
from apps.participants.models import Participant
from apps.cegs.audit_service import AuditService

User = get_user_model()


class AuditLogSystemTests(TestCase):
    def setUp(self):
        self.client = Client()
        self.staff_user = User.objects.create_user(
            username='staff_admin',
            password='password123',
            is_staff=True
        )
        self.non_staff_user = User.objects.create_user(
            username='normal_user',
            password='password123',
            is_staff=False
        )

        self.group = KpopGroup.objects.create(name='TWICE')
        self.era = Era.objects.create(group=self.group, name='With YOU-th')
        self.ceg = CEG.objects.create(
            title='CEG TWICE With YOU-th Digipack',
            era=self.era,
            status=CEG.Status.OPEN,
            frete_inter=15.00,
            taxa_aduaneira=8.00,
        )
        self.set_obj = CEGSet.objects.create(ceg=self.ceg, set_number=1)
        self.item_def = CEGItemDefinition.objects.create(
            ceg=self.ceg,
            name='Photocard Jihyo',
            order_index=1
        )
        self.slot = ItemSlot.objects.create(
            set=self.set_obj,
            item_definition=self.item_def,
            price=30.00,
            status=ItemSlot.Status.AVAILABLE
        )

    def test_account_creation_auto_logs(self):
        """Ao criar um participante, um registro de AuditLog deve ser criado automaticamente via signal."""
        p = Participant.objects.create(
            name='Momo Hirai',
            whatsapp='5511988887777',
            social_handle='@momo'
        )

        log = AuditLog.objects.filter(
            event_type=AuditLog.EventType.ACCOUNT_CREATED,
            participant=p
        ).first()

        self.assertIsNotNone(log)
        # O log guarda só o id da conta; nome e telefone vêm dela na hora de mostrar (sem cópia de dado pessoal).
        self.assertEqual((log.participant_name, log.participant_phone), ('', ''))
        self.assertEqual((log.quem_nome, log.quem_telefone), ('Momo Hirai', '5511988887777'))
        self.assertIn(f'joiner #{p.pk}', log.action_label)
        self.assertNotIn('Momo', log.action_label)

    def test_claim_attempt_auto_logs(self):
        """Ao registrar uma tentativa de claim, um AuditLog correspondente deve ser gerado."""
        claim_log = ClaimAttemptLog.objects.create(
            slot=self.slot,
            attempt_number=1,
            participant_name='Sana Minatozaki',
            phone='5511977776666',
            social_handle='@sanacute',
            result=ClaimAttemptLog.Result.SUCCESS,
            details='Venceu corrida de claim'
        )

        audit = AuditLog.objects.filter(
            event_type=AuditLog.EventType.CLAIM_SUCCESS,
            slot=self.slot
        ).first()

        self.assertIsNotNone(audit)
        self.assertEqual(audit.participant_name, 'Sana Minatozaki')
        self.assertEqual(audit.participant_phone, '5511977776666')
        self.assertIn('Sana Minatozaki', audit.action_label)

    def test_toggle_payment_audit_logging(self):
        """Ao alternar status de pagamento de um slot, o evento e o usuário staff devem ser auditados."""
        p = Participant.objects.create(name='Nayeon Im', whatsapp='5511966665555')
        self.slot.claimed_by = p
        self.slot.save()

        # 1. Marca item como pago
        new_val = self.slot.toggle_payment('is_item_paid', value=True, actor=self.staff_user)
        self.assertTrue(new_val)

        log_item = AuditLog.objects.filter(
            event_type=AuditLog.EventType.PAYMENT_ITEM,
            slot=self.slot
        ).first()

        self.assertIsNotNone(log_item)
        self.assertEqual(log_item.actor, self.staff_user)
        self.assertEqual(log_item.participant, p)
        self.assertEqual(log_item.old_value, 'Pendente ⏳')
        self.assertEqual(log_item.new_value, 'Pago ✔')

        # 2. Marca frete internacional como pago
        self.slot.toggle_payment('frete_inter', value=True, actor=self.staff_user)
        log_frete = AuditLog.objects.filter(
            event_type=AuditLog.EventType.PAYMENT_FRETE_INTER,
            slot=self.slot
        ).first()
        self.assertIsNotNone(log_frete)
        self.assertEqual(log_frete.new_value, 'Pago ✔')

        # 3. Marca taxa aduaneira como paga
        self.slot.toggle_payment('taxa_aduaneira', value=True, actor=self.staff_user)
        log_taxa = AuditLog.objects.filter(
            event_type=AuditLog.EventType.PAYMENT_TAXA,
            slot=self.slot
        ).first()
        self.assertIsNotNone(log_taxa)
        self.assertEqual(log_taxa.new_value, 'Pago ✔')

    def test_dashboard_view_staff_security(self):
        """Verifica que apenas usuários staff conseguem acessar a view de auditoria."""
        # Não autenticado
        res_anon = self.client.get('/auditoria/')
        self.assertEqual(res_anon.status_code, 302)

        # Autenticado mas não staff
        self.client.force_login(self.non_staff_user)
        res_user = self.client.get('/auditoria/')
        self.assertEqual(res_user.status_code, 403)

        # Staff autenticado
        self.client.force_login(self.staff_user)
        res_staff = self.client.get('/auditoria/')
        self.assertEqual(res_staff.status_code, 200)
        self.assertContains(res_staff, 'Histórico de atividades')

    def test_dashboard_filtering_and_csv_export(self):
        """Testa filtros e exportação para CSV."""
        self.client.force_login(self.staff_user)

        # Cria participante e claim para gerar logs
        p = Participant.objects.create(name='Mina Myoui', whatsapp='5511955554444')
        self.slot.claimed_by = p
        self.slot.save()
        self.slot.toggle_payment('is_item_paid', value=True, actor=self.staff_user)

        # Filtro por busca textual
        res_q = self.client.get('/auditoria/?q=Mina')
        self.assertEqual(res_q.status_code, 200)
        self.assertContains(res_q, 'Mina Myoui')

        # Filtro por tipo de evento
        res_ev = self.client.get(f'/auditoria/?event_type={AuditLog.EventType.PAYMENT_ITEM}')
        self.assertEqual(res_ev.status_code, 200)
        self.assertContains(res_ev, 'Pagamento Item')

        # Exportação CSV
        res_csv = self.client.get('/auditoria/?export=csv')
        self.assertEqual(res_csv.status_code, 200)
        self.assertEqual(res_csv['Content-Type'], 'text/csv; charset=utf-8')
        self.assertIn('attachment; filename="auditoria_logs_', res_csv['Content-Disposition'])
        content = res_csv.content.decode('utf-8')
        self.assertIn('Mina Myoui', content)
        self.assertIn('Pagamento do Item', content)

    def test_dashboard_filters_packages_and_scopes(self):
        """Testa filtros de Envios Nacionais (PACKAGES_ALL) e escopos por Caixa, Grupo e Era."""
        from apps.cegs.models import Caixa, PacoteNacional
        self.client.force_login(self.staff_user)

        caixa = Caixa.objects.create(nome='Caixa KR 2026-01')
        self.ceg.caixa = caixa
        self.ceg.save()

        p = Participant.objects.create(name='Chaeyoung Son', whatsapp='5511944443333')
        pacote = PacoteNacional.objects.create(
            identificador='PAC-KR-001',
            participant=p,
            status=PacoteNacional.Status.SOLICITADO
        )
        AuditLog.objects.create(
            event_type=AuditLog.EventType.PACKAGE_REQUESTED,
            participant=p,
            participant_name=p.name,
            participant_phone=p.whatsapp,
            pacote_nacional=pacote,
            action_label=f"Solicitação de envio nacional via Minha Caixinha",
            new_value=pacote.identificador,
        )

        # 1. Filtro PACKAGES_ALL
        res_pkg = self.client.get('/auditoria/?event_type=PACKAGES_ALL')
        self.assertEqual(res_pkg.status_code, 200)
        self.assertContains(res_pkg, 'PAC-KR-001')
        self.assertContains(res_pkg, 'Solicitação Envio')

        # 2. Filtro por caixa_id
        res_cx = self.client.get(f'/auditoria/?caixa_id={caixa.id}')
        self.assertEqual(res_cx.status_code, 200)
        self.assertEqual(res_cx.context['caixa_id'], str(caixa.id))
        self.assertIn('cegs_json', res_cx.context)
        self.assertIn('caixas_json', res_cx.context)
        self.assertIn('eras_json', res_cx.context)
        self.assertIn('grupos_json', res_cx.context)

        # 3. Filtro por grupo_id
        res_gp = self.client.get(f'/auditoria/?grupo_id={self.group.id}')
        self.assertEqual(res_gp.status_code, 200)
        self.assertEqual(res_gp.context['grupo_id'], str(self.group.id))

        # 4. Filtro por era_id
        res_era = self.client.get(f'/auditoria/?era_id={self.era.id}')
        self.assertEqual(res_era.status_code, 200)
        self.assertEqual(res_era.context['era_id'], str(self.era.id))

    def test_backfill_comprehensive(self):
        """Testa o backfill histórico completo de participantes, claims, slots quitados e pacotes."""
        from apps.participants.models import Claim
        from apps.cegs.models import PacoteNacional

        # Limpa logs existentes para validar o backfill do zero
        AuditLog.objects.all().delete()

        # 1. Participante sem log
        p = Participant.objects.create(name='Chaeyoung Son', whatsapp='5511944443333')
        # Remove o log criado pelo signal para simular dado pré-existente legado
        AuditLog.objects.filter(participant=p).delete()

        # 2. Slot e Claim pré-existente
        self.slot.claimed_by = p
        self.slot.is_item_paid = True
        self.slot.save()
        claim = Claim.objects.create(
            slot=self.slot,
            participant=p,
            status=Claim.Status.PAID,
            total_price=30.00
        )
        AuditLog.objects.all().delete()

        # 3. Pacote Nacional pré-existente
        pacote = PacoteNacional.objects.create(
            participant=p,
            status=PacoteNacional.Status.ENVIADO,
            transportadora='Jadlog',
            codigo_rastreio='JAD123456'
        )
        AuditLog.objects.all().delete()

        self.assertEqual(AuditLog.objects.count(), 0)

        # Executa backfill
        stats = AuditService.backfill_historical_logs()
        self.assertGreaterEqual(stats['accounts'], 1)
        self.assertGreaterEqual(stats['claims'], 1)
        self.assertGreaterEqual(stats['payments'], 1)
        self.assertGreaterEqual(stats['packages'], 1)
        self.assertGreaterEqual(stats['total'], 4)

        # Verifica presença de cada tipo de evento
        self.assertTrue(AuditLog.objects.filter(event_type=AuditLog.EventType.ACCOUNT_CREATED, participant=p).exists())
        self.assertTrue(AuditLog.objects.filter(event_type=AuditLog.EventType.CLAIM_SUCCESS, slot=self.slot).exists())
        self.assertTrue(AuditLog.objects.filter(event_type=AuditLog.EventType.PAYMENT_ITEM, slot=self.slot).exists())
        self.assertTrue(AuditLog.objects.filter(event_type=AuditLog.EventType.PACKAGE_SENT, pacote_nacional=pacote).exists())

    def test_claim_post_save_signal_safety_net(self):
        """Ao criar um Claim diretamente sem passar pelo engine, o signal deve registrar CLAIM_SUCCESS."""
        from apps.participants.models import Claim
        p = Participant.objects.create(name='Dahyun Kim', whatsapp='5511933332222')
        AuditLog.objects.all().delete()

        claim = Claim.objects.create(
            slot=self.slot,
            participant=p,
            status=Claim.Status.PENDING,
            total_price=30.00
        )

        log = AuditLog.objects.filter(
            event_type=AuditLog.EventType.CLAIM_SUCCESS,
            slot=self.slot,
            participant=p
        ).first()

        self.assertIsNotNone(log)
        self.assertEqual(log.participant, p)
        self.assertIn(f'joiner #{p.pk}', log.action_label)
        self.assertEqual(log.quem_nome, 'Dahyun Kim')

    def test_bulk_allocator_audit_logging(self):
        """Testa se o alocador em lote gera logs ao atribuir, liberar e alternar pagamento."""
        from apps.cegs.services_allocator import BulkJoinerAllocatorService
        p = Participant.objects.create(name='Tzuyu Chou', whatsapp='5511922221111')
        AuditLog.objects.all().delete()

        # 1. Atribuição via grade interativa
        BulkJoinerAllocatorService.save_matrix_allocations(
            ceg=self.ceg,
            updates=[{
                'slot_id': self.slot.id,
                'action': 'assign',
                'participant_id': p.id,
                'is_paid': True
            }]
        )

        self.assertTrue(AuditLog.objects.filter(
            event_type=AuditLog.EventType.SLOT_ASSIGNED,
            slot=self.slot,
            participant=p
        ).exists())

        self.assertTrue(AuditLog.objects.filter(
            event_type=AuditLog.EventType.PAYMENT_ITEM,
            slot=self.slot,
            participant=p
        ).exists())

        # 2. Liberação via grade interativa
        BulkJoinerAllocatorService.save_matrix_allocations(
            ceg=self.ceg,
            updates=[{
                'slot_id': self.slot.id,
                'action': 'release',
            }]
        )

        self.assertTrue(AuditLog.objects.filter(
            event_type=AuditLog.EventType.SLOT_RELEASED,
            slot=self.slot
        ).exists())


class AuditoriaSoComIdTests(TestCase):
    """Reserva, tentativa perdida e fila de espera guardam só o id da conta: nada de nome ou telefone copiado
    nos registros nem no log do servidor. Quem é a pessoa se vê pela conta (quem_nome / quem_telefone)."""

    def test_reserva_e_fila_sem_copia_de_dado_pessoal(self):
        from datetime import timedelta
        from decimal import Decimal
        from apps.cegs.models import ItemWaitingList
        from apps.cegs.services import AddedToWaitingListError, ClaimService
        ClaimService.reset_in_memory_counters()
        era = Era.objects.create(group=KpopGroup.objects.create(name='Grupo Id'), name='Era Id')
        ceg = CEG.objects.create(era=era, title='CEG Id', status=CEG.Status.OPEN, pix_key='pix@teste.local',
                                 opens_at=timezone.now() - timedelta(minutes=1))
        idef = CEGItemDefinition.objects.create(ceg=ceg, name='PC Id', default_price=Decimal('10'))
        slot = ItemSlot.objects.create(set=CEGSet.objects.create(ceg=ceg, set_number=1, is_active=True),
                                       item_definition=idef, price=Decimal('10'))
        ana = Participant.objects.create(name='Ana Secreta', whatsapp='5511977770001', social_handle='@ana.sec')
        bia = Participant.objects.create(name='Bia Secreta', whatsapp='5511977770002')
        with self.assertLogs('cegs.concurrency', level='INFO') as logs:
            ClaimService.claim_slot(slot.id, participant=ana)
            with self.assertRaises(AddedToWaitingListError):
                ClaimService.claim_slot(slot.id, participant=bia)
        texto_log = '\n'.join(logs.output)
        self.assertIn(f'joiner #{ana.pk}', texto_log)
        for segredo in ('Ana Secreta', 'Bia Secreta', '977770001', '977770002', '@ana.sec'):
            with self.subTest(segredo=segredo):
                self.assertNotIn(segredo, texto_log)
                for t in ClaimAttemptLog.objects.all():
                    self.assertNotIn(segredo, f'{t.participant_name}{t.phone}{t.social_handle}{t.details}')
                for a in AuditLog.objects.all():
                    self.assertNotIn(segredo, f'{a.participant_name}{a.participant_phone}{a.action_label}'
                                              f'{a.old_value}{a.new_value}{a.metadata}')
                for w in ItemWaitingList.objects.all():
                    self.assertNotIn(segredo, f'{w.name}{w.phone}{w.social_handle}')
        tentativa = ClaimAttemptLog.objects.get(participant=ana)
        self.assertEqual((tentativa.quem_nome, tentativa.quem_telefone), ('Ana Secreta', '5511977770001'))
        self.assertEqual(ItemWaitingList.objects.get().quem_nome, 'Bia Secreta')
