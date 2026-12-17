#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
if [[ ! -x .venv/bin/python ]]; then echo "Ambiente non installato: eseguire ./install.sh" >&2; exit 1; fi
exec .venv/bin/python launcher.py
