"""
Arquivo de GOM: "começar do zero" sem perder nada (docs/MULTI_GOM_DESIGN.md §2.6).

`arquivar(gom)` faz duas coisas numa transação:
- o GOM atual vira o arquivo: mesmo id e todos os dados (CEGs, caixas, pacotes, cobranças, auditoria), com nome
  "<nome> (arquivo)", endereço "<slug>-arquivo", `is_active=False` e `arquivado=True`;
- nasce um GOM novo com o nome, o endereço e as configurações do antigo (Pix, regras, padrões de CEG, marca,
  formas de envio, respostas prontas e os aceites das regras), sem CEGs, caixas nem vitrine.

Quem vê o quê:
- público e joiners: o arquivo some (todo lugar público já filtra `gom__is_active=True`; o /me/, a coleção e as
  mensagens filtram com `visivel_ao_joiner`). A exportação de dados da LGPD continua trazendo tudo;
- equipe: entra no arquivo pelo seletor de GOM (apps.goms.access aceita GOM arquivado). Quem entra na equipe do
  GOM novo ganha o mesmo papel no arquivo (`espelhar_no_arquivo`), e sai dos dois juntos.
"""
from django.db import transaction
from django.utils import timezone

from .models import AceiteRegras, Gom, GomInvite, GomMembership

# Campos do Gom que não passam para o GOM novo (identidade, estado e a CEG em destaque, que fica no arquivo).
NAO_COPIAR = {'id', 'name', 'slug', 'is_active', 'arquivado', 'arquivado_em', 'continua_em', 'created_at',
              'pagina_ceg_destaque', 'respostas_iniciadas', 'passos_pulados'}


def visivel_ao_joiner(qs, caminho='gom'):
    """Tira do queryset o que é de GOM arquivado ou desativado. `caminho` = lookup até o GOM dono."""
    return qs.filter(**{f'{caminho}__is_active': True})


def corte_avisos(participant):
    """Data do arquivamento mais recente de um GOM com que o joiner tinha vínculo, ou None.
    O aviso do joiner não guarda o GOM, então os anteriores a essa data saem do /me/ (falam de itens do arquivo)."""
    from apps.participants.models import Participant

    from .scoping import participant_gom_filter

    datas = [g.arquivado_em for g in Gom.objects.filter(arquivado=True, arquivado_em__isnull=False)
             if Participant.objects.filter(participant_gom_filter(g), pk=participant.pk).exists()]
    return max(datas, default=None)


def _slug_livre(base):
    slug, n = f'{base}-arquivo'[:60], 2
    while Gom.objects.filter(slug=slug).exists():
        slug, n = f'{base}-arquivo-{n}'[:60], n + 1
    return slug


def _copiar_configuracoes(antigo, novo):
    from apps.cegs.models import ConfiguracaoEnvio, MetodoEnvio
    from apps.conversas.models import RespostaPronta

    cfg = ConfiguracaoEnvio.objects.filter(gom=antigo).first()
    if cfg is not None:
        ConfiguracaoEnvio.objects.create(gom=novo, link_formulario_google=cfg.link_formulario_google,
                                         instrucoes_envio=cfg.instrucoes_envio)
    MetodoEnvio.objects.bulk_create([
        MetodoEnvio(gom=novo, nome=m.nome, descricao=m.descricao, pede_endereco=m.pede_endereco, ativo=m.ativo,
                    ordem=m.ordem) for m in MetodoEnvio.objects.filter(gom=antigo)])
    RespostaPronta.objects.bulk_create([
        RespostaPronta(gom=novo, titulo=r.titulo, texto=r.texto, ordem=r.ordem)
        for r in RespostaPronta.objects.filter(gom=antigo)])
    # Mesmas regras: quem já aceitou não precisa aceitar de novo (a data do aceite original é mantida).
    for a in AceiteRegras.objects.filter(gom=antigo):
        novo_aceite = AceiteRegras.objects.create(participant_id=a.participant_id, gom=novo, texto_hash=a.texto_hash)
        AceiteRegras.objects.filter(pk=novo_aceite.pk).update(aceito_em=a.aceito_em)


def arquivar(antigo, *, equipe=(), criado_por=None):
    """Arquiva `antigo` e cria o GOM novo. `equipe`: [(nome, papel)] que recebem convite no GOM novo.
    Devolve (gom_novo, [(nome, papel, token)])."""
    from .scoping import reset_default_gom_cache

    if antigo.arquivado:
        raise ValueError(f'{antigo.name} já é um arquivo.')
    with transaction.atomic():
        antigo = Gom.objects.select_for_update().get(pk=antigo.pk)
        nome, slug = antigo.name, antigo.slug
        antigo.name = f'{nome} (arquivo)'[:80]
        antigo.slug = _slug_livre(slug)
        antigo.is_active, antigo.arquivado, antigo.arquivado_em = False, True, timezone.now()
        antigo.save()

        novo = Gom(name=nome, slug=slug)
        for field in Gom._meta.concrete_fields:
            if field.name not in NAO_COPIAR:
                setattr(novo, field.attname, getattr(antigo, field.attname))
        novo.save()
        antigo.continua_em = novo
        antigo.save(update_fields=['continua_em'])
        _copiar_configuracoes(antigo, novo)

        convites = []
        for nome_pessoa, papel in equipe:
            _convite, token = GomInvite.create_with_token(gom=novo, role=papel, name=nome_pessoa,
                                                          created_by=criado_por)
            convites.append((nome_pessoa, papel, token))
    reset_default_gom_cache()
    return novo, convites


def espelhar_no_arquivo(membership):
    """Repete papel, permissões e situação do membro nos arquivos do GOM (a equipe do novo cuida do antigo)."""
    for arquivo in Gom.objects.filter(continua_em_id=membership.gom_id, arquivado=True):
        espelho, _ = GomMembership.objects.get_or_create(
            user_id=membership.user_id, gom=arquivo,
            defaults={'role': membership.role, 'invited_by_id': membership.invited_by_id})
        espelho.role, espelho.permissions, espelho.is_active = (membership.role, membership.permissions,
                                                                membership.is_active)
        espelho.save(update_fields=['role', 'permissions', 'is_active'])
