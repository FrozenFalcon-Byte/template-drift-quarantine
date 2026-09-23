"""A second base extractor, in the style of regex template engines (invoice2data and similar).

Each template field is one regular expression: its label at the start of a
line, then a value in that field's expected format. The first match anywhere
in the document wins. There is no fuzzy or positional fallback, and the
engine reports no graded confidence: a match is 1.0 and a miss is an empty
field, which is how these engines behave in production.

It exists to show that the drift check does not depend on the first
extractor's lookup rules or confidence scale; it consumes this extractor's
output unchanged.
"""

from __future__ import annotations

import re

from .corpus import parse
from .doctypes import DOC_TYPES, Kind
from .extract import ExtractedField, Extraction
from .values import normalize

VALUE_RE: dict[Kind, str] = {
    "date": r"\d{4}-\d{2}-\d{2}|\d{2}/\d{2}/\d{4}",  # the formats the template was written for
    "money": r"[₹$]?\d{1,3}(?:,\d{3})*\.\d{2}|[₹$]?\d+\.\d{2}",
    "id": r"[A-Z]{1,5}-\d{2,10}",
    "int": r"\d+",
    "code": r"[A-Z]{3}",
    "text": r".+",
}


def extract_regex(text: str, doc_type: str, patch: dict[str, str | None] | None = None) -> Extraction:
    patch = patch or {}
    parsed = parse(text)
    positions: dict[tuple[str, str], tuple[str, int]] = {}
    for sec, lines in parsed.sections:
        for pos, (label, _) in enumerate(lines, 1):
            positions.setdefault((label, sec), (sec, pos))
    lines_with_section = [(sec, label, value) for sec, lines in parsed.sections for label, value in lines]

    fields: dict[str, ExtractedField] = {}
    for f in DOC_TYPES[doc_type].fields:
        label = patch.get(f.name, f.label) if f.name in patch else f.label
        hit = None
        if label is not None:
            pattern = re.compile(rf"^{re.escape(label)}:\s*({VALUE_RE[f.kind]})\s*$")
            for sec, line_label, value in lines_with_section:
                if line_label == label and (m := pattern.match(f"{line_label}: {value}")):
                    hit = (sec, line_label, m.group(1))
                    break
        if hit is None:
            fields[f.name] = ExtractedField(f.name, f.kind, None, None, 0.0, None, None, None, None)
            continue
        sec, line_label, value = hit
        _, pos = positions[(line_label, sec)]
        fields[f.name] = ExtractedField(f.name, f.kind, value, normalize(value, f.kind), 1.0,
                                        "patched" if f.name in patch else "regex", line_label, sec, pos)
    return Extraction(doc_type, fields, parsed, dict(patch))
