#!/bin/bash
# Double-click this file in Finder to set up French Lab on this Mac.
# (First time: if macOS blocks it, right-click > Open > Open.)
cd "$(dirname "$0")" && ./setup.sh "$@"
echo
read -r -p "Press Return to close this window." _ || true
