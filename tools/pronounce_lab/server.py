#!/usr/bin/env python3
"""French Lab · Pronunciation Lab (local web app).

Listen to many voices, record yourself, get feedback. Runs only on your Mac:
http://127.0.0.1:5057  (start it with ./pronounce.sh)

Every attempt is saved to practice/results.jsonl so the /learnfrench tutor can see
which sounds and words need work.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import threading
import traceback
from functools import lru_cache
from pathlib import Path

from flask import Flask, jsonify, request, send_from_directory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE.parent))
import analysis as A  # noqa: E402
from build_deck import speakable  # noqa: E402

CACHE = ROOT / "audio_cache"
ITEMS = ROOT / "output" / "items.json"
PRACTICE = ROOT / "practice"
RESULTS = PRACTICE / "results.jsonl"
PRACTICE.mkdir(exist_ok=True)

app = Flask(__name__, static_folder=None)
lock = threading.Lock()


def load_items() -> list[dict]:
    if not ITEMS.exists():
        return []
    return json.loads(ITEMS.read_text("utf-8"))


@lru_cache(maxsize=512)
def ref_audio(fname: str):
    return A.trim(A.load_audio(CACHE / fname))


def history(limit: int = 2000) -> list[dict]:
    if not RESULTS.exists():
        return []
    lines = RESULTS.read_text("utf-8").splitlines()[-limit:]
    out = []
    for ln in lines:
        try:
            out.append(json.loads(ln))
        except Exception:
            pass
    return out


def side_key(item, mode):
    return mode if mode in ("A", "B") else "A"


@app.get("/")
def index():
    return send_from_directory(HERE, "index.html")


@app.get("/audio/<path:fname>")
def audio(fname):
    return send_from_directory(CACHE, fname)


@app.get("/rec/<path:fname>")
def rec(fname):
    return send_from_directory(PRACTICE / "recordings", fname)


@app.get("/api/items")
def api_items():
    items = load_items()
    best: dict[str, dict] = {}
    for r in history():
        k = r.get("key")
        if not k:
            continue
        b = best.setdefault(k, {"tries": 0, "last": None})
        b["tries"] += 1
        b["last"] = r.get("overall")
    return jsonify({"items": items, "stats": best})


@app.get("/api/history")
def api_history():
    return jsonify(history(100)[::-1])


@app.post("/api/analyze")
def api_analyze():
    try:
        key = request.form["key"]
        mode = request.form.get("mode", "word")        # word | example | A | B
        item = next((i for i in load_items() if i["key"] == key), None)
        if not item:
            return jsonify({"error": "unknown item"}), 400
        blob = request.files["audio"]
        day = dt.date.today().isoformat()
        folder = PRACTICE / "recordings" / day
        folder.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now().strftime("%H%M%S")
        ext = ".webm" if "webm" in (blob.mimetype or "") else ".m4a" if "mp4" in (blob.mimetype or "") else ".bin"
        path = folder / f"{key}-{mode}-{stamp}{ext}"
        blob.save(path)

        you = A.trim(A.load_audio(path))
        result: dict = {"time": dt.datetime.now().isoformat(timespec="seconds"), "key": key, "mode": mode,
                        "recording": f"{day}/{path.name}", "seconds": round(len(you) / A.SR, 2)}
        if item["deck"] == "sounds":
            side = mode if mode in ("A", "B") else "A"
            target = item["a"] if side == "A" else item["b"]
            refs = [r["file"] for r in item["a_voices" if side == "A" else "b_voices"]]
            other = [r["file"] for r in item["b_voices" if side == "A" else "a_voices"]]
            result.update({"target": target, "target_side": side, "pair_hint": item.get("note", "")})
        else:
            use_example = mode == "example" and item.get("example")
            target = item["example"] if use_example else item["french"]
            refs = [r["file"] for r in item["example_voices" if use_example else "voices"]]
            other = []
            result["target"] = target
        refs = [f for f in refs if (CACHE / f).exists()]
        all_v = item.get("a_voices" if side_key(item, mode) == "A" else "b_voices") if item["deck"] == "sounds" else item.get("example_voices" if mode == "example" and item.get("example") else "voices")
        humans = [r["file"] for r in (all_v or []) if r.get("source") == "Lingua Libre" and (CACHE / r["file"]).exists()]
        result["enough_humans"] = len(humans) >= 2
        if humans:
            refs = humans
        result["transcript"] = A.transcribe(you, speakable(target))
        if refs:
            ref_y = [ref_audio(f) for f in refs]
            result["sound"] = A.sound_match(you, ref_y)
            best = result["sound"]["best_ref"]
            result["best_ref_file"] = refs[best]
            result["pitch_you"] = A.pitch_contour(you)
            result["pitch_ref"] = A.pitch_contour(ref_y[best])
            if not result["enough_humans"]:
                result["sound_hidden"] = result.pop("sound")
            other = [f for f in other if (CACHE / f).exists()]
            if other:
                result["pair"] = A.closer_to(you, ref_y, [ref_audio(f) for f in other])
                result["pair"]["verdict"] = {"A": "target", "B": "other"}.get(result["pair"]["verdict"])
                result["target_side"] = "target"
        # one overall number for history: average of what we could measure
        parts = []
        if result["transcript"].get("ok"):
            parts.append(100 * result["transcript"]["match"])
        if result.get("sound") and result.get("enough_humans"):
            parts.append(result["sound"]["score"])
        if result.get("pair"):
            parts.append(100 if result["pair"].get("verdict") == "target" else 0)
        result["overall"] = int(round(sum(parts) / len(parts))) if parts else None
        result["tips"] = A.feedback(result)
        slim = {k: v for k, v in result.items() if k not in ("pitch_you", "pitch_ref")}
        with lock, RESULTS.open("a", encoding="utf-8") as f:
            f.write(json.dumps(slim, ensure_ascii=False) + "\n")
        return jsonify(result)
    except Exception as e:
        traceback.print_exc()
        return jsonify({"error": f"{e.__class__.__name__}: {e}"}), 500


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 5057
    print(f"Pronunciation Lab running at http://127.0.0.1:{port}  (Ctrl+C to stop)")
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
