#!/bin/bash
# French Lab: one-command setup for macOS. Safe to run again (also after copying the folder to another Mac).
#
#   ./setup.sh               everything: Python tools, Anki, Claude skill, audio deck, Anki import
#   ./setup.sh --with-lute   also install the Lute reading tool (Phase 2)
#   Other flags: --no-anki  --no-deck  --no-import  --no-skill
set -e
cd "$(dirname "$0")"
ROOT="$(pwd)"
WITH_LUTE=0; NO_ANKI=0; NO_DECK=0; NO_IMPORT=0; NO_SKILL=0
for a in "$@"; do
  case "$a" in
    --with-lute) WITH_LUTE=1 ;; --no-anki) NO_ANKI=1 ;; --no-deck) NO_DECK=1 ;;
    --no-import) NO_IMPORT=1 ;; --no-skill) NO_SKILL=1 ;;
    *) echo "Unknown option: $a"; exit 1 ;;
  esac
done
step() { echo; echo "== $*"; }
[ "$(uname)" = "Darwin" ] || { echo "French Lab setup needs macOS (it uses the Mac's French voices)."; exit 1; }
echo "French Lab setup in: $ROOT"

# 1. Your own files (kept if they already exist; a copied folder starts fresh from templates/)
step "1/6 Learner files"
mkdir -p profile sessions practice data
for f in templates/profile/*.md; do
  [ -e "profile/$(basename "$f")" ] || { cp "$f" profile/; echo "  created profile/$(basename "$f")"; }
done
[ -e data/my_words.csv ] || { cp templates/my_words.csv data/my_words.csv; echo "  created data/my_words.csv"; }
chmod +x ./*.sh ./*.command 2>/dev/null || true
echo "  ok"

# 2. Python environment (a .venv copied from another Mac doesn't work, so it is rebuilt)
step "2/6 Python tools"
PY=""
for c in python3.13 python3.12 python3.11 python3; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
    PY="$c"; break
  fi
done
if [ -z "$PY" ] && command -v brew >/dev/null 2>&1; then
  echo "  Python 3.10+ not found; installing it with Homebrew…"
  brew install python@3.12 && PY="$(brew --prefix)/bin/python3.12"
fi
if [ -z "$PY" ]; then
  echo "  Python 3.10 or newer is needed. Install it from https://www.python.org/downloads/macos/ and run this again."
  exit 1
fi
echo "  using $("$PY" --version)"
if [ -d .venv ] && ! .venv/bin/python -c 'import sys' >/dev/null 2>&1; then
  echo "  removing a .venv that doesn't work on this Mac (copied from elsewhere)"
  rm -rf .venv
fi
[ -d .venv ] || "$PY" -m venv .venv
.venv/bin/pip install --upgrade pip -q
echo "  installing genanki, Flask, librosa, praat-parselmouth, faster-whisper, verbecc (a few minutes the first time)…"
.venv/bin/pip install -q -r requirements.txt
.venv/bin/python -c 'import genanki, flask, librosa, parselmouth, faster_whisper' && echo "  ok"
if [ $WITH_LUTE -eq 1 ]; then
  if [ -d .venv-lute ] && ! .venv-lute/bin/python -c 'import sys' >/dev/null 2>&1; then rm -rf .venv-lute; fi
  [ -d .venv-lute ] || "$PY" -m venv .venv-lute
  .venv-lute/bin/pip install -q --upgrade lute3
  echo "  Lute installed. Start it with: ./lute.sh"
fi

# 3. Anki
step "3/6 Anki"
if [ -d "/Applications/Anki.app" ]; then
  echo "  installed"
elif [ $NO_ANKI -eq 1 ]; then
  echo "  skipped (--no-anki)"
elif command -v brew >/dev/null 2>&1; then
  echo "  installing Anki with Homebrew…"
  brew install --cask anki || echo "  Homebrew couldn't install Anki; download it from https://apps.ankiweb.net"
else
  echo "  Anki not found. Download it from https://apps.ankiweb.net (opening the page), then run this again."
  open "https://apps.ankiweb.net" || true
fi

# 4. Claude: /learnfrench
step "4/6 Claude skill (/learnfrench)"
(cd .claude/skills && rm -f "$ROOT/learnfrench.zip" && zip -qr "$ROOT/learnfrench.zip" learnfrench -x '.*')
echo "  learnfrench.zip refreshed (upload it in the Claude app: Settings > Capabilities > Skills)"
if [ $NO_SKILL -eq 1 ]; then
  echo "  personal Claude Code skill: skipped (--no-skill)"
else
  mkdir -p "$HOME/.claude/skills"
  rm -rf "$HOME/.claude/skills/learnfrench"
  cp -R .claude/skills/learnfrench "$HOME/.claude/skills/learnfrench"
  echo "  installed to ~/.claude/skills/learnfrench, so /learnfrench works in any Claude Code session"
fi
echo "  (Claude Code opened in this folder always finds it at .claude/skills/learnfrench)"

# 5. Audio deck + Pronunciation Lab data
step "5/6 Audio deck"
echo "French voices on this Mac:"
say -v '?' | grep -E 'fr_(FR|CA|BE|CH)' | sed 's/^/  /' || echo "  none found"
echo "  Tip: add better voices in System Settings > Accessibility > Spoken Content > System voice > Manage Voices > French,"
echo "  then run ./build_deck.sh again."
if [ $NO_DECK -eq 1 ]; then
  echo "  skipped (--no-deck)"
else
  echo "  building output/FrenchLab.apkg (fast if audio_cache/ came with the folder; up to ~15 min otherwise)…"
  .venv/bin/python tools/build_deck.py
fi

# 6. Import into Anki
step "6/6 Import into Anki"
if [ $NO_IMPORT -eq 1 ] || [ $NO_DECK -eq 1 ]; then
  echo "  skipped"
elif [ -d "/Applications/Anki.app" ] && [ -f output/FrenchLab.apkg ]; then
  open -a Anki output/FrenchLab.apkg && echo "  Anki is opening the deck: click Import in Anki's window."
else
  echo "  later: double-click output/FrenchLab.apkg once Anki is installed"
fi

cat <<EOF

Done. Next:
  • Start a class: open Claude Code in this folder (cd "$ROOT" && claude) and type /learnfrench
  • Pronunciation Lab: ./pronounce.sh
  • Every Sunday: ./build_deck.sh, then double-click output/FrenchLab.apkg (adds words from your classes)
EOF
