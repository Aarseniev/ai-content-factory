#!/usr/bin/env bash
# Starts the real system (n8n, Postgres, the studio with its voice and FFmpeg, Caddy) next to stand-ins for the outside
# world and checks it end to end. Needs Docker and Python. Do not run it on a live server: it writes a test .env.
set -euo pipefail
cd "$(dirname "$0")/../.."
[ ! -f .env ] || { echo "There is already an .env here. This test needs an empty folder."; exit 1; }
export COMPOSE_FILE=docker-compose.yml:docker-compose.test.yml
failed() {
  docker compose ps -a; docker compose logs --tail 60 n8n studio mock
  curl -s http://127.0.0.1:8080/ | head -c 12000
  docker compose exec -T db psql -U content -c "select id,origin,status,version,tries,next_at,note from content.videos" -c "select * from content.posts" content
  docker compose exec -T db psql -U postgres -At n8n -c "select e.id, e.status, w.name, left(d.data, 60000) from execution_entity e join execution_data d on d.\"executionId\"=e.id join workflow_entity w on w.id=e.\"workflowId\" where e.status<>'success' order by e.id desc limit 8" |
    python3 -c 'import re,sys
for l in sys.stdin: print(l[:60], sorted(set(re.findall(r"\"([^\"]*(?:rror|refused|ailed|nvalid|imeout|not found)[^\"]{0,200})\"", l)))[:12])'
}
trap 'code=$?; [ $code = 0 ] || failed; exit $code' EXIT
bash deploy/setup.sh
bash deploy/setup.sh | grep -q "already exists"
python3 tests/stack/prepare.py
docker compose up -d --quiet-pull --build
bash deploy/load.sh
# The sign-in at Google is done by hand on a real server. Here it is put in.
docker compose exec -T n8n sh -c "cat > /tmp/y.json && n8n import:credentials --input=/tmp/y.json && rm /tmp/y.json" < tests/stack/youtube.json
bash deploy/load.sh | tee /dev/stderr | grep -q "6 of 6 workflows are on"      # loading twice must be safe
python3 tests/stack/check.py
bash deploy/backup.sh
bash deploy/restore.sh "$(ls backups/content-*.sql.gz)"
docker compose exec -T db psql -U content -Atc "select count(*) from content.videos" content | grep -qv '^0$' && echo "   ok  backup and restore"
echo "== memory"; docker stats --no-stream --format '{{.Name}} {{.MemUsage}}'
