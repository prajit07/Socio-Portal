"""A floor under the classifier: hand-labelled complaints must keep being sorted into the right category."""
from app.services.classifier_eval import evaluate


def test_offline_classifier_keeps_its_accuracy_on_the_labelled_cases():
    """The local model and word rules alone (no online model). The online model, when configured, lifts this
    from about 70% to about 95% on these cases; run `python scripts/eval_classifier.py` to see both."""
    r = evaluate(offline=True)
    assert r["accuracy"] >= 0.65, f"accuracy fell to {r['accuracy']:.0%}: {r['wrong'][:5]}"
