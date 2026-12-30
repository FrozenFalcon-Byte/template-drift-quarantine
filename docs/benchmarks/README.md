# Benchmarks: what each part of the product adds

The product is three parts on top of an ordinary extractor: **detection** (a
fingerprint of each template and a drift score per document), a **hard gate**
(a document over the limit is held; nothing from it is delivered), and a
**one-off remap** (a model proposes a patch for that one document; release
checks and a reviewer decide). Every configuration below sees the same
documents and is measured on the same two numbers, per 1,000 documents
arriving after a supplier changed its layout:

- **Wrong in database**: documents delivered with at least one wrong value. The damage.
- **By hand**: documents a person keys in or corrects by hand. The cost.

Regenerate everything with `.venv/bin/python scripts/benchmark_charts.py`.
Local only: confidential before patent filing.

## 1. The parts, added one at a time

![The parts added one at a time](1-three-parts.png)

| Configuration | Wrong in database | By hand | AI fix approved in one click |
|---|---|---|---|
| extractor alone | 435 | 0 | - |
| + detection (flag only) | 435 | 868 | - |
| + hard gate | 24 | 868 | - |
| + one-off remap (full product) | 24 | 347 | 521 |
| confidence routing < 0.8 (reference) | 251 | 364 | - |

- **Detection alone changes nothing downstream.** Flagging after delivery means
  the wrong values are already in the database; it only adds clean-up work.
- **The hard gate stops the damage** (435 → 24), but on its own every held
  document is keyed in by hand (868).
- **The one-off remap gives most of that work back**: 60% of held documents get a
  correct fix approved with one click, and the damage stays at 24
  because wrong fixes are blocked by the release checks.
- **Against confidence routing**, the usual approach: 251 vs 24 wrong
  (10x fewer), 364 vs 347 by hand.
- Normal documents held by the gate: 0.0%.

## 2. Errors against work

![Errors against work](2-errors-vs-work.png)

Each configuration as one point. Only all three parts together are low on both.
With the fix rate measured on independent vendor redesigns (88%), hand work
falls further, to 106 per 1,000.

## 3. By kind of layout change

![By kind of layout change](3-per-change-type.png)

| Change | Extractor alone | Confidence routing | Full product |
|---|---|---|---|
| Labels swapped | 1000 | 425 | 0 |
| Old label reused for another value | 1000 | 993 | 193 |
| Label inserted | 979 | 352 | 0 |
| Section redesigned | 311 | 140 | 0 |
| Field moved | 70 | 36 | 0 |
| Label renamed | 69 | 35 | 0 |
| Extra field appended | 44 | 26 | 0 |
| Value reformatted | 0 | 0 | 0 |

Wrong values in the database per 1,000 documents of each kind. A reformatted
value (a new date format, say) never misleads the extractor, so it is left out
of the chart. An old label
reused for a different value is the case confidence routing cannot see: the
extractor reads it at full confidence.

## 4. The one-off remap on its own

![AI fix outcomes](4-ai-fix-outcomes.png)

| Corpus | Correct, approved | Wrong, blocked by checks | Wrong, released |
|---|---|---|---|
| synthetic drift (n=30) | 60% | 40% | 0% |
| independent redesigns (n=41) | 88% | 12% | 0% |

## 5. Real-looking sample sets

![Real-looking samples](5-real-samples.png)

Four Indian GST layouts (`scripts/make_samples.py`): a Tally e-invoice, a
purchase order, an IT service invoice with IGST, and a thermal counter
receipt. A template is learned from 12 normal files per set (PDFs, scans and
phone photos), then six documents are checked: one unchanged, one unchanged
scan, and four changed layouts. Not as expected: Surabhi Hardwares tax invoices / 05-fields-moved.

## Method and caveats

- Documents: template extractor on the synthetic harness
  (`backend/app/drift/experiment.py`), seeds 0-4, invoice / purchase order /
  utility bill, 700 drifted and 500 normal documents per type and seed. The
  per-document loop is checked against the harness by an assert.
- Remap rates are measured with qwen2.5:7b against ground truth on held
  documents (n=30 synthetic, n=41 independent), and applied to the held
  documents above; they are the smallest sample here.
- "Confidence routing" sends a document to review when any field's confidence
  is under 0.8 or a required field is empty.
- The corpus, the extractor's confidences and the detector were written by the
  same team, so these are upper bounds until run on real vendor changes.
