#!/usr/bin/env bash
# Developer build (Linux / macOS): starts the helpers in Docker, then the games, the gateway and the page
# in the background. Logs: logs/<name>.dev.log.  Stop with scripts/stop_dev.sh
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$(pwd)"
mkdir -p logs
: > .dev-pids

if ! (exec 3<>/dev/tcp/127.0.0.1/15433) 2>/dev/null; then
  echo "Starting Postgres, Redis and Mailpit in Docker..."
  docker compose -f docker-compose.dev.yml --env-file .env up -d --wait
fi

service() {   # name port
  local python="$ROOT/.venvs/$1/bin/python"
  [ -x "$python" ] || { echo "Missing .venvs/$1. Run: python3 scripts/setup_dev.py"; exit 1; }
  (cd "$ROOT/$1" && PYTHONPATH="$ROOT/shared" exec "$python" -m uvicorn main:app --host 127.0.0.1 --port "$2") \
    > "logs/$1.dev.log" 2>&1 &
  echo $! >> .dev-pids
  echo "  $1 on port $2"
}

service mystery 8301
service kitchen 8302
service quiz 8303
service gateway 8300
(cd web && NUXT_TRUST_PROXY=true exec npm run dev) > logs/page.dev.log 2>&1 &
echo $! >> .dev-pids
echo "  page on port 3100"
echo "Open http://localhost:3100 in a few seconds (Mailpit: http://localhost:8025). Logs are in logs/."
