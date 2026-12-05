#!/bin/bash
# Start Lute v3 (reading tool) — install first with: ./setup.sh --with-lute
cd "$(dirname "$0")"
[ -x .venv-lute/bin/python ] || { echo "Run ./setup.sh --with-lute first."; exit 1; }
mkdir -p lute_data
( sleep 3; open "http://localhost:5001" ) &
.venv-lute/bin/python -m lute.main
