import re

from app.drift.remap import FieldMapping, RemapOutput
from app.drift.remap_eval import quarantined_cases, run


class ReadsTruth:
    """Fake LLM that recovers the right label from the prompt's observed lines via the ground truth."""

    model = "fake"

    def __init__(self, swap=None):
        self.swap = swap  # (field_a, field_b) to exchange, simulating a plausible mistake
        self.truth = {}

    def complete(self, system, user):
        maps = [FieldMapping(field=f, label=lbl, confidence=0.9, reason="t") for f, lbl in self.truth.items()]
        if self.swap:
            a, b = self.swap
            la, lb = self.truth[a], self.truth[b]
            maps = [FieldMapping(field=m.field, label={a: lb, b: la}.get(m.field, m.label), confidence=0.9, reason="t")
                    for m in maps]
        return RemapOutput(mappings=maps, summary="t")


def _run(tmp_path, llm):
    from app.drift import remap_eval
    real = remap_eval.evaluate_case

    def with_truth(key, doc, drift, base, _llm):
        llm.truth = remap_eval.true_labels(doc)
        return real(key, doc, drift, base, llm)

    remap_eval.evaluate_case = with_truth
    try:
        return run(llm, 6, tmp_path / "e.jsonl", doc_types=["invoice"])
    finally:
        remap_eval.evaluate_case = real


def test_correct_proposals_are_accepted(tmp_path):
    s = _run(tmp_path, ReadsTruth())
    assert s["documents"] == 6
    assert s["outcomes"] == {"accepted": 6}
    assert s["field_accuracy_pct"] == 100.0


def test_swapped_amounts_are_caught_by_release_checks(tmp_path):
    s = _run(tmp_path, ReadsTruth(swap=("tax", "total_amount")))
    assert s["outcomes"].get("caught") == 6
    assert s["wrong_patch_caught_by_release_checks_pct"] == 100.0


def test_sample_spreads_over_scenarios():
    _, picked = quarantined_cases("invoice", 8)
    assert len({d.scenario for d, _ in picked}) >= 6
