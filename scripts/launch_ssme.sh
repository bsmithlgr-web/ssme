#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APP="${ROOT}/app/slime_avatar/.build/SSME.app"

if [[ ! -d "${APP}" ]]; then
  bash "${ROOT}/app/slime_avatar/build.sh"
fi

"${ROOT}/ssme" start
if pgrep -f "${APP}/Contents/MacOS/SSMESlime" >/dev/null; then
  exit 0
fi
open -n "${APP}" --args --daemon-url "http://127.0.0.1:${SSME_PORT:-8765}"
