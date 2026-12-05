"""Pronunciation analysis for French Lab.

Three independent checks, each built on open-source projects:

1. Intelligibility: faster-whisper (OpenAI Whisper, CTranslate2) transcribes your recording;
   we compare the words it heard with the target text.
2. Sound match: MFCCs (a Fourier-based description of the sound's spectrum, via librosa)
   aligned with dynamic time warping (DTW) against every native reference voice.
   Your distance is judged against how far the native voices are from EACH OTHER,
   so you are never asked to copy one particular person.
3. Melody and vowels: pitch contour (librosa pYIN) and vowel formants F1/F2
   (Praat via praat-parselmouth). For sound pairs (rue / roue) we check which of
   the two words your recording is closer to.
"""
from __future__ import annotations

import os
import re
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

import numpy as np

SR = 16000


# ----------------------------------------------------------------------------- audio io

def load_audio(path: str | Path) -> np.ndarray:
    """Decode any format the browser or Anki produced (webm/opus, mp4/aac, m4a, wav) to 16 kHz mono."""
    import av
    with av.open(str(path)) as container:
        stream = next(s for s in container.streams if s.type == "audio")
        resampler = av.AudioResampler(format="flt", layout="mono", rate=SR)
        chunks = []
        for frame in container.decode(stream):
            for out in resampler.resample(frame):
                chunks.append(out.to_ndarray().reshape(-1))
        for out in resampler.resample(None):
            chunks.append(out.to_ndarray().reshape(-1))
    y = np.concatenate(chunks) if chunks else np.zeros(1, dtype=np.float32)
    return y.astype(np.float32)


def trim(y: np.ndarray) -> np.ndarray:
    import librosa
    if y.size < SR // 20:
        return y
    yt, _ = librosa.effects.trim(y, top_db=30)
    return yt if yt.size > SR // 20 else y


# ----------------------------------------------------------------------------- 1. whisper

@lru_cache(maxsize=1)
def _whisper():
    from faster_whisper import WhisperModel
    name = os.environ.get("FL_WHISPER_MODEL", "small")
    return WhisperModel(name, device="cpu", compute_type="int8")


def norm_words(text: str) -> list[str]:
    t = unicodedata.normalize("NFC", text.lower()).replace("’", "'")
    t = re.sub(r"[^\w'\s-]", " ", t)
    return [w for w in re.split(r"[\s-]+", t) if w]


def transcribe(y: np.ndarray, target: str) -> dict:
    try:
        model = _whisper()
    except Exception as e:  # model not downloaded / no network
        return {"ok": False, "error": f"Whisper unavailable: {e.__class__.__name__}"}
    segments, _ = model.transcribe(y, language="fr", beam_size=5, temperature=0.0,
                                   condition_on_previous_text=False, word_timestamps=True,
                                   vad_filter=True)
    words = []
    text = ""
    for seg in segments:
        text += seg.text
        for w in seg.words or []:
            words.append({"w": w.word.strip(), "start": round(w.start, 2), "end": round(w.end, 2),
                          "p": round(w.probability, 2)})
    junk = ("amara.org", "sous-titres", "sous-titrage", "merci d'avoir regardé", "abonnez-vous")
    if not text.strip() or any(j in text.lower() for j in junk):
        return {"ok": True, "text": "", "words": [], "match": 0.0, "diff": [], "no_speech": True}
    heard, want = norm_words(text), norm_words(target)
    sm = SequenceMatcher(a=want, b=heard)
    match = sm.ratio() if want else 0.0
    diff = []
    for op, a0, a1, b0, b1 in sm.get_opcodes():
        diff.append({"op": op, "target": " ".join(want[a0:a1]), "heard": " ".join(heard[b0:b1])})
    return {"ok": True, "text": text.strip(), "words": words, "match": round(match, 3), "diff": diff}


# ----------------------------------------------------------------------------- 2. MFCC + DTW

def mfcc_features(y: np.ndarray) -> np.ndarray:
    import librosa
    m = librosa.feature.mfcc(y=y, sr=SR, n_mfcc=13, n_fft=400, hop_length=160)
    d = librosa.feature.delta(m)
    f = np.vstack([m[1:], d[1:]])           # drop c0 (loudness)
    f = (f - f.mean(axis=1, keepdims=True)) / (f.std(axis=1, keepdims=True) + 1e-6)  # CMVN: removes voice/mic colour
    return f


def dtw_cost(a: np.ndarray, b: np.ndarray) -> tuple[float, np.ndarray, np.ndarray]:
    """Average per-step distance along the best alignment, plus the path and local costs."""
    import librosa
    D, wp = librosa.sequence.dtw(X=a, Y=b, metric="euclidean")
    wp = wp[::-1]
    local = np.linalg.norm(a[:, wp[:, 0]] - b[:, wp[:, 1]], axis=0)
    return float(D[-1, -1] / len(wp)), wp, local


def sound_match(you: np.ndarray, refs: list[np.ndarray]) -> dict:
    fy = mfcc_features(you)
    fr = [mfcc_features(r) for r in refs]
    costs = [dtw_cost(fy, f)[0] for f in fr]
    best = int(np.argmin(costs))
    # Native spread: how different the reference speakers are from each other.
    pair = [dtw_cost(fr[i], fr[j])[0] for i in range(len(fr)) for j in range(i + 1, len(fr))]
    native = float(np.median(pair)) if pair else 2.6   # fallback: typical cross-speaker cost
    gap = max(0.0, costs[best] - native)
    score = int(round(100 * np.exp(-gap / max(native, 1e-3) * 1.5)))
    # Where along YOUR recording the match is worst (for "check this part" feedback).
    _, wp, local = dtw_cost(fy, fr[best])
    n = fy.shape[1]
    per_frame = np.zeros(n)
    counts = np.zeros(n)
    for (i, _), c in zip(wp, local):
        per_frame[i] += c
        counts[i] += 1
    per_frame = per_frame / np.maximum(counts, 1)
    win = max(5, n // 6)
    smooth = np.convolve(per_frame, np.ones(win) / win, mode="same")
    worst_t = float(np.argmax(smooth) * 160 / SR)
    return {"score": score, "you_vs_best": round(costs[best], 3), "native_spread": round(native, 3),
            "best_ref": best, "costs": [round(c, 3) for c in costs], "worst_time": round(worst_t, 2)}


# ----------------------------------------------------------------------------- 3. pitch + formants

def pitch_contour(y: np.ndarray, points: int = 60) -> list[float | None]:
    """Pitch in semitones relative to the speaker's own median (so men, women and kids compare)."""
    import librosa
    f0, voiced, _ = librosa.pyin(y, fmin=65, fmax=450, sr=SR, frame_length=1024, hop_length=160)
    f0 = np.where(voiced, f0, np.nan)
    if np.all(np.isnan(f0)):
        return [None] * points
    st = 12 * np.log2(f0 / np.nanmedian(f0))
    idx = np.linspace(0, len(st) - 1, points).astype(int)
    return [None if np.isnan(st[i]) else round(float(st[i]), 2) for i in idx]


def vowel_formants(y: np.ndarray) -> dict | None:
    """F1/F2 at the loudest voiced stretch, which for a short word is its main vowel."""
    try:
        import parselmouth
    except Exception:
        return None
    snd = parselmouth.Sound(y.astype(np.float64), sampling_frequency=SR)
    pitch = snd.to_pitch()
    inten = snd.to_intensity()
    times = inten.xs()
    vals = inten.values[0]
    voiced = [(t, v) for t, v in zip(times, vals) if pitch.get_value_at_time(t) == pitch.get_value_at_time(t)]
    if not voiced:
        return None
    t_peak = max(voiced, key=lambda tv: tv[1])[0]
    form = snd.to_formant_burg(max_number_of_formants=5, maximum_formant=5500)
    f1s, f2s = [], []
    for dt in np.linspace(-0.03, 0.03, 7):
        f1 = form.get_value_at_time(1, t_peak + dt)
        f2 = form.get_value_at_time(2, t_peak + dt)
        if f1 == f1 and f2 == f2:
            f1s.append(f1)
            f2s.append(f2)
    if not f1s:
        return None
    return {"F1": round(float(np.median(f1s))), "F2": round(float(np.median(f2s))), "t": round(t_peak, 2)}


def closer_to(you: np.ndarray, refs_a: list[np.ndarray], refs_b: list[np.ndarray]) -> dict:
    """For minimal pairs: is your recording closer to word A or word B? (MFCC-DTW + formant vote)"""
    fy = mfcc_features(you)
    da = min(dtw_cost(fy, mfcc_features(r))[0] for r in refs_a)
    db = min(dtw_cost(fy, mfcc_features(r))[0] for r in refs_b)
    out = {"mfcc_a": round(da, 3), "mfcc_b": round(db, 3), "mfcc_vote": "A" if da < db else "B"}
    fyv = vowel_formants(you)
    fa = [f for f in (vowel_formants(r) for r in refs_a) if f]
    fb = [f for f in (vowel_formants(r) for r in refs_b) if f]
    if fyv and fa and fb:
        def dist(f, group):
            return min(np.hypot(np.log(f["F1"] / g["F1"]), np.log(f["F2"] / g["F2"])) for g in group)
        va, vb = dist(fyv, fa), dist(fyv, fb)
        out.update({"you_formants": fyv, "a_formants": fa, "b_formants": fb,
                    "formant_vote": "A" if va < vb else "B"})
    votes = [out.get("mfcc_vote"), out.get("formant_vote")]
    votes = [v for v in votes if v]
    out["verdict"] = max(set(votes), key=votes.count) if votes else None
    out["confident"] = len(set(votes)) == 1
    return out


# ----------------------------------------------------------------------------- feedback

def feedback(result: dict) -> list[str]:
    tips = []
    tr = result.get("transcript") or {}
    if tr.get("no_speech"):
        return ["I couldn't hear speech in that recording. Press Record, wait a moment, then speak clearly."]
    if tr.get("ok"):
        m = tr["match"]
        if m >= 0.95:
            tips.append("Whisper understood exactly what you meant to say.")
        elif m >= 0.6:
            wrong = [d for d in tr["diff"] if d["op"] != "equal"]
            for d in wrong[:2]:
                if d["target"] and d["heard"]:
                    tips.append(f"« {d['target']} » was heard as « {d['heard']} ».")
                elif d["target"]:
                    tips.append(f"« {d['target']} » was not heard. Say it more clearly.")
        else:
            tips.append(f"Whisper heard « {tr['text']} ». Listen again and copy the rhythm, slowly.")
    sm = result.get("sound") or {}
    if sm and not result.get("enough_humans"):
        tips.append("Sound-match score hidden: this word has fewer than 2 real-person recordings to compare with yet.")
        sm = {}
    if sm:
        s = sm["score"]
        if s >= 85:
            tips.append("Your sound is within the range of the native voices.")
        elif s >= 60:
            tips.append(f"Close. The part around {sm['worst_time']} s differs most from the natives.")
        else:
            tips.append(f"Quite different from the natives, especially around {sm['worst_time']} s. "
                        "Listen to two different voices, then shadow them.")
    pair = result.get("pair")
    if pair and pair.get("verdict"):
        want = result.get("target_side")
        if pair["verdict"] == want:
            tips.append("Your vowel lands on the right word" + ("." if pair["confident"] else " (signals mixed)."))
        else:
            tips.append("Your vowel sounds closer to the OTHER word of the pair. "
                        + (result.get("pair_hint") or ""))
    return tips
