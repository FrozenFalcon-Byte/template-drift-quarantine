"""Base extraction layer: a template extractor, as found in production pipelines.

It is deliberately *not* drift-aware. Each template field is anchored to a
label, a section and a position. When the label is missing it falls back to
the field's position, which is how layout-anchored extractors keep working
through small variations, and also how they produce confident wrong values
when a layout really changes. The confidence it reports reflects how the
value was found and whether it looks like the right kind of value, as in a
typical pipeline. It never says "this document's layout changed".
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from difflib import SequenceMatcher

from .corpus import ParsedDoc, parse
from .doctypes import DOC_TYPES, Kind
from .values import fits_kind, normalize

CONFIDENCE = {
    "patched": 0.97,
    "label": 0.97,
    "label_other_section": 0.94,
    "fuzzy_label": 0.90,
    "position": 0.88,
    "global_position": 0.82,
}
TYPE_MISMATCH_PENALTY = 0.55
FUZZY_MIN = 0.82


@dataclass
class ExtractedField:
    name: str
    kind: Kind
    value: str | None
    normalized: str | None
    confidence: float
    method: str | None  # how the value was located; None when not found
    source_label: str | None
    source_section: str | None
    position: int | None  # 1-based line position within its section


@dataclass
class Extraction:
    doc_type: str
    fields: dict[str, ExtractedField]
    parsed: ParsedDoc
    patch: dict[str, str | None] = field(default_factory=dict)

    def values(self) -> dict[str, str | None]:
        return {name: f.normalized for name, f in self.fields.items()}


@dataclass(frozen=True)
class Anchor:
    label: str
    section: str
    slot: int  # 0-based position within the template section
    global_slot: int


def template(doc_type: str) -> dict[str, Anchor]:
    spec = DOC_TYPES[doc_type]
    anchors, g = {}, 0
    for sec in spec.sections:
        for i, f in enumerate(sec.fields):
            anchors[f.name] = Anchor(f.label, sec.name, i, g)
            g += 1
    return anchors


def _jitter(*parts: str) -> float:
    h = int(hashlib.md5("|".join(parts).encode()).hexdigest()[:6], 16)
    return (h / 0xFFFFFF - 0.5) * 0.03


def extract(text: str, doc_type: str, patch: dict[str, str | None] | None = None) -> Extraction:
    """Extract every template field from `text`.

    `patch` is an approved one-off remap for this document only: template field
    -> label observed in this document (or None when the field is absent).
    """
    patch = patch or {}
    parsed = parse(text)
    spec = DOC_TYPES[doc_type]
    anchors = template(doc_type)
    known_labels = {a.label for a in anchors.values()}
    sections = dict(parsed.sections)
    flat = [(name, pos, label, value) for name, lines in parsed.sections for pos, (label, value) in enumerate(lines, 1)]

    def locate(fname: str) -> tuple[str, str, int, str, str] | None:
        anchor = anchors[fname]
        lines = sections.get(anchor.section)
        if fname in patch:
            target = patch[fname]
            # a label printed in several blocks (seller's and buyer's GSTIN): the field's own block first
            for pos, (label, value) in enumerate(lines or [], 1):
                if label == target:
                    return "patched", anchor.section, pos, label, value
            for sec, pos, label, value in flat:
                if label == target:
                    return "patched", sec, pos, label, value
            return None
        if lines is not None:
            for pos, (label, value) in enumerate(lines, 1):
                if label == anchor.label:
                    return "label", anchor.section, pos, label, value
        for sec, pos, label, value in flat:
            if label == anchor.label:
                return "label_other_section", sec, pos, label, value
        if lines is not None:
            best = max(
                ((SequenceMatcher(None, label.lower(), anchor.label.lower()).ratio(), pos, label, value)
                 for pos, (label, value) in enumerate(lines, 1)),
                default=None,
            )
            if best and best[0] >= FUZZY_MIN:
                return "fuzzy_label", anchor.section, best[1], best[2], best[3]
            # Positional fallback: the line in this field's template slot,
            # unless that line clearly belongs to another template field.
            if anchor.slot < len(lines):
                label, value = lines[anchor.slot]
                if label not in known_labels:
                    return "position", anchor.section, anchor.slot + 1, label, value
            return None
        # Section anchor missing entirely: fall back to the global line index.
        if anchor.global_slot < len(flat):
            sec, pos, label, value = flat[anchor.global_slot]
            if label not in known_labels:
                return "global_position", sec, pos, label, value
        return None

    fields: dict[str, ExtractedField] = {}
    for f in spec.fields:
        hit = locate(f.name)
        if hit is None:
            fields[f.name] = ExtractedField(f.name, f.kind, None, None, 0.0, None, None, None, None)
            continue
        method, sec, pos, label, value = hit
        conf = CONFIDENCE[method] + _jitter(f.name, value)
        if not fits_kind(value, f.kind):
            conf *= TYPE_MISMATCH_PENALTY
        fields[f.name] = ExtractedField(
            f.name, f.kind, value, normalize(value, f.kind), round(min(conf, 0.995), 3),
            method, label, sec, pos,
        )
    return Extraction(doc_type, fields, parsed, dict(patch))
