"""
Primeiros passos do painel do GOM: lista de configuração que se marca sozinha olhando os dados.

Nada é feito pelo GOM: cada passo só leva à tela certa. A equipe pode pular qualquer passo (fica em
`Gom.passos_pulados`) e voltar atrás; o cartão some quando todos os passos estão feitos ou pulados.
Cada pessoa só vê os passos que tem permissão de fazer.
"""
from django.urls import reverse


def _perfil(gom):
    return bool(gom.logo_url and gom.bio.strip() and (gom.whatsapp_contato or gom.instagram))


def _pix(gom):
    return bool(gom.default_pix_key.strip())


def _regras(gom):
    return bool(gom.regras.strip())


def _envio(gom):
    from apps.cegs.models import ConfiguracaoEnvio

    if gom.metodos_envio.filter(ativo=True).exists():
        return True
    return ConfiguracaoEnvio.objects.filter(gom=gom).exclude(instrucoes_envio='').exists()


def _padroes(gom):
    return bool(gom.padrao_horario_abertura or gom.padrao_descricao.strip() or gom.padrao_caixa_aberta)


def _equipe(gom):
    return gom.memberships.filter(is_active=True).count() > 1 or gom.invites.filter(accepted_at__isnull=True,
                                                                                     revoked_at__isnull=True).exists()


def _primeira_ceg(gom):
    from apps.cegs.models import CEG

    return CEG.objects.filter(gom=gom).exists()


# (chave, título, explicação, ícone, permissão ou 'OWNER', verificação ou None = a equipe marca, rótulo, url)
PASSOS = [
    ('perfil', 'Monte o perfil', 'Logo, apresentação e um contato para a sua página.', 'store', 'gom.perfil',
     _perfil, 'Abrir perfil', lambda gom: reverse('gom_settings_tab', args=['perfil'])),
    ('pix', 'Cadastre a chave Pix', 'Usada quando a CEG ou a caixa não tem chave própria.', 'qr-code', 'pix.alterar',
     _pix, 'Abrir Pix', lambda gom: reverse('gom_settings_tab', args=['pix'])),
    ('regras', 'Escreva as regras', 'O joiner aceita antes da primeira participação.', 'scroll-text', 'gom.regras',
     _regras, 'Abrir regras', lambda gom: reverse('gom_settings_tab', args=['regras'])),
    ('envio', 'Configure o envio', 'Formas de envio e instruções do envio nacional.', 'truck', 'gom.envio',
     _envio, 'Abrir envio', lambda gom: reverse('gom_settings_tab', args=['envio'])),
    ('padroes', 'Ajuste os padrões de CEG', 'Prazo, horário e descrição que já vêm preenchidos.', 'sliders-horizontal',
     'ceg.padroes', _padroes, 'Abrir padrões', lambda gom: reverse('gom_settings_tab', args=['padroes'])),
    ('equipe', 'Chame a sua equipe', 'Convide admins para ajudar (se trabalhar sozinha, pode pular).', 'users',
     'OWNER', _equipe, 'Abrir equipe', lambda gom: reverse('gom_team')),
    ('ceg', 'Crie a primeira CEG', 'Comece pelo Criar: grupo, era, itens e preços.', 'sparkles', 'ceg.editar',
     _primeira_ceg, 'Ir para o Criar', lambda gom: reverse('creations_hub')),
    ('pagina', 'Veja a sua página', 'Confira como os joiners veem o seu GOM.', 'eye', 'gom.perfil',
     None, 'Abrir página', lambda gom: reverse('gom_public', args=[gom.slug])),
]
CHAVES = {p[0] for p in PASSOS}


def _pode(request, perm):
    from .access import gom_role, has_gom_perm
    from .models import GomMembership

    if perm == 'OWNER':
        return gom_role(request.user, request.active_gom) == GomMembership.Role.OWNER
    return has_gom_perm(request, perm)


def pode_marcar(request, chave):
    """A pessoa pode pular ou voltar este passo? (mesma permissão de fazê-lo)."""
    return any(p[0] == chave and _pode(request, p[4]) for p in PASSOS)


def montar(request):
    """Cartão do Início: None quando não há nada pendente para esta pessoa."""
    gom = getattr(request, 'active_gom', None)
    if gom is None or gom.arquivado:
        return None
    pulados = set(gom.passos_pulados or [])
    passos = []
    for chave, titulo, texto, icone, perm, verificar, cta, url in PASSOS:
        if not _pode(request, perm):
            continue
        feito = bool(verificar(gom)) if verificar else chave in pulados  # passo sem verificação: "Já vi"
        passos.append({'chave': chave, 'titulo': titulo, 'texto': texto, 'icone': icone, 'cta': cta,
                       'url': url(gom), 'feito': feito, 'pulado': not feito and chave in pulados,
                       'manual': verificar is None})
    pendentes = [p for p in passos if not p['feito'] and not p['pulado']]
    if not pendentes:
        return None
    feitos = sum(1 for p in passos if p['feito'])
    return {'passos': passos, 'feitos': feitos, 'resolvidos': len(passos) - len(pendentes), 'total': len(passos),
            'pct': round(100 * (len(passos) - len(pendentes)) / len(passos)), 'comecando': feitos == 0}


def marcar(gom, chave, pular):
    pulados = [c for c in (gom.passos_pulados or []) if c in CHAVES and c != chave]
    if pular:
        pulados.append(chave)
    gom.passos_pulados = pulados
    gom.save(update_fields=['passos_pulados'])


def dispensar(request):
    """Pula de uma vez todos os passos que a pessoa vê e ainda estão pendentes."""
    gom = request.active_gom
    pulados = set(gom.passos_pulados or [])
    pulados.update(p[0] for p in PASSOS if _pode(request, p[4]))
    gom.passos_pulados = sorted(pulados & CHAVES)
    gom.save(update_fields=['passos_pulados'])
