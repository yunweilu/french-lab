#!/usr/bin/env python3
"""Show a French verb's conjugation (uses verbecc, github.com/bretttolbert/verbecc).

  .venv/bin/python tools/conjugate.py aller            # présent, passé composé, imparfait, futur
  .venv/bin/python tools/conjugate.py finir --all      # every tense
"""
import json
import logging
import sys

logging.disable(logging.INFO)

def conjugate(verb: str) -> dict:
    try:
        from verbecc import CompleteConjugator           # verbecc >= 2
        res = CompleteConjugator("fr").conjugate(verb)
    except ImportError:
        from verbecc import Conjugator                   # verbecc 1.x
        res = Conjugator(lang="fr").conjugate(verb)
    return res if isinstance(res, dict) else json.loads(str(res))

def forms(entries) -> list[str]:
    out = []
    for e in entries:
        if isinstance(e, str):
            out.append(e)
        elif isinstance(e, dict):
            c = e.get("c") or []
            if c and c[0] not in out:
                out.append(c[0])
    return out

def main():
    if len(sys.argv) < 2:
        print(__doc__); return
    verb, show_all = sys.argv[1], "--all" in sys.argv
    moods = conjugate(verb)["moods"]
    wanted = {("indicatif", "présent"), ("indicatif", "passé-composé"), ("indicatif", "imparfait"),
              ("indicatif", "futur-simple"), ("conditionnel", "présent"), ("subjonctif", "présent")}
    for mood, tenses in moods.items():
        for tense, entries in tenses.items():
            if show_all or (mood, tense) in wanted:
                f = forms(entries)
                if f:
                    print(f"{mood} · {tense}: " + ", ".join(f))

if __name__ == "__main__":
    main()
