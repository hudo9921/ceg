"""
Peças da demonstração (docs/DEMO.md): GOM, equipe, joiners e os ajudantes que montam CEGs e claims
com datas no passado. O roteiro em si (que CEG está em que etapa) fica em cenario.py.
"""
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.utils import timezone

from apps.cegs.models import AuditLog, CEG, CEGItemDefinition, CEGSet, ItemSlot, MetodoEnvio, TipoItem
from apps.goms import permissions as perms
from apps.goms.models import AceiteRegras, Gom, GomMembership
from apps.goms.rules import accept_rules
from apps.participants.models import Claim, Endereco, Participant, Seguindo

from . import dados, imagens

AGORA = None


def agora():
    return AGORA or timezone.now()


def dias(n, horas=0, minutos=0):
    return agora() - timedelta(days=n, hours=horas, minutes=minutos)


def datar(obj, **campos):
    """Grava datas de campos auto_now_add (que o save ignora)."""
    type(obj).objects.filter(pk=obj.pk).update(**campos)


def log(gom, tipo, rotulo, quando, participant=None, ceg=None, slot=None, actor=None, **extra):
    return AuditLog.objects.create(
        gom=gom, event_type=tipo, action_label=rotulo, created_at=quando, participant=participant,
        participant_name=participant.display_name if participant else '',
        participant_phone=participant.whatsapp if participant else '', ceg=ceg, slot=slot,
        actor=actor, actor_name=actor.username if actor else '', **extra)


def criar_gom():
    Gom.objects.exclude(slug=dados.GOM_SLUG).update(is_active=False)  # o GOM padrão do banco novo fica fora da vitrine
    gom = Gom.objects.create(
        name=dados.GOM_NOME, slug=dados.GOM_SLUG, bio=dados.BIO, cor_marca='azul', instagram='@fakegom',
        banner_url=imagens.capa('gom-banner', dados.GOM_NOME, 'SHINee · BIGBANG · Baekhyun', '#3B82F6'),
        default_pix_key='fakegom@example.com', pix_nome_recebedor='FAKE GOM DEMO', pix_cidade='SAO PAULO',
        regras=dados.REGRAS, regras_atualizadas_em=dias(60), padrao_prazo_item_dias=3, caixinha_prazo_dias=60,
        pagina_mostrar_agendadas=True, pagina_mostrar_vitrine=True)
    datar(gom, created_at=dias(120))
    from apps.cegs.models import HomeBannerConfig
    HomeBannerConfig.objects.create(
        is_active=True, alt_text='CEGs de SHINee, BIGBANG e Baekhyun',
        banner_light_url=imagens.capa('home-claro', 'SHINee · BIGBANG · Baekhyun', 'CEGs da Fake Gom', '#C084FC', (1600, 500)),
        banner_dark_url=imagens.capa('home-escuro', 'SHINee · BIGBANG · Baekhyun', 'CEGs da Fake Gom', '#4C1D95', (1600, 500)))
    MetodoEnvio.objects.create(gom=gom, nome='Correios (PAC)', descricao='Frete cotado no pedido.', pede_endereco=True, ordem=1)
    MetodoEnvio.objects.create(gom=gom, nome='Retirada em São Paulo', descricao='Metrô Paraíso, sábados.', pede_endereco=False, ordem=2)
    from apps.conversas.models import RespostaPronta
    for i, (titulo, texto) in enumerate(dados.RESPOSTAS):
        RespostaPronta.objects.create(gom=gom, titulo=titulo, texto=texto, ordem=i)
    return gom


def criar_equipe(gom):
    contas = {}
    for username, nome, papel, preset in dados.EQUIPE:
        user = User.objects.create_user(username, f'{username}@example.com', dados.SENHA, first_name=nome)
        lista = sorted(perms.ALL) if preset is None else perms.PRESETS[preset][2]
        GomMembership.objects.create(user=user, gom=gom, role=papel, permissions=lista)
        contas[username] = user
    return contas


def criar_joiners(gom):
    lista = []
    for i, (nome, rede, cidade, uf, cep, bairro) in enumerate(dados.JOINERS, start=1):
        p = Participant.objects.create(name=nome, whatsapp=dados.telefone(i), social_handle=rede,
                                       last_login_at=dias(i % 6, horas=i))
        datar(p, created_at=dias(110 - i * 3))
        p.known_by_goms.add(gom)
        Endereco.objects.create(participant=p, apelido='Casa', nome_destinatario=nome, cep=cep,
                                logradouro='Rua Exemplo', numero=str(100 + i), bairro=bairro, cidade=cidade, uf=uf, padrao=True)
        if i != 2:  # Lucas (2º) ainda não aceitou as regras: mostra o aceite na hora do claim
            accept_rules(p, gom)
            AceiteRegras.objects.filter(participant=p, gom=gom).update(aceito_em=dias(100 - i * 3))
        lista.append(p)
    AuditLog.objects.filter(gom=gom, metadata__acao='regras_aceitas').update(created_at=dias(90))
    return lista


def seguir(p, grupo):
    Seguindo.objects.get_or_create(participant=p, group=grupo, member=None)


def photocard_tipo():
    return TipoItem.objects.filter(nome__icontains='photocard').first() or TipoItem.objects.create(nome='Photocard')


def criar_ceg(gom, era, titulo, itens, preco, n_sets, status, abre, fecha=None, prazo_item=None, criada=None,
              descricao='', custo=None):
    """CEG com um item por integrante/versão (photocard desenhado) e `n_sets` sets com os slots."""
    grupo = era.group
    ceg = CEG.objects.create(
        gom=gom, era=era, title=titulo, description=descricao or f'Photocards de {era.name}. Um set = um card de cada.',
        banner_url=era.banner_url or imagens.capa(f'ceg-{era.id}', grupo.name, era.name, grupo.color_hex),
        status=status, opens_at=abre, closes_at=fecha, prazo_pagamento_item=prazo_item,
        custo_moeda='KRW' if custo else 'BRL', custo_valor=Decimal(custo[0]) if custo else None,
        custo_cambio=Decimal(custo[1]) if custo else None, custo_taxas_brl=Decimal(custo[2]) if custo else None)
    datar(ceg, created_at=criada or (abre - timedelta(days=2)))
    tipo = photocard_tipo()
    for ordem, (membro, versao) in enumerate(itens):
        nome = f'{membro} {versao}'.strip()
        url = imagens.photocard(f'{ceg.slug}-{ordem}', membro, era.name, grupo.name, era.color_hex or grupo.color_hex, versao)
        CEGItemDefinition.objects.create(ceg=ceg, name=nome, member_name=membro, item_type='PHOTOCARD', tipo_item=tipo,
                                         default_price=Decimal(preco), image_url=url, order_index=ordem)
    for n in range(1, n_sets + 1):
        CEGSet.objects.create(ceg=ceg, set_number=n).generate_slots()
    return ceg


def slots_de(ceg):
    return list(ItemSlot.objects.filter(set__ceg=ceg).select_related('set', 'item_definition')
                .order_by('set__set_number', 'item_definition__order_index'))


def reservar(slot, p, quando, pago_em=None, actor=None):
    """Claim no passado (e o pagamento do item, se `pago_em`), com o registro na auditoria."""
    ceg = slot.set.ceg
    slot.claimed_by, slot.claimed_at = p, quando
    slot.is_item_paid = bool(pago_em)
    slot.status = ItemSlot.Status.PAID if pago_em else ItemSlot.Status.RESERVED
    slot.save()
    claim = Claim.objects.create(slot=slot, participant=p, total_price=slot.price,
                                 status='PAID' if pago_em else 'PENDING', paid_at=pago_em)
    datar(claim, claimed_at=quando)
    log(ceg.gom, AuditLog.EventType.CLAIM_SUCCESS, f'Claim de {slot.item_definition.name} (Set #{slot.set.set_number})',
        quando, participant=p, ceg=ceg, slot=slot)
    if pago_em:
        log(ceg.gom, AuditLog.EventType.PAYMENT_ITEM, f'Item {slot.item_definition.name} marcado como pago',
            pago_em, participant=p, ceg=ceg, slot=slot, actor=actor)
    return slot


def pagar_taxas(slots, frete=True, taxa=False, nacional=False):
    campos = {}
    if frete:
        campos['is_frete_inter_paid'] = True
    if taxa:
        campos['is_taxa_aduaneira_paid'] = True
    if nacional:
        campos['is_frete_nacional_paid'] = True
    ItemSlot.objects.filter(pk__in=[s.pk for s in slots]).update(**campos)
