#!/usr/bin/env python3
"""Write realistic sample files for trying product mode by hand.

    scripts/make_samples.py            # -> data/samples/ (git-ignored)

Four suppliers, four real-world layouts:

  1. Tax invoices in the Tally e-invoice style common in India: boxed header
     grid with labels above values, consignee and buyer blocks, an item table,
     CGST/SGST lines and an HSN tax summary.
  2. Purchase orders in a corporate style: `Label: value` header fields,
     vendor / ship-to blocks, an item table and a right-aligned totals block.
  3. IT service invoices as online billing apps print them: inter-state, so
     one IGST line; SAC codes, place of supply, payment made and balance due.
  4. Supermarket counter receipts on an 80 mm thermal roll: monospaced,
     tax-inclusive prices, CGST/SGST at 2.5%, round off and a GST summary.

For each: `normal/` to learn a template from (PDFs with a text layer, scanned
PDFs and phone-style PNG scans, so both the text and OCR paths are used) and
`to-check/` with one unchanged document plus drifted ones named after what
changed. `ANSWERS.txt` says what each file should do.

Needs reportlab (sample generation only): pip install reportlab
"""

from __future__ import annotations

import io
import os
import random
import shutil
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path

from PIL import Image, ImageFilter
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "samples"
W, H = A4
# Arial (regular, bold) on macOS, Windows and Linux (msttcorefonts)
FONTS = [
    (Path("/System/Library/Fonts/Supplemental/Arial.ttf"), Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf")),
    (Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "arial.ttf",
     Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts" / "arialbd.ttf"),
    (Path("/usr/share/fonts/truetype/msttcorefonts/Arial.ttf"),
     Path("/usr/share/fonts/truetype/msttcorefonts/Arial_Bold.ttf")),
]


def _fonts() -> tuple[str, str]:
    for reg, bold in FONTS:
        if reg.is_file() and bold.is_file():
            try:
                pdfmetrics.registerFont(TTFont("Arial", str(reg)))
                pdfmetrics.registerFont(TTFont("Arial-Bold", str(bold)))
                return "Arial", "Arial-Bold"
            except Exception:  # noqa: BLE001 - try the next location
                pass
    return "Helvetica", "Helvetica-Bold"  # built in; similar metrics


REG, BOLD = _fonts()
RUPEE = "Rs. "  # no installed font has a ₹ glyph (Arial Unicode predates it); it would print as a box

ONES = "Zero One Two Three Four Five Six Seven Eight Nine Ten Eleven Twelve Thirteen Fourteen Fifteen " \
       "Sixteen Seventeen Eighteen Nineteen".split()
TENS = "_ _ Twenty Thirty Forty Fifty Sixty Seventy Eighty Ninety".split()


def words(n: int) -> str:
    """Indian numbering in words: 412345 -> Four Lakh Twelve Thousand Three Hundred Forty Five."""
    def two(x):
        return ONES[x] if x < 20 else TENS[x // 10] + (f" {ONES[x % 10]}" if x % 10 else "")

    def three(x):
        return (f"{ONES[x // 100]} Hundred" + (f" {two(x % 100)}" if x % 100 else "")) if x >= 100 else two(x)

    parts = []
    for unit, size in (("Crore", 10**7), ("Lakh", 10**5), ("Thousand", 10**3)):
        if n >= size:
            parts.append(f"{three(n // size)} {unit}")
            n %= size
    if n:
        parts.append(three(n))
    return " ".join(parts) or "Zero"


def inr(x: float) -> str:
    """Indian digit grouping: 412345.5 -> 4,12,345.50"""
    whole, frac = f"{x:.2f}".split(".")
    head, tail = whole[:-3], whole[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    return ",".join(([head] if head else []) + groups + [tail]) + "." + frac


# ------------------------------------------------------------------ data

BUYERS = [
    ("Kiran Enterprises", "12th Cross, Indiranagar", "29AAFFC8126N1ZZ"),
    ("Patil & Sons Traders", "45 MG Road, Shivajinagar", "29AABFP4321K1Z7"),
    ("Zenith Retail LLP", "8th Main, Jayanagar", "29AAKFZ9087M1Z2"),
    ("Lotus Hospitality", "Plot 17, Whitefield", "29AACCL5521Q1ZB"),
    ("Nilgiri Foods Pvt Ltd", "3rd Block, Koramangala", "29AADCN7734H1ZK"),
    ("Riverside Clinic", "22 Residency Road", "29AAGFR1180C1Z4"),
]
GOODS = [("12MM TMT Bar", "7214", 500.0), ("16MM TMT Bar", "7214", 820.0), ("Binding Wire 20G", "7214", 95.0),
         ("8MM TMT Bar", "7214", 310.0), ("Ring Steel 6MM", "7214", 42.0)]
ITEMS_PO = [("A4 Copier Paper 75 GSM (Box of 5)", "4802", 1450.0), ("Ballpoint Pens Blue (Pack of 50)", "9608", 380.0),
            ("Lever Arch Files", "4820", 85.0), ("Whiteboard Markers (Set of 4)", "9608", 160.0),
            ("Stapler Heavy Duty", "8472", 540.0), ("Toner Cartridge 88A", "8443", 2890.0)]
VENDORS = [("Deccan Stationers", "14 Avenue Road, Bengaluru 560002", "29AAEFD3310L1ZQ"),
           ("Sahyadri Office Supplies", "Plot 6, Peenya Industrial Area, Bengaluru 560058", "29AAHFS8812D1Z9"),
           ("Bluepeak Distributors", "71 Infantry Road, Bengaluru 560001", "29AAJFB2290P1ZC")]
TRANSPORT = ["By Road", "VRL Logistics", "Self Pickup", "Safexpress"]


@dataclass
class Doc:
    no: str
    when: date
    party: tuple
    lines: list[tuple[str, str, float, float]]  # description, hsn, qty, rate
    extra: dict = field(default_factory=dict)

    @property
    def taxable(self) -> float:
        return round(sum(q * r for _, _, q, r in self.lines), 2)

    @property
    def half_tax(self) -> float:
        return round(self.taxable * 0.09, 2)

    @property
    def total(self) -> float:
        return round(self.taxable + 2 * self.half_tax, 2)


def fmt_date(d: date, style: str = "tally") -> str:
    return {"tally": d.strftime("%d-%b-%y"), "long": d.strftime("%d-%b-%Y"), "slash": d.strftime("%d/%m/%Y")}[style]


# ------------------------------------------------------------------ drawing helpers

class Page:
    def __init__(self) -> None:
        self.buf = io.BytesIO()
        self.c = Canvas(self.buf, pagesize=A4)
        self.c.setLineWidth(0.6)

    def text(self, x, y, s, size=9, bold=False, right=False, center=False, font=None):
        self.c.setFont(font or (BOLD if bold else REG), size)
        (self.c.drawRightString if right else self.c.drawCentredString if center else self.c.drawString)(x, H - y, s)

    def rect(self, x, y, w, h):
        self.c.rect(x, H - y - h, w, h)

    def hline(self, x1, x2, y):
        self.c.line(x1, H - y, x2, H - y)

    def vline(self, x, y1, y2):
        self.c.line(x, H - y1, x, H - y2)

    def qr(self, x, y, size, seed):
        try:
            import qrcode
        except ImportError:
            return
        img = qrcode.make(f"IRN:{seed:064x}"[:120]).get_image().convert("RGB")
        from reportlab.lib.utils import ImageReader
        self.c.drawImage(ImageReader(img), x, H - y - size, size, size)

    def pdf(self) -> bytes:
        self.c.showPage()
        self.c.save()
        return self.buf.getvalue()


# ------------------------------------------------------------------ 1. Tally-style tax invoice

def tally_invoice(d: Doc, v: str) -> bytes:
    """v: '' (normal), 'renamed', 'total_reused', 'moved', 'date_format'."""
    p = Page()
    ds = "slash" if v == "date_format" else "tally"
    L = {"no": "Invoice No.", "dated": "Dated", "buyer": "Buyer (Bill to)"}
    if v == "renamed":
        L = {"no": "Bill No.", "dated": "Bill Date", "buyer": "Billed To"}
    p.text(W / 2 - 40, 50, "Tax Invoice", 13, bold=True, center=True)
    p.text(W - 95, 48, "e-Invoice", 9, bold=True, center=True)
    p.qr(W - 145, 58, 100, d.extra["irn"])
    irn = f"{d.extra['irn']:064x}"
    y = 112
    rows = [("IRN", irn[:40] + "-"), ("", irn[40:]), ("Ack No.", d.extra["ack"]), ("Ack Date", fmt_date(d.when, ds))]
    if v == "moved":  # redesigned header: invoice number and date move up beside the IRN
        rows = [("IRN", irn[:40] + "-"), ("", irn[40:]), (L["no"], d.no), (L["dated"], fmt_date(d.when, ds)),
                ("Ack No.", d.extra["ack"])]
    for label, val in rows:
        if label:
            p.text(45, y, label, 9)
            p.text(97, y, ":", 9)
        p.text(105, y, val, 9, bold=True)
        y += 13

    top = 178
    p.rect(42, top, W - 84, 255)
    mid = 300
    p.vline(mid, top, top + 255)
    # seller block
    p.text(46, top + 12, "Surabhi Hardwares, Bangalore", 10, bold=True)
    for i, s in enumerate(["HSR Layout", "Bangalore", "GSTIN/UIN: 29AACCT3705E000", "State Name :  Karnataka, Code : 29"]):
        p.text(46, top + 25 + i * 12, s, 9)
    p.hline(42, mid, top + 76)
    buyer, addr, gstin = d.party
    ship = d.extra["ship"]
    blocks = [("Consignee (Ship to)", ship), (L["buyer"], d.party)]
    for i, (title, party) in enumerate(blocks):
        by = top + 86 + i * 72
        p.text(46, by, title, 8.5)
        p.text(46, by + 13, party[0], 10, bold=True)
        p.text(46, by + 26, party[1], 9)
        p.text(46, by + 38, "GSTIN/UIN", 9)
        p.text(128, by + 38, ":  " + party[2], 9)
        p.text(46, by + 50, "State Name", 9)
        p.text(128, by + 50, ":  Karnataka, Code : 29", 9)
        if i == 0:
            p.hline(42, mid, by + 58)
    # right grid of boxes
    boxes = [(L["no"], d.no, L["dated"], fmt_date(d.when, ds)),
             ("Delivery Note", d.extra.get("dn", ""), "Mode/Terms of Payment", d.extra["terms"]),
             ("Reference No. & Date.", "", "Other References", ""),
             ("Buyer's Order No.", d.extra.get("order", ""), "Dated", d.extra.get("order_date", "")),
             ("Dispatch Doc No.", d.extra.get("disp", ""), "Delivery Note Date", ""),
             ("Dispatched through", d.extra["via"], "Destination", d.extra["dest"])]
    if v == "moved":
        boxes[0] = ("Delivery Note", d.extra.get("dn", ""), "Mode/Terms of Payment", d.extra["terms"])
        boxes[1] = ("Reference No. & Date.", "", "Other References", "")
    cx = (mid + W - 42) / 2
    for i, (l1, v1, l2, v2) in enumerate(boxes):
        by = top + i * 31
        p.text(mid + 4, by + 10, l1, 8.5)
        p.text(cx + 4, by + 10, l2, 8.5)
        if v1:
            p.text(mid + 4, by + 22, v1, 9.5, bold=i == 0)
        if v2:
            p.text(cx + 4, by + 22, v2, 9.5, bold=i == 0)
        p.hline(mid, W - 42, by + 28)
    p.vline(cx, top, top + 6 * 31 - 3)
    p.text(mid + 4, top + 6 * 31 + 10, "Terms of Delivery", 8.5)

    # item table
    ty = top + 255
    cols = [42, 60, 250, 300, 345, 395, 425, 460, W - 42]
    heads = ["Sl", "Description of Goods", "HSN/SAC", "Quantity", "Rate", "per", "Disc. %", "Amount"]
    p.rect(42, ty, W - 84, 230)
    for x in cols[1:-1]:
        p.vline(x, ty, ty + 210)
    for i, h in enumerate(heads):
        p.text((cols[i] + cols[i + 1]) / 2, ty + 11, h, 8.5, center=True)
    p.text(51, ty + 21, "No.", 7, center=True)
    p.hline(42, W - 42, ty + 26)
    y = ty + 40
    for i, (desc, hsn, q, r) in enumerate(d.lines, 1):
        p.text(51, y, str(i), 9, center=True)
        p.text(64, y, desc, 9.5, bold=True)
        p.text(254, y, hsn, 9)
        p.text(340, y, f"{q:g} No", 9.5, bold=True, right=True)
        p.text(390, y, inr(r), 9, right=True)
        p.text(410, y, "No", 9, center=True)
        p.text(W - 46, y, inr(q * r), 9.5, bold=True, right=True)
        y += 16
    y += 10
    if v == "total_reused":
        # the redesigned table prints a "Total" row for the taxable value, then tax, then a Grand Total
        p.hline(460, W - 42, y - 10)
        p.text(246, y, "Total", 9, right=True)
        p.text(W - 46, y, inr(d.taxable), 9.5, bold=True, right=True)
        y += 16
    p.text(246, y, "CGST", 9.5, bold=True, right=True)
    p.text(W - 46, y, inr(d.half_tax), 9.5, bold=True, right=True)
    p.text(246, y + 13, "SGST", 9.5, bold=True, right=True)
    p.text(W - 46, y + 13, inr(d.half_tax), 9.5, bold=True, right=True)
    p.hline(42, W - 42, ty + 210)
    qty = sum(q for _, _, q, _ in d.lines)
    p.text(246, ty + 223, "Grand Total" if v == "total_reused" else "Total", 9.5, right=True)
    p.text(340, ty + 223, f"{qty:g} No", 9.5, bold=True, right=True)
    p.text(W - 46, ty + 223, RUPEE + inr(d.total), 11, bold=True, right=True)

    y = ty + 240
    p.text(46, y, "Amount Chargeable (in words)", 8.5)
    p.text(W - 46, y, "E. & O.E", 8.5, right=True)
    p.text(46, y + 14, f"Indian Rupee {words(int(round(d.total)))} Only", 10, bold=True)
    # HSN tax summary
    sy = y + 24
    p.rect(42, sy, W - 84, 50)
    for x in (300, 360, 400, 460, 500):
        p.vline(x, sy, sy + 50)
    for x, s in ((170, "HSN/SAC"), (330, "Taxable"), (380, "Central Tax"), (480, "State Tax"), (W - 70, "Total")):
        p.text(x, sy + 10, s, 8.5, center=True)
    for x, s in ((330, "Value"), (380, "Rate"), (430, "Amount"), (480, "Rate"), (520, "Amount"), (W - 70, "Tax Amount")):
        p.text(x, sy + 21, s, 8.5, center=True)
    p.hline(42, W - 42, sy + 25)
    hsn = d.lines[0][1]
    for yy, first, bold in ((sy + 36, hsn, False), (sy + 47, "Total", True)):
        p.text(46 if not bold else 296, yy, first, 9, bold=bold, right=bold)
        p.text(356, yy, inr(d.taxable), 9, right=True, bold=bold)
        if not bold:
            p.text(380, yy, "9%", 9, center=True)
            p.text(480, yy, "9%", 9, center=True)
        p.text(456, yy, inr(d.half_tax), 9, right=True, bold=bold)
        p.text(496, yy, inr(d.half_tax), 9, right=True, bold=bold)
        p.text(W - 46, yy, inr(2 * d.half_tax), 9, right=True, bold=bold)
    p.text(46, sy + 66, "Tax Amount (in words)  :", 8.5)
    p.text(150, sy + 66, f"Indian Rupee {words(int(round(2 * d.half_tax)))} Only", 10, bold=True)
    p.text(46, sy + 82, "Declaration", 8.5)
    p.text(46, sy + 94, "We declare that this invoice shows the actual price of the", 8.5)
    p.text(46, sy + 104, "goods described and that all particulars are true and correct.", 8.5)
    p.text(W - 46, sy + 82, "for Surabhi Hardwares, Bangalore", 9, bold=True, right=True)
    p.text(W - 46, sy + 118, "Authorised Signatory", 8.5, right=True)
    p.text(W / 2, sy + 140, "This is a Computer Generated Invoice", 9, center=True)
    return p.pdf()


def tally_doc(rng: random.Random, n: int) -> Doc:
    when = date(2024, 4, 1) + timedelta(days=rng.randrange(240))
    party = rng.choice(BUYERS)
    lines = [(g[0], g[1], float(rng.randint(2, 40)), g[2]) for g in rng.sample(GOODS, rng.randint(1, 3))]
    extra = {"irn": rng.getrandbits(256), "ack": str(rng.randrange(10**14, 10**15)),
             "ship": party if rng.random() < 0.6 else rng.choice(BUYERS),
             "terms": rng.choice(["Cash", "Credit 15 Days", "Credit 30 Days"]),
             "via": rng.choice(TRANSPORT), "dest": rng.choice(["Bangalore", "Mysore", "Tumkur", "Hosur"])}
    if rng.random() < 0.5:
        extra["order"] = f"PO/{rng.randrange(1000, 9999)}"
        extra["order_date"] = fmt_date(when - timedelta(days=rng.randrange(2, 20)))
    if rng.random() < 0.4:
        extra["dn"] = f"DN-{rng.randrange(100, 999)}"
    return Doc(f"SHB/{n}/24-25", when, party, lines, extra)


# ------------------------------------------------------------------ 2. corporate purchase order

def purchase_order(d: Doc, v: str) -> bytes:
    """v: '' (normal), 'renamed', 'total_reused', 'moved', 'date_format'."""
    p = Page()
    ds = "slash" if v == "date_format" else "long"
    no_label, date_label = ("Order Ref", "Order Date") if v == "renamed" else ("PO Number", "PO Date")
    p.c.setFillGray(0.15)
    p.c.rect(0, H - 8, W, 8, fill=1, stroke=0)
    p.c.setFillGray(0)
    p.text(42, 52, "Vega Office Mart Pvt. Ltd.", 15, bold=True)
    p.text(42, 66, "No. 9, 2nd Floor, Brigade Road, Bengaluru 560025", 9)
    p.text(42, 78, "GSTIN: 29AAGCV4417R1ZD   |   purchase@vegaoffice.in", 9)
    p.text(W - 42, 56, "PURCHASE ORDER", 18, bold=True, right=True)

    head = [(no_label, d.no), (date_label, fmt_date(d.when, ds)),
            ("Delivery Date", fmt_date(d.extra["deliver"], ds)), ("Payment Terms", d.extra["terms"])]
    moved_delivery = v == "moved"
    if moved_delivery:  # redesign: delivery date leaves the header and joins the ship-to block
        head = [h for h in head if h[0] != "Delivery Date"]
    y = 100
    for label, val in head:
        p.text(360, y, f"{label}:", 9.5, bold=True)
        p.text(450, y, val, 9.5)
        y += 14

    by = 170
    for x, title, lines in ((42, "VENDOR", [d.party[0], d.party[1], f"GSTIN: {d.party[2]}"]),
                            (310, "SHIP TO", ["Vega Office Mart - Central Store", "Unit 4, Whitefield Main Road",
                                              "Bengaluru 560066"])):
        p.c.setFillGray(0.92)
        p.c.rect(x, H - by - 16, 243, 16, fill=1, stroke=0)
        p.c.setFillGray(0)
        p.text(x + 6, by - 4, title, 9, bold=True)
        for i, s in enumerate(lines):
            p.text(x + 6, by + 14 + i * 12, s, 9.5, bold=i == 0)
    if moved_delivery:
        p.text(316, by + 52, "Delivery Date:", 9.5, bold=True)
        p.text(390, by + 52, fmt_date(d.extra["deliver"], ds), 9.5)

    ty = 250
    cols = [42, 66, 300, 350, 395, 465, W - 42]
    heads = ["#", "Item & Description", "HSN", "Qty", "Unit Price", "Amount"]
    p.c.setFillGray(0.15)
    p.c.rect(42, H - ty - 18, W - 84, 18, fill=1, stroke=0)
    p.c.setFillGray(1)
    for i, h in enumerate(heads):
        p.text(cols[i] + 4, ty + 12, h, 9, bold=True)
    p.c.setFillGray(0)
    y = ty + 34
    for i, (desc, hsn, q, r) in enumerate(d.lines, 1):
        p.text(46, y, str(i), 9)
        p.text(70, y, desc, 9)
        p.text(304, y, hsn, 9)
        p.text(390, y, f"{q:g}", 9, right=True)
        p.text(460, y, inr(r), 9, right=True)
        p.text(W - 46, y, inr(q * r), 9, right=True)
        p.hline(42, W - 42, y + 7)
        y += 20

    y += 16
    rows = [("Sub Total", inr(d.taxable)), ("CGST @ 9%", inr(d.half_tax)), ("SGST @ 9%", inr(d.half_tax)),
            ("Total", RUPEE + inr(d.total))]
    if v == "total_reused":  # redesign: "Total" now means before tax; the payable figure moved to "Grand Total"
        rows = [("Total", inr(d.taxable)), ("CGST @ 9%", inr(d.half_tax)), ("SGST @ 9%", inr(d.half_tax)),
                ("Grand Total", RUPEE + inr(d.total))]
    for label, val in rows:
        last = label in ("Total", "Grand Total") and val.startswith(RUPEE)
        p.text(400, y, label, 10 if last else 9.5, bold=last)
        p.text(W - 46, y, val, 10 if last else 9.5, bold=last, right=True)
        y += 16
    p.text(42, y + 10, "Total in words:", 9, bold=True)
    p.text(118, y + 10, f"Indian Rupees {words(int(round(d.total)))} Only", 9)

    y += 40
    p.text(42, y, "Terms & Conditions", 10, bold=True)
    for i, s in enumerate(["Please quote the PO number on every invoice and delivery challan.",
                           "Goods are subject to inspection on receipt at the ship-to address.",
                           "Payment as per the terms above from the date of a correct invoice."], 1):
        p.text(42, y + 14 * i, f"{i}. {s}", 8.5)
    p.text(W - 42, y + 80, "For Vega Office Mart Pvt. Ltd.", 9, bold=True, right=True)
    p.text(W - 42, y + 120, "Authorized Signatory", 9, right=True)
    return p.pdf()


def po_doc(rng: random.Random, n: int) -> Doc:
    when = date(2024, 6, 1) + timedelta(days=rng.randrange(150))
    lines = [(it[0], it[1], float(rng.randint(1, 25)), it[2]) for it in rng.sample(ITEMS_PO, rng.randint(1, 4))]
    return Doc(f"VOM/PO/{2400 + n}", when, rng.choice(VENDORS), lines,
               {"deliver": when + timedelta(days=rng.choice((7, 10, 14))), "terms": rng.choice(["Net 30", "Net 45", "Advance"])})


# ------------------------------------------------------------------ 3. IT services invoice (inter-state, IGST)

SELLER_S = ("Arka Digital Solutions LLP", "Office 402, Kalpataru Square, Baner Road", "Pune, Maharashtra 411045",
            "27AAQFA6631K1ZD")
CLIENTS = [("Kiran Enterprises", "12th Cross, Indiranagar", "Bengaluru, Karnataka 560038", "29AAFFC8126N1ZZ", "Karnataka (29)"),
           ("Meridian Healthcare Pvt Ltd", "Road No. 12, Banjara Hills", "Hyderabad, Telangana 500034", "36AAHCM4410B1Z3",
            "Telangana (36)"),
           ("Coastal Agro Exports", "Willingdon Island", "Kochi, Kerala 682003", "32AAJFC7712E1ZP", "Kerala (32)"),
           ("Saffron Hotels Ltd", "C-Scheme, Ashok Marg", "Jaipur, Rajasthan 302001", "08AABCS9031R1ZX", "Rajasthan (08)"),
           ("Gomti Textiles", "Hazratganj", "Lucknow, Uttar Pradesh 226001", "09AAGFG5523L1Z6", "Uttar Pradesh (09)")]
SERVICES = [("Website maintenance - monthly retainer", "998314", 18000.0, "month"),
            ("Managed cloud hosting", "998315", 6500.0, "month"),
            ("SEO and content marketing", "998361", 12000.0, "month"),
            ("Mobile app bug fixes", "998314", 1800.0, "hrs"),
            ("UI design - landing pages", "998391", 9500.0, "page"),
            ("SSL certificate renewal (1 year)", "998315", 3200.0, "nos")]


def service_invoice(d: Doc, v: str) -> bytes:
    """v: '' (normal), 'renamed', 'total_reused', 'moved', 'date_format'."""
    p = Page()
    ds = "%Y-%m-%d" if v == "date_format" else "%d %b %Y"
    L = {"date": "Invoice Date", "due": "Due Date", "bal": "Balance Due", "terms": "Terms"}
    if v == "renamed":
        L = {"date": "Bill Date", "due": "Pay By", "bal": "Amount Due", "terms": "Credit Period"}
    tax = round(d.taxable * 0.18, 2)
    total = round(d.taxable + tax, 2)
    paid = d.extra["paid"]
    due = round(total - paid, 2)
    # brand mark and seller
    p.c.setFillColorRGB(0.13, 0.36, 0.55)
    p.c.roundRect(42, H - 92, 44, 44, 6, fill=1, stroke=0)
    p.c.setFillGray(1)
    p.text(64, 78, "A", 26, bold=True, center=True)
    p.c.setFillGray(0)
    p.text(96, 58, SELLER_S[0], 12.5, bold=True)
    for i, s in enumerate([SELLER_S[1], SELLER_S[2], f"GSTIN {SELLER_S[3]}", "accounts@arkadigital.in  |  +91 20 6712 4400"]):
        p.text(96, 72 + i * 11, s, 8.5)
    p.text(W - 42, 62, "TAX INVOICE", 20, right=True)
    p.text(W - 42, 78, f"Invoice No:  {d.no}", 9.5, bold=True, right=True)
    p.text(W - 42, 100, L["bal"], 8.5, right=True)
    p.text(W - 42, 114, RUPEE + inr(due), 13, bold=True, right=True)
    info = [(L["date"], d.when.strftime(ds)), (L["terms"], d.extra["terms"]), (L["due"], d.extra["due"].strftime(ds)),
            ("P.O.#", d.extra.get("po", "")), ("Place Of Supply", d.party[4])]
    if v == "moved":  # redesign: dates go up under the invoice number, place of supply joins the Bill To block
        top = [i for i in info if i[0] in (L["date"], L["due"])]
        info = [i for i in info if i[0] not in (L["date"], L["due"], "Place Of Supply")]
        for k, (label, val) in enumerate(top):
            p.text(W - 130, 132 + k * 12, f"{label} :", 8.5, right=True)
            p.text(W - 42, 132 + k * 12, val, 8.5, right=True)
    by = 165
    p.text(42, by, "Bill To", 9, bold=True)
    for i, s in enumerate([d.party[0], d.party[1], d.party[2], f"GSTIN {d.party[3]}"]):
        p.text(42, by + 14 + i * 12, s, 10 if i == 0 else 9, bold=i == 0)
    if v == "moved":
        p.text(42, by + 66, "Place Of Supply:", 9)
        p.text(118, by + 66, d.party[4], 9)
    y = by + 14
    for label, val in info:
        if not val:
            continue
        p.text(440, y, f"{label} :", 9, right=True)
        p.text(448, y, val, 9)
        y += 12  # same pitch as the Bill To lines, so each row shares a baseline with one of them

    ty = 260
    heads = [("#", 46, 0), ("Item & Description", 66, 0), ("SAC", 254, 0), ("Qty", 334, 1), ("Rate", 391, 1),
             ("IGST %", 428, 1), ("IGST Amt", 486, 1), ("Amount", W - 46, 1)]
    p.c.setFillColorRGB(0.17, 0.22, 0.29)
    p.c.rect(42, H - ty - 20, W - 84, 20, fill=1, stroke=0)
    p.c.setFillGray(1)
    for h, x, r in heads:
        p.text(x, ty + 13, h, 8.5, bold=True, right=bool(r))
    p.c.setFillGray(0)
    y = ty + 36
    for i, (desc, sac, q, r) in enumerate(d.lines, 1):
        amt = q * r
        p.text(46, y, str(i), 9)
        p.text(66, y, desc, 9)
        p.text(66, y + 11, d.extra["units"][i - 1], 7.5)
        p.text(254, y, sac, 9)
        p.text(334, y, f"{q:g}", 9, right=True)
        p.text(391, y, inr(r), 9, right=True)
        p.text(428, y, "18%", 9, right=True)
        p.text(486, y, inr(amt * 0.18), 9, right=True)
        p.text(W - 46, y, inr(amt), 9, right=True)
        p.c.setStrokeGray(0.8)
        p.hline(42, W - 42, y + 18)
        p.c.setStrokeGray(0)
        y += 30
    y += 14
    rows = [("Sub Total", inr(d.taxable)), ("IGST18 (18%)", inr(tax)), ("Total", RUPEE + inr(total))]
    if v == "total_reused":  # update: "Total" is now the pre-tax figure; the invoice value moved to "Invoice Total"
        rows = [("Total", inr(d.taxable)), ("IGST18 (18%)", inr(tax)), ("Invoice Total", RUPEE + inr(total))]
    rows += [("Payment Made", f"(-) {inr(paid)}"), (L["bal"], RUPEE + inr(due))]
    for label, val in rows:
        strong = val.startswith(RUPEE)
        p.text(470, y, label, 9.5, bold=strong, right=True)
        p.text(W - 46, y, val, 9.5, bold=strong, right=True)
        y += 16
    p.text(42, ty + 36 + 30 * len(d.lines) + 14, "Total In Words", 8.5)
    p.text(42, ty + 36 + 30 * len(d.lines) + 27, f"Indian Rupee {words(int(round(total)))} Only", 9, bold=True)

    y += 20
    p.text(42, y, "Notes", 9, bold=True)
    p.text(42, y + 12, "Thanks for your business. Please quote the invoice number with your payment.", 8.5)
    p.text(42, y + 36, "Bank Details", 9, bold=True)
    for i, s in enumerate(["HDFC Bank, Baner Branch, Pune", "A/c Name: Arka Digital Solutions LLP",
                           "A/c No: 50200048213377   IFSC: HDFC0001721", "UPI: arkadigital@hdfcbank"]):
        p.text(42, y + 48 + i * 11, s, 8.5)
    p.text(42, y + 102, "Terms & Conditions", 9, bold=True)
    p.text(42, y + 114, "Interest at 18% p.a. is charged on payments received after the due date.", 8.5)
    p.text(42, y + 125, "Tax is payable on reverse charge: No", 8.5)
    p.text(W - 42, y + 60, "for Arka Digital Solutions LLP", 9, bold=True, right=True)
    p.text(W - 42, y + 100, "Authorised Signatory", 8.5, right=True)
    return p.pdf()


def service_doc(rng: random.Random, n: int) -> Doc:
    when = date(2024, 4, 1) + timedelta(days=rng.randrange(240))
    picks = rng.sample(SERVICES, rng.randint(1, 3))
    lines = [(s[0], s[1], float(rng.randint(6, 40) if s[3] == "hrs" else rng.randint(1, 3)), s[2]) for s in picks]
    terms, days = rng.choice([("Net 15", 15), ("Net 30", 30), ("Net 45", 45), ("Due on Receipt", 0)])
    taxable = sum(q * r for _, _, q, r in lines)
    paid = 0.0 if rng.random() < 0.6 else float(int(taxable * 1.18 * rng.choice((0.25, 0.5)) // 1000 * 1000))
    extra = {"terms": terms, "due": when + timedelta(days=days), "paid": paid,
             "units": [f"{q:g} {s[3]} x Rs. {inr(s[2])}" for (_, _, q, _), s in zip(lines, picks)]}
    if rng.random() < 0.5:
        extra["po"] = f"PO-{rng.randrange(10000, 99999)}"
    return Doc(f"ADS/24-25/{n:04d}", when, rng.choice(CLIENTS), lines, extra)


# ------------------------------------------------------------------ 4. supermarket counter receipt (80 mm thermal)

GROCERY = [("Toor Dal 1kg", "0713", 148.0), ("Basmati Rice 5kg", "1006", 585.0), ("Sunflower Oil 1L", "1512", 162.0),
           ("Sugar 1kg", "1701", 46.0), ("Assam Tea 500g", "0902", 265.0), ("Wheat Atta 5kg", "1101", 232.0),
           ("Groundnuts 500g", "1202", 88.0), ("Jaggery 1kg", "1701", 72.0), ("Moong Dal 1kg", "0713", 132.0),
           ("Poha 1kg", "1904", 64.0), ("Rava 500g", "1103", 38.0), ("Besan 1kg", "1106", 96.0)]
LOOSE = [("Onion (kg)", "0703", 38.0), ("Tomato (kg)", "0702", 42.0), ("Potato (kg)", "0701", 31.0),
         ("Banana (kg)", "0803", 56.0)]  # weighed at the counter, so the amount has paise
CASHIERS = ["Priya", "Sameer", "Kavita", "Rahul"]
RW = 80 * 72 / 25.4  # 80 mm roll


def receipt(d: Doc, v: str) -> bytes:
    """v: '' (normal), 'renamed', 'total_reused', 'moved', 'date_format'."""
    n = 42  # characters across the roll
    gross = round(sum(q * r for _, _, q, r in d.lines), 2)  # prices include GST
    half = round(gross / 1.05 * 0.025, 2)
    taxable = round(gross - 2 * half, 2)
    net = float(round(gross))
    rnd = round(net - gross, 2)
    ds = "%d-%b-%Y" if v == "date_format" else "%d/%m/%Y"
    L = {"no": "Bill No", "net": "NET AMOUNT", "taxable": "Taxable Amt"}
    if v == "renamed":
        L = {"no": "Invoice No", "net": "AMOUNT PAYABLE", "taxable": "Taxable Value"}
    dash = "-" * n

    def lr(a, b):
        return a + " " * max(1, n - len(a) - len(b)) + b

    head = [f"{L['no']:<8}: {d.no}", f"{'Date':<8}: {d.when.strftime(ds)}", f"{'Time':<8}: {d.extra['time']}",
            f"{'Cashier':<8}: {d.extra['cashier']}", f"{'Counter':<8}: {d.extra['counter']}"]
    if d.extra.get("cust"):
        head.append(f"{'Customer':<8}: {d.extra['cust']}")
    lines = [("c", "ANNAPURNA SUPER BAZAAR", True), ("c", "Shop 3-4, Station Road, Thane (W)", False),
             ("c", "Maharashtra 400601, Ph: 022-25381234", False), ("c", "GSTIN: 27AAKFA2291M1ZT", False),
             ("c", "FSSAI Lic No: 11519016000412", False), ("l", dash, False), ("c", "TAX INVOICE", True),
             ("l", dash, False)]
    if v != "moved":
        lines += [("l", h, False) for h in head] + [("l", dash, False)]
    lines += [("l", f"{'Sl':<4}{'Item':<16}{'Qty':>4}{'Rate':>8}{'Amount':>10}", True), ("l", dash, False)]
    for i, (desc, hsn, q, r) in enumerate(d.lines, 1):
        lines.append(("l", f"{i:<4}{desc[:16]:<16}{q:>4g}{r:>8.2f}{q * r:>10.2f}", False))
    lines.append(("l", dash, False))
    items, qty = len(d.lines), sum(q for _, _, q, _ in d.lines)
    lines.append(("l", lr(f"Items: {items}", f"Total Qty: {qty:g}"), False))
    shown_taxable = gross if v == "total_reused" else taxable  # POS update: the line now prints the tax-inclusive figure
    lines += [("l", lr(L["taxable"], inr(shown_taxable)), False), ("l", lr("CGST @2.5%", inr(half)), False),
              ("l", lr("SGST @2.5%", inr(half)), False), ("l", lr("Gross Amount", inr(gross)), False),
              ("l", lr("Round Off", f"{rnd:.2f}"), False), ("l", dash, False),
              ("l", lr(L["net"], RUPEE + inr(net)), True), ("l", dash, False),
              ("l", lr("Payment Mode", d.extra["pay"]), False), ("l", lr("Amount Paid", inr(net)), False)]
    if d.extra["pay"] == "Cash":
        tendered = float(-(-net // 100) * 100)
        lines += [("l", lr("Tendered", inr(tendered)), False), ("l", lr("Change", inr(tendered - net)), False)]
    lines += [("l", dash, False), ("c", "GST SUMMARY", True),
              ("l", f"{'GST%':<6}{'Taxable':>12}{'CGST':>12}{'SGST':>12}", False),
              ("l", f"{'5.00':<6}{taxable:>12.2f}{half:>12.2f}{half:>12.2f}", False), ("l", dash, False)]
    if v == "moved":  # new receipt layout: bill details printed at the foot, after the summary
        lines += [("l", h, False) for h in head] + [("l", dash, False)]
    lines += [("l", lr("YOU SAVED ON MRP", inr(d.extra["saved"])), True), ("l", dash, False),
              ("c", "Thank you! Visit again.", False), ("c", "Goods once sold will not be taken back.", False)]

    buf = io.BytesIO()
    h = 40 + 11 * len(lines) + 20
    c = Canvas(buf, pagesize=(RW, h))
    y = h - 30
    for align, s, bold in lines:
        c.setFont("Courier-Bold" if bold else "Courier", 7.6)
        if align == "c":
            c.drawCentredString(RW / 2, y, s)
        else:
            c.drawString(12, y, s)
        y -= 11
    c.showPage()
    c.save()
    return buf.getvalue()


def receipt_doc(rng: random.Random, n: int) -> Doc:
    when = date(2024, 6, 1) + timedelta(days=rng.randrange(180))
    lines = [(g[0], g[1], float(rng.randint(1, 4)), g[2]) for g in rng.sample(GROCERY, rng.randint(2, 6))]
    lines += [(g[0], g[1], rng.choice((0.35, 0.5, 0.75, 1.15, 1.25, 1.6, 2.05)), g[2])
              for g in rng.sample(LOOSE, rng.randint(1, 2))]
    rng.shuffle(lines)
    extra = {"time": f"{rng.randint(9, 21):02d}:{rng.randint(0, 59):02d}", "cashier": rng.choice(CASHIERS),
             "counter": str(rng.randint(1, 4)), "pay": rng.choice(["UPI", "UPI", "Cash", "Card"]),
             "saved": round(rng.uniform(5, 120), 2)}
    if rng.random() < 0.4:
        extra["cust"] = rng.choice(["Mrs. Deshmukh 98XXXX4412", "R. Kulkarni 97XXXX0931", "S. Shaikh 99XXXX7720"])
    return Doc(f"AS/T{rng.randint(1, 4)}/{48000 + n}", when, ("", "", ""), lines, extra)


# ------------------------------------------------------------------ output

def scanned(pdf: bytes, rng: random.Random) -> Image.Image:
    """Rasterise like an office scanner at 300 dpi: no text layer, slight tilt, slight softness."""
    import pypdfium2 as pdfium

    img = pdfium.PdfDocument(pdf)[0].render(scale=300 / 72).to_pil().convert("L")
    img = img.rotate(rng.uniform(-0.5, 0.5), fillcolor=255, resample=Image.BICUBIC)
    return img.filter(ImageFilter.GaussianBlur(0.35))


def save(pdf: bytes, path: Path, fmt: str, rng: random.Random) -> Path:
    path = path.with_suffix(f".{fmt}" if fmt != "scan.pdf" else ".scan.pdf")
    if fmt == "pdf":
        path.write_bytes(pdf)
    elif fmt == "png":
        scanned(pdf, rng).save(path)
    else:
        scanned(pdf, rng).convert("RGB").save(path, resolution=300)
    return path


SETS = {
    "1-tax-invoices-surabhi-hardwares": ("Surabhi Hardwares tax invoices", tally_doc, tally_invoice, "invoice"),
    "2-purchase-orders-vega-office-mart": ("Vega Office Mart purchase orders", po_doc, purchase_order, "purchase-order"),
    "3-service-invoices-arka-digital": ("Arka Digital service invoices (inter-state, IGST)", service_doc,
                                        service_invoice, "service-invoice"),
    "4-receipts-annapurna-super-bazaar": ("Annapurna Super Bazaar counter receipts (80 mm thermal)", receipt_doc,
                                          receipt, "receipt"),
}
# What each drift looks like in a given layout, where it differs from the generic wording in CHECKS.
WHAT = {
    "3-service-invoices-arka-digital": {
        "renamed": "the billing app relabelled Invoice Date, Due Date, Terms and Balance Due",
        "total_reused": "'Total' now shows the amount BEFORE IGST; the invoice value moved to 'Invoice Total'",
        "moved": "the dates moved up beside the invoice number and Place Of Supply moved into the Bill To block",
        "date_format": "dates printed as YYYY-MM-DD instead of '15 Jul 2024'"},
    "4-receipts-annapurna-super-bazaar": {
        "renamed": "the POS update renamed Bill No, Taxable Amt and NET AMOUNT",
        "total_reused": "'Taxable Amt' now prints the tax-inclusive amount, so taxable + CGST + SGST no longer "
                        "equals the gross amount; it is read with full confidence",
        "moved": "bill number, date, cashier and counter moved from the top to the foot of the receipt",
        "date_format": "dates printed as 14-Aug-2024 instead of 14/08/2024"},
}
FORMATS = ["pdf", "pdf", "png", "pdf", "scan.pdf", "pdf", "png", "pdf", "pdf", "png", "pdf", "pdf"]
CHECKS = [
    ("01-unchanged", "", "pdf", "same layout as the samples, new buyer and items", "PASSES and is delivered"),
    ("02-unchanged-scan", "", "png", "same layout, photographed (read with OCR)", "PASSES and is delivered"),
    ("03-labels-renamed", "renamed", "pdf", "the software update renamed the number and date boxes", "HELD"),
    ("04-total-reused", "total_reused", "pdf", "a new 'Total' row now shows the amount BEFORE tax; the payable "
     "amount moved to 'Grand Total'. The extractor reads 'Total' with full confidence", "HELD (amounts no longer add up)"),
    ("05-fields-moved", "moved", "pdf", "boxes rearranged: a header field moved to another part of the page", "HELD"),
    ("06-date-format", "date_format", "pdf", "dates printed as DD/MM/YYYY instead of the usual format", "HELD"),
]


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    rng = random.Random(2026)
    for folder, (title, make, draw, stem) in SETS.items():
        base = OUT / folder
        (base / "normal").mkdir(parents=True)
        (base / "to-check").mkdir()
        for i, fmt in enumerate(FORMATS, 1):
            save(draw(make(rng, 100 + i), ""), base / "normal" / f"{stem}-{i:02d}", fmt, rng)
        notes = [title, "", "1. Create a template from every file in normal/ (12 files).",
                 "2. Check each file in to-check/ against it: one at a time, or all at once with",
                 "   'treat as one batch' unticked.", ""]
        for j, (name, variant, fmt, what, expect) in enumerate(CHECKS):
            p = save(draw(make(rng, 300 + j), variant), base / "to-check" / name, fmt, rng)
            what = WHAT.get(folder, {}).get(variant, what)
            notes += [p.name, f"   change:   {what}", f"   expected: {expect}", ""]
        (base / "ANSWERS.txt").write_text("\n".join(notes), encoding="utf-8")
    print(f"wrote samples to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
