// Every number on the page comes from the repo: docs/patent/evidence.md, or the
// project's own scorer run on its own corpus (invoice baseline, seed 0).

export const CHAPTERS = [
  ['gist', 'In one minute'],
  ['problem', 'The problem'],
  ['confidence', 'Why confidence fails'],
  ['idea', 'The checkpoint'],
  ['learn', 'Step 1 · Learn'],
  ['score', 'Step 2 · Score'],
  ['gate', 'Step 3 · Gate'],
  ['remap', 'Step 4 · Remap'],
  ['kinds', 'Kinds of drift'],
  ['architecture', 'Architecture'],
  ['stack', 'Tools we used'],
  ['code', 'The code'],
  ['console', 'Review console'],
  ['results', 'Results'],
  ['problems', 'Problems we hit'],
  ['journey', 'How we got here'],
  ['limits', 'Limits'],
  ['glossary', 'Words we use'],
  ['run', 'Run it'],
]

/* ───────── confidence-routing sweep, template extractor, 5-seed mean */
export const SWEEP = [
  { t: '0.80', caught: 42.4, clean: 0, say: 'At 0.80, confidence routing catches less than half of the documents that carry a wrong value.' },
  { t: '0.85', caught: 46.4, clean: 0, say: 'Raising it a little barely helps: the wrong values are still read with high confidence.' },
  { t: '0.90', caught: 70.6, clean: 0, say: 'At 0.90 it catches more, but nearly a third of the wrong documents still get through.' },
  { t: '0.95', caught: 71.9, clean: 0, say: 'It stalls near 72%. The rest are exact matches on a reused label, the extractor\'s most confident reads.' },
  { t: '0.99', caught: 100, clean: 100, say: 'The only setting that catches them all sends every normal document to a person too. That is no filter at all.' },
]

/* ───────── drift score explorer: real scorer output */
export const LIMIT = 0.0407
export const WEIGHTS = [
  ['field_set', 'Label set', 0.25, 'labels present vs. expected'],
  ['binding', 'Label binding', 0.25, 'a field read from a label it never used'],
  ['relations', 'Rules in the values', 0.25, 'learned sums and date order broken'],
  ['type', 'Value kinds', 0.15, 'a date where money belongs'],
  ['pattern', 'Formats & IDs', 0.15, 'a value shape never seen'],
  ['order', 'Section & label order', 0.15, 'sections renamed, lines reordered'],
  ['nulls', 'Missing fields', 0.05, 'a required field came back empty'],
]
export const SCENARIOS = {
  normal: { name: 'Normal invoice', s: 0, c: {}, r: ['nothing unusual: every label, format and rule matches the baseline'] },
  label_reuse: { name: 'Label reuse', s: 0.1481, c: { field_set: 0.0925, relations: 0.5 }, r: ["unseen label 'Taxable Value'", 'subtotal + tax no longer equals total_amount'] },
  relabel_only: { name: 'Relabel', s: 0.1483, c: { field_set: 0.2599, binding: 0.3333 }, r: ["expected label 'Currency' is missing (present in 100% of baseline)", "unseen label 'Curr.'"] },
  reformat: { name: 'Reformat', s: 0.15, c: { pattern: 1 }, r: ["invoice_date value '09 Jul 2026' has unseen format 9 Aa+ 9+", "subtotal value '₹82,952.52' has unseen format ₹9+.9"] },
  move_field: { name: 'Field moved', s: 0.2296, c: { field_set: 0.185, binding: 0.3333, type: 0.3333, pattern: 0.3333 }, r: ["expected label 'Customer ID' is missing", "customer_id was read from 'Customer', a label it is never bound to"] },
  section_redesign: { name: 'Section redesign', s: 0.3015, c: { field_set: 0.3226, binding: 0.3333, type: 0.3333, pattern: 0.3333, order: 0.25 }, r: ["expected label 'Invoice No' is missing (present in 100% of baseline)", "expected label 'PO Number' is missing (present in 81% of baseline)", "unseen label 'Issued On'"] },
  relabel_swap: { name: 'Relabel + swap', s: 0.4514, c: { field_set: 0.3387, binding: 0.6667, type: 0.6667, pattern: 0.6667 }, r: ["expected label 'Customer' is missing", "unseen label 'Account No'"] },
}

/* ───────── eight drift kinds, examples from the injector */
export const KINDS = [
  { k: 'label_reuse', g: 'recycle', name: 'Label reuse', say: 'An old label now holds a different value of the same kind. The hard one.', s: 0.148,
    before: ['Subtotal: 99,190.02', 'Tax: 17,854.20', 'Total: 117,044.22'], after: ['Subtotal: 1,304.23', 'Taxable Value: 99,190.02', 'Tax: 17,854.20'] },
  { k: 'relabel_insert', g: 'plus', name: 'Relabel + insert', say: 'A label is renamed and a new line pushes everything down.', s: 0.264,
    before: ['Invoice No: INV-16328', 'Invoice Date: 2025-11-28', 'Due Date: 2025-12-13'], after: ['Shipping: 420.00', 'Document No: INV-16328', 'Invoice Date: 2025-11-28'] },
  { k: 'relabel_swap', g: 'shuffle', name: 'Relabel + swap', say: 'Two lines trade places and both get new names.', s: 0.451,
    before: ['== Bill To ==', 'Customer: Kavya Iyer', 'Customer ID: C-2542'], after: ['== Bill To ==', 'Account No: C-2542', 'Buyer: Kavya Iyer'] },
  { k: 'section_redesign', g: 'section', name: 'Section redesign', say: 'A whole section is renamed, relabelled and gains a line.', s: 0.302,
    before: ['== Invoice Details ==', 'Invoice No: INV-16328', 'Invoice Date: 2025-11-28'], after: ['== Invoice Info ==', 'Issued On: 2025-11-30', 'Invoice #: INV-16328'] },
  { k: 'move_field', g: 'move', name: 'Field moved', say: 'A field is renamed and moved to another section.', s: 0.230,
    before: ['== Invoice Details ==', 'Invoice No: INV-16328', 'Invoice Date: 2025-11-28'], after: ['== Invoice Details ==', 'Customer Ref: C-2542', 'Invoice No: INV-16328'] },
  { k: 'reformat', g: 'font', name: 'Reformat', say: 'Same labels, but dates and amounts are written differently.', s: 0.150,
    before: ['Invoice Date: 2025-11-28', 'Due Date: 2025-12-13', 'Subtotal: 99,190.02'], after: ['Invoice Date: 28 Nov 2025', 'Due Date: 13 Dec 2025', 'Subtotal: ₹99,190.02'] },
  { k: 'append_extra', g: 'docs', name: 'Extra line', say: 'A new line is added at the end of a section. Often harmless.', s: 0.042,
    before: ['Tax: 17,854.20', 'Total: 117,044.22', 'Currency: INR'], after: ['Total: 117,044.22', 'Currency: INR', 'Round Off: 0.22'] },
  { k: 'relabel_only', g: 'tag', name: 'Relabel', say: 'One label gets a new name. Nothing else moves.', s: 0.148,
    before: ['Tax: 17,854.20', 'Total: 117,044.22', 'Currency: INR'], after: ['Tax: 17,854.20', 'Total: 117,044.22', 'Curr.: INR'] },
]

/* ───────── results (evidence.md §3–§6) */
export const RESULTS = {
  template: [
    ['Drifted documents that deliver a wrong value with no detector', 43.5, 'mute'],
    ['Of those wrong values, share read at confidence ≥ 0.8', 59.8, 'mute'],
    ['Wrong documents caught by confidence routing @ 0.8', 42.4, 'bad'],
    ['Wrong documents caught by drift quarantine', 94.5, 'good'],
    ['High-confidence wrong values caught by drift quarantine', 92.8, 'good'],
    ['Normal documents held by mistake', 0.0, 'good', 'zero'],
  ],
  regex: [
    ['Drifted documents that deliver a wrong value with no detector', 12.4, 'mute'],
    ['Of those wrong values, share read at confidence ≥ 0.8', 100, 'mute'],
    ['Wrong documents caught by confidence routing @ 0.8', 0, 'bad'],
    ['Wrong documents caught by drift quarantine', 80.7, 'good'],
    ['High-confidence wrong values caught by drift quarantine', 80.7, 'good'],
    ['Normal documents held by mistake', 0.0, 'good', 'zero'],
  ],
}
export const ABLATION = [
  ['Everything on', 92.1],
  ['without value rules', 77.6],
  ['without format / ID patterns', 81.1],
  ['without label set', 91.8],
  ['without binding, kind, nulls or order (each)', 92.1],
]

/* ───────── tools */
export const STACK = [
  ['code', 'Python 3.13', 'The whole mechanism: corpus, extractors, fingerprint, scorer, gate, remap and the measuring scripts.', 'backend/'],
  ['bolt', 'FastAPI + Uvicorn', 'The web API the console talks to: send documents, list the queue, ask for a remap, decide.', 'app/main.py · drift/api.py'],
  ['db', 'SQLite + SQLAlchemy', 'One file holds baselines, documents, proposals, downstream records and the audit trail. No database server.', 'data/tdq.sqlite3'],
  ['tag', 'Pydantic', 'Describes the shape of the model\'s answer, and builds a new, narrower shape for every document.', 'remap.constrained_output'],
  ['loop', 'LangGraph', 'Runs the small propose → validate → retry loop for the remap, and stops after three tries.', 'remap.build_graph'],
  ['spark', 'Ollama · qwen2.5:7b', 'A free model running locally that proposes remaps. Nothing leaves the laptop, nothing is billed.', 'TDQ_LLM_PROVIDER=ollama'],
  ['shuffle', 'llama3.1:8b', 'A model from another family that played "the supplier" and redesigned 45 documents for the independent test.', 'scripts/independent.py'],
  ['link', 'OpenRouter :free', 'Optional backup provider. The code refuses any model name that doesn\'t end in :free.', 'ChatLLM'],
  ['check', 'pytest', '70 tests that pin every promise: held documents can\'t be delivered, patches are one-off, no geometry.', 'backend/tests/'],
  ['section', 'React 19 + Vite', 'The review console where a person works the quarantine queue, and this page too.', 'ui/ · site/'],
  ['wand', 'GSAP + Lenis', 'Smooth scrolling, scroll-driven scenes and every animation on this page.', 'site/src/'],
  ['doc', 'SVG + headless Chrome', 'The patent drawings, written by hand as SVG and rendered to high-resolution PNG.', 'docs/patent/drawings/'],
]

/* ───────── code walk */
export const CODE = [
  {
    id: 'learn', tab: 'Find the rules', file: 'backend/app/drift/fingerprint.py',
    src: `def learn_invariants(prints, kinds):
    """Relations between field values that hold in at least
    99% of the corpus. Discovered, not declared."""
    found = []
    money = [n for n, k in kinds.items() if k == "money"]
    for a, b in combinations(money, 2):
        for c in money:
            if c in (a, b):
                continue
            rows = [(x, y, z) for fp in prints
                    if None not in (x := _num(fp, a),
                                    y := _num(fp, b),
                                    z := _num(fp, c))]
            if (len(rows) >= INVARIANT_SUPPORT and
                    sum(sum_holds(*r) for r in rows) / len(rows)
                    >= INVARIANT_HOLD):
                found.append({"type": "sum", "fields": [a, b, c]})
    dates = [n for n, k in kinds.items() if k == "date"]
    for a, b in permutations(dates, 2):
        ...  # keep "a never after b" if it holds 99% of the time
    return found`,
    notes: [
      [[1, 3], 'Nobody tells the system that subtotal + tax = total. It finds out by looking.'],
      [[5, 9], 'Every pair of money fields is tried against every third money field.'],
      [[10, 13], 'Only documents where all three values are present count.'],
      [[14, 17], 'Kept only with at least 20 documents (INVARIANT_SUPPORT) and a 99% hit rate (INVARIANT_HOLD).'],
      [[18, 20], 'Dates get the same treatment: which one always comes first.'],
    ],
  },
  {
    id: 'score', tab: 'Score the drift', file: 'backend/app/drift/scorer.py',
    src: `WEIGHTS = {
    "field_set": 0.25,  # labels present vs. expected
    "binding": 0.25,    # field read from a label it never used
    "type": 0.15,       # value kind differs from the learned kind
    "pattern": 0.15,    # value format never seen for that field
    "nulls": 0.05,      # fields missing that are almost always present
    "order": 0.15,      # section set and label ordering
    "relations": 0.25,  # learned value invariants this document breaks
}
SATURATE = 3

total = sum(WEIGHTS[k] * v for k, v in components.items())

def calibrate(clean_scores, margin=0.02, floor=0.04):
    """Threshold just above what normal documents score."""
    p995 = quantiles(clean_scores, n=200, method="inclusive")[-1]
    return round(max(p995 + margin, floor), 4)`,
    notes: [
      [[1, 9], 'Seven checks, each from 0 to 1. Label-level checks and the value rules weigh most.'],
      [[10, 10], 'Three problems already count as "fully drifted", so a big template can\'t dilute one bad field.'],
      [[12, 12], 'The drift score is just the weighted sum. Easy to explain to a reviewer.'],
      [[14, 17], 'The limit is learned: the 99.5th percentile of held-out normal documents, plus 0.02, at least 0.04.'],
    ],
  },
  {
    id: 'gate', tab: 'Hold the line', file: 'backend/app/drift/gate.py',
    src: `def ingest(self, doc_type, text, source_ref=None):
    doc, ex, drift = self._screen(doc_type, text, source_ref)
    if drift.drifted:
        self._hold(doc, "drift", drift)
    else:
        self._deliver(doc, ex.values(), via="pass")
    self.s.commit()
    return doc

def _deliver(self, doc, values, via):
    if doc.state not in DELIVERABLE:
        raise QuarantineViolation(
            f"document {doc.id} is {doc.state.value}; "
            "it cannot be delivered")
    self.s.add(DownstreamRecord(document_id=doc.id,
                                values=values, via=via))
    self._audit(doc.id, "delivered", {"via": via})`,
    notes: [
      [[2, 2], 'Extract, fingerprint and score: all inside _screen.'],
      [[3, 6], 'Over the limit, the document is held. No middle lane, no "low priority".'],
      [[10, 14], 'The one and only door to downstream checks the state, and refuses loudly.'],
      [[15, 17], 'Every delivery is recorded in the audit trail, with how it got there.'],
    ],
  },
  {
    id: 'remap', tab: 'Only real labels', file: 'backend/app/drift/remap.py',
    src: `def constrained_output(ctx):
    """RemapOutput narrowed to this document: \`field\` must be a
    template field and \`label\` one of the labels observed in
    this document (or null)."""
    fields = tuple(dict.fromkeys(s["field"] for s in ctx.schema))
    labels = tuple(dict.fromkeys(o["label"] for o in ctx.observed))
    mapping = create_model(
        "FieldMapping",
        field=(Literal[fields], Field(...)),
        label=(Optional[Literal[labels]], Field(...)),
        confidence=(float, Field(ge=0, le=1)),
        reason=(str, Field(...)),
    )
    return create_model("RemapOutput",
                        mappings=(list[mapping], ...),
                        summary=(str, Field(...)))`,
    notes: [
      [[1, 4], 'A new answer format is built for every held document.'],
      [[5, 6], 'The allowed fields come from the baseline. The allowed labels come from this page only.'],
      [[9, 10], 'Literal[...] means the model can only pick from the list. It cannot invent "Grand Total".'],
      [[11, 12], 'It must also say how sure it is and why, in one sentence the reviewer reads.'],
    ],
  },
  {
    id: 'release', tab: 'Check before release', file: 'backend/app/drift/gate.py · decide()',
    src: `patch = {name: m.get("label") for name, m in proposal.mapping.items()}
if action == "edit":
    patch.update(edits or {})

ex = extract(doc.text, doc.doc_type, patch=patch)
issues = release_issues(fingerprint(ex), self.baseline(doc.doc_type).fingerprint)
if issues and not (override and note):
    self._audit(doc.id, "release_blocked", {"issues": issues})
    raise ReleaseBlocked(issues)

doc.patch = patch          # stored on THIS document only
doc.state = DocState.RELEASED
self._deliver(doc, ex.values(), via="release")`,
    notes: [
      [[1, 3], 'The approved mapping becomes a patch. Reviewer edits win.'],
      [[5, 6], 'Read the document again with the patch, and run the value checks.'],
      [[7, 9], 'Any broken rule blocks release. Only a written override note gets past, and it is audited.'],
      [[11, 13], 'The patch lives on this one document. Nothing looks it up again.'],
    ],
  },
]

/* ───────── problems we hit */
export const PROBLEMS = [
  ['eye', 'design', 'The first detector only caught the easy cases',
    'Renamed labels were easy to spot, but those also lowered the extractor\'s confidence. The dangerous case, a familiar label that now means something else, slipped past everything.',
    'We added a label_reuse scenario to reproduce it, then taught the baseline to discover value rules (sums, date order) and exact ID formats. That is what catches it now.'],
  ['spark', 'cost', 'The remap model cost money',
    'The first version called a paid API for remap proposals. For a college project and a patent proof of concept we wanted zero spend.',
    'We moved to OpenRouter, then made a local Ollama model the default. The client speaks to any OpenAI-compatible endpoint and refuses non-:free OpenRouter models in code.'],
  ['warn', 'ai', 'The model made up labels',
    'A 7B model sometimes answered "Grand Total" when the page said "Amount Due", forgot a field, or used one label twice.',
    'A per-document answer schema where the label must be one on that page, plus validate-and-retry in LangGraph. 0 answers failed the schema, about 1.2 tries on average.'],
  ['x', 'safety', 'An approved remap could still be wrong',
    'A tired reviewer clicking Approve on a wrong proposal would push a wrong value downstream, the exact thing we exist to stop.',
    'Release verification: patched values must pass the same learned rules. Overrides need a written note and are audited. 17 of 17 wrong proposals blocked.'],
  ['gauge', 'tuning', 'Where do you put the limit?',
    'Too low and every empty optional field raises a false alarm. Too high and real drift walks through.',
    'Calibrate on normal documents the baseline never saw: 99.5th percentile + 0.02, never below 0.04. False quarantines went to 0% in every seed.'],
  ['docs', 'design', 'The siblings of a drifted document',
    'In a batch from one source, siblings of a drifted document sometimes scored just under the limit and went through, though they likely shared the new layout.',
    'Batch quarantine: one drifted document holds its batch. Siblings get their own hold reason and a one-click release, and are refused a remap.'],
  ['flask', 'evidence', '"You wrote both the test and the detector"',
    'Our drift injector and our detector came from the same people, so good numbers might just mean we tested what we built for.',
    'An independent corpus written by an AI from another model family that never saw the detector, mechanically checked. We also say plainly what it does not prove.'],
  ['box', 'setup', 'Too much to install',
    'The first backend expected Postgres and a database URL. Painful on a teammate\'s laptop.',
    'SQLite only, one file in data/. And manual proposals, so the console works with no model running at all.'],
  ['layers', 'patent', 'Staying clear of prior art',
    'The search found layout-geometry drift detection, confidence routing and template regeneration. Drifting into any of them would sink novelty.',
    'Four hard rules, backed by tests: no geometry in the fingerprint, patches never reused, a real gate. Plus an ablation that shows which parts carry the claim.'],
  ['code', 'front-end', 'Small things that broke pages',
    'On the old docs site a class name (.doc) clashed with the layout and crushed its width; a gauge number disagreed with its needle; the dev server died when the Python environment vanished.',
    'Prefixed class names, a needle that is the source of its number, a recreated .venv, and finally this page, rebuilt in React with those lessons.'],
]

export const JOURNEY = [
  ['23 Sep', 'Backend, in one long day', 'Corpus and drift injector, template extractor, fingerprints, scorer, gate, LLM remap with human approval, API and the first numbers. Then: OpenRouter instead of a paid SDK, SQLite only, label reuse, release verification, free local models, the constrained schema, batch quarantine, the regex extractor and the evidence scripts.'],
  ['23 Sep', 'Patent papers', 'Prior-art analysis, draft specification and claims, figures, and the evidence write-up with local-model and independent-corpus results.'],
  ['23 Sep', 'Review console', 'The temporary progress dashboard is replaced by the real console: queue, document view, remap review, baselines, downstream.'],
  ['30 Sep', 'Look and feel', 'An explainer site, the console restyled with pill navigation and serif headings, a docs site, the bracket logo and an animated hero.'],
  ['Oct', 'Filing prep', 'Plain-text patent draft, a prior-art table, a shorter detailed description and three drawings for an Indian filing.'],
  ['10 Oct', 'This page', 'Everything again, in plain words, as a React app with motion.'],
]

export const LIMITS = [
  ['doc', 'Synthetic documents.', 'Documents are text in "Label: value" form, not scans. The idea works on extraction output, so OCR is out of scope, but a pilot on one real supplier\'s real layout change would be worth more than any extra synthetic number.'],
  ['lock', 'It holds harmless changes too.', 'About 70% of layout changes that caused no wrong value are still held. Usually one click on a correct proposal, but still someone\'s time.'],
  ['warn', 'The last 2.4%.', 'A reused date or count label whose new value has the same format, a plausible size and the right order. Nothing at the text level tells it apart.'],
  ['flask', 'Small samples for the AI part.', '30 and 41 documents, one seed, one model. Enough to show the safety property, not to rank models.'],
]

export const GLOSSARY = [
  ['Template', 'The fixed layout one supplier uses for one kind of document.'],
  ['Extractor', 'The software that reads a document and pulls out the values. We don\'t change it.'],
  ['Label', 'The words next to a value, like "Total" or "Invoice No".'],
  ['Field', 'What the downstream system wants, like total_amount. A field is read from a label.'],
  ['Baseline', 'The learned fingerprint of a template on a normal day.'],
  ['Drift', 'How far a document\'s structure has moved from its baseline.'],
  ['Invariant', 'A rule the values always obey, like subtotal + tax = total. Found by the code, not typed in.'],
  ['Silent wrong value', 'A wrong value that goes through with no error, usually with high confidence.'],
  ['Confidence routing', 'The usual approach: send unsure reads to a person. It misses confident mistakes.'],
  ['Quarantine', 'The held state. Nothing in it can reach downstream.'],
  ['Remap', 'A new field → label mapping for one held document.'],
  ['Patch', 'An approved remap, stored on that document only and never reused.'],
  ['Release verification', 'The re-check of patched values before anything is delivered.'],
  ['Downstream', 'Wherever the values go next: accounting, an ERP, a database.'],
]

export const RUN = [
  ['Python side', ['python3 -m venv .venv', '.venv/bin/pip install -r requirements.txt']],
  ['A free local model (optional)', ['ollama pull qwen2.5:7b', 'ollama serve'], 'Without it, reviewers map fields by hand. The same checks apply.'],
  ['API and console', ['npm --prefix ui install', './scripts/dev.sh'], 'API on :8000, console on localhost:5173.'],
  ['Tests and numbers', ['.venv/bin/pytest', 'scripts/evidence.py', 'scripts/eval_remap.py --n 10']],
  ['This page', ['npm --prefix site install', 'npm --prefix site run dev'], 'On localhost:5174.'],
]
