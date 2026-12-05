#!/bin/bash
# Build/refresh the Anki package with multi-voice audio. Then double-click output/FrenchLab.apkg.
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || { echo "Run ./setup.sh first."; exit 1; }
.venv/bin/python tools/build_deck.py "$@" && open -R output/FrenchLab.apkg 2>/dev/null || true
