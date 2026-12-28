# AGENTS.md — Instruções & Manual Operacional para Agentes de IA

> ⚠️ **PROTOCOLO OBRIGATÓRIO PARA QUALQUER AGENTE / ASSISTENTE DE IA** ⚠️
> **1. NUNCA QUEBRE A MODULARIZAÇÃO:** Nenhum arquivo de template ou parcial pode ultrapassar 200 linhas. Mantenha os subcomponentes organizados na pasta `partials/`. Arquivos antigos que já passam do limite estão listados em `docs/TEMPLATES.md` (§1): não os faça crescer; ao mexer neles, tire pedaços para partials novos.
> **2. NUNCA USE EMOJIS BRUTOS:** Utilize 100% Lucide Icons (`stroke-width="1.75"`). Única exceção: o texto que o GOM copia para colar em redes sociais ("Gerar Texto"), que é texto e não interface.
> **3. PALETA BIPOLAR OBRIGATÓRIA:** Todo componente deve suportar **Pearl Y2K** (modo claro) e **Y3K Chrome** (modo escuro com `dark:`), de preferência pelas classes `ui-*` (`ui-card`, `ui-btn`, `ui-input`, `ui-disp`, `ui-muted`...) descritas em `docs/DESIGN_SYSTEM.md` §10. As paletas antigas (Soft Y2K / Cyber-Luxury, §2, §6 e §9) são só histórico.
> **4. PERMISSÕES CENTRALIZADAS:** Views da GOM herdam `apps.core.permissions.StaffRequiredMixin` (nunca crie outra cópia) e declaram `gom_permission` com uma chave de `apps/goms/permissions.py` (nova funcionalidade = nova chave no `CATALOG`). Quem precisa de 2FA é decidido só em `apps.core.two_factor.requires_two_factor` (novos papéis de GOM entram ali).
> **4.2. MULTI-GOM:** toda consulta de backoffice usa `Modelo.objects.for_gom(request.active_gom)` e todo registro novo recebe `gom=request.active_gom`. Em páginas públicas, os poderes de gestão vêm de `apps.goms.access.can_manage(request, obj)`. O teste `apps.goms.tests_isolation` precisa continuar passando. Rotas públicas ou do joiner precisam ser registradas em `apps/core/tests.py`, senão a matriz de permissões falha.
> **4.1. SEM CDN EXTERNO:** bibliotecas JS/CSS ficam em `static/vendor/` e cores/tema do Tailwind em `static/src/tailwind.theme.js` (a CSP bloqueia scripts de outros domínios).
> **5. NUNCA USE `|safe` PARA DADOS:** JSON em templates usa `{{ x|json_embed }}` (em `<script>`) ou `{{ x|json_attr }}` (em atributos). Download de URL informada por usuário usa `apps.core.net.fetch_public_url` (anti-SSRF).
> **6. DADOS PESSOAIS (LGPD):** endereço, CEP, CPF e afins usam `apps.core.fields.EncryptedTextField`; telas de staff que exibem esses dados chamam `apps.core.privacy.log_pii_access`.
> **7. ATUALIZE A DOCUMENTAÇÃO:** Qualquer alteração relevante em models, regras ou templates deve ser documentada nos arquivos especializados em `docs/`.

---

## ⚡ 1. Comandos de Teste Ultrarrápidos (Use Durante o Desenvolvimento)

> **REGRA DE OURO DE PERFORMANCE:** Nunca rode `python manage.py test apps.cegs` para testes pontuais durante o desenvolvimento! A suite de CEGs contém testes de concorrência com 50 threads simultâneas que demoram ~1 minuto. Rode **apenas** o método ou classe específica que você alterou (< 2 segundos).

```powershell
# 1. Testes de Participantes / Visão / Claims / Prazos (< 3s)
python manage.py test apps.participants.tests.ParticipantPrazosProximosTests.test_distinct_pix_keys_for_item_frete_taxa
python manage.py test apps.participants.tests.ParticipantPrazosProximosTests
python manage.py test apps.participants.tests.ParticipantProfileTests

# 2. Testes de CEGs / Criação / Edição / Recorte (< 10s)
python manage.py test apps.cegs.tests.CreationsHubIntegrationTests apps.cegs.tests_crop_studio
python manage.py test apps.cegs.tests_crop_studio
python manage.py test apps.goms.tests_pix           # chaves Pix padrão do GOM e hierarquia
python manage.py test apps.cegs.tests.UpdateCEGViewTests
python manage.py test apps.cegs.tests_consultas      # páginas do painel sem consultas repetidas nem catálogo inteiro
python manage.py test apps.cegs.tests_reserva_leve   # reserva com poucas consultas, aviso resumido da abertura, resultado com Pagar agora

# 3. Testes de Caixas / Logística / Vitrine (< 8s)
python manage.py test apps.cegs.tests_caixas.CaixaModelAndCascadeTests
python manage.py test apps.cegs.tests_caixas.CaixasViewsTests
python manage.py test apps.cegs.tests_vitrine

# 4. Testes de Analytics (< 2s)
python manage.py test apps.analytics.tests

# 5. Suite Completa de Participantes (< 4s)
python manage.py test apps.participants

# 6. Regressões de Segurança: OTP, sessão, troca de identidade (< 5s)
python manage.py test apps.participants.tests_security
python manage.py test apps.participants.tests_nick  # nick#tag: regras, conta antiga escolhendo, código fora das páginas públicas
python manage.py test apps.participants.tests_vazamento  # ninguém alcança dado de outro joiner; rota nova com id entra em ROTAS_COM_DONO
python manage.py test apps.core.tests_two_factor   # 2FA do backoffice
python manage.py test apps.goms                    # GOMs, equipe, convites e isolamento entre GOMs (< 12s)
python manage.py test apps.avisos                  # push, preferências e lembretes (abertura 1 h/5 min, prazo 5 d/1 d)
python manage.py test apps.participants.tests_instalar  # cartão Instalar app só depois da 1ª reserva
python manage.py test apps.ajuda  # Como funciona e Problemas e sugestões
python manage.py test apps.goms.tests_gom_teste  # comando da GOM de teste (criar, dar itens, reabrir)
python manage.py test apps.avisos.tests_comunicados apps.cegs.tests_duplicar apps.goms.tests_nota apps.participants.tests_resumo_pagar  # avisar joiners, duplicar CEG, nota da GOM, "Você deve" na home
python manage.py test apps.participants.tests_legal apps.goms.tests_equipe_legal  # idade, Termos, aceite com versão, equipe e "Esqueci a senha"

# 7. Matriz de Permissões de todas as rotas (< 2s) — rode ao criar/alterar views
python manage.py test apps.core

# ⚠️ Suite Completa de CEGs (RODAR APENAS NA ENTREGA FINAL) (~50s)
python manage.py test apps.cegs
```

---

## 🗺️ 2. Mapa Rápido da Arquitetura & Onde Fica Cada Coisa

| Módulo / Funcionalidade | Modelo Principal | Views / Lógica | Templates Principais |
| :--- | :--- | :--- | :--- |
| **Vitrine Pública (Home)** | `CEG`, `Group`, `Era` | `apps/cegs/views.py:home` | `templates/home.html`<br>`templates/cegs/partials/_home_*` |
| **Detalhe da CEG / Claims** | `CEG`, `ItemSlot`, `Set` | `apps/cegs/views.py:ceg_detail` | `templates/cegs/detail.html`<br>`templates/cegs/partials/_detail_*` |
| **Painel do Participante (`/me/`)** | `Claim`, `Participant` | `apps/participants/views.py:my_claims` | `templates/participants/my_claims.html`<br>`templates/participants/partials/` |
| **Hub de Criações GOM** | `CEG`, `Group`, `Era` | `apps/cegs/creations_views.py` | `templates/cegs/creations.html`<br>`templates/cegs/partials/_creations_*` |
| **Caixas & Remessas** | `Caixa`, `ItemRateCaixa` | `apps/cegs/caixas_views.py` | `templates/cegs/caixas_list.html`<br>`templates/cegs/caixa_detail.html` |
| **Vitrine Pronta Entrega** | `ItemVitrine` | `apps/cegs/vitrine_views.py` | `templates/cegs/vitrine.html`<br>`templates/cegs/vitrine_form.html` |
| **Analytics & BI** | — | `apps/analytics/views.py` | `templates/analytics/dashboard.html`<br>`templates/analytics/ceg_status.html` |
| **Consulta Joiner & Envios** | `PacoteNacional`, `Claim` | `apps/cegs/envios_views.py` | `templates/cegs/consulta_joiner.html`<br>`templates/cegs/envios_nacionais.html` |
| **Login do joiner (código no e-mail) & cadastro** | `Participant`, `EmailOTP` | `apps/participants/login_views.py`, `apps/auth_otp/email_login.py` | `templates/participants/login_otp.html`<br>`templates/participants/cadastro.html` |
| **Painel do GOM (Início, menu, busca Ctrl+K)** | `Gom`, `GomMembership`, `GomInvite` | `apps/goms/` (`dashboard.py`, `menu.py`, `permissions.py`) | `templates/goms/`<br>`templates/components/_sidebar_gom_menu.html` |
| **Cobranças Pix** | `Cobranca` | `apps/pagamentos/` | `templates/participants/partials/_pagar_*` |
| **Mensagens & Reservas da Vitrine** | `Conversa`, `Mensagem`, `ReservaVitrine` | `apps/conversas/` | `templates/conversas/` |
| **Repasses de vaga** | `Repasse` | `apps/repasses/` | `templates/repasses/` |
| **Push no celular** | `Inscricao`, `Preferencia` | `apps/avisos/` | `templates/components/_push_card.html` |
| **Catálogo de grupos e eras** | `KpopGroup`, `Era` | `apps/groups/`, `apps/cegs/catalogo_views.py` | — |
| **Como funciona & Problemas e sugestões** | `Sugestao` | `apps/ajuda/views.py` | `templates/ajuda/` |
| **Bot WhatsApp (login por código; sai com o S3)** | `WhatsAppOTPToken` | `apps/auth_otp/views.py` | `templates/admin/whatsapp_manager.html` |

---

## 📚 3. Documentação Modular Especializada

Para detalhes aprofundados sem poluir o contexto de desenvolvimento, consulte os documentos dedicados em `docs/`:

1. **[docs/DESIGN_SYSTEM.md](file:///d:/Users/hudo/Documents/GitHub/ceg/docs/DESIGN_SYSTEM.md):** Diretrizes oficiais de UI/UX, visão artística, paleta bipolar, proporções de photocards e tokens visuais.
2. **[docs/TEMPLATES.md](file:///d:/Users/hudo/Documents/GitHub/ceg/docs/TEMPLATES.md):** Catálogo detalhado das telas da aplicação, inventário de cada partial, regras visuais e limites de linhas.
3. **[docs/BUSINESS_RULES.md](file:///d:/Users/hudo/Documents/GitHub/ceg/docs/BUSINESS_RULES.md):** Regras completas de resolução hierárquica de chaves Pix, concorrência no Segundo Zero com `select_for_update`, ciclo de vida do item (`claim.lifecycle`), cascata de caixas, retenção de caixinha e estúdio de recorte com fallback Pillow CORS.
4. **[docs/PROJECT_OVERVIEW.md](file:///d:/Users/hudo/Documents/GitHub/ceg/docs/PROJECT_OVERVIEW.md):** Visão geral da plataforma, arquitetura dos apps Django, setup e comandos gerais.
5. **[docs/IDEAS_BACKLOG.md](file:///d:/Users/hudo/Documents/GitHub/ceg/docs/IDEAS_BACKLOG.md):** Roadmap de melhorias e ideias de inovação em espera.
6. **[docs/MULTI_GOM_DESIGN.md](file:///d:/Users/hudo/Documents/GitHub/ceg/docs/MULTI_GOM_DESIGN.md):** Desenho da plataforma com vários GOMs (dono, admins, isolamento de dados, entregas M1–M4).
7. **[docs/CATALOG_IMPORT_PLAN.md](file:///d:/Users/hudo/Documents/GitHub/ceg/docs/CATALOG_IMPORT_PLAN.md):** Importação do catálogo (I1 entregue: seed e seletor "busca primeiro"): top 500 grupos/100 solistas via Wikidata + MusicBrainz, seed revisável e manutenção de eras.
8. **[docs/GOM_CUSTOMIZATION_PLAN.md](file:///d:/Users/hudo/Documents/GitHub/ceg/docs/GOM_CUSTOMIZATION_PLAN.md):** Plano da personalização por GOM: regras, padrões de CEG, opções de envio, cor da marca (C0–C4 entregues; C5, mensagens do bot, foi substituído pelo push do S4).
9. **[docs/SITE_ONLY_PLAN.md](file:///d:/Users/hudo/Documents/GitHub/ceg/docs/SITE_ONLY_PLAN.md):** Plano para tirar Google Forms e WhatsApp: cobranças com Pix de valor exato, endereços no site, login novo (Google, passkey, e-mail), push e mensagens (S1, S2, S4 e S5 entregues; S3 entregue só com código no e-mail).
10. **[docs/SECURITY_PLAN.md](file:///d:/Users/hudo/Documents/GitHub/ceg/docs/SECURITY_PLAN.md):** Plano de hardening de segurança (CSP, 2FA, LGPD, anti-SSRF) e pendências.
11. **[docs/PLANO_LANCAMENTO.md](file:///d:/Users/hudo/Documents/GitHub/ceg/docs/PLANO_LANCAMENTO.md):** Plano do lançamento: privacidade, nick#tag para repasses, estabilidade (Redis, fila, alertas, restauração, carga) e visual (movimento + tela piloto).
12. **`.claude/skills/`:** `ceg-design` (design, movimento e texto de interface, com a identidade Pearl Y2K / Y3K Chrome em primeiro lugar) e as skills oficiais do GSAP (`gsap-*`; a biblioteca vem de `static/vendor/`, nunca npm/CDN). Leia a `ceg-design` antes de mexer em qualquer tela.

---

## 📋 4. Checklist Obrigatório ao Finalizar Qualquer Tarefa

- [ ] Código modularizado: nenhum template ou parcial novo/alterado ultrapassa **200 linhas**.
- [ ] 100% **Lucide Icons** utilizados com traço uniforme (`stroke-width="1.75"`), sem emojis soltos no HTML.
- [ ] Imagens em listas/grades usam `src="{{ url|thumb }}" data-full="{{ url }}" loading="lazy" decoding="async"`.
- [ ] Suporte a **Dark Mode** implementado (`dark:bg-slate-900`, `dark:border-slate-800`, `dark:text-white`).
- [ ] Testes pontuais ultrarrápidos executados e passando com louvor (`OK`).
- [ ] Se houve novas telas ou partials criados: atualizados [docs/TEMPLATES.md](file:///d:/Users/hudo/Documents/GitHub/ceg/docs/TEMPLATES.md) e [docs/PROJECT_OVERVIEW.md](file:///d:/Users/hudo/Documents/GitHub/ceg/docs/PROJECT_OVERVIEW.md).
