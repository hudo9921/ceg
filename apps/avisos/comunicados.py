"""
Comunicados da GOM para quem tem item numa CEG ou numa caixa (decisão de 2026-12-28; tira o grupo de WhatsApp do
meio). Duas ações, sempre disparadas por alguém da equipe com a permissão `joiners.avisar` (nada sai sozinho):

- **Comunicado:** título + texto livres ("chegou no Brasil", "atraso do fornecedor"). Vai para todo mundo com item
  no alvo. Intervalo mínimo de 10 min entre comunicados do mesmo alvo (evita clique duplo e enxurrada).
- **Lembrar quem não pagou:** item, frete internacional ou taxa. Vai só para quem tem esse valor em aberto, com o
  valor de cada um. Uma vez a cada 24 h por alvo e tipo: lembrar é útil, cobrar toda hora vira assédio.

Cada envio vira uma ParticipantNotification (central do /me/ + push pelo sinal de signals.py), na categoria
"comunicados" ou "lembretes", que o joiner pode desligar só no celular. Fica um Comunicado guardado como histórico.
"""
from collections import defaultdict
from datetime import timedelta
from decimal import Decimal

from django.utils import timezone

from .lembretes import NOMES, _brl, _em_aberto, _quando
from .models import Comunicado

INTERVALO_AVISO = timedelta(minutes=10)
INTERVALO_COBRANCA = timedelta(hours=24)
TIPOS_COBRANCA = ('item', 'frete', 'taxa')


class ComunicadoError(Exception):
    pass


class Alvo:
    """Uma CEG ou uma caixa (com as CEGs dela e os itens avulsos)."""

    def __init__(self, ceg=None, caixa=None):
        self.ceg, self.caixa = ceg, caixa
        self.gom = (ceg or caixa).gom

    @property
    def nome(self):
        return self.ceg.title if self.ceg else self.caixa.nome

    @property
    def url(self):
        return f'/ceg/{self.ceg.slug}/' if self.ceg else f'/caixas/{self.caixa.slug}/'

    def cegs(self):
        if self.ceg:
            return [self.ceg]
        return list(self.caixa.cegs.select_related('gom', 'caixa'))

    def filtro(self):
        return {'ceg': self.ceg} if self.ceg else {'caixa': self.caixa}

    def tipos(self):
        """Na caixa só frete e taxa: o item de cada CEG se cobra na própria CEG."""
        return TIPOS_COBRANCA if self.ceg else ('frete', 'taxa')


def destinatarios(alvo):
    from apps.cegs.models import ItemSlot
    from apps.participants.models import Participant
    ids = set(ItemSlot.objects.filter(set__ceg__in=alvo.cegs(), claimed_by__isnull=False)
              .values_list('claimed_by_id', flat=True))
    if alvo.caixa:
        ids |= set(alvo.caixa.itens_individuais.values_list('comprador_id', flat=True))
    return list(Participant.objects.filter(pk__in=ids))


def em_aberto(alvo, tipo):
    """{participant: [quantidade, valor]} do que falta pagar deste tipo, somando as CEGs do alvo."""
    contas = defaultdict(lambda: [0, Decimal('0')])
    for ceg in alvo.cegs():
        for participant, (qtd, valor) in _em_aberto(tipo, ceg).items():
            contas[participant][0] += qtd
            contas[participant][1] += valor
    return contas


def _prazo(alvo, tipo):
    ceg, caixa = alvo.ceg, alvo.caixa or (alvo.ceg.caixa if alvo.ceg else None)
    if tipo == 'item':
        return ceg.prazo_pagamento_item
    campo_caixa = {'frete': 'prazo_frete', 'taxa': 'prazo_taxa'}[tipo]
    campo_ceg = {'frete': 'prazo_pagamento_frete_inter', 'taxa': 'prazo_pagamento_taxa_aduaneira'}[tipo]
    return getattr(caixa, campo_caixa, None) or (getattr(ceg, campo_ceg) if ceg else None)


def _ultimo(alvo, tipo):
    return Comunicado.objects.filter(tipo=tipo, **alvo.filtro()).select_related('enviado_por').first()


def pendencias(alvo, agora=None):
    """Para a tela: por tipo, quantas pessoas devem, quanto, o prazo e se já dá para lembrar de novo."""
    agora = agora or timezone.now()
    linhas = []
    for tipo in alvo.tipos():
        contas = em_aberto(alvo, tipo)
        ultimo = _ultimo(alvo, tipo)
        livre_em = ultimo.criado_em + INTERVALO_COBRANCA if ultimo else None
        linhas.append({
            'tipo': tipo, 'nome': NOMES[tipo], 'pessoas': len(contas), 'total': sum((v for _q, v in contas.values()), Decimal('0')),
            'prazo': _prazo(alvo, tipo), 'ultimo': ultimo,
            'livre_em': livre_em if livre_em and livre_em > agora else None,
        })
    return linhas


def _avisar(participant, gom, titulo, texto, url, categoria):
    from apps.participants.models import ParticipantNotification
    ParticipantNotification.objects.create(
        participant=participant, gom=gom, title=titulo[:200], message=texto, url=url, categoria=categoria,
        notification_type=ParticipantNotification.NotificationType.GENERAL,
    )


def ultimo_aviso(alvo):
    return _ultimo(alvo, Comunicado.Tipo.AVISO)


def enviar_comunicado(alvo, user, titulo, texto, agora=None):
    agora = agora or timezone.now()
    titulo, texto = (titulo or '').strip(), (texto or '').strip()
    if not titulo or not texto:
        raise ComunicadoError('Escreva o título e o texto do comunicado.')
    if len(titulo) > 80 or len(texto) > 500:
        raise ComunicadoError('O título vai até 80 letras e o texto até 500.')
    ultimo = ultimo_aviso(alvo)
    if ultimo and agora - ultimo.criado_em < INTERVALO_AVISO:
        raise ComunicadoError('Um comunicado acabou de sair para esta lista. Espere uns minutos para mandar outro.')
    pessoas = destinatarios(alvo)
    if not pessoas:
        raise ComunicadoError('Ninguém tem item aqui ainda.')
    for p in pessoas:
        _avisar(p, alvo.gom, f'{alvo.gom.name}: {titulo}', f'{alvo.nome}: {texto}', alvo.url, 'comunicados')
    Comunicado.objects.create(gom=alvo.gom, tipo=Comunicado.Tipo.AVISO, titulo=titulo, texto=texto,
                              destinatarios=len(pessoas), enviado_por=user, **alvo.filtro())
    return len(pessoas)


def lembrar_quem_nao_pagou(alvo, tipo, user, agora=None):
    agora = agora or timezone.now()
    if tipo not in alvo.tipos():
        raise ComunicadoError('Tipo de cobrança desconhecido.')
    ultimo = _ultimo(alvo, tipo)
    if ultimo and agora - ultimo.criado_em < INTERVALO_COBRANCA:
        raise ComunicadoError(f'Este lembrete já saiu em {_quando(ultimo.criado_em)}. Dá para mandar de novo 24 h depois.')
    contas = em_aberto(alvo, tipo)
    if not contas:
        raise ComunicadoError(f'Ninguém está devendo {NOMES[tipo]} aqui.')
    prazo = _prazo(alvo, tipo)
    if not prazo:
        quando = ''
    elif prazo < agora:
        quando = f' O prazo venceu em {_quando(prazo)}.'
    else:
        quando = f' O prazo vai até {_quando(prazo)}.'
    for participant, (qtd, valor) in contas.items():
        itens = f'{qtd} ite{"ns" if qtd != 1 else "m"}'
        _avisar(participant, alvo.gom, f'{alvo.gom.name}: falta pagar {NOMES[tipo]}',
                f"'{alvo.nome}': {_brl(valor)} ({itens}).{quando} Pague pelo site, em Pagar.",
                '/me/?tab=pagar', 'lembretes')
    Comunicado.objects.create(gom=alvo.gom, tipo=tipo, titulo=f'Falta pagar {NOMES[tipo]}',
                              texto=f'{len(contas)} pessoa(s), {_brl(sum(v for _q, v in contas.values()))} no total.',
                              destinatarios=len(contas), enviado_por=user, **alvo.filtro())
    return len(contas)
