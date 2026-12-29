# DESIGN_SYSTEM.md — Diretrizes de Visão Artística, UI & UX Specification

> **Status:** o visual em vigor é o **Redesign 2026 — Pearl Y2K (claro) × Y3K Chrome (escuro)**, na §10 (aprovado em 23/11/2026), com os ajustes das seções seguintes (cor da marca do GOM, contraste e modo claro "velado"). A filosofia (§1), as proporções (§4), o layout (§5) e o mobile (§8) continuam valendo; as paletas e tokens de cor das §2, §6 e §9 são histórico. Onde houver conflito, vale a §10 com os tokens e as classes `ui-*`.  
> **Propósito:** Bússola estética e guia de engenharia visual para desenvolvedores, designers e agentes de IA que atuarem na evolução da plataforma **ValCegs Manager**.

---

## 🌟 1. Filosofia Emocional & Conceito Central

### 1.1. A Alma do Produto: O "Binder Tátil" encontra o "Streaming Moderno"
Colecionar photocards de K-pop é uma experiência profundamente física e emocional:
- O som do plástico do *sleeve*, o peso de um *toploader* rígido, o cuidado ao organizar um fichário (*binder*) de 9 bolsos por integrante, a estética de *deco stickers* e a adrenalina do momento em que um lote abre no "Segundo Zero".
- O **ValCegs Manager** não pode se parecer com uma planilha de Excel ou um ERP cinzento. Cada photocard na tela deve parecer um **ativo palpável, protegido em acrílico, colecionável e precioso**.
- Ao mesmo tempo, a plataforma de compras em grupo precisa da eficiência e fluidez das melhores interfaces do mundo: a navegação horizontal contínua de plataformas de música (**Deezer**, **Spotify**) e a precisão técnica e densidade limpa de ferramentas de engenharia (**Linear**, **Raycast**).

### 1.2. Os Três Mandamentos Visuais
1. **Dignidade ao Objeto:** Nenhum banner ou foto de integrante é espremido, esticado ou cortado sem intenção. A foto é o coração da venda.
2. **Clareza Financeira Imediata:** Toda informação de dinheiro (preço, frete internacional, taxa aduaneira) deve ter contraste impecável, tipografia mono-espaçada e feedback visual instantâneo.
3. **Fluidez Sem Degraus:** Transições de layout (como abrir uma pasta de CEG) devem respeitar proporções matemáticas rígidas para nunca quebrar o alinhamento da estante.

---

## 🎨 2. A Paleta Bipolar: Soft Y2K vs. Cyber-Luxury

A aplicação possui duas identidades cromáticas completas e intencionais. Não se trata de uma simples inversão de contraste, mas de **duas atmosferas distintas**:

```
┌────────────────────────────────────────────────────────────────────────┐
│                   🌞 SOFT Y2K (Modo Claro)                             │
│   Nostalgia dos anos 2000, Dreamcore, Álbuns Físicos, Papelaria Deluxe │
├────────────────────────────────────────────────────────────────────────┤
│ • Fundo Base:       #F8F7FA (Off-white leitoso, nunca branco puro #FFF)│
│ • Superfícies:      #FFFFFF (Branco acrílico com borda translúcida)    │
│ • Textos Primários: #1E1B26 (Chumbo profundo, nunca preto 100%)        │
│ • Textos Secundários: #64748B (Slate médio com excelente legibilidade) │
│ • Lavanda Y2K:      #E9D5FF (Acentos suaves e pílulas ativas)          │
│ • Blush / Pink:     #FCE7F3 (Identidade feminina e fofa do K-pop)      │
│ • Menta / Sky:      #CCFBF1 e #E0F2FE (Badges de status informativos)  │
│ • Manteiga / Âmbar: #FEF9C3 (Avisos de prazo e destaque)               │
│ • Bordas Padrão:    rgba(233, 213, 255, 0.6) ou border-slate-200       │
└────────────────────────────────────────────────────────────────────────┘

┌────────────────────────────────────────────────────────────────────────┐
│                   🌙 CYBER-LUXURY (Modo Escuro)                        │
│   Estética Kwangya / aespa, Vidro Acrílico Escurecido, Luzes de Neon   │
├────────────────────────────────────────────────────────────────────────┤
│ • Fundo Base:       #0B0A0F (Obsidiana cósmica com subtom violeta)     │
│ • Superfícies:      #14121B (Vidro acrílico fumê com backdrop-blur)    │
│ • Cartões Elevados: #1A1724 (Superfícies interativas com hover)        │
│ • Textos Primários: #E2E8F0 (Prata metálico de alto contraste)         │
│ • Textos Secundários: #94A3B8 (Cinza suave para metadados)             │
│ • Neon Pink:        #F472B6 (Ponto focal elétrico para botões e claims)│
│ • Roxo Elétrico:    #C084FC (Acentos de liderança GOM e badges VIP)    │
│ • Azul Gelo:        #38BDF8 (Rastreio internacional e remessas)        │
│ • Bordas Padrão:    rgba(255, 255, 255, 0.08) ou dark:border-slate-800 │
└────────────────────────────────────────────────────────────────────────┘
```

---

## 🔤 3. Tipografia & Ritmo Visual

A tipografia deve guiar os olhos do usuário de forma intuitiva, separando o entusiasmo visual dos dados financeiros críticos:

| Uso | Família / Classe Tailwind | Comportamento & Justificativa |
| :--- | :--- | :--- |
| **Títulos de CEG & Banners** | `font-black tracking-tight` | Letras condensadas e expressivas que comunicam impacto de lançamento e novidade. |
| **Nomes de Bias & Grupos** | `font-bold text-xs sm:text-sm` | Leitura ágil em telas pequenas, peso suficiente para se destacar sobre cards. |
| **Valores & Preços (R$)** | `font-mono font-black tabular-nums` | **Obrigatório:** Dígitos mono-espaçados evitam que colunas financeiras "pulem" ou tremam durante atualizações reativas de valores. |
| **Metadados & Badges** | `text-[10px] sm:text-[11px] font-bold uppercase tracking-wider` | Formato pílula com tracking espaçado para leitura técnica rápida (ex: `POB WITHMUU`, `REGULAR`, `SET 02`). |

---

## 📐 4. Geometria dos Componentes & Metáforas Físicas

### 4.1. O Card Toploader do Photocard (Proporção Áurea `2:3`)
- **Proporção Rigorosa:** Sempre utilizar proporção matemática `aspect-[2/3]` (55mm x 85mm), padrão universal do K-pop.
- **Cantos Arredondados:** `rounded-2xl` (16px) no card externo e `rounded-xl` (12px) nas fotos internas.
- **Borda de Toploader:** Borda acrílica sutil (`border border-slate-200/80 dark:border-white/10`) simulando a proteção plástica de colecionador.
- **Camada de Informação:** A foto do integrante deve ocupar os 75% superiores com visibilidade desobstruída. O rodapé inferior (25%) abriga o nome do membro, o valor financeiro e os botões de ação rápida.

### 4.2. A Técnica do Ambient Blur (Banners Panorâmicos)
Banners oficiais de comebacks são horizontais (16:9 ou 21:9), enquanto os cards do sistema são verticais (2:3):
- **O Erro Comum:** Cortar os rostos dos integrantes com `object-cover` nas laterais.
- **O Padrão ValCegs:**
  1. A imagem principal é renderizada centralizada e completa via `object-contain`.
  2. Ao fundo, uma cópia ampliada e desfocada da mesma foto preenche as margens verticais:
     ```html
     <div class="absolute inset-0 overflow-hidden">
         <img src="{{ foto }}" class="w-full h-full object-cover blur-md scale-110 opacity-70 dark:opacity-40" />
         <div class="absolute inset-0 bg-gradient-to-t from-black/80 via-transparent to-transparent"></div>
     </div>
     ```
  3. Resultado: Profundidade tridimensional imersiva sem cortar nenhum integrante.

### 4.3. Pasta Fechada vs. Gatefold Album Aberto
No painel do participante (`/me/`), os cards de CEGs funcionam como pastas colecionáveis:
- **Pasta Fechada (`aspect-[2/3]` em 1 coluna):**
  - Ocupa o mesmo espaço de um photocard comum no grid denso (até 6 colunas).
  - Exibe a capa consolidada, contagem de slots reservados e semáforo financeiro daquela compra.
- **Gatefold Album Aberto (`aspect-[4/3]` em `col-span-2`):**
  - Ao ser clicada, a pasta se desdobra horizontalmente ocupando **2 colunas**.
  - **Fórmula Matemática:** Como $2 \times \text{Largura} \div 1.5 \times \text{Largura} = 4/3$, a altura vertical da pasta dupla aberta coincide **rigorosamente** com a altura dos cards `2:3` vizinhos.
  - O grid nunca quebra ou empurra cards para linhas desniveladas.

---

## 🧭 5. Layout, Densidade & Navegação

### 5.1. Desktop: Sidebar Deezer / Linear
- Largura recolhida: `w-16` / `lg:pl-20`.
- Fixa, translúcida (`backdrop-blur-xl bg-white/80 dark:bg-cyber-obsidian/90`).
- Menu de gestão administrativa da GOM em **acordeão inline**: ao clicar em "Gestão", os subitens abrem empurrando os links inferiores para baixo suavemente, sem drawers sobrepostos que cobrem o conteúdo.

### 5.2. Mobile: Dock Flutuante Godly
- Barra flutuante ancorada na parte inferior da tela (`bottom-4 inset-x-4`), suspensa a 16px da borda física do aparelho.
- Cantos extremamente suaves (`rounded-full` ou `rounded-3xl`) com sombra de elevação acrílica (`shadow-2xl border border-white/20 dark:border-white/10`).
- Ícones com área de toque mínima de **44px x 44px** para garantir ergonomia com uma mão só.

### 5.3. Trilhos de Streaming com Navegação Tripla
Na Home, as CEGs são apresentadas em carrosséis temáticos por artista/grupo:
1. **Setas Direcionais:** Botões flutuantes redondos com ícones Lucide `chevron-left` e `chevron-right` para cliques precisos.
2. **Scroll Vertical para Horizontal (`@wheel`):** Ao passar o cursor sobre o carrossel, a rodinha do mouse rola os cards para os lados automaticamente sem prender a página.
3. **Clique e Arraste (*Drag-to-Scroll*):** O usuário pode clicar com o mouse e arrastar a esteira livremente como se estivesse usando uma tela touch.
4. **Mobile *Peek-a-boo*:** O último card visível na direita sempre deixa 15% de sua largura aparente, sinalizando visualmente que há mais itens a descobrir.

---

## 🚦 6. Semáforo Financeiro & Design de Feedback

### 6.1. O Semáforo Triplo Padronizado
Todas as pendências financeiras do sistema seguem uma linguagem universal:

```
🟢 VERDE ESMERALDA (bg-emerald-500, text-emerald-600, border-emerald-300)
   Significado: Quitado, 100% pago, liberado na Caixinha, remessa entregue.
   Sensação: Alívio, segurança, sucesso.

🟡 ÂMBAR / ROSA (bg-pink-500 ou bg-amber-500, text-pink-600)
   Significado: Pagamento pendente regular (item em prazo normal, frete em cálculo).
   Sensação: Atenção amigável, ação necessária no tempo do usuário.

🔴 CARMIM / ROSE (bg-rose-600, text-rose-600, border-rose-300)
   Significado: Prazo crítico vencendo em menos de 24h, item bloqueado por falta de taxa.
   Sensação: Urgência, ação imediata antes do cancelamento do slot.
```

### 6.2. Micro-interações de Pagamento (Quick Pix em 1 Clique)
- Ao clicar em qualquer botão de Pix, o sistema executa a cópia instantânea para a área de transferência (`navigator.clipboard.writeText`), alterando temporariamente o ícone para um check verde com o texto *"Chave Copiada!"*.
- Um **Toast Flutuante** sobe suavemente no topo/rodapé da tela confirmando o valor exato e o nome do titular, desaparecendo após 3 segundos sem recarregar a página.

---

## 🎭 7. Física de Movimento, Animação & Transições

1. **Resposta ao Toque / Clique** (revisto em 2026-12-28, ver `.claude/skills/ceg-design` §4):
   - Hover muda só cor, fundo e borda (100 a 300 ms), sem levantar nem crescer.
   - Toque/clique afunda: `active:scale-[0.97]`.
   - Números de entrada, curvas por tema e a regra do Segundo Zero ficam na skill `ceg-design`.
   - **GSAP:** `static/vendor/gsap-3.15.1.min.js` + `gsap-scrolltrigger-3.15.1.min.js` + `static/js/motion.js`, carregados
     só por `components/_motion_head.html` (página da CEG, Início e Minha conta). O que existe hoje:
     - **Grades `data-motion-grid`** (photocards da CEG; trilhos do Início com `="interno"`, que anima o card de dentro
       porque o item do trilho já tem a animação lateral `ui-rail-in`): entram ao chegar na tela e de novo a cada descida;
       o card sobe, a foto (`.ui-pc` ou `[data-motion-foto]`) se revela de baixo para cima e passa o brilho do tema
       (gloss diagonal no Pearl, scan-line no Chrome, pela variável `--sweep`). A barra de vagas do set acende em sequência.
     - **Contagem da CEG:** cada número que muda rola para o lugar; no zero (`standby-ended`) o cartão brilha uma vez e
       "Aberta agora" sobe. A barra de compra não anima.
     - **`data-motion-brilho`:** o brilho passa quando o elemento aparece ("Tudo pago", "Avisamos o GOM" no Pix).
     - **Card reservado** (`slots-claimed`): afunda, volta e brilha.
     Reduzir movimento, sem JS ou GSAP falhando: tudo aparece pronto.
2. **Modais Acrílicos com Backdrop Blur:**
   - Modais nunca devem surgir com telas opacas pretas sólidas.
   - Utilizar sempre `bg-slate-950/80 backdrop-blur-md` com animação de entrada suave (`scale-95 opacity-0` ➔ `scale-100 opacity-100`).
3. **Prevenção de FOUC (Flash of Unstyled Color):**
   - Script inline ultrarrápido no topo do `<head>` que verifica o `color-theme` no `localStorage` antes mesmo do primeiro frame de pintura do HTML, eliminando qualquer flash branco no modo escuro.

---

## 📱 8. Ergonomia Mobile-First & Zonas do Polegar

1. **A Zona Verde (Alcance Natural):**
   - Ações frequentes (adicionar ao carrinho, copiar Pix, mudar de aba, navegar no dock) residem nos 35% inferiores da tela do celular.
2. **Bottom Sheets em vez de Modais no Mobile:**
   - Ao tocar em um photocard no celular, em vez de abrir um modal centralizado no meio da tela (que exige esticar o polegar até o topo para fechar), o sistema abre uma **Gaveta (Bottom Sheet)** que sobe suavemente da base da tela com o botão "Comprar" posicionado exatamente onde o dedo já está apoiado.

---

## 🛠️ 9. Glossário de Tokens Tailwind para Uso Diário

Para manter a consistência visual em qualquer novo template ou componente, utilize estes padrões prontos:

| Elemento | Classes do Modo Claro (Y2K) | Classes do Modo Escuro (Cyber-Luxury) |
| :--- | :--- | :--- |
| **Card Principal** | `bg-white border border-slate-200 shadow-sm` | `dark:bg-slate-900 dark:border-slate-800` |
| **Input / Campo de Busca** | `bg-slate-50 border border-slate-200 text-slate-900 focus:ring-pink-500/30` | `dark:bg-slate-800 dark:border-slate-700 dark:text-white` |
| **Botão Primário (CTA)** | `bg-gradient-to-r from-pink-500 to-rose-500 text-white shadow-md shadow-pink-500/20` | `hover:from-pink-600 hover:to-rose-600 active:scale-[0.98]` |
| **Botão Secundário / Cancelar** | `bg-slate-100 text-slate-700 hover:bg-slate-200 border border-slate-200` | `dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700` |
| **Pílula Ativa (Filtro)** | `bg-pink-100 text-pink-700 border border-pink-200 font-bold` | `dark:bg-pink-950/60 dark:text-pink-300 dark:border-pink-900/60` |
| **Badge de Sucesso (Pago)** | `bg-emerald-50 text-emerald-800 border border-emerald-200 font-bold` | `dark:bg-emerald-950/40 dark:text-emerald-300 dark:border-emerald-800` |
| **Badge de Alerta (Urgente)** | `bg-rose-50 text-rose-800 border border-rose-200 font-black` | `dark:bg-rose-950/40 dark:text-rose-300 dark:border-rose-800` |
| **Ícones Lucide** | Traço uniforme `stroke-[1.75]` | Traço uniforme `stroke-[1.75]` |

---

## 🧭 10. Redesign 2026 — "Pearl Y2K" (claro) × "Y3K Chrome" (escuro)

Aprovado em 23/11/2026 depois do protótipo P0 (https://claude.ai/artifact/Qw48h6kSVGKVFms1LXbf7Z). O piloto da §6 (efeitos sobre o layout antigo) foi descartado; a §6 fica só como histórico.

### 10.1. Princípios
- **Estrutura no estilo Apple:**
  - a foto é a protagonista;
  - uma ação principal por bloco;
  - texto de leitura com 16 px e nada abaixo de 11–12 px;
  - frases em caixa normal;
  - vidro só na navegação e nos controles.
- **Cor só tem significado:** acento = ação/seleção; verde/âmbar/vermelho = status (pago/vence/vencida).
- **Dois temas com personalidades diferentes**, trocados por tokens. Nenhum `dark:` espalhado nos componentes novos.

### 10.2. Tokens (`static/css/ui.css`, `:root` = claro, `html.dark` = escuro)
| Token | Claro (Pearl Y2K) | Escuro (Y3K Chrome) |
| :--- | :--- | :--- |
| Fundo / superfície / elevada | `#F7F6FB` (perolado) / `#FFFFFF` / `#F2EFF8` | `#0A0A0C` / `#141418` / `#1C1C22` |
| Texto / secundário | `#1E1B26` / `#625C70` | `#ECEEF3` / `#9AA1B0` |
| Acento (botões, seleção) | rosa `#C8307A` com gloss | azul elétrico `#2A62F5` com brilho |
| Raios (card/controle/pílula) | 22 / 14 / 999 px | 4 / 3 / 3 px |
| Fonte de destaque | M PLUS Rounded 1c | Chakra Petch (MAIÚSCULAS só em títulos) |
| Assinatura | holográfico nas pílulas ativas e no progresso; gloss "holo-foil" no photocard | cromo prateado, cantos de HUD (`ui-hud`), barras segmentadas, scan-line no photocard |

No Tailwind: `bg-ui-surface`, `text-ui-muted`, `border-ui-line`, `bg-ui-accent`, `text-ui-accent-text`, `rounded-ui-card`, `rounded-ui-ctl`, `font-display`… (`static/src/tailwind.theme.js`).

### 10.3. Componentes (`ui-*`)
- **Texto:** `ui-disp` (título), `ui-chrome` (marca e destaques), `ui-label` (metadado), `ui-mono` (dinheiro e números).
- **Superfícies:** `ui-card`, `ui-hud` (cantos de HUD no escuro), `ui-well` (bloco interno).
- **Ações:**
  - botões `ui-btn` + `ui-btn-primary`, `ui-btn-ghost` ou `ui-btn-sm`;
  - `ui-icon-btn` (44 px);
  - `ui-chip` com `.is-on` para o selecionado;
  - card clicável com outro link dentro: o card é `relative`, o link principal leva `ui-link-card` (estica sobre o card) e o link de dentro `ui-link-acima` (fica por cima). Nunca `<a>` dentro de `<a>`;
  - `ui-toggle` (controle segmentado).
- **Dados:** `ui-seg` (barra de vagas/progresso), `ui-status` com `ui-ok`/`ui-warn`/`ui-danger`, `ui-pc` (moldura 2:3 de photocard).
- **Navegação:** `ui-sidebar`, `ui-nav-item`, `ui-topbar`, `ui-tabbar` e `ui-tab`.
- **Sobreposição:** `ui-sheet`, `ui-scrim`.
- **Compra:** `ui-buybar` (barra de compra fixa: acima da `ui-tabbar` no celular, no rodapé ao lado da sidebar no desktop).

### 10.4. Estrutura do joiner (navegação)
Cinco seções, as mesmas na barra lateral (desktop) e na barra de abas (celular), definidas em `apps/core/context_processors.py`:
1. **CEGs**
2. **Vitrine** (separada das CEGs, por decisão do produto)
3. **Pagar:** tudo o que o joiner deve, agrupado por GOM
4. **Meus itens:** por GOM, CEG ou caixa
5. **Envios**

Até a fase P3, Pagar, Meus itens e Envios abrem as partes correspondentes do `/me/`.
Sem login, o menu (barra lateral e abas) mostra CEGs, Vitrine e Caixinhas (`/caixinhas/`); a barra de abas se ajusta ao número de seções; Pagar, Meus itens e Envios aparecem depois que o joiner entra (`SECOES_COM_LOGIN` em `apps/core/context_processors.py`).

### 10.5. Fases
| Fase | Escopo |
| :--- | :--- |
| P1 | Fundação: tokens, fontes, componentes, navegação (**entregue**) |
| P2 | CEGs e página da CEG. P2a, compra competitiva (§10.6), e P2b, visual da página e da home (§10.7): **entregues** |
| P3 | Pagar, Meus itens, Envios, login e 2FA |
| P4 | Vitrine e páginas de GOM |
| P5 | Backoffice |

### 10.6. Compra competitiva no segundo zero (joiner)
Decisão do produto: o joiner monta a lista antes, mas **a compra é manual e competitiva**. Nada é comprado automaticamente quando a contagem zera.

1. **Durante a contagem:** os cards ficam selecionáveis ("Adicionar à lista" / "Na lista"). A `ui-buybar` mostra a quantidade, o total e um botão neutro "Abre em mm:ss", que não faz nada.
2. **No segundo zero:** o botão vira "Pegar meus X" (primário). Um toque envia tudo para `/ceg/<slug>/bulk-claim/`, sem formulário. Nome e WhatsApp vêm da sessão.
3. **Resultado:** a `ui-sheet` mostra cada item como Garantido, Lista de espera #n ou Não foi dessa vez, com a chave Pix e o atalho "Ver tudo o que devo" (`/me/?tab=pagar#pagar`).

Detalhes:
- **Contagem:** usa um horário-alvo (`Date.now() + countdown_seconds`), com tique de 250 ms e recálculo no `visibilitychange`. Não atrasa com a aba em segundo plano. O servidor continua sendo a autoridade (`CEGNotOpenYetError`).
- **Lista salva:** fica no `localStorage` (`ceg-list:<slug>`), por aparelho. Sobrevive a recarregar a página.
- **Depois do envio:** os itens respondidos saem da lista e os cards viram indisponíveis (evento `slots-claimed`).
- **Visitante sem login:** vê "Entrar para reservar" com `?next=` da CEG.
- **Staff:** continua com a barra e o modal antigos (`_detail_claim_bar.html`), que permitem reservar para outra pessoa.
- **Arquivos:** `_detail_buybar.html`, `_detail_result_sheet.html` e `_detail_buy_script.html` (`cegBuyMixin()`, misturado em `cegDetailApp()`). Testes em `apps/cegs/tests_buying_flow.py`.

### 10.7. Página da CEG e home (P2b)
Aprovado no protótipo (artboards "P2b" no canvas do redesign). Regras:
- **Hero da CEG (`ui-hero`):** a imagem aparece inteira (contida) sobre um fundo desfocado dela mesma; tags (grupo, era, GOM), título e a contagem (`ui-count`) ficam por cima. A contagem pulsa nos últimos 10 s e respeita "reduzir movimento".
- **Fatos rápidos (`ui-facts`):** preço, vagas livres e prazo do item, logo abaixo do hero.
- **Filtros (`ui-filters`):** uma linha de chips fixa ao rolar (abaixo da topbar no celular) e o interruptor `ui-switch` "Só disponíveis".
- **Photocards (`ui-pick` + `ui-pc`):** a foto é o elemento principal. Selecionado = contorno na cor de destaque + `ui-tick`; tomado = cinza + `ui-stamp` ("Reservado"/"Pago"/"Esgotado"). O texto do status sempre acompanha a cor. Frete e taxa saem do card do joiner (ficam em "Como funciona o pagamento"); a equipe continua vendo valores e os chips de pagamento.
- **Informação de referência recolhida:** etapas de pagamento e Pix do item ficam no `<details class="ui-details">` "Como funciona o pagamento".
- **Ferramentas da equipe:** todas numa linha `ui-well` ("Equipe do GOM") abaixo do hero, em vez de espalhadas.
- **Home:** título "CEGs" + banner da plataforma → "Abrindo em breve" (`ui-rail`, contagem por card) → "Abertas agora" (busca, "Filtros" recolhidos, chips de grupo e um trilho por grupo com cards `ui-card` 16:10 e barra de reservas).
- **Acessibilidade:** alvos de toque ≥ 44 px, `aria-pressed` nos chips e cards, `role="switch"` no interruptor, `role="timer"` nas contagens, rótulos em botões só com ícone.
- **Celular (2026-12-28):** o topo encolhe para os sets aparecerem cedo (hero 200 px, fatos em 3 colunas); descrição, remessa e GOM ficam em "Sobre esta CEG" (recolhido). As regras do GOM continuam à vista.

## Cor da marca do GOM (C4)

- O GOM escolhe 1 de 6 cores prontas (`apps/goms/branding.py`); o padrão é a cor da plataforma.
- Só vale em páginas de **um** GOM: página pública, CEG, caixa e o painel do GOM. Home, Vitrine geral e `/me/`
  misturam GOMs e ficam com a cor da plataforma.
- `components/_brand_style.html` redefine `--ui-accent`, `--ui-accent-text`, `--ui-accent-soft`, `--ui-focus`,
  `--ui-accent-on-soft`, `--ui-seg-on` e, no escuro, `--ui-holo`. Componentes novos devem usar esses tokens
  (nunca o hex do rosa/azul) para acompanhar a cor do GOM.

## Contraste da página no modo claro (2026-11-25)

- O fundo da página fica um tom de lavanda abaixo do branco (`--ui-bg: #E6E1F1`, degradês `#F2D0E4` e `#D2D8F6`), com
  borda (`--ui-line` 11%) e sombra um pouco mais marcadas: os cards brancos se destacam sem depender de um modal
  escurecer o fundo. Texto comum, `--ui-muted` e `--ui-accent-text` continuam ≥ 4,5:1 sobre o fundo.
- Superfícies dentro dos cards também ganharam contraste: `--ui-surface-2: #EDE8F5` (caixas e botões fantasma,
  ≥ 4,5:1 para texto comum, muted, destaque, ok e perigo), `--ui-line` 14% e o novo `--ui-line-strong` (`#8A8398` no
  claro, `#6B7080` no escuro) na borda dos campos, ≥ 3:1 no branco e no `--ui-surface-2` (WCAG 1.4.11).

## Modo claro "velado" (2026-11-25, substitui os valores acima)

- Pedido do dono: o claro estava branco demais; o visual certo é o de um véu cinza-lavanda (como o escurecido de um
  print). Tokens: página `--ui-bg #D6D1E0` (degradês `#E2CDDA`/`#CCD1EA`), cards `--ui-surface #F1EEF6`, caixas
  `--ui-surface-2 #DCD7E3`, bordas de campo `--ui-line-strong #776F86`.
- Texto escurecido para seguir AA (≥ 4,5:1) em card, caixa, página e degradês: muted `#4F4A5E`, destaque
  `#92195A`, ok `#035C43`, perigo `#A0163C`, aviso `#7A4404`.
- `bg-white` das telas antigas segue o card no claro (override em ui.css). O QR do Pix usa `.keep-white`.
- O fundo do `<body>` no claro vinha de um estilo antigo no `base.html` com `!important`; agora usa `var(--ui-page)`.
- Barra lateral no claro (desktop): painel flutuante (`inset 12px`, cantos do card, `--ui-surface` + sombra), item
  ativo em pílula `--ui-accent-soft` com texto `--ui-accent-text` e ícone `--ui-accent`, rótulos de seção em versalete.
  O escuro não muda.
- Chip selecionado no claro: mesma pílula do item ativo da barra lateral (`--ui-accent-soft`, borda rosa 45%,
  texto `--ui-accent-text`). O degradê holográfico ficou só nas barras de progresso e enfeites.

### Barras fixas (sticky)
`html` e `body` usam `overflow-x: clip` (em `ui.css`), nunca `overflow-x-hidden`: `hidden` transforma o `body` em
contêiner de rolagem e nenhum `position: sticky` gruda. Busca da loja do GOM: `.ui-searchbar` (pílula de até 560px
com o campo `.ui-bare`, que fica fora da regra de inputs do modo escuro em `base.html`).

### Marca no topo
`components/_marca.html` (barra lateral e barra superior): nome da plataforma, **CegManager**, por padrão; em páginas de um GOM só (`brand_gom`: página pública, CEG, caixa e painel do GOM) mostra o nome do GOM e leva à página dele.

## Rodada de lançamento (2026-12-28)
- **Anel de foco no site todo:** `:focus-visible` com `--ui-focus` em links, botões, campos e `summary` (antes só dentro de `.ui-page`, e a barra lateral, o topo e as folhas ficavam sem).
- **Área de toque:** com `pointer: coarse`, `ui-btn-sm` e `ui-chip` (36 px visíveis) ganham uma área invisível até 44 px.
- **Contraste conferido** (WCAG 4,5:1 texto normal, 3:1 texto grande) nos dois temas em Início, CEG, enquete, Vitrine, Repasses, Entrar e Minha conta. O único problema (texto branco fixo no topo da enquete, 1,04:1 no claro) foi refeito em `ui-*`. Tokens do escuro: `--ui-muted` 6,5–7,6:1, `--ui-danger` 5,7–6,6:1.
- **Esqueleto do photocard:** brilho que passa no bolso (`ui-esqueleto`, 1,3 s, parado com "reduzir movimento") até a foto carregar ou falhar.
- **Movimento novo (só como resposta, nunca entre a pessoa e o botão de compra):** código do login (barras acendem, campo treme uma vez no erro), repasse pedido (carimbo + brilho no card), Vitrine (mesma entrada de grade da CEG) e Minha coleção (entrada curta ao trocar de grupo, `ui-entra`).
- **Erros acionáveis:** a falha da reserva aparece na própria barra de compra (sem `alert()`), diz o que fazer ("Toque de novo em Pegar") e nunca mostra o texto interno do erro.
