import pytest
from fastapi.testclient import TestClient

from app import main
from app.db import make_sessionmaker
from app.drift.remap import FieldMapping, GraphProposer, RemapOutput


class LabelOracle:
    """Fake LLM that reads the right labels from the ground truth the demo endpoint returns."""

    model = "fake"
    where: dict[str, str | None] = {}

    def complete(self, system, user):
        return RemapOutput(
            mappings=[FieldMapping(field=f, label=lbl, confidence=0.9, reason="t") for f, lbl in self.where.items()],
            summary="t",
        )


@pytest.fixture
def client(monkeypatch):
    main.app.state.sessionmaker = make_sessionmaker("sqlite:///:memory:")
    main.app.state.proposer = None
    with TestClient(main.app) as c:
        yield c
    del main.app.state.sessionmaker, main.app.state.proposer


def test_full_flow(client):
    assert client.post("/api/baselines/invoice/learn", json={"synthetic_count": 150}).status_code == 200

    clean = client.post("/api/demo/documents", json={"doc_type": "invoice", "seed": 1}).json()
    assert clean["state"] == "PASSED"

    held = client.post("/api/demo/documents", json={"doc_type": "invoice", "scenario": "relabel_swap", "seed": 3}).json()
    assert held["state"] == "QUARANTINED"
    assert client.get("/api/documents", params={"state": "QUARANTINED"}).json()[0]["id"] == held["id"]

    # No LLM configured -> clear 503, document stays held.
    assert client.post(f"/api/documents/{held['id']}/remap").status_code == 503

    # Recover each field's label in this document from the truth values.
    lines = {v: lbl for sec in held["text"].split("== ")[1:] for line in sec.splitlines()[1:]
             for lbl, v in [line.split(": ", 1)]}
    fields = held["extraction"]["fields"]
    oracle = LabelOracle()
    oracle.where = {
        name: next((lbl for v, lbl in lines.items()
                    if held["ground_truth"]["values"][name] is not None
                    and _norm(v, fields[name]["kind"]) == held["ground_truth"]["values"][name]), None)
        for name in fields
    }
    main.app.state.proposer = GraphProposer(oracle)

    proposal = client.post(f"/api/documents/{held['id']}/remap").json()
    assert proposal["status"] == "pending"
    done = client.post(f"/api/proposals/{proposal['id']}/decision", json={"action": "approve", "reviewer": "me"}).json()
    assert done["state"] == "RELEASED"

    records = {r["document_id"]: r for r in client.get("/api/downstream").json()}
    assert records[held["id"]]["values"] == held["ground_truth"]["values"]
    assert client.get("/api/stats").json()["documents"] == {"PASSED": 1, "QUARANTINED": 0, "RELEASED": 1, "REJECTED": 0}

    # Deciding twice is refused.
    again = client.post(f"/api/proposals/{proposal['id']}/decision", json={"action": "approve", "reviewer": "me"})
    assert again.status_code == 409


def test_unknown_doc_type(client):
    assert client.post("/api/baselines/nope/learn", json={}).status_code == 404


def _norm(v, kind):
    from app.drift.values import normalize
    return normalize(v, kind)


def test_manual_remap_without_llm(client):
    client.post("/api/baselines/invoice/learn", json={"synthetic_count": 150})
    held = client.post("/api/demo/documents", json={"doc_type": "invoice", "scenario": "relabel_swap", "seed": 3}).json()
    assert held["lines"] and {"section", "label", "value"} <= set(held["lines"][0])

    proposal = client.post(f"/api/documents/{held['id']}/remap", json={"mode": "manual"}).json()
    assert proposal["model"] == "manual" and set(proposal["mapping"]) == set(held["extraction"]["fields"])

    # The reviewer points each field at the label that carries its true value.
    truth = held["ground_truth"]["values"]
    kinds = {n: f["kind"] for n, f in held["extraction"]["fields"].items()}
    edits = {name: next((ln["label"] for ln in held["lines"]
                         if truth[name] is not None and _norm(ln["value"], kinds[name]) == truth[name]), None)
             for name in truth}
    done = client.post(f"/api/proposals/{proposal['id']}/decision",
                       json={"action": "edit", "reviewer": "me", "edits": edits}).json()
    assert done["state"] == "RELEASED"
    assert client.get("/api/llm").json()["configured"] is False
