# French Lab

A self-contained French course (level 0 → level 7 ≈ B2, TEF/TCF Canada, Québec) taught by Claude in the chat.
The folder can live anywhere and be copied to another Mac; use relative paths only.

- **Class:** the `/learnfrench` skill (`.claude/skills/learnfrench/SKILL.md`) runs the daily class. Follow it.
- **Setup on a new Mac:** `./setup.sh` (or double-click `Setup French Lab.command`). It creates `.venv`, installs Anki,
  installs the skill, builds `output/FrenchLab.apkg` and opens it in Anki. Safe to re-run. macOS only.
- **If something is missing** (no `.venv/`, no `output/items.json`, no `profile/` files): run `./setup.sh` rather than
  fixing pieces by hand.
- **Tools:** `./build_deck.sh` (Anki deck; audio cached in `audio_cache/`, deck ships FLAC because Anki can't play AAC),
  `./pronounce.sh` (Pronunciation Lab at http://127.0.0.1:5057), `.venv/bin/python tools/conjugate.py <verb>`.
- **Personal data:** `profile/`, `sessions/`, `practice/`, `data/my_words.csv` belong to the learner. Never delete or
  overwrite transcripts. Blank versions live in `templates/`.
- **Sharing:** `./share.sh` makes `dist/FrenchLab.zip` without personal data. Don't share the folder itself.
- See `README.md` for the daily routine and the file map.
