# Template-Drift Quarantine

Sits in front of a document-extraction pipeline, detects when a document's
structure has drifted from its template's learned baseline, hard-blocks it,
and has an LLM propose a one-off field remap for a human to approve.

It comes in two modes, both in the review console (`ui/`):

- **Templates** (the default view): upload a few normal documents from one
  supplier (PDF, scanned PDF or a phone photo; scans go through OCR), and a
  template is learned from them. Every new document is checked against it and
  either passes to delivery or is held. For a held document the model prepares
  a one-off fix in the background, and a reviewer checks it change by change
  (with the source files side by side and the changed lines marked) before
  releasing or rejecting it.
- **Admin**: the research harness on synthetic documents: corpus + drift
  injector, two base extractors (an anchor template extractor and a regex
  template engine), baselines, batches, and the measurement scripts below.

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
numbers carry weight. Remap results with a free local LLM come from
`scripts/eval_remap.py` (written to `data/remap-eval/`).

## Run

Needs Python 3.12+, Node 20+, and [Tesseract](https://github.com/tesseract-ocr/tesseract)
for scanned documents and photos (text PDFs work without it).

### macOS / Linux

Install Tesseract with `brew install tesseract` (macOS) or `sudo apt install tesseract-ocr` (Debian/Ubuntu).

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
npm --prefix ui install
./scripts/dev.sh          # backend on :8000, review console on http://localhost:5173
.venv/bin/pytest          # tests
```

### Windows

1. Install [Python 3.12+](https://www.python.org/downloads/windows/) (tick
   **Add python.exe to PATH**) and [Node.js 20+ LTS](https://nodejs.org).
2. For scans and photos, install Tesseract with the
   [UB Mannheim installer](https://github.com/UB-Mannheim/tesseract/wiki).
   The default folder (`C:\Program Files\Tesseract-OCR`) is found
   automatically; if you install it somewhere else, set `TDQ_TESSERACT` to the
   full path of `tesseract.exe`.
3. In PowerShell, from the project folder:

```powershell
py -3 -m venv .venv
.venv\Scripts\pip install -r requirements.txt
npm --prefix ui install
scripts\dev.cmd            # backend on :8000, review console on http://localhost:5173
.venv\Scripts\pytest       # tests
```

`scripts\dev.cmd` runs `scripts\dev.ps1` without changing PowerShell's script
policy. You can also double-click it in Explorer. Ctrl-C stops both servers.

On Windows, write the other commands in this README with backslashes and the
`.venv\Scripts\` folder. For example, `.venv/bin/python scripts/make_samples.py`
becomes `.venv\Scripts\python scripts\make_samples.py`. If a script's output
shows garbled characters such as ₹, run `$env:PYTHONUTF8 = "1"` first.

### Sample documents

To try it with realistic Indian GST documents, generate the sample sets and
follow `ANSWERS.txt` in each folder (create a template from `normal/`, then
check each file in `to-check/`):

```bash
.venv/bin/python scripts/make_samples.py    # -> data/samples/
```

The samples use Arial from macOS, Windows or Linux (`msttcorefonts`), and
fall back to Helvetica if Arial isn't found.

| Set | Layout |
|---|---|
| 1 | Tally-style e-invoice: boxed header grid, consignee/buyer blocks, CGST + SGST, HSN summary |
| 2 | Corporate purchase order: `Label: value` header, vendor/ship-to blocks, totals block |
| 3 | IT services invoice (billing-app style): inter-state IGST, SAC codes, place of supply, balance due |
| 4 | Supermarket counter receipt, 80 mm thermal: tax-inclusive prices, CGST/SGST 2.5%, round off |

Each set has an unchanged document, an unchanged scan, and four kinds of drift:
renamed labels, a reused "Total" label that now holds a different amount,
moved fields, and a new date format.

### The model

Remap proposals use a free LLM only; the console's **Model** switch picks
one, and the choice is kept across restarts.

- **Local** (default): [Ollama](https://ollama.com), `ollama pull qwen2.5:7b`, then `ollama serve`.
- **Groq**: Groq's free tier; put `GROQ_API_KEY=...` in a `.env` file in the project root.
  On Windows, Ollama has an installer at [ollama.com/download](https://ollama.com/download)
  that runs it in the background, so `ollama serve` isn't needed.
- Also: `TDQ_LLM_PROVIDER=openrouter` with a `:free` model (paid OpenRouter
  models are refused), or `TDQ_LLM_PROVIDER=custom` with `TDQ_LLM_BASE_URL`
  for any OpenAI-compatible free tier.

Without a reachable model, reviewers fix documents by hand; the same release
checks apply. The remap output schema is built per document so the model can
only name labels that are in it. Storage is SQLite at `data/tdq.sqlite3`
(`TDQ_DB_PATH` overrides the file); `.env` and `data/` are git-ignored.

Evidence scripts:

```bash
scripts/measure.py [--extractor regex]           # one seed, both baselines compared
scripts/evidence.py                              # 5 seeds x 2 extractors, trade-off curve, ablation
scripts/eval_remap.py --n 10                     # LLM remap proposals vs ground truth
scripts/independent.py generate|measure|remap    # LLM-written vendor redesigns
scripts/benchmark_charts.py                      # docs/benchmarks/: what each part adds, with charts
```

## API

| Method | Path | |
|---|---|---|
| POST | `/api/baselines/{doc_type}/learn` | learn from `texts`, or synthetic docs if omitted |
| POST | `/api/documents` | ingest `{doc_type, text}` → PASSED or QUARANTINED |
| POST | `/api/batches` | screen `{doc_type, texts[]}` together; one drifted doc holds the batch |
| POST | `/api/documents/{id}/release` | release a document held only by its batch |
| POST | `/api/demo/documents` | generate + ingest `{doc_type, scenario}`; returns ground truth |
| POST | `/api/demo/batches` | generate + screen a batch of `size`, the last one drifted by `scenario` |
| GET | `/api/documents?state=QUARANTINED` | quarantine queue |
| GET | `/api/documents/{id}` | drift reasons, extraction, proposals, audit trail |
| POST | `/api/documents/{id}/remap` | ask the LLM for a remap proposal; `{mode: "manual"}` opens one for the reviewer to fill in |
| GET | `/api/llm` | the remap model in use, whether it answers, and the options |
| POST | `/api/proposals/{id}/decision` | `{action: approve|edit|reject, reviewer, edits?, note?, override?}`; 422 if patched values fail the checks |
| GET | `/api/downstream` | what reached downstream |
| GET | `/api/stats` | counts by state |
| POST | `/api/files` | upload a file `{filename, content_b64}`; returns how it was read (text layer or OCR) |
| GET | `/api/files/{id}`, `/preview.png`, `/boxes` | the file, a page image, and text positions (display only) |
| GET / POST | `/api/templates` | list templates; create one from 3+ normal files |
| GET / DELETE | `/api/templates/{name}` | a template with its samples; remove it with its documents |
| POST | `/api/templates/{name}/samples` | add normal files and relearn |
| POST | `/api/templates/{name}/check` | check new files; held ones get a fix prepared in the background |
| POST | `/api/llm` | switch the remap model `{provider: ollama|groq}`; pending fixes restart on it |

## Layout

- `ui/` React + Vite review console: templates, checks, review queue, fix review, delivered records
- `site/` React + Vite explainer and docs site (`npm --prefix site run dev`)
- `backend/app/drift/` the mechanism: reading files (`templates.py`), fingerprints, scorer, gate, remap, comparison
- `backend/tests/` pytest suite (`.venv/bin/pytest`)
- `scripts/` dev server (`dev.sh`; `dev.cmd`/`dev.ps1` on Windows), sample generator, evidence and benchmark scripts
- `docs/benchmarks/` benchmarks: what detection, the hard gate and the remap each add
