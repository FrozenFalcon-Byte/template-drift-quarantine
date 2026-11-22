"""Synthetic document types used by the proof of concept.

Each type is an ordered list of sections, each an ordered list of fields.
`label` is the label the original template prints; `aliases` are plausible
labels a redesigned layout might use instead (the drift injector draws renames
from them, and they are *not* shown to the extractor or the remap step).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

Kind = Literal["id", "date", "money", "int", "code", "text"]


@dataclass(frozen=True)
class FieldSpec:
    name: str
    label: str
    kind: Kind
    null_rate: float = 0.0
    aliases: tuple[str, ...] = ()


@dataclass(frozen=True)
class SectionSpec:
    name: str
    fields: tuple[FieldSpec, ...]


@dataclass(frozen=True)
class DocType:
    name: str
    title: str
    sections: tuple[SectionSpec, ...]
    id_prefix: str = ""
    currency: str = "INR"

    @property
    def fields(self) -> list[FieldSpec]:
        return [f for s in self.sections for f in s.fields]

    def section_of(self, field_name: str) -> str:
        return next(s.name for s in self.sections for f in s.fields if f.name == field_name)


F = FieldSpec

# Labels a redesigned layout might add. Inserting one shifts positions without
# touching any existing field, which is what fools a layout-anchored extractor.
EXTRA_FIELDS: tuple[tuple[str, Kind], ...] = (
    ("Discount", "money"),
    ("Shipping", "money"),
    ("Round Off", "money"),
    ("Service Charge", "money"),
    ("Reference No", "id"),
    ("Issued On", "date"),
    ("Branch Code", "code"),
    ("Items", "int"),
)

INVOICE = DocType(
    name="invoice",
    title="TAX INVOICE",
    sections=(
        SectionSpec("Invoice Details", (
            F("invoice_number", "Invoice No", "id", aliases=("Invoice #", "Bill Number", "Document No")),
            F("invoice_date", "Invoice Date", "date", aliases=("Date of Issue", "Billing Date", "Dated")),
            F("due_date", "Due Date", "date", aliases=("Payment Due", "Pay By", "Due On")),
            F("po_number", "PO Number", "id", null_rate=0.25, aliases=("Order Ref", "Purchase Order", "Your Ref")),
        )),
        SectionSpec("Bill To", (
            F("customer_name", "Customer", "text", aliases=("Billed To", "Client", "Buyer")),
            F("customer_id", "Customer ID", "id", aliases=("Account No", "Client Code", "Customer Ref")),
        )),
        SectionSpec("Totals", (
            F("subtotal", "Subtotal", "money", aliases=("Net Amount", "Taxable Value", "Amount Before Tax")),
            F("tax", "Tax", "money", aliases=("GST", "Tax Amount", "IGST")),
            F("total_amount", "Total", "money", aliases=("Amount Due", "Grand Total", "Balance Due")),
            F("currency", "Currency", "code", aliases=("Curr.", "Currency Code")),
        )),
    ),
    id_prefix="INV",
)

PURCHASE_ORDER = DocType(
    name="purchase_order",
    title="PURCHASE ORDER",
    sections=(
        SectionSpec("Order", (
            F("po_number", "PO Number", "id", aliases=("Order No", "PO #", "Order Reference")),
            F("order_date", "Order Date", "date", aliases=("Date Raised", "PO Date", "Issued")),
            F("delivery_date", "Delivery Date", "date", aliases=("Deliver By", "Expected Delivery", "Need By")),
        )),
        SectionSpec("Supplier", (
            F("supplier_name", "Supplier", "text", aliases=("Vendor", "Seller", "Supplier Name")),
            F("supplier_id", "Supplier Code", "id", aliases=("Vendor ID", "Vendor Code", "Supplier No")),
            F("payment_terms", "Payment Terms", "text", null_rate=0.2, aliases=("Terms", "Credit Terms")),
        )),
        SectionSpec("Summary", (
            F("quantity_total", "Total Quantity", "int", aliases=("Qty", "Units Ordered", "Total Units")),
            F("net_amount", "Net Amount", "money", aliases=("Order Value", "Sub Total", "Goods Value")),
            F("gst", "GST", "money", aliases=("Tax", "GST Amount", "CGST+SGST")),
            F("grand_total", "Grand Total", "money", aliases=("Total Payable", "PO Total", "Order Total")),
        )),
    ),
    id_prefix="PO",
)

UTILITY_BILL = DocType(
    name="utility_bill",
    title="ELECTRICITY BILL",
    sections=(
        SectionSpec("Account", (
            F("account_number", "Account No", "id", aliases=("Consumer No", "Service No", "CA Number")),
            F("customer_name", "Name", "text", aliases=("Consumer Name", "Account Holder", "Customer")),
            F("meter_id", "Meter ID", "id", aliases=("Meter No", "Meter Serial", "Meter")),
        )),
        SectionSpec("Bill", (
            F("bill_date", "Bill Date", "date", aliases=("Issue Date", "Billed On", "Date")),
            F("due_date", "Due Date", "date", aliases=("Pay Before", "Last Date", "Due By")),
            F("units_consumed", "Units Consumed", "int", aliases=("kWh Used", "Consumption", "Units")),
        )),
        SectionSpec("Charges", (
            F("energy_charges", "Energy Charges", "money", aliases=("Usage Charges", "Consumption Charges", "Energy Cost")),
            F("fixed_charges", "Fixed Charges", "money", aliases=("Standing Charges", "Meter Rent", "Fixed Cost")),
            F("amount_payable", "Amount Payable", "money", aliases=("Total Due", "Net Payable", "Bill Amount")),
        )),
    ),
    id_prefix="ACC",
)

DOC_TYPES: dict[str, DocType] = {t.name: t for t in (INVOICE, PURCHASE_ORDER, UTILITY_BILL)}

# The synthetic types above are the admin test bench. Templates a user uploads
# are registered next to them at runtime (and reloaded from the database on
# start), so the extractor, fingerprint and remap steps treat both the same.
BUILTIN: frozenset[str] = frozenset(DOC_TYPES)


def register(doc_type: DocType) -> None:
    if doc_type.name in BUILTIN:
        raise ValueError(f"{doc_type.name!r} is a built-in test type")
    DOC_TYPES[doc_type.name] = doc_type


def to_dict(t: DocType) -> dict:
    return {"name": t.name, "title": t.title,
            "sections": [{"name": s.name, "fields": [{"name": f.name, "label": f.label, "kind": f.kind,
                                                       "null_rate": f.null_rate} for f in s.fields]}
                         for s in t.sections]}


def from_dict(d: dict) -> DocType:
    return DocType(
        name=d["name"], title=d["title"],
        sections=tuple(SectionSpec(s["name"], tuple(FieldSpec(f["name"], f["label"], f["kind"], f.get("null_rate", 0.0))
                                                     for f in s["fields"])) for s in d["sections"]),
    )
