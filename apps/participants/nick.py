"""
Nick#tag: o código que a pessoa passa para receber um repasse (ex.: bia#4821).

- O nick é escolhido pela pessoa no cadastro (3 a 20 letras sem acento, números, `.` e `_`); maiúsculas não contam.
- A tag são 4 números sorteados; nick + tag é único no site. Ao trocar o nick, a tag fica se estiver livre.
- O código não aparece em página pública: só a própria pessoa e a equipe do GOM o veem.
- Achar alguém pelo código tem limite por pessoa (`pode_consultar`), para ninguém varrer códigos.
"""
import re
import secrets

from django.core.cache import cache
from django.db.models.functions import Lower

NICK_RE = re.compile(r'^[A-Za-z0-9._]{3,20}$')
CODIGO_RE = re.compile(r'^\s*@?([A-Za-z0-9._]{3,20})\s*#\s*(\d{4})\s*$')
REGRA = '3 a 20 caracteres: letras sem acento, números, ponto e _.'
CONSULTAS_POR_HORA = 30


def validar(nick):
    """Devolve (nick limpo, erro)."""
    nick = (nick or '').strip().lstrip('@')
    if not nick:
        return '', 'Escolha seu nick.'
    if not NICK_RE.match(nick):
        return nick, f'Nick inválido. {REGRA}'
    return nick, None


def _livre(nick, tag, exceto_pk=None):
    from .models import Participant
    qs = Participant.objects.annotate(nick_min=Lower('nick')).filter(nick_min=nick.lower(), tag=tag)
    if exceto_pk:
        qs = qs.exclude(pk=exceto_pk)
    return not qs.exists()


def sortear_tag(nick, exceto_pk=None):
    for _ in range(200):
        tag = f'{secrets.randbelow(9000) + 1000}'
        if _livre(nick, tag, exceto_pk):
            return tag
    raise ValueError('Nick sem tags livres.')


def definir(participant, nick):
    """Põe o nick (já validado) na conta, mantendo a tag se ela continuar livre. Não salva."""
    if participant.tag and _livre(nick, participant.tag, participant.pk):
        participant.nick = nick
        return
    participant.nick, participant.tag = nick, sortear_tag(nick, participant.pk)


def codigo(participant):
    return f'{participant.nick}#{participant.tag}' if participant.nick and participant.tag else ''


def ler_codigo(texto):
    """'bia#4821' → ('bia', '4821'); qualquer outra coisa → None."""
    m = CODIGO_RE.match(texto or '')
    return (m.group(1), m.group(2)) if m else None


def achar(texto):
    """Conta ativa (com e-mail) dona do código, ou None."""
    from .models import Participant
    partes = ler_codigo(texto)
    if not partes:
        return None
    return (Participant.objects.annotate(nick_min=Lower('nick'))
            .filter(nick_min=partes[0].lower(), tag=partes[1], email__isnull=False).first())


def pode_consultar(participant):
    """Até CONSULTAS_POR_HORA buscas por código por pessoa, por hora."""
    chave = f'nick-consultas:{participant.pk}'
    cache.add(chave, 0, 3600)
    try:
        return cache.incr(chave) <= CONSULTAS_POR_HORA
    except ValueError:
        cache.set(chave, 1, 3600)
        return True
