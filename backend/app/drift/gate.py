"""Step 3: the quarantine gate, and the pipeline that runs steps 1–4 around it.

The gate is a state change on the document, not a score. `_deliver` is the
only code path that writes to the downstream store, and it refuses any
document that is not PASSED or RELEASED.
"""

from __future__ import annotations

import random
from dataclasses import asdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import (
    AuditEvent,
    Baseline,
    DocState,
    Document,
    DownstreamRecord,
    RemapProposal,
    new_id,
    now,
)
from .extract import Extraction, extract
from .fingerprint import fingerprint, learn_baseline
from .remap import RemapContext, RemapError, RemapProposer
from .scorer import DriftScore, calibrate, release_issues, score

DELIVERABLE = (DocState.PASSED, DocState.RELEASED)


class QuarantineViolation(RuntimeError):
    """Raised when anything tries to deliver a held document downstream."""


class GateError(ValueError):
    pass


class NotFound(GateError):
    pass


class ReleaseBlocked(GateError):
    """The patched values fail the baseline's value checks; the document stays held."""

    def __init__(self, issues: list[str]) -> None:
        super().__init__("patched values fail checks: " + "; ".join(issues))
        self.issues = issues


class ProposalUnavailable(GateError):
    """The remap LLM could not produce a proposal (credentials, outage, refusal)."""


class Superseded(GateError):
    """The document was fixed or decided by hand before the model answered."""


def extraction_dict(ex: Extraction) -> dict[str, Any]:
    return {"fields": {n: asdict(f) for n, f in ex.fields.items()}, "patch": ex.patch}


def read_group(read_as: str | None) -> str:
    """How a document's text was obtained, as far as its limit is concerned."""
    return "ocr" if read_as == "ocr" else "text"


def limit_for(base: Baseline, read_as: str | None) -> float:
    """The drift limit for one document: its read method's own limit when one was learned."""
    if read_as is None:
        return base.threshold
    cal = base.calibration or {}
    return (cal.get("by_read") or {}).get(read_group(read_as), cal.get("overall", base.threshold))


class Pipeline:
    def __init__(self, session: Session, proposer: RemapProposer | None = None) -> None:
        self.s = session
        self.proposer = proposer

    # ------------------------------------------------------------ step 1

    def learn(self, doc_type: str, texts: list[str], calibration_share: float = 0.3, seed: int = 0,
              min_docs: int = 10, read_as: list[str] | None = None) -> Baseline:
        """Learn a baseline from normal documents and calibrate its threshold on a held-out slice.

        With fewer than 10 documents (an uploaded template with a handful of
        samples) there is nothing to hold out: the baseline is learned from all
        of them and the threshold calibrated on the same ones, which leaves it
        near its floor. More samples give a sturdier limit.
        """
        if len(texts) < min_docs:
            raise GateError(f"need at least {min_docs} normal documents to learn a baseline")
        if read_as is not None:
            return self._learn_per_read(doc_type, texts, read_as)
        texts = texts[:]
        random.Random(seed).shuffle(texts)
        in_sample = len(texts) < 10
        cut = len(texts) if in_sample else max(1, int(len(texts) * (1 - calibration_share)))
        base = learn_baseline([extract(t, doc_type) for t in texts[:cut]])
        held = [score(fingerprint(extract(t, doc_type)), base).score for t in (texts if in_sample else texts[cut:])]
        threshold = calibrate(held)

        for old in self.s.scalars(select(Baseline).where(Baseline.doc_type == doc_type, Baseline.active)):
            old.active = False
        row = Baseline(
            doc_type=doc_type, fingerprint=base, threshold=threshold, n_docs=len(texts),
            calibration={"held_out": 0 if in_sample else len(held), "in_sample": in_sample,
                         "max_clean_score": max(held, default=0.0)},
        )
        self.s.add(row)
        self.s.flush()
        self._audit(None, "baseline_learned", {"doc_type": doc_type, "baseline_id": row.id, "threshold": threshold})
        self.s.commit()
        return row

    def _learn_per_read(self, doc_type: str, texts: list[str], read_as: list[str]) -> Baseline:
        """Learn from uploaded samples, with a limit for each way the text was read.

        Every sample is scored against a baseline learned from all the *other*
        samples (leave one out), so each clean score is an honest held-out one
        and no sample is wasted. Text read by OCR carries recognition noise a
        PDF's text layer does not (a missed word, `Net45` for `Net 45`), so
        scans get their own limit from the scanned samples and text-layer
        documents keep the tighter limit of theirs. It stays a hard gate: one
        number per document, over it is held. A way of reading with fewer than
        two samples uses the limit of all samples together.
        """
        exs = [extract(t, doc_type) for t in texts]
        base = learn_baseline(exs)
        if len(exs) >= 3:
            scores = [score(fingerprint(exs[i]), learn_baseline(exs[:i] + exs[i + 1:])).score for i in range(len(exs))]
        else:
            scores = [score(fingerprint(e), base).score for e in exs]
        groups: dict[str, list[float]] = {}
        for how, sc in zip(read_as, scores):
            groups.setdefault(read_group(how), []).append(sc)
        overall = calibrate(scores)
        by_read = {g: calibrate(v) for g, v in groups.items() if len(v) >= 2}
        for old in self.s.scalars(select(Baseline).where(Baseline.doc_type == doc_type, Baseline.active)):
            old.active = False
        row = Baseline(
            doc_type=doc_type, fingerprint=base, threshold=by_read.get("text", overall), n_docs=len(texts),
            calibration={"held_out": len(scores) if len(exs) >= 3 else 0, "in_sample": len(exs) < 3,
                         "leave_one_out": len(exs) >= 3, "max_clean_score": max(scores, default=0.0),
                         "overall": overall, "by_read": by_read},
        )
        self.s.add(row)
        self.s.flush()
        self._audit(None, "baseline_learned", {"doc_type": doc_type, "baseline_id": row.id,
                                               "threshold": row.threshold, "by_read": by_read})
        self.s.commit()
        return row

    def baseline(self, doc_type: str) -> Baseline:
        row = self.s.scalar(select(Baseline).where(Baseline.doc_type == doc_type, Baseline.active))
        if row is None:
            raise GateError(f"no baseline for {doc_type!r}; learn one first")
        return row

    # ------------------------------------------------------------ steps 2 + 3

    def ingest(self, doc_type: str, text: str, source_ref: str | None = None, read_as: str | None = None) -> Document:
        doc, ex, drift = self._screen(doc_type, text, source_ref, read_as=read_as)
        if drift.drifted:
            self._hold(doc, "drift", drift)
        else:
            self._deliver(doc, ex.values(), via="pass")
        self.s.commit()
        return doc

    def ingest_batch(self, doc_type: str, texts: list[str], source_ref: str | None = None,
                     hold_batch: bool = True, read_as: list[str] | None = None) -> list[Document]:
        """Screen documents that arrived together before any of them is delivered.

        With `hold_batch`, one drifted document holds the whole batch: its
        siblings passed the check on their own, but they come from the same
        source at the same time, so none is delivered until a reviewer releases
        them (release_held) or the drifted ones are resolved.
        """
        if not texts:
            raise GateError("empty batch")
        batch_id = new_id()
        screened = [self._screen(doc_type, t, source_ref, batch_id, read_as=(read_as or [None] * len(texts))[k])
                    for k, t in enumerate(texts)]
        drifted = [doc.id for doc, _, drift in screened if drift.drifted]
        for doc, ex, drift in screened:
            if drift.drifted:
                self._hold(doc, "drift", drift)
            elif drifted and hold_batch:
                doc.state, doc.hold_reason = DocState.QUARANTINED, "batch"
                self._audit(doc.id, "held_with_batch", {"batch_id": batch_id, "drifted_siblings": drifted})
            else:
                self._deliver(doc, ex.values(), via="pass")
        self._audit(None, "batch_screened", {"batch_id": batch_id, "documents": len(texts), "drifted": drifted,
                                             "held_whole_batch": bool(drifted and hold_batch)})
        self.s.commit()
        return [doc for doc, _, _ in screened]

    def release_held(self, doc_id: str, reviewer: str, note: str | None = None) -> Document:
        """Release a document held only because a sibling in its batch drifted."""
        doc = self._get(doc_id)
        if doc.state is not DocState.QUARANTINED or doc.hold_reason != "batch":
            raise GateError(f"document {doc_id} is not held by its batch; drifted documents need a remap decision")
        doc.state = DocState.RELEASED
        self._audit(doc.id, "released_from_batch", {"reviewer": reviewer, "note": note, "batch_id": doc.batch_id})
        self._deliver(doc, {n: f["normalized"] for n, f in doc.extraction["fields"].items()}, via="batch_release")
        self.s.commit()
        return doc

    def _screen(self, doc_type: str, text: str, source_ref: str | None,
                batch_id: str | None = None, read_as: str | None = None) -> tuple[Document, Extraction, DriftScore]:
        base = self.baseline(doc_type)
        ex = extract(text, doc_type)
        fp = fingerprint(ex)
        drift = score(fp, base.fingerprint, limit_for(base, read_as))
        doc = Document(
            doc_type=doc_type, text=text, baseline_id=base.id, source_ref=source_ref, batch_id=batch_id,
            extraction=extraction_dict(ex), fingerprint=fp, drift=drift.as_dict(), state=DocState.PASSED,
        )
        self.s.add(doc)
        self.s.flush()
        return doc, ex, drift

    def _hold(self, doc: Document, reason: str, drift: DriftScore) -> None:
        doc.state, doc.hold_reason = DocState.QUARANTINED, reason
        self._audit(doc.id, "quarantined", {"score": drift.score, "threshold": drift.threshold,
                                            "reasons": drift.reasons[:8], "batch_id": doc.batch_id})

    def _deliver(self, doc: Document, values: dict[str, Any], via: str) -> None:
        if doc.state not in DELIVERABLE:
            raise QuarantineViolation(f"document {doc.id} is {doc.state.value}; it cannot be delivered")
        self.s.add(DownstreamRecord(document_id=doc.id, doc_type=doc.doc_type, values=values, via=via))
        self._audit(doc.id, "delivered", {"via": via})

    # ------------------------------------------------------------ step 4

    def propose(self, doc_id: str, still_current=None) -> RemapProposal:
        """Ask the model for a remap. `still_current()` returning False after the model answers
        (the model was switched meanwhile) discards the answer."""
        if self.proposer is None:
            raise GateError("no remap proposer configured")
        doc = self._held(doc_id)
        base = self.s.get(Baseline, doc.baseline_id)
        ctx = RemapContext.build(doc.doc_type, base.fingerprint, doc.text, doc.drift)
        try:
            result = self.proposer.propose(ctx)
        except RemapError as exc:
            raise ProposalUnavailable(f"remap proposal failed: {exc}") from exc
        # The model can take minutes; meanwhile the reviewer may have started a fix by hand or decided.
        self.s.expire_all()
        doc = self.s.get(Document, doc_id)
        if doc.state is not DocState.QUARANTINED or any(p.status == "pending" for p in doc.proposals):
            raise Superseded(f"document {doc_id} was handled while the model was working")
        if still_current is not None and not still_current():
            raise Superseded(f"the model was switched while it worked on document {doc_id}")
        proposal = RemapProposal(document_id=doc.id, mapping=result.mapping, summary=result.summary, model=result.model)
        self.s.add(proposal)
        self.s.flush()
        self._audit(doc.id, "remap_proposed", {"proposal_id": proposal.id, "model": result.model})
        self.s.commit()
        return proposal

    def propose_manual(self, doc_id: str) -> RemapProposal:
        """Open a proposal for the reviewer to fill in by hand, starting from
        the labels the extractor used. Same review and release checks apply."""
        doc = self._held(doc_id)
        mapping = {
            name: {"label": f["source_label"], "confidence": None, "reason": "label used by the extractor"}
            for name, f in doc.extraction["fields"].items()
        }
        proposal = RemapProposal(document_id=doc.id, mapping=mapping, model="manual",
                                 summary="Mapped by the reviewer.")
        self.s.add(proposal)
        self.s.flush()
        self._audit(doc.id, "remap_proposed", {"proposal_id": proposal.id, "model": "manual"})
        self.s.commit()
        return proposal

    def decide(self, proposal_id: str, action: str, reviewer: str, edits: dict[str, str | None] | None = None,
               note: str | None = None, override: bool = False) -> Document:
        """Approve, edit-and-approve, or reject a proposal.

        On approval the proposal's labels become a patch for *this document
        only*: it is re-extracted with the patch, the patched values are checked
        against the baseline (kinds, identifier formats, learned invariants,
        required fields), and only then released downstream. A reviewer can
        override failed checks with a note; the override is audited.
        """
        proposal = self.s.get(RemapProposal, proposal_id)
        if proposal is None:
            raise NotFound(f"unknown proposal {proposal_id}")
        if proposal.status != "pending":
            raise GateError(f"proposal {proposal_id} is already {proposal.status}")
        doc = proposal.document
        if doc.state is not DocState.QUARANTINED:
            raise GateError(f"document {doc.id} is {doc.state.value}")

        proposal.reviewer, proposal.note, proposal.decided_at = reviewer, note, now()
        if action == "reject":
            proposal.status = "rejected"
            doc.state = DocState.REJECTED
            self._audit(doc.id, "rejected", {"proposal_id": proposal.id, "reviewer": reviewer, "note": note})
            self.s.commit()
            return doc
        if action not in ("approve", "edit"):
            raise GateError(f"unknown action {action!r}")

        patch = {name: m.get("label") for name, m in proposal.mapping.items()}
        if action == "edit":
            unknown = set(edits or {}) - set(patch)
            if unknown:
                raise GateError(f"edits name unknown fields: {sorted(unknown)}")
            patch.update(edits or {})
        observed = {label for _, label in doc.fingerprint["labels"]}
        bad = [label for label in patch.values() if label is not None and label not in observed]
        if bad:
            raise GateError(f"patch points at labels not in this document: {bad}")

        ex = extract(doc.text, doc.doc_type, patch=patch)
        issues = release_issues(fingerprint(ex), self.baseline(doc.doc_type).fingerprint)
        if issues and not (override and note):
            proposal.reviewer = proposal.note = proposal.decided_at = None
            self._audit(doc.id, "release_blocked", {"proposal_id": proposal.id, "reviewer": reviewer,
                                                    "patch": patch, "issues": issues})
            self.s.commit()
            raise ReleaseBlocked(issues)
        if issues:
            self._audit(doc.id, "checks_overridden", {"proposal_id": proposal.id, "reviewer": reviewer,
                                                      "issues": issues, "note": note})
        proposal.status = "edited" if action == "edit" and edits else "approved"
        proposal.final_mapping = patch
        doc.patch = patch
        doc.extraction = extraction_dict(ex)
        doc.state = DocState.RELEASED
        self._audit(doc.id, "released", {"proposal_id": proposal.id, "reviewer": reviewer, "patch": patch})
        self._deliver(doc, ex.values(), via="release")
        self.s.commit()
        return doc

    # ------------------------------------------------------------ helpers

    def _get(self, doc_id: str) -> Document:
        doc = self.s.get(Document, doc_id)
        if doc is None:
            raise NotFound(f"unknown document {doc_id}")
        return doc

    def _held(self, doc_id: str) -> Document:
        doc = self._get(doc_id)
        if doc.state is not DocState.QUARANTINED:
            raise GateError(f"document {doc_id} is {doc.state.value}; only quarantined documents get remap proposals")
        if doc.hold_reason == "batch":
            raise GateError(f"document {doc_id} is held only by its batch; release it instead of remapping")
        return doc

    def _audit(self, doc_id: str | None, event: str, detail: dict[str, Any]) -> None:
        self.s.add(AuditEvent(document_id=doc_id, event=event, detail=detail))


def drift_of(doc: Document) -> DriftScore:
    d = doc.drift
    return DriftScore(d["score"], d["components"], d["reasons"], d["threshold"])
