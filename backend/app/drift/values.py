"""Value typing, shape patterns and normalisation.

These are text-level signals only: what kind of value a string is, and the
format pattern it follows. No layout or visual features.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from .doctypes import Kind

DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d %b %Y", "%d-%b-%Y", "%d-%b-%y", "%b %d, %Y")
# a currency mark; `0 ` / `O ` / `□ ` is how OCR often reads a ₹ sign its font could not draw
_CUR = r"(?:[A-Z]{3}\s?|[₹$€£]\s?|Rs\.?\s?|[0OoD□]\s)?"
_MONEY = re.compile(rf"^{_CUR}-?\d{{1,3}}(?:,\d{{2,3}})*(?:\.\d{{2}})$|^{_CUR}-?\d+\.\d{{2}}$")
_INT = re.compile(r"^-?\d{1,7}$")
_CODE = re.compile(r"^[A-Z]{3}$")
_ID = re.compile(r"^(?=.*\d)[A-Z0-9][A-Z0-9/-]{2,}$", re.I)


def parse_date(value: str) -> date | None:
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(value.strip(), fmt).date()
        except ValueError:
            continue
    return None


def parse_money(value: str) -> Decimal | None:
    if not _MONEY.match(value.strip()):
        return None
    digits = re.sub(r"[^\d.-]", "", re.sub(rf"^{_CUR}", "", value.strip()))
    try:
        return Decimal(digits)
    except InvalidOperation:
        return None


def detect_kind(value: str | None) -> Kind | None:
    """The most specific kind a raw string fits."""
    if value is None or not value.strip():
        return None
    v = value.strip()
    if parse_date(v):
        return "date"
    if _MONEY.match(v):
        return "money"
    if _INT.match(v):
        return "int"
    if _CODE.match(v):
        return "code"
    if _ID.match(v) and " " not in v:
        return "id"
    return "text"


def fits_kind(value: str, kind: Kind) -> bool:
    detected = detect_kind(value)
    return detected == kind or (kind == "text" and detected is not None)


def shape(value: str | None) -> str | None:
    """A coarse format pattern, e.g. '2026-03-14' -> '9+-9-9', 'INV-2043' -> 'A+-9+'.

    Thousands separators are folded into the digit run so magnitude doesn't
    change the pattern. Free text collapses to a single 'text' shape.
    """
    if value is None:
        return None
    v = re.sub(r"(?<=\d),(?=\d)", "", value.strip())
    kind = detect_kind(value)
    if kind == "text":
        return "text"
    if kind == "money":  # 76.50 and 1,234.50 are one format: the size of an amount is not its shape
        # how the rupee is written (₹, Rs., INR, or not at all; OCR may read ₹ as a box or "0") is
        # one format: only a different currency, such as $ or USD, changes the shape
        v = re.sub(r"^(?:₹|Rs\.?|INR|[0OoD□](?=\s))\s*", "", v)
        v = re.sub(r"\d+", "100", v, count=1)
    out: list[str] = []
    for run in re.finditer(r"[A-Za-z0-9]+|.", v):
        tok = run.group()
        # a long code with letters and digits mixed throughout (GSTIN, e-invoice IRN, UUID part):
        # throughout, so its run-by-run pattern would differ every time
        if len(tok) >= 12 and len(re.findall(r"(?<=\d)[A-Za-z]|(?<=[A-Za-z])\d", tok)) >= 4:
            out.append("x+")
            continue
        for sub in re.finditer(r"\d+|[A-Z]+|[a-z]+", tok):
            out.append(_run_shape(sub.group()))
        if not tok.isalnum():
            out.append(tok)
    return "".join(out)


def _run_shape(tok: str) -> str:
    if tok.isdigit():
        return "9" if len(tok) <= 2 else "9+"
    if tok.isupper():
        return "A" if len(tok) == 1 else "A+"
    return "a" if len(tok) == 1 else "a+"


def id_pattern(value: str | None) -> str | None:
    """An identifier's exact format: letters kept, each digit as 9 ('INV-20431' -> 'INV-99999').

    Identifiers of one field share a prefix and length, so this is much tighter
    than `shape`, and still says nothing about the particular number.
    """
    if value is None:
        return None
    return re.sub(r"\d", "9", value.strip())


def normalize(value: str | None, kind: Kind) -> str | None:
    """Canonical form used to compare an extracted value with ground truth."""
    if value is None:
        return None
    v = value.strip()
    if kind == "date":
        d = parse_date(v)
        return d.isoformat() if d else v
    if kind == "money":
        m = parse_money(v)
        return f"{m:.2f}" if m is not None else v
    if kind == "int":
        return str(int(v)) if _INT.match(v) else v
    return re.sub(r"\s+", " ", v)
