#!/usr/bin/env bash
ROOT="${ROOT:-$(cd "$(dirname "$0")/.." && pwd)}"
. "$ROOT/tools/pyenv.sh"   # project venv (Scripts/ or bin/), PY, python3 on Windows
exec python3 "$ROOT/tools/watch_human.py" "$@"
