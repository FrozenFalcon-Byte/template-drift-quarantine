import random

import pytest

from app.drift.corpus import SCENARIOS, generate, inject_drift, make_corpus, parse
from app.drift.doctypes import DOC_TYPES
from app.drift.extract import extract
from app.drift.fingerprint import fingerprint, learn_baseline
from app.drift.scorer import calibrate, score
from app.drift.values import detect_kind, normalize, shape


@pytest.mark.parametrize("value,kind", [
    ("2026-03-14", "date"), ("14 Mar 2026", "date"), ("1,463.20", "money"), ("₹1,463.20", "money"),
    ("42", "int"), ("INR", "code"), ("INV-20431", "id"), ("Orion Traders", "text"),
])
def test_detect_kind(value, kind):
    assert detect_kind(value) == kind


def test_shape_ignores_magnitude():
    assert shape("1,463.20") == shape("12,240.00") == shape("463.20")
    assert shape("2026-03-14") != shape("14 Mar 2026")


def test_normalize_money_and_dates():
    assert normalize("₹1,463.20", "money") == normalize("1,463.20", "money") == "1463.20"
    assert normalize("14 Mar 2026", "date") == "2026-03-14"


def test_render_parse_roundtrip():
    doc = generate("invoice", random.Random(1))
    parsed = parse(doc.render())
    assert [name for name, _ in parsed.sections] == [s.name for s in doc.sections]


@pytest.mark.parametrize("doc_type", list(DOC_TYPES))
def test_clean_extraction_is_exact(doc_type):
    for doc in make_corpus(doc_type, 50, seed=3):
        ex = extract(doc.render(), doc_type)
        assert ex.values() == doc.truth


def test_relabel_insert_produces_confident_wrong_value():
    """The failure mode the system exists for: a plausible, high-confidence wrong value."""
    rng = random.Random(2)
    doc = inject_drift(generate("invoice", rng), "relabel_insert", rng)
    ex = extract(doc.render(), "invoice")
    wrong = [f for f in ex.fields.values() if f.normalized is not None and f.normalized != doc.truth[f.name]]
    assert wrong
    assert any(f.confidence >= 0.8 for f in wrong)


@pytest.fixture(scope="module")
def invoice_baseline():
    base = learn_baseline([extract(d.render(), "invoice") for d in make_corpus("invoice", 200)])
    held = [score(fingerprint(extract(d.render(), "invoice")), base).score for d in make_corpus("invoice", 100, seed=1)]
    return base, calibrate(held)


def test_baseline_records_schema(invoice_baseline):
    base, _ = invoice_baseline
    assert base["fields"]["total_amount"]["labels"] == {"Total": 1.0}
    assert base["fields"]["total_amount"]["kinds"] == {"money": 1.0}
    assert 0.1 < base["fields"]["po_number"]["null_rate"] < 0.4
    assert base["section_order"] == ["Invoice Details", "Bill To", "Totals"]


def test_clean_documents_score_below_threshold(invoice_baseline):
    base, threshold = invoice_baseline
    for d in make_corpus("invoice", 200, seed=9):
        assert not score(fingerprint(extract(d.render(), "invoice")), base, threshold).drifted


@pytest.mark.parametrize("scenario", [s for s in SCENARIOS if s not in ("append_extra", "label_reuse")])
def test_structural_drift_is_flagged(invoice_baseline, scenario):
    base, threshold = invoice_baseline
    rng = random.Random(scenario)
    for _ in range(20):
        doc = inject_drift(generate("invoice", rng), scenario, rng)
        s = score(fingerprint(extract(doc.render(), "invoice")), base, threshold)
        assert s.drifted, (scenario, doc.drift, s)


def test_scorer_uses_no_layout_geometry(invoice_baseline):
    """Guardrail: the fingerprint holds text/schema features only."""
    base, _ = invoice_baseline
    doc = generate("invoice", random.Random(0))
    fp = fingerprint(extract(doc.render(), "invoice"))
    banned = {"bbox", "x", "y", "width", "height", "font", "page", "pixel"}
    keys = set(fp) | {k for f in fp["fields"].values() for k in f} | set(base) | {k for f in base["fields"].values() for k in f}
    assert not keys & banned


def test_baseline_learns_value_invariants(invoice_baseline):
    base, _ = invoice_baseline
    invs = {(i["type"], tuple(i["fields"])) for i in base["invariants"]}
    assert ("sum", ("subtotal", "tax", "total_amount")) in invs
    assert ("before", ("invoice_date", "due_date")) in invs


def _reused(field: str, seed: int):
    """A label_reuse document whose reused label belongs to `field`."""
    rng = random.Random(seed)
    while True:
        doc = inject_drift(generate("invoice", rng), "label_reuse", rng)
        ex = extract(doc.render(), "invoice")
        if ex.fields[field].normalized not in (None, doc.truth[field]):
            return ex


@pytest.mark.parametrize("field", ["total_amount", "tax", "subtotal", "invoice_number", "customer_id"])
def test_label_reuse_with_confident_wrong_value_is_flagged(invoice_baseline, field):
    """The old label now holds another value; the extractor reads it at full confidence."""
    base, threshold = invoice_baseline
    for seed in range(10):
        ex = _reused(field, seed)
        assert ex.fields[field].confidence >= 0.95
        assert score(fingerprint(ex), base, threshold).drifted
