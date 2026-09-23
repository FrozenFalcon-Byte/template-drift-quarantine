"""Run the drift check, confidence routing and (optionally) the remap step on the independent corpus."""

from __future__ import annotations

from collections import Counter
from typing import Any

from .corpus import make_corpus
from .experiment import CONF_SWEEP, CONF_THRESHOLD
from .extract import extract
from .fingerprint import fingerprint, learn_baseline
from .independent import IndependentDoc
from .scorer import calibrate, score


def baselines(doc_types: set[str], extractor=extract, seed: int = 0) -> dict[str, tuple[dict, float]]:
    out = {}
    for t in doc_types:
        base = learn_baseline([extractor(d.render(), t) for d in make_corpus(t, 300, seed)])
        out[t] = (base, calibrate([score(fingerprint(extractor(d.render(), t)), base).score
                                   for d in make_corpus(t, 150, seed + 1)]))
    return out


def measure(docs: list[IndependentDoc], extractor=extract) -> dict[str, Any]:
    from .doctypes import DOC_TYPES

    envs = baselines({d.doc_type for d in docs}, extractor)
    c: Counter = Counter()
    sweep = {t: Counter() for t in CONF_SWEEP}
    per_brief: dict[str, Counter] = {}
    rows = []
    for d in docs:
        base, threshold = envs[d.doc_type]
        required = {f.name for f in DOC_TYPES[d.doc_type].fields if not f.null_rate}
        ex = extractor(d.text, d.doc_type)
        s = score(fingerprint(ex), base, threshold)
        wrong = [f for f in ex.fields.values() if f.normalized is not None and f.normalized != d.truth[f.name]]
        min_conf = min((0.0 if f.value is None else f.confidence for f in ex.fields.values()
                        if f.value is not None or f.name in required), default=1.0)
        c["docs"] += 1
        c["flagged"] += s.drifted
        c["errors"] += len(wrong)
        c["high"] += sum(f.confidence >= CONF_THRESHOLD for f in wrong)
        c["high_caught"] += sum(f.confidence >= CONF_THRESHOLD for f in wrong) if s.drifted else 0
        if wrong:
            c["docs_err"] += 1
            c["docs_err_caught"] += s.drifted
            c["docs_err_conf"] += min_conf < CONF_THRESHOLD
            for t in CONF_SWEEP:
                sweep[t]["caught"] += min_conf < t
        else:
            c["no_err"] += 1
            c["no_err_flagged"] += s.drifted
        b = per_brief.setdefault(d.brief[:60], Counter())
        b["docs"] += 1
        b["with_errors"] += bool(wrong)
        b["errors_caught"] += bool(wrong) and s.drifted
        b["flagged"] += s.drifted
        rows.append({"key": d.key, "drifted": s.drifted, "score": s.score, "wrong": [f.name for f in wrong],
                     "high_conf_wrong": [f.name for f in wrong if f.confidence >= CONF_THRESHOLD]})
    pct = lambda a, b: round(100 * a / b, 2) if b else 0.0  # noqa: E731
    return {
        "documents": c["docs"],
        "docs_with_silent_errors_pct": pct(c["docs_err"], c["docs"]),
        "high_conf_share": pct(c["high"], c["errors"]),
        "high_conf_caught": pct(c["high_caught"], c["high"]),
        "docs_with_errors_caught_by_quarantine": pct(c["docs_err_caught"], c["docs_err"]),
        "docs_with_errors_caught_by_conf_routing": pct(c["docs_err_conf"], c["docs_err"]),
        "conf_sweep": {str(t): pct(sweep[t]["caught"], c["docs_err"]) for t in CONF_SWEEP},
        "residual_wrong_docs_pct": pct(c["docs_err"] - c["docs_err_caught"], c["docs"]),
        "no_error_docs_quarantined_pct": pct(c["no_err_flagged"], c["no_err"]),
        "per_brief": {k: dict(v) for k, v in per_brief.items()},
        "rows": rows,
    }
