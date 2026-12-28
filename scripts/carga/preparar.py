"""Cria a CEG de teste e N joiners com sessão (rodar dentro do container: python manage.py shell < /carga/preparar.py).
Escreve /tmp/carga.json com as sessões, o slug e os ids das vagas."""
import json
import os
from datetime import timedelta
from decimal import Decimal

from django.contrib.sessions.backends.db import SessionStore
from django.utils import timezone

from apps.cegs.models import CEG, CEGItemDefinition, CEGSet, Era, ItemSlot
from apps.goms.models import Gom
from apps.groups.models import KpopGroup
from apps.participants.models import Participant

N = int(os.environ.get('JOINERS', 200))
ITENS, SETS = 30, 3
gom = Gom.objects.order_by('id').first() or Gom.objects.create(name='Carga', slug='carga')
era = Era.objects.create(group=KpopGroup.objects.create(name='Grupo Carga', slug='grupo-carga'), name='Era', slug='era-carga')
ceg = CEG.objects.create(era=era, gom=gom, title='CEG Carga', slug='ceg-carga', status=CEG.Status.OPEN,
                         opens_at=timezone.now() - timedelta(minutes=1), pix_key='carga@teste.local')
slots = []
for s in range(1, SETS + 1):
    cset = CEGSet.objects.create(ceg=ceg, set_number=s, is_active=True)
    for i in range(ITENS):
        idef, _ = CEGItemDefinition.objects.get_or_create(ceg=ceg, name=f'PC {i:02d}', defaults={'default_price': Decimal('30')})
        slots.append(ItemSlot.objects.create(set=cset, item_definition=idef, price=Decimal('30')).pk)
sessoes = []
for n in range(N):
    p = Participant.objects.create(name=f'Joiner {n}', whatsapp=f'55119{n:08d}', email=f'j{n}@carga.local',
                                   nick=f'carga{n}', tag='1000')
    st = SessionStore()
    st['participant_id'] = p.pk
    st.create()
    sessoes.append(st.session_key)
json.dump({'slug': ceg.slug, 'slots': slots, 'sessoes': sessoes}, open('/tmp/carga.json', 'w'))
print(f'ok: {len(slots)} vagas, {N} joiners')
