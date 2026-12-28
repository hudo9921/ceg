"""Reserva do Segundo Zero leve: poucas consultas, 1 auditoria e 1 aviso por reserva, e na abertura um aviso só
que vai somando (docs/BUSINESS_RULES.md, "Reserva leve")."""
import json
from datetime import timedelta
from decimal import Decimal

from django.core.cache import cache
from django.db import connection
from django.test import Client, TestCase
from django.test.utils import CaptureQueriesContext
from django.utils import timezone

from apps.cegs.models import CEG, AuditLog, CEGItemDefinition, CEGSet, GOMNotification, ItemSlot
from apps.cegs.services import ClaimService
from apps.groups.models import KpopGroup, Era
from apps.participants.models import Claim, Participant


class ReservaLeveTests(TestCase):
    def setUp(self):
        cache.clear()
        ClaimService.reset_in_memory_counters()
        era = Era.objects.create(group=KpopGroup.objects.create(name='Grupo Leve'), name='Era Leve')
        self.ceg = CEG.objects.create(era=era, title='CEG Leve', status=CEG.Status.OPEN, pix_key='pix@teste.local',
                                      opens_at=timezone.now() - timedelta(hours=2))
        idef = CEGItemDefinition.objects.create(ceg=self.ceg, name='PC Leve', default_price=Decimal('10'))
        st = CEGSet.objects.create(ceg=self.ceg, set_number=1, is_active=True)
        self.vagas = [ItemSlot.objects.create(set=st, item_definition=idef, price=Decimal('10'), unit_number=i + 1)
                      for i in range(4)]
        self.ana = Participant.objects.create(name='Ana Leve', whatsapp='5511977771111')

    def _cliente(self, p):
        c = Client(HTTP_HOST='localhost')
        s = c.session; s['participant_id'] = p.pk; s.save()
        c.cookies['sessionid'] = s.session_key
        return c

    def _pegar(self, c, ids):
        return c.post(f'/ceg/{self.ceg.slug}/bulk-claim/', json.dumps({'slot_ids': ids}), content_type='application/json')

    def test_poucas_consultas_e_uma_auditoria_por_reserva(self):
        c = self._cliente(self.ana)
        self._pegar(c, [self.vagas[0].pk])  # aquece sessão/regras do GOM
        with CaptureQueriesContext(connection) as q:
            r = self._pegar(c, [self.vagas[1].pk])
        self.assertEqual(r.json()['results'][0]['result'], 'SUCCESS')
        self.assertLessEqual(len(q.captured_queries), 14, '\n'.join(x['sql'][:90] for x in q.captured_queries))
        with CaptureQueriesContext(connection) as q2:
            self._pegar(c, [self.vagas[2].pk, self.vagas[3].pk])
        self.assertLessEqual(len(q2.captured_queries) - len(q.captured_queries), 9, 'cada vaga a mais deve custar pouco')
        claim = Claim.objects.get(slot=self.vagas[1])
        self.assertEqual(AuditLog.objects.filter(slot=self.vagas[1], event_type=AuditLog.EventType.CLAIM_SUCCESS).count(), 1)
        self.assertEqual(GOMNotification.objects.filter(slot=self.vagas[1]).count(), 1)
        self.assertTrue(claim.pk)

    def test_claim_fora_da_reserva_continua_auditado(self):
        """A rede de segurança do sinal continua valendo para claims criados por outros caminhos."""
        self.vagas[0].status, self.vagas[0].claimed_by = ItemSlot.Status.RESERVED, self.ana
        self.vagas[0].save()
        Claim.objects.create(slot=self.vagas[0], participant=self.ana, total_price=Decimal('10'))
        self.assertEqual(AuditLog.objects.filter(slot=self.vagas[0], event_type=AuditLog.EventType.CLAIM_SUCCESS).count(), 1)

    def test_abertura_vira_um_aviso_que_soma(self):
        CEG.objects.filter(pk=self.ceg.pk).update(opens_at=timezone.now() - timedelta(seconds=5))
        self.ceg.refresh_from_db()
        outros = [Participant.objects.create(name=f'Joiner {i}', whatsapp=f'551197777200{i}') for i in range(3)]
        for p, vaga in zip(outros, self.vagas):
            self._pegar(self._cliente(p), [vaga.pk])
        avisos = GOMNotification.objects.filter(ceg=self.ceg, notification_type=GOMNotification.NotificationType.CLAIM)
        self.assertEqual(avisos.count(), 1)
        self.assertIn('3 vagas reservadas', avisos.get().message)
        self.assertEqual(AuditLog.objects.filter(ceg=self.ceg, event_type=AuditLog.EventType.CLAIM_SUCCESS).count(), 3)
        for p in outros:
            self.assertNotIn(p.name, avisos.get().title + avisos.get().message)

    def test_resultado_traz_total_e_so_oferece_pagar_com_pix_configurado(self):
        c = self._cliente(self.ana)
        s = self._pegar(c, [self.vagas[0].pk, self.vagas[1].pk]).json()['summary']
        self.assertEqual((s['succeeded'], s['total_garantido']), (2, '20.00'))
        self.assertFalse(s['pode_pagar'])  # GOM sem nome de recebedor e cidade do Pix: sem "Pagar agora"
        gom = self.ceg.gom
        gom.pix_nome_recebedor, gom.pix_cidade = 'Loja', 'Sao Paulo'
        gom.save()
        self.assertTrue(self._pegar(c, [self.vagas[2].pk]).json()['summary']['pode_pagar'])
