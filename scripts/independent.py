#!/usr/bin/env python3
"""Independent drift corpus: generate LLM-written vendor redesigns, then measure on them.

    scripts/independent.py generate --model llama3.1:8b --n 40         # per doc type, local Ollama
    scripts/independent.py measure                                       # both extractors
    scripts/independent.py remap --model qwen2.5:7b                    # step 4 on the held ones

Use a generator from a different model family than the remap model.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.config import load_env  # noqa: E402
from app.drift.doctypes import DOC_TYPES  # noqa: E402
from app.drift.extract import extract  # noqa: E402
from app.drift.extract_regex import extract_regex  # noqa: E402
from app.drift.fingerprint import fingerprint  # noqa: E402
from app.drift.independent import generate_corpus, load  # noqa: E402
from app.drift.independent_eval import baselines, measure  # noqa: E402
from app.drift.remap import ChatLLM  # noqa: E402
from app.drift.remap_eval import Case, evaluate_text, summarize  # noqa: E402
from app.drift.scorer import score  # noqa: E402

CORPUS = ROOT / "data" / "independent" / "corpus.jsonl"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["generate", "measure", "remap"])
    ap.add_argument("--model")
    ap.add_argument("--provider", choices=["ollama", "openrouter", "custom"], default=None)
    ap.add_argument("--n", type=int, default=40)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    load_env()

    if args.cmd == "generate":
        llm = ChatLLM(model=args.model or "llama3.1:8b", provider=args.provider)
        for t in DOC_TYPES:
            generate_corpus(llm, t, args.n, CORPUS, args.seed)
        return

    docs = load(CORPUS)
    if not docs:
        sys.exit(f"no corpus at {CORPUS}; run the generate step first")

    if args.cmd == "measure":
        result = {name: measure(docs, ex) for name, ex in (("template", extract), ("regex", extract_regex))}
        (CORPUS.parent / "results.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        for name, r in result.items():
            print(f"\n{name} extractor")
            print(json.dumps({k: v for k, v in r.items() if k not in ("rows", "per_brief")}, indent=1))
        return

    llm = ChatLLM(model=args.model, provider=args.provider)
    envs = baselines({d.doc_type for d in docs})
    out = CORPUS.parent / f"remap-{llm.model.replace('/', '_').replace(':', '_')}.jsonl"
    done = {json.loads(x)["key"]: json.loads(x) for x in out.read_text(encoding="utf-8").splitlines()} if out.exists() else {}
    for d in docs:
        base, threshold = envs[d.doc_type]
        s = score(fingerprint(extract(d.text, d.doc_type)), base, threshold)
        if not s.drifted or (d.key in done and done[d.key]["outcome"] != "failed"):
            continue
        case = evaluate_text(d.key, d.doc_type, d.brief[:40], d.changes, d.text, d.truth, d.labels,
                             s.as_dict(), base, llm)
        from dataclasses import asdict
        done[d.key] = asdict(case)
        out.write_text("".join(json.dumps(c) + "\n" for c in done.values()), encoding="utf-8")
        print(f"{d.key:26} {case.outcome:12} {case.fields_correct}/{case.fields} {case.error or ''}", flush=True)
    summary = summarize([Case(**c) for c in done.values()])
    out.with_suffix(".json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
