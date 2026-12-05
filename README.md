# French Lab

A personal system for learning French from zero to level 7 (≈ B2, TEF/TCF Canada) in 30 minutes a day.
Classes happen in the Claude chat; everything Claude learns about you is kept in this folder.

## Start a class

Open Claude Code in this folder (`claude` in Terminal, or File › Open Folder in VS Code / the desktop app) and
type **/learnfrench**. In a Claude chat linked to this Mac, connect this folder first.
Claude reads your profile and the plan, teaches today's unit, then saves the transcript and updates
how it teaches you. Nothing to install for this part.

## Daily 30 minutes

| Minutes | What |
|---|---|
| 0–10 | Anki reviews (optional but strongly recommended) |
| 10–13 | Ears: Sound Pairs in Anki, the Pronunciation Lab, or 2 Memrise videos |
| 13–30 | `/learnfrench` class in the chat |

## Get it (macOS)

1. Open https://github.com/yunweilu/french-lab, click the green **Code** button, then **Download ZIP**.
   (If you have git: `git clone https://github.com/yunweilu/french-lab.git` instead.)
2. Unzip it and move the folder wherever you like, e.g. `~/Documents/french-lab`.
3. Double-click **`Setup French Lab.command`** inside the folder (first time: right-click › Open › Open if macOS
   blocks it). Or in Terminal:

```bash
cd path/to/this/folder
./setup.sh          # add --with-lute for the reading tool (Phase 2)
```

It installs the Python tools, Anki (via Homebrew if available), the `/learnfrench` skill for Claude Code,
creates your blank profile files, builds `output/FrenchLab.apkg` with audio and opens it in Anki: click
**Import** there. It's safe to run again, and it's the fix for "something doesn't work after moving the folder".

You also need [Claude Code](https://claude.com/claude-code) installed and signed in. Then open the folder with it
and type `/learnfrench` for your first class.

## Sharing with someone else

Send them the link to this repository. Your profile, classes, recordings and added words are not in the
repository (see `.gitignore`), so they start fresh. Alternatively `./share.sh` makes `dist/FrenchLab.zip` with
the same contents for people without GitHub. Don't send your folder itself: it contains your data, and its
`.venv` only works on your Mac.

## After setup

In Anki, open the deck options for
"French Lab" and turn on **FSRS** (desired retention 0.90). Every Sunday, run `./build_deck.sh` again: the
words from your classes (`data/my_words.csv`) become cards, and your review history is kept.

Pronunciation practice: `./pronounce.sh` opens the Pronunciation Lab in your browser. Listen to different
voices, record yourself, and get three checks: whether speech recognition understood you, how close your
sound is to the native voices (MFCC + DTW, Fourier-based), and for sound pairs which word your vowel
matches (formants). Results are saved to `practice/` so the tutor can target weak sounds.

Optional extras:
- **Let Claude see your Anki stats:** install the AnkiConnect add-on in Anki (Tools › Add-ons › Get Add-ons,
  code `2055492159`), then the Anki MCP server for Claude Desktop (`.mcpb` bundle from
  github.com/ankimcp/anki-mcp-server releases).
- **Reading (Phase 2):** `./setup.sh --with-lute`, then `./lute.sh`.
- **Verb tables:** `.venv/bin/python tools/conjugate.py prendre`.
- **More voices:** System Settings › Accessibility › Spoken Content › System voice › Manage Voices › French.
  Re-run `./build_deck.sh` after adding voices.

## What's where

| Path | What it is |
|---|---|
| `curriculum/syllabus.md` | The plan: phases, units, checkpoints |
| `profile/learner_profile.md` | Who you are, your goals and interests |
| `profile/teaching_strategy.md` | How Claude teaches you; updated after every class with the reason |
| `profile/error_log.md` | Your recurring mistakes and whether they're fixed |
| `profile/progress.md` | Current phase/unit, checkpoints, weekly reviews, practice tests |
| `sessions/` | One transcript per class |
| `data/core_phase1.csv` | 313 starter words and phrases (units U01–U18), with Québec notes |
| `data/sound_pairs.csv` | 25 minimal pairs (rue/roue, vent/vin…) |
| `data/my_words.csv` | Words added in class |
| `data/fr_frequency_top5000.txt` | 5,000 most frequent words from film subtitles |
| `practice/results.jsonl` | Pronunciation Lab results |
| `.claude/skills/learnfrench/SKILL.md` | The tutor's instructions (also loads automatically in Claude Code opened here) |
| `tools/` | Deck builder, Pronunciation Lab, conjugation helper |

## Open-source projects used

- [Anki](https://github.com/ankitects/anki) with [FSRS](https://github.com/open-spaced-repetition) for spaced repetition
- [genanki](https://github.com/kerrickstaley/genanki) to build the deck
- [Lingua Libre](https://lingualibre.org) recordings by many French speakers (CC BY-SA 4.0, credited on each card)
- [FrequencyWords](https://github.com/hermitdave/FrequencyWords) French list (content CC BY-SA 4.0)
- [faster-whisper](https://github.com/SYSTRAN/faster-whisper), [librosa](https://github.com/librosa/librosa),
  [Parselmouth/Praat](https://github.com/YannickJadoul/Parselmouth) for pronunciation feedback
- [verbecc](https://github.com/bretttolbert/verbecc) for conjugations
- [Lute v3](https://github.com/LuteOrg/lute-v3) for reading (Phase 2)
- Optional: [AnkiConnect](https://ankiweb.net/shared/info/2055492159) + [anki-mcp-server](https://github.com/ankimcp/anki-mcp-server)
