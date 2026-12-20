#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
if [[ ! -x .venv/bin/python ]]; then
  echo "Ambiente non installato: eseguire ./install.sh" >&2
  exit 1
fi
exec .venv/bin/python -m uvicorn server.app:app --host "${AI_LAB_HOST:-127.0.0.1}" --port "${AI_LAB_PORT:-8000}"
