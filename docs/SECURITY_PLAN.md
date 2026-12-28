# SECURITY_PLAN.md — Plano de Hardening de Segurança

> Pré-requisito para salvar endereços dos joiners (Fase 5) e pagamentos Pix (Fase 6).
> **Criado em:** 23/11/2026. Marque os itens concluídos conforme forem entregues.

---

## Fase 0 — Rede de Segurança (CI + Backup)
- [x] GitHub Action roda a suíte de testes antes do deploy via SSH; falha bloqueia o deploy.
- [x] Backup `pg_dump` executado no servidor antes de cada `docker compose up`.

## Fase 1 — Correções Críticas de Sequestro de Conta
- [x] 1.1 OTP nunca retornado em respostas HTTP (`dev_code` só com `DEBUG` + provider `console`).
- [x] 1.2 Claims de joiners usam **somente** o participante da sessão; POST não troca identidade nem `participant_id` da sessão.
- [x] 1.3 Rate limit de envio de OTP (por telefone e IP) + bloqueio após falhas de verificação + `secrets` para gerar códigos.
- [x] 1.4 Open redirect corrigido (`url_has_allowed_host_and_scheme` no `next`).
- [x] 1.5 Rotação de sessão (`cycle_key`) no login e `flush` no logout.

## Fase 2 — Modelo Único de Autorização
- [x] `apps/core/permissions.py` com `StaffRequiredMixin` / `staff_required` únicos (as 7 cópias foram removidas).
- [x] Protegidas: APIs e dashboard de analytics e `ConsolidatePollingView`.
- [x] Revisadas e mantidas públicas: `CaixaDetailView` (o joiner só vê os próprios dados; as abas de gestão são só para staff) e `CEGPollingSummaryAPIView` (o mesmo dado de transparência da página pública: nome + final do WhatsApp).
- [x] `csrf_exempt` removido dos toggles de pagamento e das notificações GOM (todos os callers JS já enviam `X-CSRFToken`).
- [x] `CaixaCreateView` duplicada (versão incompleta) removida.
- [x] Teste de matriz de permissões em `apps/core/tests.py` percorrendo todas as rotas com objetos reais (anônimo, joiner logado e usuário Django sem staff).
- [x] Convenção única: anônimo → redirect para o login (ou JSON 401); autenticado sem staff → 403 (página ou JSON).

## Fase 3 — Hardening da Plataforma
- [x] Settings: `DEBUG=False` por padrão, `SECRET_KEY` obrigatória fora do DEBUG, cookies `Secure`/`HttpOnly`/`SameSite`, HSTS (30 dias), `SECURE_PROXY_SSL_HEADER`, nosniff, referrer policy, COOP, `X_FRAME_OPTIONS=DENY`.
- [x] CI roda `check --deploy --fail-level WARNING` (silenciados apenas W005/W008/W021, com justificativa em settings).
- [x] Docker: portas 8000/8080 apenas em `127.0.0.1`; `POSTGRES_PASSWORD` obrigatória; Redis ligado ao Django (`REDIS_URL`).
- [x] Caddy: `:80` (IP cru) redireciona para `https://valcegs.duckdns.org`.
- [x] CDN: versões fixas em todas as libs + SRI (exceto Tailwind Play CDN, que não envia CORS — resolver com build local do Tailwind).
- [x] XSS: `|safe` removido; JSON embutido em `<script>`/atributos via filtros `json_embed`/`json_attr` (`apps/core/templatetags`).
- [x] Uploads: arquivos que o Pillow não abre são recusados (`InvalidImageError`), mensagem amigável via middleware.
- [x] SSRF: `apps/core/net.py:fetch_public_url` (só http/https, bloqueia IPs internos inclusive em redirects, limite de tamanho) no crop e no `color_utils`; path traversal bloqueado no `color_utils`.
- [x] Admin: rate limit de login (10 falhas / 15 min por IP e por usuário, HTTP 429) em `apps/core/admin_throttle.py`.
- [x] Logging de segurança (logger `security`: logins staff, bloqueios, acessos negados; OTP sem código e com telefone mascarado).
- [x] 2FA para staff entregue na Fase 4.6 (ver abaixo).
- [ ] **Não feito por decisão:** mudar o caminho `/admin/` — segurança por obscuridade com baixo ganho após o rate limit, e `/admin/login/` está fixo em dezenas de pontos.
- [x] Build local do Tailwind + CSP — feito na Fase 4.7.

## Fase 4 — Fundações de Proteção de Dados (LGPD)
- [x] `EncryptedTextField` (Fernet, `apps/core/fields.py`) com chave própria `FIELD_ENCRYPTION_KEY` (rotação via `rotate_encryption_keys`). Endereço/CEP do `PacoteNacional` já criptografados (migração `cegs.0032` criptografa dados legados).
- [x] Auditoria de acesso a PII: evento `PII_ACCESS` via `apps.core.privacy.log_pii_access` (já aplicado na edição de pacote no admin).
- [x] Retenção: `purge_personal_data` (endereço 180 dias após a entrega, OTP 30 dias) — agendar no cron do servidor.
- [x] Titular: baixar meus dados (JSON) e pedir exclusão no perfil do `/me/`; ação "Anonimizar (LGPD)" no admin (bloqueada com pendências); página pública `/privacidade/`.
- [x] Backups criptografados com AES-256 quando `BACKUP_PASSPHRASE` está definida.
- [ ] **Com você:** revisar o texto de `/privacidade/` (rascunho técnico, não é parecer jurídico) e apagar os dumps de produção da pasta local `backups/`.
- [x] **Antes de coletar endereços (Fase 5):** 2FA para staff — feito na Fase 4.6.

## Fase 4.5 — Revisão geral pós-plano
- [x] `initadmin` deixava a senha do admin voltar para `ADMIN_PASSWORD` a cada restart (e o `.env.example` sugeria `admin123`): agora só cria, recusa senha fraca e só redefine com `ADMIN_PASSWORD_RESET=True`.
- [x] `.dockerignore`: `.env`, `.git` e `backups/` não entram mais na imagem; `collectstatic` roda com valores descartáveis e falha alto.
- [x] Container web sem root; CI constrói a imagem e confere usuário/estáticos.
- [x] DRF nasce fechado (`IsAdminUser`) — nenhuma view usa DRF hoje.
- [x] Cabeçalhos no Caddy: CSP mínima, `Permissions-Policy`, sem `Server`.
- [x] `pip-audit`: nenhuma vulnerabilidade conhecida nas dependências (23/11/2026).
- [ ] **Com você:** trocar a senha do admin em `/admin/password_change/` caso ainda seja a do `.env` (ex.: `admin123`).
- [x] CSP completa — feita na Fase 4.7.

## Fase 4.6 — 2FA obrigatório no backoffice
- [x] TOTP (`django-otp`) + 10 códigos de recuperação de uso único; QR code gerado no servidor.
- [x] `StaffTwoFactorMiddleware`: staff que só passou pela senha não abre nenhuma rota além de `/admin/seguranca/2fa/configurar|verificar/` e logout (matriz de rotas testa isso).
- [x] `is_staff_user` também exige sessão verificada (defesa em profundidade).
- [x] Tentativas erradas com espera crescente (throttling do django-otp); sessão de staff expira em 12h (`STAFF_SESSION_AGE`).
- [x] Recuperação: `python manage.py reset_2fa <usuario>` ou excluir o dispositivo no admin (seção OTP).

## Fase 4.7 — Frontend sem CDN, CSP e deploy automatizado
- [x] Tailwind compilado no build do Docker (estágio Node); Play CDN só em desenvolvimento.
- [x] Alpine, Lucide, Cropper e Chart.js servidos de `static/vendor/` (arquivos conferidos contra os hashes SRI anteriores).
- [x] CSP no Django: scripts só do próprio site, `connect-src 'self'`, `form-action 'self'`, `frame-ancestors 'none'`, `object-src 'none'`, `upgrade-insecure-requests`. Ainda exige `'unsafe-inline'`/`'unsafe-eval'` (scripts inline nos templates e Alpine.js).
- [x] `ALLOWED_HOSTS` explícito em produção.
- [x] Deploy versionado em `scripts/deploy.sh`: troca a senha padrão do Postgres (pública no histórico do git), confere `/health/` com banco e instala o cron de backup/retenção.
- [x] CI roda `pip-audit` a cada push.
- [ ] **Futuro:** remover `'unsafe-eval'` exigiria o build CSP do Alpine (reescrever expressões dos templates); backups fora do servidor (ex.: bucket R2 com criptografia).

## Fase 4.8 — Vazamento entre pessoas (2026-12-28)
- [x] Página pública da CEG não mostra quem reservou nem quem votou: só a equipe do GOM e a própria pessoa ("Reservado por você", "Você" na fila da enquete). Vale para o HTML e para os dados da página (`claimed_by_name`/`claimed_by_social`).
- [x] Conta da equipe não "vira" o joiner de mesmo apelido na página da CEG (antes, nome e telefone do joiner apareciam no formulário).
- [x] Telefone não é identidade: buscas por telefone só consideram contas com e-mail e recusam quando há mais de uma (`apps/participants/contas.py`); o log de auditoria só liga a uma conta única.
- [x] Teste `apps.participants.tests_vazamento`: um joiner tenta cada rota com id de outro joiner (endereço, aviso, pacote, Pix, mensagem, reserva da vitrine, repasse) e precisa receber "não encontrado" sem nada mudar. Rota nova de joiner com id na URL entra em `ROTAS_COM_DONO`.
- [x] Repasse público mostra quem está repassando (o @ ou o apelido, nunca telefone) só para quem entrou no site: a pessoa escolheu anunciar e quem quer a vaga precisa combinar com ela. O formulário avisa isso antes de anunciar.
- [x] Repasse para uma pessoa é pelo código nick#tag (`apps/participants/nick.py`), nunca pelo telefone: só a conta dona do código vê e aceita. Conferir um código tem limite de 30 por hora por pessoa e devolve só o primeiro nome ou apelido. O código não aparece em página pública (`tests_nick`).
- [x] Logs sem dado pessoal: a ordem de chegada do Segundo Zero não grava mais nome nem WhatsApp (antes ia um bloco por reserva para o log do Docker), erros de envio de WhatsApp mostram só os 4 últimos números e o bot desligado (`WHATSAPP_PROVIDER=off`) não loga nada da mensagem. A lista de disputas em memória ficou limitada a 500 e sem dado pessoal.
- [x] Auditoria só com o id da conta: tentativa de reserva (`ClaimAttemptLog.participant`), fila de espera e `AuditLog` guardam o id, e os rótulos dizem "joiner #id". Nome, telefone e @ vêm da conta na hora de mostrar (`quem_nome`, `quem_telefone`, `quem_arroba`), então o dado pessoal fica só no cadastro e a anonimização (LGPD) vale para tudo de uma vez. Os campos de texto ficam só para os registros antigos (arquivo do ValCegs, que não é mexido). Teste: `apps.cegs.tests_audit.AuditoriaSoComIdTests`.

## Fase 4.9 — Termos, Política e cookies (2026-12-28)
Decisões: a plataforma e cada GOM são controladores (cada um pelo que faz); idade mínima de 13 anos, pedindo só o ano
de nascimento; cookies só informados (sem banner: o site só usa os necessários); Termos de uso com aceite guardado.
- [x] Política de privacidade reescrita (`/privacidade/`): quem cuida dos dados, dados e bases legais (LGPD art. 7º),
  quem vê o quê, com quem compartilhamos (Oracle Cloud nos EUA, Cloudflare, Gmail, serviços de push, Correios),
  cookies (`sessionid` e `csrftoken`, mais o armazenamento local), prazos de guarda, adolescentes, segurança e direitos.
- [x] Termos de uso (`/termos/`): a plataforma não vende nem recebe dinheiro; reservar é se comprometer a pagar;
  a GOM decide cancelamentos e reembolsos; compromissos da GOM com os dados dos joiners; o que não pode; foro do consumidor.
- [x] Cadastro do joiner pede o ano de nascimento (menos de 13 não cria conta; de 13 a 17 declara a autorização do
  responsável) e o aceite. Guarda `termos_versao` e `termos_aceitos_em`; quando `apps/core/legal.VERSAO` muda, o
  cadastro pede o aceite de novo (`cadastro_completo`). Contas que já existem confirmam o ano e aceitam na próxima entrada.
- [x] Equipe das GOMs: o convite pede e-mail e o aceite; quem já é da equipe passa por `/painel/termos/` uma vez por
  versão (`apps/goms/equipe_legal.py`, modelo `AceiteTermosEquipe`). O e-mail serve para "Esqueci a senha"
  (`/entrar/esqueci/`): link de 1 hora, mesma resposta exista ou não a conta, limite de 5 pedidos por hora por IP,
  e o autenticador continua pedido depois da troca.
- [x] "Baixar meus dados" traz também e-mail, código nick#tag, ano de nascimento, aceite, repasses, cobranças Pix e avisos no celular.
- [x] Contato de privacidade: `PRIVACIDADE_EMAIL` no `.env` (se vazio, usa o `DEFAULT_FROM_EMAIL`).
- [x] Retenção continua no cron diário do servidor (03:30, `scripts/deploy.sh`).
- [ ] Revisão dos textos por advogado(a) antes de crescer (os textos são um rascunho bem feito, não parecer jurídico).
- [ ] Se a plataforma virar empresa: guardar registros de acesso por 6 meses (Marco Civil, art. 15) e nomear encarregado(a).

## Depois deste plano
- **Fase 5:** endereço/CEP no perfil, pré-preenchendo a solicitação da Caixinha.
- **Fase 6:** Pix — decidir entre (a) BR Code estático com valor exato + fila de comprovantes, ou (b) Pix dinâmico via PSP com webhooks assinados.
