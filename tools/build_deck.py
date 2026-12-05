#!/usr/bin/env python3
"""French Lab deck builder.

Turns the CSV word lists in ../data into one Anki package (output/FrenchLab.apkg)
where every card can be heard in several voices:

  * real people from Lingua Libre (Wikimedia France, CC BY-SA), when a recording exists
  * every French voice installed on this Mac (`say`), including Canadian French (Amélie)

New cards start with one clear voice; more voices unlock as you see the card more often
(high-variability listening without overloading you on day one).

Usage:
  ./build_deck.sh                 # normal build (uses cache, only fetches what's new)
  ./build_deck.sh --no-human      # skip Lingua Libre lookups (offline)
  ./build_deck.sh --list-voices   # show the French voices found on this Mac

Re-importing the .apkg into Anki updates existing cards and keeps your review history.
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import csv
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import genanki

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CACHE = ROOT / "audio_cache"
OUT = ROOT / "output"
INDEX_FILE = CACHE / "index.json"
UA = "FrenchLab/1.0 (personal language-learning deck builder; contact: local user)"
COMMONS_API = "https://commons.wikimedia.org/w/api.php"

# Stable ids: never change these, or Anki will treat re-imports as new note types/decks.
MODEL_WORD_ID = 1733210001
MODEL_PAIR_ID = 1733210002
DECK_IDS = {
    "sounds": 1733211000,
    "core": 1733211001,
    "mine": 1733211002,
}

PREFERRED_PRIMARY = ["fr_FR", "fr_CA", "fr_BE", "fr_CH"]


# ----------------------------------------------------------------------------- helpers

def nfc(s: str) -> str:
    return unicodedata.normalize("NFC", s)


def speakable(text: str) -> str:
    """Turn card text like 'il / elle est' or 'j'ai … ans' into something a voice can read."""
    t = nfc(text)
    t = t.replace("+ infinitif", "").replace("…", " ").replace("...", " ")
    t = re.sub(r"\s*/\s*", ", ", t)
    t = re.sub(r"\s+", " ", t).strip(" ,")
    return t


def lookup_terms(text: str) -> list[str]:
    """Terms worth looking up on Lingua Libre (single words / short fixed phrases only)."""
    t = nfc(text).strip()
    if "…" in t or "..." in t or "+" in t:
        return []
    parts = [p.strip() for p in re.split(r"\s*/\s*", t) if p.strip()]
    out = []
    for p in parts:
        p = p.rstrip(" ?!.")
        if 0 < len(p.split()) <= 3:
            out.append(p)
    return out[:2]


def h(*parts: str) -> str:
    return hashlib.sha1("|".join(parts).encode("utf-8")).hexdigest()[:16]


def load_index() -> dict:
    if INDEX_FILE.exists():
        try:
            return json.loads(INDEX_FILE.read_text("utf-8"))
        except Exception:
            pass
    return {"tts": {}, "ll": {}}


def save_index(index: dict) -> None:
    INDEX_FILE.write_text(json.dumps(index, ensure_ascii=False, indent=1), "utf-8")


def read_csv(path: Path) -> list[dict]:
    if not path.exists():
        return []
    with path.open(newline="", encoding="utf-8") as f:
        return [
            {k: (v or "").strip() for k, v in row.items() if k}
            for row in csv.DictReader(f)
            if any((v or "").strip() for v in row.values())
        ]


def to_m4a(src: Path, dst: Path) -> Path:
    """Convert to AAC .m4a (plays on desktop, AnkiDroid and AnkiMobile). Falls back to copying."""
    if shutil.which("afconvert"):
        r = subprocess.run(["afconvert", "-f", "m4af", "-d", "aac", str(src), str(dst)],
                           capture_output=True)
        if r.returncode == 0 and dst.exists():
            return dst
    if shutil.which("ffmpeg"):
        r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src),
                            "-ac", "1", "-c:a", "aac", "-b:a", "64k", str(dst)], capture_output=True)
        if r.returncode == 0 and dst.exists():
            return dst
    fallback = dst.with_suffix(src.suffix)
    shutil.copyfile(src, fallback)
    return fallback


def deck_audio(name: str) -> str:
    """Anki's card webview (Qt WebEngine without proprietary codecs) can't play AAC (.m4a) or MP3
    through HTML5 Audio. FLAC plays in Anki on macOS, Windows, Linux, iOS and Android, so the deck
    ships FLAC copies made with macOS's built-in afconvert (ffmpeg as fallback).
    The Pronunciation Lab keeps using the .m4a originals."""
    src = CACHE / name
    if src.suffix.lower() in (".flac", ".wav", ".ogg"):
        return name
    dst = src.with_suffix(".flac")
    if not dst.exists() and src.exists():
        if shutil.which("afconvert"):
            subprocess.run(["afconvert", "-f", "flac", "-d", "flac", str(src), str(dst)], capture_output=True)
        if not dst.exists() and shutil.which("ffmpeg"):
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-ac", "1",
                            "-c:a", "flac", str(dst)], capture_output=True)
    return dst.name if dst.exists() else name


# ----------------------------------------------------------------------------- macOS voices

def mac_french_voices() -> list[dict]:
    if platform.system() != "Darwin" or not shutil.which("say"):
        return []
    out = subprocess.run(["say", "-v", "?"], capture_output=True, text=True).stdout
    voices = []
    for line in out.splitlines():
        m = re.match(r"^(.+?)\s{2,}([a-z]{2}_[A-Z]{2})\s+#", line)
        if m and m.group(2).startswith("fr_"):
            voices.append({"name": m.group(1).strip(), "locale": m.group(2)})
    # Prefer Premium/Enhanced variants and drop their plain duplicates.
    def quality(v):
        n = v["name"]
        return 2 if "Premium" in n else 1 if "Enhanced" in n or "Amélioré" in n else 0
    best: dict[str, dict] = {}
    for v in voices:
        base = re.sub(r"\s*\(.*\)$", "", v["name"])
        if base not in best or quality(v) > quality(best[base]):
            best[base] = v
    vs = list(best.values())
    # Novelty voices are not useful for learning.
    vs = [v for v in vs if not re.search(r"Grandma|Grandpa|Eddy|Flo|Reed|Rocko|Sandy|Shelley|Jacques", v["name"])]
    vs.sort(key=lambda v: (PREFERRED_PRIMARY.index(v["locale"]) if v["locale"] in PREFERRED_PRIMARY else 9,
                           -quality(v), v["name"]))
    return vs


def tts(text: str, voice: dict, index: dict) -> dict | None:
    key = h("tts", voice["name"], text)
    hit = index["tts"].get(key)
    if hit and (CACHE / hit["file"]).exists():
        return hit
    with tempfile.TemporaryDirectory() as td:
        aiff = Path(td) / "x.aiff"
        r = subprocess.run(["say", "-v", voice["name"], "-o", str(aiff), text], capture_output=True)
        if r.returncode != 0 or not aiff.exists():
            return None
        dst = to_m4a(aiff, CACHE / f"_fl_{key}.m4a")
    rec = {"file": dst.name, "speaker": voice["name"], "locale": voice["locale"],
           "source": "macOS voice", "license": "synthetic"}
    index["tts"][key] = rec
    return rec


# ----------------------------------------------------------------------------- Lingua Libre

import threading
NET_LOCK = threading.Lock()


def fetch(url: str, timeout: int = 30) -> bytes:
    """One request at a time, a short pause between requests, retry politely when the site says slow down."""
    import urllib.error
    delay = 2.0
    for attempt in range(5):
        with NET_LOCK:
            try:
                req = urllib.request.Request(url, headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    data = r.read()
                time.sleep(0.35)
                return data
            except urllib.error.HTTPError as e:
                if e.code not in (429, 500, 502, 503, 504) or attempt == 4:
                    raise
                wait = float(e.headers.get("Retry-After") or delay)
                time.sleep(min(wait, 30))
                delay *= 2
    raise RuntimeError("unreachable")


def http_json(params: dict) -> dict:
    return json.loads(fetch(COMMONS_API + "?" + urllib.parse.urlencode(params), timeout=20).decode("utf-8"))


def lingualibre_lookup(term: str, max_n: int) -> list[dict]:
    """Find Lingua Libre French recordings of exactly `term` on Wikimedia Commons."""
    prefix = "File:LL-Q150 (fra)-"
    variants = {nfc(term), nfc(term).replace("'", "’"), nfc(term).replace("’", "'")}
    q = f'intitle:"LL-Q150 (fra)" intitle:"{term}"'
    data = http_json({"action": "query", "format": "json", "list": "search", "srnamespace": 6,
                      "srlimit": 50, "srsearch": q})
    titles = []
    for hit in data.get("query", {}).get("search", []):
        t = nfc(hit["title"])
        if not t.startswith(prefix):
            continue
        stem = t[len(prefix):]
        stem = re.sub(r"\.(wav|ogg|flac|mp3)$", "", stem, flags=re.I)
        for v in variants:
            if stem.lower().endswith("-" + v.lower()):
                speaker = stem[: len(stem) - len(v) - 1]
                if speaker and " " not in speaker.split("-")[-1] and "-" not in speaker[:1]:
                    titles.append((t, speaker))
                break
    # one recording per speaker
    seen, picked = set(), []
    for t, sp in titles:
        if sp not in seen:
            seen.add(sp)
            picked.append((t, sp))
        if len(picked) >= max_n:
            break
    if not picked:
        return []
    info = http_json({"action": "query", "format": "json", "prop": "imageinfo", "iiprop": "url",
                      "titles": "|".join(t for t, _ in picked)})
    urls = {}
    for page in info.get("query", {}).get("pages", {}).values():
        ii = page.get("imageinfo")
        if ii:
            urls[nfc(page["title"])] = ii[0]["url"]
    return [{"title": t, "speaker": sp, "url": urls[t]} for t, sp in picked if t in urls]


LL_FAILS = [0]
LL_BLOCKED = [False]


def human_voices(term: str, index: dict, max_n: int) -> list[dict]:
    key = h("ll", term)
    entry = index["ll"].get(key)
    if entry and all((CACHE / r["file"]).exists() for r in entry):
        return entry
    recs = []
    if LL_FAILS[0] >= 8 or LL_BLOCKED[0]:  # no point searching while downloads are blocked
        return []
    try:
        found = lingualibre_lookup(term, max_n)
        LL_FAILS[0] = 0
    except Exception as e:  # network trouble: skip quietly, Mac voices still cover the card
        LL_FAILS[0] += 1
        if LL_FAILS[0] == 8:
            print(f"   Lingua Libre unreachable ({e.__class__.__name__}); continuing with Mac voices only.")
        return []
    failed = False
    for f in found:
        fkey = h("llfile", f["title"])
        cached = CACHE / f"_fl_{fkey}.m4a"
        try:
            if not cached.exists():
                with tempfile.TemporaryDirectory() as td:
                    ext = Path(urllib.parse.urlparse(f["url"]).path).suffix or ".wav"
                    tmp = Path(td) / ("x" + ext)
                    req = urllib.request.Request(f["url"], headers={"User-Agent": UA})
                    if LL_BLOCKED[0]:
                        raise RuntimeError("downloads paused (Wikimedia rate limit)")
                    for attempt in range(3):
                        try:
                            with urllib.request.urlopen(req, timeout=30) as r:
                                tmp.write_bytes(r.read())
                            break
                        except urllib.error.HTTPError as he:
                            if he.code != 429:
                                raise
                            wait = int(he.headers.get("Retry-After") or 30)
                            if wait > 120 or attempt == 2:
                                LL_BLOCKED[0] = True
                                print(f"   Wikimedia is rate-limiting downloads (retry in {wait}s); "
                                      "skipping real recordings this run. Run ./build_deck.sh again later.")
                                raise
                            print(f"   (Wikimedia asked us to slow down; waiting {wait}s)")
                            time.sleep(wait)
                    to_m4a(tmp, cached)
                time.sleep(1.0)  # stay well under Wikimedia's download rate limit
            recs.append({"file": cached.name, "speaker": f["speaker"], "locale": "fr",
                         "source": "Lingua Libre", "license": "CC BY-SA 4.0",
                         "title": f["title"]})
        except Exception as e:
            failed = True
            if not LL_BLOCKED[0]:
                print(f"   (could not download {f['title']}: {e.__class__.__name__})")
    if not failed:  # don't cache a partial result; retry missing files next run
        index["ll"][key] = recs
    return recs


# ----------------------------------------------------------------------------- templates

CSS = """
.card { font-family: -apple-system, "Helvetica Neue", Arial, sans-serif; font-size: 22px;
        text-align: center; color: #1d1d1f; background: #fbfbfd; line-height: 1.45; }
.nightMode.card, .night_mode .card { color: #f2f2f7; background: #1c1c1e; }
.fr { font-size: 40px; font-weight: 600; margin: 10px 0 4px; }
.en { font-size: 22px; color: #555; }
.nightMode .en, .night_mode .en { color: #bbb; }
.hint { font-size: 15px; color: #888; margin-top: 6px; }
.ex { margin-top: 18px; font-size: 21px; }
.exen { font-size: 16px; color: #777; }
.note { margin: 16px auto 0; max-width: 560px; font-size: 15px; background: rgba(0,120,255,.08);
        border-radius: 10px; padding: 8px 12px; text-align: left; }
.credits { margin-top: 18px; font-size: 11px; color: #999; }
.btns { margin-top: 14px; }
.btn { display: inline-block; margin: 4px; padding: 8px 14px; border-radius: 999px; cursor: pointer;
       border: 1px solid rgba(0,0,0,.15); font-size: 16px; user-select: none; background: rgba(0,0,0,.03); }
.big { font-size: 56px; cursor: pointer; }
.choice { font-size: 30px; margin: 10px 18px; display: inline-block; }
.right { color: #1a8f3c; font-weight: 700; }
.hidden { display: none; }
"""

JS = r"""
<script>
(function(){
  function list(id){ var el=document.getElementById(id); if(!el) return [];
    return el.textContent.split('|').map(function(s){return s.trim();}).filter(Boolean); }
  function key(){ var el=document.getElementById('fl-key'); return 'fl_seen_'+(el?el.textContent.trim():''); }
  function seen(){ try { return parseInt(localStorage.getItem(key())||'0',10)||0; } catch(e){ return 999; } }
  window.flMark = function(){ try { localStorage.setItem(key(), String(seen()+1)); } catch(e){} };
  window.flPlay = function(id, mode){
    var v=list(id); if(!v.length) return;
    var f;
    if (mode==='first') f=v[0];
    else { var k = (mode==='any') ? v.length : Math.min(v.length, 1+Math.floor(seen()/2));
           f=v[Math.floor(Math.random()*k)]; }
    try { if (window.flAudio) { window.flAudio.pause(); }
          window.flAudio=new Audio(f); window.flAudio.play().catch(function(){}); } catch(e){}
  };
})();
</script>
"""

HIDDEN = """<span id="fl-key" class="hidden">{{Key}}</span>
<div id="fl-v" class="hidden">{{Voices}}</div>
<div id="fl-ex" class="hidden">{{ExampleVoices}}</div>"""

WORD_LISTEN_Q = HIDDEN + JS + """
<div class="hint">Listen. What does it mean?</div>
<div class="big" onclick="flPlay('fl-v','gated')">🔊</div>
<div class="btns"><span class="btn" onclick="flPlay('fl-v','any')">another voice</span></div>
<script>flMark(); setTimeout(function(){ flPlay('fl-v','gated'); }, 250);</script>
"""

WORD_BACK = HIDDEN + JS + """
<div class="fr">{{French}}</div>
<div class="hint">{{Type}}{{#Gender}} · {{Gender}}{{/Gender}}</div>
<div class="en">{{English}}</div>
<div class="btns"><span class="btn" onclick="flPlay('fl-v','any')">🔊 word</span>
{{#Example}}<span class="btn" onclick="flPlay('fl-ex','any')">🔊 sentence</span>{{/Example}}</div>
{{#Example}}<div class="ex">{{Example}}</div><div class="exen">{{ExampleEN}}</div>{{/Example}}
{{#Note}}<div class="note">{{Note}}</div>{{/Note}}
<div class="credits">{{Credits}}</div>
"""

WORD_SAY_Q = HIDDEN + JS + """
<div class="hint">Say it out loud in French</div>
<div class="fr" style="font-size:30px">{{English}}</div>
<div class="hint">{{Type}}{{#Gender}} · {{Gender}}{{/Gender}}</div>
"""

WORD_SAY_A = WORD_BACK.replace('<div class="fr">', '<script>setTimeout(function(){ flPlay(\'fl-v\',\'first\'); }, 200);</script>\n<div class="fr">', 1)

PAIR_HIDDEN = """<span id="fl-key" class="hidden">{{Key}}</span>
<div id="fl-a" class="hidden">{{AVoices}}</div>
<div id="fl-b" class="hidden">{{BVoices}}</div>"""

def pair_q(target: str) -> str:
    tid = "fl-a" if target == "A" else "fl-b"
    return PAIR_HIDDEN + JS + f"""
<div class="hint">{{{{Contrast}}}} — which word do you hear?</div>
<div><span class="choice">{{{{A}}}}</span> or <span class="choice">{{{{B}}}}</span></div>
<div class="big" onclick="flPlay('{tid}','any')">🔊</div>
<script>setTimeout(function(){{ flPlay('{tid}','any'); }}, 250);</script>
"""

def pair_a(target: str) -> str:
    a_cls = "right" if target == "A" else ""
    b_cls = "right" if target == "B" else ""
    return PAIR_HIDDEN + JS + f"""
<div class="hint">{{{{Contrast}}}}</div>
<div><span class="choice {a_cls}">{{{{A}}}}</span> or <span class="choice {b_cls}">{{{{B}}}}</span></div>
<div class="en">{{{{A}}}} = {{{{AEN}}}} · {{{{B}}}} = {{{{BEN}}}}</div>
<div class="btns"><span class="btn" onclick="flPlay('fl-a','any')">🔊 {{{{A}}}}</span>
<span class="btn" onclick="flPlay('fl-b','any')">🔊 {{{{B}}}}</span></div>
{{{{#Note}}}}<div class="note">{{{{Note}}}}</div>{{{{/Note}}}}
<div class="credits">{{{{Credits}}}}</div>
"""

WORD_MODEL = genanki.Model(
    MODEL_WORD_ID, "French Lab Word",
    fields=[{"name": n} for n in ["Key", "French", "English", "Type", "Gender", "Example", "ExampleEN",
                                  "Note", "Unit", "Voices", "ExampleVoices", "Credits"]],
    templates=[
        {"name": "1 Listen", "qfmt": WORD_LISTEN_Q, "afmt": WORD_BACK},
        {"name": "2 Say", "qfmt": WORD_SAY_Q, "afmt": WORD_SAY_A},
    ],
    css=CSS, sort_field_index=1,
)

PAIR_MODEL = genanki.Model(
    MODEL_PAIR_ID, "French Lab Sound Pair",
    fields=[{"name": n} for n in ["Key", "Contrast", "A", "AEN", "B", "BEN", "Note",
                                  "AVoices", "BVoices", "Credits"]],
    templates=[
        {"name": "Hear A", "qfmt": pair_q("A"), "afmt": pair_a("A")},
        {"name": "Hear B", "qfmt": pair_q("B"), "afmt": pair_a("B")},
    ],
    css=CSS, sort_field_index=2,
)


# ----------------------------------------------------------------------------- build

def credits(recs: list[dict]) -> str:
    humans = sorted({r["speaker"] for r in recs if r["source"] == "Lingua Libre"})
    synth = sorted({f'{r["speaker"]} ({r["locale"]})' for r in recs if r["source"] != "Lingua Libre"})
    parts = []
    if humans:
        parts.append("Recordings: " + ", ".join(humans) + " via Lingua Libre, CC BY-SA 4.0")
    if synth:
        parts.append("Mac voices: " + ", ".join(synth))
    return " · ".join(parts)


def gather(text: str, voices: list[dict], index: dict, args, max_tts: int, humans: bool) -> list[dict]:
    """Ordered voices for one text: one clear primary voice, then people, then other Mac voices."""
    say_text = speakable(text)
    tts_recs = []
    for v in voices[:max_tts]:
        r = tts(say_text, v, index)
        if r:
            tts_recs.append(r)
    human_recs = []
    if humans and not args.no_human:
        for term in lookup_terms(text):
            human_recs += human_voices(term, index, args.max_human)
        human_recs = human_recs[: args.max_human]
    # Real people first (the learner finds synthetic voices misleading); Mac voices only as backup.
    return human_recs + tts_recs


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--no-human", action="store_true", help="skip Lingua Libre (offline build)")
    ap.add_argument("--max-human", type=int, default=3, help="max real-person recordings per word (default 3)")
    ap.add_argument("--max-tts", type=int, default=3, help="max Mac voices per word (default 3)")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--list-voices", action="store_true")
    ap.add_argument("--only", choices=["sounds", "core", "mine"], action="append",
                    help="build only these decks (repeatable)")
    args = ap.parse_args()

    CACHE.mkdir(exist_ok=True)
    OUT.mkdir(exist_ok=True)
    voices = mac_french_voices()
    if args.list_voices:
        for v in voices:
            print(f'{v["name"]:<28} {v["locale"]}')
        if not voices:
            print("No French voices found (or not on a Mac).")
        return 0
    if not voices:
        print("Note: no macOS French voices found; cards will only get Lingua Libre recordings.")
    else:
        print("Mac voices:", ", ".join(f'{v["name"]} ({v["locale"]})' for v in voices[: args.max_tts]))
        if not any(v["locale"] == "fr_CA" for v in voices[: args.max_tts]):
            ca = [v for v in voices if v["locale"] == "fr_CA"]
            if ca:  # always include a Québec voice
                voices = voices[: args.max_tts - 1] + ca[:1] + [v for v in voices[args.max_tts - 1:] if v not in ca[:1]]

    index = load_index()
    items: list[dict] = []
    wanted = set(args.only or ["sounds", "core", "mine"])
    package_media: set[str] = set()
    decks = []

    def run_parallel(items, fn):
        with cf.ThreadPoolExecutor(max_workers=args.workers) as ex:
            return list(ex.map(fn, items))

    # --- sound pairs
    if "sounds" in wanted:
        rows = read_csv(DATA / "sound_pairs.csv")
        deck = genanki.Deck(DECK_IDS["sounds"], "French Lab::0 Sounds")
        print(f"Sound pairs: {len(rows)}")
        def do_pair(row):
            a = gather(row["a"], voices, index, args, max_tts=5, humans=True)
            b = gather(row["b"], voices, index, args, max_tts=5, humans=True)
            return row, a, b
        for row, a, b in run_parallel(rows, do_pair):
            package_media.update(deck_audio(r["file"]) for r in a + b)
            items.append({"deck": "sounds", "key": row["key"], "contrast": row["contrast"],
                          "a": row["a"], "a_en": row["a_en"], "b": row["b"], "b_en": row["b_en"],
                          "note": row.get("note", ""), "a_voices": a, "b_voices": b})
            deck.add_note(genanki.Note(
                model=PAIR_MODEL, guid=genanki.guid_for(row["key"]),
                fields=[row["key"], row["contrast"], row["a"], row["a_en"], row["b"], row["b_en"],
                        row.get("note", ""), "|".join(deck_audio(r["file"]) for r in a),
                        "|".join(deck_audio(r["file"]) for r in b), credits(a + b)],
                tags=["french-lab", "sounds"]))
        decks.append(deck)
        save_index(index)

    # --- word decks
    for name, fname, deck_name in [("core", "core_phase1.csv", "French Lab::1 Core"),
                                   ("mine", "my_words.csv", "French Lab::2 My Words")]:
        if name not in wanted:
            continue
        rows = [r for r in read_csv(DATA / fname) if r.get("french")]
        deck = genanki.Deck(DECK_IDS[name], deck_name)
        print(f"{deck_name}: {len(rows)} notes")
        done = [0]
        def do_word(row):
            text = row["french"]
            if re.search(r"…|\.\.\.|\+", text) and row.get("example_fr"):
                text = row["example_fr"]   # template phrases like "j'ai … ans": voice the example instead
            w = gather(text, voices, index, args, max_tts=args.max_tts, humans=True)
            ex = gather(row["example_fr"], voices, index, args, max_tts=2, humans=False) if row.get("example_fr") else []
            done[0] += 1
            if done[0] % 25 == 0:
                print(f"   {done[0]}/{len(rows)}")
            return row, w, ex
        for row, w, ex in run_parallel(rows, do_word):
            package_media.update(deck_audio(r["file"]) for r in w + ex)
            key = row.get("key") or ("my-" + h(row["french"]))
            items.append({"deck": name, "key": key, "french": row["french"], "english": row.get("english", ""),
                          "example": row.get("example_fr", ""), "example_en": row.get("example_en", ""),
                          "unit": row.get("unit", ""), "note": row.get("note", ""), "voices": w, "example_voices": ex})
            unit = row.get("unit", "")
            tags = ["french-lab", name] + ([unit] if unit else []) + ([row["type"]] if row.get("type") else [])
            deck.add_note(genanki.Note(
                model=WORD_MODEL, guid=genanki.guid_for(key),
                fields=[key, row["french"], row.get("english", ""), row.get("type", ""), row.get("gender", ""),
                        row.get("example_fr", ""), row.get("example_en", ""), row.get("note", ""), unit,
                        "|".join(deck_audio(r["file"]) for r in w), "|".join(deck_audio(r["file"]) for r in ex), credits(w + ex)],
                tags=[re.sub(r"\s+", "_", t) for t in tags]))
        decks.append(deck)
        save_index(index)

    (OUT / "items.json").write_text(json.dumps(items, ensure_ascii=False, indent=1), "utf-8")
    pkg = genanki.Package(decks)
    pkg.media_files = sorted(str(CACHE / f) for f in package_media if (CACHE / f).exists())
    out = OUT / "FrenchLab.apkg"
    pkg.write_to_file(str(out))
    n_notes = sum(len(d.notes) for d in decks)
    n_human = sum(1 for r in index["ll"].values() for _ in r)
    print(f"\nDone: {out}  ({n_notes} notes, {len(pkg.media_files)} audio files, "
          f"{n_human} real-person recordings in cache)")
    print("Import it in Anki: File > Import (or double-click the file). Re-importing updates cards safely.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
