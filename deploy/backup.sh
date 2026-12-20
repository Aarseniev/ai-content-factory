#!/usr/bin/env bash
# Daily backup of the content plan and of n8n (workflows, logins, history). Keeps 14 days. Add to cron:
#   15 3 * * * /opt/ai-content-factory/deploy/backup.sh
# The n8n logins in the backup are encrypted: keep N8N_ENCRYPTION_KEY from .env in a second place.
set -euo pipefail
cd "$(dirname "$0")/.."
umask 077
mkdir -p backups
for name in content n8n; do
  file="backups/$name-$(date +%F).sql.gz"
  docker compose exec -T db pg_dump -U postgres --clean --if-exists "$name" | gzip > "$file.tmp"
  mv "$file.tmp" "$file"              # a failed dump never replaces a good one
  echo "Saved $file"
done
find backups -name '*.sql.gz' -mtime +14 -delete
