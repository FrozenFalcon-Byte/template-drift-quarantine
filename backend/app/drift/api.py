"""HTTP API for the drift pipeline: baselines, ingestion, quarantine, remap review."""

from __future__ import annotations

import base64
import hashlib
import mimetypes
import os
import random
import threading
from collections.abc import Iterator
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..config import load_env
from ..db import (
    AuditEvent,
    Baseline,
    DocState,
    Document,
    DownstreamRecord,
    RemapProposal,
    Setting,
    StoredFile,
    Template,
)
from .compare import compare
from .corpus import SCENARIOS, generate, inject_drift, make_corpus, parse
from .doctypes import BUILTIN, DOC_TYPES, register, to_dict
from .gate import (
    GateError,
    NotFound,
    Pipeline,
    ProposalUnavailable,
    ReleaseBlocked,
    Superseded,
)
from .remap import PROVIDERS, ChatLLM, GraphProposer, RemapError
from .templates import (
    READER_VERSION,
    Upload,
    UploadError,
    infer_template,
    new_name,
    normalize,
    ocr_available,
    read_upload,
)

Scope = Literal["product", "admin"]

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


def _in_scope(column, scope: Scope | None):
    """product = templates users uploaded; admin = the built-in synthetic test types."""
    if scope == "admin":
        return column.in_(BUILTIN)
    if scope == "product":
        return column.not_in(BUILTIN)
    return None


def _scoped(q, column, scope: Scope | None):
    cond = _in_scope(column, scope)
    return q if cond is None else q.where(cond)


# ------------------------------------------------------------------ views

def doc_summary(d: Document) -> dict[str, Any]:
    return {
        "id": d.id, "doc_type": d.doc_type, "state": d.state.value, "source_ref": d.source_ref,
        "batch_id": d.batch_id, "hold_reason": d.hold_reason, "file_id": d.file_id,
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
    base = s.get(Baseline, d.baseline_id)
    return {
        **doc_summary(d), "text": d.text, "drift": d.drift, "extraction": d.extraction,
        "patch": d.patch, "proposals": [proposal_view(p) for p in d.proposals],
        "lines": [{"section": sec, "position": pos, "label": label, "value": value}
                  for sec, lines in parse(d.text).sections for pos, (label, value) in enumerate(lines, 1)],
        "audit": [{"event": a.event, "detail": a.detail, "ts": a.ts} for a in audit],
        "comparison": compare(d.text, d.fingerprint, base.fingerprint) if base else None,
        "template": _template_ref(s, d.doc_type),
        "fixing": d.id in _FIXING,
        # an earlier failure is old news while a new attempt runs (e.g. after switching model)
        "fix_error": next((a.detail.get("error") for a in reversed(audit) if a.event == "auto_fix_failed"), None)
        if not d.proposals and d.id not in _FIXING else None,
    }


def _template_ref(s: Session, doc_type: str) -> dict[str, Any] | None:
    """For uploaded templates: its title and one sample original to compare against."""
    row = s.get(Template, doc_type)
    if row is None:
        return None
    sample = next((x for x in row.samples if x.get("file_id")), None)
    return {"name": row.name, "title": row.title, "samples": len(row.samples),
            "sample": {"file_id": sample["file_id"], "filename": sample["filename"]} if sample else None}


# ------------------------------------------------------------------ doc types + baselines

@router.get("/doc-types")
def doc_types(scope: Scope | None = None) -> list[dict[str, Any]]:
    return [to_dict(t) for t in DOC_TYPES.values()
            if scope is None or (t.name in BUILTIN) == (scope == "admin")]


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
def baselines(scope: Scope | None = None, s: Session = Depends(session)) -> list[dict[str, Any]]:
    rows = s.scalars(_scoped(select(Baseline).where(Baseline.active).order_by(Baseline.doc_type),
                             Baseline.doc_type, scope)).all()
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
                   scope: Scope | None = None, s: Session = Depends(session)) -> list[dict[str, Any]]:
    q = _scoped(select(Document).order_by(Document.created_at.desc()).limit(min(limit, 500)), Document.doc_type, scope)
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

# Documents whose fix the language model is preparing right now, each with the
# model generation it was started under. A held document gets at most one
# proposal in flight per model; switching the model starts a new generation, so
# a fix still running on the old model no longer blocks the new one and its
# answer is thrown away.
_FIXING: dict[str, int] = {}
_FIX_LOCK = threading.Lock()


def _gen(app) -> int:
    return getattr(app.state, "llm_gen", 0)


def _claim(doc_id: str, gen: int) -> bool:
    with _FIX_LOCK:
        if _FIXING.get(doc_id) == gen:
            return False
        _FIXING[doc_id] = gen
        return True


def _release(doc_id: str, gen: int) -> None:
    with _FIX_LOCK:
        if _FIXING.get(doc_id) == gen:
            del _FIXING[doc_id]


def start_auto_fix(app, doc_ids: list[str]) -> threading.Thread:
    """Run `auto_fix` on its own daemon thread.

    Not a FastAPI background task: the server waits for those before it can
    stop or reload, and a local model can take minutes, which froze every
    restart. A fix cut short by a restart simply leaves the document held
    with no proposal; the page then offers to try again.
    """
    t = threading.Thread(target=auto_fix, args=(app, doc_ids), name="auto-fix", daemon=True)
    t.start()
    app.state.last_fix_thread = t
    return t


def auto_fix(app, doc_ids: list[str]) -> None:
    """Ask the language model for a fix for each newly held document, one at a time.

    Runs after the check has answered, so uploading never waits on the model.
    Only documents held because they drifted are sent (not ones held with their
    batch), and only while they are still held with no proposal yet. A failure
    is recorded so the page can offer to retry or fix by hand.
    """
    gen = _gen(app)
    for doc_id in doc_ids:
        if gen != _gen(app):
            return  # the model was switched; the switch restarted these itself
        if not _claim(doc_id, gen):
            continue
        try:
            with app.state.sessionmaker() as s:
                d = s.get(Document, doc_id)
                if d is None or d.state is not DocState.QUARANTINED or d.hold_reason != "drift" or d.proposals:
                    continue
                p = Pipeline(s, app.state.proposer)
                try:
                    p.propose(doc_id, still_current=lambda: gen == _gen(app))
                except Superseded:
                    s.rollback()  # the reviewer got there first; nothing to report
                except Exception as exc:  # noqa: BLE001 - a background task must leave a visible trace, never die silently
                    s.rollback()
                    msg = str(exc) if isinstance(exc, GateError) else f"{type(exc).__name__}: {exc}"
                    s.add(AuditEvent(document_id=doc_id, event="auto_fix_failed", detail={"error": msg}))
                    s.commit()
        finally:
            _release(doc_id, gen)


class RemapRequest(BaseModel):
    mode: Literal["llm", "manual"] = Field("llm", description="manual: the reviewer maps the fields by hand")


@router.post("/documents/{doc_id}/remap", status_code=201)
def propose_remap(doc_id: str, request: Request, body: RemapRequest | None = None,
                  p: Pipeline = Depends(pipeline)) -> dict[str, Any]:
    if body and body.mode == "manual":
        return proposal_view(_gate(p.propose_manual, doc_id))
    if p.proposer is None:
        raise HTTPException(503, "remap proposals need a free LLM (local Ollama by default; see README); "
                                 "map the fields manually instead")
    app = request.app
    gen = _gen(app)
    if not _claim(doc_id, gen):
        raise HTTPException(409, "a fix for this document is already being prepared")
    try:
        return proposal_view(_gate(p.propose, doc_id, lambda: gen == _gen(app)))
    finally:
        _release(doc_id, gen)


LLM_CHOICES = {"ollama": "Local (Ollama)", "groq": "Groq API (free tier)"}


@router.get("/llm")
def llm_status(request: Request) -> dict[str, Any]:
    """Which free LLM proposes remaps, whether it answers right now, and what it can switch to."""
    proposer = request.app.state.proposer
    llm = getattr(proposer, "llm", None)
    options = [{"id": k, "label": v, "model": PROVIDERS[k]["model"],
                "ready": PROVIDERS[k]["key_env"] is None or bool(os.environ.get(PROVIDERS[k]["key_env"]))}
               for k, v in LLM_CHOICES.items()]
    if llm is None:
        return {"configured": False, "reachable": False, "provider": None, "model": None, "options": options}
    reachable = False
    try:
        reachable = llm.client.get(f"{llm.base_url}/models", timeout=3).status_code == 200
    except Exception:  # noqa: BLE001 - any failure means "not reachable"
        pass
    return {"configured": True, "reachable": reachable, "provider": getattr(llm, "provider", None),
            "model": llm.model, "options": options}


class LLMChoice(BaseModel):
    provider: Literal["ollama", "groq"]


@router.post("/llm")
def switch_llm(body: LLMChoice, request: Request) -> dict[str, Any]:
    """Switch the remap model between local Ollama and Groq's free API (until the backend restarts)."""
    load_env()  # pick up a key added to .env since start-up
    try:
        request.app.state.proposer = GraphProposer(ChatLLM(provider=body.provider))
    except RemapError as exc:
        key = PROVIDERS[body.provider]["key_env"]
        msg = f"add {key}=... to the .env file in the project root" if key and not os.environ.get(key) else str(exc)
        raise HTTPException(400, f"cannot switch to {LLM_CHOICES[body.provider]}: {msg}") from exc
    with request.app.state.sessionmaker() as s:  # so a restart keeps this model
        s.merge(Setting(key="llm", value={"provider": body.provider}))
        s.commit()
    return {**llm_status(request), "restarted": restart_fixes(request.app)}


def restart_fixes(app) -> int:
    """Start every pending automatic fix again on the model just chosen.

    A new generation makes fixes still running on the old model drop their
    answer when it arrives. Then each held document that has no proposal yet
    (still waiting, cut short, or failed) gets a fresh attempt. Proposals
    already waiting for review are left alone.
    """
    with _FIX_LOCK:
        app.state.llm_gen = _gen(app) + 1
    with app.state.sessionmaker() as s:
        ids = [d.id for d in s.scalars(select(Document).where(
                   Document.state == DocState.QUARANTINED, Document.hold_reason == "drift"))
               if d.doc_type not in BUILTIN and not d.proposals]
    if ids and app.state.proposer is not None:
        start_auto_fix(app, ids)
    return len(ids)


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
def downstream(limit: int = 50, scope: Scope | None = None, s: Session = Depends(session)) -> list[dict[str, Any]]:
    rows = s.scalars(_scoped(select(DownstreamRecord).order_by(DownstreamRecord.id.desc()).limit(min(limit, 500)),
                             DownstreamRecord.doc_type, scope))
    return [{"document_id": r.document_id, "doc_type": r.doc_type, "via": r.via, "values": r.values,
             "delivered_at": r.delivered_at} for r in rows]


@router.get("/stats")
def stats(scope: Scope | None = None, s: Session = Depends(session)) -> dict[str, Any]:
    by_state = dict(s.execute(_scoped(select(Document.state, func.count()), Document.doc_type, scope)
                              .group_by(Document.state)).all())
    return {
        "documents": {st.value: by_state.get(st, 0) for st in DocState},
        "downstream": s.scalar(_scoped(select(func.count()).select_from(DownstreamRecord),
                                       DownstreamRecord.doc_type, scope)),
        "baselines": s.scalar(_scoped(select(func.count()).select_from(Baseline).where(Baseline.active),
                                      Baseline.doc_type, scope)),
        "templates": s.scalar(select(func.count()).select_from(Template)),
    }


# ------------------------------------------------------------------ product: uploaded templates

class FileIn(BaseModel):
    """A file sent inline, or one already uploaded through POST /files."""
    filename: str = Field(min_length=1, max_length=200)
    content_b64: str | None = Field(None, min_length=1)
    file_id: str | None = Field(None, max_length=32)


class TemplateCreate(BaseModel):
    name: str = Field(min_length=2, max_length=60)
    files: list[FileIn] = Field(min_length=1, max_length=200)


class FilesIn(BaseModel):
    files: list[FileIn] = Field(min_length=1, max_length=200)


class CheckRequest(FilesIn):
    hold_batch: bool = Field(True, description="several files at once: one drifted file holds them all")


def _store(s: Session, filename: str, content_b64: str) -> StoredFile:
    """Read one upload (text layer or OCR) and keep the original; the same bytes are read once."""
    try:
        data = base64.b64decode(content_b64, validate=True)
    except ValueError as exc:
        raise UploadError(f"{filename}: not valid base64") from exc
    fid = hashlib.sha256(data).hexdigest()[:24]
    row = s.get(StoredFile, fid)
    if row is None:
        r = read_upload(Upload(filename, content_b64))
        ctype = "application/pdf" if data[:5] == b"%PDF-" else mimetypes.guess_type(filename)[0] or "text/plain"
        row = StoredFile(id=fid, filename=filename, content_type=ctype, data=data, method=r.method, text=r.text,
                         reader=READER_VERSION)
        s.add(row)
        s.flush()
    return _fresh(s, row)


def _fresh(s: Session, row: StoredFile) -> StoredFile:
    """Read a stored original again if an older reader produced its text."""
    if row.reader != READER_VERSION:
        r = read_upload(Upload(row.filename, base64.b64encode(row.data).decode()))
        row.method, row.text, row.reader = r.method, r.text, READER_VERSION
        s.flush()
    return row


def _read_all(s: Session, files: list[FileIn]) -> list[dict[str, str]]:
    out = []
    try:
        for f in files:
            if f.file_id:
                row = s.get(StoredFile, f.file_id)
                if row is None:
                    raise UploadError(f"{f.filename}: upload expired, add the file again")
                row = _fresh(s, row)
            elif f.content_b64:
                row = _store(s, f.filename, f.content_b64)
            else:
                raise UploadError(f"{f.filename}: no file content")
            out.append({"filename": f.filename, "method": row.method, "text": normalize(row.text), "file_id": row.id})
    except UploadError as exc:
        raise HTTPException(400, str(exc)) from exc
    return out


def _template_row(s: Session, name: str) -> Template:
    row = s.get(Template, name)
    if row is None:
        raise HTTPException(404, f"unknown template {name!r}")
    return row


def template_view(s: Session, row: Template, full: bool = False) -> dict[str, Any]:
    base = s.scalar(select(Baseline).where(Baseline.doc_type == row.name, Baseline.active))
    counts = dict(s.execute(select(Document.state, func.count()).where(Document.doc_type == row.name)
                            .group_by(Document.state)).all())
    view = {
        "name": row.name, "title": row.title, "created_at": row.created_at, "updated_at": row.updated_at,
        "fields": sum(len(sec["fields"]) for sec in row.spec["sections"]),
        "samples": [{"filename": x["filename"], "method": x["method"], "file_id": x.get("file_id")} for x in row.samples],
        "threshold": base.threshold if base else None,
        "in_sample": bool(base and base.calibration.get("in_sample")),
        "documents": {st.value: counts.get(st, 0) for st in DocState},
    }
    if full:
        view["spec"] = row.spec
        view["baseline"] = {"id": base.id, "threshold": base.threshold, "n_docs": base.n_docs,
                            "fingerprint": base.fingerprint, "created_at": base.created_at} if base else None
        view["sample_texts"] = [{"filename": x["filename"], "text": x["text"], "file_id": x.get("file_id")}
                                for x in row.samples]
    return view


def _learn_template(p: Pipeline, row: Template) -> None:
    # samples whose original is kept are read again with the current reader
    fresh = []
    for x in row.samples:
        f = p.s.get(StoredFile, x["file_id"]) if x.get("file_id") else None
        if f is not None:
            f = _fresh(p.s, f)
            x = {**x, "method": f.method, "text": normalize(f.text)}
        fresh.append(x)
    row.samples = fresh
    spec = infer_template(row.name, row.title, [x["text"] for x in row.samples])
    register(spec)
    row.spec = {**to_dict(spec), "reader": READER_VERSION}
    p.s.flush()
    _gate(p.learn, row.name, [x["text"] for x in row.samples], min_docs=1,
          read_as=[x.get("method") or "text" for x in row.samples])


class FileUpload(BaseModel):
    filename: str = Field(min_length=1, max_length=200)
    content_b64: str = Field(min_length=1)


@router.post("/files", status_code=201)
def upload_file(body: FileUpload, s: Session = Depends(session)) -> dict[str, Any]:
    """Read one file now (so the page can show progress per file) and keep the original."""
    try:
        row = _store(s, body.filename, body.content_b64)
        text = normalize(row.text)
    except UploadError as exc:
        s.rollback()
        raise HTTPException(400, str(exc)) from exc
    s.commit()
    return {"file_id": row.id, "filename": body.filename, "method": row.method, "size": len(row.data),
            "lines": sum(1 for ln in text.splitlines() if ":" in ln)}


@router.get("/files/{file_id}")
def get_file(file_id: str, s: Session = Depends(session)) -> Response:
    row = s.get(StoredFile, file_id)
    if row is None:
        raise HTTPException(404, "file not found")
    safe = row.filename.replace('"', "")
    return Response(row.data, media_type=row.content_type,
                    headers={"Content-Disposition": f'inline; filename="{safe}"', "Cache-Control": "private, max-age=86400"})


@router.get("/files/{file_id}/preview.png")
def file_preview(file_id: str, page: int = 0, s: Session = Depends(session)) -> Response:
    """A PDF page as a PNG, so every browser can show it inline. Images are returned as they are."""
    row = s.get(StoredFile, file_id)
    if row is None:
        raise HTTPException(404, "file not found")
    if row.content_type != "application/pdf":
        return Response(row.data, media_type=row.content_type)
    import io

    import pypdfium2 as pdfium

    from .templates import PDFIUM_LOCK

    with PDFIUM_LOCK:
        pdf = pdfium.PdfDocument(row.data)
        if not 0 <= page < len(pdf):
            raise HTTPException(404, "no such page")
        img = pdf[page].render(scale=150 / 72).to_pil()
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return Response(buf.getvalue(), media_type="image/png", headers={"Cache-Control": "private, max-age=86400"})


@router.get("/files/{file_id}/boxes")
def file_boxes(file_id: str, page: int = 0, s: Session = Depends(session)) -> list[dict[str, Any]]:
    """Text runs and their place on the page, for drawing annotations on the preview (display only)."""
    from .layout import boxes

    row = s.get(StoredFile, file_id)
    if row is None:
        raise HTTPException(404, "file not found")
    return boxes(row.content_type, row.data, page)


@router.get("/ocr")
def ocr_status() -> dict[str, Any]:
    return {"available": ocr_available(), "engine": "tesseract"}


@router.get("/templates")
def list_templates(s: Session = Depends(session)) -> list[dict[str, Any]]:
    return [template_view(s, r) for r in s.scalars(select(Template).order_by(Template.created_at.desc()))]


@router.get("/templates/{name}")
def get_template(name: str, s: Session = Depends(session)) -> dict[str, Any]:
    return template_view(s, _template_row(s, name), full=True)


@router.delete("/templates/{name}")
def delete_template(name: str, s: Session = Depends(session)) -> dict[str, Any]:
    """Remove a template and everything checked against it: its baselines, its
    documents with their fixes, delivered records and history, and any stored
    original no other template or document still uses."""
    row = _template_row(s, name)
    docs = s.scalars(select(Document).where(Document.doc_type == name)).all()
    ids = [d.id for d in docs]
    files = {x.get("file_id") for x in row.samples or []} | {d.file_id for d in docs}
    files.discard(None)
    if ids:
        s.query(RemapProposal).filter(RemapProposal.document_id.in_(ids)).delete(synchronize_session=False)
        s.query(DownstreamRecord).filter(DownstreamRecord.document_id.in_(ids)).delete(synchronize_session=False)
        s.query(AuditEvent).filter(AuditEvent.document_id.in_(ids)).delete(synchronize_session=False)
        s.query(Document).filter(Document.id.in_(ids)).delete(synchronize_session=False)
    s.query(Baseline).filter(Baseline.doc_type == name).delete(synchronize_session=False)
    s.delete(row)
    s.flush()
    still = {d for (d,) in s.execute(select(Document.file_id).where(Document.file_id.in_(files)))}
    for other in s.scalars(select(Template)):
        still |= {x.get("file_id") for x in other.samples or []}
    for fid in files - still:
        f = s.get(StoredFile, fid)
        if f is not None:
            s.delete(f)
    s.add(AuditEvent(document_id=None, event="template_deleted",
                     detail={"template": name, "title": row.title, "documents": len(ids)}))
    s.commit()
    DOC_TYPES.pop(name, None)
    return {"deleted": name, "documents": len(ids)}


@router.post("/templates", status_code=201)
def create_template(body: TemplateCreate, p: Pipeline = Depends(pipeline)) -> dict[str, Any]:
    """Learn a new template from sample documents of one supplier's layout."""
    try:
        name = new_name(body.name.strip(), p.s)
        samples = _read_all(p.s, body.files)
        infer_template(name, body.name, [x["text"] for x in samples])  # fail before anything is stored
    except UploadError as exc:
        raise HTTPException(400, str(exc)) from exc
    row = Template(name=name, title=body.name.strip(), spec={}, samples=samples)
    p.s.add(row)
    _learn_template(p, row)
    return template_view(p.s, row, full=True)


@router.post("/templates/{name}/samples")
def add_samples(name: str, body: FilesIn, p: Pipeline = Depends(pipeline)) -> dict[str, Any]:
    """Add more normal documents and relearn: more samples give a sturdier limit."""
    row = _template_row(p.s, name)
    row.samples = [*row.samples, *_read_all(p.s, body.files)]
    try:
        _learn_template(p, row)
    except UploadError as exc:
        raise HTTPException(400, str(exc)) from exc
    return template_view(p.s, row, full=True)


@router.post("/templates/{name}/check", status_code=201)
def check_documents(name: str, body: CheckRequest, request: Request,
                    p: Pipeline = Depends(pipeline)) -> dict[str, Any]:
    """Screen new documents against the template: each one passes to delivery or is held.

    Held documents are then sent to the language model for a fix in the
    background; the reviewer only has to check and approve it."""
    row = _template_row(p.s, name)
    if row.spec.get("reader") != READER_VERSION:
        # learned with an older reader: read its samples again first, or old and new text would not line up
        try:
            _learn_template(p, row)
        except UploadError as exc:
            raise HTTPException(400, str(exc)) from exc
    files = _read_all(p.s, body.files)
    refs = [f"{f['filename']}{' · OCR' if f['method'] == 'ocr' else ''}" for f in files]
    if len(files) == 1:
        docs = [_gate(p.ingest, name, files[0]["text"], refs[0], files[0]["method"])]
    else:
        docs = _gate(p.ingest_batch, name, [f["text"] for f in files], None, body.hold_batch,
                     [f["method"] for f in files])
        for d, ref in zip(docs, refs):
            d.source_ref = ref
    for d, f in zip(docs, files):
        d.file_id = f["file_id"]
    p.s.commit()
    held = [d.id for d in docs if d.state is DocState.QUARANTINED and d.hold_reason == "drift"]
    if held and p.proposer is not None:
        start_auto_fix(request.app, held)
    return {"documents": [{**doc_summary(d), "read_as": f["method"]} for d, f in zip(docs, files)]}
