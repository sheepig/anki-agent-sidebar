#!/usr/bin/env bash
set -euo pipefail

PORT="${QTWEBENGINE_REMOTE_DEBUGGING:-8080}"
export QTWEBENGINE_REMOTE_DEBUGGING="${PORT}"
export QTWEBENGINE_CHROMIUM_FLAGS="--remote-allow-origins=http://localhost:${PORT}"

ANKI_BIN="/Applications/Anki.app/Contents/MacOS/Anki"
if [[ ! -x "${ANKI_BIN}" ]]; then
  echo "Anki binary not found at ${ANKI_BIN}" >&2
  exit 1
fi

echo "Launching Anki with QtWebEngine remote debugging at http://localhost:${PORT}"
exec "${ANKI_BIN}" "$@"
