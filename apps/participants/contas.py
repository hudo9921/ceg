"""
Quem recebe uma reserva, voto ou item, agora que o e-mail é a identidade (apps/auth_otp/email_login.py).

- Ninguém da equipe cria conta de joiner: só o próprio joiner, entrando com o e-mail.
- O telefone é informado pelo joiner e pode repetir. A equipe acha a conta pelo número COMPLETO (nunca por pedaço,
  para não dar para listar a base) e escolhe a pessoa vendo nome, @ e um pedaço do e-mail.
"""
from .models import Participant, clean_phone_number

SEM_CONTA = ('Nenhuma conta com este telefone. Peça para a pessoa criar a conta no site '
             '(ela entra com o e-mail e informa o telefone).')
VARIAS_CONTAS = 'Mais de uma conta com este telefone. Escolha a pessoa na busca.'


def email_mascarado(email):
    """ma***@gmail.com: dá para a equipe conferir a pessoa sem ver o e-mail inteiro."""
    if not email or '@' not in email:
        return ''
    nome, dominio = email.split('@', 1)
    return f'{nome[:2]}***@{dominio}'


def contas_por_telefone(telefone):
    """Contas (com e-mail) cujo telefone é exatamente este número."""
    numero = clean_phone_number(telefone or '')
    if not numero or len(numero) < 10:
        return []
    return list(Participant.objects.filter(whatsapp=numero, email__isnull=False).order_by('id'))


def joiner_escolhido(gom, *, participant_id=None, telefone=''):
    """Conta que a equipe escolheu. Devolve (participant, erro).

    Pelo id, só vale quem o GOM já conhece ou quem tem exatamente o telefone ou o código nick#tag informado (veio da
    busca); assim ninguém chega a uma conta qualquer chutando números de id."""
    from .nick import achar, ler_codigo
    if ler_codigo(telefone):
        p = achar(telefone)
        if p is None:
            return None, 'Nenhuma conta com esse código.'
        if participant_id and str(p.pk) != str(participant_id):
            return None, 'Joiner não encontrado.'
        return p, None
    numero = clean_phone_number(telefone or '')
    if participant_id:
        try:
            pid = int(participant_id)
        except (TypeError, ValueError):
            return None, 'Joiner não encontrado.'
        p = Participant.objects.for_gom(gom).filter(pk=pid).first()
        if p is None and numero:
            p = Participant.objects.filter(pk=pid, whatsapp=numero, email__isnull=False).first()
        return (p, None) if p else (None, 'Joiner não encontrado.')
    contas = contas_por_telefone(numero)
    if not contas:
        return None, SEM_CONTA
    if len(contas) > 1:
        return None, VARIAS_CONTAS
    return contas[0], None


def conta_da_reserva(participant, telefone, erro=ValueError):
    """Serviços de reserva/voto: usam a conta recebida; sem ela, a conta deste telefone. Nunca criam conta."""
    if participant is not None:
        return participant
    # Mesmo critério da busca da equipe: só contas ativas (com e-mail) e nunca "a primeira" quando há mais de uma,
    # porque o telefone não é verificado e pode repetir.
    contas = contas_por_telefone(telefone)
    if not contas:
        raise erro(SEM_CONTA)
    if len(contas) > 1:
        raise erro(VARIAS_CONTAS)
    return contas[0]
