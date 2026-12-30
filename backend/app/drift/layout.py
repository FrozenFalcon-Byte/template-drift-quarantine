"""Where each piece of text sits on a page, so the console can draw annotations.

Display only: the boxes are used to put highlights on the preview image the
reviewer looks at. They never feed the drift score, the gate or the remap,
which work from the text and field schema alone.

Returns runs of text (a label, a value, a heading) with their box as fractions
of the page, origin top-left: {"text", "x0", "y0", "x1", "y1"}.
"""

from __future__ import annotations

import io
import subprocess
import tempfile
from typing import Any

from .templates import PDFIUM_LOCK, tesseract_exe

_OCR_DPI = 200


def boxes(content_type: str, data: bytes, page: int = 0) -> list[dict[str, Any]]:
    if content_type == "application/pdf":
        with PDFIUM_LOCK:
            out, img = _pdf_boxes(data, page)
        return out if out or img is None else _ocr_boxes(img)  # scanned PDF: no text layer
    if content_type.startswith("image/"):
        from PIL import Image

        img = Image.open(io.BytesIO(data))
        try:
            img.seek(page)
        except EOFError:
            return []
        return _ocr_boxes(img)
    return []


def _pdf_boxes(data: bytes, page: int):
    """Text runs from the PDF's text layer; with none, the rendered page for OCR instead."""
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(data)
    if not 0 <= page < len(pdf):
        return [], None
    p = pdf[page]
    w, h = p.get_size()
    tp = p.get_textpage()
    out = []
    for i in range(tp.count_rects()):
        left, bottom, right, top = tp.get_rect(i)
        text = tp.get_text_bounded(left, bottom, right, top).strip()
        if text:
            out.append({"text": text, "x0": left / w, "y0": 1 - top / h, "x1": right / w, "y1": 1 - bottom / h})
    return out, (None if out else p.render(scale=_OCR_DPI / 72).to_pil())


def _ocr_boxes(img) -> list[dict[str, Any]]:
    """Tesseract word boxes, joined into runs; a wide gap starts a new run (label | value)."""
    exe = tesseract_exe()
    if exe is None:
        return []
    W, H = img.size
    with tempfile.TemporaryDirectory() as tmp:
        path = f"{tmp}/p.png"
        img.convert("L").save(path)
        try:
            tsv = subprocess.run([exe, path, "stdout", "--psm", "6", "tsv"], capture_output=True,
                                 text=True, encoding="utf-8", errors="replace", timeout=120, check=True).stdout
        except (subprocess.CalledProcessError, subprocess.TimeoutExpired):
            return []
    runs: list[dict[str, Any]] = []
    last_key = None
    for row in tsv.splitlines()[1:]:
        c = row.split("\t")
        if len(c) < 12 or c[0] != "5" or not c[11].strip():
            continue
        key = (c[2], c[3], c[4])
        x, y, w, h = (int(v) for v in c[6:10])
        cur = runs[-1] if runs else None
        if cur and key == last_key and x - cur["_r"] <= 1.2 * max(h, cur["_h"]):
            cur["text"] += " " + c[11]
            cur.update(_r=x + w, _b=max(cur["_b"], y + h), _t=min(cur["_t"], y), _h=max(cur["_h"], h))
        else:
            runs.append({"text": c[11], "_l": x, "_t": y, "_r": x + w, "_b": y + h, "_h": h})
        last_key = key
    return [{"text": r["text"], "x0": r["_l"] / W, "y0": r["_t"] / H, "x1": r["_r"] / W, "y1": r["_b"] / H}
            for r in runs]
