"""Perfil de um pedido de reserva (python manage.py shell < /carga/perfil.py): onde vai o tempo e quantas consultas."""
import cProfile, io, json, pstats
from django.db import connection, reset_queries
from django.test import Client
from django.test.utils import CaptureQueriesContext
from apps.cegs.models import ItemSlot
from apps.participants.models import Participant

slot = ItemSlot.objects.filter(set__ceg__slug='ceg-carga', claimed_by=None).first()
p = Participant.objects.filter(email__endswith='@carga.local').order_by('-id').first()
c = Client(HTTP_HOST='localhost')
s = c.session; s['participant_id'] = p.pk; s.save()
c.cookies['sessionid'] = s.session_key
c.post('/ceg/ceg-carga/bulk-claim/', json.dumps({'slot_ids': [ItemSlot.objects.filter(set__ceg__slug='ceg-carga', claimed_by=None).last().pk]}), content_type='application/json')
slot = ItemSlot.objects.filter(set__ceg__slug='ceg-carga', claimed_by=None).first()
pr = cProfile.Profile()
with CaptureQueriesContext(connection) as q:
    pr.enable()
    r = c.post('/ceg/ceg-carga/bulk-claim/', json.dumps({'slot_ids': [slot.pk]}), content_type='application/json')
    pr.disable()
print('status', r.status_code, 'consultas', len(q.captured_queries))
out = io.StringIO()
pstats.Stats(pr, stream=out).sort_stats('cumulative').print_stats(80)
print('\n'.join(l for l in out.getvalue().splitlines() if 'apps/' in l or 'function calls' in l)[:6000])
