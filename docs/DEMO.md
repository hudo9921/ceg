# Demonstração ao vivo — Fake Gom

> O site inteiro rodando no seu computador, com dados inventados (GOM, joiners, photocards).
> Não toca no banco de desenvolvimento nem na produção.

---

## Começar em 3 passos

1. No terminal, na pasta do projeto:
   ```powershell
   .\scripts\demo.ps1 -Reset
   ```
   Deixe o terminal aberto. Fechar ou apertar Ctrl+C desliga o site.
2. No navegador, abra **http://127.0.0.1:8000/demo/**
3. Escolha: **Tocar tudo** (o site se mostra sozinho) ou entre numa conta e apresente na mão.

---

## Antes de apresentar

- [ ] Rodou `.\scripts\demo.ps1 -Reset` (dados novinhos)
- [ ] Navegador em tela cheia (**F11**)
- [ ] Para mostrar GOM e joiner ao mesmo tempo: **dois navegadores** (ex.: Edge = GOM, Chrome = joiner)
- [ ] Celular da plateia? Use `.\scripts\demo.ps1 -Reset -Rede` e passe o endereço que aparece no terminal

---

## Quem é quem

| Conta | Quem é | Para que serve |
| :--- | :--- | :--- |
| **Dona** (`fake.gom`) | Dona da Fake Gom | Todo o painel do GOM |
| **Ajudante** (`ajudante`) | Só cuida da logística | Mostrar que o menu muda com as permissões |
| **Marina Costa** | Joiner antiga | Tem item em todas as etapas: pagar, caixa, envio, conversa |
| **Lucas Andrade** | Joiner estreante | Vê as regras do GOM no primeiro pedido |

Troque de conta em `/demo/`, sem senha. Se pedir senha: `demo1234`.

---

## Jeito 1 — Automático (~6 min)

Em `/demo/`, escolha o ritmo e clique em **Tocar tudo**, ou num capítulo só.
O site troca de conta, abre as telas, destaca o que importa e clica nos botões, com legenda.

| Tecla | Faz |
| :--- | :--- |
| **Espaço** | Pausa / continua |
| **→** | Pula para o próximo passo |
| **Parar** (na legenda) | Encerra |

**Capítulos:** 1. O joiner chega · 2. Segundo zero · 3. Joiner paga · 4. GOM confirma ·
5. Painel do GOM · 6. Caixas e envios · 7. Mensagens e repasses · 8. Equipe e personalização

> Os capítulos **3, 4, 7 e 8** gastam os dados (pagam, aprovam, mudam a cor).
> Para tocar tudo de novo, rode `-Reset` antes. Os outros podem ser repetidos à vontade.

---

## Jeito 2 — Na mão (~25 min)

Notebook com o **GOM**, celular (espelhado) ou outro navegador com o **joiner**.
Em `/demo/`, clique em **Reiniciar contagem** para a CEG do SHINee abrir em 1 a 5 minutos.

### 1. O joiner chega · *visitante, celular*
- Home: a CEG do SHINee com "Abrindo em breve" e contagem
- Vitrine (pronta entrega) e a página pública do GOM

### 2. Segundo zero · *Lucas, celular*
- Na CEG do SHINee, toque em dois cards para montar a lista
- Quando zerar: **Pegar meus 2** → aparecem as regras → aceita → **Tudo garantido!**
- Quer repetir? `/demo/` → Reiniciar contagem

### 3. Pagar · *Marina, celular*
- **Pagar** → marca o Baekhyun → **Gerar Pix** (QR com o valor exato) → **Já paguei**

### 4. GOM confirma · *Dona, notebook*
- Início mostra "Pix para confirmar" → **Pagamentos** → Marina no topo → **Recebi**
- No celular da Marina, o item fica pago e chega o aviso

### 5. Painel do GOM
- Início: tarefas, números do mês, "Agora há pouco"
- **Ctrl+K** → digite "Marina" → abre a ficha dela ao lado
- CEGs: sets incompletos e **Gerar Texto** (post pronto para as redes)

### 6. Criar CEG
- **Criar** → busca o grupo no catálogo → itens e sets (estúdio de recorte, se quiser)

### 7. Caixas
- **#12** a caminho (rastreio, frete por item)
- **#11** liberada (taxa cobrada) → **Conferir chegada**: faltou um G-Dragon

### 8. Envios
- Pacotes por etapa, rastreio, exportar planilha
- Como Marina: aba Envios mostra o pacote e a conversa

### 9. Mensagens e repasse
- Responder com **resposta pronta**
- **Repasses** → aprovar o repasse do Baekhyun

### 10. Equipe e segurança
- **Equipe**: permissões por pessoa
- Entre como **Ajudante** em `/demo/`: o menu fica menor
- **Auditoria**: tudo registrado

### 11. Personalizar
- **Configurações**: regras, padrões de CEG, formas de envio
- **Cor da marca** → salvar → o painel muda de cor

---

## O que tem na demo

| CEG | Situação | Bom para mostrar |
| :--- | :--- | :--- |
| SHINee HARD | Abre em breve | Contagem, segundo zero, regras |
| Baekhyun Essence of Reverie | Aberta, ~70% vendida | Página da CEG, pagar, repasse |
| BIGBANG MADE | Cheia | Pagamentos esperando "Recebi" |
| SHINee Poet \| Artist | Caixa #12 a caminho | Rastreio, frete |
| BIGBANG10 | Caixa #11 chegou | Taxa, conferência da chegada |
| Baekhyun Hello, World | Caixa #10 entregue | Envios, avaliações |
| SHINee Atmos | Enquete | Votos de interesse |

Mais: 6 itens na Vitrine, 5 conversas, 24 joiners e 3 meses de vendas nos relatórios.

---

## Se algo der errado

| Problema | Solução |
| :--- | :--- |
| Entrei na conta errada | `/demo/` → clique na conta certa |
| A contagem do SHINee já passou | `/demo/` → **Reiniciar contagem** |
| Quero tudo do começo | Ctrl+C no terminal → `.\scripts\demo.ps1 -Reset` |
| O tour parou com aviso | **Continuar** pula aquele passo |
| `No module named ...` ao rodar o script | Tem um `(.venv)` antigo ligado: rode `deactivate` e tente de novo |
| "Execução de scripts desabilitada" | Uma vez só: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| Fotos de grupo não carregam | Sem internet; os photocards desenhados continuam aparecendo |

---

<details>
<summary><strong>Para desenvolvedores</strong> (segurança e código)</summary>

**Travas de segurança**
- `DEMO_MODE` só liga com `DEBUG=True` **e** `DATABASE_URL` terminando em `demo.sqlite3`; em produção o site nem sobe.
- A rota `/demo/` só existe no modo demo, e cada view confere de novo. `seed_demo` recusa qualquer outro banco.
- O catálogo (grupos e eras) é copiado do `db.sqlite3`; precisa ter SHINee, BIGBANG e Byun Baek-hyun.
- Telefones dos joiners: 55 11 90000-0xxx. Photocards desenhados pelo site, com "DEMO" no card.

**Onde fica cada coisa**
- Dados e cenário: `apps/core/demo/` (construir, cenário, vida, imagens, views) e `apps/core/management/commands/seed_demo.py`
- Tela: `templates/core/demo.html`. Testes: `apps/core/tests_demo.py`
- Modo apresentação: `static/js/demo_tour.js` (motor), `static/js/demo_tour_roteiro.js` (falas e passos),
  `static/css/demo_tour.css`. Só carregam com `DEMO_MODE`.

**Mudar o tour automático**
- Edite `static/js/demo_tour_roteiro.js`. Cada passo é uma linha: `ir`, `conta`, `reiniciar`, `diz`/`em`, `clica`,
  `marca`, `digita`, `espera`, `faz`. Se o HTML de uma tela mudar, ajuste o seletor ali.
- O ponto do tour fica na aba (`sessionStorage`): trocar de página não perde o lugar; fechar a aba encerra.
- `Reiniciar contagem` aceita `segundos` (usado pelo tour) e devolve o Lucas a estreante.

</details>
