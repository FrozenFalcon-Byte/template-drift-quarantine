import random

from app.drift.corpus import generate
from app.drift.independent import FieldLocation, Redesign, check, generate_corpus, load
from app.drift.independent_eval import measure


class FakeVendor:
    """Rewrites 'Total' as 'Amount Due' and reuses 'Total' for the subtotal figure."""

    model = "fake-vendor"

    def structured(self, system, user, output):
        text = user.split("Current document:\n\n", 1)[1].split("\n\nField list:", 1)[0]
        lines, locs = [], {}
        for line in text.splitlines():
            if line.startswith("Total: "):
                value = line.split(": ", 1)[1]
                sub = next(x for x in text.splitlines() if x.startswith("Subtotal: ")).split(": ", 1)[1]
                lines += [f"Total: {sub}", f"Amount Due: {value}"]
                continue
            lines.append(line)
        from app.drift.doctypes import DOC_TYPES
        for f in DOC_TYPES["invoice"].fields:
            locs[f.name] = f.label if f"{f.label}: " in text else None
        locs["total_amount"] = "Amount Due"
        return Redesign(document="\n".join(lines),
                        field_locations=[FieldLocation(field=k, label=v) for k, v in locs.items()],
                        changes=["label reuse"])


def test_check_rejects_wrong_locations():
    doc = generate("invoice", random.Random(0))
    r = Redesign(document=doc.render(), changes=[],
                 field_locations=[FieldLocation(field="total_amount", label="Subtotal")])
    _, problems = check("invoice", r, doc.truth)
    assert any("does not hold" in p for p in problems)


def test_generated_label_reuse_is_kept_and_caught(tmp_path):
    out = tmp_path / "c.jsonl"
    docs = generate_corpus(FakeVendor(), "invoice", 12, out)
    assert len(docs) == 12 and len(load(out)) == 12
    r = measure(docs)
    # The template extractor reads the reused 'Total' at full confidence...
    assert r["docs_with_silent_errors_pct"] == 100.0
    assert r["docs_with_errors_caught_by_conf_routing"] == 0.0
    # ...and the learned sum invariant catches every one.
    assert r["docs_with_errors_caught_by_quarantine"] == 100.0
