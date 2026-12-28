# Plano de lançamento: privacidade, nick#tag, estabilidade e visual

Escrito em 2026-12-28. Cada etapa vira uma branch a partir do `develop`, com testes, e só vai para o `main` com OK.
Custo: R$ 0 em tudo (nada de serviço pago).

## Ordem

| # | Etapa | Tamanho | Depende de |
|---|---|---|---|
| 0 | Subir o que já está no `develop` (privacidade + repasse mostra quem) | pequeno | **no ar em 2026-12-28** |
| 1 | Nick#tag e repasse por código | médio | **pronto no `develop`** |
| 2 | Estabilidade (Redis, fila, alertas, teste de restauração) | médio | **pronto no `develop`** (falta criar o monitor) |
| 3 | Visual: base de movimento + tela piloto | médio | escolha da tela piloto |
| 4 | Visual: levar o piloto para as outras telas | grande | aprovação do piloto |

As etapas 1 e 2 podem andar juntas. A 3 vem depois da 1, para as telas novas (código do nick, repasse) já nascerem no visual novo.

---

## 0. O que já está pronto no `develop`

- Página da CEG: o público vê só "Reservado"; a pessoa vê "Reservado por você"; a equipe do GOM vê quem é.
- Enquetes: fila de votos sem nome nem telefone para o público ("Joiner" / "Você").
- Equipe com apelido igual ao de um joiner não herda os dados dele.
- Buscas por telefone só contam contas ativas e recusam quando há mais de uma.
- Anúncio de repasse público mostra "Repassada por @fulano" para quem entrou no site.
- Teste `apps.participants.tests_vazamento` em todo deploy.

**Para subir:** backup + contagem de linhas antes e depois, push no `main`, conferir o site. Sem migração.

---

## 1. Nick#tag

O `Participant` já tem o campo `username` (o "apelido" do cadastro). Ele vira o **nick**, e entra um campo novo, `tag`.

### Regras
- Nick: 3 a 20 caracteres, letras sem acento, números, `.` e `_`. Maiúsculas e minúsculas contam como iguais.
- Tag: 4 números sorteados (1000–9999). O par nick + tag é único no site.
- Ao mudar o nick, a tag continua se estiver livre; senão, sorteia outra.
- O código (`bia#4821`) **não aparece em página pública**. Só a própria pessoa e a equipe do GOM o veem.

### Banco
- Migração: campo `tag` + índice único em (`lower(username)`, `tag`).
- Contas que já têm apelido válido ganham uma tag na migração.
- Contas sem apelido, ou com apelido inválido: na próxima entrada, a pessoa cai numa tela curta "Escolha seu nick" antes de seguir.
  Hoje são poucas (o login por e-mail é de 20/12).

### Telas (visual)
- **Cadastro:** o campo "Apelido" vira "Seu nick", com a regra escrita embaixo e aviso na hora se estiver em uso.
- **Tela "Escolha seu nick"** (contas antigas): um campo e um botão, no padrão do cadastro.
- **`/me/`:** cartão "Seu código" com `bia#4821` em fonte mono, botão Copiar e a frase "Passe este código para quem for repassar um item para você".
- **Repasse para uma pessoa:** o campo de WhatsApp vira "Código da pessoa (ex.: bia#4821)".
  Ao digitar, o site mostra "Vai para: **Bia** (bia#4821)" e só aí libera o botão.
  Código errado: "Nenhuma conta com esse código".
- **Equipe do GOM:** a busca de joiner (consulta e alocação) passa a aceitar `nick#tag`, além do telefone.

### Segurança
- Repasse vai para a conta escolhida (`para`), nunca "para quem tiver o telefone".
  Sai o caminho por `para_whatsapp` em `recebidos()` e `responder()`.
- A consulta "de quem é esse código" tem limite por pessoa (ex.: 30 por hora), para ninguém varrer códigos.
- Antes de subir: conferir em produção se há repasses pendentes ainda "por telefone" (precisa do seu OK para rodar a consulta) e decidir caso a caso.

### Testes
- Cadastro e troca de nick: regra, nick repetido com tags diferentes, tag mantida ou trocada.
- Repasse por código: vai para a conta certa, outra conta com o mesmo telefone não vê nem aceita, código errado falha, limite de consultas.
- O código não aparece na página da CEG nem nos repasses públicos (entra em `tests_vazamento`).

---

## 2. Estabilidade

Servidor: Oracle grátis com 1 GB de RAM. Cada item abaixo vem com medição antes e depois.

**Resultado (2026-12-28):**
- Redis: já estava ligado (o `docker-compose.yml` passa `REDIS_URL`); cache e sessões usam ele.
- Fila separada (django-rq): **não precisou**. O push já sai numa fila dentro do site (`apps/avisos/push.py`), o código
  por e-mail sai na hora de propósito (a pessoa precisa saber se chegou) e os envios de WhatsApp que travavam telas
  sumiram com o bot desligado. Um worker a mais gastaria RAM que a VM não tem.
- Bot de WhatsApp: desligado (`WHATSAPP_PROVIDER=off`, perfil `whatsapp` no compose; dados guardados nos volumes).
- `/health/` confere banco e Redis; falta criar o monitor externo (conta grátis, feita por você).
- Teste de restauração: `scripts/teste_restauracao.sh` (57 tabelas, mesmas linhas da produção).
- Teste de carga: `scripts/carga/README.md`. Nenhuma vaga com dois donos; a espera vem da CPU (100 pessoas com 1/4
  de CPU: metade em 12 s, a última em 20 s). O botão passa a dizer "Na fila, não feche…" depois de 4 s.
- Achados no caminho: o log de cada reserva gravava nome e WhatsApp do joiner (tirado) e uma lista em memória
  crescia sem limite (limitada a 500).
- E-mails de código do dia aparecem em `/plataforma/goms/`, com aviso a partir de 300.

1. **Redis no Django.** O Redis já roda no servidor, mas o site não usa (falta `REDIS_URL`).
   Ligar o cache e as sessões nele (`cached_db`, que continua salvando no banco). Isso tira consultas repetidas de cada página.
2. **Fila para envios** (`django-rq`, com um worker).
   E-mail do código de login, push e avisos em massa saem do clique da pessoa e vão para a fila, com até 3 novas tentativas.
   Se o worker cair, o envio volta a ser feito na hora, então nada se perde.
3. **Desligar o bot de WhatsApp (Evolution).** O login já é por e-mail. Desligar libera RAM para o worker. **Precisa da sua decisão.**
4. **Alertas grátis.**
   - Rota `/saude/`, que confere banco e Redis.
   - Um monitor gratuito avisando por e-mail se o site cair (UptimeRobot ou healthchecks.io).
   - Um aviso se o backup do dia não rodar.
5. **Teste de restauração.** Restaurar o backup mais recente num Postgres temporário, conferir as contagens e apagar tudo. Fazer uma vez agora e repetir todo mês.
6. **Teste de carga do Segundo Zero, na máquina local**, com a mesma configuração de produção: 200 pessoas tentando reservar no mesmo segundo.
   O objetivo é ver o tempo de resposta e confirmar que ninguém leva a mesma vaga duas vezes. Ajustar workers e threads pelo resultado.
7. **Cache de páginas pesadas** (home, vitrine e lista de repasses) por 30 a 60 segundos, limpo quando algo muda.
   **Nunca** nos botões de reserva. Fica para depois do teste de carga, se ele mostrar necessidade.
8. **Limite do Gmail (~500 e-mails por dia).** Contar os envios por dia e avisar quando passar de 300.
   Plano B gratuito, se precisar: Brevo (300 por dia) ou outro provedor com plano grátis.

---

## 3. Visual: base de movimento e tela piloto

Segue a skill `ceg-design`: Pearl Y2K no claro e Y3K Chrome no escuro, sem quique, e quem pede menos movimento vai direto ao estado final.

1. **GSAP em `static/vendor/`** (sem CDN), carregado só nas páginas que usam.
2. **`static/js/motion.js`**, com poucas funções prontas:
   - entrada de lista em cascata;
   - abrir e fechar folhas e modais;
   - destaque de mudança (por exemplo, "Reservado" aparecendo).

   O ritmo muda com o tema: Pearl mais suave, Chrome mais seco. Os botões de reserva do Segundo Zero **nunca** animam nem atrasam.
3. **Tela piloto.** Sugestão: **página da CEG**, a tela mais usada, que acabou de ganhar "Reservado", "Reservado por você" e "Repassada por".
   Alternativa: `/me/`, que vai ganhar o cartão do código.
4. **Entrega do piloto:** capturas em claro e escuro, no celular e no computador. Só segue para a etapa 4 depois da sua aprovação.

## 4. Visual: levar para o resto

Uma tela por branch, na ordem de uso: `/me/`, repasses, vitrine, home e painel do GOM.
Os arquivos grandes listados em `docs/TEMPLATES.md` são quebrados em partials quando forem tocados.

---

## Decisões que estão com você

1. OK para subir a etapa 0 para o `main`.
2. Desligar o bot de WhatsApp (Evolution)?
3. Tela piloto: página da CEG ou `/me/`?
4. Contas antigas sem nick: obrigar a escolher na próxima entrada (sugestão) ou só pedir quando forem repassar?

E um lembrete: o convite de dono da Val expirou. Gere um novo em `/plataforma/goms/` → ValCegs → "Convite de dono".
