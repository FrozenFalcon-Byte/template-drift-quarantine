# Template-Drift Quarantine

Sits in front of a document-extraction pipeline, detects when a document's
structure has drifted from its template's learned baseline, hard-blocks it,
and has an LLM propose a one-off field remap for a human to approve.

The backend is built: synthetic corpus + drift injector, two base extractors
(an anchor template extractor and a regex template engine), baseline
fingerprints, the drift scorer, the quarantine gate with batch hold, the LLM
remap step with release verification, and measurement harnesses. The patent
working papers are in `docs/patent/`. The approval UI is next. A temporary
live dashboard tracks build progress.

## How it works

1. **Baseline** (`backend/app/drift/fingerprint.py`): per document type, learn
   labels and their frequency, which label each field is bound to, value kinds,
   format and identifier patterns, null rates, section/label ordering, and value
   invariants discovered in the corpus (an amount that is the sum of two others,
   a date that never precedes another). Text and field schema only; no OCR geometry.
2. **Drift check** (`scorer.py`): weighted distance across field-set overlap,
   label binding, type consistency, pattern conformance, broken invariants,
   required-field nulls and ordering. Threshold = p99.5 of held-out clean scores + 0.02.
3. **Quarantine** (`gate.py`): documents over the threshold become QUARANTINED.
   `_deliver` is the only writer to the downstream table and refuses held documents.
4. **Remap proposal** (`remap.py`): a LangGraph graph (propose → validate →
   retry) asks a free LLM (local Ollama by default) to align each template field with a label in *this*
   document. A reviewer approves, edits or rejects it. On approval the document
   is re-extracted with that one-off patch and released. Patches are never reused.

## Results so far (synthetic, `scripts/measure.py`)

Eight drift scenarios, including `label_reuse`: a field moves to a new label
and its old label now holds a different value of the same kind. A template
extractor reads that at full confidence, so it is the case confidence routing
cannot catch.

| | seed 0 | seed 1 |
|---|---|---|
| Silent errors that are high-confidence (≥ 0.8) | 60.3% | 61.3% |
| High-confidence silent errors caught by quarantine | 92.1% | 93.2% |
| Drifted docs with a wrong value, no detector | 43.4% | 42.9% |
| Docs with wrong values caught by confidence routing (0.8) | 41.7% | 41.4% |
| Docs with wrong values caught by drift quarantine | 93.9% | 94.6% |
| Residual drifted docs still delivering a wrong value | 2.7% | 2.3% |
| False quarantines on clean docs | 0% | 0% |
| Benign drift quarantined anyway | 69.6% | 69.5% |

Confidence routing at stricter thresholds, same documents (seed 0):

| threshold | docs with errors caught | clean docs sent to review |
|---|---|---|
| 0.80 | 41.7% | 0% |
| 0.90 | 70.3% | 0% |
| 0.95 | 71.5% | 0% |
| 0.99 | 100% | 100% |

The roughly 22% of wrong values above 0.95 all come from label reuse.
What quarantine still misses is label reuse on dates and counts where the new
value has the same format, a plausible range and a valid order.

Caveats: the corpus, extractor confidences and detector were written
together, so these are upper bounds. In particular the extractor's confidence
reflects how a value was found, which makes confidence routing look strong at
0.9+. A real extractor on real vendor layout changes is needed before these
numbers carry weight. Remap acceptance needs a live LLM run.

## Run

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
npm --prefix dashboard install
./scripts/dev.sh          # backend on :8000, dashboard on http://localhost:5173
.venv/bin/pytest          # tests
scripts/measure.py        # technical-effect numbers
```

Remap proposals use a free LLM only. The default is a local model through
[Ollama](https://ollama.com) (`ollama serve`, model `qwen2.5:7b`); nothing is
billed. The remap output schema is built per document so the model can only
name labels that are in it. Other free options: `TDQ_LLM_PROVIDER=openrouter`
with a `:free` model (paid OpenRouter models are refused), or
`TDQ_LLM_PROVIDER=custom` with `TDQ_LLM_BASE_URL` for any OpenAI-compatible
free tier. Settings can live in `.env` (git-ignored). Storage is SQLite at
`data/tdq.sqlite3` (`TDQ_DB_PATH` overrides the file).

Evidence scripts:

```bash
scripts/measure.py [--extractor regex]           # one seed, both baselines compared
scripts/evidence.py                              # 5 seeds x 2 extractors, trade-off curve, ablation
scripts/eval_remap.py --n 10                     # LLM remap proposals vs ground truth
scripts/independent.py generate|measure|remap    # LLM-written vendor redesigns
```

## API

| Method | Path | |
|---|---|---|
| POST | `/api/baselines/{doc_type}/learn` | learn from `texts`, or synthetic docs if omitted |
| POST | `/api/documents` | ingest `{doc_type, text}` → PASSED or QUARANTINED |
| POST | `/api/batches` | screen `{doc_type, texts[]}` together; one drifted doc holds the batch |
| POST | `/api/documents/{id}/release` | release a document held only by its batch |
| POST | `/api/demo/documents` | generate + ingest `{doc_type, scenario}`; returns ground truth |
| GET | `/api/documents?state=QUARANTINED` | quarantine queue |
| GET | `/api/documents/{id}` | drift reasons, extraction, proposals, audit trail |
| POST | `/api/documents/{id}/remap` | ask the LLM for a remap proposal |
| POST | `/api/proposals/{id}/decision` | `{action: approve|edit|reject, reviewer, edits?, note?, override?}`; 422 if patched values fail the checks |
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
- `backend/app/drift/` the mechanism, extractors, harnesses
- `docs/patent/` prior-art search, evidence, draft specification and claims, figures
- `backend/tests/` pytest suite (`.venv/bin/pytest`)
