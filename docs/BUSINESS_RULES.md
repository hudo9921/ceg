# BUSINESS_RULES.md — Regras de Negócio Críticas do Domínio

> Documento oficial de regras de negócio, cálculos financeiros, logística e fluxos de concorrência.
> **Manutenção Obrigatória:** Qualquer alteração em models, cascades ou regras de cobrança deve ser refletida aqui.

---

## 💳 1. Chaves Pix & Hierarquia de Resolução

O sistema suporta três tipos de cobrança financeira por item:
1. **Preço do Item:** Valor do produto na loja internacional (ex: R$ 50,00).
2. **Frete Internacional:** Custo do rateio de frete da Coreia/Japão até o Brasil (ex: R$ 20,00).
3. **Taxa Aduaneira (Receita Federal):** Imposto de importação quando a remessa chega ao Brasil (ex: R$ 15,00).

### 1.1. Hierarquia de Resolução de Chaves Pix:
Cada GOM define em **Configurações → Pix** (`/gom/configuracoes/pix/`) uma chave padrão por tipo de cobrança: itens, frete internacional, taxa aduaneira e frete nacional (`Gom.pix_for(tipo)`). A resolução acontece na hora; a CEG não guarda cópia, então mudar o padrão do GOM vale para todas as CEGs sem chave própria.
- **Itens:** `ceg.pix_key` → padrão do GOM (itens). *(`ceg.get_pix_key_item()`)*
- **Frete Internacional:**
  1. `caixa.pix_key_frete`
  2. `ceg.pix_key_frete`
  3. padrão do GOM para frete
  4. `ceg.pix_key`
  5. padrão do GOM (itens)

  *(`ceg.get_pix_key_frete()` / `caixa.get_pix_key_frete()`)*
- **Taxa Aduaneira:** a mesma cascata, com os campos de taxa. *(`get_pix_key_taxa()`)*
- **Frete Nacional (pacote):** padrão do GOM para frete nacional → padrão do GOM (itens). *(`pacote.pix_key_frete_nacional`)* Aparece no card do pacote na Minha Caixinha enquanto o frete não está pago.
- Tipo sem chave no GOM usa a chave de itens do GOM. Instruções seguem a mesma cascata.

### 1.1.1. Multi-GOM: a chave é sempre do GOM credor
- Item sem chave própria (Mercari, caixa sem chave, prazos) usa a chave padrão **do GOM dono do item**: `Gom.default_pix_key` ou, na falta, a primeira CEG daquele GOM (`apps/participants/gom_panel.py`).
- **Nunca** mostrar a chave de um GOM para dívida de outro. Agrupamentos com itens de vários GOMs (ex.: "sem caixa") não exibem chave única.

### 1.2. Renderização na UI do Participante (`/me/`):
- **Chaves Idênticas (`has_distinct_pix_keys = False`):** A UI renderiza uma caixa Pix consolidada única e limpa com o totalizador somado.
- **Chaves Distintas (`has_distinct_pix_keys = True`):** A UI exibe botões e blocos separados para cada categoria que possua pendência (`📦 Pix Itens`, `✈️ Pix Frete`, `🏛️ Pix Taxa`), permitindo copiar a chave correta com 1 clique e prevenindo depósitos na conta errada.

---

## 📦 2. Caixas & Propagação em Cascata

Uma `Caixa` agrupa várias `CEG`s e vários `ItemIndividual` (Mercari Japão):
0.1. **Conferência de chegada** (`ConferenciaChegada`, `apps/cegs/conferencia.py`, `/caixas/<slug>/conferencia/`, permissão `caixas.editar`): por item da CEG, quantas unidades chegaram (esperado = slots não cancelados de sets ativos); por pedido individual, chegou ou não. O que faltou lista quem tem o item ("quem pode ter sido afetado"). Só registra: não muda slot, não cobra e não avisa ninguém.
0. **Aviso de caixa fechada:** vincular CEG ou item a uma caixa fora de `EM_CONSOLIDACAO` (Embalada em diante) continua permitido, mas avisa a GOM: no modal de vincular da caixa, na mensagem depois de salvar (`_avisar_caixa_fechada`) e ao escolher a caixa em qualquer `<select name="caixa_id">` (opções com `data-caixa-fechada`, script `components/_aviso_caixa_fechada.html`). Nada é bloqueado.
1. **Status de Rastreio:**
   - Ao alterar o status da Caixa (`EM_CONSOLIDACAO` ➔ `PRONTA_ENVIO` ➔ `ENVIADA` ➔ `NO_BRASIL` ➔ `TRIBUTADA` ➔ `LIBERADA` ➔ `ENTREGUE` ➔ `FINALIZADA`), a mudança propaga automaticamente em cascata para `ceg.shipping_status` de todas as CEGs vinculadas e `item_individual.status` de todos os itens Mercari.
2. **Prazos de Frete e Taxa:**
   - Alterar `prazo_frete` ou `prazo_taxa` na Caixa propaga em cascata para `ceg.prazo_pagamento_frete_inter`, `ceg.prazo_pagamento_taxa_aduaneira` e slots vinculados via `Caixa.propagar_taxas_e_prazos_em_cascata()`.
3. **Notificações Automáticas:**
   - Participantes com itens na remessa recebem automaticamente uma `ParticipantNotification` em seu painel contextual.
4. **Caixinha aberta para pedidos (`apps/cegs/caixinhas.py`):**
   - A caixa aparece em `/caixinhas/` e na página do GOM enquanto está `EM_CONSOLIDACAO`, `aceita_pedidos` está marcado
     (padrão ligado; a GOM desmarca no formulário), `pedidos_ate` (opcional) não passou e o GOM está ativo.
   - `pedidos_ate` só tira a caixa da lista; o status e os itens da caixa não mudam sozinhos.
   - `como_participar` é texto público (o que dá para pedir e como). O pedido em si continua sendo um `ItemIndividual`
     lançado pela equipe.
   - Atenção ao nome: "caixinha aberta" é a caixa internacional; a "Minha caixinha" do joiner (seção 5) é o que já
     chegou no Brasil esperando envio nacional.

---

## ⚡ 3. Concorrência no Segundo Zero

Em comebacks concorridos, múltiplos colecionadores disputam o mesmo slot no mesmo segundo:
1. **Lock Atômico:**
   - Reservas de slots utilizam `select_for_update()` com transações atômicas (`transaction.atomic`) para evitar overclaiming / reservas duplicadas.
2. **Alocação de Excedentes & Sets:**
   - Quando múltiplos usuários disputam o mesmo integrante, o primeiro confirmado preenche o slot ativo. Os excedentes são alocados automaticamente em Sets subsequentes abertos da mesma CEG.
3. **Fila de Espera:**
   - Se todos os sets estiverem preenchidos, os interessados restantes são enfileirados na Lista de Espera com timestamp de precisão em milissegundos para desempate auditável.
4. **Itens Avulsos & Alocação FIFO por Quantidade:**
   - Para itens avulsos com estoque múltiplo (álbuns, posters, POBs avulsos), o usuário seleciona a quantidade desejada diretamente no card toploader 2:3.
   - O backend executa `ClaimService.claim_avulso_by_quantity()` protegido por mutex de claim e `ItemSlot.objects.select_for_update(of=('self',))`, ordenando os slots disponíveis por `unit_number, id` de forma crescente.
   - Os slots são atribuídos atomicamente na ordem de chegada (ex: se há 3 unidades e o joiner compra 2, ele obtém as unidades #1 e #2; requisições concorrentes recebem as unidades subsequentes ou erro caso o estoque se esgote no milissegundo).

---

## 🔄 4. Ciclo de Vida do Photocard / Slot (`claim.lifecycle`)

Cada slot claimado passa por 5 estágios visuais no painel do participante:
1. **Estágio 1 (Pagamento):** `PENDING_PAYMENT` — Aguardando quitação do valor do item.
2. **Estágio 2 (Trânsito):** `IN_TRANSIT` — Remessa internacional viajando da Coreia/Japão.
3. **Estágio 3 (Aduana):** `CUSTOMS` — Na Receita Federal aguardando desembaraço e taxa.
4. **Estágio 4 (Caixinha):** `READY_CAIXINHA` — Recebido pela GOM no Brasil; disponível para solicitar envio nacional.
5. **Estágio 5 (Nacional):** `SHIPPED` / `DELIVERED` — Pacote nacional postado com código de rastreamento ou entregue.

---

## 📬 5. Caixinha / Hold de Envios Nacionais

O conceito de **Caixinha** permite ao participante acumular photocards de várias CEGs e compras Mercari ao longo de meses para pagar apenas um frete nacional:
1. **Itens Bloqueados (Hold Forçado):**
   - Itens que possuem pendências financeiras não pagas (valor do item, frete internacional ou taxa aduaneira) não podem ser empacotados nem despachados.
   - Itens cujas remessas ainda estão em trânsito internacional também permanecem em retenção.
2. **Itens Prontos:**
   - Somente itens 100% quitados e já fisicamente recebidos pela GOM (`READY_CAIXINHA`) ficam selecionáveis para gerar um novo `PacoteNacional`.
3. **Despacho & Rastreio:**
   - A GOM gera a etiqueta de envio (Correios, Melhor Envio, Jadlog), despacha o pacote e insere o código de rastreio, notificando o participante via painel e WhatsApp.

---

## ✂️ 6. Estúdio de Recorte de Photocards (Cropper.js & Pillow Fallback)

1. **Proporção Colecionável Oficial:**
   - Proporção padrão: `2:3` (formato oficial de photocard K-pop ~55mm x 85mm), com suporte a `1:1` e `Livre`.
2. **Na Criação (`creations.html`):**
   - Opera em memória salvando Base64 Data URI em `items[i].image_base64`. É persistido no storage via `process_image_upload` ao submeter `create_ceg`.
3. **No Detalhe (`detail.html`):**
   - Opera sobre itens existentes e salva via endpoint AJAX `/ceg/<slug>/item/<id>/crop/` (`CropCEGItemPhotoView`).
4. **Fallback Automático para CORS (Tainted Canvas):**
   - Imagens hospedadas em CDNs externas (S3, Cloudflare R2) podem ter o Canvas bloqueado por políticas CORS do navegador.
   - O sistema detecta o erro e aciona automaticamente o fallback para o backend via Pillow (`apps/cegs/image_utils.py:crop_image_from_coordinates`), realizando o recorte exato por coordenadas no servidor sem interromper a esteira da GOM.

---

## 🖼️ 6.1. Miniaturas de Imagens (`apps/core/thumbnails.py`)
- Toda imagem salva no nosso storage (upload, colar, recorte, `foto_arquivo`) ganha uma miniatura WebP de até 640 px em `thumbs/640/<caminho original>.webp`.
- O caminho é derivado da URL original, então o template não consulta banco nem storage (`{{ url|thumb }}`); se a miniatura faltar, `data-full` + o listener de `base.html` voltam para a original.
- Imagens antigas: `python manage.py generate_thumbnails` (idempotente; roda após cada deploy e diariamente às 04:15). `--force` recria todas.
- URLs externas (Mercari, redes sociais) não são baixadas nem reduzidas.

## 🔐 7. Identidade do Joiner & Login por OTP

> **Desde 2026-12-20 o login é por código no e-mail** (`apps/auth_otp/email_login.py`). O e-mail
> (`Participant.email`, único) é a identidade; o telefone é só contato e pode repetir. Limites: 3 códigos por e-mail a
> cada 15 min, 10 por dia, 20 por IP por hora, 5 tentativas por código e 10 erros por dia travam o e-mail. O código só
> aparece na tela com `DEBUG=True` e sem `EMAIL_HOST`. Contas sem e-mail são deslogadas e contas sem nome/telefone vão
> para `/me/cadastro/`. **A equipe nunca cria conta de joiner:** reservas, votos, compras avulsas e o alocador recebem
> um `participant` já existente, escolhido por id (`participant_id`) ou pelo telefone exato
> (`apps/participants/contas.py`). As regras abaixo sobre WhatsApp ficaram como histórico.

1. **Fonte única de identidade:**
   - O `participant_id` da sessão só é gravado por `apps/participants/session_auth.py:login_participant()`, chamado após verificar o OTP. A chave da sessão é rotacionada (`cycle_key`) nesse momento.
   - Claims (`ClaimSlotView`, `BulkClaimView`) e votos de enquete (`CEGVoteView`) de joiners usam **sempre** o WhatsApp da sessão. O campo `whatsapp` do request é ignorado; só o staff pode reservar ou votar em nome de outro número.
   - Votar em enquete exige login por OTP (resposta `401` + `requires_auth` para anônimos).
2. **OTP:**
   - Código gerado com `secrets`. Um novo código invalida os anteriores ainda ativos.
   - Limites de envio: 3 por telefone a cada 15 min, 10 por telefone a cada 24h, 20 por IP por hora.
   - Bloqueio: 10 tentativas incorretas somadas em 24h travam o envio e a verificação daquele telefone.
   - O código **nunca** aparece em respostas HTTP, exceto com `DEBUG=True` + `WHATSAPP_PROVIDER=console` (desenvolvimento local).
3. **Redirecionamento pós-login:** o `next` passa por `safe_next_url()`, que aceita apenas URLs do próprio site.

---

## 🔑 7.1. Verificação em Duas Etapas do Backoffice (2FA)
- **Quem precisa:** quem `apps.core.two_factor.requires_two_factor(user)` disser — hoje todo `is_staff`/`is_superuser`. Quando houver vários GOMs (GOM principal + admins de GOM), os novos papéis entram **nessa função**; nenhuma view decide isso sozinha.
- **Fluxo:** senha em `/admin/login/` → primeiro acesso cadastra o aplicativo autenticador (QR code) e recebe 10 códigos de recuperação → nos próximos logins, código de 6 dígitos (ou de recuperação).
- **Bloqueio:** `StaffTwoFactorMiddleware` redireciona qualquer rota para o 2FA até a sessão ser verificada (AJAX recebe 403 com `requires_2fa`). Sessão de staff dura 12h.
- **Perda do celular:** `docker exec -it valcegs-web python manage.py reset_2fa <usuario>` (ou excluir o dispositivo TOTP no admin). Gerenciar códigos: `/admin/seguranca/2fa/`.
- **Testes:** o runner do projeto (`apps.core.test_runner`) desliga o 2FA por padrão; testes de 2FA usam `@override_settings(STAFF_2FA_REQUIRED=True)`.

## Reserva leve e aviso da abertura

- Uma reserva de 1 vaga faz cerca de 13 consultas (antes 21); cada vaga a mais, cerca de 9. A conta da sessão é buscada
  uma vez por pedido (`get_session_participant` guarda no request), as vagas do pedido vêm numa consulta só e o
  `ClaimService` não recarrega a vaga depois do UPDATE.
- **1 auditoria e 1 aviso por reserva:** o `Claim` criado pela reserva vem marcado (`_auditada_pela_reserva`) e o sinal
  de rede de segurança não grava de novo; a auditoria vem da tentativa vencedora (`ClaimAttemptLog`). Claims criados
  por outros caminhos continuam auditados pelo sinal.
- **Aviso da abertura:** nos 10 minutos depois de `opens_at`, as reservas viram um aviso só para o GOM ("87 vagas
  reservadas nos primeiros 10 minutos"), que vai somando (contagem no cache, `AuditService._resumo_da_abertura`).
  Depois, um aviso por reserva ("Nova reserva: PC X"), sem o nome do joiner. Toda reserva continua na Auditoria.
- Testes: `apps.cegs.tests_reserva_leve`.

## 🛡️ 8. Proteção de Dados Pessoais (LGPD)

1. **Criptografia em repouso:** campos `EncryptedTextField` (hoje: `PacoteNacional.endereco_destinatario` e `cep_destinatario`) são gravados como `enc:v1:<token Fernet>`. Não é possível filtrar/buscar pelo conteúdo desses campos. A chave fica em `FIELD_ENCRYPTION_KEY` (separada da `SECRET_KEY`); perder a chave = perder os endereços.
2. **Auditoria só com o id:** tentativas de reserva, fila de espera e `AuditLog` guardam o id da conta (rótulos com "joiner #id"), nunca cópia de nome, telefone ou @; as telas da equipe leem esses dados da conta (`quem_nome`, `quem_telefone`). O log do servidor do Segundo Zero também registra só "joiner #id".
3. **Acesso a endereço:** toda tela de staff que mostra endereço registra `AuditLog` do tipo `PII_ACCESS` (`log_pii_access`). Exportações (`DATA_EXPORT`), pedidos de exclusão (`DATA_DELETION_REQUEST`) e anonimizações (`DATA_ANONYMIZED`) também são registrados.
4. **Retenção:** `python manage.py purge_personal_data` apaga endereço/CEP/observações de pacotes entregues há mais de `PII_RETENTION_DAYS` (180) e OTPs com mais de `OTP_RETENTION_DAYS` (30).
5. **Direitos do titular:** no `/me/` (Perfil → Privacidade) o joiner baixa seus dados em JSON e pede a exclusão (digitando `EXCLUIR`). A GOM recebe uma notificação e usa a ação **Anonimizar (LGPD)** no admin de Participantes.
7. **Idade e Termos:** o cadastro pede só o ano de nascimento (`apps/core/legal.py`). A conta exige 13 anos no
   ano corrente (conta pelo pior caso, `ano_atual - ano - 1`); de 13 a 17 a pessoa declara ter autorização do
   responsável (`autorizacao_responsavel`). O aceite dos Termos e da Política grava a versão (`legal.VERSAO`) e a hora;
   versão nova = `cadastro_completo()` falso até aceitar de novo. A equipe das GOMs aceita pelo `AceiteTermosEquipe`.
6. **Anonimização (`apps.core.privacy.anonymize_participant`):** recusada enquanto houver reservas não entregues, compras avulsas em andamento ou pacotes não entregues. Apaga nome, apelido, @, notas, WhatsApp (vira `removido-<id>`), endereços, notificações e OTPs; mantém claims e valores sem identificação. Se o mesmo número fizer login depois, nasce uma conta nova e vazia.

## Regras do GOM (aceite do estreante)

- Cada GOM escreve as suas regras em **Configurações → Regras** (`Gom.regras`, permissão `gom.regras`).
- Só o **estreante** precisa aceitar: quem nunca teve claim numa CEG daquele GOM e não tem `AceiteRegras`.
  Joiners que já participaram (inclusive os antigos do ValCegs) nunca são barrados, nem quando as regras mudam.
- O aceite pode ser feito antes da abertura (faixa na CEG) ou no próprio claim: `bulk_claim` e `claim_slot`
  respondem **409 `needs_rules`**; a folha de regras abre, e "Aceitar e pegar" refaz o claim sozinho.
  A checagem roda antes do `select_for_update` (`apps/goms/rules.py`). Staff reservando por alguém não passa por ela.
- O aceite guarda o SHA-256 do texto e gera um registro na auditoria do GOM.

## Padrões de CEG do GOM

- Em **Configurações → Padrões de CEG** (`ceg.padroes`): prazo do item em dias, horário de abertura sugerido,
  modelo de descrição e "vincular à caixa aberta mais recente" (caixa em consolidação).
- Só pré-preenchem Criar → Nova CEG: abertura = amanhã no horário sugerido; descrição = modelo; caixa selecionada.
- No salvamento (`CreateCEGView`): `{grupo}` e `{era}` viram os nomes; prazo do item vazio + encerramento
  informado = encerramento + N dias. Prazo informado à mão sempre vale. CEGs já criadas não mudam.

## Formas de envio e prazo da caixinha

- O GOM cadastra as formas em **Configurações → Envio** (`MetodoEnvio`: nome, descrição, pede endereço, ativa).
  Sem preço: o site não calcula o frete nacional (não há integração com Correios/Melhor Envio).
- **Informar frete** (Envios, pacote em "Pedidos"): o GOM calcula fora do site e digita só o valor
  (`PacoteNacional.informar_frete`). A cobrança aparece no Pagar do joiner (Pix de valor exato), o pacote vai para
  "Em preparação" e o joiner recebe aviso (push leva ao Pagar). Valor 0 = sem frete (já conta como pago).
  Correções depois disso: "Editar pacote". Valores aceitam "6,50" e "6.50".
- **Montar pacote** (`/envios/montar/`, sem pedido do joiner, ex.: entrega em mãos): página com quem tem itens prontos
  (`apps/cegs/empacotar.py`, as mesmas regras de `check_packaging_eligibility` numa consulta só: sem pacote, item pago
  e, se veio numa caixa, caixa entregue/finalizada com frete inter e taxa quitados). O nome abre a Consulta 360° com
  os prontos selecionados; o pacote nasce "Em preparação". Nada é empacotado sem o GOM confirmar.
- Ao pedir o envio, o joiner escolhe uma forma por GOM (obrigatório se o GOM tem formas ativas; forma de outro GOM
  é recusada). O pacote guarda a forma e uma cópia do nome. Forma sem endereço (retirada) esconde o formulário.
- `Gom.caixinha_prazo_dias`: a caixinha mostra "Chegou em dd/mm · peça o envio até dd/mm" (chegada mais antiga =
  `Caixa.data_recebimento`). Só aviso; nada é cobrado sozinho.

## Cobranças Pix (pagar pelo site)

- O GOM liga em **Configurações → Pix** com nome de quem recebe e cidade (o BR Code exige). As chaves padrão passam a
  ser validadas (CPF/CNPJ com dígito, e-mail, celular, aleatória).
- O joiner marca em **Pagar** o que quer pagar → `Cobranca` por chave Pix (um QR só paga uma chave), com referência
  `VC-XXXXX` no txid e o valor exato. Linhas numa cobrança aberta ficam "Pagamento em análise".
- **Já paguei** (comprovante opcional, guardado no banco, apagado 90 dias depois) → fila **Pagamentos** do GOM
  (`pag.confirmar`). **Recebi** marca as linhas como pagas pelos mesmos métodos dos chips (auditoria e status do claim)
  e avisa o joiner; **Não recebi** devolve com recado. Pix gerado e não avisado em 7 dias é cancelado.
- Joiner fora do site: **Cobrar no WhatsApp** (Consulta 360° ou fila) gera o Pix em nome dele e abre o WhatsApp do
  próprio GOM (`wa.me`) com o copia e cola; a confirmação é a mesma (Recebi).

## Endereços (sem Google Forms)

- O joiner cadastra endereços em **Envios → Seus endereços** (`participants.Endereco`, todos os campos com
  `EncryptedTextField`); o CEP preenche rua, bairro, cidade e UF pelo ViaCEP, consultado pelo servidor.
- Pedir envio exige escolher um endereço, a menos que todas as formas escolhidas sejam retirada. O pacote guarda uma
  cópia (`endereco_destinatario`, `cep_destinatario`), apagada pelo `purge_personal_data` depois da entrega.
- A equipe vê o endereço só ao tocar em **Ver endereço** no Envios; cada visualização gera `PII_ACCESS` na Auditoria.

## Lucro por CEG

- O GOM informa o que pagou pelos itens da CEG: moeda (R$, won, iene, dólar, yuan), câmbio digitado por ele
  (R$ por 1 unidade) e taxas extras em R$, em um de dois modos (`CEG.custo_modo`, conta em `apps/cegs/custos.py`):
  - **Valor total** (`TOTAL`): `custo_valor` é quanto pagou por tudo.
  - **Por item** (`ITENS`): `CEGItemDefinition.custo_unitario` × unidades vendidas (pedidos não cancelados, a mesma
    base do "vendido"). Item vendido sem custo conta como zero; nenhum item com custo = CEG sem custo.
  - `custo_brl = valor na moeda × câmbio + taxas` (em reais, câmbio = 1). Trocar de modo não apaga o outro.
- Won e iene não têm centavos: "186.000" e "186,000" valem 186 mil. Nas outras moedas, como em reais ("6,50").
- O custo pode ser informado na página da CEG (botão Custo, total ou por item) ou na linha do relatório (só total).
  As duas pedem `analytics.ver`.
- Relatórios → Lucro por CEG: vendido (claims não cancelados) e recebido (pagos) dos itens contra o custo; lucro e margem
  só para CEGs com custo. Frete internacional e taxa ficam de fora (repassados ao joiner pela caixa).
- Filtros do relatório: grupo, data de criação da CEG, situação (em andamento, encerradas, canceladas), com/sem custo,
  busca e ordem; totais, resumo por grupo e CSV usam o mesmo filtro.

## Conversas e reservas da Vitrine

- **Respostas prontas** (`RespostaPronta`, `apps/conversas/respostas.py`): modelos por GOM com `{nome}` (primeiro nome do joiner), `{valor}` (o que ele deve ao GOM: Pagar + Pix abertos) e `{gom}`. No primeiro uso o GOM recebe 4 respostas padrão (`Gom.respostas_iniciadas`); apagar todas deixa a lista vazia. O clique só preenche a caixa de texto: a equipe revisa e envia. Edição em `/mensagens/respostas/` (`mensagens.responder`).
- Conversa entre joiner e GOM por assunto (geral, pacote, CEG, item da Vitrine). Cada rodada de mensagens gera um aviso
  no site para o outro lado; a tela aberta atualiza a cada 8 s. Equipe responde com a permissão `mensagens.responder`.
- **Reservar** na Vitrine guarda uma unidade para o joiner (respeitando `quantidade`) e abre a conversa da reserva.
  O joiner paga pelo Pix em Pagar; o GOM pode **Marcar como pago** (em mãos) ou **Cancelar reserva** a qualquer momento.
  O item vira Reservado quando todas as unidades estão reservadas e Vendido quando todas foram pagas. Nada expira sozinho.
- **Comprar agora** (Vitrine): reserva a unidade e já gera o Pix dela, abrindo a folha do Pix em Pagar (`?pix=<ref>`).
  Se o GOM ainda não tem Pix com QR, fica só a reserva e o pagamento é combinado na conversa.

## Reaproveitar fotos de CEGs anteriores

- Na Nova CEG, ao escolher a era, o site oferece as capas e as fotos dos integrantes já usadas em CEGs **publicadas** dessa era,
  **de qualquer GOM** (decisão de 2026-11-25: são imagens públicas no site). Rascunhos ficam de fora.
- Escolher uma foto grava **o mesmo link** na CEG nova (sem novo upload). Excluir uma CEG não apaga arquivos do storage,
  então o link continua válido.
- "Preencher fotos vazias" usa, para cada item sem foto, a do mesmo integrante (nome sem acento/maiúscula), preferindo a mesma subcategoria.
- Endpoint: `GET /creations/era/<era_id>/fotos/` (`ceg.editar`), em `apps/cegs/catalogo_views.py`.

## Repasse de item (`apps/repasses`)

- O joiner passa uma vaga de CEG para outra pessoa em **Meus itens → Repassar**:
  - **Para uma pessoa:** informa o código **nick#tag** dela (ex.: `bia#4821`, em Minha conta). O site confere o código
    e mostra "Vai para: Bia" antes de enviar. Só essa conta vê e aceita (nunca "quem tiver o telefone": o telefone não
    é verificado). Depois do aceite, o pedido vai para o GOM.
  - **Para qualquer pessoa:** a vaga aparece em `/repasses/` e na página da CEG ("Vagas para repasse"), com o @ (ou
    apelido) de quem repassa para quem entrou no site, para combinarem. Quem pedir já está aceitando; o pedido vai
    para o GOM. Se o GOM recusar, a vaga volta a ficar disponível.
- **Nick#tag** (`apps/participants/nick.py`): nick de 3 a 20 caracteres (letras sem acento, números, `.` e `_`,
  maiúsculas não contam) + 4 números sorteados; o par é único. Escolhido no cadastro; contas antigas escolhem no
  próximo acesso. Trocar o nick mantém a tag se ela continuar livre. A equipe do GOM também acha o joiner pelo código.
- **Só o GOM troca o dono** (painel **Repasses**, `/gom/repasses/`, permissão `pedidos.editar`, com contador no menu).
  Aprovar muda `Claim.participant` e `ItemSlot.claimed_by`, registra no AuditLog (`SLOT_ASSIGNED`) e avisa os dois.
- **O que falta pagar vai junto** (item, frete internacional, taxa). O acerto de dinheiro entre os dois é com eles.
- Bloqueios (`services.checar_vaga`): a vaga precisa ser de quem repassa; não pode estar num pacote nacional; não pode
  ter Pix em aberto com ela (pague ou cancele antes); um repasse ativo por vaga (constraint no banco). Conferido de
  novo na aprovação.
- Quem repassa pode cancelar enquanto não foi aprovado. Notificações para o joiner: `CLAIM_UPDATE`; para o GOM:
  `GOMNotification` tipo `REPASSE`.

## Seguir grupos e integrantes (`apps/participants/seguindo.py`)

- O joiner segue em **/me/seguindo/** (busca de grupo; coração = grupo todo, chips = integrantes) ou no botão
  **Seguir** do cabeçalho da CEG. Seguir um grupo vale para as subunidades dele.
- **Personalização** (só para quem está logado e segue alguém):
  - Home: trilho **Para você** (CEGs abertas e agendadas: com item de integrante seguido primeiro, depois do grupo),
    grupos seguidos primeiro nos trilhos "Abertas agora" e CEGs relevantes primeiro dentro de cada trilho.
  - Loja do GOM (ordem padrão "Recentes" nas três abas): quem o joiner segue primeiro (`anotar_seguindo`).
- **Sem notificação de CEG nova** (decisão do produto: viraria spam). Seguir só muda a ordem e o trilho "Para você".

## Avisos no celular — push (`apps/avisos`, S4)

- O joiner (em `/me/`) e a equipe do GOM (Início e Avisos do painel) ativam no card **Avisos no celular**
  (`components/_push_card.html`). Cada aparelho vira uma `Inscricao` (endpoint + chaves que o navegador gera).
  iPhone: só com o site adicionado à Tela de Início (o card explica). Testar e Desligar no mesmo card. Passo a passo
  para Android, iPhone e computador (e como desbloquear) em `/ajuda/notificacoes/`, com link no card e no rodapé.
- **Joiner:** toda `ParticipantNotification` vai também por push (sinal `post_save`; o `bulk_create` das enquetes chama
  o push à mão). Inclui Pix confirmado/recusado, frete/taxa lançados, set cancelado, envio nacional, repasse e
  respostas do GOM e as mudanças de etapa da caixa (`Caixa.atualizar_status` já avisa cada joiner da caixa).
- **Equipe:** `GOMNotification` dos tipos `PAYMENT`, `PACKAGE_REQUEST`, `REPASSE` e `SYSTEM` (mensagens) vai para
  quem é da equipe daquele GOM. Reserva de vaga e voto em enquete não (seriam centenas no segundo zero).
- **Nunca** há aviso de CEG nova para quem segue grupo/integrante.
- **Escolher o que receber** (no card, quando ligado; `apps/avisos/preferencias.py`, model `Preferencia`): só filtra o
  push, a central do site recebe tudo. Joiner: Pagamentos, Caixas e envios, Mensagens do GOM, Repasses, Lembretes (todos
  ligados por padrão); **importante** (set cancelado, Pix não recebido, exclusão de dados) não desliga. Cada aviso diz a sua
  categoria (`ParticipantNotification.categoria`; vazio = pelo tipo, e o que não tem categoria conta como importante).
  Equipe: Pix avisado (`pag.confirmar`), Pedidos de envio (`envios.pacotes`), Repasses (`pedidos.editar`) e Mensagens
  (`mensagens.responder`, marcadas em `GOMNotification.metadata['categoria']`): cada um só vai para quem tem a
  permissão e não desligou.
- Envio: fila única por processo, depois do commit (não atrasa quem clicou). 404/410 apaga a inscrição; 5 falhas
  seguidas também. Chave VAPID: `VAPID_PRIVATE_KEY` do .env ou derivada do `SECRET_KEY` (`apps/avisos/vapid.py`).
- Service worker em `/sw.js` (só notificações, sem cache offline) e manifesto em `/manifest.webmanifest`
  (ícones em `static/img/app-icon-*.png`, gerados com Pillow).

## Lembretes por push (`apps/avisos/lembretes.py`, 2026-12-28)

- **Abertura (opt-in por CEG):** "Me avisa quando abrir" no cartão "Abre em" grava um `PedidoAvisoAbertura`. O push sai
  1 h e 5 min antes (se a pessoa pediu com menos de 1 h, só o de 5 min). Funciona para CEG agendada e enquete.
- **Prazo de pagamento (ligado para todos):** 5 dias e 1 dia antes do prazo do item, do frete (o da caixa vale sobre o da
  CEG) e da taxa, só para quem ainda tem algo em aberto naquele prazo. Texto: "Pague até dd/mm às HH:MM" com o valor e
  quantos itens. Desliga em Avisos, na categoria **Lembretes** (`apps/avisos/preferencias.py`).
- **Só push** (o e-mail fica para os códigos de login). Cada lembrete é uma `ParticipantNotification` com `url` (o toque abre
  a CEG ou a aba Pagar) e uma chave em `LembreteEnviado`, que impede repetir o mesmo aviso.
- **Quem roda:** uma thread do servidor web (`apps/avisos/agendador.py`, iniciada no `wsgi.py`) a cada 60 s, com trava no
  cache para só um processo trabalhar. `LEMBRETES_DESLIGADOS=1` desliga; `python manage.py enviar_lembretes` roda uma vez.
- Nada é automático em nome do GOM: os lembretes só avisam o joiner, não mudam vaga nem cobrança.

## Avisar joiners: comunicado e "lembrar quem não pagou" (`apps/avisos/comunicados.py`, 2026-12-28)
- Tela `/ceg/<slug>/avisar-joiners/` e `/caixas/<slug>/avisar-joiners/`, permissão `joiners.avisar` (nova; entra nos
  modelos "Ajudante completo", "Só logística" e "Só pagamentos"). Botão "Avisar joiners" na barra da equipe da CEG e no
  topo da caixa. Nada sai sozinho: alguém da equipe escreve ou aperta.
- **Comunicado:** título (80) + texto (500), para todo mundo com vaga reservada na CEG (na caixa: nas CEGs dela e nos
  itens avulsos). Chega como "<GOM>: <título>" na central do /me/ e no celular, categoria "Comunicados do GOM"
  (o joiner pode desligar só o push). 10 min entre comunicados do mesmo alvo.
- **Lembrar quem não pagou:** item, frete internacional ou taxa (na caixa só frete e taxa). Vai só para quem deve,
  com o valor dele e o prazo ("venceu em…"), categoria "lembretes". 1 vez a cada 24 h por alvo e tipo.
- Cada envio fica no modelo `Comunicado` (histórico na própria tela: quem mandou, quando, para quantos).
- Testes: `apps.avisos.tests_comunicados`.

## Duplicar CEG (`apps/cegs/duplicar.py`, 2026-12-28)
- Botão "Duplicar" na barra da equipe da CEG (permissão `ceg.editar`). Cria uma CEG nova em **Rascunho** com a mesma
  era, descrição, banner, chaves Pix, frete, taxa, moeda/modo do custo e todos os itens (fotos, preços, custo por
  unidade, avulsos), com 1 set. Não copia reservas, datas, prazos, caixa, custo total nem enquete.
- Testes: `apps.cegs.tests_duplicar`.

## Nota das entregas na página da GOM (2026-12-28)
- A página pública mostra a média das notas (1 a 5) que os joiners dão ao receber o pacote e quantas entregas foram
  avaliadas, a partir de 3 avaliações (`apps/goms/views.nota_das_entregas`). Só números, nunca o texto nem quem avaliou.
- A GOM pode esconder em Configurações → Perfil → "Mostrar a nota das entregas" (`Gom.pagina_mostrar_nota`, ligado por padrão).
- Testes: `apps.goms.tests_nota`.

## "Você deve" na home (2026-12-28)
- Joiner logado com algo em aberto vê no topo da home o total, quantas cobranças e quantas vencidas, com o botão Pagar
  (aba Pagar do /me/). `apps/participants/charges.resumo_em_aberto` usa as mesmas regras e o mesmo `build_charges`
  da aba Pagar; o teste `apps.participants.tests_resumo_pagar` confere que os dois batem.
- Ideia guardada para depois: feedback da GOM sobre joiners (calote, comportamento). Precisa de desenho próprio
  (privado ou entre GOMs, LGPD, direito de contestar, sem banimento automático).

## GOM de teste (`manage.py gom_teste`, 2026-12-28)
Para a rodada de testes com joiners antes do lançamento, no site oficial:
- `gom_teste criar --dono <usuario> [--abre-em 30]`: GOM "Hudo Teste" (`/gom/hudo-teste/`) com chave Pix inexistente
  (`pix-de-teste@example.com`), 5 CEGs marcadas `[TESTE]` (abre em X min para testar o claim, aberta, enquete,
  encerrada com frete a pagar, encerrada com item na caixinha), 2 formas de envio e 3 itens na Vitrine.
  Os itens levam o nome das integrantes atuais do grupo (`--grupo TWICE`; sem ele, o grupo mais popular do catálogo
  com 4 ou mais integrantes).
- `gom_teste dar <nick#tag> ...`: 3 itens para cada testador (item a pagar, frete a pagar, na caixinha).
- `gom_teste reabrir [--abre-em 10]`: a CEG do claim volta a "abre em X min" com as vagas livres.
- Só mexe na GOM cuja apresentação começa com "GOM DE TESTE.". Para encerrar, `arquivar_gom`: some para os joiners,
  nada é apagado. Testes: `apps.goms.tests_gom_teste`.

## Como funciona e Problemas e sugestões (`apps/ajuda`, 2026-12-28)
- `/como-funciona/` (público, aberto até no cadastro pela metade): passo a passo do joiner, glossário dos termos do
  site e perguntas comuns. Links no rodapé, no menu Mais e na tela de login. **Ao mudar uma regra que o joiner vê
  (pagamento, repasse, caixinha, avisos), confira o texto de `templates/ajuda/partials/_cf_*`.**
- `/ajuda/sugerir/` (joiner ou equipe logada; visitante vai para o login): "Algo deu errado" ou "Sugestão", até 2.000
  letras, 10 por dia por conta. Guarda a página de onde veio (só caminho interno; vira o destino depois de enviar), o
  navegador e a conta. Lido só pelo administrador da plataforma em `/plataforma/sugestoes/` (menu da plataforma), que
  marca Nova / Vendo / Resolvida / Arquivada. A Política de privacidade cita esse dado.
- Testes: `apps.ajuda`.

## Resultado do Segundo Zero (`BulkClaimView`, 2026-12-28)

- A resposta traz, por vaga, `image` (miniatura do item) e, no resumo, `total_garantido` e `pode_pagar`.
- `pode_pagar` só é verdadeiro quando a CEG tem chave Pix do item e o GOM preencheu nome de quem recebe e cidade (o
  mínimo para gerar o Pix com QR). Sem isso a folha não mostra "Pagar agora", e sim que o pagamento aparece em Pagar
  quando o GOM liberar.
- Falha inesperada numa vaga vira "Não conseguimos reservar agora. Toque de novo; se continuar, avise o GOM." e o erro
  vai para o log (`logger.exception`), nunca para a tela.
