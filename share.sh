#!/bin/bash
# Make a clean copy of French Lab to give to someone else: no personal data, no Mac-specific Python env.
# Output: dist/FrenchLab.zip. The recipient unzips it and double-clicks "Setup French Lab.command".
#
# Left out: profile/ sessions/ practice/ data/my_words.csv (replaced with blank templates),
#           .venv*, output/, lute_data/, _to_delete/, audio_cache/*.flac (rebuilt by setup).
# Kept:     the plan, word lists, tools, Claude skill, and audio_cache/ (saves the recipient a long download).
set -e
cd "$(dirname "$0")"
ROOT="$(pwd)"
NAME="FrenchLab"
TMP="$(mktemp -d)"
STAGE="$TMP/$NAME"
mkdir -p "$STAGE" dist
rsync -a ./ "$STAGE/" \
  --exclude '.venv/' --exclude '.venv-lute/' --exclude 'lute_data/' --exclude 'output/' --exclude 'dist/' \
  --exclude '_to_delete/' --exclude '.DS_Store' --exclude 'verbecc.log' --exclude '__pycache__/' \
  --exclude '/profile/' --exclude '/sessions/' --exclude '/practice/' --exclude '/data/my_words.csv' \
  --exclude '/learnfrench.zip' --exclude 'audio_cache/*.flac' --exclude 'audio_cache/*.mp3' \
  --exclude 'audio_cache/*.bak'
mkdir -p "$STAGE/profile" "$STAGE/sessions" "$STAGE/practice"
cp templates/profile/*.md "$STAGE/profile/"
cp templates/my_words.csv "$STAGE/data/my_words.csv"
touch "$STAGE/sessions/.keep" "$STAGE/practice/.keep"
(cd "$STAGE/.claude/skills" && zip -qr "$STAGE/learnfrench.zip" learnfrench -x '.*')
rm -f "dist/$NAME.zip"
(cd "$TMP" && zip -qry "$ROOT/dist/$NAME.zip" "$NAME")
rm -rf "$TMP"
echo "Made dist/$NAME.zip ($(du -h "dist/$NAME.zip" | cut -f1)). Your own profile, classes and recordings are not in it."
echo "Recipient: unzip, then double-click \"Setup French Lab.command\" (or run ./setup.sh)."
