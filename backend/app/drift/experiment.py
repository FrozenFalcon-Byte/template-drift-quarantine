"""Measurement harness for the technical-effect claim.

Runs the same documents through three arrangements and counts wrong values
that reach downstream:

  * no detector            - every extraction is delivered
  * confidence routing     - a field under CONF_THRESHOLD sends the document to review
  * drift quarantine       - this system's fingerprint check and gate

A "silent error" is a non-null extracted value that differs from ground
truth; a missing value is visible and not counted as silent.
"""

from __future__ import annotations

import time
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from statistics import median

from .corpus import SCENARIOS, make_corpus, make_drifted
from .doctypes import DOC_TYPES
from .extract import extract
from .fingerprint import fingerprint, learn_baseline
from .scorer import calibrate, score

CONF_THRESHOLD = 0.8
BENIGN_SCENARIOS = {"reformat", "append_extra", "relabel_only"}  # layout changed; values may still be right


@dataclass
class TypeResult:
    doc_type: str
    threshold: float
    clean_docs: int
    drifted_docs: int
    silent_errors: int
    high_conf_errors: int
    high_conf_caught: int
    docs_with_errors: int
    docs_with_errors_caught: int
    docs_with_errors_conf_routed: int
    drifted_flagged: int
    clean_flagged: int
    benign_no_error_docs: int
    benign_no_error_flagged: int
    latencies_ms: list[float] = field(default_factory=list, repr=False)
    by_scenario: dict[str, dict[str, int]] = field(default_factory=dict)


def run_type(doc_type: str, n_train: int = 300, n_calib: int = 150, n_clean: int = 500,
             n_drift: int = 700, seed: int = 0) -> TypeResult:
    base = learn_baseline([extract(d.render(), doc_type) for d in make_corpus(doc_type, n_train, seed)])
    threshold = calibrate([score(fingerprint(extract(d.render(), doc_type)), base).score
                           for d in make_corpus(doc_type, n_calib, seed + 1)])

    def check(text: str):
        ex = extract(text, doc_type)
        t0 = time.perf_counter()
        s = score(fingerprint(ex), base, threshold)
        return ex, s, (time.perf_counter() - t0) * 1000

    clean_flagged = 0
    for d in make_corpus(doc_type, n_clean, seed + 2):
        clean_flagged += check(d.render())[1].drifted

    c: Counter = Counter()
    per: dict[str, Counter] = defaultdict(Counter)
    lat: list[float] = []
    for d in make_drifted(doc_type, n_drift, seed + 3):
        ex, s, ms = check(d.render())
        lat.append(ms)
        truth = d.truth
        wrong = [f for f in ex.fields.values() if f.normalized is not None and f.normalized != truth[f.name]]
        high = [f for f in wrong if f.confidence >= CONF_THRESHOLD]
        conf_routed = any(f.confidence < CONF_THRESHOLD for f in ex.fields.values() if f.value is not None)
        c["flagged"] += s.drifted
        c["errors"] += len(wrong)
        c["high"] += len(high)
        c["high_caught"] += len(high) if s.drifted else 0
        if wrong:
            c["docs_err"] += 1
            c["docs_err_caught"] += s.drifted
            c["docs_err_conf"] += conf_routed
        elif d.scenario in BENIGN_SCENARIOS:
            c["benign"] += 1
            c["benign_flagged"] += s.drifted
        p = per[d.scenario]
        p["docs"] += 1
        p["flagged"] += s.drifted
        p["docs_with_errors"] += bool(wrong)
        p["errors_caught"] += bool(wrong) and s.drifted
        p["conf_routing_caught"] += bool(wrong) and conf_routed

    return TypeResult(
        doc_type, threshold, n_clean, n_drift, c["errors"], c["high"], c["high_caught"],
        c["docs_err"], c["docs_err_caught"], c["docs_err_conf"], c["flagged"], clean_flagged,
        c["benign"], c["benign_flagged"], lat, {k: dict(v) for k, v in per.items()},
    )


def pct(a: float, b: float) -> float:
    return round(100 * a / b, 2) if b else 0.0


def summarize(results: list[TypeResult]) -> dict:
    tot = Counter()
    for r in results:
        for k, v in asdict(r).items():
            if isinstance(v, int) and not isinstance(v, bool):
                tot[k] += v
    lat = [x for r in results for x in r.latencies_ms]
    return {
        "metrics": {
            "high_conf_share": pct(tot["high_conf_errors"], tot["silent_errors"]),
            "high_conf_caught": pct(tot["high_conf_caught"], tot["high_conf_errors"]),
            "silent_wrong_no_detector": pct(tot["docs_with_errors"], tot["drifted_docs"]),
            "detection_rate": pct(tot["drifted_flagged"], tot["drifted_docs"]),
            "detection_latency": round(median(lat), 3) if lat else 0.0,
            "residual_silent": pct(tot["docs_with_errors"] - tot["docs_with_errors_caught"], tot["drifted_docs"]),
            "false_quarantine": pct(tot["clean_flagged"], tot["clean_docs"]),
        },
        "comparison": {
            "docs_with_silent_errors": tot["docs_with_errors"],
            "caught_by_confidence_routing_pct": pct(tot["docs_with_errors_conf_routed"], tot["docs_with_errors"]),
            "caught_by_drift_quarantine_pct": pct(tot["docs_with_errors_caught"], tot["docs_with_errors"]),
            "benign_drift_quarantined_pct": pct(tot["benign_no_error_flagged"], tot["benign_no_error_docs"]),
        },
        "per_type": [{k: v for k, v in asdict(r).items() if k != "latencies_ms"} for r in results],
        "scenarios": list(SCENARIOS),
        "conf_threshold": CONF_THRESHOLD,
    }


def run_all(seed: int = 0, **kw) -> dict:
    return summarize([run_type(t, seed=seed, **kw) for t in DOC_TYPES])
