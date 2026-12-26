#!/usr/bin/env bash
set -euo pipefail

cd "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
mkdir -p .build
swiftc -O -swift-version 5 -target "$(uname -m)-apple-macos26.0" main.swift -o .build/ssme-brain
