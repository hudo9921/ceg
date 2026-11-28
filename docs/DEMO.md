# Demonstração ao vivo — Fake Gom

Site completo rodando no computador, com um banco só da demonstração (`demo.sqlite3`). O `db.sqlite3` de
desenvolvimento e a produção não são tocados. Tudo é inventado: GOM, joiners (telefones 55 11 90000-0xxx),
endereços e photocards (desenhados pelo próprio site, com "DEMO" no card).

## 1. Como subir

```powershell
.\scripts\demo.ps1 -Reset     # apaga a demo, monta do zero (~20 s) e sobe em http://127.0.0.1:8000
.\scripts\demo.ps1            # sobe de novo sem apagar o que foi feito
.\scripts\demo.ps1 -Rede      # também aceita celulares no mesmo Wi-Fi (mostra o endereço)
```

- `/demo/` troca de conta sem senha: dona do GOM, ajudante (só logística), Marina, Lucas e os outros joiners.
  Cada troca sai da conta anterior, então use **um navegador para o GOM e outro (ou o celular) para o joiner**.
- Senha das contas do painel, se precisar: `demo1234` (`fake.gom` e `ajudante`). O 2FA fica desligado no modo demo.
- O catálogo de grupos e eras é copiado do `db.sqlite3` (precisa ter SHINee, BIGBANG e Byun Baek-hyun).
- As fotos de grupo/era vêm do catálogo; com internet ruim, os photocards desenhados continuam aparecendo.

### Travas de segurança
- `DEMO_MODE` só liga com `DEBUG=True` **e** `DATABASE_URL` terminando em `demo.sqlite3`; em produção o site nem sobe.
- A rota `/demo/` só é registrada no modo demo, e cada view confere de novo. `seed_demo` recusa qualquer outro banco.
- Código: `apps/core/demo/` (construir, cenário, vida, imagens, views), `apps/core/management/commands/seed_demo.py`,
  tela `templates/core/demo.html`, testes `apps/core/tests_demo.py`.

## 2. O que a demo tem

| CEG | Etapa | Para mostrar |
| :--- | :--- | :--- |
| SHINee HARD — PC de pré-venda | Agendada (abre 3 min depois do reset) | Lista antes de abrir, contagem, segundo zero, regras do estreante |
| Baekhyun Essence of Reverie | Aberta, ~70% vendida | Página da CEG, vagas, Marina com item para pagar ao vivo, repasse |
| BIGBANG MADE — Weverse POB | Fechada e cheia | Pagamentos: 2 Pix na fila "Recebi" e 1 "não recebido" |
| SHINee Poet \| Artist | Caixa Coreia #12 a caminho | Caixa, rastreio, frete cobrado por item |
| BIGBANG10 — PC set | Caixa Coreia #11 liberada | Taxa cobrada, conferência da chegada (1 G-Dragon faltou) |
| Baekhyun Hello, World | Caixa Coreia #10 entregue | Envios em todas as etapas, avaliação do joiner |
| SHINee Atmos | Enquete | Votos de interesse |

Também: Vitrine com 6 itens (2 reservados, 1 vendido), 5 conversas, respostas prontas, 1 repasse esperando o GOM,
3 meses de vendas no Analytics/lucro e na Auditoria.

**Marina Costa** tem item em todas as etapas (pagar, caixa a caminho, taxa, pacote enviado com conversa).
**Lucas Andrade** é estreante: no primeiro claim aparecem as regras do GOM.

## 3. Roteiro sugerido (~25 min)

Antes de começar: `.\scripts\demo.ps1 -Reset`, GOM entrado no notebook, Marina no celular (espelhado), e em `/demo/`
**Reiniciar contagem** para a CEG do SHINee abrir na hora certa (1 a 5 min).

1. **Joiner chega** (celular, sem login): home com "Abrindo em breve" e contagem, Vitrine, página pública do GOM.
2. **Segundo zero** (celular, Lucas): na CEG do SHINee, toca nos cards para montar a lista; quando zera, "Pegar meus 2"
   → regras do GOM → "Tudo garantido!". Para repetir: `/demo/` → Reiniciar contagem.
3. **Pagar** (celular, Marina): Pagar → marca o Baekhyun → Gerar Pix (QR e copia e cola com o valor exato) → Já paguei.
4. **GOM confere** (notebook): Início mostra "Pix para confirmar"; Pagamentos → Marina no topo → Recebi.
   No celular da Marina o item fica pago e chega o aviso.
5. **Painel do GOM**: Início (tarefas, números do mês, "Agora há pouco" clicável), Ctrl+K buscando "Marina",
   painel lateral do joiner, lista de CEGs (sets incompletos, "Gerar Texto").
6. **Criar CEG**: Criar → busca o grupo no catálogo → itens e sets. Mostra o estúdio de recorte se quiser.
7. **Caixas**: Coreia #12 (a caminho, frete) e #11 (liberada, taxa, Conferir chegada com o G-Dragon que faltou).
8. **Envios**: pacotes por etapa, rastreio, exportar planilha. Marina em Envios vê o pacote e a conversa.
9. **Mensagens e repasse**: responder com resposta pronta; aprovar o repasse do Baekhyun.
10. **Equipe e segurança**: Equipe com permissões (entrar como "ajudante" em `/demo/` e mostrar o menu menor),
    Auditoria, dados pessoais protegidos.
11. **Personalizar**: regras, padrões de CEG, formas de envio, cor da marca (o painel muda de cor).

Se algo der errado no meio: `/demo/` resolve troca de conta e contagem; para voltar tudo ao começo,
pare o site (Ctrl+C) e rode `.\scripts\demo.ps1 -Reset`.
