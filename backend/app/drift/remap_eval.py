"""Measure step 4 against ground truth: how good are the LLM's remap proposals?

Only documents the gate actually quarantines are used, since those are the
only ones a proposal is ever made for. For each, the proposal is compared with
the label that really holds each field in that document, the patch is applied,
and the post-remap release checks are run. Outcomes per document:

  accepted       every field mapped correctly; checks pass; a reviewer approves as-is
  caught         some field wrong, and the release checks block it
  would_leak     some field wrong, but the patched values pass the checks, so
                 only the reviewer stands between it and downstream
  false_block    every field correct, but the checks block release
  failed         no usable proposal (API error, malformed output)
"""

from __future__ import annotations

import json
import time
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from .corpus import Document, make_corpus, make_drifted
from .doctypes import DOC_TYPES
from .extract import extract
from .fingerprint import fingerprint, learn_baseline
from .remap import LLM, GraphProposer, RemapContext, RemapError
from .scorer import calibrate, release_issues, score


@dataclass
class Case:
    key: str
    doc_type: str
    scenario: str
    drift: list[str]
    outcome: str
    fields: int = 0
    fields_correct: int = 0
    wrong_fields: list[str] = field(default_factory=list)
    issues: list[str] = field(default_factory=list)
    attempts: int = 0
    seconds: float = 0.0
    model: str = ""
    error: str | None = None


def true_labels(doc: Document) -> dict[str, str | None]:
    where = {line.field: line.label for s in doc.sections for line in s.lines if line.field}
    return {f.name: where.get(f.name) for f in doc.spec.fields}


def quarantined_cases(doc_type: str, n: int, seed: int = 0, pool: int = 400) -> tuple[dict, list[Document]]:
    """A baseline for `doc_type` and up to `n` drifted documents its gate would hold."""
    base = learn_baseline([extract(d.render(), doc_type) for d in make_corpus(doc_type, 300, seed)])
    threshold = calibrate([score(fingerprint(extract(d.render(), doc_type)), base).score
                           for d in make_corpus(doc_type, 150, seed + 1)])
    held = []
    for d in make_drifted(doc_type, pool, seed + 3):
        s = score(fingerprint(extract(d.render(), doc_type)), base, threshold)
        if s.drifted:
            held.append((d, s))
    # Spread the sample over scenarios instead of taking the first n.
    by_scenario: dict[str, list] = {}
    for d, s in held:
        by_scenario.setdefault(d.scenario, []).append((d, s))
    picked: list = []
    while len(picked) < n and any(by_scenario.values()):
        for items in by_scenario.values():
            if items and len(picked) < n:
                picked.append(items.pop(0))
    return {"baseline": base, "threshold": threshold}, picked


def evaluate_case(key: str, doc: Document, drift: dict[str, Any], base: dict, llm: LLM) -> Case:
    return evaluate_text(key, doc.doc_type, doc.scenario or "", doc.drift, doc.render(), doc.truth,
                         true_labels(doc), drift, base, llm)


def evaluate_text(key: str, doc_type: str, scenario: str, changes: list[str], text: str,
                  truth: dict[str, str | None], labels: dict[str, str | None], drift: dict[str, Any],
                  base: dict, llm: LLM) -> Case:
    case = Case(key, doc_type, scenario, changes, "failed", model=getattr(llm, "model", ""))
    t0 = time.perf_counter()
    try:
        res = GraphProposer(llm).propose(RemapContext.build(doc_type, base, text, drift))
    except RemapError as exc:
        case.error, case.seconds = str(exc)[:300], round(time.perf_counter() - t0, 2)
        return case
    case.seconds, case.attempts, case.model = round(time.perf_counter() - t0, 2), res.attempts, res.model
    patch = {name: m["label"] for name, m in res.mapping.items()}
    case.fields = len(labels)
    case.wrong_fields = sorted(n for n in labels if patch.get(n) != labels[n])
    case.fields_correct = case.fields - len(case.wrong_fields)
    patched = extract(text, doc_type, patch=patch)
    # A mapping can differ from the truth label yet yield the right value (e.g. a duplicated value).
    values_right = patched.values() == truth
    case.issues = release_issues(fingerprint(patched), base)
    if values_right:
        case.outcome = "false_block" if case.issues else "accepted"
    else:
        case.outcome = "caught" if case.issues else "would_leak"
    return case


def summarize(cases: list[Case]) -> dict[str, Any]:
    done = [c for c in cases if c.outcome != "failed"]
    out = Counter(c.outcome for c in cases)
    n = len(cases)
    pct = lambda a, b: round(100 * a / b, 2) if b else 0.0  # noqa: E731
    per_scenario: dict[str, Counter] = {}
    for c in cases:
        per_scenario.setdefault(c.scenario, Counter())[c.outcome] += 1
    return {
        "documents": n,
        "models": sorted({c.model for c in cases if c.model}),
        "outcomes": dict(out),
        "acceptance_pct": pct(out["accepted"], n),
        "field_accuracy_pct": pct(sum(c.fields_correct for c in done), sum(c.fields for c in done)),
        "wrong_patch_caught_by_release_checks_pct": pct(out["caught"], out["caught"] + out["would_leak"]),
        "would_leak_pct": pct(out["would_leak"], n),
        "failed_pct": pct(out["failed"], n),
        "median_seconds": sorted(c.seconds for c in done)[len(done) // 2] if done else None,
        "mean_attempts": round(sum(c.attempts for c in done) / len(done), 2) if done else None,
        "per_scenario": {k: dict(v) for k, v in sorted(per_scenario.items())},
    }


def run(llm: LLM, n_per_type: int, out: Path, seed: int = 0, doc_types: list[str] | None = None,
        pause: float = 0.0) -> dict[str, Any]:
    """Evaluate and append each case to `out` (JSONL) as it finishes; re-running resumes."""
    out.parent.mkdir(parents=True, exist_ok=True)
    done = {json.loads(line)["key"]: json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()} if out.exists() else {}
    for doc_type in doc_types or list(DOC_TYPES):
        env, picked = quarantined_cases(doc_type, n_per_type, seed)
        for i, (doc, drift) in enumerate(picked):
            key = f"{doc_type}:{seed}:{i}"
            if key in done and done[key]["outcome"] != "failed":
                continue
            case = evaluate_case(key, doc, drift.as_dict(), env["baseline"], llm)
            done[key] = asdict(case)
            out.write_text("".join(json.dumps(c) + "\n" for c in done.values()), encoding="utf-8")
            print(f"{key:24} {case.scenario:17} {case.outcome:12} {case.fields_correct}/{case.fields} "
                  f"{case.seconds:>6}s {case.error or ''}", flush=True)
            if pause:
                time.sleep(pause)
    return summarize([Case(**c) for c in done.values()])
