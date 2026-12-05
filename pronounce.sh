#!/bin/bash
# Start the Pronunciation Lab at http://127.0.0.1:5057 (Ctrl+C to stop).
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || { echo "Run ./setup.sh first."; exit 1; }
[ -f output/items.json ] || { echo "Run ./build_deck.sh first (it prepares the audio)."; exit 1; }
( sleep 1.5; open "http://127.0.0.1:5057" ) &
.venv/bin/python tools/pronounce_lab/server.py 5057
