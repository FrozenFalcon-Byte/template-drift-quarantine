#!/usr/bin/env python3
"""Run step 4 (LLM remap proposals) on quarantined documents and score them against ground truth.

    scripts/eval_remap.py --n 20                               # 20 held docs per type, default model
    scripts/eval_remap.py --model llama3.1:8b --n 20                  # another local model
    scripts/eval_remap.py --provider openrouter --model qwen/qwen3.8-27b:free --n 5 --pause 4

Results append to data/remap-eval/<model>-seed<N>.jsonl as they finish, so an
interrupted run resumes where it stopped. The summary goes to the matching .json.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import load_env  # noqa: E402
from app.drift.remap import DEFAULT_MODEL, ChatLLM  # noqa: E402
from app.drift.remap_eval import run  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default=None, help=f"model id (default {DEFAULT_MODEL} on local Ollama)")
    ap.add_argument("--provider", choices=["ollama", "openrouter", "custom"], default=None)
    ap.add_argument("--n", type=int, default=20, help="quarantined documents per document type")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--types", nargs="*")
    ap.add_argument("--pause", type=float, default=0.0, help="seconds between calls (free-tier rate limits)")
    args = ap.parse_args()

    load_env()
    llm = ChatLLM(model=args.model, provider=args.provider)
    slug = llm.model.replace("/", "_").replace(":", "_")
    out = ROOT / "data" / "remap-eval" / f"{slug}-seed{args.seed}.jsonl"
    summary = run(llm, args.n, out, args.seed, args.types, args.pause)
    out.with_suffix(".json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "per_scenario"}, indent=2))


if __name__ == "__main__":
    main()
