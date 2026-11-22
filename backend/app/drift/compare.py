"""Line-by-line comparison of one document with its template, for the reviewer.

The drift score says *whether* a layout changed; this says *where*, in words a
reviewer can act on. Each section of the document is lined up with the
template's section, and each line gets a status:

    ok        same label, same place, value looks like it usually does
    new       a label the template never had
    renamed   a new label sitting where an expected label used to be
    missing   an expected label that is not in this document
    moved     a known label that now sits under a different section
    format    a known label whose value no longer looks like it usually does
    rule      a value that breaks a check every normal document passed

It reads only the parsed text, the stored fingerprint and the learned
baseline; it never changes what was scored or delivered.
"""

from __future__ import annotations

from difflib import SequenceMatcher
from itertools import combinations, permutations
from typing import Any

from .corpus import parse
from .fingerprint import sum_holds, violated
from .values import parse_money

EXPECTED = 0.5  # a template label counts as expected when at least half the samples had it


def _pretty(name: str) -> str:
    return name.replace("_", " ")


def _rule_text(inv: dict[str, Any], fp: dict[str, Any], labels: dict[str, str]) -> str:
    f = fp["fields"]
    lab = [labels.get(n, _pretty(n)) for n in inv["fields"]]
    val = [f.get(n, {}).get("sample") or "?" for n in inv["fields"]]
    if inv["type"] == "sum":
        return f"{' + '.join(lab[:-1])} should equal {lab[-1]}: {' + '.join(val[:-1])} is not {val[-1]}"
    return f"{lab[0]} should come on or before {lab[1]}: {val[0]} is after {val[1]}"


def compare(text: str, fp: dict[str, Any], base: dict[str, Any]) -> dict[str, Any]:
    parsed = parse(text)
    tmpl_order: dict[str, list[str]] = base.get("label_order", {})
    freq: dict[str, float] = base.get("labels", {})
    sec_freq: dict[str, float] = base.get("sections", {})
    bfields: dict[str, Any] = base.get("fields", {})

    # template label -> (field, usual example) and the section it lives in
    field_of = {lbl: name for name, info in bfields.items() for lbl in info.get("labels", {})}
    homes: dict[str, list[str]] = {}  # a label can belong to several blocks (GSTIN of the seller and of the buyer)
    for sec, lbls in tmpl_order.items():
        for lbl in lbls:
            homes.setdefault(lbl, []).append(sec)
    label_of = {name: max(info["labels"], key=info["labels"].get) for name, info in bfields.items() if info.get("labels")}

    doc_labels = {lbl for _, lines in parsed.sections for lbl, _ in lines}
    doc_secs = [name for name, _ in parsed.sections]

    # Broken value rules, keyed by the labels they involve.
    rules, rule_hits = [], {}
    for inv in base.get("invariants", []):
        bad = violated(inv, fp)
        lab = [label_of.get(n, _pretty(n)) for n in inv["fields"]]
        plain = (f"{' + '.join(lab[:-1])} = {lab[-1]}" if inv["type"] == "sum" else f"{lab[0]} on or before {lab[1]}")
        if bad is None:
            def unusable(n):  # missing, or (for a sum) read as something that is not an amount
                norm = (fp["fields"].get(n) or {}).get("norm")
                return not norm or (inv["type"] == "sum" and parse_money(str(norm)) is None)
            gone = [label_of.get(n, _pretty(n)) for n in inv["fields"] if unusable(n)]
            rules.append({"ok": False, "unchecked": True,
                          "text": f"{plain} can’t be checked: {', '.join(gone)} {'is' if len(gone) == 1 else 'are'} "
                                  "missing or not an amount"})
            continue
        desc = _rule_text(inv, fp, label_of) if bad else plain
        rules.append({"ok": not bad, "text": desc})
        if bad:
            for n in inv["fields"]:
                lbl = (fp["fields"].get(n) or {}).get("label")
                if lbl:
                    rule_hits.setdefault(lbl, desc)

    # Pair a template section that vanished with the new document section that took its labels.
    renamed_sec: dict[str, str] = {}
    for name, lines in parsed.sections:
        if name in tmpl_order:
            continue
        mine = {lbl for lbl, _ in lines}
        best = max(((len(mine & set(lbls)) + 0.5 * sum(1 for x in mine if x not in freq), sec)
                    for sec, lbls in tmpl_order.items() if sec not in doc_secs), default=None)
        if best and best[0] >= max(1, len(mine) / 2):
            renamed_sec[name] = best[1]

    def usual_of(lbl):
        return (bfields.get(field_of.get(lbl), {}).get("examples") or [None])[0]

    sections = []
    for name, lines in parsed.sections:
        tsec = name if name in tmpl_order else renamed_sec.get(name)
        tlabels = tmpl_order.get(tsec, [])
        rows = []
        for lbl, value in lines:
            field = field_of.get(lbl)
            row = {"label": lbl, "value": value, "status": "ok", "note": None, "field": field,
                   "template_label": lbl if lbl in freq else None, "usual": usual_of(lbl)}
            if lbl in freq and lbl in homes and tsec not in homes[lbl]:
                row.update(status="moved", note=f"usually under “{' / '.join(homes[lbl])}”")
            elif lbl not in freq:
                row.update(status="new", note="not in the template")
            rows.append(row)

        # Line the section up with the template's: a new label standing where an
        # expected one disappeared is reported as a rename, not as two changes.
        here = [r["label"] for r in rows if r["status"] != "moved"]
        want = [x for x in tlabels if x not in doc_labels or tsec in homes.get(x, [])]
        sm = SequenceMatcher(a=want, b=here, autojunk=False)
        missing_at: list[tuple[int, str]] = []
        for op, i1, i2, j1, j2 in sm.get_opcodes():
            gone = [x for x in want[i1:i2] if x not in doc_labels and freq.get(x, 0) >= EXPECTED]
            added = [x for x in here[j1:j2] if x not in freq]
            for old, new_lbl in zip(gone, added):
                r = next(r for r in rows if r["label"] == new_lbl and r["status"] == "new")
                r.update(status="renamed", template_label=old, field=field_of.get(old), usual=usual_of(old),
                         note=f"the template calls this “{old}”")
            for old in gone[len(added):]:
                missing_at.append((j1, old))

        for r in rows:
            fpf = fp["fields"].get(r["field"]) if r["field"] else None
            usual = bfields.get(r["field"], {}) if r["field"] else {}
            if r["status"] == "ok" and fpf and fpf.get("label") == r["label"] and usual:
                kinds, shapes = usual.get("kinds", {}), usual.get("shapes", {})
                if fpf.get("kind") and kinds and fpf["kind"] not in kinds:
                    r.update(status="format", note=f"usually a {max(kinds, key=kinds.get)}, e.g. {r['usual']}")
                elif fpf.get("shape") and shapes and fpf["shape"] not in shapes:
                    r.update(status="format", note=f"written differently than usual, e.g. {r['usual']}")
            if r["label"] in rule_hits:
                r["rule"] = rule_hits[r["label"]]
                if r["status"] in ("ok", "format"):
                    r.update(status="rule", note=rule_hits[r["label"]])

        # Expected labels that are nowhere in the document, shown where they used to be.
        order = [r["label"] for r in rows if r["status"] != "moved"]
        for j, lbl in reversed(missing_at):
            at = rows.index(next(r for r in rows if r["label"] == order[j])) if j < len(order) else len(rows)
            rows.insert(at, {"label": lbl, "value": None, "status": "missing", "field": field_of.get(lbl),
                             "template_label": lbl, "usual": usual_of(lbl),
                             "note": f"in {round(freq[lbl] * 100)}% of the samples, missing here"})

        known = [r["label"] for r in rows if r["status"] == "ok"]
        want = [x for x in tmpl_order.get(tsec, []) if x in known]
        sec = {"name": name, "template_name": tsec, "rows": rows, "status": "ok", "note": None}
        if tsec is None:
            sec.update(status="new", note="a section the template never had")
        elif tsec != name:
            sec.update(status="renamed", note=f"the template calls this section “{tsec}”")
        elif known != want:
            sec.update(status="reordered", note="lines are in a different order than usual")
        sections.append(sec)

    present = set(doc_secs) | set(renamed_sec.values())
    for i, name in enumerate(base.get("section_order", [])):
        if name not in present and sec_freq.get(name, 0) >= EXPECTED:
            rows = [{"label": lbl, "value": None, "status": "missing", "field": field_of.get(lbl),
                     "template_label": lbl, "usual": (bfields.get(field_of.get(lbl), {}).get("examples") or [None])[0],
                     "note": None if lbl not in doc_labels else "found elsewhere in this document"}
                    for lbl in tmpl_order.get(name, [])]
            sections.insert(min(i, len(sections)), {"name": name, "template_name": name, "rows": rows,
                                                   "status": "missing", "note": "this whole section is missing"})

    return {"sections": sections, "rules": rules, "changes": _changes(sections, rules),
            "suggestions": _rule_fixes(parsed, fp, base, label_of)}


def _rule_fixes(parsed, fp: dict[str, Any], base: dict[str, Any], label_of: dict[str, str]) -> list[dict[str, Any]]:
    """For a sum check that broke (or can no longer be checked), the lines of
    *this* document that make it hold again with the fewest changes.

    E.g. "Total" now prints the amount before tax and the payable amount moved
    to "Grand Total": reading Sub Total from "Total" and Total from "Grand
    Total" makes Sub Total + CGST + SGST = Total true again, and no single
    change does. Only offered when exactly one smallest set of changes works,
    so a coincidence is not presented as the answer. Computed per document
    from its own lines; nothing is stored or reused, and the reviewer decides.
    """
    money: list[tuple[str, str, float]] = []
    for _, lines in parsed.sections:
        for lbl, value in lines:
            v = parse_money(value)
            if v is not None and all(lbl != m[0] for m in money):
                money.append((lbl, value, float(v)))
    by_label = {m[0]: m for m in money}
    out: list[dict[str, Any]] = []
    for inv in base.get("invariants", []):
        if inv["type"] != "sum" or violated(inv, fp) is False:
            continue
        fields = inv["fields"]
        now = [(fp["fields"].get(n) or {}).get("label") if (fp["fields"].get(n) or {}).get("norm") else None
               for n in fields]
        # a field now read from a line that holds no amount (e.g. the "in words" line) has to move anyway
        now = [x if x in by_label else None for x in now]
        if sum(x is not None for x in now) < len(fields) - 2:
            continue  # too little left of this check to say anything
        best: list[tuple] = []
        for k in (1, 2):
            for which in combinations(range(len(fields)), k):
                if any(now[i] is None for i in range(len(fields)) if i not in which):
                    continue
                fixed = {now[i] for i in range(len(fields)) if i not in which}
                pool = [m for m in money if m[0] not in fixed]
                for pick in permutations(pool, k):
                    if any(m[0] == now[i] for m, i in zip(pick, which)):
                        continue
                    vals = [by_label[now[i]][2] if i not in which else pick[which.index(i)][2] for i in range(len(fields))]
                    if sum_holds(*vals):
                        best.append(tuple(zip(which, pick)))
            if best:
                break
        if len(best) != 1:
            continue
        lab = [label_of.get(n, _pretty(n)) for n in fields]
        eq = f"{' + '.join(lab[:-1])} = {lab[-1]}"
        moves = ", ".join(f"{lab[i]} from “{m[0]}”" for i, m in best[0])
        vals = {i: m[1] for i, m in best[0]}
        shown = " + ".join(vals.get(i) or by_label[now[i]][1] for i in range(len(fields) - 1))
        why = f"{eq} holds again ({shown} = {vals.get(len(fields) - 1) or by_label[now[-1]][1]}) if you read {moves}"
        for i, m in best[0]:
            if not any(o["field"] == fields[i] for o in out):
                out.append({"field": fields[i], "label": m[0], "value": m[1], "was": now[i], "why": why})
    return out


def _changes(sections: list[dict[str, Any]], rules: list[dict[str, Any]]) -> list[dict[str, str]]:
    """Plain sentences for the top of the page, most important first."""
    out = []
    for r in rules:
        if not r["ok"]:
            out.append({"status": "rule", "text": f"{r['text']}." if r.get("unchecked")
                        else f"Amounts or dates no longer add up: {r['text']}."})
    for s in sections:
        if s["status"] == "renamed":
            out.append({"status": "renamed", "text": f"Section “{s['template_name']}” is now called “{s['name']}”."})
        elif s["status"] == "missing":
            out.append({"status": "missing", "text": f"Section “{s['name']}” is missing."})
        elif s["status"] == "new":
            out.append({"status": "new", "text": f"New section “{s['name']}”."})
        elif s["status"] == "reordered":
            out.append({"status": "moved", "text": f"Lines in “{s['name']}” are in a different order."})
        for r in s["rows"]:
            if s["status"] == "missing" and r["status"] == "missing":
                continue
            t = {
                "renamed": f"“{r['template_label']}” is now labelled “{r['label']}”.",
                "missing": f"“{r['label']}” is missing.",
                "new": f"New line “{r['label']}” ({r['value']}).",
                "moved": f"“{r['label']}” moved to “{s['name']}”.",
                "format": f"“{r['label']}” reads {r['value']}, {r['note']}.",
            }.get(r["status"])
            if t:
                out.append({"status": r["status"], "text": t, "field": r.get("field")})
    return out
