#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON_BIN="${REPO_ROOT}/.venv/bin/python"

if [[ ! -x "${PYTHON_BIN}" ]]; then
  echo "Missing .venv. Run:" >&2
  echo "  uv venv --python 3.13 .venv && uv pip install --python .venv/bin/python -e \".[dev,e2e]\"" >&2
  exit 1
fi

exec "${PYTHON_BIN}" "${REPO_ROOT}/scripts/preview_anki.py" "$@"
