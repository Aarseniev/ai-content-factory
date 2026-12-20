#!/usr/bin/env bash
# Puts the workflows and logins into n8n: reads .env and config/settings.json. Run it again after every change there.
# It replaces the workflows with the files from n8n/, so changes made in the n8n editor must be exported to n8n/ first.
set -euo pipefail
cd "$(dirname "$0")/.."
[ -f .env ] || { echo "Run deploy/setup.sh first."; exit 1; }
n8n() { docker compose exec -T n8n "$@"; }
wait_ready() {  # "readiness" means the database is set up too, plain /healthz answers too early
  for _ in $(seq 90); do
    n8n wget -qO- http://localhost:5678/healthz/readiness >/dev/null 2>&1 && return 0
    sleep 2
  done
  echo "n8n did not start in time. Look at: docker compose logs n8n"; exit 1
}
wait_ready
docker compose exec -T db psql -qU content -v ON_ERROR_STOP=1 content < db/schema.sql
trap 'n8n rm -rf /tmp/build' EXIT
key=$(grep '^GOOGLE_KEY_FILE=' .env | cut -d= -f2- | tr -d '\r"')
[ -z "$key" ] || [ -f "secrets/$key" ] || { echo "GOOGLE_KEY_FILE: there is no file secrets/$key"; exit 1; }
# The YouTube login is finished by hand in the n8n editor. Once it is there it is never replaced.
youtube=$(docker compose exec -T db psql -U postgres -Atc "select count(*) from credentials_entity where id = 'ContentYoutube01'" n8n)
# secrets go in through standard input, so they never show up in the process list
ids=$({ cat .env; echo; echo "YOUTUBE_LOGIN_EXISTS=$youtube"; [ -z "$key" ] || { printf GOOGLE_KEY_JSON=; tr -d '\r\n' < "secrets/$key"; echo; }; } | n8n node /setup/deploy/build.js)
n8n n8n import:credentials --input=/tmp/build/logins.json
n8n n8n import:workflow --separate --input=/tmp/build/workflows
for id in $ids; do n8n n8n publish:workflow --id="$id"; done
docker compose restart n8n
wait_ready
echo "Done. $(echo "$ids" | wc -w) of 6 workflows are on."
