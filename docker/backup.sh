#!/bin/sh
# Har kuni bazaning zaxira nusxasini oladi va BACKUP_KEEP_DAYS kundan eskilarini o'chiradi.
# Nusxalar: ./backups/termina-YYYY-mm-dd_HHMM.sql.gz
# Tiklash:  gunzip -c backups/<fayl>.sql.gz | docker compose -f docker-compose.prod.yml exec -T db psql -U $POSTGRES_USER -d $POSTGRES_DB
set -e

export PGPASSWORD="$POSTGRES_PASSWORD"
KEEP="${BACKUP_KEEP_DAYS:-7}"

while true; do
    file="/backups/termina-$(date +%Y-%m-%d_%H%M).sql.gz"
    if pg_dump -h "${PGHOST:-db}" -U "$POSTGRES_USER" -d "$POSTGRES_DB" | gzip > "$file.tmp"; then
        mv "$file.tmp" "$file"
        echo "backup: $file saqlandi"
    else
        rm -f "$file.tmp"
        echo "backup: XATO" >&2
    fi
    find /backups -name 'termina-*.sql.gz' -mtime "+$KEEP" -delete
    sleep 86400
done
