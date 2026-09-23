#!/usr/bin/env python3
"""Run the measurement harness and print the technical-effect numbers.

    scripts/measure.py                # all doc types, seed 0
    scripts/measure.py --seed 3 --push   # also write the metrics to the live dashboard
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.drift.experiment import run_all  # noqa: E402
from app.drift.extract import extract  # noqa: E402
from app.drift.extract_regex import extract_regex  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--push", action="store_true", help="record metrics in progress/progress.json")
    ap.add_argument("--extractor", choices=["template", "regex"], default="template")
    args = ap.parse_args()

    extractor = extract_regex if args.extractor == "regex" else extract
    result = run_all(seed=args.seed, extractor=extractor)
    suffix = "" if args.extractor == "template" else f"-{args.extractor}"
    out = ROOT / "data" / f"results-seed{args.seed}{suffix}.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(result, indent=2))

    m, c = result["metrics"], result["comparison"]
    print(f"Silent errors that are high-confidence (pass confidence routing): {m['high_conf_share']}%")
    print(f"High-confidence silent errors caught by drift quarantine:         {m['high_conf_caught']}%")
    print(f"Drifted docs delivering a wrong value, no detector:                {m['silent_wrong_no_detector']}%")
    print(f"  ... with confidence routing, docs with errors caught:           {c['caught_by_confidence_routing_pct']}%")
    print(f"  ... with drift quarantine, docs with errors caught:             {c['caught_by_drift_quarantine_pct']}%")
    print(f"Residual drifted docs delivering a wrong value, quarantine on:    {m['residual_silent']}%")
    print(f"Drift detection rate (all injected drift):                        {m['detection_rate']}%")
    print(f"False quarantines on clean docs:                                  {m['false_quarantine']}%")
    print(f"Benign drift (no wrong values) quarantined anyway:                {c['benign_drift_quarantined_pct']}%")
    print(f"Median detector latency:                                          {m['detection_latency']} ms")
    print("\nConfidence routing as its threshold tightens (same documents):")
    print("  threshold  docs-with-errors caught  errors still above it  clean docs sent to review")
    for row in result["confidence_sweep"]:
        print(f"  {row['threshold']:>9}  {row['docs_with_errors_caught_pct']:>22}%  "
              f"{row['errors_above_threshold_pct']:>20}%  {row['clean_docs_routed_pct']:>24}%")
    print(f"\nfull results: {out.relative_to(ROOT)}")

    if args.push and args.extractor == "template":
        cli = [sys.executable, str(ROOT / "scripts" / "progress.py")]
        for key, value in m.items():
            subprocess.run([*cli, "metric", key, str(value)], check=True)


if __name__ == "__main__":
    main()
