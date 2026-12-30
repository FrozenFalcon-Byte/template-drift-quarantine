"""Product mode: turn uploaded files into documents, and sample documents into a template.

Reading a file: a PDF's embedded text layer is used when it has one (exact).
Scanned PDFs and images go through OCR (local Tesseract) instead. OCR is only
an input step that turns pixels into text; its coordinates are discarded and
never feed the drift checks. Every upload is rewritten into the pipeline's
plain document form, section headers plus `Label: value` lines, which is all
the extractor and the drift checks ever see.
"""

from __future__ import annotations

import base64
import io
import os
import re
import shutil
import subprocess
import tempfile
import threading
from collections import Counter
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import Template
from .corpus import parse
from .doctypes import (
    BUILTIN,
    DOC_TYPES,
    DocType,
    FieldSpec,
    SectionSpec,
    from_dict,
    register,
)
from .values import detect_kind, parse_money

# Bump when reading changes (text layer, OCR layout); stored uploads read by an older one are read again.
READER_VERSION = 3
TEXT_SUFFIXES = (".txt", ".text", ".md")
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".webp", ".bmp")
OCR_DPI = 300
MAX_OCR_PAGES = 10
MAX_BYTES = 5_000_000
# A label is short and starts with a letter: "Invoice No", "Amount Due", "PO #".
_LABEL = re.compile(r"^[A-Za-z][A-Za-z0-9 .#/&()'%+@-]{0,39}$")
_GAP = re.compile(r"\s{2,}|\t")


class UploadError(ValueError):
    pass


@dataclass
class Upload:
    filename: str
    content_b64: str


# ------------------------------------------------------------------ files -> text

@dataclass
class ReadResult:
    text: str
    method: str  # "text" | "pdf-text" | "ocr"


def read_upload(up: Upload) -> ReadResult:
    """Decode one uploaded file to raw text: plain text, a PDF text layer, or OCR."""
    try:
        data = base64.b64decode(up.content_b64, validate=True)
    except ValueError as exc:
        raise UploadError(f"{up.filename}: not valid base64") from exc
    if len(data) > MAX_BYTES:
        raise UploadError(f"{up.filename}: larger than 5 MB")
    name = up.filename.lower()
    if name.endswith(".pdf") or data[:5] == b"%PDF-":
        text = _pdf_text(up.filename, data)
        if len(text.strip()) >= 20:
            return ReadResult(text, "pdf-text")
        return ReadResult(_ocr_images(up.filename, _pdf_pages(up.filename, data)), "ocr")
    if name.endswith(IMAGE_SUFFIXES):
        return ReadResult(_ocr_images(up.filename, [_load_image(up.filename, data)]), "ocr")
    if name.endswith(TEXT_SUFFIXES) or "." not in name:
        return ReadResult(data.decode("utf-8", errors="replace"), "text")
    raise UploadError(f"{up.filename}: unsupported file type; upload a PDF, an image (PNG/JPG/TIFF) or a .txt file")


def _pdf_text(filename: str, data: bytes) -> str:
    from pypdf import PdfReader
    from pypdf.errors import PdfReadError

    try:
        reader = PdfReader(io.BytesIO(data))
        return "\n".join(page.extract_text(extraction_mode="layout") or "" for page in reader.pages)
    except (PdfReadError, ValueError, KeyError) as exc:
        raise UploadError(f"{filename}: could not read this PDF ({exc})") from exc


# pdfium is not thread-safe, and FastAPI runs sync endpoints on a thread pool:
# every pdfium call in the app goes through this lock or the process can abort.
PDFIUM_LOCK = threading.Lock()


def _pdf_pages(filename: str, data: bytes) -> list:
    """Render a scanned PDF's pages to images for OCR."""
    with PDFIUM_LOCK:
        return _pdf_pages_locked(filename, data)


def _pdf_pages_locked(filename: str, data: bytes) -> list:
    import pypdfium2 as pdfium

    try:
        pdf = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        raise UploadError(f"{filename}: could not read this PDF ({exc})") from exc
    if len(pdf) > MAX_OCR_PAGES:
        raise UploadError(f"{filename}: scanned PDFs are limited to {MAX_OCR_PAGES} pages")
    return [pdf[i].render(scale=OCR_DPI / 72).to_pil() for i in range(len(pdf))]


def _load_image(filename: str, data: bytes):
    from PIL import Image, UnidentifiedImageError

    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError) as exc:
        raise UploadError(f"{filename}: could not read this image") from exc
    return img


def tesseract_exe() -> str | None:
    """The Tesseract binary: TDQ_TESSERACT, then PATH, then the Windows installer's default folders."""
    if os.environ.get("TDQ_TESSERACT"):
        return os.environ["TDQ_TESSERACT"]
    exe = shutil.which("tesseract")
    if exe or os.name != "nt":
        return exe
    for base in (os.environ.get("ProgramFiles", r"C:\Program Files"), os.environ.get("ProgramFiles(x86)", ""),
                 os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs")):
        cand = os.path.join(base, "Tesseract-OCR", "tesseract.exe")
        if base and os.path.isfile(cand):
            return cand
    return None


def ocr_available() -> bool:
    return tesseract_exe() is not None


def _ocr_images(filename: str, images: list) -> str:
    """Run local Tesseract on each page image and return the text only.

    preserve_interword_spaces keeps the wide gap between a label and its value,
    so `Label    value` rows survive into the normaliser.
    """
    exe = tesseract_exe()
    if exe is None:
        raise UploadError(f"{filename}: needs OCR, but Tesseract is not installed (see README: Run)")
    pages = []
    with tempfile.TemporaryDirectory() as tmp:
        for i, img in enumerate(images):
            path = f"{tmp}/page{i}.png"
            img.convert("L").save(path)
            try:
                out = subprocess.run([exe, path, "stdout", "--psm", "6", "tsv"],
                                     capture_output=True, text=True, encoding="utf-8", errors="replace",
                                     timeout=120, check=True)
            except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:
                raise UploadError(f"{filename}: OCR failed on page {i + 1}") from exc
            pages.append(_layout_from_tsv(out.stdout))
    text = "\n".join(pages)
    if len(text.strip()) < 10:
        raise UploadError(f"{filename}: OCR found no readable text")
    return text


def _layout_from_tsv(tsv: str) -> str:
    """Rebuild layout-preserving text from Tesseract word boxes.

    Each word is put back at the text column matching its position on the
    page, with one space inside a phrase and two or more between separate
    boxes, so a scan reads the same way as a PDF's text layer and the same
    `normalize` rules apply to both. Positions only shape the text; nothing
    about the page geometry is scored.
    """
    words = []
    for row in tsv.splitlines()[1:]:
        c = row.split("\t")
        if len(c) >= 12 and c[0] == "5" and c[11].strip() and float(c[10] or 0) >= 30:  # drop words OCR is unsure of (QR codes, shading)
            words.append(((c[2], c[3], c[4]), int(c[6]), int(c[7]), int(c[8]), int(c[9]), c[11].strip()))
    if not words:
        return ""
    widths = sorted(w / max(1, len(t)) for _, _, _, w, _, t in words if len(t) >= 3)
    cw = widths[len(widths) // 2] if widths else 10.0  # median character width in pixels
    lines: dict = {}
    top: dict = {}
    for key, x, y, w, h, t in words:
        lines.setdefault(key, []).append((x, w, t))
        top[key] = min(top.get(key, y), y)
    out = []
    for key in sorted(lines, key=top.get):
        text, end_px = "", None
        for x, w, t in sorted(lines[key]):
            if end_px is not None and x - end_px < 1.6 * cw:
                text += " " + t
            else:
                col = round(x / cw)
                text = text + " " * max(2 if text else 0, col - len(text)) + t
            end_px = x + w
        out.append(text)
    return "\n".join(out)


_CUR_MARK = re.compile(r"^(?:Rs\.?|INR|₹)$")


def _is_label(text: str) -> bool:
    # two letters at least: a lone letter is a logo or an initial, not a field name
    return bool(_LABEL.match(text)) and len(text.split()) <= 6 and sum(c.isalpha() for c in text) >= 2


def _has_value(text: str) -> bool:
    return any(c.isdigit() for c in text) or "@" in text


def _split_line(line: str) -> tuple[str, str] | None:
    """`Label: value` or `Label    value` -> (label, value); None for anything else."""
    pairs = _cells_to_pairs(_GAP.split(line.strip()))
    return pairs[0] if len(pairs) == 1 else None


def _cells_to_pairs(cells: list[str], cols: list[int] | None = None,
                    value_cols: set[tuple[int, int]] = frozenset()) -> list[tuple[str, str]]:
    """Pair up the boxes of one printed row.

    Layout-preserving text (PDF text layer or OCR) puts boxes that sit side by
    side on one line, separated by wide gaps: `PO Number:   VOM/PO/2501`, or
    `Sub Total   68,390.00`, or two unrelated columns. A cell is a label when it
    ends in a colon, or when it reads like a label and the next cell holds a
    number, or a word value printed in the same column as the numbers of the
    rows next to it (`Currency   INR` under `Total   250,136.97`, matched by its
    left edge, or by its right edge when the column is right-aligned). `Label: value`
    inside one cell is also a pair. Anything else (names, addresses, a second
    column of prose) is not a pair.
    """
    cols = list(cols) if cols else [None] * len(cells)
    cells = [c.strip() for c in cells]
    # `Rs.   1,743.00`: a currency mark printed (or scanned) apart from its amount belongs to it
    for k in range(len(cells) - 2, -1, -1):
        if _CUR_MARK.match(cells[k]) and parse_money(cells[k + 1]) is not None:
            cells[k:k + 2] = [f"{cells[k]} {cells[k + 1]}"]
            cols[k:k + 2] = [cols[k]]
    out: list[tuple[str, str]] = []
    i = 0
    while i < len(cells):
        c = cells[i]
        nxt = cells[i + 1] if i + 1 < len(cells) else None
        if c.endswith(":") and _is_label(c[:-1].strip()):
            if nxt is not None:
                out.append((c[:-1].strip(), nxt))
                i += 2
                continue
        elif ":" in c and not c.startswith(("http:", "https:")):
            label, value = (x.strip() for x in c.split(":", 1))
            if _is_label(label) and value:
                out.append((label, value))
                i += 1
                continue
        elif (nxt is not None and not nxt.endswith(":") and _is_label(c)
              # `Indian Rupee Ninety Only   IGST18 (18%)   4,590.00`: the next box starts a pair of its own
              and not (_is_label(nxt) and i + 2 < len(cells) and _has_value(cells[i + 2]) and not _has_value(c))
              and (_has_value(nxt) or (cols[i + 1] is not None and any(
                  abs(cols[i + 1] - s) <= 2 or abs(cols[i + 1] + len(nxt) - e) <= 1 for s, e in value_cols)))):
            # `Total   105 No   34,054.80`: when a row ends in an amount, that is the value
            rest = cells[i + 1:]
            if len(rest) > 1 and parse_money(rest[-1]) is not None and not any(_is_label(x) for x in rest):
                out.append((c, rest[-1]))
                i = len(cells)
                continue
            out.append((c, nxt))
            i += 2
            continue
        i += 1
    return out


def _is_heading(line: str) -> bool:
    words = line.split()
    return (0 < len(words) <= 5 and not line.endswith(":") and len(line) <= 40 and not any(c.isdigit() for c in line)
            and sum(c.isalpha() for c in line) >= 3
            and sum(c.isalpha() for c in line) >= len(line.replace(" ", "")) * 0.8)


_SECTION_WORDS = re.compile(
    r"\b(bill|ship|buyer|seller|vendor|supplier|consignee|consignor|customer|client|party|details|summary|"
    r"totals?|payment|bank|order|invoice|items?|terms|delivery|dispatch|tax|charges|remarks|notes)\b", re.I)


def _is_section_title(text: str) -> bool:
    """A heading that names a block: upper case, a bracketed note such as
    `Buyer (Bill to)`, or a common section word. A company or person's name
    printed on its own line (which changes from one document to the next) is not."""
    return _is_heading(text) and (text.isupper() or "(" in text or bool(_SECTION_WORDS.search(text)))


def _is_table_header(cells: list[str]) -> bool:
    """`#  Item & Description  HSN  Qty  Rate  Amount`: four or more short word-only boxes."""
    return len(cells) >= 4 and all(len(c) <= 24 and not any(ch.isdigit() for ch in c) for c in cells)


_JUNK = re.compile(r"[\x00-\x08\x0b-\x1f\ufffd\u25a1]")  # glyphs a PDF font could not map, printed as boxes
_CELL = re.compile(r"\S+(?: \S+)*")  # a run of text with single spaces; two or more spaces end a box
_LEFT = 2  # cells starting at or before this column sit in the page's left column


def _cells(line: str) -> list[tuple[int, str]]:
    """(column, text) of each box printed on a layout-preserving line."""
    line = re.sub(r"\s+:(?=\s|$)", ":", line)  # `IRN      : value` -> `IRN: value`
    return [(m.start(), m.group()) for m in _CELL.finditer(line)]


def _label_cells(cells: list[tuple[int, str]]) -> list[tuple[int, str]]:
    """The boxes of a row that hold only a label (box titles in a grid of boxes)."""
    out = []
    for k, (c, t) in enumerate(cells):
        if k and cells[k - 1][1].endswith(":"):
            continue  # `Terms:   Due on Receipt`: the box after a `Label:` is its value, however wordy
        if c > _LEFT and _is_label(t.rstrip(":").strip()) and not _has_value(t) and ":" not in t.rstrip(":"):
            out.append((c, t))
    return out


def _aligned(col: int, row: list[tuple[int, str]]) -> tuple[int, str] | None:
    return next(((c, t) for c, t in row if abs(c - col) <= 3), None)


def _is_label_row(cells) -> bool:
    return len(_label_cells(cells)) >= 2


def normalize(raw: str) -> str:
    """Rewrite raw text into section headers + `Label: value` lines.

    Text already in that form passes through unchanged. Otherwise each line is
    split into the boxes printed side by side on it (layout-preserving PDF text
    or OCR keeps them apart with wide gaps) and:

    - a label box is paired with the value box after it on the same line, or,
      in a grid of boxes, with the value printed directly below it
      (`Invoice No.` over `SHB/101/24-25`);
    - a short word-only line, or an upper-case / bracketed title in the left
      column, starts a section (a name printed right under a title, such as
      the buyer under "Buyer (Bill to)", is not a section);
    - a table's header row starts an "Items" section; its numbered rows are
      dropped, since line items vary per document, and the totals under it kept;
    - everything else (addresses, notes) is dropped.
    """
    raw = _JUNK.sub(" ", raw.replace("\r", ""))
    lines = [ln.rstrip() for ln in raw.splitlines()]
    if any(ln.strip().startswith("==") and ln.strip().endswith("==") for ln in lines):
        return "\n".join(ln.strip() for ln in lines if ln.strip())

    body = [ln for ln in lines if ln.strip()]
    indent = min((len(ln) - len(ln.lstrip()) for ln in body), default=0)  # the page margin
    rows = [_cells(ln[indent:]) for ln in body]

    def strong_value_cols(row):
        """Columns where this row prints a numeric value right after a label."""
        out = set()
        for (c1, t1), (c2, t2) in zip(row, row[1:]):
            if _is_label(t1.rstrip(":").strip()) and _has_value(t2):
                out.add((c2, c2 + len(t2)))
        return out

    near = [set() for _ in rows]
    for k, row in enumerate(rows):
        for j in (k - 1, k + 1):
            if 0 <= j < len(rows):
                near[j] |= strong_value_cols(row)
    title: str | None = None
    sections: list[tuple[str, list[tuple[str, str]]]] = []
    used: set[tuple[int, int]] = set()  # (row, column) of value boxes already taken by a label above
    last_was_heading = False

    def add(pairs):
        if not sections:
            sections.append(("Details", []))
        have = {lbl for lbl, _ in sections[-1][1]}
        for lbl, val in pairs:
            if lbl in have:  # the same box title twice in one block, e.g. two "Dated" boxes
                k = 2
                while f"{lbl} ({k})" in have:
                    k += 1
                lbl = f"{lbl} ({k})"
            have.add(lbl)
            sections[-1][1].append((lbl, val))

    def heading(name):
        nonlocal title, last_was_heading
        if title is None and not sections:
            title = name
        elif not last_was_heading:
            sections.append((name.title() if name.isupper() else name, []))
        last_was_heading = True

    for i, row in enumerate(rows):
        cells = [(c, t) for c, t in row if (i, c) not in used]
        texts = [t for _, t in cells]
        if not cells:
            continue
        if len(cells) >= 3 and re.fullmatch(r"\d{1,3}[.|]?", texts[0]):
            if not sections or sections[-1][0] != "Items":
                sections.append(("Items", []))  # the table header itself may not have been readable
            last_was_heading = False
            continue  # a numbered table row (line item)
        if _is_table_header(texts):
            if not sections or not sections[-1][0].startswith("Items") or sections[-1][1]:
                sections.append(("Items", []))
            last_was_heading = False
            continue

        stacked = []
        if i == 0 and title is None and all(_is_heading(t) for t in texts):
            title = " ".join(texts)  # the document's own title line, e.g. `Tax Invoice    e-Invoice`
            continue
        if _is_label_row(cells) and i + 1 < len(rows):
            below = [(c, t) for c, t in rows[i + 1] if (i + 1, c) not in used]
            # the row below is itself a row of box titles (with its values one further down): nothing to pair
            further = rows[i + 2] if i + 2 < len(rows) else []
            titles_below = _is_label_row(below) and any(_aligned(c, further) for c, _ in _label_cells(below))
            if not titles_below:
                for c, t in _label_cells(cells):
                    v = _aligned(c, below)
                    if v and ":" not in v[1]:  # a box below, not itself a `Label: value`
                        stacked.append((t.rstrip(":").strip(), v[1]))
                        used.add((i + 1, v[0]))
            box_cols = {c for c, _ in _label_cells(cells)}
            left = [t for c, t in cells if c not in box_cols]
            pairs = _cells_to_pairs(left)
            if pairs:
                add(pairs)
                last_was_heading = False
            elif left and cells[0][0] <= _LEFT and _is_section_title(left[0]):
                heading(left[0])
            if stacked:
                add(stacked)
                last_was_heading = False
            continue

        pairs = _cells_to_pairs(texts, [c for c, _ in cells], near[i])
        if pairs:
            add(pairs)
            last_was_heading = False
        elif len(cells) == len(row) and all(_is_heading(t) for t in texts) and (
                (title is None and not sections) or _is_section_title(texts[0])):  # a row partly taken as values is not a title
            heading(texts[0] if title is not None or sections else " ".join(texts))
        else:
            last_was_heading = False

    merged: list[tuple[str, list[tuple[str, str]]]] = []
    for name, rws in sections:
        if not rws:
            continue
        seen = {n for n, _ in merged}
        if name in seen:  # a heading printed twice: keep the sections apart
            k = 2
            while f"{name} {k}" in seen:
                k += 1
            name = f"{name} {k}"
        merged.append((name, rws))
    if not merged:
        raise UploadError("found no `Label: value` lines in this document")
    out = [title.upper()] if title else []
    for name, rws in merged:
        out.append(f"== {name} ==")
        out.extend(f"{label}: {value}" for label, value in rws)
    return "\n".join(out)


# ------------------------------------------------------------------ samples -> template

def slug(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return s if s and s[0].isalpha() else f"t_{s}"


def infer_template(name: str, title: str, texts: list[str], min_share: float = 0.3) -> DocType:
    """Infer sections and fields from normalised sample documents.

    A field is a (section, label) pair seen in at least `min_share` of the
    samples. Its kind is the most common kind of its values; how often it was
    missing becomes its expected empty rate.
    """
    docs = [parse(t) for t in texts]
    n = len(docs)
    order: list[tuple[str, str]] = []
    present: Counter = Counter()
    kinds: dict[tuple[str, str], Counter] = {}
    for d in docs:
        seen = set()
        for sec, rows in d.sections:
            for label, value in rows:
                key = (sec, label)
                if key not in kinds:
                    order.append(key)
                    kinds[key] = Counter()
                if key not in seen and value:
                    present[key] += 1
                    seen.add(key)
                k = detect_kind(value)
                if k:
                    kinds[key][k] += 1

    keep = [key for key in order if present[key] >= max(1, min_share * n)]
    if not keep:
        raise UploadError("the samples share no labelled fields")
    labels = Counter(label for _, label in keep)
    names: set[str] = set()
    by_section: dict[str, list[FieldSpec]] = {}
    for sec, label in keep:
        fname = slug(label) if labels[label] == 1 else slug(f"{sec} {label}")
        while fname in names:
            fname += "_2"
        names.add(fname)
        kind = kinds[(sec, label)].most_common(1)[0][0] if kinds[(sec, label)] else "text"
        by_section.setdefault(sec, []).append(
            FieldSpec(fname, label, kind, null_rate=round(1 - present[(sec, label)] / n, 3)))
    head = next((d.header[0] for d in docs if d.header), None)
    return DocType(name=name, title=head or title.upper(),
                   sections=tuple(SectionSpec(s, tuple(fs)) for s, fs in by_section.items()))


def new_name(display: str, session: Session) -> str:
    name = slug(display)[:48]
    if name in BUILTIN:
        raise UploadError(f"{display!r} clashes with a built-in test type; pick another name")
    if session.get(Template, name) is not None:
        raise UploadError(f"a template called {display!r} already exists")
    return name


def load_registered(session: Session) -> int:
    """Register every stored template so the pipeline can use it after a restart."""
    rows = session.scalars(select(Template)).all()
    for row in rows:
        register(from_dict(row.spec))
    return len(rows)


def is_product(doc_type: str) -> bool:
    return doc_type in DOC_TYPES and doc_type not in BUILTIN
