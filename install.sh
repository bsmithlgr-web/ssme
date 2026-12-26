#!/usr/bin/env bash
set -euo pipefail

cd "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
say() { printf '\n%s\n' "$1"; }

PYTHON=""
for name in python3.13 python3.12 python3.11 python3; do
  if command -v "$name" >/dev/null && "$name" -c 'import sys; raise SystemExit(sys.version_info < (3, 11))'; then PYTHON="$(command -v "$name")"; break; fi
done
[[ -n "$PYTHON" ]] || { say "SSME needs Python 3.11 or later. Install it from python.org, then run this again."; exit 1; }

say "1/3 Python packages"
if [[ ! -x .venv/bin/python ]]; then
  if command -v uv >/dev/null; then uv venv --python "$PYTHON" .venv; else "$PYTHON" -m venv .venv; fi
fi
if command -v uv >/dev/null; then uv pip install --python .venv/bin/python -e .; else .venv/bin/python -m pip install -e .; fi

say "2/3 The invisible browser"
.venv/bin/python -m playwright install chromium

if [[ "$(uname -s)" == "Darwin" ]]; then
  say "3/3 The application"
  if xcrun --find swift >/dev/null 2>&1; then
    bash app/slime_avatar/build.sh
    bash app/local_brain/build.sh || echo "The model on the chip needs macOS 26 and Apple Intelligence; SSME works without it."
  else
    echo "Install the Apple tools with: xcode-select --install, then run this again to build the application."
  fi
else
  say "3/3 The application exists on macOS only; the engine and its browser work from the command line here."
fi

say "Ready. Next:"
echo "  ./ssme key nvidia --window     add a model key (or anthropic, or openai)"
echo "  bash scripts/launch_ssme.sh    start SSME"
