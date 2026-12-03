#!/usr/bin/env bash
# Demo readiness check: backend tests, frontend e2e, then the eval (only if configured).
# Does not start or stop containers (the db container must already be up). Run from anywhere.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

PY=python
if [ -x "$ROOT/backend/.venv/bin/python" ]; then PY="$ROOT/backend/.venv/bin/python"; fi

echo "== 1/3 backend pytest =="
(cd "$ROOT/backend" && "$PY" -m pytest)

echo "== 2/3 frontend playwright =="
(cd "$ROOT/frontend" && npx playwright test)

echo "== 3/3 eval =="
if [ -n "${EVAL_DATABASE_URL:-}" ]; then
  (cd "$ROOT/backend" && RUN_EVAL=1 "$PY" -m pytest tests/test_eval.py)
else
  echo "SKIPPED: eval needs EVAL_DATABASE_URL / approved data"
fi

echo "demo check finished"
