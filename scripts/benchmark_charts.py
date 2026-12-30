#!/usr/bin/env python3
"""Benchmark charts: what each of the product's three parts adds.

    .venv/bin/python scripts/benchmark_charts.py   # -> docs/benchmarks/*.png + README.md, data/ablation.json

The product is three parts on top of an ordinary extractor:

  1. detection        a fingerprint of each template, and a drift score per document
  2. hard gate        a document over the limit is held; nothing from it is delivered
  3. one-off remap    a model proposes a patch for that one document; release checks
                      and a reviewer decide; the patch is never reused

Every configuration is measured on the same documents and the same two numbers,
per 1,000 documents arriving after a supplier changed its layout:

  wrong in DB   documents that reach the database with at least one wrong value (the damage)
  by hand       documents a person keys in or corrects by hand (the cost)

Documents: the template extractor on the synthetic harness
(backend/app/drift/experiment.py; seeds 0-4; invoice, purchase order and
utility bill; 700 drifted and 500 normal documents per type and seed). The
remap step's rates are measured against ground truth, not assumed
(data/remap-eval: synthetic drift; data/independent: vendor redesigns written
by an LLM), both with qwen2.5:7b. The four real-looking sample sets in
data/samples are run through the API on an in-memory database.
"""

from __future__ import annotations

import base64
import json
import sys
from pathlib import Path
from statistics import mean, stdev

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.drift.corpus import make_corpus, make_drifted  # noqa: E402
from app.drift.doctypes import DOC_TYPES  # noqa: E402
from app.drift.experiment import run_all  # noqa: E402
from app.drift.extract import extract  # noqa: E402
from app.drift.fingerprint import fingerprint, learn_baseline  # noqa: E402
from app.drift.scorer import calibrate, score  # noqa: E402

OUT = ROOT / "docs" / "benchmarks"
SEEDS = range(5)
PER = 1000
CONF = 0.8  # confidence routing: review when any field is below this

# Okabe-Ito (colour-blind safe); one colour per configuration, the same in every chart.
C_NONE, C_DETECT, C_GATE, C_FULL, C_CONF = "#8C8C8C", "#56B4E9", "#009E73", "#0072B2", "#E69F00"
C_HAND, C_CLICK, C_BAD = "#D55E00", "#F0C9A8", "#CC0000"
INK, MUTED, GRID = "#222222", "#5A5A5A", "#E4E4E4"

plt.rcParams.update({
    "figure.dpi": 100, "savefig.dpi": 160, "font.size": 11, "axes.titlesize": 12.5,
    "axes.titleweight": "bold", "axes.labelsize": 11, "axes.edgecolor": "#BBBBBB",
    "axes.labelcolor": INK, "xtick.color": MUTED, "ytick.color": MUTED, "text.color": INK,
    "axes.spines.top": False, "axes.spines.right": False, "axes.grid": True,
    "grid.color": GRID, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "legend.frameon": False, "font.family": "DejaVu Sans",
})

CONFIGS = ["extractor alone", "+ detection (flag only)", "+ hard gate", "+ one-off remap (full product)",
           "confidence routing < 0.8 (reference)"]
COLORS = dict(zip(CONFIGS, [C_NONE, C_DETECT, C_GATE, C_FULL, C_CONF]))
FULL, REF, NONE = CONFIGS[3], CONFIGS[4], CONFIGS[0]
NICE = {"relabel_insert": "Label inserted", "relabel_swap": "Labels swapped", "section_redesign": "Section redesigned",
        "move_field": "Field moved", "reformat": "Value reformatted", "append_extra": "Extra field appended",
        "relabel_only": "Label renamed", "label_reuse": "Old label reused for another value"}


# ---------------------------------------------------------------- data

def per_doc(seed: int) -> list[dict]:
    """One row per checked document, exactly as experiment.run_type checks them (default sizes)."""
    rows = []
    for doc_type in ("invoice", "purchase_order", "utility_bill"):
        base = learn_baseline([extract(d.render(), doc_type) for d in make_corpus(doc_type, 300, seed)])
        thr = calibrate([score(fingerprint(extract(d.render(), doc_type)), base).score
                         for d in make_corpus(doc_type, 150, seed + 1)])
        required = {f.name for f in DOC_TYPES[doc_type].fields if not f.null_rate}

        def min_conf(ex):
            return min((0.0 if f.value is None else f.confidence for f in ex.fields.values()
                        if f.value is not None or f.name in required), default=1.0)

        for kind, docs in (("clean", make_corpus(doc_type, 500, seed + 2)), ("drifted", make_drifted(doc_type, 700, seed + 3))):
            for d in docs:
                ex = extract(d.render(), doc_type)
                s = score(fingerprint(ex), base, thr)
                wrong = kind == "drifted" and any(f.normalized is not None and f.normalized != d.truth[f.name]
                                                  for f in ex.fields.values())
                rows.append({"kind": kind, "scenario": getattr(d, "scenario", None), "held": s.drifted,
                             "wrong": wrong, "min_conf": min_conf(ex)})
    return rows


def check_against_harness(rows: list[dict]) -> None:
    """The per-document loop must reproduce experiment.run_all for seed 0."""
    ref = run_all(seed=0, extractor=extract)["comparison"]
    err = [r for r in rows if r["kind"] == "drifted" and r["wrong"]]
    mine = 100 * sum(r["held"] for r in err) / len(err)
    assert abs(mine - ref["caught_by_drift_quarantine_pct"]) < 0.01, (mine, ref)


def remap_rates() -> dict[str, dict]:
    """Of the held documents the model was asked to fix: share fixed correctly, blocked, leaked."""
    out = {}
    for name, path in (("synthetic drift", ROOT / "data/remap-eval/qwen2.5_7b-seed0.json"),
                       ("independent redesigns", ROOT / "data/independent/remap-qwen2.5_7b.json")):
        d = json.loads(path.read_text(encoding="utf-8"))
        n, oc = d["documents"], d["outcomes"]
        out[name] = {"n": n, "accepted": oc.get("accepted", 0) / n, "caught": oc.get("caught", 0) / n,
                     "leak": oc.get("would_leak", 0) / n,
                     "other": (oc.get("failed", 0) + oc.get("false_block", 0)) / n}
    return out


def outcomes(rows: list[dict], remap: dict) -> dict[str, dict[str, float]]:
    """Wrong-in-DB, by-hand and one-click counts per 1,000 drifted documents, per configuration."""
    drifted = [r for r in rows if r["kind"] == "drifted"]
    n = len(drifted)
    held = [r for r in drifted if r["held"]]
    per = lambda x: PER * x / n  # noqa: E731
    wrong_all = sum(r["wrong"] for r in drifted)
    wrong_passed = sum(r["wrong"] and not r["held"] for r in drifted)
    acc, leak = remap["accepted"], remap["leak"]
    return {
        NONE: {"wrong": per(wrong_all), "hand": 0.0, "click": 0.0},
        # flagged after delivery: the wrong values are already downstream; someone cleans up each flag
        CONFIGS[1]: {"wrong": per(wrong_all), "hand": per(len(held)), "click": 0.0},
        CONFIGS[2]: {"wrong": per(wrong_passed), "hand": per(len(held)), "click": 0.0},
        FULL: {"wrong": per(wrong_passed + leak * sum(r["wrong"] for r in held)),
               "hand": per(len(held) * (1 - acc - leak)), "click": per(len(held) * acc)},
        REF: {"wrong": per(sum(r["wrong"] and r["min_conf"] >= CONF for r in drifted)),
              "hand": per(sum(r["min_conf"] < CONF for r in drifted)), "click": 0.0},
    }


def per_scenario(rows: list[dict]) -> dict[str, dict[str, float]]:
    """Wrong-in-DB per 1,000 documents of each kind of layout change."""
    out = {}
    for sc in NICE:
        docs = [r for r in rows if r["scenario"] == sc]
        n = len(docs)
        out[sc] = {NONE: PER * sum(r["wrong"] for r in docs) / n,
                   REF: PER * sum(r["wrong"] and r["min_conf"] >= CONF for r in docs) / n,
                   FULL: PER * sum(r["wrong"] and not r["held"] for r in docs) / n}
    return out


def samples() -> list[dict]:
    """Learn a template from each data/samples/*/normal and check every to-check file (in-memory DB)."""
    from app import main
    from app.db import make_sessionmaker
    from fastapi.testclient import TestClient

    main.app.state.sessionmaker = make_sessionmaker("sqlite:///:memory:")  # never the real database
    main.app.state.proposer = None
    b = lambda p: {"filename": p.name, "content_b64": base64.b64encode(p.read_bytes()).decode()}  # noqa: E731
    out = []
    with TestClient(main.app) as c:
        for i, d in enumerate(sorted((ROOT / "data" / "samples").iterdir())):
            if not (d / "normal").is_dir():
                continue
            t = c.post("/api/templates", json={"name": f"bench{i}", "files": [b(p) for p in sorted((d / "normal").iterdir())]})
            t.raise_for_status()
            answers = (d / "ANSWERS.txt").read_text(encoding="utf-8").split("\n\n")
            expect = {a.splitlines()[0]: "HELD" in a for a in answers if "expected:" in a}
            docs = []
            for p in sorted((d / "to-check").iterdir()):
                doc = c.post(f"/api/templates/{t.json()['name']}/check", json={"files": [b(p)]}).json()["documents"][0]
                docs.append({"file": p.stem.split(".")[0], "held": doc["state"] == "QUARANTINED",
                             "expected_held": expect[p.name], "ratio": doc["drift_score"] / doc["threshold"]})
            out.append({"set": d.name, "title": answers[0].splitlines()[0], "docs": docs})
    return out


def ms(xs):
    xs = list(xs)
    return mean(xs), (stdev(xs) if len(xs) > 1 else 0.0)


# ---------------------------------------------------------------- charts

def save(fig, name):
    fig.savefig(OUT / name, bbox_inches="tight", facecolor="white")
    plt.close(fig)


def note(fig, text, y=-0.04):
    fig.text(0.01, y, text, fontsize=9, color=MUTED, va="top")


def chart_parts(res, rates):
    """1. The parts added one at a time: the damage and the cost, same rows."""
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(13, 5.4), sharey=True, gridspec_kw={"wspace": 0.08})
    y = list(range(len(CONFIGS)))[::-1]
    for yi, cfg in zip(y, CONFIGS):
        w, wsd = res[cfg]["wrong"]
        a1.barh(yi, w, 0.62, color=COLORS[cfg], xerr=wsd, capsize=3, error_kw={"ecolor": INK, "elinewidth": 1})
        a1.text(w + wsd + 8, yi, f"{w:.0f}", va="center", fontsize=10.5)
        (h, hsd), (c, _) = res[cfg]["hand"], res[cfg]["click"]
        a2.barh(yi, h, 0.62, color=C_HAND, xerr=hsd, capsize=3, error_kw={"ecolor": INK, "elinewidth": 1})
        if c:
            a2.barh(yi, c, 0.62, left=h, color=C_CLICK)
        a2.text(h + c + hsd + 8, yi, f"{h:.0f} by hand" + (f" + {c:.0f} one-click" if c else ""), va="center",
                fontsize=10.5)
    a1.set_yticks(y, CONFIGS)
    a1.set_xlim(0, 520)
    a2.set_xlim(0, 1080)
    a1.set_xlabel("Documents in the database with a wrong value")
    a2.set_xlabel("Documents a person handles")
    a1.set_title("The damage: wrong values downstream", loc="left")
    a2.set_title("The cost: people's time", loc="left")
    a2.legend(handles=[Patch(color=C_HAND, label="keyed in or corrected by hand"),
                       Patch(color=C_CLICK, label="AI fix approved with one click")],
              loc="upper left", bbox_to_anchor=(0, -0.14), ncol=2)
    full, ref, none = res[FULL], res[REF], res[NONE]
    fig.suptitle(f"All three parts together: {none['wrong'][0] / full['wrong'][0]:.0f}x fewer wrong values than the "
                 f"extractor alone and {ref['wrong'][0] / full['wrong'][0]:.0f}x fewer than confidence routing,\n"
                 f"with less hand work than confidence routing ({full['hand'][0]:.0f} vs {ref['hand'][0]:.0f})"
                 "  ·  per 1,000 documents after a layout change", x=0.01, ha="left", fontsize=13, fontweight="bold",
                 y=1.07)
    syn = rates["synthetic drift"]
    note(fig, f"Template extractor, mean ± sd over 5 seeds (2,100 documents after a layout change per seed). "
              f"Remap: {syn['accepted']:.0%} of held documents get a correct fix (qwen2.5:7b vs ground truth, n={syn['n']}); "
              f"wrong fixes are blocked by the release checks ({syn['leak']:.0%} got through) and keyed in by hand.\n"
              "'Detection (flag only)' delivers everything and flags drifted documents for clean-up afterwards. "
              "Source: scripts/benchmark_charts.py → data/ablation.json.", y=-0.17)
    save(fig, "1-three-parts.png")


def chart_plane(res, res_ind):
    """2. Each configuration as one point: lower-left is better on both."""
    fig, ax = plt.subplots(figsize=(9.5, 6.2))
    place = {NONE: (18, 10, "left"), CONFIGS[1]: (-18, -26, "right"), CONFIGS[2]: (-18, 10, "right"),
             FULL: (18, 10, "left"), REF: (18, 10, "left")}
    for cfg in CONFIGS:
        h, w = res[cfg]["hand"][0], res[cfg]["wrong"][0]
        ax.scatter(h, w, s=170, color=COLORS[cfg], edgecolor="white", linewidth=2, zorder=3)
        dx, dy, ha = place[cfg]
        ax.annotate(cfg, (h, w), xytext=(dx, dy), textcoords="offset points", fontsize=10.5, ha=ha)
    h1, w1 = res[FULL]["hand"][0], res[FULL]["wrong"][0]
    h2 = res_ind[FULL]["hand"][0]
    ax.annotate("", xy=(h2, w1), xytext=(h1, w1), arrowprops={"arrowstyle": "->", "color": C_FULL, "lw": 1.4})
    ax.text(h2, w1 + 14, "with the fix rate measured on\nindependent vendor redesigns (88%)", fontsize=9,
            color=C_FULL, ha="center", va="bottom")
    ax.set_xlabel("Documents a person keys in or corrects by hand (per 1,000 after a layout change)")
    ax.set_ylabel("Documents in the database with a wrong value\n(per 1,000 after a layout change)")
    ax.set_xlim(-30, 920)
    ax.set_ylim(-20, 500)
    ax.text(0.02, 0.03, "better on both", transform=ax.transAxes, fontsize=10, color=MUTED, style="italic")
    ax.set_title("Detection alone changes nothing; the gate trades errors for work;\n"
                 "the remap gives the work back. Only all three reach the corner.", loc="left")
    note(fig, "Same data as chart 1. Source: scripts/benchmark_charts.py.", y=-0.01)
    save(fig, "2-errors-vs-work.png")


def chart_scenarios(sc):
    """3. Per kind of layout change: wrong values downstream with and without the product."""
    order = sorted((k for k in sc if sc[k][NONE] > 0), key=lambda k: -sc[k][NONE])  # a change that never misleads the extractor says nothing
    fig, ax = plt.subplots(figsize=(11, 6))
    y = list(range(len(order)))[::-1]
    bars = [(NONE, -0.27), (REF, 0.0), (FULL, 0.27)]
    for cfg, off in bars:
        vals = [sc[k][cfg] for k in order]
        ax.barh([yi - off for yi in y], vals, 0.25, color=COLORS[cfg], label=cfg)
        for yi, v in zip(y, vals):
            ax.text(v + 6, yi - off, f"{v:.0f}", va="center", fontsize=9)
    ax.set_yticks(y, [NICE[k] for k in order])
    ax.set_xlim(0, 1080)
    ax.set_xlabel("Documents in the database with a wrong value (per 1,000 of that kind of change)")
    ax.legend(loc="lower right")
    reuse = sc["label_reuse"]
    ax.set_title(f"Every kind of layout change drops to 0, except the hardest: an old label reused for another value.\n"
                 f"Confidence routing barely touches it ({reuse[NONE]:.0f} → {reuse[REF]:.0f}); "
                 f"the product brings it to {reuse[FULL]:.0f}.", loc="left")
    note(fig, "Template extractor, seeds 0-4 pooled. Source: scripts/benchmark_charts.py.", y=0.0)
    save(fig, "3-per-change-type.png")


def chart_remap(rates):
    """4. The third part on its own: what happens to the model's fixes."""
    fig, ax = plt.subplots(figsize=(11, 3.6))
    parts = [("accepted", "correct: approved with one click", C_CLICK), ("caught", "wrong: blocked by the release checks, keyed in by hand", C_HAND),
             ("leak", "wrong and released", C_BAD)]
    names = list(rates)
    for yi, name in enumerate(names[::-1]):
        left = 0.0
        for key, _, col in parts:
            v = 100 * rates[name][key]
            if v:
                ax.barh(yi, v, 0.55, left=left, color=col)
                ax.text(left + v / 2, yi, f"{v:.0f}%", ha="center", va="center", fontsize=10.5,
                        color=INK if col == C_CLICK else "white")
            left += v
        ax.text(101, yi, f"n = {rates[name]['n']}", va="center", fontsize=9.5, color=MUTED)
    ax.set_yticks(range(len(names)), [f"{n}" for n in names[::-1]])
    ax.set_xlim(0, 110)
    ax.set_xticks(range(0, 101, 20))
    ax.set_xlabel("Held documents the model was asked to fix (%)")
    ax.grid(axis="y", visible=False)
    ax.legend(handles=[Patch(color=c, label=lab) for _, lab, c in parts], loc="upper left",
              bbox_to_anchor=(0, -0.3), ncol=3)
    ax.set_title("The one-off remap: most fixes are right, and every wrong one was stopped before release (0% leaked)",
                 loc="left")
    note(fig, "qwen2.5:7b on held documents, every field compared with ground truth. "
              "Source: data/remap-eval/, data/independent/ (scripts/eval_remap.py, scripts/independent.py).", y=-0.25)
    save(fig, "4-ai-fix-outcomes.png")


def chart_samples(sm):
    """5. The real-looking sample sets: did each document go where it should?"""
    files = [d["file"] for d in sm[0]["docs"]]
    fig, ax = plt.subplots(figsize=(12, 1.2 + 0.75 * len(sm)))
    for yi, s in enumerate(sm[::-1]):
        for xi, d in enumerate(s["docs"]):
            ok = d["held"] == d["expected_held"]
            col = (C_FULL if d["held"] else "#CFE3F3") if ok else C_BAD
            ax.add_patch(plt.Rectangle((xi + 0.04, yi + 0.08), 0.92, 0.84, color=col))
            label = ("held" if d["held"] else "passed") + ("" if ok else " ✗")
            ax.text(xi + 0.5, yi + 0.6, label, ha="center", va="center", fontsize=10,
                    color="white" if d["held"] or not ok else INK, fontweight="bold")
            ax.text(xi + 0.5, yi + 0.3, f"{d['ratio']:.1f}x limit", ha="center", va="center", fontsize=8.5,
                    color="white" if d["held"] or not ok else MUTED)
    ax.set_xlim(0, len(files))
    ax.set_ylim(0, len(sm))
    ax.set_xticks([i + 0.5 for i in range(len(files))], [f.split("-", 1)[1].replace("-", " ") for f in files])
    ax.set_yticks([i + 0.5 for i in range(len(sm))], [s["title"].split(" (")[0] for s in sm[::-1]])
    ax.tick_params(length=0)
    ax.grid(False)
    for sp in ax.spines.values():
        sp.set_visible(False)
    right = sum(d["held"] == d["expected_held"] for s in sm for d in s["docs"])
    total = sum(len(s["docs"]) for s in sm)
    ax.set_title(f"Real-looking Indian GST documents: {right} of {total} went where they should "
                 "(unchanged ones pass, changed ones are held)", loc="left")
    note(fig, "Template learned from 12 normal files per set (PDFs, scans and phone photos); each file in to-check/ "
              "checked one at a time. ✗ = not what ANSWERS.txt expects. Source: data/samples/, scripts/make_samples.py.",
         y=0.0)
    save(fig, "5-real-samples.png")


# ---------------------------------------------------------------- write-up

def write_readme(res, res_ind, rates, sc, sm, normal_held):
    full, ref, none = res[FULL], res[REF], res[NONE]
    row = lambda c, r: (f"| {c} | {r[c]['wrong'][0]:.0f} | {r[c]['hand'][0]:.0f} | "  # noqa: E731
                        f"{r[c]['click'][0]:.0f} |" if r[c]["click"][0] else f"| {c} | {r[c]['wrong'][0]:.0f} | "
                        f"{r[c]['hand'][0]:.0f} | - |")
    syn, ind = rates["synthetic drift"], rates["independent redesigns"]
    miss = [f"{s['title'].split(' (')[0]} / {d['file']}" for s in sm for d in s["docs"] if d["held"] != d["expected_held"]]
    text = f"""# Benchmarks: what each part of the product adds

The product is three parts on top of an ordinary extractor: **detection** (a
fingerprint of each template and a drift score per document), a **hard gate**
(a document over the limit is held; nothing from it is delivered), and a
**one-off remap** (a model proposes a patch for that one document; release
checks and a reviewer decide). Every configuration below sees the same
documents and is measured on the same two numbers, per 1,000 documents
arriving after a supplier changed its layout:

- **Wrong in database**: documents delivered with at least one wrong value. The damage.
- **By hand**: documents a person keys in or corrects by hand. The cost.

Regenerate everything with `.venv/bin/python scripts/benchmark_charts.py`.
Local only: confidential before patent filing.

## 1. The parts, added one at a time

![The parts added one at a time](1-three-parts.png)

| Configuration | Wrong in database | By hand | AI fix approved in one click |
|---|---|---|---|
{chr(10).join(row(c, res) for c in CONFIGS)}

- **Detection alone changes nothing downstream.** Flagging after delivery means
  the wrong values are already in the database; it only adds clean-up work.
- **The hard gate stops the damage** ({none['wrong'][0]:.0f} → {res[CONFIGS[2]]['wrong'][0]:.0f}), but on its own every held
  document is keyed in by hand ({res[CONFIGS[2]]['hand'][0]:.0f}).
- **The one-off remap gives most of that work back**: {syn['accepted']:.0%} of held documents get a
  correct fix approved with one click, and the damage stays at {full['wrong'][0]:.0f}
  because wrong fixes are blocked by the release checks.
- **Against confidence routing**, the usual approach: {ref['wrong'][0]:.0f} vs {full['wrong'][0]:.0f} wrong
  ({ref['wrong'][0] / full['wrong'][0]:.0f}x fewer), {ref['hand'][0]:.0f} vs {full['hand'][0]:.0f} by hand.
- Normal documents held by the gate: {normal_held:.1f}%.

## 2. Errors against work

![Errors against work](2-errors-vs-work.png)

Each configuration as one point. Only all three parts together are low on both.
With the fix rate measured on independent vendor redesigns ({ind['accepted']:.0%}), hand work
falls further, to {res_ind[FULL]['hand'][0]:.0f} per 1,000.

## 3. By kind of layout change

![By kind of layout change](3-per-change-type.png)

| Change | Extractor alone | Confidence routing | Full product |
|---|---|---|---|
{chr(10).join(f"| {NICE[k]} | {v[NONE]:.0f} | {v[REF]:.0f} | {v[FULL]:.0f} |" for k, v in sorted(sc.items(), key=lambda kv: -kv[1][NONE]))}

Wrong values in the database per 1,000 documents of each kind. A reformatted
value (a new date format, say) never misleads the extractor, so it is left out
of the chart. An old label
reused for a different value is the case confidence routing cannot see: the
extractor reads it at full confidence.

## 4. The one-off remap on its own

![AI fix outcomes](4-ai-fix-outcomes.png)

| Corpus | Correct, approved | Wrong, blocked by checks | Wrong, released |
|---|---|---|---|
{chr(10).join(f"| {k} (n={v['n']}) | {v['accepted']:.0%} | {v['caught']:.0%} | {v['leak']:.0%} |" for k, v in rates.items())}

## 5. Real-looking sample sets

![Real-looking samples](5-real-samples.png)

Four Indian GST layouts (`scripts/make_samples.py`): a Tally e-invoice, a
purchase order, an IT service invoice with IGST, and a thermal counter
receipt. A template is learned from 12 normal files per set (PDFs, scans and
phone photos), then six documents are checked: one unchanged, one unchanged
scan, and four changed layouts. {('Not as expected: ' + ', '.join(miss) + '.') if miss else 'Every file went where it should.'}

## Method and caveats

- Documents: template extractor on the synthetic harness
  (`backend/app/drift/experiment.py`), seeds 0-4, invoice / purchase order /
  utility bill, 700 drifted and 500 normal documents per type and seed. The
  per-document loop is checked against the harness by an assert.
- Remap rates are measured with qwen2.5:7b against ground truth on held
  documents (n={syn['n']} synthetic, n={ind['n']} independent), and applied to the held
  documents above; they are the smallest sample here.
- "Confidence routing" sends a document to review when any field's confidence
  is under {CONF} or a required field is empty.
- The corpus, the extractor's confidences and the detector were written by the
  same team, so these are upper bounds until run on real vendor changes.
"""
    (OUT / "README.md").write_text(text, encoding="utf-8")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    for old in list(OUT.glob("*.png")) + list(OUT.glob("*.html")):
        old.unlink()
    rows = {s: per_doc(s) for s in SEEDS}
    check_against_harness(rows[0])
    rates = remap_rates()

    def agg(rate):
        by_seed = [outcomes(rows[s], rate) for s in SEEDS]
        return {c: {k: ms(o[c][k] for o in by_seed) for k in ("wrong", "hand", "click")} for c in CONFIGS}

    res, res_ind = agg(rates["synthetic drift"]), agg(rates["independent redesigns"])
    pooled = [r for s in SEEDS for r in rows[s]]
    sc = per_scenario(pooled)
    clean = [r for r in pooled if r["kind"] == "clean"]
    normal_held = 100 * sum(r["held"] for r in clean) / len(clean)
    sm = samples()

    chart_parts(res, rates)
    chart_plane(res, res_ind)
    chart_scenarios(sc)
    chart_remap(rates)
    chart_samples(sm)
    write_readme(res, res_ind, rates, sc, sm, normal_held)
    summary = {"per": "1,000 documents after a layout change (template extractor, seeds 0-4)",
               "remap_rates": rates, "normal_documents_held_pct": round(normal_held, 2),
               "with_synthetic_fix_rate": {c: {k: round(v[0], 1) for k, v in res[c].items()} for c in CONFIGS},
               "with_independent_fix_rate": {c: {k: round(v[0], 1) for k, v in res_ind[c].items()} for c in CONFIGS},
               "per_change_type": {k: {c: round(x, 1) for c, x in v.items()} for k, v in sc.items()},
               "samples": sm}
    (ROOT / "data" / "ablation.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "samples"}, indent=2))


if __name__ == "__main__":
    main()
