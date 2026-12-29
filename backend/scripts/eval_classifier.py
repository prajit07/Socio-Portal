"""How often does the classifier pick the right category on hand-labelled complaints
(app/tests/data/classification_cases.json)?

    python scripts/eval_classifier.py              # the stack as configured in .env (may call the online model)
    python scripts/eval_classifier.py --offline    # the local model and word rules only
"""
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.config import settings  # noqa: E402
from app.services import ai_categorization  # noqa: E402


def evaluate() -> tuple[float, dict, list]:
    cases = json.loads((ROOT / "app/tests/data/classification_cases.json").read_text(encoding="utf-8"))
    per, wrong = defaultdict(lambda: [0, 0]), []
    for c in cases:
        got = ai_categorization._baseline(c["text"][:80], c["text"], None, None).get("category_id")
        per[c["label"]][1] += 1
        if got == c["label"]:
            per[c["label"]][0] += 1
        else:
            wrong.append((c["label"], got, c["text"]))
    total = sum(v[0] for v in per.values()) / len(cases)
    return total, per, wrong


if __name__ == "__main__":
    if "--offline" in sys.argv:
        settings.CLOUDFLARE_AI_API_KEY = settings.OPENROUTER_API_KEY = ""
        settings.LOCAL_MIN_CONFIDENCE = 0.0
    total, per, wrong = evaluate()
    print(f"Overall: {total:.0%} of {sum(v[1] for v in per.values())} cases\n")
    for k, (ok, n) in sorted(per.items()):
        print(f"  {k:22} {ok}/{n}")
    print("\nWrong:")
    for want, got, text in wrong:
        print(f"  wanted {want}, got {got}: {text[:70]}")
