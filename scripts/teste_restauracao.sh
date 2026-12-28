#!/usr/bin/env bash
# Teste de restauração do backup (rodar no servidor, uma vez por mês):
#   bash scripts/teste_restauracao.sh [arquivo.sql.gz.enc]
#
# Restaura o backup mais recente do banco (ou o arquivo informado) num Postgres temporário, sem porta aberta
# e sem gravar nada descriptografado em disco (tudo passa por pipe). Compara as linhas de cada tabela com o
# banco de produção e apaga o Postgres temporário no fim, mesmo se der erro.
# A senha dos backups (BACKUP_PASSPHRASE) vem do ambiente ou do .env do projeto e nunca é mostrada.
set -euo pipefail

BACKUP_DIR="${BACKUP_DIR:-/home/ubuntu/ceg-backups}"
PROJETO="${PROJETO:-$(cd "$(dirname "$0")/.." && pwd)}"
TEMP="valcegs-restore-teste"

if [ -z "${BACKUP_PASSPHRASE:-}" ] && [ -f "$PROJETO/.env" ]; then
    BACKUP_PASSPHRASE="$(grep -E '^BACKUP_PASSPHRASE=' "$PROJETO/.env" | head -1 | cut -d= -f2- | sed -e 's/^"//' -e 's/"$//')"
fi
[ -n "${BACKUP_PASSPHRASE:-}" ] || { echo "❌ BACKUP_PASSPHRASE não encontrada"; exit 1; }
export BACKUP_PASSPHRASE

ARQUIVO="${1:-$(ls -t "$BACKUP_DIR"/valcegs_db_*.sql.gz.enc 2>/dev/null | head -1)}"
[ -f "$ARQUIVO" ] || { echo "❌ Nenhum backup encontrado em $BACKUP_DIR"; exit 1; }
echo "📦 Backup: $(basename "$ARQUIVO") ($(du -h "$ARQUIVO" | cut -f1))"

limpar() { docker rm -f "$TEMP" >/dev/null 2>&1 || true; }
trap limpar EXIT
limpar

docker run -d --name "$TEMP" --tmpfs /var/lib/postgresql/data -e POSTGRES_PASSWORD=teste \
    -e POSTGRES_USER=valcegs -e POSTGRES_DB=valcegs_db postgres:16-alpine >/dev/null
for _ in $(seq 1 30); do
    docker exec "$TEMP" pg_isready -U valcegs -d valcegs_db >/dev/null 2>&1 && break
    sleep 1
done
sleep 2  # o entrypoint reinicia o Postgres uma vez depois do initdb

echo "♻️  Restaurando..."
openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -pass env:BACKUP_PASSPHRASE -in "$ARQUIVO" \
    | gunzip | docker exec -i "$TEMP" psql -q -v ON_ERROR_STOP=1 -U valcegs -d valcegs_db >/dev/null

contar() {  # contagem de linhas por tabela do banco no container $1
    docker exec "$1" psql -U valcegs -d valcegs_db -At -c "
        select table_name from information_schema.tables
        where table_schema='public' and table_type='BASE TABLE' order by 1" |
    while read -r t; do
        echo "$t $(docker exec "$1" psql -U valcegs -d valcegs_db -At -c "select count(*) from \"$t\"")"
    done
}

RESTAURADO="$(contar "$TEMP")"
PRODUCAO="$(contar valcegs-db)"
TABELAS=$(echo "$RESTAURADO" | wc -l)
echo "✅ Restaurado: $TABELAS tabelas"

DIFERENCAS="$(diff <(echo "$PRODUCAO") <(echo "$RESTAURADO") || true)"
if [ -z "$DIFERENCAS" ]; then
    echo "✅ Todas as tabelas com as mesmas linhas da produção"
else
    echo "ℹ️  Diferenças (produção < > backup). Normal para o que mudou desde a hora do backup:"
    echo "$DIFERENCAS" | grep '^[<>]' | head -40
fi
FALTANDO="$(comm -23 <(echo "$PRODUCAO" | cut -d' ' -f1) <(echo "$RESTAURADO" | cut -d' ' -f1))"
if [ -n "$FALTANDO" ]; then
    echo "❌ Tabelas que não voltaram do backup:"; echo "$FALTANDO"; exit 1
fi
echo "🧹 Postgres temporário apagado."
