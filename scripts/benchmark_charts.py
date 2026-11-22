#!/usr/bin/env python3
"""Benchmark charts: drift quarantine vs no detector vs confidence routing.

    .venv/bin/python scripts/benchmark_charts.py

Reads data/evidence.json (written by scripts/evidence.py) and reruns the
experiment harness per document to get breakdowns evidence.json does not keep
(per-scenario catch rates, drift-score distributions, routing cost). The
per-document loop mirrors backend/app/drift/experiment.py:run_type exactly and
is checked against run_all() before any chart is drawn. Optionally checks the
sample sets in data/samples/ through the API on an in-memory database.

Writes PNGs, README.md and benchmarks.html to docs/benchmarks/. Local only.
"""

from __future__ import annotations

import base64
import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean, stdev

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.drift.corpus import SCENARIOS, make_corpus, make_drifted  # noqa: E402
from app.drift.doctypes import DOC_TYPES  # noqa: E402
from app.drift.experiment import BENIGN_SCENARIOS, CONF_SWEEP, CONF_THRESHOLD, run_all  # noqa: E402
from app.drift.extract import extract  # noqa: E402
from app.drift.extract_regex import extract_regex  # noqa: E402
from app.drift.fingerprint import fingerprint, learn_baseline  # noqa: E402
from app.drift.scorer import calibrate, score  # noqa: E402

OUT = ROOT / "docs" / "benchmarks"
SEEDS = range(5)
EXTRACTORS = {"template": extract, "regex": extract_regex}

# Okabe-Ito (colour-blind safe). One colour per method, used in every chart.
C_NONE, C_CONF, C_DQ = "#8C8C8C", "#E69F00", "#0072B2"
C_CLEAN, C_BENIGN, C_ERR = "#009E73", "#CC79A7", "#D55E00"
INK, MUTED, GRID = "#222222", "#5A5A5A", "#E4E4E4"

plt.rcParams.update({
    "figure.dpi": 100, "savefig.dpi": 160, "font.size": 11, "axes.titlesize": 13,
    "axes.titleweight": "bold", "axes.labelsize": 11, "axes.edgecolor": "#BBBBBB",
    "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED, "text.color": INK,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "legend.frameon": False, "font.family": "DejaVu Sans",
})


# ---------------------------------------------------------------- data

def per_doc(seed: int, extractor) -> list[dict]:
    """One row per checked document, mirroring experiment.run_type (default sizes)."""
    rows = []
    for doc_type in DOC_TYPES:
        if doc_type not in ("invoice", "purchase_order", "utility_bill"):
            continue
        base = learn_baseline([extractor(d.render(), doc_type) for d in make_corpus(doc_type, 300, seed)])
        thr = calibrate([score(fingerprint(extractor(d.render(), doc_type)), base).score
                         for d in make_corpus(doc_type, 150, seed + 1)])
        thr = round(thr * 1.0, 4)
        required = {f.name for f in DOC_TYPES[doc_type].fields if not f.null_rate}

        def min_conf(ex):
            return min((0.0 if f.value is None else f.confidence for f in ex.fields.values()
                        if f.value is not None or f.name in required), default=1.0)

        for d in make_corpus(doc_type, 500, seed + 2):
            ex = extractor(d.render(), doc_type)
            s = score(fingerprint(ex), base, thr)
            rows.append({"type": doc_type, "kind": "clean", "scenario": None, "score": s.score,
                         "thr": thr, "held": s.drifted, "wrong": False, "min_conf": min_conf(ex)})
        for d in make_drifted(doc_type, 700, seed + 3):
            ex = extractor(d.render(), doc_type)
            s = score(fingerprint(ex), base, thr)
            wrong = any(f.normalized is not None and f.normalized != d.truth[f.name] for f in ex.fields.values())
            rows.append({"type": doc_type, "kind": "drifted", "scenario": d.scenario, "score": s.score,
                         "thr": thr, "held": s.drifted, "wrong": wrong, "min_conf": min_conf(ex)})
    return rows


def pct(a, b):
    return 100 * a / b if b else float("nan")


def summarize(rows, t=CONF_THRESHOLD):
    err = [r for r in rows if r["kind"] == "drifted" and r["wrong"]]
    clean = [r for r in rows if r["kind"] == "clean"]
    benign = [r for r in rows if r["kind"] == "drifted" and not r["wrong"] and r["scenario"] in BENIGN_SCENARIOS]
    return {
        "dq_caught": pct(sum(r["held"] for r in err), len(err)),
        "cr_caught": pct(sum(r["min_conf"] < t for r in err), len(err)),
        "dq_clean": pct(sum(r["held"] for r in clean), len(clean)),
        "cr_clean": pct(sum(r["min_conf"] < t for r in clean), len(clean)),
        "dq_benign": pct(sum(r["held"] for r in benign), len(benign)),
        "cr_benign": pct(sum(r["min_conf"] < t for r in benign), len(benign)),
    }


def ms(xs):
    xs = [x for x in xs if x == x]
    return (mean(xs), stdev(xs) if len(xs) > 1 else 0.0) if xs else (float("nan"), 0.0)


def collect():
    data = {}
    for name, ex in EXTRACTORS.items():
        data[name] = {s: per_doc(s, ex) for s in SEEDS}
    # Guard: the mirrored loop must reproduce the harness exactly.
    for name, ex in EXTRACTORS.items():
        ref = run_all(seed=0, extractor=ex)
        mine = summarize(data[name][0])
        assert abs(mine["dq_caught"] - ref["comparison"]["caught_by_drift_quarantine_pct"]) < 0.01, (name, mine)
        assert abs(mine["cr_caught"] - ref["comparison"]["caught_by_confidence_routing_pct"]) < 0.01, (name, mine)
        assert abs(mine["dq_clean"] - ref["metrics"]["false_quarantine"]) < 0.01, (name, mine)
        assert abs(mine["dq_benign"] - ref["comparison"]["benign_drift_quarantined_pct"]) < 0.01, (name, mine)
        for row in ref["confidence_sweep"]:
            assert abs(summarize(data[name][0], row["threshold"])["cr_clean"] - row["clean_docs_routed_pct"]) < 0.01
    return data


def samples():
    """Build a template from each data/samples/*/normal set and check every to-check file."""
    try:
        from app import main
        from app.db import make_sessionmaker
        from fastapi.testclient import TestClient
    except Exception as e:  # pragma: no cover
        print("skipping samples:", e)
        return []
    main.app.state.sessionmaker = make_sessionmaker("sqlite:///:memory:")  # never the real DB
    main.app.state.proposer = None
    b = lambda p: {"filename": p.name, "content_b64": base64.b64encode(p.read_bytes()).decode()}
    out = []
    with TestClient(main.app) as c:
        for i, d in enumerate(sorted((ROOT / "data" / "samples").iterdir())):
            if not (d / "normal").is_dir():
                continue
            r = c.post("/api/templates", json={"name": f"bench{i}", "files": [b(p) for p in sorted((d / "normal").iterdir())]})
            r.raise_for_status()
            t = r.json()
            docs = []
            for p in sorted((d / "to-check").iterdir()):
                doc = c.post(f"/api/templates/{t['name']}/check", json={"files": [b(p)]}).json()["documents"][0]
                docs.append({"file": p.name, "score": doc["drift_score"], "threshold": doc["threshold"],
                             "state": doc["state"], "hold_reason": doc.get("hold_reason")})
            out.append({"set": d.name, "threshold": t["threshold"], "docs": docs})
    return out


# ---------------------------------------------------------------- charts

def save(fig, name):
    fig.savefig(OUT / name, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def bar_label(ax, rects, vals, sds=None, fmt="{:.1f}%", dy=1.5):
    for i, (rc, v) in enumerate(zip(rects, vals)):
        top = v + (sds[i] if sds is not None else 0)
        ax.text(rc.get_x() + rc.get_width() / 2, top + dy, fmt.format(v), ha="center", va="bottom",
                fontsize=10, color=INK)


def chart1(ev):
    fig, ax = plt.subplots(figsize=(9, 5.2))
    groups = ["Template extractor", "Regex extractor"]
    keys = ["template", "regex"]
    methods = [("No detector", None, C_NONE),
               ("Confidence routing (< 0.8)", "caught_by_confidence_routing_pct", C_CONF),
               ("Drift quarantine", "caught_by_drift_quarantine_pct", C_DQ)]
    x = np.arange(len(groups))
    w = 0.26
    for j, (label, key, col) in enumerate(methods):
        vals = [0.0 if key is None else ev["by_extractor"][k][key]["mean"] for k in keys]
        sds = [0.0 if key is None else ev["by_extractor"][k][key]["sd"] for k in keys]
        rects = ax.bar(x + (j - 1) * w, vals, w * 0.92, color=col, label=label,
                       yerr=sds, capsize=4, error_kw={"ecolor": INK, "elinewidth": 1})
        bar_label(ax, rects, vals, sds)
    ax.set_xticks(x, groups)
    ax.set_ylim(0, 110)
    ax.set_yticks(range(0, 101, 20))
    ax.set_ylabel("Drifted documents with a wrong value\nthat were stopped before delivery (%)")
    ax.set_title("Drift quarantine stops 94% (template) and 81% (regex) of wrong-value documents;\n"
                 "confidence routing stops 42% and 0%", loc="left")
    ax.legend(loc="upper left", ncol=3, bbox_to_anchor=(0, -0.09))
    ax.text(0, -0.2, "Mean ± sd over 5 seeds; 3 document types x 700 drifted documents per seed. "
             "Source: data/evidence.json (by_extractor).", fontsize=9, color=MUTED, transform=ax.transAxes, va="top")
    save(fig, "1-headline-caught.png")


def chart2(ev, data):
    th = [float(t) for t in ev["by_extractor"]["template"]["conf_sweep"]]
    fig, (a, b) = plt.subplots(1, 2, figsize=(13, 5.2))
    for k, ls, mk in (("template", "-", "o"), ("regex", "--", "s")):
        sw = ev["by_extractor"][k]["conf_sweep"]
        a.errorbar(th, [sw[str(t)]["mean"] for t in th], yerr=[sw[str(t)]["sd"] for t in th], color=C_CONF,
                   ls=ls, marker=mk, ms=7, lw=2, capsize=3, label=f"Confidence routing, {k} extractor")
        dq = ev["by_extractor"][k]["caught_by_drift_quarantine_pct"]
        a.axhline(dq["mean"], color=C_DQ, ls=ls, lw=2, label=f"Drift quarantine, {k} ({dq['mean']:.1f}%)")
    a.set_xticks(th, [f"{t:g}" for t in th])
    a.set_ylim(-4, 108)
    a.set_xlabel("Confidence-routing threshold (review if any field is below it)")
    a.set_ylabel("Wrong-value documents stopped (%)")
    a.set_title("Catch rate", loc="left")
    a.legend(fontsize=9, loc="lower right", bbox_to_anchor=(1, 0.07))
    # cost panel
    for k, ls, mk in (("template", "-", "o"), ("regex", "--", "s")):
        cost = [ms([summarize(data[k][s], t)["cr_clean"] for s in SEEDS]) for t in th]
        b.errorbar(th, [c[0] for c in cost], yerr=[c[1] for c in cost], color=C_CONF, ls=ls, marker=mk, ms=7,
                   lw=2, capsize=3, label=f"Confidence routing, {k} extractor")
        dqc = ev["by_extractor"][k]["false_quarantine"]["mean"]
        b.axhline(dqc, color=C_DQ, ls=ls, lw=2, label=f"Drift quarantine, {k} ({dqc:.0f}%)")
    b.set_xticks(th, [f"{t:g}" for t in th])
    b.set_ylim(-4, 108)
    b.set_xlabel("Confidence-routing threshold")
    b.set_ylabel("Normal (undrifted) documents sent to review (%)")
    b.set_title("Cost: normal documents sent to human review", loc="left")
    b.legend(fontsize=9, loc="center left")
    fig.suptitle("Confidence routing only matches drift quarantine at 0.99, where it sends 100% of "
                 "normal documents to review", x=0.01, ha="left", fontsize=14, fontweight="bold", y=1.02)
    fig.text(0.01, -0.04, "Mean ± sd over 5 seeds. Catch rate: data/evidence.json (by_extractor.*.conf_sweep). "
             "Review cost: rerun of the same harness (scripts/benchmark_charts.py), equal to run_all()"
             "['confidence_sweep'][*]['clean_docs_routed_pct'].", fontsize=9, color=MUTED)
    fig.tight_layout()
    save(fig, "2-confidence-threshold-sweep.png")


def chart3(ev, data):
    fig, (a, b) = plt.subplots(1, 2, figsize=(13, 5.2), sharey=True)
    for ax, key_dq, key_cr, title, ylab in (
            (a, "dq_clean", "cr_clean", "Normal documents held (false alarms)", "Documents held for review (%)"),
            (b, "dq_benign", "cr_benign", "Benign drift held (layout changed, values still right)", None)):
        labels, vals, sds, cols = [], [], [], []
        for k in ("template", "regex"):
            m, s = ms([summarize(data[k][sd])[key_dq] for sd in SEEDS])
            labels.append(f"Drift\nquarantine\n({k})"); vals.append(m); sds.append(s); cols.append(C_DQ)
        for k in ("template", "regex"):
            m, s = ms([summarize(data[k][sd])[key_cr] for sd in SEEDS])
            labels.append(f"Conf. routing\n< 0.8\n({k})"); vals.append(m); sds.append(s); cols.append(C_CONF)
        x = np.arange(len(vals))
        rects = ax.bar(x, vals, 0.62, color=cols, yerr=sds, capsize=4, error_kw={"ecolor": INK, "elinewidth": 1})
        bar_label(ax, rects, vals, sds)
        ax.set_xticks(x, labels, fontsize=10)
        ax.set_title(title, loc="left", fontsize=12)
        ax.set_ylim(0, 110)
        if ylab:
            ax.set_ylabel(ylab)
            ax.text(0.5, 0.5, "0 of 7,500 normal documents held\nin any arrangement (1,500 x 5 seeds)",
                    transform=ax.transAxes, ha="center", fontsize=11, color=MUTED)
    fig.suptitle("Drift quarantine never holds a normal document (0.0% over 5 seeds); "
                 "it holds ~70% of benign layout changes for a one-off check",
                 x=0.01, ha="left", fontsize=14, fontweight="bold", y=1.02)
    fig.text(0.01, -0.03, "Mean ± sd over 5 seeds; 1,500 normal documents per seed. Drift quarantine figures equal "
             "data/evidence.json (false_quarantine, benign_drift_quarantined_pct); confidence routing rerun by "
             "scripts/benchmark_charts.py.", fontsize=9, color=MUTED)
    fig.tight_layout()
    save(fig, "3-false-quarantine-and-benign.png")


NICE = {"relabel_insert": "Label inserted", "relabel_swap": "Labels swapped", "section_redesign": "Section redesign",
        "move_field": "Field moved", "reformat": "Value reformatted", "append_extra": "Extra field appended",
        "relabel_only": "Label renamed only", "label_reuse": "Label reused"}


def chart4(data):
    k = "template"
    rows = [r for s in SEEDS for r in data[k][s] if r["kind"] == "drifted"]
    by = defaultdict(list)
    for r in rows:
        by[r["scenario"]].append(r)
    scen = [s for s in SCENARIOS]
    methods = [("Drift quarantine", C_DQ, lambda r: r["held"]),
               ("Confidence routing < 0.9", C_CONF, lambda r: r["min_conf"] < 0.9),
               ("Confidence routing < 0.8", "#F5D08A", lambda r: r["min_conf"] < 0.8)]
    # per-seed mean/sd for each scenario
    stats = {}
    for sc in scen:
        n_err = sum(r["wrong"] for r in by[sc]) / len(SEEDS)
        vals = []
        for _, _, f in methods:
            per = []
            for s in SEEDS:
                err = [r for r in data[k][s] if r["kind"] == "drifted" and r["scenario"] == sc and r["wrong"]]
                if err:
                    per.append(pct(sum(map(f, err)), len(err)))
            vals.append(ms(per))
        stats[sc] = (n_err, vals)
    scen = sorted(scen, key=lambda s: -stats[s][0])
    fig, ax = plt.subplots(figsize=(11, 7.4))
    y = np.arange(len(scen))
    h = 0.27
    for j, (label, col, _) in enumerate(methods):
        vals = [stats[s][1][j][0] for s in scen]
        sds = [stats[s][1][j][1] for s in scen]
        vals_plot = [0 if v != v else v for v in vals]
        ax.barh(y + (j - 1) * h, vals_plot, h * 0.9, color=col, label=label, xerr=sds, capsize=2.5,
                error_kw={"ecolor": INK, "elinewidth": 0.8},
                edgecolor="#B07800" if col == "#F5D08A" else None, linewidth=0.6)
        for yi, v, sd in zip(y + (j - 1) * h, vals, sds):
            if v != v and j == 1:
                ax.text(1, yi, "no wrong values extracted in this scenario", va="center", fontsize=9, color=MUTED)
            if v == v:
                ax.text(v + sd + 1.2, yi, f"{v:.0f}%", va="center", fontsize=8.5, color=INK)
    ax.set_yticks(y, [f"{NICE[s]}\n(~{stats[s][0]:.0f} wrong-value docs/seed)" for s in scen], fontsize=10)
    ax.invert_yaxis()
    ax.set_xlim(0, 112)
    ax.set_xticks(range(0, 101, 20))
    ax.set_xlabel("Wrong-value documents stopped (%), template extractor")
    ax.set_title("Label reuse (a wrong value read at full confidence) gets past confidence routing\n"
                 "(1-2% stopped); drift quarantine stops 81% of it and 100% of every other scenario", loc="left")
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.08), ncol=3)
    fig.text(0.0, -0.06, "Mean ± sd over 5 seeds, only drifted documents where the extractor returned a wrong value. "
             "Source: rerun of backend/app/drift/experiment.py harness by scripts/benchmark_charts.py.",
             fontsize=9, color=MUTED, transform=fig.transFigure)
    fig.tight_layout()
    save(fig, "4-per-scenario-catch-rate.png")
    return stats, scen


def chart5(data):
    k = "template"
    rows = [r for s in SEEDS for r in data[k][s]]
    eps = 1e-3

    def ratio(r):
        return max(r["score"], eps * r["thr"]) / r["thr"]
    groups = [("Normal documents", C_CLEAN, [ratio(r) for r in rows if r["kind"] == "clean"]),
              ("Drifted, values still right", C_BENIGN, [ratio(r) for r in rows if r["kind"] == "drifted" and not r["wrong"]]),
              ("Drifted, wrong value extracted", C_ERR, [ratio(r) for r in rows if r["kind"] == "drifted" and r["wrong"]])]
    bins = np.logspace(-3, 2.2, 60)
    fig, axes = plt.subplots(3, 1, figsize=(11, 7.6), sharex=True)
    for ax, (label, col, xs) in zip(axes, groups):
        xs = np.array(xs)
        above = 100 * (xs > 1).mean()
        ax.hist(xs, bins=bins, color=col, alpha=0.9, edgecolor="white", linewidth=0.5)
        ax.axvline(1, color=INK, lw=1.6, ls="--")
        ax.set_xscale("log")
        ax.set_ylabel("Documents")
        ax.text(0.01, 0.92, f"{label}  (n = {len(xs):,})", transform=ax.transAxes, fontsize=11,
                fontweight="bold", va="top")
        ax.text(0.99, 0.92, f"{above:.1f}% above threshold (held)", transform=ax.transAxes, ha="right",
                va="top", fontsize=10.5, color=INK)
    axes[0].text(1.06, axes[0].get_ylim()[1] * 0.55, "threshold", fontsize=9.5, color=INK)
    axes[-1].set_xlabel("Drift score / calibrated threshold (log scale; left edge = score 0)")
    fig.suptitle("Normal documents score far below the threshold; most wrong-value documents score far above it",
                 x=0.01, ha="left", fontsize=13.5, fontweight="bold")
    fig.text(0.01, -0.02, "Template extractor, 5 seeds pooled; threshold calibrated per document type on held-out "
             "normal documents. Scores of 0 are drawn at the left edge. Source: scripts/benchmark_charts.py rerun.",
             fontsize=9, color=MUTED)
    fig.tight_layout()
    save(fig, "5-drift-score-distribution.png")
    return {g[0]: 100 * (np.array(g[2]) > 1).mean() for g in groups}


def chart6(ev):
    t = ev["tradeoff"]
    sc = [r["threshold_scale"] for r in t]
    fig, ax = plt.subplots(figsize=(10, 5.4))
    series = [("Wrong-value documents stopped", "docs_with_errors_caught", C_DQ, "o", "-"),
              ("Benign drift held", "benign_quarantined", C_BENIGN, "s", "-"),
              ("Normal documents held (false alarms)", "false_quarantine", C_CLEAN, "D", "-")]
    for label, key, col, mk, ls in series:
        ax.plot(sc, [r[key] for r in t], color=col, marker=mk, ms=7, lw=2, ls=ls, label=label)
    ax.axvline(1.0, color=MUTED, ls=":", lw=1.4)
    ax.text(1.03, 50, "operating point\n(scale 1.0)", fontsize=9.5, color=MUTED)
    ax.set_xscale("log", base=2)
    ax.set_xticks(sc, [f"{s:g}x" for s in sc])
    ax.minorticks_off()
    ax.set_ylim(-4, 108)
    ax.set_xlabel("Detector threshold, as a multiple of the calibrated value")
    ax.set_ylabel("Documents (%)")
    ax.set_title("Halving the threshold starts false alarms (15.9%); raising it lets wrong values through.\n"
                 "Calibrated 1.0x: 93.9% stopped, 0% false alarms", loc="left")
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.13), ncol=3, fontsize=9.5)
    ax.text(0.0, -0.27, "Template extractor, seed 0. Source: data/evidence.json (tradeoff).", fontsize=9,
            color=MUTED, transform=ax.transAxes, va="top")
    save(fig, "6a-threshold-tradeoff.png")

    ab = ev["ablation"]
    full = ab[0]
    rows = sorted(ab[1:], key=lambda r: r["docs_with_errors_caught"])
    labels = ["Full fingerprint"] + [f"without {r['without']}" for r in rows]
    vals = [full["docs_with_errors_caught"]] + [r["docs_with_errors_caught"] for r in rows]
    hc = [full["high_conf_caught"]] + [r["high_conf_caught"] for r in rows]
    fig, ax = plt.subplots(figsize=(10, 5.8))
    y = np.arange(len(labels))
    h = 0.38
    ax.barh(y - h / 2, vals, h * 0.92, color=C_DQ, label="Wrong-value documents stopped")
    ax.barh(y + h / 2, hc, h * 0.92, color="#56B4E9", label="High-confidence (>= 0.8) wrong values stopped")
    for yi, v in zip(y - h / 2, vals):
        d = v - full["docs_with_errors_caught"]
        ax.text(v + 0.4, yi, f"{v:.1f}%" + (f"  ({d:+.1f})" if abs(d) > 0.005 else ""), va="center", fontsize=9)
    for yi, v in zip(y + h / 2, hc):
        d = v - full["high_conf_caught"]
        ax.text(v + 0.4, yi, f"{v:.1f}%" + (f"  ({d:+.1f})" if abs(d) > 0.005 else ""), va="center", fontsize=9)
    ax.set_yticks(y, labels)
    ax.invert_yaxis()
    ax.set_xlim(60, 102)
    ax.set_xlabel("Stopped (%)  (axis starts at 60%)")
    ax.set_title("Value-relation and value-pattern checks carry the detector:\n"
                 "removing relations costs 11.3 points, removing patterns 8.4", loc="left")
    ax.legend(loc="upper left", bbox_to_anchor=(0, -0.11), ncol=2, fontsize=9.5)
    fig.text(0.0, -0.2, "One fingerprint component's weight set to 0 at a time; template extractor, seed 0. "
             "False alarms stay 0% in every row. Source: data/evidence.json (ablation).",
             fontsize=9, color=MUTED, transform=ax.transAxes)
    save(fig, "6b-ablation.png")


def chart7(sm):
    if not sm:
        return
    fig, axes = plt.subplots(1, len(sm), figsize=(6.6 * len(sm), 5.2), sharey=True)
    axes = np.atleast_1d(axes)
    titles = {"1-tax-invoices-surabhi-hardwares": "Tax invoices (12 normal samples)",
              "2-purchase-orders-vega-office-mart": "Purchase orders (12 normal samples)"}
    for ax, s in zip(axes, sm):
        docs = s["docs"]
        r = [max(d["score"] / d["threshold"], 0.02) for d in docs]
        held = [d["state"] == "QUARANTINED" for d in docs]
        cols = [C_DQ if h else C_CLEAN for h in held]
        x = np.arange(len(docs))
        ax.bar(x, r, 0.62, color=cols)
        ax.axhline(1, color=INK, ls="--", lw=1.4)
        ax.set_yscale("log")
        for xi, d, ri, h in zip(x, docs, r, held):
            txt = ("HELD" + (f"\n({d['hold_reason']})" if d["hold_reason"] and d["hold_reason"] != "drift" else "")
                   if h else "PASSED")
            ratio = d["score"] / d["threshold"]
            ax.text(xi, max(ri, 1) * 1.35, ("score 0" if ratio == 0 else f"{ratio:.2f}x") + f"\n{txt}",
                    ha="center", va="bottom", fontsize=9, fontweight="bold" if h else "normal")
        ax.set_xticks(x, [d["file"].rsplit(".", 1)[0].replace(".scan", "").replace("-", "\n") for d in docs],
                      fontsize=9)
        ax.set_title(titles.get(s["set"], s["set"]), loc="left", fontsize=12)
        ax.set_ylim(0.01, 60)
    axes[0].set_ylabel("Drift score / template limit (log scale)")
    axes[0].text(-0.5, 0.8, "limit", fontsize=9, color=INK)
    from matplotlib.patches import Patch
    axes[-1].legend([Patch(color=C_CLEAN), Patch(color=C_DQ)], ["Passed and delivered", "Held (quarantined)"],
                    loc="upper left", fontsize=9.5)
    fig.suptitle("Real-looking samples: unchanged files (incl. an OCR scan) pass; 7 of 8 changed files are held.\n"
                 "The invoice 'fields moved' file scores 0.88x the limit and passes",
                 x=0.01, ha="left", fontsize=13.5, fontweight="bold", y=1.02)
    fig.text(0.01, -0.06, "Template learned from the 12 files in normal/, each to-check file checked once via "
             "POST /api/templates/{name}/check on an in-memory DB. Source: data/samples/*/, "
             "scripts/benchmark_charts.py. Ratios under 0.02 drawn at 0.02.", fontsize=9, color=MUTED)
    fig.tight_layout()
    save(fig, "7-sample-sets.png")


# ---------------------------------------------------------------- docs

CAPTIONS = [
    ("1-headline-caught.png", "Headline: wrong-value documents stopped",
     "Of the drifted documents where the extractor returned a wrong value, drift quarantine stops {dq_t:.1f}% "
     "(template extractor) and {dq_r:.1f}% (regex extractor). Confidence routing at 0.8 stops {cr_t:.1f}% and "
     "{cr_r:.1f}%: the regex extractor reports full confidence on every value, so routing never fires. With no "
     "detector, every wrong value is delivered.",
     "`data/evidence.json` → `by_extractor.{template,regex}.caught_by_drift_quarantine_pct` and "
     "`caught_by_confidence_routing_pct` (mean ± sd, seeds 0-4)."),
    ("2-confidence-threshold-sweep.png", "Confidence routing threshold sweep",
     "Raising the confidence threshold catches more wrong values, but only reaches drift quarantine's level at 0.99, "
     "where every normal document is also sent to review (100%). Drift quarantine sends 0% of normal documents.",
     "Catch rate: `data/evidence.json` → `by_extractor.*.conf_sweep`. Review cost: rerun of the harness, identical to "
     "`run_all()['confidence_sweep'][*]['clean_docs_routed_pct']` (checked by an assert in the script)."),
    ("3-false-quarantine-and-benign.png", "False quarantines and benign drift",
     "Drift quarantine held 0 of 7,500 normal documents per extractor (0.0% over 5 seeds). It does hold about 70% of "
     "drifted documents whose values happened to stay right; those are released after a one-off check, which is the "
     "intended price of stopping a layout change before trusting it.",
     "`data/evidence.json` → `false_quarantine`, `benign_drift_quarantined_pct`; confidence-routing bars from "
     "`scripts/benchmark_charts.py` rerun."),
    ("4-per-scenario-catch-rate.png", "Catch rate per drift scenario",
     "{scen_line}",
     "Rerun of `backend/app/drift/experiment.py` per document (template extractor, seeds 0-4) by "
     "`scripts/benchmark_charts.py`; only drifted documents with a wrong extracted value count."),
    ("5-drift-score-distribution.png", "Drift score distribution",
     "Each document's drift score divided by its calibrated threshold. {d_clean:.1f}% of normal documents are above "
     "the threshold, against {d_err:.1f}% of wrong-value documents and {d_ben:.1f}% of drifted documents whose "
     "values stayed right.",
     "Rerun by `scripts/benchmark_charts.py` (template extractor, seeds 0-4 pooled)."),
    ("6a-threshold-tradeoff.png", "Detector threshold trade-off",
     "Scaling the calibrated threshold: at 0.5x false alarms appear (15.9% of normal documents); from 1.0x upwards "
     "they are 0%, and the catch rate falls as the threshold rises (93.9% at 1.0x, 71.9% at 4x).",
     "`data/evidence.json` → `tradeoff` (template extractor, seed 0)."),
    ("6b-ablation.png", "Ablation: which fingerprint components matter",
     "Removing the value-relations component drops the catch rate from 93.9% to 82.6%; removing value patterns drops "
     "it to 85.4%. Other components are redundant on this corpus (no change). False alarms stay 0% throughout.",
     "`data/evidence.json` → `ablation` (template extractor, seed 0)."),
    ("7-sample-sets.png", "Real-looking sample sets",
     "{sample_line}",
     "`data/samples/*/` (normal/ → template, to-check/ → checked one at a time via the API on an in-memory database; "
     "expected outcomes in each ANSWERS.txt)."),
]


def write_docs(ev, scen_stats, scen_order, dist, sm):
    bx = ev["by_extractor"]
    best = ", ".join(f"{NICE[s]} {scen_stats[s][1][0][0]:.0f}% vs {scen_stats[s][1][2][0]:.0f}%"
                     for s in scen_order if scen_stats[s][0] >= 1)
    fmt = {
        "dq_t": bx["template"]["caught_by_drift_quarantine_pct"]["mean"],
        "dq_r": bx["regex"]["caught_by_drift_quarantine_pct"]["mean"],
        "cr_t": bx["template"]["caught_by_confidence_routing_pct"]["mean"],
        "cr_r": bx["regex"]["caught_by_confidence_routing_pct"]["mean"],
        "scen_line": "Template extractor, drift quarantine vs confidence routing < 0.8, per scenario: " + best + ".",
        "d_clean": dist["Normal documents"], "d_err": dist["Drifted, wrong value extracted"],
        "d_ben": dist["Drifted, values still right"],
        "sample_line": "; ".join(
            f"{s['set']}: " + ", ".join(f"{d['file']} {d['state'].lower()} ({d['score'] / d['threshold']:.1f}x limit)"
                                        for d in s["docs"]) for s in sm) if sm else "Not generated.",
    }
    md = ["# Benchmarks: drift quarantine vs confidence routing", "",
          "Generated by `scripts/benchmark_charts.py` from `data/evidence.json` (written by `scripts/evidence.py`) and "
          "a per-document rerun of the same harness (`backend/app/drift/experiment.py`, seeds 0-4, 3 document types, "
          "500 normal + 700 drifted documents per type per seed). A *wrong-value document* is a drifted document where "
          "the extractor returned at least one non-null value that differs from ground truth. *Confidence routing* "
          "sends a document to review when any field's confidence is under the threshold or a required field is "
          "empty. Local only: confidential before patent filing.", ""]
    html_parts = []
    for fn, title, cap, src in CAPTIONS:
        if not (OUT / fn).exists():
            continue
        cap = cap.format(**fmt)
        md += [f"## {title}", "", f"![{title}]({fn})", "", cap, "", f"*Source:* {src}", ""]
        img = base64.b64encode((OUT / fn).read_bytes()).decode()
        src_html = src.replace("`", "")
        html_parts.append(f'<section><h2>{title}</h2><img alt="{title}" src="data:image/png;base64,{img}">'
                          f'<p>{cap}</p><p class="src">Source: {src_html}</p></section>')
    (OUT / "README.md").write_text("\n".join(md))
    html = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Drift Quarantine Benchmarks</title>
<style>
:root{{--bg:#fafafa;--card:#fff;--ink:#222;--muted:#5a5a5a;--line:#e4e4e4}}
body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 -apple-system,Segoe UI,Helvetica,Arial,sans-serif}}
main{{max-width:1180px;margin:0 auto;padding:32px 16px 64px}}
h1{{font-size:26px;margin:0 0 8px}} .lede{{color:var(--muted);max-width:900px}}
section{{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:20px;margin:24px 0}}
h2{{font-size:18px;margin:0 0 12px}} img{{max-width:100%;height:auto;display:block;margin:0 auto}}
.src{{color:var(--muted);font-size:13px}}
</style></head><body><main><h1>Drift quarantine vs confidence routing</h1>
<p class="lede">{md[2]}</p>
{''.join(html_parts)}
</main></body></html>"""
    html = html.replace("`", "").replace("*wrong-value document*", "wrong-value document").replace(
        "*Confidence routing*", "Confidence routing")
    (OUT / "benchmarks.html").write_text(html)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    ev = json.loads((ROOT / "data" / "evidence.json").read_text())
    data = collect()
    sm = samples()
    chart1(ev)
    chart2(ev, data)
    chart3(ev, data)
    scen_stats, scen_order = chart4(data)
    dist = chart5(data)
    chart6(ev)
    chart7(sm)
    write_docs(ev, scen_stats, scen_order, dist, sm)
    print("scenarios:", {s: (round(v[0], 1), [round(x[0], 1) for x in v[1]]) for s, v in scen_stats.items()})
    print("dist:", dist)
    for k in EXTRACTORS:
        print(k, "cr clean routed by t:", {t: round(ms([summarize(data[k][s], t)["cr_clean"] for s in SEEDS])[0], 2)
                                            for t in CONF_SWEEP})
        print(k, "seed means:", {key: round(ms([summarize(data[k][s])[key] for s in SEEDS])[0], 2)
                                 for key in summarize(data[k][0])})
    print("samples:", json.dumps(sm))


if __name__ == "__main__":
    main()
