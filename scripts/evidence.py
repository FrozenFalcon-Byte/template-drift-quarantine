#!/usr/bin/env python3
"""Statistics behind the technical-effect claim: seeds, extractors, trade-off curve, ablation.

    scripts/evidence.py            # writes data/evidence.json and prints the tables
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from statistics import mean, stdev

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.drift import scorer  # noqa: E402
from app.drift.experiment import run_all  # noqa: E402
from app.drift.extract import extract  # noqa: E402
from app.drift.extract_regex import extract_regex  # noqa: E402

SEEDS = range(5)
EXTRACTORS = {"template": extract, "regex": extract_regex}
KEYS = [
    ("high_conf_share", "metrics", "Silent errors at high confidence (>= 0.8)"),
    ("high_conf_caught", "metrics", "High-confidence silent errors caught by quarantine"),
    ("silent_wrong_no_detector", "metrics", "Drifted docs delivering a wrong value, no detector"),
    ("caught_by_confidence_routing_pct", "comparison", "Docs with errors caught, confidence routing 0.8"),
    ("caught_by_drift_quarantine_pct", "comparison", "Docs with errors caught, drift quarantine"),
    ("residual_silent", "metrics", "Residual drifted docs with a wrong value"),
    ("false_quarantine", "metrics", "False quarantines on clean docs"),
    ("benign_drift_quarantined_pct", "comparison", "Benign drift quarantined"),
]


def stat(xs: list[float]) -> dict:
    return {"mean": round(mean(xs), 2), "sd": round(stdev(xs), 2) if len(xs) > 1 else 0.0,
            "min": min(xs), "max": max(xs)}


def seeds_table() -> dict:
    out = {}
    for name, ex in EXTRACTORS.items():
        runs = [run_all(seed=s, extractor=ex) for s in SEEDS]
        out[name] = {k: stat([r[sec][k] for r in runs]) for k, sec, _ in KEYS}
        out[name]["conf_sweep"] = {
            str(row["threshold"]): stat([r["confidence_sweep"][i]["docs_with_errors_caught_pct"] for r in runs])
            for i, row in enumerate(runs[0]["confidence_sweep"])}
    return out


def tradeoff() -> list[dict]:
    rows = []
    for scale in (0.5, 0.75, 1.0, 1.5, 2.0, 3.0, 4.0):
        r = run_all(seed=0, threshold_scale=scale)
        rows.append({"threshold_scale": scale,
                     "docs_with_errors_caught": r["comparison"]["caught_by_drift_quarantine_pct"],
                     "false_quarantine": r["metrics"]["false_quarantine"],
                     "benign_quarantined": r["comparison"]["benign_drift_quarantined_pct"],
                     "detection_rate": r["metrics"]["detection_rate"]})
    return rows


def ablation() -> list[dict]:
    rows, full = [], dict(scorer.WEIGHTS)
    for drop in [None, *full]:
        scorer.WEIGHTS.clear()
        scorer.WEIGHTS.update({k: (0.0 if k == drop else v) for k, v in full.items()})
        try:
            r = run_all(seed=0)
        finally:
            scorer.WEIGHTS.clear()
            scorer.WEIGHTS.update(full)
        rows.append({"without": drop or "(full fingerprint)",
                     "docs_with_errors_caught": r["comparison"]["caught_by_drift_quarantine_pct"],
                     "high_conf_caught": r["metrics"]["high_conf_caught"],
                     "false_quarantine": r["metrics"]["false_quarantine"],
                     "benign_quarantined": r["comparison"]["benign_drift_quarantined_pct"]})
    return rows


def main() -> None:
    result = {"seeds": list(SEEDS), "by_extractor": seeds_table(), "tradeoff": tradeoff(), "ablation": ablation()}
    (ROOT / "data" / "evidence.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    for name, table in result["by_extractor"].items():
        print(f"\n{name} extractor, {len(SEEDS)} seeds (mean ± sd, [min, max])")
        for k, _, label in KEYS:
            v = table[k]
            print(f"  {label:52} {v['mean']:6.2f} ± {v['sd']:<5} [{v['min']}, {v['max']}]")
        print("  confidence routing, docs with errors caught by threshold:",
              ", ".join(f"{t}: {v['mean']}" for t, v in table["conf_sweep"].items()))
    print("\ndetector threshold trade-off (template extractor, seed 0)")
    for row in result["tradeoff"]:
        print("  ", row)
    print("\nablation (template extractor, seed 0)")
    for row in result["ablation"]:
        print("  ", row)


if __name__ == "__main__":
    main()
