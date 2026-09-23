"""Step 1: structural fingerprints at the text / field-schema level.

A baseline is learned per document type from extraction output on normal
documents. It records which field identifiers (labels) appear and how often,
which label each template field is bound to, each field's value kind and
format patterns, null rates, and the section structure and label ordering.
No bounding boxes, pixels or font metadata are used.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from statistics import mean
from typing import Any

from .extract import Extraction
from .values import detect_kind, shape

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
                "null": f.value is None,
                "sample": f.value,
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
            "null_rate": round(1 - len(present) / n, 4),
            "section": Counter(o["section"] for o in present).most_common(1)[0][0] if present else None,
            "examples": [o["sample"] for o in present[:3]],
        }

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
    }
