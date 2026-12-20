"""Ajudantes de teste. Só os testes importam daqui."""
from .models import Participant, clean_phone_number


def conta_de_teste(phone, name='', social_handle='', username='', **_):
    """A conta (com e-mail) do joiner deste telefone, criada se ainda não existe; como se ele já tivesse cadastro."""
    from apps.cegs.services import _claim_mutex  # mesma trava das reservas: testes de concorrência no SQLite

    numero = clean_phone_number(phone)
    with _claim_mutex:
        p = Participant.objects.filter(whatsapp=numero).order_by('id').first()
        if p is None:
            p = Participant.objects.create(whatsapp=numero, name=name or f'Joiner {numero[-4:]}', username=username,
                                           social_handle=social_handle, email=f'{numero}@teste.local')
    return p
