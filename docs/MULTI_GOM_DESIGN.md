# MULTI_GOM_DESIGN.md — Plataforma com Vários GOMs

> Status: **aprovado** (23/11/2026). Pré-requisito das Fases 5 (endereços salvos) e 6 (Pix).

## 1. Decisões já tomadas

| Tema | Decisão |
| :--- | :--- |
| Organização | Vários GOMs. Cada GOM tem um **GOM principal** (dono) e **admins de GOM** (ajudantes). O GOM A nunca vê dados do GOM B. |
| Plataforma | Você (superusuário) administra a plataforma: cria GOMs, vê tudo, usa o `/admin/` do Django. |
| Vitrine para o joiner | **Home compartilhada** com CEGs de todos os GOMs (selo e filtro por GOM) **+ página própria** por GOM (`/gom/<slug>/`). |
| Limites do admin de GOM | O dono escolhe o que cada admin pode fazer (§3.1). Gerenciar a equipe (convidar, remover, mudar papel, permissões) é sempre só do dono. |
| Entrada de novos GOMs | **Você cria o GOM e convida o dono** por link (ele define senha e 2FA). Sem cadastro aberto. |

## 2. Modelo de dados

### 2.1. Novos modelos (app `apps.goms`)
- **`Gom`**: `name`, `slug` (único, usado em `/gom/<slug>/`), `logo_url`, `banner_url`, `bio`, `whatsapp_contato`, `instagram`, `is_active`, `created_at`.
  Padrões opcionais para pré-preencher CEGs novas: `default_pix_key`, `default_pix_instructions`.
- **`GomMembership`**: `user` → `User`, `gom` → `Gom`, `role` (`OWNER` | `ADMIN`), `is_active`, `invited_by`, `created_at`. Único por (`user`, `gom`). Um usuário pode estar em mais de um GOM.
- **`GomInvite`**: `gom`, `role`, `name`, `token_hash` (o token só aparece no link), `expires_at` (7 dias), `accepted_at`, `created_by`. Uso único.

### 2.2. Quem pertence a quem
**Ganham `gom` (FK obrigatória):**

| Modelo | Observação |
| :--- | :--- |
| `CEG` | Raiz de sets, itens, slots, claims, votos e lista de espera (herdam pelo pai). |
| `Caixa` | Só agrupa CEGs e itens Mercari **do mesmo GOM** (validado). |
| `ItemIndividual` | Mercari/avulsos; mesmo GOM da caixa. |
| `ItemVitrine` | Pronta entrega. |
| `PacoteNacional` | Um pacote só contém itens de um GOM (cada GOM envia o seu). |
| `GOMNotification` | Central de notificações de cada GOM. |
| `AuditLog` | `gom` opcional (eventos de plataforma ficam sem GOM). |
| `ConfiguracaoEnvio` | Deixa de ser singleton: um por GOM (`OneToOne`). |

**Continuam compartilhados (sem GOM):**
- `Participant`: identidade única do joiner (um login de WhatsApp para todos os GOMs).
- `KpopGroup`, `Era`, `GroupMember`, `TipoItem`: catálogo comum. Qualquer GOM cria; **editar e excluir fica com a plataforma** (evita o GOM A renomear o grupo usado pelo GOM B).
- `HomeBannerConfig`: banner da home compartilhada (plataforma). Cada GOM tem o próprio banner em `Gom.banner_url`.
- `WhatsAppOTP` e o bot da Evolution: um só, da plataforma.

### 2.3. Pix
A hierarquia atual não muda (item → `ceg.pix_key`; frete/taxa → caixa → CEG). Como CEG e caixa passam a ter dono, cada GOM recebe nas próprias chaves. `Gom.default_pix_key` só pré-preenche CEGs novas.

### 2.4. Joiners entre GOMs (LGPD)
- O GOM só enxerga participantes com **vínculo** com ele: claim, item, voto ou pacote de uma CEG/caixa dele (`Participant.objects.for_gom(gom)`).
- **A equipe não cria contas** (desde 2026-12-20): o joiner se cadastra com e-mail; a equipe acha a conta pelo telefone **exato** (mostra só o e-mail mascarado) e só aloca quem já existe (`apps/participants/contas.py`).
- Nome e WhatsApp são do joiner: o GOM só edita os dados de quem ainda nunca fez login. Depois disso, só o próprio joiner altera.

### 2.6. Arquivo de GOM (começar do zero sem perder nada)
`python manage.py arquivar_gom <slug> --equipe Val:OWNER Juno:ADMIN Lisa:ADMIN --site https://<domínio> --confirmar` (sem `--confirmar` só mostra o que faria). Código em `apps/goms/arquivo.py`.
- O GOM atual **vira o arquivo**: mesmo id e todos os dados (CEGs, caixas, vitrine, pacotes, cobranças, auditoria), nome "<nome> (arquivo)", endereço `<slug>-arquivo`, `is_active=False`, `arquivado=True` e `continua_em` apontando para o novo.
- Nasce um **GOM novo** com o nome e o endereço antigos e as configurações: Pix, regras, padrões de CEG, marca, formas de envio, respostas prontas e os aceites das regras (com a data original). Sem CEGs, caixas, vitrine nem joiners conhecidos.
- **Público e joiners não veem o arquivo**: os lugares públicos filtram `gom__is_active=True` (Home, página da CEG e claims dão 404, vitrine, página do GOM, agenda, procurar, repasses); o `/me/`, a coleção, as mensagens e os pedidos de repasse também. Cada aviso do joiner guarda o GOM (`ParticipantNotification.gom`): aviso de GOM arquivado não vai por push (`apps/avisos/signals.py`) nem aparece no `/me/`. Os avisos antigos, de antes desse campo, saem do `/me/` pela data do arquivamento (`corte_avisos`). A exportação de dados (LGPD) continua trazendo tudo.
- **A equipe continua vendo**: `apps.goms.access` aceita membro de GOM arquivado; o seletor mostra o GOM novo primeiro e o arquivo depois, com a faixa `components/_arquivo_gom_banner.html`. Quem entra, muda de papel/permissões ou sai da equipe do GOM novo recebe o mesmo no arquivo (`espelhar_no_arquivo`). Em Plataforma > GOMs o arquivo não pode ser reativado nem receber convite de dono.
- Os convites usam o nome como sugestão de usuário (Val, Juno, Lisa); cada pessoa escolhe a senha e ativa o 2FA. As contas antigas continuam só no arquivo, até alguém removê-las em Equipe.
- Depois de rodar no servidor, **reinicie o app**: `default_gom_id()` fica guardado na memória de cada processo e passa a ser o GOM novo.

## 3. Autorização

- **`get_active_gom(request)`** (`apps/goms/access.py`): é o GOM em que o usuário está atuando, calculado uma vez por requisição. Se ele pertence a mais de um, aparece um seletor de GOM (guardado na sessão). O superusuário pode atuar em qualquer GOM, mas **nunca entra em um sozinho**: sem escolha na sessão, `/painel/` leva para `/plataforma/goms/`, onde ele toca em **Abrir painel** (POST em `gom_switch`). Dentro do painel aparece a faixa `components/_platform_gom_banner.html` ("Você está no painel de X como plataforma", com Trocar GOM e Sair do painel). Sair = POST em `gom_switch` com `gom_id` vazio. Na Auditoria, ações de superusuário ganham a etiqueta "via plataforma". Nos testes, o runner (`apps/core/test_runner.py`) já abre o ValCegs ao logar um superusuário.
- **Funções centrais** (`apps/core/permissions.py`), substituindo os ~40 `is_staff` em Python e os 46 templates:
  - `gom_role(user, gom)` → `OWNER` | `ADMIN` | `None` (superusuário conta como `OWNER`).
  - `GomMemberRequiredMixin`: substitui o `StaffRequiredMixin`, que vira um alias durante a migração.
  - `GomOwnerRequiredMixin`: telas de equipe.
  - Contexto de template: `gom_role`, `is_gom_member`, `is_gom_owner` (no lugar de `request.user.is_staff`).
- **Escopo das consultas:** toda view de backoffice usa `Modelo.objects.for_gom(get_active_gom(request))`. Um objeto de outro GOM responde **404** (não 403, para não revelar que existe).
- **`/admin/` do Django:** só superusuário. Membros de GOM não recebem `is_staff`.
- **2FA:** `requires_two_factor` passa a valer para superusuários e para qualquer membro ativo de GOM.

### 3.1. Permissões por admin
- **Catálogo único:** `apps/goms/permissions.py` (`CATALOG`, 16 chaves em 7 áreas; `PRESETS`: Ajudante completo, Só logística, Só pagamentos, Só criação). Só existe permissão para funcionalidade que existe.
- **Guardadas em** `GomMembership.permissions` (lista). `None` = acesso completo (admins anteriores a esta função). Dono e plataforma sempre têm tudo.
- **Views:** toda view com `StaffRequiredMixin` declara `gom_permission` (chave, tupla = qualquer uma, ou `ANY`). Sem declarar, a view quebra (`ImproperlyConfigured`) e o teste `apps.goms.tests_permissions` falha. Views em função usam `@staff_required('chave')`.
- **Checagens dentro de views públicas** (CEG, enquete): `has_gom_permission(request, 'chave')` + `deny_gom_permission(request, as_json=True)`. Os poderes de staff no claim/voto exigem `pedidos.editar`.
- **Pix (`pix.alterar`, sensível):** sem ela, `pix_fields()` ignora os campos Pix enviados em CEG e caixa (mantém o valor atual ou deixa em branco = Pix padrão do GOM), e o perfil do GOM esconde as chaves. Convites nunca ligam essa permissão.
- **Templates:** `gom_perms` no contexto (`{% if 'ceg.editar' in gom_perms %}`); a sidebar mostra só o que a pessoa pode usar, e `/painel/` leva à primeira tela permitida.
- **Tela:** `/gom/equipe/` (modelos + interruptores por área, prévia do menu, barra "Salvar permissões"). Cada alteração vira um `AuditLog` do GOM (`field_name='permissoes'`) e guarda `permissions_updated_by/at`.

### Testes que garantem o isolamento
- **Matriz entre GOMs:** um membro do GOM B percorre todas as rotas de backoffice com objetos do GOM A e só pode receber 404/403.
- **Matriz de papéis:** um admin recebe 403 nas telas de equipe; o dono recebe 200.
- **Permissões (`apps.goms.tests_permissions`):** toda view de staff declara uma permissão válida; admin limitado leva 403 fora do que pode; Pix ignorado sem `pix.alterar`; convite aplica o modelo.
- **A matriz atual** (anônimo, joiner, usuário comum, staff sem 2FA) continua valendo.

## 4. Experiência

**Plataforma (você):** tela "GOMs" (criar, ativar/desativar, gerar convite do dono) e visão geral com totais por GOM.

**GOM principal:** a tela "Equipe" convida admins (link com validade), remove e troca papéis. A tela "Configurações" (`/gom/configuracoes/<aba>/`, `apps/goms/settings_tabs.py`) tem uma aba por assunto, cada uma com a sua permissão: Perfil (`gom.perfil`), Pix (`pix.alterar`), Envio (`gom.envio`). Plano das próximas abas em `docs/GOM_CUSTOMIZATION_PLAN.md`.

**Página da CEG por permissão:** `CEGDetailView` passa `staff_can` (editar, excluir, pagar, pedidos, espera, valores) e cada
ferramenta da equipe aparece só com a sua permissão (Editar/Recortar/Adicionar avulso → `ceg.editar`; Taxas e prazos →
`caixas.valores`; Alocar joiners e gerenciar reserva → `pedidos.editar`; Fila e logs → `ceg.espera`; Excluir →
`ceg.excluir`; chips de pagamento → `pag.confirmar`). As ações em lote (`bulk_manage_ceg_items`) exigem a permissão de
cada ação (`BULK_ACTION_PERMISSIONS`).

**Admin de GOM:** o mesmo backoffice de hoje, limitado ao GOM em que está atuando.

**Joiner:**
- **Home:** CEGs de todos os GOMs, com selo do GOM e filtro.
- **Página `/gom/<slug>/`:** perfil e CEGs daquele GOM.
- **`/me/`:** agrupado por GOM. Cada bloco tem as próprias chaves Pix, prazos e a "Minha Caixinha" daquele GOM, porque cada GOM envia separado.
- **Notificações:** mostram de qual GOM vieram.

## 5. Migração dos dados atuais

1. Criar o GOM **"ValCegs"** (`slug=valcegs`).
2. Superusuários viram **OWNER** dele (e continuam superusuários). Os demais `is_staff` viram **ADMIN**.
3. Preencher `gom=ValCegs` em todas as linhas existentes. `ConfiguracaoEnvio` id=1 passa a ser a do ValCegs.
4. Só então tornar as FKs obrigatórias (migração em duas etapas, com backup do deploy antes).

Resultado: no dia seguinte à migração, tudo funciona como hoje para o ValCegs.

## 6. Entregas (uma branch a partir de `develop` para cada)

| # | Entrega | O que muda para o usuário |
| :--- | :--- | :--- |
| **M1** ✅ | Fundação: app `goms`, membros, convites, GOM ativo, papéis, 2FA para membros, tela de GOMs da plataforma, tela de equipe | Nada para joiners; você já consegue criar GOMs e convidar donos |
| **M2** ✅ | Dono dos dados: FKs, migração, `for_gom` em todas as views de backoffice, `/admin/` só da plataforma, testes de isolamento | GOMs operam isolados |
| **M3** ✅ | Joiner: selo e filtro na home, `/gom/<slug>/`, `/me/` e Caixinha por GOM | Joiners compram de vários GOMs |
| **M4** ✅ | Configurações por GOM: perfil, Pix padrão, envio, analytics por GOM, visão da plataforma | Cada GOM se configura sozinho |

Depois: **Fase 5** (endereço salvo no perfil do joiner; cada GOM vê o endereço só nos pacotes dele, com registro de acesso) e **Fase 6** (Pix).

### Estado da M1 (entregue)
- **Login do backoffice:** `/entrar/`, para staff e membros, com o mesmo bloqueio por tentativas do `/admin/login/`. Em seguida, o 2FA é obrigatório para membros.
- **Telas:**
  - `/plataforma/goms/` (superusuário): criar GOM, gerar convite do dono, ativar e desativar.
  - `/gom/equipe/` (membros): ver a equipe. O dono convida, troca papéis e remove, sem nunca remover o último dono.
  - `/convite/<token>/`: cria a conta (senha validada) ou vincula a conta já logada. O link tem uso único, vale 7 dias e só o hash fica no banco.
  - `/painel/`: leva cada pessoa à tela inicial do seu papel.
- **Proteção até a M2:** membros **não** recebem `is_staff` e levam 403 nas telas operacionais (CEGs, caixas etc.), que continuam só para staff até os dados terem dono.
- **Migração:** `goms.0002` cria o ValCegs. Superusuários viram donos e os demais `is_staff` viram admins.

### Estado da M2 (entregue)
- **Dono dos dados:** `gom` em CEG, Caixa, ItemIndividual, ItemVitrine, PacoteNacional, GOMNotification e ConfiguracaoEnvio (um por GOM). Em AuditLog é opcional: evento de plataforma fica sem GOM. Todos os registros existentes foram para o ValCegs (`cegs.0034`).
- **Escopo:** `Modelo.objects.for_gom(gom)` (`apps/goms/scoping.py`); os modelos derivados usam o caminho até o dono.
  - `Participant.objects.for_gom(gom)` traz quem o GOM conhece (`known_by_goms`) ou com quem tem claim, item, voto ou pacote.
  - Em todas as views do backoffice, objetos de outro GOM respondem 404.
- **Acesso:**
  - `request.is_gom_staff` e `request.active_gom` vêm do `GomStaffMiddleware`.
  - `StaffRequiredMixin` passou a exigir vínculo com o GOM ativo.
  - Páginas públicas (CEG, caixa, vitrine) usam `can_manage(request, obj)`: as ferramentas de gestão só aparecem para o GOM dono.
- **Plataforma (superusuário):** `/admin/` do Django, banner da home, bot de WhatsApp, editar grupo/era e excluir tipo de item.
- **Joiners:** buscas e listas só com quem o GOM conhece. O cadastro de quem já fez login (`Participant.last_login_at`) não é alterado pela equipe (`apps/goms/joiners.py`).
- **Pacotes:** a "Minha Caixinha" cria um pacote por GOM quando o joiner pede o envio de itens de mais de um GOM.
- **LGPD:** o pedido de exclusão notifica cada GOM que conhece o joiner.
- **Vazamento corrigido:** a página pública da CEG enviava o WhatsApp de quem pegou itens avulsos para qualquer visitante.
- **Teste de isolamento** (`apps/goms/tests_isolation.py`): um membro do GOM B varre todas as rotas com objetos do GOM A. O teste falha se alguma tela mostrar dados do A ou se algum dado do A mudar.

### Estado da M3 (entregue)
- **`/me/`:**
  - Card "Seus GOMs" (`_filtro_goms.html`) com itens, valor pendente e link da página de cada GOM.
  - Escolher um GOM filtra caixas, CEGs e Mercari; o filtro fica empilhado: **GOM → Caixa → CEG**. Também funciona por link, com `?gom=<id>`.
- **Pix:**
  - A chave padrão vem sempre do **mesmo GOM** (`gom_panel.gom_pix_defaults`). Antes, itens sem chave usavam a chave da primeira CEG, que podia ser de outro GOM.
  - Mercari de vários GOMs mostra uma chave por GOM.
  - O grupo "sem caixa" com itens de vários GOMs não mostra chave única e manda pagar pela aba de CEGs.
- **Minha Caixinha:** um formulário/instrução de envio por GOM (`_caixinha_envio_gom.html`), selo do GOM em cada item e um pacote por GOM ao pedir envio.
- **Home:** filtro e selo de GOM, só quando há CEGs de mais de um GOM.
- **`/gom/<slug>/`:** página pública com perfil, CEGs abertas/agendadas e pronta entrega do GOM.
- **Testes:** `apps/participants/tests_multi_gom.py`.

### Estado da M4 (entregue)
- **`/gom/perfil/`** (dono e admins): nome, bio, contatos, logo/banner (upload ou link) e Pix padrão. O endereço (slug) só a plataforma altera.
- **CEG nova** sem chave Pix usa o Pix padrão do GOM.
- **Configuração de envio:** uma por GOM, em Envios Nacionais (desde a M2).
- **Analytics:** filtrados pelo GOM ativo (desde a M2).
- **`/plataforma/goms/`:** CEGs (total e abertas), tamanho da equipe e link da página pública de cada GOM.

## 7. Riscos e cuidados
- **Vazamento entre GOMs** é o risco nº 1. Mitigação: `for_gom` obrigatório, 404 para objetos de outro GOM e a matriz entre GOMs no CI.
- **Muitas telas mudam** (40+ checagens de staff). Mitigação: o alias `StaffRequiredMixin` e entregas pequenas, cada uma com a suíte completa.
- **Slugs continuam únicos na plataforma** (CEG, caixa, vitrine), então as URLs públicas atuais não mudam.

## 8. Fora do escopo por enquanto
Cobrança de mensalidade dos GOMs, domínio próprio por GOM, um bot de WhatsApp por GOM e cadastro aberto de GOMs.
