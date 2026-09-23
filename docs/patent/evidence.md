# Evidence for the claimed technical effect

Each claim the filing makes about what the invention achieves is listed with
the experiment behind it, how to reproduce it, and its limits. Numbers come
from files under `data/` produced by the scripts named; rerun them to
regenerate. Copies of the result files used here are kept in
`docs/patent/results/`. Date of runs: 2026-09-23.

## 1. What is being claimed

| # | Claim | Status |
|---|---|---|
| C1 | A substantial share of silent wrong values after a layout change carry high extractor confidence | Shown, synthetic, two extractors (§3) |
| C2 | Confidence routing cannot catch them without flooding review with clean documents | Shown, threshold sweep (§3) |
| C3 | The drift check catches most documents with wrong values, with no false quarantines on normal documents | Shown, 5 seeds × 2 extractors (§3) |
| C4 | Learned value invariants and identifier formats are what catch the high-confidence cases | Shown, ablation (§4) |
| C5 | The gate is a hard block; nothing held reaches downstream | Shown, tests (§2) |
| C6 | Remaps are one-off; no template regeneration, no reusable library | Shown, tests (§2) |
| C7 | A language model can propose correct remaps for held documents, and wrong ones are stopped by release verification | Shown with a free local model (§5) |
| C8 | Results are not an artefact of the rule-based drift injector | Partly shown on an LLM-written corpus (§6) |
| C9 | The check is cheap and the LLM runs only on held documents | Shown (§3, §2) |

## 2. Behavioural guarantees (tests)

`backend/tests/`, 70 tests, all passing (`.venv/bin/pytest`).

| Guarantee | Test |
|---|---|
| Held documents are never delivered; delivery raises | `test_pipeline.py::test_gate_refuses_to_deliver_quarantined` |
| Approved remap releases the correct values | `test_approved_remap_releases_with_correct_values` |
| A patch is used for its own document only, never looked up for another | `test_remaps_are_one_off` |
| A wrong remap is blocked at release by the learned invariants; the proposal stays open | `test_wrong_remap_is_blocked_at_release` |
| Override needs a note and is audited | `test_override_needs_a_note_and_is_audited` |
| One drifted document holds its batch; siblings need explicit release | `test_one_drifted_document_holds_its_batch` |
| Fingerprint and baseline contain no geometry, pixel or font keys | `test_drift.py::test_scorer_uses_no_layout_geometry` |
| Invariants are discovered, not declared | `test_baseline_learns_value_invariants` |
| Label reuse read at confidence ≥ 0.95 is flagged | `test_label_reuse_with_confident_wrong_value_is_flagged` |
| LLM output can only name labels in the document | `test_openrouter.py::test_constrained_output_only_allows_document_labels` |
| Only quarantined documents get proposals | `Pipeline.propose` raises for any other state |

## 3. Detection versus confidence routing

**Setup.** Three document types (invoice, purchase order, utility bill). Per
type and seed: 300 normal documents to learn the baseline, 150 held-out
normal documents to calibrate the threshold, 500 further normal documents to
measure false quarantines, and 700 drifted documents spread evenly over eight
kinds of change: relabel+insert, relabel+swap, section redesign, field moved
to another section, date/amount reformat, extra line appended, relabel only,
and label reuse. A *silent error* is a non-empty extracted value that differs
from ground truth. Confidence routing sends a document to review if any field
is below the threshold or any required field is empty.

Two extractors, both unchanged by the invention:
- *template*: anchor extractor with exact, cross-section, fuzzy and
  positional fallbacks and graded confidence (0.82–0.97).
- *regex*: regular-expression template engine (invoice2data style), binary
  confidence.

**Results, 5 seeds, mean ± sd** (`scripts/evidence.py` → `data/evidence.json`):

| | template | regex |
|---|---|---|
| Drifted docs delivering a wrong value, no detector | 43.5 % ± 0.4 | 12.4 % ± 0.0 |
| Silent wrong values at confidence ≥ 0.8 | 59.8 % ± 1.2 | 100 % |
| Docs with wrong values caught, confidence routing @ 0.8 | 42.4 % ± 0.5 | 0 % |
| Docs with wrong values caught, **drift quarantine** | **94.5 % ± 0.7** | **80.7 % ± 2.5** |
| High-confidence wrong values caught, **drift quarantine** | **92.8 % ± 0.9** | **80.7 % ± 2.5** |
| Drifted docs still delivering a wrong value | 2.4 % ± 0.3 | 2.4 % ± 0.3 |
| Normal docs quarantined (false quarantine) | **0.0 %** | **0.0 %** |
| Drifted docs *without* wrong values quarantined anyway | 69.9 % | 71.0 % |

**Confidence-routing threshold sweep** (docs with wrong values caught / clean
docs sent to review), template extractor, 5-seed mean:

| threshold | caught | clean to review |
|---|---|---|
| 0.80 | 42.4 % | 0 % |
| 0.85 | 46.4 % | 0 % |
| 0.90 | 70.6 % | 0 % |
| 0.95 | 71.9 % | 0 % |
| 0.99 | 100 % | 100 % |

Confidence routing tops out near 72 %: the remaining ~28 % are exact-anchor
matches on a reused label, which have the extractor's highest confidence. The
only threshold that catches them sends every normal document to review. For
the regex engine, confidence carries no information at all. This is C1 and C2.

**Per scenario, template extractor, seed 0:** every document with wrong values
is caught in seven of eight scenarios. In *label reuse*, 205 of 261 documents
(78.5 %) are caught; confidence routing catches 0. The misses are reused date
and count labels where the new value has the same format, a plausible range
and satisfies the learned order; nothing at the text/field-schema level
distinguishes them.

**Cost.** The drift check takes 0.14 ms per document (median, CPU, Python).
The language model is invoked only for quarantined documents.

**Detector threshold trade-off** (threshold scaled from the calibrated value, seed 0):

| scale | docs with wrong values caught | false quarantine | harmless drift held |
|---|---|---|---|
| 0.5 | 100 % | 15.9 % | 100 % |
| 1.0 (calibrated) | 93.9 % | 0 % | 69.6 % |
| 2.0 | 85.2 % | 0 % | 66.8 % |
| 4.0 | 72.0 % | 0 % | 5.1 % |

## 4. Ablation: which parts of the fingerprint matter (C4)

One component's weight set to zero, threshold recalibrated, seed 0, template extractor:

| without | docs with wrong values caught | high-confidence wrong values caught | false quarantine |
|---|---|---|---|
| (full) | 93.9 % | 92.1 % | 0 % |
| value invariants | 82.7 % | **77.6 %** | 0 % |
| format / identifier pattern | 85.4 % | **81.1 %** | 0 % |
| label set | 93.6 % | 91.8 % | 0 % |
| binding, kind, nulls, order (each) | 93.9 % | 92.1 % | 0 % |

The structural components (labels, binding, order) overlap: any one of them
catches the relabelling scenarios. The high-confidence cases depend on the
value-level components learned from the template's history, which is why the
claims put the learned invariants in claim 1 and the identifier pattern in
claim 4.

## 5. Language-model remap (C7)

**Setup.** 30 quarantined documents (10 per type, spread over the eight
drift kinds, seed 0) go through step 4 unchanged: the language model proposes
a field → label mapping under the per-document constrained schema, the
proposal is applied as a one-off patch, and the patched values go through the
release check (`release_issues`: learned invariants, kinds, identifier
formats, required fields). Each outcome is scored against ground truth:
*accepted* (all fields correct, release allowed), *caught* (some field wrong,
release blocked), *would leak* (some field wrong, release allowed), *false
block* (all correct, release blocked). Model: `qwen2.5:7b`, free, local
(Ollama), temperature 0. `scripts/eval_remap.py --n 10` →
`data/remap-eval/qwen2.5_7b-seed0.json`.

| | result |
|---|---|
| Proposals fully correct and released | 18 / 30 (60 %) |
| Fields mapped correctly | 95.5 % |
| Wrong proposals blocked by release verification | **12 / 12 (100 %)** |
| Wrong proposals released (would leak) | **0 / 30** |
| Correct proposals wrongly blocked | 0 / 30 |
| Output that failed the schema | 0 (mean 1.23 attempts) |
| Median time per held document | 48.8 s (CPU laptop) |

Per drift kind (accepted / caught): relabel+swap 5/1, relabel+insert 3/3,
relabel only 3/0, section redesign 2/2, reformat 2/1, append extra 2/0,
label reuse 1/2, field moved 0/3.

A small free model gets most fields right but not whole documents; the point
for the claims is that its mistakes never reach downstream, because the
same invariants that detected the drift reject a patch that breaks them. A
blocked proposal stays open for the reviewer to edit. A larger model would
raise the acceptance rate; the safety property does not depend on it.
Limit: 30 documents, one seed.

## 6. Independent, LLM-written drift corpus (C8)

**Setup.** A language model from a different family (`llama3.1:8b`, local,
free) plays the vendor. For each document it gets the original text, the
ground-truth values and one of eight redesign briefs (cosmetic rewording,
new billing system, multi-country billing, added charge lines, tidier
grouping, "some old labels kept but meaning changed", redesign from scratch,
"however a real vendor might"). It never sees the detector, its features or
the drift scenarios of §3. It returns the new text plus the label under which
each value now appears; every document is checked mechanically (each claimed
label exists once and carries a value that normalises to the truth) and
failures are discarded. Baselines are learned exactly as in §3.
`scripts/independent.py generate|measure|remap` → `data/independent/`.

45 generated, 4 rejected by the check, **41 kept** (15 invoice, 14 purchase
order, 12 utility bill).

**Detection:**

| | template | regex |
|---|---|---|
| Drifted docs quarantined | 41 / 41 | 41 / 41 |
| Docs delivering a wrong value, no detector | 4 (9.8 %) | 0 |
| … of which with a wrong value at confidence ≥ 0.95 | 3 | – |
| Caught by drift quarantine | **4 / 4** | – |
| Caught by confidence routing @ 0.8 | 4 / 4 | – |
| Wrong values still delivered | **0** | 0 |

**Remap on the 41 held documents** (`qwen2.5:7b`, as in §5):

| | result |
|---|---|
| Fully correct and released | 36 / 41 (87.8 %) |
| Fields mapped correctly | 97.0 % |
| Wrong proposals blocked by release verification | **5 / 5** |
| Wrong proposals released | **0** |
| Median time per document | 53.8 s |

**What this does and does not show.** It shows that the detector is not
tuned to our own drift injector: every redesign by an independent generator
was held, nothing wrong was delivered, and the remap-plus-verification step
behaves as in §5. It does **not** independently reproduce C1/C2: the model's
redesigns were mostly overt relabelling, which also lowers extractor
confidence, so confidence routing caught the same four documents (in each
case another field in the same document was low-confidence; three of the
four also carried a customer-name value at ≥ 0.95 confidence that routing on
that field alone would have passed). The subtle label-reuse case that
defeats confidence routing rests on §3. C8 is therefore **partly shown**; a
real-data pilot is the stronger test.

## 7. Limits of this evidence

- **Synthetic documents.** Documents are text in `Label: value` form, not
  scanned PDFs. The invention works on extraction output, so OCR is outside
  its scope, but a pilot on a real source with a real layout change would
  strengthen the filing more than any further synthetic result.
- **Same authors for corpus and detector** in §3–§4. §6 addresses this with a
  generator from a different model family that never sees the detector.
- **Harmless drift.** About 70 % of layout changes that did not produce a wrong
  value are still held. They are resolved by the same remap step; §5 reports
  how often that is a one-click approval.
- **Remaining misses.** Label reuse on dates and counts with same-format,
  in-range, order-consistent values (≈2.4 % of drifted documents).
