"""An independent drift corpus: layout redesigns written by an LLM, not by this repo's drift injector.

The rule-based injector and the detector were written together, so results on
it are upper bounds. Here a model from a different family plays the vendor:
it gets one clean document and redesigns its layout the way a vendor updating
their billing software would, and reports where each template field ended up.
It is never shown the detector, its signals or the fingerprint.

Every generated document is checked mechanically before it is kept: the text
must parse, every reported label must exist, and the value under it must
normalize to the field's true value. Documents that fail are discarded, so
the ground truth never rests on the model's word alone.
"""

from __future__ import annotations

import json
import random
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from .corpus import generate, parse
from .doctypes import DOC_TYPES
from .values import normalize

# Briefs describe business situations, not detector signals. One is drawn per document.
BRIEFS = [
    "The vendor moved to a new billing system. Its default template uses different wording for several labels.",
    "The vendor's finance team asked for a tidier layout: related lines regrouped, sections renamed or merged.",
    "The vendor now bills customers in several countries and switched to an international display style for dates and amounts.",
    "The vendor added new charge lines and reference numbers required by a new regulation.",
    "The vendor redesigned the document. Some old labels were kept but now describe a different figure, "
    "and the figures they used to describe moved under new labels.",
    "A new designer rewrote the template from scratch, keeping only the underlying facts.",
    "Only a small cosmetic change: one or two labels reworded, nothing else.",
    "Redesign it however a real vendor plausibly might.",
]

SYSTEM = """You play a vendor who is changing the layout of a business document they send to customers.

You get the current document and a short brief. Write the new version of the SAME document: the same underlying facts (the same parties, dates, identifiers, amounts), laid out the way the brief describes. Make it realistic for a real business.

Format rules, which must not change:
- Section headers are lines of the form: == Section Name ==
- Every other line is: Label: value
- Every line belongs to a section.

Then report, for each field in the field list, the exact label in your new document whose line holds that field's value, or null if you dropped the field. List the changes you made."""


class FieldLocation(BaseModel):
    field: str
    label: str | None = Field(description="Exact label in the new document holding this field's value, or null")


class Redesign(BaseModel):
    document: str
    field_locations: list[FieldLocation]
    changes: list[str]


@dataclass
class IndependentDoc:
    key: str
    doc_type: str
    brief: str
    text: str
    truth: dict[str, str | None]  # normalized values a correct extraction must produce
    labels: dict[str, str | None]  # which label holds each field in this document
    changes: list[str]
    model: str


def build_prompt(doc_type: str, text: str, brief: str) -> str:
    fields = [{"field": f.name, "current_label": f.label} for f in DOC_TYPES[doc_type].fields]
    return "\n\n".join([
        f"Brief: {brief}",
        "Current document:", text,
        "Field list:", json.dumps(fields, indent=1),
    ])


def check(doc_type: str, r: Redesign, truth: dict[str, str | None]) -> tuple[dict[str, str | None], list[str]]:
    """Verify the model's field locations against the document it wrote. Returns (labels, problems)."""
    problems: list[str] = []
    parsed = parse(r.document)
    if not parsed.sections:
        return {}, ["no sections parsed"]
    lines: dict[str, list[str]] = {}
    for _, sec_lines in parsed.sections:
        for label, value in sec_lines:
            lines.setdefault(label, []).append(value)
    kinds = {f.name: f.kind for f in DOC_TYPES[doc_type].fields}
    given = {loc.field: loc.label for loc in r.field_locations if loc.field in kinds}
    labels: dict[str, str | None] = {}
    for name, kind in kinds.items():
        label = given.get(name)
        if label is None:
            labels[name] = None  # dropped: a correct extraction returns null
            continue
        if label not in lines:
            problems.append(f"{name}: label '{label}' is not in the document")
        elif len(lines[label]) > 1:
            problems.append(f"{name}: label '{label}' appears more than once")
        elif normalize(lines[label][0], kind) != truth[name]:
            problems.append(f"{name}: '{label}: {lines[label][0]}' does not hold {truth[name]}")
        labels[name] = label
    return labels, problems


def generate_corpus(llm: Any, doc_type: str, n: int, out: Path, seed: int = 0) -> list[IndependentDoc]:
    """Ask `llm` (an OpenRouterLLM) for `n` verified redesigns; appends to `out` and resumes."""
    out.parent.mkdir(parents=True, exist_ok=True)
    kept = [IndependentDoc(**json.loads(x)) for x in out.read_text(encoding="utf-8").splitlines()] if out.exists() else []
    have = {d.key for d in kept}
    rejects = out.with_suffix(".rejected.jsonl")
    rng = random.Random(f"independent:{doc_type}:{seed}")
    for i in range(n):
        doc = generate(doc_type, rng)
        brief = BRIEFS[rng.randrange(len(BRIEFS))]
        key = f"{doc_type}:{seed}:{i}"
        if key in have:
            continue
        try:
            r: Redesign = llm.structured(SYSTEM, build_prompt(doc_type, doc.render(), brief), Redesign)
        except Exception as exc:  # noqa: BLE001 - one bad call should not stop the corpus
            with rejects.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"key": key, "error": str(exc)[:300]}) + "\n")
            print(f"{key:26} error  {str(exc)[:100]}", flush=True)
            continue
        labels, problems = check(doc_type, r, doc.truth)
        if problems:
            with rejects.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"key": key, "brief": brief, "problems": problems, "document": r.document}) + "\n")
            print(f"{key:26} reject {problems[0][:90]}", flush=True)
            continue
        item = IndependentDoc(key, doc_type, brief, r.document, doc.truth, labels, r.changes, llm.model)
        kept.append(item)
        with out.open("a", encoding="utf-8") as f:
            f.write(json.dumps(asdict(item)) + "\n")
        print(f"{key:26} kept   {'; '.join(r.changes)[:90]}", flush=True)
    return kept


def load(path: Path) -> list[IndependentDoc]:
    return [IndependentDoc(**json.loads(x)) for x in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []
