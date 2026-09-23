# Working on this repo

- Keep the live dashboard current: after starting, finishing or blocking any
  tracked task, run `scripts/progress.py task <id> <status>`; update `focus`
  when switching work; log decisions and record metrics as they're measured.
  Run `scripts/progress.py show` for task ids.
- Stay inside the four-step mechanism and the novelty guardrails listed in the
  tracker (text/field-schema signals only; one-off remap patches, no template
  regeneration, no reusable patch library; target high-confidence wrong values).
  If a change would touch one, mark it with `scripts/progress.py guardrail`.
- Run `./scripts/dev.sh` for the backend (:8000) and dashboard (:5173).
