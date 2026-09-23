"""Synthetic documents: clean samples, injected layout drift, and ground truth.

Documents are plain text with section headers and `Label: value` lines, the
kind of output an upstream OCR/structuring step hands to a template extractor.
The extractor and the drift detector only ever see the rendered text; the
`truth` and `drift` attributes exist for measurement.
"""

from __future__ import annotations

import copy
import random
from dataclasses import dataclass, field
from datetime import date, timedelta

from .doctypes import DOC_TYPES, EXTRA_FIELDS, DocType, Kind
from .values import normalize, parse_date, parse_money

ISSUERS = (
    "Acme Supplies Ltd", "Northwind Traders", "Orion Industrial", "Bluepeak Services",
    "Sahyadri Components", "Konkan Logistics", "Deccan Power Distribution", "Vega Office Mart",
)
NAMES = (
    "Orion Traders", "Meera Kulkarni", "Patil & Sons", "Zenith Retail", "Arjun Deshmukh",
    "Lotus Hospitality", "Nilgiri Foods", "Riverside Clinic", "Kavya Iyer", "Summit Builders",
)
TERMS = ("Net 30", "Net 45", "Advance", "Net 15", "50% advance, 50% on delivery")

SECTION_ALIASES = {
    "Invoice Details": ("Document Information", "Invoice Info"),
    "Bill To": ("Customer Details", "Billed Party"),
    "Totals": ("Amount Summary", "Payment Summary"),
    "Order": ("Order Information", "PO Details"),
    "Supplier": ("Vendor Details", "Vendor"),
    "Summary": ("Order Summary", "Value Summary"),
    "Account": ("Consumer Details", "Customer Account"),
    "Bill": ("Billing Details", "Bill Information"),
    "Charges": ("Charges Summary", "Amount Details"),
}

# Scenario name -> whether it is expected to corrupt values silently. This is
# only a label for reporting; measured ground truth decides per document.
SCENARIOS = (
    "relabel_insert", "relabel_swap", "section_redesign", "move_field",
    "reformat", "append_extra", "relabel_only", "label_reuse",
)


@dataclass
class Line:
    label: str
    value: str
    field: str | None = None  # true field name; None for fields the template never had


@dataclass
class Section:
    name: str
    lines: list[Line]


@dataclass
class Document:
    doc_type: str
    issuer: str
    sections: list[Section]
    scenario: str = "clean"
    drift: list[str] = field(default_factory=list)  # human-readable ops applied

    @property
    def spec(self) -> DocType:
        return DOC_TYPES[self.doc_type]

    @property
    def truth(self) -> dict[str, str | None]:
        """Normalised true value per template field (None when absent)."""
        kinds = {f.name: f.kind for f in self.spec.fields}
        out: dict[str, str | None] = dict.fromkeys(kinds)
        for section in self.sections:
            for line in section.lines:
                if line.field:
                    out[line.field] = normalize(line.value, kinds[line.field])
        return out

    def render(self) -> str:
        parts = [self.issuer, self.spec.title]
        for section in self.sections:
            parts.append(f"== {section.name} ==")
            parts.extend(f"{line.label}: {line.value}" for line in section.lines)
        return "\n".join(parts) + "\n"


@dataclass
class ParsedDoc:
    """What the extractor sees: section names and ordered (label, value) pairs."""

    header: list[str]
    sections: list[tuple[str, list[tuple[str, str]]]]

    @property
    def labels(self) -> list[tuple[str, str]]:
        return [(name, label) for name, lines in self.sections for label, _ in lines]


def parse(text: str) -> ParsedDoc:
    header: list[str] = []
    sections: list[tuple[str, list[tuple[str, str]]]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("==") and line.endswith("=="):
            sections.append((line.strip("= ").strip(), []))
        elif sections and ":" in line:
            label, value = line.split(":", 1)
            sections[-1][1].append((label.strip(), value.strip()))
        elif not sections:
            header.append(line)
    return ParsedDoc(header, sections)


# ---------------------------------------------------------------- generation

def _money(x: float) -> str:
    return f"{x:,.2f}"


def _date(d: date) -> str:
    return d.isoformat()


def _values(spec: DocType, rng: random.Random) -> dict[str, str]:
    issued = date(2025, 1, 1) + timedelta(days=rng.randrange(600))
    later = issued + timedelta(days=rng.choice((15, 30, 45)))
    num = lambda p: f"{p}-{rng.randrange(10000, 99999)}"  # noqa: E731
    if spec.name == "invoice":
        sub = rng.uniform(800, 250000)
        tax = sub * 0.18
        return {
            "invoice_number": num("INV"), "invoice_date": _date(issued), "due_date": _date(later),
            "po_number": num("PO"), "customer_name": rng.choice(NAMES), "customer_id": f"C-{rng.randrange(1000, 9999)}",
            "subtotal": _money(sub), "tax": _money(tax), "total_amount": _money(sub + tax), "currency": spec.currency,
        }
    if spec.name == "purchase_order":
        net = rng.uniform(5000, 900000)
        gst = net * 0.18
        return {
            "po_number": num("PO"), "order_date": _date(issued), "delivery_date": _date(later),
            "supplier_name": rng.choice(ISSUERS), "supplier_id": f"V-{rng.randrange(100, 999)}",
            "payment_terms": rng.choice(TERMS), "quantity_total": str(rng.randrange(1, 4000)),
            "net_amount": _money(net), "gst": _money(gst), "grand_total": _money(net + gst),
        }
    units = rng.randrange(40, 2400)
    energy = units * rng.uniform(5.5, 9.5)
    fixed = rng.choice((120.0, 150.0, 240.0, 310.0))
    return {
        "account_number": f"ACC-{rng.randrange(10**7, 10**8)}", "customer_name": rng.choice(NAMES),
        "meter_id": f"MTR-{rng.randrange(100000, 999999)}", "bill_date": _date(issued), "due_date": _date(later),
        "units_consumed": str(units), "energy_charges": _money(energy), "fixed_charges": _money(fixed),
        "amount_payable": _money(energy + fixed),
    }


def generate(doc_type: str, rng: random.Random) -> Document:
    """A clean document that follows its template exactly."""
    spec = DOC_TYPES[doc_type]
    values = _values(spec, rng)
    sections = []
    for sec in spec.sections:
        lines = [
            Line(f.label, values[f.name], f.name)
            for f in sec.fields
            if not (f.null_rate and rng.random() < f.null_rate)
        ]
        sections.append(Section(sec.name, lines))
    issuer = rng.choice(ISSUERS) if doc_type != "utility_bill" else "Deccan Power Distribution"
    return Document(doc_type, issuer, sections)


def _extra_value(kind: Kind, rng: random.Random) -> str:
    return {
        "money": lambda: _money(rng.uniform(10, 5000)),
        "id": lambda: f"REF-{rng.randrange(1000, 9999)}",
        "date": lambda: _date(date(2025, 1, 1) + timedelta(days=rng.randrange(600))),
        "code": lambda: rng.choice(("MUM", "PUN", "BLR", "DEL")),
        "int": lambda: str(rng.randrange(1, 60)),
        "text": lambda: "See attached",
    }[kind]()


# ---------------------------------------------------------------- drift

class _Drifter:
    def __init__(self, doc: Document, rng: random.Random) -> None:
        self.doc, self.rng = doc, rng
        self.aliases = {f.name: f.aliases for f in doc.spec.fields}
        self.kinds = {f.name: f.kind for f in doc.spec.fields}

    def _field_lines(self, min_lines: int = 1) -> list[tuple[Section, int]]:
        return [
            (s, i) for s in self.doc.sections if len(s.lines) >= min_lines
            for i, line in enumerate(s.lines) if line.field
        ]

    def rename(self, line: Line) -> None:
        new = self.rng.choice(self.aliases[line.field])
        self.doc.drift.append(f"renamed '{line.label}' -> '{new}'")
        line.label = new

    def insert_extra(self, section: Section, index: int) -> None:
        taken = {line.label for line in section.lines}
        label, kind = self.rng.choice([e for e in EXTRA_FIELDS if e[0] not in taken])
        section.lines.insert(index, Line(label, _extra_value(kind, self.rng)))
        self.doc.drift.append(f"inserted '{label}' in {section.name} at position {index + 1}")

    def relabel_insert(self) -> None:
        section, i = self.rng.choice(self._field_lines(min_lines=2))
        self.rename(section.lines[i])
        self.insert_extra(section, i)

    def relabel_swap(self) -> None:
        section = self.rng.choice([s for s in self.doc.sections if sum(bool(x.field) for x in s.lines) >= 2])
        i, j = sorted(self.rng.sample([k for k, x in enumerate(section.lines) if x.field], 2))
        self.rename(section.lines[i])
        self.rename(section.lines[j])
        section.lines[i], section.lines[j] = section.lines[j], section.lines[i]
        self.doc.drift.append(f"swapped positions {i + 1} and {j + 1} in {section.name}")

    def label_reuse(self) -> None:
        """The field moves to a new label and its old label now carries a
        different value of the same kind (e.g. 'Total' becomes the pre-tax
        figure and the grand total moves to 'Amount Due'). A label-anchored
        extractor reads the old label at full confidence and is wrong."""
        section, i = self.rng.choice([(s, i) for s, i in self._field_lines()
                                      if self.kinds[s.lines[i].field] in ("money", "date", "id", "int")])
        line = section.lines[i]
        old, kind = line.label, self.kinds[line.field]
        value = line.value
        while normalize(value, kind) == normalize(line.value, kind):
            value = _extra_value(kind, self.rng)
        self.rename(line)
        section.lines.insert(i, Line(old, value))
        self.doc.drift.append(f"'{old}' reused at position {i + 1} of {section.name} for a different {kind} value")

    def section_redesign(self) -> None:
        section = self.rng.choice(self.doc.sections)
        new = self.rng.choice(SECTION_ALIASES[section.name])
        self.doc.drift.append(f"renamed section '{section.name}' -> '{new}'")
        section.name = new
        self.rename(self.rng.choice([x for x in section.lines if x.field]))
        self.insert_extra(section, 0)

    def move_field(self) -> None:
        section, i = self.rng.choice(self._field_lines(min_lines=2))
        line = section.lines.pop(i)
        target = self.rng.choice([s for s in self.doc.sections if s is not section])
        self.rename(line)
        target.lines.insert(0, line)
        self.doc.drift.append(f"moved '{line.label}' from {section.name} to top of {target.name}")

    def reformat(self) -> None:
        for s in self.doc.sections:
            for line in s.lines:
                kind = self.kinds.get(line.field)
                if kind == "date" and (d := parse_date(line.value)):
                    line.value = d.strftime("%d %b %Y")
                elif kind == "money" and (m := parse_money(line.value)) is not None:
                    line.value = f"₹{m:,.2f}"
        self.doc.drift.append("dates now 'DD Mon YYYY', amounts now prefixed with ₹")

    def append_extra(self) -> None:
        section = self.rng.choice(self.doc.sections)
        self.insert_extra(section, len(section.lines))

    def relabel_only(self) -> None:
        section, i = self.rng.choice(self._field_lines())
        self.rename(section.lines[i])


def inject_drift(doc: Document, scenario: str, rng: random.Random) -> Document:
    """Return a drifted copy of `doc` using the named scenario."""
    if scenario not in SCENARIOS:
        raise ValueError(f"unknown scenario {scenario!r}")
    drifted = copy.deepcopy(doc)
    drifted.scenario = scenario
    getattr(_Drifter(drifted, rng), scenario)()
    return drifted


def make_corpus(doc_type: str, n: int, seed: int = 0) -> list[Document]:
    rng = random.Random(f"{doc_type}:{seed}")
    return [generate(doc_type, rng) for _ in range(n)]


def make_drifted(doc_type: str, n: int, seed: int = 0, scenarios: tuple[str, ...] = SCENARIOS) -> list[Document]:
    rng = random.Random(f"{doc_type}:drift:{seed}")
    return [inject_drift(generate(doc_type, rng), scenarios[i % len(scenarios)], rng) for i in range(n)]
