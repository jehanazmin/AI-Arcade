#!/usr/bin/env bash
# Developer build (Linux / macOS): stops what start_dev.sh started, and the Docker helpers.
cd "$(dirname "$0")/.."
if [ -f .dev-pids ]; then
  while read -r pid; do kill "$pid" 2>/dev/null || true; done < .dev-pids
  rm -f .dev-pids
fi
pkill -f "nuxt dev" 2>/dev/null || true
docker compose -f docker-compose.dev.yml --env-file .env stop
echo "Stopped. Your data stays in Docker."
