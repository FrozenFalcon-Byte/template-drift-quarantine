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


def _stable_patterns(present: list[dict[str, Any]]) -> dict[str, float]:
    """An identifier's exact formats, only when the samples share one.

    `INV-99999` repeated across samples is a format worth enforcing. A GSTIN or
    an e-invoice hash keeps its letters too, so every sample has its own
    "format"; then there is nothing to enforce and the coarse shape is used.
    """
    pats = Counter(o["id_pattern"] for o in present if o["id_pattern"])
    if not pats or pats.most_common(1)[0][1] < max(2, 0.5 * len(present)):
        return {}
    return _freqs(pats, max(len(present), 1))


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
            "id_patterns": _stable_patterns(present),
            "null_rate": round(1 - len(present) / n, 4),
            "section": Counter(o["section"] for o in present).most_common(1)[0][0] if present else None,
            "sections": _freqs(Counter(o["section"] for o in present), max(len(present), 1)),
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
# A template learned from a handful of uploaded samples can still learn a
# relation, but only one present and holding in every sample, and only above a
# floor at which a coincidence is unlikely (a chance date order holds in 8
# random samples about 1 time in 256). Corpora of 20+ use the rule above.
SMALL_SUPPORT = {"sum": 5, "before": 8}


def _support_needed(kind: str, n: int) -> int:
    # every sample, less one in six: a scan whose amount OCR could not read should not hide a rule
    return min(INVARIANT_SUPPORT, max(SMALL_SUPPORT[kind], n - n // 6))


def _informative(rows: list[tuple[float, ...]]) -> bool:
    """Every addend matters: the sum must not still hold, in most documents, with one of them left out.

    A round-off of a few paise sits inside the tolerance on a large total, so
    `Net + Round Off = Gross` would "hold" with the sign the wrong way round,
    and would never catch anything."""
    for k in range(len(rows[0]) - 1):
        if sum(sum_holds(*(r[:k] + r[k + 1:])) for r in rows) >= 0.5 * len(rows):
            return False
    return True


def sum_holds(*vals: float) -> bool:
    """The last value is the sum of the others (to the rupee/cent, or within 0.5%)."""
    *parts, total = vals
    return abs(sum(parts) - total) <= max(0.02, 0.005 * abs(total))


def _num(fp: Fingerprint, name: str) -> float | None:
    v = fp["fields"][name].get("norm")
    try:
        return float(v) if v is not None else None
    except ValueError:
        return None


def learn_invariants(prints: list[Fingerprint], kinds: dict[str, str | None]) -> list[dict[str, Any]]:
    """Relations between field values that hold in at least 99% of the corpus.

    Discovered from the data, not declared per template: every pair of money
    fields is tested as the sum of a third (and every three, for totals built
    from split taxes such as CGST + SGST), and every pair of date fields for a
    fixed order.
    """
    found = []
    n = len(prints)
    money = [n for n, k in kinds.items() if k == "money"]
    for a, b in combinations(money, 2):
        for c in money:
            if c in (a, b):
                continue
            rows = [(x, y, z) for fp in prints
                    if None not in (x := _num(fp, a), y := _num(fp, b), z := _num(fp, c))]
            if (len(rows) >= _support_needed("sum", n) and sum(sum_holds(*r) for r in rows) / len(rows) >= INVARIANT_HOLD
                    and _informative(rows)):
                found.append({"type": "sum", "fields": [a, b, c], "support": len(rows)})
    pairs = {frozenset(i["fields"][:2]) | {i["fields"][2]} for i in found}
    for parts in combinations(money, 3):
        for c in money:
            if c in parts or any(set(p) <= s for s in pairs for p in combinations(parts + (c,), 3)):
                continue  # already explained by a two-part sum
            fields = [*parts, c]
            rows = [v for fp in prints if None not in (v := tuple(_num(fp, x) for x in fields))]
            if (len(rows) >= _support_needed("sum", n) and sum(sum_holds(*r) for r in rows) / len(rows) >= INVARIANT_HOLD
                    and _informative(rows)):
                found.append({"type": "sum", "fields": fields, "support": len(rows)})
    dates = [n for n, k in kinds.items() if k == "date"]
    for a, b in permutations(dates, 2):
        rows = [(fp["fields"][a]["norm"], fp["fields"][b]["norm"]) for fp in prints
                if fp["fields"][a]["norm"] and fp["fields"][b]["norm"]]
        if (len(rows) >= _support_needed("before", n) and sum(x <= y for x, y in rows) / len(rows) >= INVARIANT_HOLD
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
