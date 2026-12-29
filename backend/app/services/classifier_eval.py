"""Score the category classifier on hand-labelled complaints (app/ml/classification_cases.json)."""
import json
import threading
import time
from collections import defaultdict
from pathlib import Path

CASES = Path(__file__).resolve().parents[1] / "ml" / "classification_cases.json"
_cache: dict = {}


def evaluate(offline: bool = False) -> dict:
    """{accuracy, total, per_category: {id: [right, n]}, wrong: [(wanted, got, text)]}.

    offline=True uses only the local model and the word rules (no online model, no confidence cut-off).
    Nothing global is changed, so scoring can run while the site is handling real reports.
    """
    from app.services import ai_categorization, local_classifier

    def pick(text: str):
        if not offline:
            return ai_categorization._baseline(text[:80], text, None, None).get("category_id")
        local = local_classifier.predict(text[:80], text, None, min_confidence=0.0)
        return local[0] if local else ai_categorization._heuristic(text[:80], text, None, None).get("category_id")

    cases = json.loads(CASES.read_text(encoding="utf-8"))
    per, wrong = defaultdict(lambda: [0, 0]), []
    for c in cases:
        got = pick(c["text"])
        per[c["label"]][1] += 1
        if got == c["label"]:
            per[c["label"]][0] += 1
        else:
            wrong.append((c["label"], got, c["text"]))
    return {"accuracy": sum(v[0] for v in per.values()) / len(cases), "total": len(cases),
            "per_category": dict(per), "wrong": wrong}


_running: set = set()


def peek(offline: bool, ttl: int = 3600):
    """The saved score if there is a fresh one. Otherwise start measuring in the background and return None:
    with the online model on, scoring takes a minute and must not hold up a page."""
    hit = _cache.get(offline)
    if hit and hit[0] > time.monotonic():
        return hit[1]
    if offline not in _running:
        _running.add(offline)

        def work():
            try:
                _cache[offline] = (time.monotonic() + ttl, evaluate(offline))
            finally:
                _running.discard(offline)

        threading.Thread(target=work, daemon=True).start()
    return None
