# Template-Drift Quarantine

Sits in front of a document-extraction pipeline, detects when a document's
structure has drifted from its template's learned baseline, hard-blocks it,
and has an LLM propose a one-off field remap for a human to approve.

Right now the repo holds the foundations: a build tracker and a temporary live
dashboard that shows progress while the system is built.

## Run

```bash
python3 -m venv .venv && .venv/bin/pip install fastapi 'uvicorn[standard]' pydantic pytest httpx
npm --prefix dashboard install
./scripts/dev.sh          # backend on :8000, dashboard on http://localhost:5173
```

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
