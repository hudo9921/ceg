# Teste de carga do Segundo Zero (local)

Roda **na sua máquina**, nunca no servidor, com a mesma imagem, o Postgres 16 e o Gunicorn (2 workers × 4 threads)
da produção. Nada aqui usa dado real: a CEG e os joiners são criados na hora num banco em memória.

```bash
cd scripts/carga
CARGA_CPUS=0.25 docker compose -p carga up -d --build      # 0.25 CPU lembra a VM grátis; 1.0 = uma CPU inteira
docker compose -p carga exec -T -e JOINERS=100 web sh -c 'python manage.py shell < /carga/preparar.py'
docker compose -p carga cp web:/tmp/carga.json ./carga.json
python disparar.py carga.json                              # todos pedem vagas no mesmo instante
docker compose -p carga exec -T web sh -c 'python manage.py shell < /carga/conferir.py'   # vaga com dois donos?
docker compose -p carga down; rm carga.json
```

`perfil.py` mostra onde vai o tempo de um pedido (copie com `docker compose cp perfil.py web:/tmp/` e rode no shell).

## Resultado em 2026-12-28

| CPU | Joiners ao mesmo tempo | Vagas disputadas | Erros | Metade respondida em | Último | Vaga com dois donos |
|---|---|---|---|---|---|---|
| 1.0 | 200 | 30 | 0 | 5,7 s | 10,2 s | 0 |
| 0.25 | 100 | 30 | 0 | 12,0 s | 19,8 s | 0 |

Um pedido sozinho leva ~40 ms (21 consultas; metade é auditoria). A espera vem da fila de CPU, não de trava no banco:
o que limita é a CPU do servidor.
