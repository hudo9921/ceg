"""
GOM de teste para a rodada com joiners antes do lançamento (2026-12-28).

    python manage.py gom_teste criar --dono <usuario> [--abre-em 30]
    python manage.py gom_teste dar <nick#tag> [<nick#tag> ...]
    python manage.py gom_teste reabrir [--abre-em 10]

- criar: GOM "Hudo Teste" (endereço hudo-teste) com chave Pix que não existe, regras e envio, e 5 CEGs:
  uma que abre daqui a X minutos (testar o claim), uma aberta, uma enquete, uma encerrada com a caixa a caminho
  (frete a pagar) e uma encerrada com a caixa já com a GOM (caixinha), mais 3 itens na Vitrine.
- dar: coloca itens no nome de testadores nas etapas finais (item a pagar, frete a pagar, item na caixinha),
  para testarem pagar e pedir envio sem esperar uma caixa de verdade.
- reabrir: devolve a CEG do claim para "abre em X minutos" e solta as vagas, para repetir o teste.

Só mexe na GOM criada por este comando (apresentação começa com MARCA). Para encerrar o teste, arquive a GOM
(`arquivar_gom`): tudo some para os joiners e nada é apagado.
"""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Count, F, Q
from django.utils import timezone

from apps.cegs.models import (CEG, Caixa, CEGItemDefinition, CEGSet, ItemSlot, ItemVitrine, MetodoEnvio)
from apps.goms.models import Gom, GomMembership
from apps.groups.models import Era, KpopGroup
from apps.participants.models import Claim, Participant

SLUG = 'hudo-teste'
MARCA = 'GOM DE TESTE.'
PIX = 'pix-de-teste@example.com'
AVISO = 'CEG de teste: nada aqui é de verdade. Não pague; use "Já paguei" para seguir o fluxo.'
MEMBROS_RESERVA = ('Ana', 'Bia', 'Cami', 'Duda', 'Eli')
MAX_ITENS = 9


def _integrantes(grupo):
    return list(grupo.members.filter(is_former=False).values_list('name', flat=True)[:MAX_ITENS])


def _era(grupo_nome=''):
    """A era mais recente de um grupo do catálogo com pelo menos 4 integrantes atuais (o mais popular, ou o
    grupo pedido). Os itens levam o nome deles. Sem catálogo (banco vazio), cria um grupo de teste."""
    eras = (Era.objects.select_related('group')
            .annotate(n=Count('group__members', filter=Q(group__members__is_former=False))).filter(n__gte=4))
    if grupo_nome:
        eras = eras.filter(Q(group__name__iexact=grupo_nome) | Q(group__slug__iexact=grupo_nome))
        if not eras.exists():
            raise CommandError(f'Não achei o grupo "{grupo_nome}" com integrantes e eras no catálogo.')
    era = eras.order_by(F('group__popularity_rank').asc(nulls_last=True), F('release_date').desc(nulls_last=True),
                        'id').first()
    if era:
        return era, _integrantes(era.group)
    grupo, _ = KpopGroup.objects.get_or_create(slug='grupo-teste', defaults={'name': 'Grupo Teste'})
    era = Era.objects.get_or_create(group=grupo, slug='era-teste', defaults={'name': 'Era Teste'})[0]
    return era, list(MEMBROS_RESERVA)


def _ceg(gom, era, membros, titulo, status, preco='35.00', sets=2, **campos):
    ceg = CEG.objects.create(gom=gom, era=era, title=f'[TESTE] {titulo}', status=status, pix_key=PIX,
                             description=AVISO, **campos)
    for i, nome in enumerate(membros):
        CEGItemDefinition.objects.create(ceg=ceg, name=f'Photocard {nome}', member_name=nome,
                                         default_price=Decimal(preco), order_index=i)
    for n in range(1, sets + 1):
        CEGSet.objects.create(ceg=ceg, set_number=n, is_active=True).generate_slots()
    return ceg


def _gom_teste():
    gom = Gom.objects.filter(slug=SLUG).first()
    if not gom or not gom.bio.startswith(MARCA):
        raise CommandError(f'Não achei a GOM de teste "{SLUG}". Rode "gom_teste criar" antes.')
    return gom


class Command(BaseCommand):
    help = 'Cria e alimenta a GOM de teste (hudo-teste) para testar com joiners.'

    def add_arguments(self, parser):
        sub = parser.add_subparsers(dest='acao', required=True)
        c = sub.add_parser('criar')
        c.add_argument('--dono', required=True, help='usuário da equipe que vira dono da GOM de teste')
        c.add_argument('--abre-em', type=int, default=30, help='minutos até abrir a CEG do claim')
        c.add_argument('--grupo', default='', help='nome do grupo do catálogo (padrão: o mais popular)')
        d = sub.add_parser('dar')
        d.add_argument('quem', nargs='+', help='nick#tag dos testadores')
        r = sub.add_parser('reabrir')
        r.add_argument('--abre-em', type=int, default=10)

    def handle(self, *args, **o):
        getattr(self, o['acao'])(**o)

    @transaction.atomic
    def criar(self, dono, abre_em, grupo, **_):
        if Gom.objects.filter(slug=SLUG).exists():
            raise CommandError(f'A GOM "{SLUG}" já existe. Use "dar" ou "reabrir".')
        user = get_user_model().objects.filter(username=dono, is_active=True).first()
        if not user:
            raise CommandError(f'Usuário "{dono}" não encontrado.')
        agora = timezone.now()
        gom = Gom.objects.create(
            name='Hudo Teste', slug=SLUG, default_pix_key=PIX, pix_nome_recebedor='GOM TESTE', pix_cidade='SAO PAULO',
            bio=f'{MARCA} Usada para testar o site antes do lançamento. Nada aqui é de verdade: não pague nenhum Pix.',
            regras='GOM de teste. Pode reservar, desistir e testar à vontade. Nenhuma cobrança é real.',
            regras_atualizadas_em=agora)
        GomMembership.objects.create(user=user, gom=gom, role='OWNER')
        MetodoEnvio.objects.create(gom=gom, nome='Correios (teste)', descricao='Envio de mentira', ordem=0)
        MetodoEnvio.objects.create(gom=gom, nome='Retirada (teste)', pede_endereco=False, ordem=1)
        era, membros = _era(grupo)

        _ceg(gom, era, membros, 'Abre em breve: teste o claim', CEG.Status.SCHEDULED,
             opens_at=agora + timedelta(minutes=abre_em), prazo_pagamento_item=agora + timedelta(days=3))
        _ceg(gom, era, membros, 'Aberta agora', CEG.Status.OPEN, opens_at=agora, preco='28.00',
             prazo_pagamento_item=agora + timedelta(days=3))
        _ceg(gom, era, membros, 'Enquete: vote nos itens', CEG.Status.POLLING, opens_at=agora + timedelta(days=2), preco='30.00')

        a_caminho = Caixa.objects.create(gom=gom, nome='[TESTE] Caixa a caminho', status=Caixa.Status.ENVIADA,
                                         frete_inter_total=Decimal('120.00'), data_envio=agora.date())
        _ceg(gom, era, membros, 'Encerrada: frete a pagar', CEG.Status.CLOSED, sets=3, caixa=a_caminho,
             frete_inter=Decimal('12.50'), prazo_pagamento_item=agora + timedelta(days=2),
             prazo_pagamento_frete_inter=agora + timedelta(days=5))
        com_gom = Caixa.objects.create(gom=gom, nome='[TESTE] Caixa com a GOM', status=Caixa.Status.ENTREGUE,
                                       data_recebimento=agora.date())
        _ceg(gom, era, membros, 'Encerrada: item na caixinha', CEG.Status.CLOSED, sets=3, caixa=com_gom,
             frete_inter=Decimal('9.00'))

        for i, (titulo, preco) in enumerate([('Álbum lacrado (teste)', '89.90'), ('Photocard avulso (teste)', '25.00'),
                                             ('Lightstick (teste)', '210.00')]):
            ItemVitrine.objects.create(gom=gom, titulo=f'[TESTE] {titulo}', descricao=AVISO, preco=Decimal(preco),
                                       quantidade=2, group=era.group, era=era, destaque=(i == 0))
        self.stdout.write(self.style.SUCCESS(
            f'GOM de teste criada: /gom/{SLUG}/ (dono: {dono}), {era.group.name} · {era.name} com {", ".join(membros)}. '
            f'A CEG do claim abre em {abre_em} min.'))

    @transaction.atomic
    def dar(self, quem, **_):
        gom = _gom_teste()
        frete = CEG.objects.for_gom(gom).get(title__startswith='[TESTE] Encerrada: frete')
        caixinha = CEG.objects.for_gom(gom).get(title__startswith='[TESTE] Encerrada: item na caixinha')
        agora = timezone.now()
        for alvo in quem:
            nick, _, tag = alvo.lstrip('@').partition('#')
            p = Participant.objects.filter(nick__iexact=nick, tag=tag).first()
            if not p:
                self.stderr.write(f'{alvo}: conta não encontrada, pulei.')
                continue
            # (CEG, item pago?, frete pago?): item a pagar; item pago com frete a pagar; tudo pago, na caixinha.
            for ceg, item_pago, frete_pago in ((frete, False, False), (frete, True, False), (caixinha, True, True)):
                slot = (ItemSlot.objects.select_for_update().filter(set__ceg=ceg, status=ItemSlot.Status.AVAILABLE)
                        .order_by('set__set_number', 'id').first())
                if not slot:
                    raise CommandError(f'Acabaram as vagas em "{ceg.title}".')
                slot.status, slot.claimed_by, slot.claimed_at = ItemSlot.Status.RESERVED, p, agora
                slot.is_item_paid, slot.is_frete_inter_paid = item_pago, frete_pago
                slot.save()
                Claim.objects.create(slot=slot, participant=p, total_price=slot.price,
                                     status=Claim.Status.PAID if item_pago else Claim.Status.PENDING,
                                     paid_at=agora if item_pago else None)
            self.stdout.write(self.style.SUCCESS(f'{alvo}: 3 itens (item a pagar, frete a pagar, na caixinha).'))

    @transaction.atomic
    def reabrir(self, abre_em, **_):
        gom = _gom_teste()
        ceg = CEG.objects.for_gom(gom).get(title__startswith='[TESTE] Abre em breve')
        slots = ItemSlot.objects.filter(set__ceg=ceg)
        Claim.objects.filter(slot__in=slots).delete()
        slots.update(status=ItemSlot.Status.AVAILABLE, claimed_by=None, claimed_at=None, is_item_paid=False)
        ceg.status, ceg.opens_at = CEG.Status.SCHEDULED, timezone.now() + timedelta(minutes=abre_em)
        ceg.save(update_fields=['status', 'opens_at'])
        self.stdout.write(self.style.SUCCESS(f'"{ceg.title}" abre de novo em {abre_em} min, com as vagas livres.'))
