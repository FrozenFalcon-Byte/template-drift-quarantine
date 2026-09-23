"""Step 1: structural fingerprints at the text / field-schema level.

A baseline is learned per document type from extraction output on normal
documents. It records which field identifiers (labels) appear and how often,
which label each template field is bound to, each field's value kind and
format patterns, null rates, the section structure and label ordering, and
invariants between field values that hold across the corpus (one amount is
the sum of two others; one date never precedes another). No bounding boxes,
pixels or font metadata are used.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from itertools import combinations, permutations
from statistics import mean
from typing import Any

from .extract import Extraction
from .values import detect_kind, id_pattern, shape

Fingerprint = dict[str, Any]


def fingerprint(ex: Extraction) -> Fingerprint:
    """The fingerprint of one extracted document."""
    return {
        "doc_type": ex.doc_type,
        "sections": [name for name, _ in ex.parsed.sections],
        "labels": [[sec, label] for sec, label in ex.parsed.labels],
        "fields": {
            name: {
                "label": f.source_label,
                "section": f.source_section,
                "position": f.position,
                "kind": detect_kind(f.value),
                "shape": shape(f.value),
                "id_pattern": id_pattern(f.value) if f.kind == "id" else None,
                "null": f.value is None,
                "sample": f.value,
                "norm": f.normalized,
            }
            for name, f in ex.fields.items()
        },
    }


def _freqs(counter: Counter, n: int) -> dict[str, float]:
    return {k: round(v / n, 4) for k, v in counter.most_common()}


def learn_baseline(extractions: list[Extraction]) -> Fingerprint:
    """Aggregate per-document fingerprints from a normal corpus into a baseline."""
    if not extractions:
        raise ValueError("need at least one document to learn a baseline")
    doc_type = extractions[0].doc_type
    prints = [fingerprint(ex) for ex in extractions]
    n = len(prints)

    section_counts: Counter = Counter()
    label_counts: Counter = Counter()
    label_positions: dict[str, dict[str, list[int]]] = defaultdict(lambda: defaultdict(list))
    for fp in prints:
        section_counts.update(set(fp["sections"]))
        label_counts.update({label for _, label in fp["labels"]})
        per_section: dict[str, int] = defaultdict(int)
        for sec, label in fp["labels"]:
            per_section[sec] += 1
            label_positions[sec][label].append(per_section[sec])

    fields: dict[str, Any] = {}
    for name in prints[0]["fields"]:
        obs = [fp["fields"][name] for fp in prints]
        present = [o for o in obs if not o["null"]]
        fields[name] = {
            "labels": _freqs(Counter(o["label"] for o in present), max(len(present), 1)),
            "kinds": _freqs(Counter(o["kind"] for o in present), max(len(present), 1)),
            "shapes": _freqs(Counter(o["shape"] for o in present), max(len(present), 1)),
            "id_patterns": _freqs(Counter(o["id_pattern"] for o in present if o["id_pattern"]), max(len(present), 1)),
            "null_rate": round(1 - len(present) / n, 4),
            "section": Counter(o["section"] for o in present).most_common(1)[0][0] if present else None,
            "examples": [o["sample"] for o in present[:3]],
        }

    kinds = {name: next(iter(f["kinds"]), None) for name, f in fields.items()}
    section_order = sorted(section_counts, key=lambda s: mean(
        fp["sections"].index(s) for fp in prints if s in fp["sections"]))
    return {
        "doc_type": doc_type,
        "n_docs": n,
        "sections": _freqs(section_counts, n),
        "section_order": section_order,
        "labels": _freqs(label_counts, n),
        "label_order": {
            sec: sorted(labels, key=lambda lbl: mean(labels[lbl]))
            for sec, labels in label_positions.items()
        },
        "fields": fields,
        "invariants": learn_invariants(prints, kinds),
    }


INVARIANT_SUPPORT = 20  # documents with every field involved present
INVARIANT_HOLD = 0.99


def sum_holds(a: float, b: float, c: float) -> bool:
    return abs(a + b - c) <= max(0.02, 0.005 * abs(c))


def _num(fp: Fingerprint, name: str) -> float | None:
    v = fp["fields"][name].get("norm")
    try:
        return float(v) if v is not None else None
    except ValueError:
        return None


def learn_invariants(prints: list[Fingerprint], kinds: dict[str, str | None]) -> list[dict[str, Any]]:
    """Relations between field values that hold in at least 99% of the corpus.

    Discovered from the data, not declared per template: every pair of money
    fields is tested as the sum of a third, and every pair of date fields for
    a fixed order.
    """
    found = []
    money = [n for n, k in kinds.items() if k == "money"]
    for a, b in combinations(money, 2):
        for c in money:
            if c in (a, b):
                continue
            rows = [(x, y, z) for fp in prints
                    if None not in (x := _num(fp, a), y := _num(fp, b), z := _num(fp, c))]
            if len(rows) >= INVARIANT_SUPPORT and sum(sum_holds(*r) for r in rows) / len(rows) >= INVARIANT_HOLD:
                found.append({"type": "sum", "fields": [a, b, c], "support": len(rows)})
    dates = [n for n, k in kinds.items() if k == "date"]
    for a, b in permutations(dates, 2):
        rows = [(fp["fields"][a]["norm"], fp["fields"][b]["norm"]) for fp in prints
                if fp["fields"][a]["norm"] and fp["fields"][b]["norm"]]
        if (len(rows) >= INVARIANT_SUPPORT and sum(x <= y for x, y in rows) / len(rows) >= INVARIANT_HOLD
                and sum(x < y for x, y in rows) / len(rows) >= 0.5):
            found.append({"type": "before", "fields": [a, b], "support": len(rows)})
    return found


def violated(inv: dict[str, Any], fp: Fingerprint) -> bool | None:
    """True/False when the invariant applies to this document, None when a field is missing."""
    if inv["type"] == "sum":
        vals = [_num(fp, n) for n in inv["fields"]]
        return None if None in vals else not sum_holds(*vals)
    a, b = (fp["fields"][n]["norm"] for n in inv["fields"])
    return None if not (a and b) else not a <= b
