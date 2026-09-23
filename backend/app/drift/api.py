"""HTTP API for the drift pipeline: baselines, ingestion, quarantine, remap review."""

from __future__ import annotations

import random
from collections.abc import Iterator
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..db import AuditEvent, Baseline, DocState, Document, DownstreamRecord, RemapProposal
from .corpus import SCENARIOS, generate, inject_drift, make_corpus, parse
from .doctypes import DOC_TYPES
from .gate import GateError, NotFound, Pipeline, ProposalUnavailable, ReleaseBlocked

router = APIRouter(prefix="/api", tags=["drift"])


def session(request: Request) -> Iterator[Session]:
    with request.app.state.sessionmaker() as s:
        yield s


def pipeline(request: Request, s: Session = Depends(session)) -> Pipeline:
    return Pipeline(s, request.app.state.proposer)


def _doc_type(name: str) -> str:
    if name not in DOC_TYPES:
        raise HTTPException(404, f"unknown document type {name!r}; known: {sorted(DOC_TYPES)}")
    return name


def _gate(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except NotFound as exc:
        raise HTTPException(404, str(exc)) from exc
    except ProposalUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
    except ReleaseBlocked as exc:
        raise HTTPException(422, {"message": "patched values fail the baseline checks", "issues": exc.issues}) from exc
    except GateError as exc:
        raise HTTPException(409, str(exc)) from exc


# ------------------------------------------------------------------ views

def doc_summary(d: Document) -> dict[str, Any]:
    return {
        "id": d.id, "doc_type": d.doc_type, "state": d.state.value, "source_ref": d.source_ref,
        "batch_id": d.batch_id, "hold_reason": d.hold_reason,
        "drift_score": d.drift["score"], "threshold": d.drift["threshold"],
        "created_at": d.created_at, "updated_at": d.updated_at,
    }


def proposal_view(p: RemapProposal) -> dict[str, Any]:
    return {
        "id": p.id, "document_id": p.document_id, "status": p.status, "model": p.model,
        "summary": p.summary, "mapping": p.mapping, "final_mapping": p.final_mapping,
        "reviewer": p.reviewer, "note": p.note, "created_at": p.created_at, "decided_at": p.decided_at,
    }


def doc_detail(s: Session, d: Document) -> dict[str, Any]:
    audit = s.scalars(select(AuditEvent).where(AuditEvent.document_id == d.id).order_by(AuditEvent.id)).all()
    return {
        **doc_summary(d), "text": d.text, "drift": d.drift, "extraction": d.extraction,
        "patch": d.patch, "proposals": [proposal_view(p) for p in d.proposals],
        "lines": [{"section": sec, "position": pos, "label": label, "value": value}
                  for sec, lines in parse(d.text).sections for pos, (label, value) in enumerate(lines, 1)],
        "audit": [{"event": a.event, "detail": a.detail, "ts": a.ts} for a in audit],
    }


# ------------------------------------------------------------------ doc types + baselines

@router.get("/doc-types")
def doc_types() -> list[dict[str, Any]]:
    return [
        {"name": t.name, "title": t.title,
         "sections": [{"name": s.name, "fields": [{"name": f.name, "label": f.label, "kind": f.kind} for f in s.fields]}
                      for s in t.sections]}
        for t in DOC_TYPES.values()
    ]


class LearnRequest(BaseModel):
    texts: list[str] | None = Field(None, description="Normal documents. Omit to use synthetic ones.")
    synthetic_count: int = Field(300, ge=10, le=5000)
    seed: int = 0


@router.post("/baselines/{doc_type}/learn")
def learn(doc_type: str, body: LearnRequest, p: Pipeline = Depends(pipeline)) -> dict[str, Any]:
    _doc_type(doc_type)
    texts = body.texts or [d.render() for d in make_corpus(doc_type, body.synthetic_count, body.seed)]
    row = _gate(p.learn, doc_type, texts, seed=body.seed)
    return {"id": row.id, "doc_type": row.doc_type, "threshold": row.threshold, "n_docs": row.n_docs,
            "calibration": row.calibration}


@router.get("/baselines")
def baselines(s: Session = Depends(session)) -> list[dict[str, Any]]:
    rows = s.scalars(select(Baseline).where(Baseline.active).order_by(Baseline.doc_type)).all()
    return [{"id": b.id, "doc_type": b.doc_type, "threshold": b.threshold, "n_docs": b.n_docs,
             "created_at": b.created_at, "fingerprint": b.fingerprint} for b in rows]


# ------------------------------------------------------------------ ingestion

class IngestRequest(BaseModel):
    doc_type: str
    text: str = Field(min_length=1)
    source_ref: str | None = None


@router.post("/documents", status_code=201)
def ingest(body: IngestRequest, p: Pipeline = Depends(pipeline)) -> dict[str, Any]:
    doc = _gate(p.ingest, _doc_type(body.doc_type), body.text, body.source_ref)
    return doc_detail(p.s, doc)


class BatchRequest(BaseModel):
    doc_type: str
    texts: list[str] = Field(min_length=1)
    source_ref: str | None = None
    hold_batch: bool = Field(True, description="one drifted document holds the whole batch")


@router.post("/batches", status_code=201)
def ingest_batch(body: BatchRequest, p: Pipeline = Depends(pipeline)) -> dict[str, Any]:
    docs = _gate(p.ingest_batch, _doc_type(body.doc_type), body.texts, body.source_ref, body.hold_batch)
    return {"batch_id": docs[0].batch_id, "documents": [doc_summary(d) for d in docs]}


class Release(BaseModel):
    reviewer: str = Field(min_length=1)
    note: str | None = None


@router.post("/documents/{doc_id}/release")
def release_held(doc_id: str, body: Release, p: Pipeline = Depends(pipeline)) -> dict[str, Any]:
    return doc_detail(p.s, _gate(p.release_held, doc_id, body.reviewer, body.note))


class DemoRequest(BaseModel):
    doc_type: str
    scenario: Literal["clean", *SCENARIOS] = "clean"  # type: ignore[valid-type]
    seed: int | None = None


@router.post("/demo/documents", status_code=201)
def ingest_demo(body: DemoRequest, p: Pipeline = Depends(pipeline)) -> dict[str, Any]:
    """Generate a synthetic document (optionally with injected drift) and ingest it.

    Returns the ground truth alongside, so a reviewer can check the outcome.
    """
    rng = random.Random(body.seed)
    doc = generate(_doc_type(body.doc_type), rng)
    if body.scenario != "clean":
        doc = inject_drift(doc, body.scenario, rng)
    row = _gate(p.ingest, body.doc_type, doc.render(), f"demo:{body.scenario}")
    return {**doc_detail(p.s, row), "ground_truth": {"scenario": doc.scenario, "drift": doc.drift, "values": doc.truth}}


class DemoBatchRequest(BaseModel):
    doc_type: str
    size: int = Field(5, ge=2, le=50)
    scenario: Literal[SCENARIOS] | None = Field("relabel_swap", description="drift for one document; None = all clean")  # type: ignore[valid-type]
    seed: int | None = None


@router.post("/demo/batches", status_code=201)
def ingest_demo_batch(body: DemoBatchRequest, p: Pipeline = Depends(pipeline)) -> dict[str, Any]:
    """A synthetic batch from one source; with a scenario, its last document has drifted."""
    rng = random.Random(body.seed)
    docs = [generate(_doc_type(body.doc_type), rng) for _ in range(body.size)]
    if body.scenario:
        docs[-1] = inject_drift(docs[-1], body.scenario, rng)
    rows = _gate(p.ingest_batch, body.doc_type, [d.render() for d in docs], f"demo-batch:{body.scenario or 'clean'}")
    return {"batch_id": rows[0].batch_id, "documents": [doc_summary(d) for d in rows]}


@router.get("/documents")
def list_documents(state: DocState | None = None, doc_type: str | None = None, limit: int = 50,
                   s: Session = Depends(session)) -> list[dict[str, Any]]:
    q = select(Document).order_by(Document.created_at.desc()).limit(min(limit, 500))
    if state:
        q = q.where(Document.state == state)
    if doc_type:
        q = q.where(Document.doc_type == doc_type)
    return [doc_summary(d) for d in s.scalars(q)]


@router.get("/documents/{doc_id}")
def get_document(doc_id: str, s: Session = Depends(session)) -> dict[str, Any]:
    d = s.get(Document, doc_id)
    if d is None:
        raise HTTPException(404, "unknown document")
    return doc_detail(s, d)


# ------------------------------------------------------------------ remap review

class RemapRequest(BaseModel):
    mode: Literal["llm", "manual"] = Field("llm", description="manual: the reviewer maps the fields by hand")


@router.post("/documents/{doc_id}/remap", status_code=201)
def propose_remap(doc_id: str, body: RemapRequest | None = None, p: Pipeline = Depends(pipeline)) -> dict[str, Any]:
    if body and body.mode == "manual":
        return proposal_view(_gate(p.propose_manual, doc_id))
    if p.proposer is None:
        raise HTTPException(503, "remap proposals need a free LLM (local Ollama by default; see README); "
                                 "map the fields manually instead")
    return proposal_view(_gate(p.propose, doc_id))


@router.get("/llm")
def llm_status(request: Request) -> dict[str, Any]:
    """Which free LLM proposes remaps, and whether it answers right now."""
    proposer = request.app.state.proposer
    llm = getattr(proposer, "llm", None)
    if llm is None:
        return {"configured": False, "reachable": False, "provider": None, "model": None}
    reachable = False
    try:
        reachable = llm.client.get(f"{llm.base_url}/models", timeout=2).status_code == 200
    except Exception:  # noqa: BLE001 - any failure means "not reachable"
        pass
    return {"configured": True, "reachable": reachable, "provider": getattr(llm, "provider", None),
            "model": llm.model}


class Decision(BaseModel):
    action: Literal["approve", "edit", "reject"]
    reviewer: str = Field(min_length=1)
    edits: dict[str, str | None] | None = Field(None, description="field -> label overrides, for action=edit")
    note: str | None = None
    override: bool = Field(False, description="release despite failed value checks; needs a note")


@router.post("/proposals/{proposal_id}/decision")
def decide(proposal_id: str, body: Decision, p: Pipeline = Depends(pipeline)) -> dict[str, Any]:
    doc = _gate(p.decide, proposal_id, body.action, body.reviewer, body.edits, body.note, body.override)
    return doc_detail(p.s, doc)


# ------------------------------------------------------------------ downstream + stats

@router.get("/downstream")
def downstream(limit: int = 50, s: Session = Depends(session)) -> list[dict[str, Any]]:
    rows = s.scalars(select(DownstreamRecord).order_by(DownstreamRecord.id.desc()).limit(min(limit, 500)))
    return [{"document_id": r.document_id, "doc_type": r.doc_type, "via": r.via, "values": r.values,
             "delivered_at": r.delivered_at} for r in rows]


@router.get("/stats")
def stats(s: Session = Depends(session)) -> dict[str, Any]:
    by_state = dict(s.execute(select(Document.state, func.count()).group_by(Document.state)).all())
    return {
        "documents": {st.value: by_state.get(st, 0) for st in DocState},
        "downstream": s.scalar(select(func.count()).select_from(DownstreamRecord)),
        "baselines": s.scalar(select(func.count()).select_from(Baseline).where(Baseline.active)),
    }
