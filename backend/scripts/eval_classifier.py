"""How often does the classifier pick the right category on hand-labelled complaints
(app/ml/classification_cases.json)?

    python scripts/eval_classifier.py              # the stack as configured in .env (may call the online model)
    python scripts/eval_classifier.py --offline    # the local model and word rules only
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.classifier_eval import evaluate  # noqa: E402

if __name__ == "__main__":
    r = evaluate(offline="--offline" in sys.argv)
    print(f"Overall: {r['accuracy']:.0%} of {r['total']} cases\n")
    for k, (ok, n) in sorted(r["per_category"].items()):
        print(f"  {k:22} {ok}/{n}")
    print("\nWrong:")
    for want, got, text in r["wrong"]:
        print(f"  wanted {want}, got {got}: {text[:70]}")
