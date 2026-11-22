"""Product mode: templates learned from uploaded files, documents checked against them."""

import base64
import io
import random
import shutil

import pytest
from app import main
from app.db import make_sessionmaker
from app.drift.corpus import generate, inject_drift
from app.drift.doctypes import BUILTIN, DOC_TYPES
from app.drift.templates import Upload, infer_template, normalize, read_upload
from fastapi.testclient import TestClient


def b64(data: bytes | str) -> str:
    return base64.b64encode(data.encode() if isinstance(data, str) else data).decode()


def as_pdf_like(doc) -> str:
    """The same invoice as a PDF text layer often reads: no colons, columns split by spaces."""
    lines = [doc.spec.title]
    for sec in doc.sections:
        lines.append(sec.name.upper())
        lines += [f"{ln.label:<24}{ln.value}" for ln in sec.lines]
        lines.append("Thank you for your business 2025")
    return "\n".join(lines)


@pytest.fixture
def client():
    main.app.state.sessionmaker = make_sessionmaker("sqlite:///:memory:")
    main.app.state.proposer = None
    with TestClient(main.app) as c:
        yield c
    del main.app.state.sessionmaker, main.app.state.proposer
    for name in [n for n in DOC_TYPES if n not in BUILTIN]:
        del DOC_TYPES[name]


def test_normalize_rebuilds_label_value_lines():
    doc = generate("invoice", random.Random(1))
    text = normalize(as_pdf_like(doc))
    assert text.splitlines()[0] == "TAX INVOICE"
    assert "== Totals ==" in text and "Thank you" not in text
    total = next(ln for s in doc.sections for ln in s.lines if ln.label == "Total")
    assert f"Total: {total.value}" in text


def test_infer_template_from_samples():
    rng = random.Random(2)
    texts = [normalize(as_pdf_like(generate("invoice", rng))) for _ in range(8)]
    spec = infer_template("acme", "Acme", texts)
    kinds = {f.label: f.kind for f in spec.fields}
    assert kinds["Total"] == "money" and kinds["Invoice Date"] == "date" and kinds["Invoice No"] == "id"
    assert [s.name for s in spec.sections] == ["Invoice Details", "Bill To", "Totals"]


def test_product_flow_and_scoping(client):
    rng = random.Random(3)
    files = [{"filename": f"s{i}.txt", "content_b64": b64(as_pdf_like(generate("invoice", rng)))} for i in range(6)]
    r = client.post("/api/templates", json={"name": "Acme Invoices", "files": files})
    assert r.status_code == 201, r.text
    t = r.json()
    assert t["name"] == "acme_invoices" and t["fields"] == 10 and not t["in_sample"] and t["threshold"] > 0  # leave-one-out, not in-sample

    clean = generate("invoice", rng)
    drifted = inject_drift(generate("invoice", rng), "relabel_swap", rng)
    r = client.post("/api/templates/acme_invoices/check",
                    json={"files": [{"filename": "new.txt", "content_b64": b64(as_pdf_like(clean))}]})
    assert r.json()["documents"][0]["state"] == "PASSED"
    r = client.post("/api/templates/acme_invoices/check",
                    json={"files": [{"filename": "changed.txt", "content_b64": b64(as_pdf_like(drifted))}]})
    held = r.json()["documents"][0]
    assert held["state"] == "QUARANTINED" and held["source_ref"] == "changed.txt"

    # Product and admin views never mix.
    client.post("/api/baselines/invoice/learn", json={"synthetic_count": 60})
    assert {d["doc_type"] for d in client.get("/api/documents", params={"scope": "product"}).json()} == {"acme_invoices"}
    assert client.get("/api/documents", params={"scope": "admin"}).json() == []
    assert [b["doc_type"] for b in client.get("/api/baselines", params={"scope": "admin"}).json()] == ["invoice"]
    assert {t["name"] for t in client.get("/api/doc-types", params={"scope": "admin"}).json()} == set(BUILTIN)
    stats = client.get("/api/stats", params={"scope": "product"}).json()
    assert stats["documents"]["QUARANTINED"] == 1 and stats["templates"] == 1

    # Duplicate and built-in names are refused; unreadable files explain why.
    assert client.post("/api/templates", json={"name": "Acme Invoices", "files": files}).status_code == 400
    assert client.post("/api/templates", json={"name": "invoice", "files": files}).status_code == 400
    bad = client.post("/api/templates", json={"name": "x2", "files": [{"filename": "a.docx", "content_b64": b64("x")}]})
    assert bad.status_code == 400 and "unsupported" in bad.json()["detail"]


def test_templates_survive_restart(client):
    rng = random.Random(4)
    files = [{"filename": f"s{i}.txt", "content_b64": b64(generate("invoice", rng).render())} for i in range(3)]
    assert client.post("/api/templates", json={"name": "Kept", "files": files}).status_code == 201
    del DOC_TYPES["kept"]
    with TestClient(main.app):  # lifespan runs again, as on a restart
        assert "kept" in DOC_TYPES


def test_llm_switch_needs_groq_key(client, monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr("app.drift.api.load_env", lambda: None)
    r = client.post("/api/llm", json={"provider": "groq"})
    assert r.status_code == 400 and "GROQ_API_KEY" in r.json()["detail"]
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    r = client.post("/api/llm", json={"provider": "groq"})
    assert r.status_code == 200 and r.json()["provider"] == "groq" and r.json()["model"] == "openai/gpt-oss-20b"
    assert {o["id"]: o["ready"] for o in r.json()["options"]} == {"ollama": True, "groq": True}


@pytest.mark.skipif(shutil.which("tesseract") is None, reason="tesseract not installed")
def test_scanned_image_goes_through_ocr():
    from PIL import Image, ImageDraw, ImageFont

    try:
        font = ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", 30)
    except OSError:
        pytest.skip("no Arial font to render a test scan")
    img = Image.new("RGB", (1400, 500), "white")
    d = ImageDraw.Draw(img)
    for i, (label, value) in enumerate([("Invoice No", "INV-48213"), ("Total", "12,399.44")]):
        d.text((100, 100 + i * 60), label, font=font, fill="black")
        d.text((700, 100 + i * 60), value, font=font, fill="black")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    r = read_upload(Upload("scan.png", b64(buf.getvalue())))
    assert r.method == "ocr"
    text = normalize(r.text)
    assert "Invoice No: INV-48213" in text and "Total: 12,399.44" in text


def test_few_samples_still_learn_value_rules(client):
    """The case that matters most: an old label reused for a different value.
    Its layout barely changes, so only the learned sum rule catches it."""
    rng = random.Random(5)
    files = [{"filename": f"s{i}.txt", "content_b64": b64(as_pdf_like(generate("invoice", rng)))} for i in range(8)]
    t = client.post("/api/templates", json={"name": "Few", "files": files}).json()
    invs = t["baseline"]["fingerprint"]["invariants"]
    assert {"sum", "before"} <= {i["type"] for i in invs}
    # Every reused *money* label breaks subtotal + tax = total and is held. (A
    # reused date that still falls in order can slip through: the residual the
    # main experiment also measures.)
    money = held = 0
    for seed in range(40):
        r = random.Random(100 + seed)
        reused = inject_drift(generate("invoice", r), "label_reuse", r)
        if not any("different money value" in op for op in reused.drift):
            continue
        d = client.post("/api/templates/few/check",
                        json={"files": [{"filename": f"r{seed}.txt", "content_b64": b64(as_pdf_like(reused))}]}).json()
        money += 1
        held += d["documents"][0]["state"] == "QUARANTINED"
    assert money >= 5 and held == money


def test_too_few_samples_learn_no_value_rules(client):
    rng = random.Random(6)
    files = [{"filename": f"s{i}.txt", "content_b64": b64(generate("invoice", rng).render())} for i in range(3)]
    t = client.post("/api/templates", json={"name": "Three", "files": files}).json()
    assert t["baseline"]["fingerprint"]["invariants"] == []


def test_files_are_kept_and_compared(client):
    """Upload one file at a time, learn from the uploads, then see where a held document differs."""
    rng = random.Random(7)
    ids = []
    for i in range(6):
        r = client.post("/api/files", json={"filename": f"s{i}.txt", "content_b64": b64(as_pdf_like(generate("invoice", rng)))})
        assert r.status_code == 201 and r.json()["method"] == "text" and r.json()["lines"] >= 9
        ids.append(r.json()["file_id"])
    t = client.post("/api/templates", json={"name": "Kept files",
                                             "files": [{"filename": f"s{i}.txt", "file_id": f} for i, f in enumerate(ids)]}).json()
    assert [s["file_id"] for s in t["samples"]] == ids
    assert client.get(f"/api/files/{ids[0]}").content.decode().startswith("TAX INVOICE")

    drifted = inject_drift(generate("invoice", rng), "relabel_swap", rng)
    up = client.post("/api/files", json={"filename": "new.txt", "content_b64": b64(as_pdf_like(drifted))}).json()
    d = client.post("/api/templates/kept_files/check", json={"files": [{"filename": "new.txt", "file_id": up["file_id"]}]}).json()
    doc = client.get(f"/api/documents/{d['documents'][0]['id']}").json()
    assert doc["file_id"] == up["file_id"] and doc["template"]["sample"]["file_id"] == ids[0]
    cmp = doc["comparison"]
    assert cmp["changes"] and any(r["status"] != "ok" for s in cmp["sections"] for r in s["rows"])

    assert client.post("/api/files", json={"filename": "a.docx", "content_b64": b64("x")}).status_code == 400
    assert client.get("/api/files/nope").status_code == 404

    # Removing the template takes its documents and its now-unused files with it.
    r = client.delete("/api/templates/kept_files")
    assert r.status_code == 200 and r.json()["documents"] == 1
    assert client.get("/api/templates/kept_files").status_code == 404
    assert client.get(f"/api/documents/{doc['id']}").status_code == 404
    assert client.get(f"/api/files/{ids[0]}").status_code == 404
    assert client.delete("/api/templates/kept_files").status_code == 404


class _EchoProposer:
    """Stands in for the language model: proposes the labels the extractor already used."""

    def __init__(self):
        self.calls = 0

    def propose(self, ctx):
        from app.drift.remap import RemapResult

        self.calls += 1
        return RemapResult(mapping={f["field"]: {"label": None, "confidence": 0.5, "reason": "test"} for f in ctx.schema},
                           summary="test proposal", model="echo")


def test_held_documents_get_a_fix_automatically(client):
    rng = random.Random(9)
    files = [{"filename": f"s{i}.txt", "content_b64": b64(as_pdf_like(generate("invoice", rng)))} for i in range(6)]
    client.post("/api/templates", json={"name": "Auto", "files": files})
    fake = _EchoProposer()
    main.app.state.proposer = fake
    clean = generate("invoice", rng)
    drifted = inject_drift(generate("invoice", rng), "relabel_swap", rng)
    r = client.post("/api/templates/auto/check", json={"hold_batch": False, "files": [
        {"filename": "ok.txt", "content_b64": b64(as_pdf_like(clean))},
        {"filename": "changed.txt", "content_b64": b64(as_pdf_like(drifted))}]}).json()
    held = [d for d in r["documents"] if d["state"] == "QUARANTINED"]
    main.app.state.last_fix_thread.join(10)  # the fix runs on its own thread
    assert len(held) == 1 and fake.calls == 1  # only the held one, and only once
    doc = client.get(f"/api/documents/{held[0]['id']}").json()
    assert doc["proposals"][0]["status"] == "pending" and doc["proposals"][0]["model"] == "echo"
    assert not doc["fixing"] and doc["fix_error"] is None


class _SlowProposer(_EchoProposer):
    """A model that is still thinking when the reviewer switches models."""

    def __init__(self, gate):
        super().__init__()
        self.gate = gate

    def propose(self, ctx):
        self.gate.wait(10)
        return super().propose(ctx)


def test_switching_model_restarts_pending_fixes(client, monkeypatch):
    import threading

    from app.drift import api

    rng = random.Random(10)
    files = [{"filename": f"s{i}.txt", "content_b64": b64(as_pdf_like(generate("invoice", rng)))} for i in range(6)]
    client.post("/api/templates", json={"name": "Switch", "files": files})
    release = threading.Event()
    old = _SlowProposer(release)
    main.app.state.proposer = old
    drifted = inject_drift(generate("invoice", rng), "relabel_swap", rng)
    r = client.post("/api/templates/switch/check", json={"files": [
        {"filename": "changed.txt", "content_b64": b64(as_pdf_like(drifted))}]}).json()
    doc_id = r["documents"][0]["id"]
    old_thread = main.app.state.last_fix_thread

    new = _EchoProposer()
    monkeypatch.setattr(api, "GraphProposer", lambda llm: new)
    monkeypatch.setattr(api, "ChatLLM", lambda provider: None)
    r = client.post("/api/llm", json={"provider": "ollama"})
    assert r.status_code == 200 and r.json()["restarted"] == 1
    main.app.state.last_fix_thread.join(10)
    release.set()  # the old model answers late; its answer is dropped
    old_thread.join(10)
    props = client.get(f"/api/documents/{doc_id}").json()["proposals"]
    assert new.calls == 1 and len(props) == 1 and props[0]["model"] == "echo"
    assert api._FIXING == {}


def test_model_choice_survives_restart(client, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.setattr("app.drift.api.load_env", lambda: None)
    assert client.post("/api/llm", json={"provider": "groq"}).status_code == 200
    del main.app.state.proposer
    with TestClient(main.app):  # lifespan runs again, as on a restart
        assert main.app.state.proposer.llm.provider == "groq"
