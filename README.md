# Template-Drift Quarantine

Sits in front of a document-extraction pipeline, detects when a document's
structure has drifted from its template's learned baseline, hard-blocks it,
and has an LLM propose a one-off field remap for a human to approve.

The backend is built: synthetic corpus + drift injector, a template extractor
(the base layer), baseline fingerprints, the drift scorer, the quarantine gate,
the LLM remap step, and a measurement harness. The approval UI is next. A
temporary live dashboard tracks build progress.

## How it works

1. **Baseline** (`backend/app/drift/fingerprint.py`): per document type, learn
   labels and their frequency, which label each field is bound to, value kinds,
   format patterns, null rates, and section/label ordering. Text and field schema
   only; no OCR geometry.
2. **Drift check** (`scorer.py`): weighted distance across field-set overlap,
   label binding, type consistency, pattern conformance, required-field nulls
   and ordering. Threshold = p99.5 of held-out clean scores + 0.02.
3. **Quarantine** (`gate.py`): documents over the threshold become QUARANTINED.
   `_deliver` is the only writer to the downstream table and refuses held documents.
4. **Remap proposal** (`remap.py`): a LangGraph graph (propose → validate →
   retry) asks Claude to align each template field with a label in *this*
   document. A reviewer approves, edits or rejects it. On approval the document
   is re-extracted with that one-off patch and released. Patches are never reused.

## Results so far (synthetic, `scripts/measure.py`)

| | seed 0 | seed 1 |
|---|---|---|
| Silent errors that are high-confidence | 48.8% | 52.0% |
| High-confidence silent errors caught | 100% | 100% |
| Drifted docs with a wrong value, no detector | 35.6% | 35.3% |
| Docs with wrong values caught by confidence routing | 58.4% | 54.3% |
| Docs with wrong values caught by drift quarantine | 100% | 100% |
| False quarantines on clean docs | 0% | 0% |
| Benign drift quarantined anyway | 70.8% | 71.6% |
| Median detector latency | 0.13 ms | — |

These are upper bounds: the corpus and the detector were written together.
Remap acceptance needs a live LLM run.

## Run

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
npm --prefix dashboard install
./scripts/dev.sh          # backend on :8000, dashboard on http://localhost:5173
.venv/bin/pytest          # tests
scripts/measure.py        # technical-effect numbers
```

Remap proposals need Anthropic credentials (`ANTHROPIC_API_KEY`). The model
defaults to `claude-opus-5`; override with `TDQ_REMAP_MODEL`. Storage is SQLite
at `data/tdq.sqlite3` unless `DATABASE_URL` points at Postgres
(`postgresql+psycopg://...`).

## API

| Method | Path | |
|---|---|---|
| POST | `/api/baselines/{doc_type}/learn` | learn from `texts`, or synthetic docs if omitted |
| POST | `/api/documents` | ingest `{doc_type, text}` → PASSED or QUARANTINED |
| POST | `/api/demo/documents` | generate + ingest `{doc_type, scenario}`; returns ground truth |
| GET | `/api/documents?state=QUARANTINED` | quarantine queue |
| GET | `/api/documents/{id}` | drift reasons, extraction, proposals, audit trail |
| POST | `/api/documents/{id}/remap` | ask the LLM for a remap proposal |
| POST | `/api/proposals/{id}/decision` | `{action: approve|edit|reject, reviewer, edits?}` |
| GET | `/api/downstream` | what reached downstream |
| GET | `/api/stats` | counts by state |

## Updating progress

`progress/progress.json` is the source of truth. Edit it through the CLI; open
dashboards update within half a second over Server-Sent Events.

```bash
scripts/progress.py show
scripts/progress.py task p2.1 active
scripts/progress.py task p2.1 done --note "fingerprints stored per template"
scripts/progress.py focus "Writing the drift scorer"
scripts/progress.py log decision "Jaccard for field-set overlap" --phase p3
scripts/progress.py metric detection_rate 94.2
scripts/progress.py question answer llm "Azure OpenAI"
```

## Layout

- `backend/app/progress/` tracker schema, file watcher and `/api/progress` + `/api/progress/stream`
- `dashboard/` React + Vite live dashboard (temporary)
- `scripts/progress.py` tracker CLI
- `backend/tests/` pytest suite (`.venv/bin/pytest`)
