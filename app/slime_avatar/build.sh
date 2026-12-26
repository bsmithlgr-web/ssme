#!/usr/bin/env bash
set -euo pipefail

cd "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
swift build -c release

APP=".build/SSME.app"
CLEAN="$(mktemp -d)"
mkdir -p "$CLEAN/SSME.app/Contents/MacOS"
cp -X .build/release/SSMESlime "$CLEAN/SSME.app/Contents/MacOS/SSMESlime"
cp -X Sources/SSMESlime/Info.plist "$CLEAN/SSME.app/Contents/Info.plist"
SIGNER="-"
KNOWN="$(security find-identity -p codesigning)"
case "$KNOWN" in *'"SSME local"'*) SIGNER="SSME local" ;; esac
if [ "$SIGNER" != "-" ] && ! security dump-keychain -a 2>/dev/null | awk '
  /^keychain: / { key = 0; tool = 0; apple = 0 }
  /<blob>="SSME local"/ { key = 1 }
  /\/usr\/bin\/codesign/ { tool = 1 }
  /description: .*apple:/ { apple = 1 }
  key && tool && apple { found = 1 }
  END { exit !found }'; then
  echo "The signing key would ask for the keychain password, so nothing was built. Allow codesign once with « Always Allow », then build again." >&2
  exit 3
fi
codesign --force --sign "$SIGNER" "$CLEAN/SSME.app"
rm -rf "$APP"
ditto "$CLEAN/SSME.app" "$APP"
rm -rf "$CLEAN"
codesign --verify "$APP"
"$APP/Contents/MacOS/SSMESlime" --smoke-test
