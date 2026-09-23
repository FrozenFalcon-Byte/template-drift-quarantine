import random

import pytest
from sqlalchemy import select

from app.db import Baseline, DocState, DownstreamRecord, make_sessionmaker
from app.drift.corpus import Document, generate, inject_drift, make_corpus
from app.drift.gate import GateError, Pipeline, QuarantineViolation
from app.drift.remap import FieldMapping, GraphProposer, RemapContext, RemapOutput


class TruthLLM:
    """Stands in for Claude: answers from a document's ground truth.

    `bad_first` makes the first answer point at a label that isn't in the
    document, to exercise the graph's validate -> retry loop.
    """

    model = "fake-truth"

    def __init__(self, doc: Document, bad_first: bool = False) -> None:
        self.doc, self.bad_first, self.calls, self.prompts = doc, bad_first, 0, []

    def complete(self, system: str, user: str) -> RemapOutput:
        self.calls += 1
        self.prompts.append(user)
        where = {line.field: line.label for s in self.doc.sections for line in s.lines if line.field}
        maps = [FieldMapping(field=f.name, label=where.get(f.name), confidence=0.9, reason="truth")
                for f in self.doc.spec.fields]
        if self.bad_first and self.calls == 1:
            maps[0] = FieldMapping(field=maps[0].field, label="Not A Label", confidence=0.9, reason="bad")
        return RemapOutput(mappings=maps, summary="test")


@pytest.fixture
def session():
    with make_sessionmaker("sqlite:///:memory:")() as s:
        yield s


def learned(session, doc_type="invoice") -> Pipeline:
    p = Pipeline(session)
    p.learn(doc_type, [d.render() for d in make_corpus(doc_type, 200)])
    return p


def drifted(doc_type="invoice", scenario="relabel_insert", seed=7) -> Document:
    rng = random.Random(seed)
    return inject_drift(generate(doc_type, rng), scenario, rng)


def delivered(session) -> dict[str, DownstreamRecord]:
    return {r.document_id: r for r in session.scalars(select(DownstreamRecord))}


def test_clean_documents_pass_and_are_delivered(session):
    p = learned(session)
    docs = [p.ingest("invoice", d.render()) for d in make_corpus("invoice", 30, seed=5)]
    assert all(d.state is DocState.PASSED for d in docs)
    assert set(delivered(session)) == {d.id for d in docs}


def test_drifted_document_is_held_back(session):
    p = learned(session)
    src = drifted()
    doc = p.ingest("invoice", src.render())
    assert doc.state is DocState.QUARANTINED
    assert doc.id not in delivered(session)
    assert doc.drift["reasons"]


def test_gate_refuses_to_deliver_quarantined(session):
    p = learned(session)
    doc = p.ingest("invoice", drifted().render())
    with pytest.raises(QuarantineViolation):
        p._deliver(doc, {}, via="pass")


def test_approved_remap_releases_with_correct_values(session):
    p = learned(session)
    src = drifted()
    doc = p.ingest("invoice", src.render())
    wrong_before = {n: f["normalized"] for n, f in doc.extraction["fields"].items()} != src.truth
    assert wrong_before, "scenario should have produced a silent error without the gate"

    p.proposer = GraphProposer(TruthLLM(src))
    proposal = p.propose(doc.id)
    doc = p.decide(proposal.id, "approve", reviewer="tester")

    assert doc.state is DocState.RELEASED
    assert delivered(session)[doc.id].values == src.truth
    assert delivered(session)[doc.id].via == "release"


def test_edit_overrides_a_proposed_label(session):
    p = learned(session)
    src = drifted()
    doc = p.ingest("invoice", src.render())
    p.proposer = GraphProposer(TruthLLM(src))
    proposal = p.propose(doc.id)
    doc = p.decide(proposal.id, "edit", reviewer="tester", edits={"po_number": None})
    assert doc.patch["po_number"] is None
    assert delivered(session)[doc.id].values["po_number"] is None
    assert proposal.status == "edited"


def test_reject_never_delivers(session):
    p = learned(session)
    src = drifted()
    doc = p.ingest("invoice", src.render())
    p.proposer = GraphProposer(TruthLLM(src))
    doc = p.decide(p.propose(doc.id).id, "reject", reviewer="tester")
    assert doc.state is DocState.REJECTED
    assert doc.id not in delivered(session)
    with pytest.raises(GateError):
        p.propose(doc.id)


def test_patch_cannot_point_at_labels_outside_the_document(session):
    p = learned(session)
    src = drifted()
    doc = p.ingest("invoice", src.render())
    p.proposer = GraphProposer(TruthLLM(src))
    proposal = p.propose(doc.id)
    with pytest.raises(GateError):
        p.decide(proposal.id, "edit", reviewer="tester", edits={"total_amount": "Invented Label"})


def test_graph_retries_invalid_output():
    src = drifted()
    llm = TruthLLM(src, bad_first=True)
    ctx = RemapContext.build("invoice", _baseline_fp(), src.render(), {"reasons": []})
    result = GraphProposer(llm).propose(ctx)
    assert llm.calls == 2
    assert "does not appear in the document" in llm.prompts[1]
    assert result.warnings == []


def test_remaps_are_one_off(session):
    """Guardrail: an approved patch is never reused for another document."""
    p = learned(session)
    first, second = drifted(seed=11), drifted(seed=11)
    second.issuer = "Someone Else"
    base_before = session.scalar(select(Baseline)).fingerprint

    doc2 = p.ingest("invoice", second.render())
    ctx_before = RemapContext.build("invoice", base_before, doc2.text, doc2.drift)

    doc1 = p.ingest("invoice", first.render())
    p.proposer = GraphProposer(TruthLLM(first))
    p.decide(p.propose(doc1.id).id, "approve", reviewer="tester")

    # Same layout change, but the second document stays quarantined and its
    # remap context is built from scratch: nothing from the first approval.
    session.refresh(doc2)
    assert doc2.state is DocState.QUARANTINED and doc2.patch is None
    assert session.scalar(select(Baseline)).fingerprint == base_before
    ctx_after = RemapContext.build("invoice", session.scalar(select(Baseline)).fingerprint, doc2.text, doc2.drift)
    assert ctx_after == ctx_before
    # A newly ingested copy of the same drifted layout is quarantined again.
    assert p.ingest("invoice", first.render()).state is DocState.QUARANTINED


def _baseline_fp():
    from app.drift.extract import extract
    from app.drift.fingerprint import learn_baseline

    return learn_baseline([extract(d.render(), "invoice") for d in make_corpus("invoice", 50)])


def _swap_totals(src: Document) -> dict[str, str]:
    """Edits that put the tax label on total_amount and vice versa: a plausible wrong remap."""
    where = {line.field: line.label for s in src.sections for line in s.lines if line.field}
    return {"total_amount": where["tax"], "tax": where["total_amount"]}


def test_wrong_remap_is_blocked_at_release(session):
    from app.db import AuditEvent
    from app.drift.gate import ReleaseBlocked

    p = learned(session)
    src = drifted()
    doc = p.ingest("invoice", src.render())
    p.proposer = GraphProposer(TruthLLM(src))
    proposal = p.propose(doc.id)
    with pytest.raises(ReleaseBlocked) as err:
        p.decide(proposal.id, "edit", reviewer="tester", edits=_swap_totals(src))
    assert any("no longer equals" in i for i in err.value.issues)
    assert doc.state is DocState.QUARANTINED and doc.id not in delivered(session)
    assert proposal.status == "pending"  # the reviewer can still approve the correct mapping
    assert session.scalars(select(AuditEvent).where(AuditEvent.event == "release_blocked")).first()

    doc = p.decide(proposal.id, "approve", reviewer="tester")
    assert delivered(session)[doc.id].values == src.truth


def test_override_needs_a_note_and_is_audited(session):
    from app.db import AuditEvent
    from app.drift.gate import ReleaseBlocked

    p = learned(session)
    src = drifted()
    doc = p.ingest("invoice", src.render())
    p.proposer = GraphProposer(TruthLLM(src))
    proposal = p.propose(doc.id)
    with pytest.raises(ReleaseBlocked):
        p.decide(proposal.id, "edit", reviewer="tester", edits=_swap_totals(src), override=True)
    doc = p.decide(proposal.id, "edit", reviewer="tester", edits=_swap_totals(src), override=True,
                   note="vendor confirmed a credit note")
    assert doc.state is DocState.RELEASED
    assert session.scalars(select(AuditEvent).where(AuditEvent.event == "checks_overridden")).first()


def test_one_drifted_document_holds_its_batch(session):
    p = learned(session)
    clean = [d.render() for d in make_corpus("invoice", 3, seed=11)]
    docs = p.ingest_batch("invoice", [*clean, drifted().render()], source_ref="vendor-a")
    assert [d.hold_reason for d in docs] == ["batch", "batch", "batch", "drift"]
    assert all(d.state is DocState.QUARANTINED for d in docs)
    assert not delivered(session)

    released = p.release_held(docs[0].id, reviewer="tester", note="checked by hand")
    assert released.state is DocState.RELEASED
    assert delivered(session)[released.id].via == "batch_release"
    with pytest.raises(GateError):
        p.release_held(docs[3].id, reviewer="tester")  # its own drift needs a remap decision


def test_batch_without_drift_or_with_hold_off_is_delivered(session):
    p = learned(session)
    docs = p.ingest_batch("invoice", [d.render() for d in make_corpus("invoice", 3, seed=12)])
    assert all(d.state is DocState.PASSED for d in docs) and len(delivered(session)) == 3
    docs = p.ingest_batch("invoice", [make_corpus("invoice", 1, seed=13)[0].render(), drifted().render()],
                          hold_batch=False)
    assert [d.state for d in docs] == [DocState.PASSED, DocState.QUARANTINED]
