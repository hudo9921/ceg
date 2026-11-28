"""
Roteiro da demonstração (docs/DEMO.md §2): uma CEG em cada etapa da vida, para cada tela ter o que mostrar.

  1. SHINee HARD .............. agendada, abre 3 min depois (segundo zero ao vivo; /demo/ reinicia)
  2. Baekhyun Essence ......... aberta, 60% vendida (Marina tem um item para pagar ao vivo)
  3. BIGBANG MADE ............. fechada e cheia: pagamentos em andamento e dois Pix na fila "Recebi"
  4. SHINee Poet | Artist ..... paga, na Caixa Coreia #12 a caminho (frete cobrado)
  5. BIGBANG10 ................ Caixa Coreia #11 chegou e foi liberada (taxa cobrada, 1 card faltou)
  6. Baekhyun Hello, World .... Caixa #10 entregue; pacotes em todas as etapas do envio
  7. SHINee Atmos ............. enquete de interesse
"""
import random
from datetime import timedelta
from decimal import Decimal

from apps.cegs.models import (AuditLog, Caixa, CaixaItemRate, CEG, CEGInterestVote, ConferenciaChegada,
                              GOMNotification, ItemSlot, ItemVitrine, MetodoEnvio, PacoteNacional)
from apps.groups.models import Era, KpopGroup

from . import imagens
from .construir import agora, criar_ceg, datar, dias, log, pagar_taxas, photocard_tipo, reservar, seguir, slots_de

SHINEE = ['Taemin', 'Minho', 'Key', 'Onew']
BIGBANG = ['G-Dragon', 'Taeyang', 'Daesung']
VERSOES = ['Ver. A', 'Ver. B', 'Ver. C', 'Ver. D']


def _era(grupo, nome):
    return Era.objects.get(group=grupo, name=nome)


def artistas():
    return (KpopGroup.objects.get(name__iexact='SHINee'), KpopGroup.objects.get(name__iexact='BIGBANG'),
            KpopGroup.objects.get(name='Byun Baek-hyun'))


def montar(gom, equipe, joiners):
    rnd = random.Random(42)
    dona = equipe['fake.gom']
    shinee, bigbang, baek = artistas()
    marina, lucas, *outros = joiners
    for p in joiners[::2]:
        seguir(p, shinee)
    for p in joiners[1::3]:
        seguir(p, bigbang)
    for p in joiners[::3]:
        seguir(p, baek)

    # 1. Agendada: o segundo zero ao vivo.
    criar_ceg(gom, _era(shinee, 'HARD'), 'SHINee HARD — PC de pré-venda', [(m, '') for m in SHINEE], '32.00', 3,
              CEG.Status.SCHEDULED, agora() + timedelta(minutes=3), fecha=agora() + timedelta(days=7), criada=dias(1))

    # 2. Aberta, parte vendida.
    c2 = criar_ceg(gom, _era(baek, 'Essence of Reverie'), 'Baekhyun Essence of Reverie — Lucky draw',
                   [('Baekhyun', v) for v in VERSOES], '38.00', 4, CEG.Status.OPEN, dias(2), fecha=agora() + timedelta(days=5),
                   prazo_item=agora() + timedelta(days=2))
    s2 = slots_de(c2)
    for i, slot in enumerate(s2[:10]):
        p = outros[i % len(outros)]
        quando = dias(2, minutos=-(i * 7 + 1)) if i < 7 else dias(0, minutos=40 - i * 3)
        reservar(slot, p, quando, pago_em=quando + timedelta(hours=5) if i < 5 else None, actor=dona)
    reservar(s2[10], marina, dias(0, horas=1))  # Marina paga ao vivo

    # 3. Fechada e cheia: pagamentos em andamento.
    c3 = criar_ceg(gom, _era(bigbang, 'MADE'), 'BIGBANG MADE — Weverse POB', [(m, '') for m in BIGBANG], '45.00', 4,
                   CEG.Status.CLOSED, dias(12), fecha=dias(9), prazo_item=agora() + timedelta(days=1),
                   custo=('600000', '0.0041', '85.00'))
    for i, slot in enumerate(slots_de(c3)):
        p = marina if i == 0 else outros[(i + 3) % len(outros)]
        reservar(slot, p, dias(12, minutos=-i * 2), pago_em=dias(10 - i % 3) if i < 6 else None, actor=dona)

    # 4. Paga, caixa a caminho.
    c4 = criar_ceg(gom, _era(shinee, 'Poet | Artist'), 'SHINee Poet | Artist — Lucky draw', [(m, '') for m in SHINEE],
                   '35.00', 3, CEG.Status.COMPLETED, dias(40), fecha=dias(35), custo=('520000', '0.0041', '70.00'))
    for i, slot in enumerate(slots_de(c4)):
        p = marina if i == 1 else outros[(i + 7) % len(outros)]
        reservar(slot, p, dias(40, minutos=-i), pago_em=dias(38 - i % 4), actor=dona)
    cx12 = _caixa(gom, 'Caixa Coreia #12', Caixa.Status.ENVIADA, dias(6), frete='6.50', prazo_frete=agora() + timedelta(days=5),
                  rastreio='EMS-KR-DEMO-0012')
    _vincular(cx12, c4)
    pagar_taxas([s for s in slots_de(c4)][:7], frete=True)

    # 5. Caixa chegou e foi liberada.
    c5 = criar_ceg(gom, _era(bigbang, 'BIGBANG10'), 'BIGBANG10 — PC set', [(m, '') for m in BIGBANG], '40.00', 3,
                   CEG.Status.COMPLETED, dias(60), fecha=dias(55), custo=('380000', '0.0040', '60.00'))
    for i, slot in enumerate(slots_de(c5)):
        p = marina if i == 2 else outros[(i + 11) % len(outros)]
        reservar(slot, p, dias(60, minutos=-i), pago_em=dias(58), actor=dona)
    cx11 = _caixa(gom, 'Caixa Coreia #11', Caixa.Status.LIBERADA, dias(25), frete='6.00', taxa='9.80',
                  prazo_frete=dias(10), prazo_taxa=agora() + timedelta(days=4), rastreio='EMS-KR-DEMO-0011', chegou=dias(3))
    _vincular(cx11, c5)
    s5 = slots_de(c5)
    pagar_taxas(s5, frete=True)
    pagar_taxas([s for s in s5 if s.claimed_by_id != marina.id][:5], frete=False, taxa=True)
    for definicao in c5.item_definitions.all():
        faltou = 1 if definicao.member_name == 'G-Dragon' else 0
        ConferenciaChegada.objects.create(gom=gom, caixa=cx11, item_definition=definicao, chegou=3 - faltou, atualizado_por=dona)

    # 6. Entregue: pacotes em todas as etapas.
    c6 = criar_ceg(gom, _era(baek, 'Hello, World'), 'Baekhyun Hello, World — PC set', [('Baekhyun', v) for v in VERSOES[:3]],
                   '36.00', 4, CEG.Status.COMPLETED, dias(95), fecha=dias(90), custo=('410000', '0.0040', '55.00'))
    for i, slot in enumerate(slots_de(c6)):
        p = marina if i == 0 else outros[(i + 2) % len(outros)]
        reservar(slot, p, dias(95, minutos=-i), pago_em=dias(93), actor=dona)
    cx10 = _caixa(gom, 'Caixa Coreia #10', Caixa.Status.ENTREGUE, dias(70), frete='6.00', taxa='9.00',
                  prazo_frete=dias(50), prazo_taxa=dias(35), rastreio='EMS-KR-DEMO-0010', chegou=dias(40))
    _vincular(cx10, c6)
    s6 = slots_de(c6)
    pagar_taxas(s6, frete=True, taxa=True)
    _pacotes(gom, s6, marina)

    # 7. Enquete.
    c7 = criar_ceg(gom, _era(shinee, 'Atmos'), 'SHINee Atmos — quem quer?', [(m, '') for m in SHINEE], '34.00', 1,
                   CEG.Status.POLLING, None, criada=dias(3), descricao='Enquete: vote no card que você quer para eu decidir a quantidade.')
    for i, p in enumerate(joiners[2:10]):
        CEGInterestVote.objects.create(ceg=c7, item_definition=c7.item_definitions.all()[i % 4], participant=p)

    _vitrine(gom, shinee, bigbang, baek, joiners)
    return {'marina': marina, 'lucas': lucas, 'c3': c3, 'c2': c2, 'rnd': rnd}


def _caixa(gom, nome, status, enviada, frete, taxa=None, prazo_frete=None, prazo_taxa=None, rastreio='', chegou=None):
    cx = Caixa.objects.create(gom=gom, nome=nome, origem='KR', status=status, codigo_rastreio=rastreio, transportadora='EMS',
                              data_envio=enviada.date(), data_recebimento=chegou.date() if chegou else None,
                              prazo_frete=prazo_frete, prazo_taxa=prazo_taxa, aceita_pedidos=False)
    datar(cx, created_at=enviada - timedelta(days=10))
    CaixaItemRate.objects.create(caixa=cx, tipo_item=photocard_tipo(), frete_unitario=Decimal(frete),
                                 taxa_unitaria=Decimal(taxa or '0'), prazo_frete=prazo_frete, prazo_taxa=prazo_taxa)
    return cx


def _vincular(caixa, ceg):
    ceg.caixa = caixa
    ceg.save(update_fields=['caixa'])
    caixa.propagar_taxas_e_prazos_em_cascata()
    caixa.recalcular_totais_frete_taxa()


def _pacotes(gom, slots, marina):
    """Agrupa os itens por joiner e espalha os pacotes pelas etapas do envio."""
    correio = MetodoEnvio.objects.get(gom=gom, nome__startswith='Correios')
    por_joiner = {}
    for s in slots:
        por_joiner.setdefault(s.claimed_by, []).append(s)
    etapas = ['ENVIADO', 'SOLICITADO', 'EM_PREPARACAO', 'ENVIADO', 'ENTREGUE', 'ENTREGUE', 'SOLICITADO', None]
    for i, (p, itens) in enumerate(por_joiner.items()):
        etapa = etapas[i % len(etapas)]
        if etapa is None:
            continue  # alguns ficam na caixinha, sem pedir envio
        end = p.enderecos.first()
        pac = PacoteNacional.objects.create(
            gom=gom, participant=p, status=etapa, solicitado_em=dias(20 - i), metodo_envio=correio, metodo_nome=correio.nome,
            endereco_destinatario=end.texto_completo(), cep_destinatario=end.cep_formatado,
            valor_frete_nacional=Decimal('22.90') if etapa != 'SOLICITADO' else None, is_frete_pago=etapa in ('ENVIADO', 'ENTREGUE'),
            codigo_rastreio=f'AA{123456780 + i}BR' if etapa in ('ENVIADO', 'ENTREGUE') else '',
            transportadora='Correios' if etapa in ('ENVIADO', 'ENTREGUE') else '',
            data_envio=dias(8 - i % 3) if etapa in ('ENVIADO', 'ENTREGUE') else None,
            data_entrega=dias(3) if etapa == 'ENTREGUE' else None,
            feedback_rating=5 if etapa == 'ENTREGUE' else None,
            feedback_texto='Chegou tudo certinho, obrigada!' if etapa == 'ENTREGUE' else '')
        ItemSlot.objects.filter(pk__in=[s.pk for s in itens]).update(pacote_nacional=pac)
        if etapa in ('ENVIADO', 'ENTREGUE'):
            pagar_taxas(itens, frete=False, nacional=True)
        log(gom, AuditLog.EventType.PACKAGE_REQUESTED, f'Pedido de envio ({len(itens)} itens)', dias(20 - i),
            participant=p, pacote_nacional=pac)


def _vitrine(gom, shinee, bigbang, baek, joiners):
    from apps.conversas import reservas
    tipo = photocard_tipo()
    itens = [
        (shinee, 'HARD', 'Key', 'PC Key — HARD (Smini)', '42.00', 1, True),
        (shinee, 'Atmos', 'Taemin', 'PC Taemin — Atmos (POB)', '55.00', 2, True),
        (bigbang, 'MADE', 'Taeyang', 'PC Taeyang — MADE', '48.00', 1, False),
        (bigbang, 'BIGBANG10', 'Daesung', 'PC Daesung — BIGBANG10', '39.00', 1, False),
        (baek, 'Bambi', 'Baekhyun', 'PC Baekhyun — Bambi (Ver. Jewel)', '45.00', 1, True),
        (baek, 'Hello, World', 'Baekhyun', 'Álbum Hello, World (lacrado)', '120.00', 1, False),
    ]
    criados = []
    for i, (grupo, era_nome, membro, titulo, preco, qtd, destaque) in enumerate(itens):
        era = _era(grupo, era_nome)
        url = imagens.photocard(f'vitrine-{i}', membro, era.name, grupo.name, era.color_hex or grupo.color_hex, 'Pronta entrega')
        criados.append(ItemVitrine.objects.create(gom=gom, titulo=titulo, tipo_item=tipo, group=grupo, era=era, integrante=membro,
                                                  preco=Decimal(preco), quantidade=qtd, image_url=url, destaque=destaque))
    reservas.reservar(criados[0], joiners[3])   # Gabriel reservou o PC do Key
    reservas.reservar(criados[5], joiners[4])
    criados[3].status = ItemVitrine.Status.VENDIDO
    criados[3].save(update_fields=['status'])
    GOMNotification.objects.filter(gom=gom).update(created_at=dias(1))
