#!/usr/bin/env bash
# Blue/green-lite rollout on a single VM: pull, migrate, swap, health-gate, roll back on failure.
#   sudo bash rollout.sh <version>
set -euo pipefail
VERSION="${1:?usage: rollout.sh <version>}"
cd /opt/loki  # holds compose.prod.yml (deploy/compose.prod.yml), backups/
PREV="$(cat .current_version 2>/dev/null || echo none)"
export LOKI_VERSION="$VERSION"

echo "==> pulling $VERSION (previous: $PREV)"
docker compose -f compose.prod.yml pull api

echo "==> database backup"
docker compose -f compose.prod.yml exec -T db pg_dump -U loki -Fc loki > "backups/pre-$VERSION-$(date +%s).dump"

echo "==> migrations"
docker compose -f compose.prod.yml run --rm api python -m app.migrate

echo "==> swap"
docker compose -f compose.prod.yml up -d --no-deps api

for i in $(seq 1 30); do
  if curl -fsS http://127.0.0.1:8000/health >/dev/null; then
    echo "$VERSION" > .current_version
    echo "==> healthy after ${i}s"
    exit 0
  fi
  sleep 1
done

echo "!! health check failed, rolling back to $PREV" >&2
if [ "$PREV" != none ]; then
  LOKI_VERSION="$PREV" docker compose -f compose.prod.yml up -d --no-deps api
fi
exit 1
