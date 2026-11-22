"""Step 2: distance between a document's fingerprint and its template baseline."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from itertools import combinations
from statistics import quantiles

from .fingerprint import Fingerprint, violated

WEIGHTS = {
    "field_set": 0.25,  # labels present vs. expected
    "binding": 0.25,  # template fields read from a label the baseline never bound them to
    "type": 0.15,  # value kind differs from the field's learned kind
    "pattern": 0.15,  # value format never seen for that field
    "nulls": 0.05,  # fields missing that are almost always present
    "order": 0.15,  # section set and label ordering
    "relations": 0.25,  # value invariants learned from the corpus that this document breaks
}
# One field with an unseen kind or format is already strong evidence; counting
# anomalies against a saturation point stops a wide template from diluting it.
SATURATE = 3
UNSEEN = 0.01  # a label, shape or kind rarer than this in the baseline counts as unseen
KIND_PURITY = 0.9
REQUIRED_NULL_RATE = 0.05


@dataclass
class DriftScore:
    score: float
    components: dict[str, float]
    reasons: list[str] = field(default_factory=list)
    threshold: float | None = None

    @property
    def drifted(self) -> bool:
        return self.threshold is not None and self.score > self.threshold

    def as_dict(self) -> dict:
        return {**asdict(self), "drifted": self.drifted}


def _kendall_distance(observed: list[str], expected: list[str]) -> float:
    common = [x for x in observed if x in expected]
    if len(common) < 2:
        return 0.0
    rank = {x: i for i, x in enumerate(expected)}
    pairs = list(combinations(common, 2))
    return sum(rank[a] > rank[b] for a, b in pairs) / len(pairs)


def score(doc: Fingerprint, base: Fingerprint, threshold: float | None = None) -> DriftScore:
    reasons: list[str] = []
    fields = doc["fields"]
    present = {n: f for n, f in fields.items() if not f["null"]}

    # Field-set overlap, weighting each expected label by how often it appears.
    observed = {label for _, label in doc["labels"]}
    expected = base["labels"]
    missing = {lbl: p for lbl, p in expected.items() if lbl not in observed}
    extra = [lbl for lbl in observed if expected.get(lbl, 0) < UNSEEN]
    denom = sum(expected.values()) + len(extra)
    field_set = (sum(missing.values()) + len(extra)) / denom if denom else 0.0
    for lbl, p in missing.items():
        if p >= 0.5:
            reasons.append(f"expected label '{lbl}' is missing (present in {p:.0%} of baseline)")
    for lbl in extra:
        reasons.append(f"unseen label '{lbl}'")

    binding = 0
    for name, f in present.items():
        if base["fields"][name]["labels"].get(f["label"], 0) < UNSEEN:
            binding += 1
            reasons.append(f"{name} was read from '{f['label']}', a label it is never bound to")
        elif (secs := base["fields"][name].get("sections")) and secs.get(f.get("section"), 0) < UNSEEN:
            binding += 1  # its usual label, but in a block of the page it never sits in
            reasons.append(f"{name} was read from '{f['label']}' under '{f.get('section')}', where it never appears")
    vc = value_checks(doc, base)
    type_, pattern, broken = len(vc["type"]), len(vc["pattern"]), len(vc["relations"])
    reasons += vc["type"] + vc["pattern"]
    n_present = max(len(present), 1)

    required_missing = vc["required"]
    reasons += [f"{n} could not be extracted; baseline always has it" for n in required_missing]

    sections = set(doc["sections"])
    base_sections = {s for s, p in base["sections"].items() if p >= 0.5}
    union = sections | base_sections
    section_dist = 1 - len(sections & base_sections) / len(union) if union else 0.0
    for s in base_sections - sections:
        reasons.append(f"section '{s}' is missing")
    order_dists = []
    for sec in sections & base_sections:
        seq = [label for s, label in doc["labels"] if s == sec]
        d = _kendall_distance(seq, base["label_order"].get(sec, []))
        order_dists.append(d)
        if d > 0:
            reasons.append(f"labels in '{sec}' are out of their usual order")
    order = 0.5 * section_dist + 0.5 * (max(order_dists) if order_dists else 0.0)

    reasons += vc["relations"]

    def sat(count: int) -> float:
        return min(1.0, count / min(SATURATE, n_present))

    components = {
        "field_set": round(field_set, 4),
        "binding": round(sat(binding), 4),
        "type": round(sat(type_), 4),
        "pattern": round(sat(pattern), 4),
        "relations": round(min(1.0, broken / 2), 4),
        "nulls": round(len(required_missing) / max(len(fields), 1), 4),
        "order": round(order, 4),
    }
    total = sum(WEIGHTS[k] * v for k, v in components.items())
    return DriftScore(round(total, 4), components, reasons, threshold)


def value_checks(doc: Fingerprint, base: Fingerprint) -> dict[str, list]:
    """Checks on the extracted *values* alone, independent of which labels they came from.

    Used by the drift score, and again after a remap patch is applied: a
    patched document is only released if its values pass these checks.
    """
    out: dict[str, list] = {"type": [], "pattern": [], "relations": [], "required": []}
    for name, f in doc["fields"].items():
        b = base["fields"][name]
        if f["null"]:
            if b["null_rate"] < REQUIRED_NULL_RATE:
                out["required"].append(name)
            continue
        top_kind, purity = next(iter(b["kinds"].items()), (None, 0))
        if purity >= KIND_PURITY and f["kind"] != top_kind:
            out["type"].append(f"{name} holds a {f['kind']} value, baseline is {top_kind}")
        if f["kind"] != "text" and b["shapes"].get(f["shape"], 0) < UNSEEN:
            out["pattern"].append(f"{name} value '{f['sample']}' has unseen format {f['shape']}")
        elif f.get("id_pattern") and b.get("id_patterns") and b["id_patterns"].get(f["id_pattern"], 0) < UNSEEN:
            out["pattern"].append(f"{name} value '{f['sample']}' does not follow its identifier format")
    for inv in base.get("invariants", []):
        if violated(inv, doc):
            a, b, *c = inv["fields"]
            out["relations"].append(f"{' + '.join([a, b, *c[:-1]])} no longer equals {c[-1]}" if inv["type"] == "sum"
                                    else f"{a} is now later than {b}")
    return out


def release_issues(doc: Fingerprint, base: Fingerprint) -> list[str]:
    """Why a patched document's values should not be released, if any.

    Dates and amounts are delivered normalized, so a new display format is
    harmless; a wrong kind, a foreign identifier format, a broken invariant or
    an empty required field is not.
    """
    vc = value_checks(doc, base)
    return (vc["type"] + [p for p in vc["pattern"] if "identifier" in p] + vc["relations"]
            + [f"{n} is empty; baseline always has it" for n in vc["required"]])


def calibrate(clean_scores: list[float], margin: float = 0.02, floor: float = 0.04) -> float:
    """Threshold just above what normal documents score.

    Uses the 99.5th percentile of held-out clean documents plus a margin, so a
    rare but legitimate variation (an optional field left out) still passes.
    """
    if len(clean_scores) < 2:
        return floor
    p995 = quantiles(clean_scores, n=200, method="inclusive")[-1]
    return round(max(p995 + margin, floor), 4)
