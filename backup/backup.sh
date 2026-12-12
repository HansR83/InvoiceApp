#!/bin/sh
# Nightly pg_dump into /backups. Keeps BACKUP_RETENTION_DAYS days of dumps.
set -eu
: "${BACKUP_HOUR:=2}"
: "${BACKUP_RETENTION_DAYS:=30}"

run_backup() {
  ts=$(date +%Y%m%d-%H%M%S)
  file="/backups/invoiceapp-$ts.dump"
  echo "$(date) starting backup to $file"
  pg_dump -Fc -h db -U "$POSTGRES_USER" -d "$POSTGRES_DB" -f "$file.partial"
  mv "$file.partial" "$file"
  find /backups -name 'invoiceapp-*.dump' -mtime +"$BACKUP_RETENTION_DAYS" -delete
  echo "$(date) backup finished"
}

if [ "${1:-}" = "now" ]; then run_backup; exit 0; fi

while true; do
  now=$(date +%s)
  target=$(date -d "$(date +%Y-%m-%d) ${BACKUP_HOUR}:00:00" +%s 2>/dev/null || date -D "%Y-%m-%d %H:%M:%S" -d "$(date +%Y-%m-%d) ${BACKUP_HOUR}:00:00" +%s)
  [ "$target" -le "$now" ] && target=$((target + 86400))
  sleep $((target - now))
  run_backup || echo "$(date) backup FAILED"
done
