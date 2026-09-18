#!/usr/bin/env bash
# Single command to run the full in@ dev stack:
#   ./scripts/dev.sh
#
# Runs 3 processes:
#   - FastAPI backend  (uvicorn, :8000, with --reload)
#   - review remote    (rspack serve, :8093)
#   - admin remote     (rspack serve, :8094)
#
# Notes:
# - Dev uses INAT_TASKIQ_BROKER=memory (see .env), so tasks run in-process
#   via taskiq-fastapi — no separate `taskiq worker` needed locally.
#   Prod (redis broker) still needs the worker from docker-compose.prod.yml.
# - Infra (mongo :27019, redis :6380, rustfs :9000) is NOT started here;
#   run `docker compose up -d` separately when you need it.
# - Ctrl+C stops everything (trap kills the whole process group).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

command -v uv >/dev/null || { echo "error: 'uv' not found in PATH" >&2; exit 1; }
command -v pnpm >/dev/null || { echo "error: 'pnpm' not found in PATH" >&2; exit 1; }
[[ -f .env ]] || echo "warn: no .env file — Settings() falls back to defaults" >&2

cleanup() {
  # Kill the whole process group (this script + all children).
  kill -- -$$ 2>/dev/null || true
}
trap cleanup INT TERM EXIT

echo "==> api    : uv run uvicorn inat.main:app --reload --port 8000"
echo "==> review : pnpm dev:review  (:8093)"
echo "==> admin  : pnpm dev:admin   (:8094)"
echo "    Ctrl+C stops all three."
echo

uv run uvicorn inat.main:app --host 0.0.0.0 --port 8000 --reload &
(cd web && pnpm dev:review) &
(cd web && pnpm dev:admin) &

wait
