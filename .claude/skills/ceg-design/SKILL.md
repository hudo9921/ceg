---
name: ceg-design
description: >-
  Regras de design, movimento e texto de interface do CegManager. Use antes de criar ou mudar qualquer tela,
  template, partial, CSS ou animação (inclusive com GSAP), num redesign ou ao revisar se uma tela está boa.
  A identidade Pearl Y2K (claro) / Y3K Chrome (escuro) vem sempre primeiro.
---

# CegManager: design, movimento e texto

Ordem de prioridade quando algo conflitar:
1. **Identidade visual:** `docs/DESIGN_SYSTEM.md` §10 (Pearl Y2K × Y3K Chrome) e as classes `ui-*`.
2. **Regras do projeto:** `AGENTS.md` (200 linhas por template, Lucide com `stroke-width="1.75"`, sem CDN, multi-GOM).
3. **Este arquivo.** Ele refina, nunca apaga a identidade.

Mudança de identidade (cor da marca, fontes, raios, assinaturas) só com decisão explícita do dono do projeto.

## 1. A identidade que não se perde

| | Pearl Y2K (claro) | Y3K Chrome (escuro) |
| :--- | :--- | :--- |
| Clima | perolado, macio, gloss, holográfico | quase preto, cromo prateado, HUD |
| Acento | rosa `#C8307A` com gloss | azul elétrico `#2A62F5` com brilho |
| Cantos | redondos (22 / 14 / 999 px) | retos (4 / 3 / 3 px), cantos de HUD (`ui-hud`) |
| Fonte de destaque | M PLUS Rounded 1c | Chakra Petch, MAIÚSCULAS só em títulos |
| Assinatura | holo nas pílulas ativas e no progresso, gloss no photocard | barras segmentadas, scan-line no photocard |

- Use tokens e `ui-*` (`ui-card`, `ui-btn`, `ui-well`, `ui-label`, `ui-mono`, `ui-pc`...). Nada de cor solta nem `dark:` espalhado em componente novo.
- O photocard (`ui-pc`, 2:3) é o protagonista. A foto manda; o resto serve a ela.
- `ui-label` (rótulo acima do título) só quando informa algo (data, contagem, etapa). Nunca como enfeite em toda seção.

## 2. Antes de mexer numa tela

- **Critique o maior problema primeiro**, não a lista toda de detalhes.
- **3 segundos:** a pessoa entende o que é a tela e qual é a próxima ação?
- **Uma ação principal por bloco.** As outras ficam como `ui-btn-ghost` ou link.
- Comece pelo celular: os joiners usam o site pelo telefone. Recomponha a tela para o celular, não só encolha.

## 3. Acabamento

- **Cor só com significado:** acento = ação ou seleção; verde/âmbar/vermelho = status (`ui-ok`/`ui-warn`/`ui-danger`), sempre com texto ou ícone junto. O resto é a tinta do texto em 3 ou 4 intensidades.
- **Espaço antes de borda:** separe por espaço ou fundo (`ui-well`). Linha só com 8 a 16% de opacidade (`var(--ui-line)`).
- **Cantos aninhados:** canto interno = canto externo − espaçamento entre eles (card 22 com padding 8 → bloco interno 14).
- **Texto:** leitura com 16 px, nada abaixo de 11–12 px; frases em caixa normal; números e dinheiro em `ui-mono`.
- **Toque:** alvos de 44 px no mínimo; ações principais na zona do polegar.
- **Ícones:** Lucide, um só traço (1.75), uma cor.

## 4. Movimento

O movimento mostra o que mudou e dá vida ao photocard. Ele não decora.

**Números (iguais nos dois temas, muda só o caráter):**
- Entrada de elemento: 600 a 900 ms, deslocamento de 14 a 16 px, só `opacity` e `transform`.
- Cascata: 60 a 90 ms entre itens; o que chega junto termina em no máximo 240 ms de diferença.
- **Nunca quicar.** Uma curva por página:
  - Pearl Y2K: `cubic-bezier(.16,1,.3,1)` (GSAP `expo.out`), 700–900 ms, macio.
  - Y3K Chrome: `cubic-bezier(.22,1,.36,1)` (GSAP `power3.out`), 450–600 ms, seco e rápido, como scan de HUD.
- Fotos aparecem quietas: fade com leve subida, sem zoom nem parallax ao rolar.

**Onde animar:**
- **Um grande momento por página**, bem feito (ex.: a contagem da abertura, a grade de photocards se organizando). O resto fica quieto.
- Só um terço a metade dos blocos de uma página tem entrada. Animar tudo parece template.
- **Anime o objeto que mudou:** item reservado → o próprio card responde, não a página.
- Hover: só cor, fundo e borda (100 a 300 ms), **sem levantar nem crescer**. Toque/clique: afunda para `scale(.97)`.
- Loops param quando saem da tela.

**Regras que não se quebram:**
- **Segundo Zero:** nada anima entre a pessoa e o botão de compra. A `ui-buybar` e o "Pegar meus X" aparecem prontos, sem entrada nem atraso; a animação vem só depois, como resposta (reservado, esgotado).
- **Reduzir movimento** (`prefers-reduced-motion`), sem JavaScript ou numa captura de tela: a tela aparece pronta e completa, no estado final.
- Nada de mudança de layout ao carregar: reserve espaço (largura/altura ou `aspect-ratio`) para imagens e contadores.

**GSAP neste projeto:**
- Arquivo em `static/vendor/` (sem npm e sem CDN), carregado só nas páginas que animam.
- Sempre dentro de `gsap.matchMedia()` com o caso `reduceMotion` levando ao estado final.
- Combine com Alpine (`x-init`) e limpe ao trocar de tela (`mm.revert()`).
- Animação de UI simples (abrir modal, hover, chip) continua em CSS/Tailwind; GSAP é para sequência, cascata, Flip e scroll.

## 5. Desempenho

- Por página: JS até ~450 KB e imagens até ~1,2 MB transferidos.
- Imagem em lista ou grade: `src="{{ url|thumb }}" data-full="{{ url }}" loading="lazy" decoding="async"`, com tamanho reservado. A foto principal do topo não é lazy.
- Foto no máximo com 2x a largura em que aparece.
- Sem leitura de layout em `scroll`/`mousemove`; use `gsap.quickTo()` para o que atualiza muito.

## 6. Texto da interface

- **Botão = ação + objeto**, em 2 a 4 palavras: "Pegar meus 3 itens", "Pagar com Pix", "Salvar endereço". O botão faz exatamente o que diz.
- **Diga o que mudou** depois de cada ação ("2 itens reservados. Pague até 18h.").
- **Erro com a menor correção possível** ("O código tem 6 números." em vez de "Dados inválidos.").
- **Nunca invente** número, prazo, depoimento ou sucesso. Sucesso só depois de salvar de verdade.
- **Corte a cara de texto de IA:** "Descubra", "Eleve sua experiência", "de forma simples e rápida", "incrível!", exclamação no meio do texto, travessão em excesso, números redondos inventados ("+10 mil fãs").
- Português do dia a dia, como uma GOM falaria com joiner.

## 7. Conferir antes de entregar

- Veja a tela de verdade no navegador: 390 px e 1440 px, claro e escuro.
- Compare com o antes e diga o que melhorou de fato.
- Teste com "reduzir movimento" ligado: a tela tem que aparecer completa.
- Rode os testes pontuais do `AGENTS.md` e atualize `docs/DESIGN_SYSTEM.md` quando uma regra mudar.

---
Regras de movimento, acabamento e texto adaptadas de [taste-skill](https://github.com/Leonxlnx/taste-skill)
(Leon Lin, licença MIT), filtradas pela identidade do CegManager. GSAP: skills oficiais da GreenSock
em `.claude/skills/gsap-*` (licença MIT, `GSAP-LICENSE.txt`).
