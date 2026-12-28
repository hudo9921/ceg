"""Confere o resultado (python manage.py shell < /carga/conferir.py): nenhuma vaga com dois donos."""
from django.db.models import Count

from apps.cegs.models import ItemSlot
from apps.participants.models import Claim

ceg_slots = ItemSlot.objects.filter(set__ceg__slug='ceg-carga')
tomadas = ceg_slots.exclude(claimed_by=None).count()
duplas = (Claim.objects.filter(slot__in=ceg_slots).exclude(status='CANCELLED').values('slot')
          .annotate(n=Count('id')).filter(n__gt=1).count())
print(f'vagas: {ceg_slots.count()}  tomadas: {tomadas}  vagas com mais de um dono: {duplas}')
divergentes = sum(1 for s in ceg_slots.select_related('claim') if s.claimed_by_id and getattr(s, 'claim', None)
                  and s.claim.participant_id != s.claimed_by_id)
print(f'vagas em que o dono da vaga e o da reserva não batem: {divergentes}')
