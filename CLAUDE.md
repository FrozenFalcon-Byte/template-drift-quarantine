# Working on this repo

- Stay inside the four-step mechanism and the novelty guardrails: text/field-schema
  signals only (no OCR geometry or pixels as the drift signal); one-off remap
  patches per document, no template regeneration, no reusable patch library;
  a hard quarantine gate, not confidence routing; target high-confidence wrong values.
- Remap LLMs must be free (local Ollama by default; Groq free tier via GROQ_API_KEY; OpenRouter `:free` only).
- Run `./scripts/dev.sh` for the backend (:8000) and the review console (:5173).
