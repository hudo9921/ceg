# TEMPLATES.md — Guia Completo de Templates & Parciais Modulares

> Documento de referência visual e estrutural para desenvolvedores e agentes de IA.
> **Regra de Ouro:** Nenhum template principal ou parcial deve ultrapassar 200 linhas.
> **Design System:** Paleta bipolar (Soft Y2K no modo claro / Cyber-Luxury no modo escuro) com 100% Lucide Icons (`stroke-width="1.75"`).

---

## 🎨 1. Diretrizes Globais de Interface

- **Paleta Bipolar:**
  - **Modo Claro (Soft Y2K):** Fundo `#F8F7FA`, superfícies brancas `#FFFFFF`, lavanda `#E9D5FF`, blush `#FCE7F3`, menta `#CCFBF1`, manteiga `#FEF9C3` e textos escuros `#1E1B26`.
  - **Modo Escuro (Cyber-Luxury):** Fundo obsidiana `#0B0A0F`, superfícies acrílicas `#14121B` / `#1A1724`, textos prateados `#E2E8F0`, neon pink `#F472B6`, roxo elétrico `#C084FC` e azul gelo `#38BDF8`.
- **Ícones Lucide:** Traço padrão `stroke-width="1.75"`, script local (`static/vendor/lucide-1.78.0.min.js`) com suporte a `alpine:initialized` e evento `icons-refresh`.
- **Imagens em listas e grades:** use a miniatura com fallback e carregamento preguiçoso:
  `<img src="{{ url|thumb }}" data-full="{{ url }}" loading="lazy" decoding="async" ...>`.
  `|thumb` aponta para a versão WebP de 640 px (só para imagens hospedadas por nós; URLs externas passam intactas) e `data-full` é o fallback automático se a miniatura faltar. Banners do topo da página e telas de recorte usam a imagem original, sem lazy.
- **Sem CDN de terceiros:** novas bibliotecas vão para `static/vendor/` (com versão no nome) e são referenciadas com `{% static %}`; o teste `apps.core.tests_security_headers` falha se um template carregar script externo.
- **Zero Emojis Brutos:** Substituir ícones de texto/emojis por componentes Lucide equivalentes. Exceção: o texto gerado para colar em redes sociais ("Gerar Texto"). Ainda há símbolos soltos (✓, ✕, ★, ⚠) em telas antigas, como `_joiner_package_card.html`, `_status_section_pagos_cards.html`, `_caixa_detail_tab_rateio.html` e `_joiner_item_row.html`; troque por Lucide ao mexer nelas.
- **Arquivos acima de 200 linhas (dívida antiga, não aumentar):** `_detail_admin_modals.html` (~1850), `_detail_app_script.html` (~1710), `_creations_app_script.html` (~1310), `base.html` (~700), `_crop_studio_modal.html`, `_creations_action_cards.html` e `_allocator_app_matrix.html`. Ao alterar um deles, mova o trecho mexido para um partial novo (como `_detail_era_picker.html`).
- **Micro-interações:** Sombras sutis (`shadow-xs`, `shadow-sm`), botões elásticos com `active:scale-[0.98]` e gradientes em pílula.

---

## 🗺️ 2. Inventário das Telas Modulares

### 2.1. Vitrine da Home (`home.html` — 72 linhas)
- `_home_soon_rail.html`: "Abrindo em breve": trilho de CEGs agendadas com contagem ao vivo por horário-alvo.
- `_home_chips_bar.html`: Chips `ui-chip` de grupo (com avatar e contagem) que filtram os trilhos.
- `_home_hero_spotlight.html`: Título "CEGs" e banner da plataforma (claro/escuro; edição só para a plataforma).
- `_home_banner_edit_modal.html`: Modal de personalização dos banners da Home exclusivo para staff, com upload direto de arquivos e URLs externas para ambos os modos.
- `_home_filter_bar.html`: Busca sempre visível; GOM, grupo, era, integrante, tipo e ordenação recolhidos em "Filtros" (abrem sozinhos com filtro ativo).
- `_home_group_carousel.html`: Trilho horizontal por grupo (toque, roda do mouse, arrastar e setas `ui-icon-btn` no desktop).
- `_home_ceg_card.html`: Card `ui-card` de CEG aberta: imagem 16:10, grupo · era, título, integrantes, preço e barra de reservas. Mantém os `data-*` dos filtros.
- `_home_bottom_sheet.html`: Gaveta ergonômica móvel que sobe do rodapé ao tocar no card no celular.
- `components/_divulgar_sheet.html` (só equipe, `redes=False`): folha "Divulgar vagas" com o texto para colar nas redes.
- `_home_app_script.html`: Lógica reativa Alpine.js (`homeApp`) para filtragem in-place sem interromper carrosséis.

### 2.2. Detalhe da CEG & Claims (`detail.html` — 104 linhas)
- `_detail_header.html`: Orquestrador da capa panorâmica com ambient blur e dados gerais:
  - `_detail_header_banner.html`: Hero `ui-hero` (imagem inteira sobre fundo desfocado), tags, título e `_detail_countdown_card.html`.
  - `_detail_header_info.html`: Status, caixa, "Divulgar vagas", descrição e a linha de ferramentas da equipe (inclui "Duplicar" e "Avisar joiners").
  - `_detail_header_shipping.html`: Linha compacta da remessa internacional com rastreio.
  - `_detail_header_facts.html`: Fatos rápidos (preço, vagas livres, prazo do item).
  - `_detail_countdown_card.html`: Contagem "Abre em" (pulsa nos últimos 10 s) ou "Aberta agora".
  - `_detail_header_countdown.html`: Só para enquetes, em `ui-*`: "Vote no que você quer", contagem `ui-count` antes de abrir e os fatos Votos / Sets que fecham.
- `_detail_tabs_bar.html`: Linha fixa de chips (Tudo / Set N / Avulsos) e o interruptor "Só disponíveis".
- `_detail_how_to_pay.html`: "Como funciona o pagamento" recolhível: 3 etapas com valores/prazos e a chave Pix do item.
- `_detail_sets_grid.html`: Uma seção por set com barra `ui-seg` de reservas e grade de photocards:
  - `_detail_slot_card.html`: Photocard `ui-pick` 2:3: tocar põe/tira da lista; vaga tomada fica cinza com carimbo.
  - `_detail_slot_shipping_box.html`: Equipe: frete inter e taxa da vaga.
  - `_detail_slot_action.html`: "Adicionar à lista"/"Na lista", "Entrar para reservar" ou quem reservou.
  - `_detail_slot_payment_status.html`: Equipe: chips de pagamento e histórico; joiner: linha do que já foi pago.
- `_detail_avulsos_grid.html`: Seção de itens avulsos (estoque fixo):
  - `_detail_avulso_card.html`: Photocard `ui-pick` com estoque e seletor de quantidade.
  - `_detail_avulso_staff_units.html`: Gaveta retrátil staff com gestão de cada unidade física e toggles de pagamento.
- `_detail_polling_grid.html`: Orquestrador da grade de enquete de demanda:
  - `_detail_polling_card.html`: Item da enquete (`ui-card ui-voto`, selecionado = `is-on`, travado = `is-travado`) com a fila de votos recolhível (nomes só para a equipe).
  - `_detail_polling_vote_modal.html`: barra de votos no lugar da `ui-buybar` e folha "Confirmar seu voto".
  - `_detail_polling_vote_modal.html`: Barra flutuante de votação múltipla e modal de submissão de votos.
- `_detail_claim_modal.html`: Orquestrador de checkout e reservas:
  - `_detail_claim_bar.html`: Barra sticky inferior do **staff** com contador de photocards selecionados e totalizador.
  - `_detail_buybar.html`: Barra de compra do **joiner** (`ui-buybar`): contagem "Abre em" e depois "Pegar meus X" num toque (DESIGN_SYSTEM §10.6).
  - `_detail_result_sheet.html`: Folha de resultado da compra do joiner: foto de cada vaga, Garantido / Espera #n / Perdeu, total garantido e "Pagar agora" só com `summary.pode_pagar` (GOM com Pix QR configurado); sem isso, "Ver meus itens".
  - `_detail_sobre.html`: "Sobre esta CEG" (`<details class="ui-details">`): descrição, remessa e quem organiza. Fechado no celular, aberto a partir de 1024 px. As regras do GOM ficam fora, à vista.
  - `_detail_aviso_abertura.html`: "Me avisa quando abrir" (push 1 h e 5 min antes; `apps/avisos/abertura_views.py`) e "Pôr na agenda" (.ics), dentro do cartão "Abre em".
  - `_detail_claim_bulk_modal.html`: Modal de carrinho multi-slot com submissão atômica e cópia Pix instantânea.
  - `_detail_claim_single_modal.html`: Modal de reserva de slot individual com fallback.
- `_detail_bulk_toolbar.html`: Toolbar flutuante sticky de ações em lote para staff (pagamentos, preços, exclusão e checkout).
- `components/_divulgar_sheet.html` (`preco='cegPriceDisplay'`, `redes=True`): folha "Divulgar vagas" com prévia, contagem de caracteres do X e atalhos para WhatsApp, X e Telegram. O mesmo componente serve o Início.
- `_detail_admin_modals.html`: Suite completa de modais administrativos (Editar CEG, Prazos/Taxas, Slot, Disputa, Avulsos).
- `_detail_era_picker.html`: "Grupo & Era" do Editar CEG. Traz só as eras do grupo da CEG (`group_eras`); "Outro grupo" busca no catálogo (`catalogo_buscar`). Não volte a listar o catálogo inteiro: deixava a página com quase 1 MB.
- `_detail_app_script.html`: Motor Alpine.js (`cegDetailApp`) com carrinho `$store.claimSelection` e contadores.
- `_detail_buy_script.html`: `cegBuyMixin()` com a compra competitiva do joiner (`quickClaim`, lista salva no aparelho, rótulos da barra).

### 2.3. Portal do Participante (`my_claims.html` — 45 linhas)
- `components/_motion_head.html`: carrega o GSAP, o ScrollTrigger e `static/js/motion.js` nas páginas que animam (CEG, Início, Minha conta). `motion-on` esconde os cards das grades `data-motion-grid` até a entrada e sai sozinha em 1,5 s se nada rodar. Ver DESIGN_SYSTEM §7.
- `cegs/partials/_detail_timer_fixo.html`: contagem sempre à vista na CEG em contagem. Quando o cartão "Abre em" sai da tela, uma pílula fixa embaixo (lugar da barra de compra) mostra o tempo; com a barra de compra aberta, sobe para logo acima dela (mede a altura da barra), e o botão da barra mostra só a hora da abertura; some quando a CEG abre; tocar volta ao topo. CSS em `.ui-timer-fixo` (ui.css).
- `_header_notices.html` (P3): topo da conta no visual novo (Olá, nome, WhatsApp, @, "Seu código" nick#tag com Copiar; Editar perfil e Sair), convite para completar o cadastro e os dados do Alpine. Avisos em `_header_notifications.html` (recolhidos, marcar como lido).
- `_tabs_nav.html`: abas do painel no visual novo (P3): **Pagar · Meus itens · Envios** (IDs internos `pagar`, `reservas`, `caixinha`; `?tab=pagar|itens|envios`; sem `?tab=`, abre Pagar se houver cobrança).
- `_itens_section.html` + `_itens_script.html` (P3b): seção **Meus itens**. Claims e itens avulsos numa lista (`items_panel` de `apps/participants/items_panel.py`), agrupada Por GOM / Por CEG / Por caixa (escolha guardada no navegador), filtro por etapa (A pagar, A caminho, No Brasil, Na caixinha, Enviado; vem do `code` do `lifecycle`), busca e barra de 5 etapas por item. Toque no item abre a prévia. Substituiu métricas, filtros, pastas/tabela por CEG e a seção Mercari (partials removidos).
- `_pagar_section.html` + `_pagar_gom.html` (P3): seção **Pagar**. "Você deve R$ X", cobranças agrupadas por GOM (item, frete, taxa, frete nacional), cada uma com prazo e a chave Pix certa. Dados: `charges` de `apps/participants/charges.py` (`build_charges`). Substituiu a Central de Pagamento Rápido e o Semáforo de Prazos (`_quick_pix*` e `_semaforo_prazos.html`, removidos).
- `_caixinha_tab.html` (P3c): aba **Envios** ("Sua caixinha") no visual novo:
  - `_caixinha_prontos.html`: formulário de envio de cada GOM (`_caixinha_envio_gom.html`) e o pedido "Pedir envio de N":
    - `_caixinha_prontos_grid.html`: photocards prontos selecionáveis (`ui-pick` + `ui-tick`, miniatura `|thumb`).
  - `_caixinha_bloqueados.html`: itens que ainda não dá para enviar (`ui-details`, recolhido).
  - `_caixinha_pacotes.html`: pacotes nacionais:
    - `_caixinha_pacotes_andamento.html`: "Pacotes a caminho" com etapas Solicitado → Embalando → Enviado → Entregue (`_pacote_header.html`, `PacoteNacional.step_number`), itens (`_pacote_itens.html`), Pix do frete nacional e ações.
    - `_caixinha_pacotes_recebidos.html`: "Pacotes recebidos" com rastreio, itens e avaliação.
- `_modais.html`: modais no visual novo (`ui-scrim` + `ui-sheet`, sobem de baixo no celular): perfil + privacidade (`_modal_perfil*.html`), prévia do item com as mesmas 5 etapas de Meus itens (`_modal_preview_item.html`) e cancelar/confirmar pacote (`_modal_pacote_acoes.html`).
  - `_modal_perfil_privacidade.html`: Seção LGPD do perfil (baixar meus dados em JSON, pedir exclusão com confirmação `EXCLUIR`, link da política).
- **Página pública `privacidade.html`** (`/privacidade/`): Política de privacidade. O cabeçalho e "quem cuida dos dados" ficam nela; o resto em `templates/legal/`: `_privacidade_dados.html` (dados e bases legais, quem vê, com quem compartilhamos) e `_privacidade_direitos.html` (`#cookies`, `#prazos`, adolescentes, segurança, `#direitos`). Contexto em `privacy_views._contexto_legal()`.
- **Página pública `termos.html`** (`/termos/`): Termos de uso, seções 1 a 4; a parte 2 (GOMs, o que não pode, funcionamento, mudanças e foro) fica em `legal/_termos_gom.html`.
- `partials/_cadastro_legal.html`: no cadastro, o ano de nascimento (select), a caixa de autorização do responsável (aparece de 13 a 17 anos) e o aceite dos Termos e da Política.
- `components/_rodape.html`: rodapé do site (Avisos no celular, Termos de uso, Privacidade, Cookies), incluído no `base.html`.
- Equipe: `goms/equipe_termos.html` (e-mail de recuperação + aceite, uma vez por versão) e `goms/senha/` ("Esqueci a senha": `pedir`, `enviada`, `nova`, `pronta`, e o e-mail em `email.txt`/`assunto.txt`). O convite (`goms/invite_accept.html`) pede e-mail e aceite.
- `_my_claims_app_script.html`: `myClaimsApp` enxuto (~120 linhas): abas com `?tab=` e destaque do menu, seleção da caixinha, modais de pacote, prévia, copiar Pix e avisos.

### 2.4. Hub de Criações & Operações GOM (`creations.html` — 31 linhas)
- `_creations_header.html`: Topo da central com métricas dinâmicas e coroa de gestão.
- `_creations_filter_bar.html`: Categorias (Geral, CEGs, Mercari) e atalhos rápidos.
- `_creations_action_cards.html`: Grade com 8 cards de ação rápida com hover elástico.
- `_creations_tracking_banner.html`: Banner de redirecionamento para o rastreio operacional.
- `_creations_modal_group.html`: Criação e edição de grupos musicais.
- `_creations_modal_era.html`: Criação e edição de Eras com paleta hex.
- `_creations_modal_ceg.html`: Modal mestre de criação de CEGs:
  - `_creations_modal_ceg_info.html`: Informações gerais, contagem regressiva e banner.
  - `_creations_modal_ceg_logistics.html`: Remessa/caixa internacional, prazos, taxas e dados Pix.
  - `_creations_modal_ceg_items.html`: Prateleira dinâmica de photocards, ações em lote e rodapé com totais.
  - `_creations_modal_ceg_item_row.html`: Card de cada photocard com estúdio de recorte e pré-reserva.
  - `_catalogo_picker.html` + `_catalogo_picker_script.html` (`catalogoPicker()`): grupo e era "busca primeiro" no passo 1 (substitui os `<select>`); não achou → adiciona grupo/era na hora (`catalogo_grupo_novo`, `catalogo_era_nova`). O Hub pré-carrega só os grupos usados pelo GOM, os manuais e o top 24; o resto vem de `/creations/catalogo/buscar/`.
  - `_creations_fotos_capas.html` (passo 1), `_creations_fotos_itens.html` (passo 2) e `_creations_fotos_item_escolha.html` (em cada item): fotos já usadas na era escolhida, de CEGs publicadas por qualquer GOM. `Alpine.store('fotosEra')` em `_creations_fotos_script.html` busca `/creations/era/<id>/fotos/` (`catalogo_views.era_fotos`). No passo 1, as capas acompanham o "Título da CEG" enquanto a pessoa digita (`capasPara(titulo)`: CEGs com palavras do título primeiro; a capa da era fica sempre; sem nenhuma parecida, mostra todas).
- `_creations_modal_set.html`: Adição de novos Sets em CEGs existentes.
- `_creations_modal_mercari.html`: Criação de itens avulsos do Mercari JP (dados, comprador, comprovante):
  - `_creations_modal_mercari_col_left.html`: Coluna esquerda com descrição, tipo, link, quantidade, preço e comprador com busca e vínculo automático.
  - `_creations_modal_mercari_col_right.html`: Coluna direita com caixa Mercari, status inicial e upload/Ctrl+V de proof.
- `_creations_modal_tipo_item.html`: Modal sobreposto para cadastro instantâneo de novos Tipos de Item compartilhado no sistema.
- `_creations_app_script.html`: Motor Alpine.js (`creationsHub`) com JSON de grupos/eras/participantes, autocomplete de compradores e clipboard.

### 2.5. Caixas & Remessas Internacionais
- **Dashboard (`caixas_list.html` — 111 linhas):**
  - `_caixas_hero.html`: Hero com KPIs (Coreia, Japão, Trânsito, Chegaram na GOM).
  - `_caixas_filters.html`: Filtros por país de origem e status operacional.
  - `_caixas_quick_modal.html`: Criação rápida de nova caixa com modal translúcido.
  - `_caixas_unlinked_cegs.html`: Alerta inteligente de CEGs sem caixa associada.
  - `_caixas_app_script.html`: Lógica reativa Alpine.js (`caixasApp`).
- **Caixa — visão do joiner no visual novo (P4):** `_caixa_detail_header.html` (etapas `caixa_steps`), `_caixa_detail_joiner_summary.html` ("Sua parte nesta caixa": frete e taxa com a chave Pix da caixa, `parte_rows`), `_caixa_detail_prazos_card.html` (prazos + valor por tipo de item) e `_caixa_detail_joiner_cegs.html`/`_joiner_mercari.html` (seus itens). O joiner não vê outras CEGs da caixa nem o rastreio internacional. Abas de gestão da equipe seguem no estilo antigo até a fase de backoffice.
- **Detalhes da Caixa (`caixa_detail.html` — 59 linhas):**
  - `_caixa_detail_header.html`: Header com status da remessa, frete/taxa e rastreio.
  - `_caixa_detail_cascade_panel.html`: Painel de propagação em cascata com 1 clique.
  - `_caixa_detail_prazos_card.html`: Cards de vencimento de frete e aduana.
  - `_caixa_detail_tabs_nav.html`: Alternador de abas (CEGs, Mercari, Rateio, Custos, Joiners).
  - `_caixa_detail_tab_cegs.html`: Lista de CEGs vinculadas com progresso.
  - `_caixa_detail_tab_mercari.html`: Itens Mercari consolidados na remessa.
  - `_caixa_detail_tab_rateio.html`: Resumo de rateio de frete e imposto por participante.
  - `_caixa_detail_tab_custos.html`: Extrato financeiro da remessa.
  - `_caixa_detail_joiner_summary.html`: Visão consolidada por participante.
  - `_caixa_detail_modal_vincular.html`: Modal de vinculação de novas CEGs.
  - `_caixa_detail_modal_tipo_item.html`: Configuração de taxas por tipo de item.
  - `_caixa_detail_modal_edit_mercari.html`: Edição de itens Mercari na remessa.
  - `_caixa_detail_app_script.html`: Motor Alpine.js (`caixaDetailApp`).
- **Formulário de Caixa (`caixa_form.html` — 65 linhas):**
  - `_caixa_form_identificacao.html`: Nome, código de rastreio, transportadora, status e país de origem.
  - `_caixa_form_custos_pix.html`: Frete internacional, imposto alfandegário, prazos e chaves Pix dedicadas.
  - `_caixa_form_cegs_picker.html`: Seletor com checkboxes de CEGs para vincular à remessa.
  - `_caixa_form_caixinha.html`: "Caixinha aberta para pedidos" (mostrar na lista, pedidos até, como participar).
- **Caixinhas abertas (`cegs/caixinhas.html`, `/caixinhas/`):** caixas de todos os GOMs que aceitam pedidos agora
  (regra em `apps/cegs/caixinhas.py`), chips por origem (`?origem=JP`) e por GOM (`?gom=<slug>`), 24 por página. Card
  `cegs/partials/_caixinha_aberta_card.html` (também no trilho `goms/partials/_loja_caixinhas.html` da página do GOM).
  Na caixa aberta, `_caixa_detail_como_participar.html` mostra o prazo e o texto da GOM para qualquer visitante.
- **Transferência para Vitrine (`caixa_transfer_vitrine.html` — 29 linhas):**
  - `_caixa_transfer_banner.html`: Banner da remessa com status e contador de itens disponíveis.
  - `_caixa_transfer_table.html`: Grade de itens não claimados com preços de venda editáveis e seleção em lote.
  - `_caixa_transfer_empty.html`: Estado vazio amigável quando todos os itens já foram claimados.
  - `_caixa_transfer_script.html`: Motor Alpine.js (`transferVitrineApp`).

### 2.6. Vitrine de Pronta Entrega
- **Listagem Pública (`vitrine.html`), visual novo (P4):**
  - `_vitrine_hero.html`: título "Vitrine", contagem de disponíveis e "Adicionar item" para a equipe.
  - `_vitrine_filters.html` (+ `_search`, `_pills`, `_dropdowns`): busca e ordem; tipos e subtipos de photocard em chips; grupo, era, integrante e status em "Filtros" (recolhido).
  - `_vitrine_grid.html` + `_vitrine_card_item.html`: photocards (`ui-pick`/`ui-pc`, `|thumb`) com Destaque/Reservado/Vendido; os `data-*` do card alimentam filtro, ordem e a ficha (`openCard`). Equipe do GOM dono: Editar e Marcar vendido/Disponibilizar.
  - `_vitrine_modal_detail.html`: ficha (`ui-sheet`) com "Tenho interesse · falar no WhatsApp" para o WhatsApp do GOM dono do item (`Gom.whatsapp_contato`).
- **Formulário de Item (`vitrine_form.html` — 55 linhas):**
  - `_vitrine_form_fields.html`: Título, categoria, grupo, era, integrante com sugestões, preço, estoque e status.
  - `_vitrine_form_grupo.html`: Grupo / Solista por busca no catálogo (`catalogo_buscar`, liberada para `ceg.editar` ou `vitrine.editar`); o grupo escolhido traz eras e integrantes. Na edição, `grupo_inicial` (vitrine_views.py). Não liste o catálogo inteiro no formulário.
  - `_vitrine_form_image.html`: Upload de arquivo, URL externa e prévia reativa com correção de `previewSrc`.
  - `_vitrine_form_extra.html`: Descrição complementar, remessa/caixa de origem e toggle de destaque.
  - `_vitrine_form_script.html`: Motor Alpine.js (`vitrineFormApp`).

### 2.7. Analytics & Inteligência de Vendas
- **Pipeline de Status (`ceg_status.html` — 54 linhas):**
  - `_status_top_nav.html`: Top navigation com atalhos de gestão.
  - `_status_lifecycle_cards.html`: Cards KPI do ciclo de vida (Ativas, Vagas, Fechados, Pagos, Terminados).
  - `_status_header_filters.html` & `_status_category_bar.html`: Filtros cirúrgicos por grupo/era/categoria.
  - `_status_occupancy_bar.html`: Taxa de ocupação dos slots em tempo real.
  - `_status_section_incomplete.html`: Painel de Sets com vagas abertas e gerador de divulgação. Montado no navegador (x-for sobre `sets-incomplete-data`, 20 por vez com "Mostrar mais"); card em `_status_incomplete_card.html`.
  - `_status_section_fechados.html`: Painel de Sets 100% fechados aguardando pagamento.
  - `_status_section_pagos.html`: Painel de Sets quitados com timelines de frete e aduana.
  - `_status_section_cegs_table.html`: Tabela analítica geral de CEGs com edição inline. Linhas montadas no navegador (x-for sobre `cegs-overview-data`, 20 por vez); linha em `_status_cegs_row.html`. A view acrescenta `foto`/`thumb` a cada linha.
  - `_status_mercari_pipeline.html`: Tabela de compras avulsas no Japão.
  - `_status_modal_edit_ceg.html` & `_status_modal_add_set.html`: Modais administrativos integrados.
  - `_status_app_script.html`: Motor Alpine.js (`cegStatusApp`).
- **Dashboard Financeiro (`dashboard.html` — 47 linhas):**
  - `_analytics_dashboard_header.html` & `_analytics_dashboard_filters.html`: Header e filtros de período.
  - `_analytics_dashboard_financial_cards.html`: 5 cards de faturamento (Faturado, Falta Pagar, Já Vendido, Para Vender, Total).
  - `_analytics_dashboard_operational_kpis.html`: Ocupação de slots, colecionadores únicos, ticket médio e claims.
  - `_analytics_dashboard_charts.html`: Gráficos Chart.js (Fluxo mensal e Donut de receita).
  - `_analytics_dashboard_inventory_table.html`: Tabela consolidada de inventário por CEG/Era.
  - `_analytics_dashboard_rankings.html`: Ranking de integrantes mais disputados e sets quase fechando.
  - `_analytics_dashboard_charts_script.html`: Script Chart.js com cores dinâmicas para Dark/Light Mode.
- **Relatório de Vendas / DRE (`sales_report.html` — 37 linhas):**
  - `_sales_header.html`, `_sales_kpis.html`, `_sales_filters.html`, `_sales_table.html`, `_sales_export_modal.html`, `_sales_app_script.html`.

### 2.8. Logística Nacional & Consulta Joiner
- **Consulta Joiner 360º (`consulta_joiner.html` — 49 linhas):**
  - `_joiner_selector.html`: Uma caixa de busca com sugestões na hora; sem joiner escolhido, atalhos para quem tem itens **prontos** (mesma lista do "Montar pacote"), que abrem já empacotando.
  - `_joiner_summary.html`: Resumo 360º (P5): quem é, WhatsApp, "Empacotar prontos (N)" (`packReady()`), 4 números (a receber, já pago, prontos, enviados) e as etapas como filtro (`joiner_stage_chips`).
  - `_joiner_items_table.html`: Tabela completa de itens com botões rápidos de quitação de pagamento.
  - `_joiner_packages_section.html`: Histórico de envios e pacotes nacionais gerados.
- **Central de Envios Nacionais (`envios_nacionais.html` — 30 linhas):**
  - `_envios_header.html`, `_envios_metrics.html`, `_envios_filters.html`: KPIs e busca de envios pendentes.
  - `_envios_grid.html`: Grade de solicitações de envio aguardando despacho.
  - `_envios_package_card.html`: Card de pacote com itens, transportadora e etiqueta:
    - `_envios_package_items_list.html`: Listagem detalhada de photocards e compras com fotos ampliáveis, integrante e CEG.
  - `_envios_modal_dispatch.html`: Modal de despacho com inserção de código de rastreamento.
  - `_envios_modal_edit.html`: Modal de edição operacional de pacotes.
  - **Montar pacote** (`montar_pacote.html` + `_montar_pacote_card.html`, rota `/envios/montar/`, `apps/cegs/montar_pacote_views.py`): página para o GOM montar pacote sem pedido do joiner, aberta pelo botão "Montar pacote (N)" do topo de Envios. Um card por joiner com itens prontos (`apps/cegs/empacotar.py`: `joiners_prontos` conta, `itens_prontos` traz as fotos só da página), mais itens primeiro, busca por nome/@/WhatsApp e 24 por página (`_notificacoes_pagination.html`). Avisa se o joiner já tem pacote aberto. "Empacotar" abre a Consulta 360° com `?empacotar=1`, que seleciona os prontos e abre o empacotamento uma vez (`packReadyFromUrl` em `_joiner_app_modals.html`); esse link tem `data-sem-painel`, o nome abre a ficha lateral.
  - `_envios_modal_frete.html`: "Informar frete" do pedido de envio (só o valor; cobrança, etapa e aviso são automáticos).
  - `_envios_modal_image_zoom.html`: Lightbox de zoom de alta definição para conferência visual dos photocards pela GOM.
  - `_envios_app_script.html`: Motor Alpine.js (`enviosApp`).

### 2.9. Ferramentas Operacionais & Administração
- **Alocador em Massa (`bulk_allocator.html` — 40 linhas):**
  - `_allocator_header.html`, `_allocator_tabs_nav.html`, `_allocator_paste_input.html`, `_allocator_matrix_table.html`, `_allocator_app_script.html`.
- **Auditoria & Logs (`auditoria.html` — 27 linhas):**
  - `_auditoria_header.html`, `_auditoria_kpi_cards.html`, `_auditoria_filters.html`, `_auditoria_table.html`, `_auditoria_modal_detail.html`, `_auditoria_app_script.html`.
- **Central de Notificações da GOM (`notificacoes.html` — 17 linhas):**
  - `_notificacoes_header.html`: Título, badges dinâmicos de pendências e botão de marcar todas como lidas.
  - `_notificacoes_tabs.html`: Abas de filtros por tipo de ação (Claims, Solicitações de Envio, Pagamentos, Enquetes, Cadastros) e busca.
  - `_notificacoes_list.html`: Feed operacional com cards, miniaturas de photocard, chips de CEG/Joiner e marcação instantânea.
  - `_notificacoes_pagination.html`: Paginação preservando filtros.
  - `_notificacoes_app_script.html`: Script Alpine.js com requisições assíncronas para leitura de notificações sem recarregar.
- **Navegação (redesign 2026, DESIGN_SYSTEM §10.4):**
  - `components/ui_sidebar.html`: barra lateral fixa no desktop (seções do joiner, sanfona "Explorar" com Repasses/Agenda/Procurar/GOMs, menu do GOM, conta, tema).
  - `components/ui_topbar.html`: barra superior no celular (marca, tema, atalhos da equipe, conta).
  - `components/ui_tabbar.html`: barra de abas no celular (seções do joiner + "Mais").
  - `components/_aviso_caixa_fechada.html`: script (só para a equipe) que avisa ao escolher uma caixa já Embalada ou além em `<select name="caixa_id">`.
  - `components/_painel_joiner.html`: painel lateral do joiner (só a equipe). Abre ao clicar em qualquer elemento com `data-joiner-id` ou num link da Consulta 360° com `?participant_id=` (Ctrl/Cmd abre a página; `data-sem-painel` desliga). Conteúdo de `cegs/partials/_joiner_painel_conteudo.html` via `/joiners/<id>/painel/` (`apps/cegs/joiner_painel.py`, `pedidos.ver`): quanto deve, itens pagos, itens recentes, pacotes, o que está em aberto e se tem endereço (sem mostrar o endereço nem o telefone completo).
  - `components/_busca_rapida.html`: busca rápida da equipe (Ctrl+K / ⌘K, "Buscar" no menu do painel e lupa no topo do celular). Páginas do menu filtradas no navegador; joiners (`pedidos.ver`), CEGs, caixas e pacotes de `/painel/busca/` (`apps/goms/busca.py`), cada grupo só com a permissão da área. Joiner abre o painel lateral.
  - `components/_menu_mais.html`: folha do "Mais" no celular com o que a barra lateral tem e não cabe nas abas (Repasses, GOMs, Seguindo, painel do GOM, plataforma, conta).
  - As seções e qual está ativa vêm de `apps/core/context_processors.frontend` (`joiner_nav`, `nav_section`).
- **Cadastro em Massa de Participantes:** removido em 2026-12-20 (a equipe não cria contas de joiner).
- **Gestão do Bot WhatsApp (`whatsapp_manager.html` — 21 linhas):**
  - `_whatsapp_header.html`, `_whatsapp_status_device.html`, `_whatsapp_test_send.html`, `_whatsapp_app_script.html`.
  - `_whatsapp_resumo.html`: desde quando/por que o bot caiu e códigos de login pedidos/usados (24 h, 7 dias, últimos com telefone mascarado), de `apps/auth_otp/status.py`. O menu da plataforma mostra "off" no Bot do WhatsApp quando está desconectado (cache de 60 s).
- **Multi-GOM no painel do joiner (`templates/participants/partials/`):**
- **Configurações do GOM:** `goms/settings.html` (abas de `apps/goms/settings_tabs.py`) + uma parcial por aba `goms/partials/_settings_<aba>.html` (perfil + `_settings_pagina.html` + `_settings_cor.html`, pix, regras, padroes, envio + `_settings_envio_metodo.html`), reaproveitando `_profile_field.html`, `_profile_image.html` e `_profile_pix.html` (`/gom/configuracoes/<aba>/`; `/gom/perfil/` redireciona). Classe `.settings-tab` em `static/css/ui.css`.
- **Regras do GOM:** `goms/partials/_gom_rules.html` (faixa do estreante, linha "ver regras" e folha de aceite; componente `gomRules`), incluída em `cegs/detail.html` e `goms/public_page.html`.
- **GOM dono visível:** `components/_gom_avatar.html` (logo ou inicial); "por {GOM}" nos cards da home (`_home_ceg_card.html`), na Vitrine (card e ficha com "Ver página") e no trilho "Abrindo em breve"; card "Organizado por" na CEG (`cegs/partials/_detail_gom_card.html`); links para a página do GOM na caixa e em Pagar.
- **Lista pública de GOMs:** `goms/directory.html` (`/goms/`, `gom_directory`), no menu lateral ("GOMs") e no link "Quem organiza?" da home.
- **CEG fixada na página pública:** `goms/partials/_public_destaque.html` (Configurações → Perfil → "O que aparece na sua página").
- **Quadro de Envios:** `cegs/partials/_envios_board.html` + `_envios_board_card.html` (padrão em `/envios/`; colunas Pedidos → Em preparação → Enviados → Entregues, com a próxima ação; `?view=lista` mostra os cartões antigos e as métricas). Colunas montadas em `envios_views._envios_lanes`.
- **Nova CEG em 3 passos:** `cegs/partials/_creations_modal_ceg.html` com o componente `cegWizard()` (`_creations_ceg_wizard_script.html`, aninhado no `creationsHubApp`): 1. Grupo e era (`_creations_modal_ceg_info` seção 1) · 2. Itens e sets (`_creations_modal_ceg_items` + `_creations_modal_ceg_sets`) · 3. Abertura, prazos e Pix (seção 2 do info + `_creations_modal_ceg_logistics`). Tudo no mesmo `<form>`; Continuar confere era/título e ao menos um item; Enter não publica antes do passo 3.
- **Pagar com Pix (joiner):** `participants/partials/_pagar_gom.html` (seleção por linha), `_pagar_pix_andamento.html`, `_pagar_pix_sheet.html` (QR, copia e cola, Já paguei) e `_pagar_pix_script.html` (componente `pixPay`).
- **Pagamentos (GOM):** `pagamentos/fila.html` + `pagamentos/partials/_fila_lista.html` e `_fila_detalhe.html` (Recebi / Não recebi, comprovante); `pagamentos/cobrar.html` + `_cobrar_pix.html` (Cobrar no WhatsApp).
- **Endereços (joiner):** `participants/partials/_enderecos.html` (lista em Envios) e `_modal_perfil_enderecos.html` (em Editar perfil) disparam `endereco-novo`/`endereco-editar`; `_endereco_sheet.html` é a folha única da página (com CEP, incluída no `my_claims.html`, acima dos modais) e `_endereco_script.html` o componente `enderecoForm` e `_caixinha_endereco_escolha.html` ("Entregar em" no pedido de envio).
- **Ver endereço (GOM):** `cegs/partials/_pacote_endereco.html`, nos cartões de pacote do Envios (quadro e lista).
- **Lista de embalagem:** `cegs/imprimir_pacotes.html` (`/envios/imprimir/?ids=` ou `?status=`), página própria para imprimir: uma folha A4 por pacote com etiqueta (destinatário/endereço/forma) e itens com foto para conferir. Cada endereço impresso vai para a Auditoria. Botões no cartão do quadro e "Imprimir em preparação" no topo do Envios.
- **Conferir chegada:** `cegs/caixa_conferencia.html` com `cegs/partials/_conferencia_linha.html` (− / + por item, "Chegou", desfazer, "Chegou tudo desta CEG"); botão "Conferir chegada" no topo da caixa (`_caixa_detail_header.html`, destacado quando a caixa está Entregue).
- **Minha coleção:** `participants/colecao.html` (`/me/colecao/` e a pública `/colecao/<token>/`, `apps/participants/colecao.py`) com `participants/partials/_colecao_carta.html`: itens de pacotes **entregues** como fichário de troca. O dono escolhe (`Participant.colecao_modo`, POST `colecao_modo`, partial `_colecao_modo.html`; vale também no link): **um fichário por grupo** (chips filtram) ou **um fichário só** (`colecao.fichario_unico`: cada grupo começa numa página nova com aba `.ui-binder-tab` do nome; chips pulam até o grupo e acendem conforme a página aberta). Em cada fichário: páginas de 9 bolsos (`.ui-binder`, `.ui-pocket` em `static/css/ui.css`) que **viram**: uma abertura por vez (2 páginas no computador, 1 no celular; última página ímpar ganha um verso em branco), com setas, teclado (← →) e deslizar o dedo, animação de virada de página (`participants/partials/_colecao_fichario.html` + `Alpine.data('fichario')` em `_colecao_fichario_js.html`; sem animação com movimento reduzido), ordem por era e integrante, filtro por grupo. As cartas não têm texto: integrante, grupo · era e origem (título da CEG sem o grupo e sem o código, `colecao.origem`) aparecem ao parar o mouse ~0,6 s, ao focar pelo teclado ou ao tocar (sem atraso). Imagem quebrada vira o vazio. O joiner liga/desliga o link (`Participant.colecao_token`; desligar invalida o antigo). A pública não mostra preço, telefone nem GOM e tem `noindex`. Botão "Minha coleção" no topo de `/me/` e no "Mais".
- **Agenda de aberturas:** `cegs/agenda.html` (`/agenda/`, público; `apps/cegs/agenda.py`) com `cegs/partials/_agenda_ceg.html`: CEGs agendadas dos próximos 60 dias de GOMs ativos, por dia, com contagem ao vivo, "Para você" (Seguindo) e filtro `?seguindo=1`. `/agenda/<slug>.ics` baixa o evento da abertura com lembrete 15 min antes. Link "Agenda" na barra lateral, no "Mais" e em "Abrindo em breve" da home.
- **Procurar integrante:** `cegs/procurar.html` (`/procurar/`, público; `apps/cegs/procurar.py`) com `cegs/partials/_procurar_ceg.html` (CEG aberta ou agendada com as vagas livres do integrante) e `_procurar_item.html` (repasse público ou pronta entrega); nos dois o nome da GOM leva à página dela (`ui-link-card` + `ui-link-acima`). `_procurar_tipos.html`: chips de tipo de item (`?tipo=`, do tipo que a GOM escolheu ou do tipo fixo do item, com contagem; só aparecem com 2 tipos ou mais). `?q=` acha pelo nome ou em hangul (um só vai direto); `?m=<id>` mostra os resultados de todos os GOMs ativos, incluindo subunidades. Link "Procurar" na barra lateral e no "Mais".
- **Planilha de envios:** "Exportar planilha" no topo do Envios (`_envios_header.html`) baixa `/envios/exportar/?etapa=abertos|SOLICITADO|EM_PREPARACAO|ENVIADO` (`envios_views.exportar_pacotes`): CSV com `;` e BOM para o Excel, endereço em colunas (`separar_endereco` desfaz `Endereco.texto_completo`; endereço antigo fica só em "Endereço completo"), itens, frete e rastreio. Cada endereço exportado vai para a Auditoria.
- **Lucro por CEG:** `analytics/lucro.html` + `analytics/partials/_lucro_filtros.html`, `_lucro_grupos.html`, `_lucro_row.html` (`/analytics/lucro/`, `analytics.ver`; link em Relatórios). Filtros por GET (grupo, criadas em 30d/90d/ano/tudo ou de/até, situação, com/sem custo, busca, ordem; seletores aplicam sozinhos) e "Exportar CSV" com os mesmos filtros (`?formato=csv`). Totais e "Por grupo" (barras, clicar filtra) seguem os filtros. Custo em valor total editado na própria linha; CEG com custo por item mostra "Editar na CEG".
- **Custo da CEG na página da CEG:** botão **Custo** nas ferramentas da equipe (`staff_can.custo` = `analytics.ver`) abre `cegs/partials/_detail_custo_modal.html` + `_detail_custo_script.html` (também com `?custo=1`). Moeda, câmbio, taxas, modo "Valor total" ou "Por item" (custo por unidade de cada item, "Aplicar a todos") e prévia ao vivo de custo, lucro e margem. Salva em `/ceg/<slug>/custo/` (`apps/cegs/custo_views.py`).
- **Mensagens:** `conversas/joiner.html` (`/me/mensagens/`) e `conversas/gom.html` (`/mensagens/`), com `conversas/partials/_lista.html`, `_thread.html` (componente `chatThread`, busca a cada 8 s) e `_botao_mensagem.html` (botão do joiner em pacote, CEG e página do GOM).
- **Respostas prontas:** `conversas/respostas.html` (`/mensagens/respostas/`) e `conversas/partials/_respostas_prontas.html` (botão ao lado da caixa de texto, só para a equipe).
- **Reservas da Vitrine:** `conversas/partials/_reserva_painel.html` no topo da conversa (ações do GOM e do joiner); botão "Reservar" em `cegs/partials/_vitrine_modal_detail.html`.
- **Página pública do GOM (loja):** `goms/public_page.html` (`/gom/<slug>/`): cabeçalho, regras, CEG fixada,
  `_loja_em_breve.html` (trilho das agendadas), `_loja_caixinhas.html` (caixinhas abertas do GOM) e a loja. Busca, filtros, ordenação e paginação são do servidor
  (`apps/goms/loja.py`); cada mudança troca só `_loja_corpo.html` (`?parcial=1`, componente `lojaGom` em
  `_loja_script.html`) e a URL acompanha os filtros. `_loja_filtros.html`: abas CEGs abertas / Pronta entrega, chips dos
  grupos com mais CEGs + "Mais grupos", integrantes depois do grupo, tipo, preço e ordem (no celular atrás de um botão).
  `_loja_cards.html` (+ "Carregar mais", `?parcial=mais`) usa `_loja_card_ceg.html`, `_loja_card_item.html` (vista
  "Itens": cada item livre vira produto e abre a CEG em `?item=<id>`, `cegs/partials/_detail_item_link_script.html`) e
  `_loja_card_pronta.html` (abre a ficha na Vitrine em `?item=<slug>`). Filtros só oferecem o que está à venda.
  Com algum filtro ativo, "Limpar filtros" aparece na barra de busca fixa e na linha da contagem (`limpar()`).
- **GOMs e Equipe (`templates/goms/`):**
  - `login.html`: login do backoffice (`/entrar/`).
  - `invite_accept.html`: aceitar convite.
  - `team.html`: equipe do GOM e permissões por admin (visual novo `ui-*`, Alpine `teamApp()`, dados em `#team-data`). Partials: `_team_script.html` (lógica), `_team_members.html` (lista), `_team_panel.html` (papel, remover, modelos, interruptores, prévia do menu, barra de salvar), `_team_invites.html` (convites pendentes) e `_team_invite_sheet.html` (convidar com modelo).
  - `platform_goms.html`: GOMs da plataforma.
  - `groups/plataforma_catalogo.html` (`/plataforma/catalogo/`, só superusuário, `apps/groups/plataforma_views.py`): números do catálogo, busca, tipo, "Revisar" (sem foto, sem eras, sem integrantes, eras sem capa, singles que parecem parte de outra era) e ordem; linhas em `groups/partials/_plataforma_grupo_linha.html`. `groups/plataforma_grupo.html`: integrantes, eras com capa, CEGs por GOM. O lápis (linha, "Editar" do grupo e cada era) abre `groups/partials/_plataforma_modal_editar.html` (`catalogoEditar`, dados em `data-dados` com `|json_attr`), que salva por POST em `platform_catalogo_grupo_salvar` / `platform_catalogo_era_salvar` e volta para a página; na era, "Outros nomes" (`Era.aliases`) e "Juntar com outra era" (form `cat-juntar` → `platform_catalogo_era_juntar`, com "Manter separada" quando a importação sugeriu `parte_de`); os cards de era mostram "inclui …" e "Parte de …?"; "Mais campos no Django Admin" fica no rodapé.
  - `partials/_invite_link.html`: link exibido uma única vez. `partials/_gom_switcher.html`: seletor de GOM ativo.
  - `components/_sidebar_gom_menu.html`: menu de gestão da sidebar (incluído pela `ui_sidebar.html`).
- **Verificação em Duas Etapas do Backoffice (`templates/core/two_factor/`):**
  - `_layout.html`: moldura comum (ícone, título, botão Sair); `_token_field.html`: campo do código + botão.
  - `setup.html` (QR code + chave manual), `verify.html` (código do app ou de recuperação), `backup_codes.html` (exibidos uma única vez), `manage.html` (status e gerar novos códigos).
  - `templates/admin/base_site.html`: adiciona o link "Segurança (2FA)" na barra do Django Admin.
- **Entrar com e-mail (`login_otp.html`):** passo do e-mail (`_login_email.html`) e passo do código (`_login_code.html`, caixa "Modo dev" só em desenvolvimento).
- **Completar cadastro (`participants/cadastro.html`):** nick, nome e telefone obrigatórios, apelido e @ opcionais; aparece depois do primeiro login. Contas de antes do nick#tag passam por ela uma vez com o título "Escolha seu nick" (`so_nick`).

### Telas de entrada no visual novo (P5a)
- `participants/login_otp.html` + `partials/_login_email.html` / `_login_code.html`: entrar com e-mail (e-mail → código); `participants/cadastro.html`.
- `core/two_factor/_layout.html`: moldura de login da equipe, convite e 2FA (`ui-card`); `_token_field.html`: campo do código.
- `goms/login.html`, `goms/invite_accept.html`, `core/two_factor/setup|verify|backup_codes|manage.html`.
- `goms/public_page.html` + `partials/_loja_*.html`: página pública do GOM (loja), com a nota das entregas no cabeçalho (`nota`). `participants/privacidade.html`: política.
- `avisos/avisar.html` + `avisos/partials/_avisar_comunicado.html`, `_avisar_cobrar.html`, `_avisar_historico.html`: tela "Avisar joiners" da CEG ou caixa.
- `ajuda/como_funciona.html` + `ajuda/partials/_cf_passos.html` (`_cf_passo.html` + `_cf_passo_1..6.html`), `_cf_termos.html` (`_cf_termo.html`), `_cf_perguntas.html` (`_cf_pergunta.html`, sanfona `<details>`): página "Como funciona".
- `ajuda/sugerir.html` (formulário de problema/sugestão) e `ajuda/plataforma_sugestoes.html` (lista da plataforma).
- `cegs/partials/_home_deve.html`: cartão "Você deve R$ X" no topo da home (joiner logado com algo em aberto).
- Campos dos formulários de GOM usam `ui-input` (`apps/goms/forms.py: INPUT_CLASS`).

### Painel do GOM (P5)
- `goms/inicio.html` (`/painel/`, view `backoffice_home`): Início com tarefas de hoje (pagamentos, pedidos de envio, aberturas), números do mês, próximas aberturas e atividade ("Agora há pouco": cada linha, `goms/partials/_inicio_atividade.html`, abre o painel do joiner — ou os envios / a CEG — e tem um segundo link para a CEG do evento; destinos em `dashboard._links`, conforme as permissões). Dados: `apps/goms/dashboard.py`, só com o que a pessoa pode ver. No celular, atalhos do menu.
  - `goms/partials/_inicio_primeiros_passos.html`: cartão "Primeiros passos" (perfil, Pix, regras, envio, padrões, equipe, primeira CEG, ver a página). Cada passo se marca pelos dados (`apps/goms/primeiros_passos.py`), leva à tela certa e pode ser pulado e desfeito (`Gom.passos_pulados`, rota `gom_primeiros_passos`); "Pular tudo" esconde o cartão. Cada pessoa só vê os passos que tem permissão de fazer.
- `components/_platform_gom_banner.html`: faixa do superusuário dentro do painel de um GOM (Trocar GOM, Sair do painel). Incluída no `base.html`; no fim inclui `components/_arquivo_gom_banner.html`, a faixa da equipe dentro de um GOM arquivado (só a equipe vê; botão para o GOM que continua).
- `components/_sidebar_gom_menu.html`: menu do painel montado em `apps/goms/menu.py` (`GOM_MENU`) e filtrado pelas permissões, em **sanfona**: Buscar e Início à vista; Vendas, Logística e Gestão (`GRUPOS`/`agrupar` → `gom_menu_blocos`) e Plataforma (superusuário) abrem ao clicar. O grupo da página atual abre sozinho; fora isso, `navGrupo` (base.html) lembra no aparelho se ficou aberto. Fechado, o grupo mostra a soma dos contadores (Avisos, Mensagens, Repasses) e "off" do bot. Partes: `_nav_grupo_botao.html` (cabeçalho) e `_nav_gom_item.html` (item com contador). Grupo com um item só (por permissão) vira item solto. Também usado no "Mais" do celular (`onde='mais'`).
- **Backoffice no visual novo (P5d–P5h):** caixas (lista, formulário, transferência para a Vitrine, abas da equipe na caixa), Vitrine (formulário), Envios, Consulta Joiner, Avisos, Auditoria, Relatórios (status das CEGs, vendas, métricas), Criar (hub e modais), cadastro em massa, alocador, bot do WhatsApp, ferramentas da equipe na página da CEG e modais da home. Telas grandes migraram por papel do elemento: campos `ui-input`, rótulos `ui-label`, cartões `ui-card`, botões `ui-btn`, cabeçalhos `ui-disp`, degradês trocados por `bg-ui-accent`/`ui-well`. Topos reescritos à mão no padrão "rótulo · título · descrição".
- `admin/base_site.html`: Django Admin com as cores do design system (variáveis do próprio admin, claro e escuro) e fonte local; atalho "Painel".

### Repasses e Seguindo

- `repasses/lista.html` (`/repasses/`, público, link "Repasses" na barra lateral): busca (`?q=`), chips de grupo (`?grupo=`) e GOM (`?gom=`) no servidor. Cards em `repasses/partials/_card.html` (foto do item, GOM com link, "Quero esta vaga" com confirmação no próprio card); script `repasses/partials/_script.html` (`repasses()`, sucesso recarrega e mostra a mensagem do site). A página da CEG mostra as da CEG em `repasses/partials/_ceg_secao.html` (`#vagas-repasse`) e marca a vaga no card (`.ui-pick.is-repasse`, carimbo "Repasse", botão "Quero esta vaga"; avulsos: "Ver vaga em repasse"), via `repasse_slots`/`repasse_defs` do CEGDetailView.
- Mensagens do site (`base.html`): aviso flutuante no topo; sucesso/info somem em 5 s, erro e aviso ficam até fechar. Ações em JSON (repasse) usam `messages` + recarregar em vez de `alert()`.
- `repasses/gom_fila.html` (`/gom/repasses/`, `pedidos.editar`): "Para aprovar" (`_gom_pendente.html`, aprovar/recusar com motivo), "Em andamento" e "Histórico" (`_gom_linha.html`).
- `/me/`: botão "Repassar"/"Ver repasse" em cada item (`_itens_section.html`, evento `repassar`), folha `participants/partials/_repasse_sheet.html` (`repasseSheet`: para uma pessoa pelo código nick#tag, conferido em `repasse_quem` antes de liberar "Pedir repasse"; também define `repassesRecebidos`) e "Querem repassar para você" em `_repasses_recebidos.html`. Atalhos "Seguindo" e "Repasses" (este só no celular; no desktop está na barra lateral) nas ações do topo (`_header_notices.html`).
- `participants/seguindo.html` (`/me/seguindo/`, `seguindoApp`): busca e lista de quem o joiner segue; card em `participants/partials/_seguindo_grupo.html`.
- CEG: botão "Seguir <grupo>" em `cegs/partials/_detail_seguir.html` (no `_detail_header_info.html`). Home: trilho "Para você" em `cegs/partials/_home_para_voce.html` (ou convite para seguir) e marca "seguindo" no título do trilho do grupo.
- Push (`apps/avisos`): card `components/_push_card.html` (`pushAvisos()`, estados carregando/sem-suporte/ios/bloqueado/desligado/ligado; `publico='joiner'|'gom'` muda o texto) em `/me/`, `goms/inicio.html` e `cegs/notificacoes.html`. Service worker e manifesto são templates em `templates/avisos/` (`sw.js`, `manifest.webmanifest`); `base.html` liga o manifesto, o ícone e o `theme-color`.
- Ajuda dos avisos: `avisos/ajuda.html` (`/ajuda/notificacoes/`, público) com abas Android / iPhone / Computador (abre na do aparelho), passos em `avisos/partials/_ajuda_passo.html`, "Apareceu bloqueadas?" e o card de ativar no fim. Link no card de push ("Como ativar no Android e no iPhone" / "Ver o passo a passo") e no rodapé ("Avisos no celular").

- `participants/partials/_header_notifications.html`: título e botões quebram em linhas no celular (`min-w-[14rem]`), em vez de espremer o texto.

### Rodada de lançamento (2026-12-28)
- `components/_instalar_app.html` + `components/_instalar_app_script.html`: cartão "Instale o app no celular" em `/me/` só depois da 1ª reserva (`tem_reserva`), dispensável (localStorage); botão fixo "Instalar app" no topo de Minha conta (`_header_notices.html`). Chrome/Android usa o `beforeinstallprompt`; iPhone mostra Compartilhar → Adicionar à Tela de Início; some quando já está instalado.
- `components/_fotos_script.html` (no `<head>` do `base.html`): volta da miniatura para a original (`data-full`) e esqueleto do photocard (`.ui-pc:not(.is-carregada)`) até a foto chegar.
- `components/_divulgar_sheet.html`: folha "Divulgar vagas" única para CEG e Início (substitui `_detail_share_modal` e `_home_share_modal`).
- `_login_code.html`: 6 barras (`ui-seg-codigo`) acendem a cada número; código recusado faz o campo tremer uma vez (`ui-treme`, `codigo_errado` no contexto).
- Repasse: "Quero esta vaga" confirmado põe o carimbo "Pedido enviado" e um brilho no próprio card (`.ui-pedido`) antes de recarregar.
- Página da CEG no celular: hero de 200 px, título 26 px, fatos em 3 colunas, cartão "Aberta agora" só no computador (o status já aparece embaixo do topo).
- Removidos (nenhuma tela usava): `components/claim_confirmation_modal.html`, `components/photocard_sleeve_card.html`.
