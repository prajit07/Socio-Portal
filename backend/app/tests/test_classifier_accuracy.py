"""A floor under the classifier: hand-labelled complaints must keep being sorted into the right category."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

from eval_classifier import evaluate  # noqa: E402


def test_offline_classifier_keeps_its_accuracy_on_the_labelled_cases(monkeypatch):
    """The local model and word rules alone (no online model). The online model, when configured, lifts this
    from about 70% to about 95% on these cases; run `python scripts/eval_classifier.py` to see both."""
    from app.core.config import settings

    monkeypatch.setattr(settings, "LOCAL_MIN_CONFIDENCE", 0.0)
    total, per, wrong = evaluate()
    assert total >= 0.65, f"accuracy fell to {total:.0%}: {wrong[:5]}"
