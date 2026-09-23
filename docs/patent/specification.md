# DRAFT — Complete Specification (for review by a registered patent agent)

> Working draft prepared from the reference implementation in this repository.
> Not legal advice. Before filing: have a registered Indian patent agent review
> scope, wording and Section 3(k) framing; keep this repository private and
> file (at least a provisional application) **before any public disclosure**
> such as a public GitHub repository, a talk, a paper or a demo.

---

**FORM 2 — THE PATENTS ACT, 1970 (39 of 1970) & THE PATENTS RULES, 2003**

**COMPLETE SPECIFICATION** (See Section 10 and Rule 13)

**1. TITLE OF THE INVENTION**

System and method for quarantining template-extracted documents on
field-schema drift and releasing them through a verified, document-scoped
language-model remap.

**2. APPLICANT(S)**

[Name, nationality, address — to be completed]

**PREAMBLE**

The following specification particularly describes the invention and the
manner in which it is to be performed.

---

## FIELD OF THE INVENTION

[001] The invention relates to automated document data-extraction pipelines,
and in particular to detecting, from the extraction output of a template-based
extractor, that a document's layout has drifted from the template the
extractor was built for; preventing the resulting incorrect data from
reaching downstream computer systems; and restoring correct extraction for the
affected document without regenerating the template.

## BACKGROUND OF THE INVENTION

[002] Enterprises extract structured data from recurring semi-structured
documents such as invoices, purchase orders, utility bills and compliance
forms. Template-based extractors bind each target field to an anchor, for
example a label such as "Total", a section and a position, learned or
configured once per document source.

[003] When a source changes its layout, the extractor does not fail. It keeps
applying the old bindings. Where an anchor still matches, it returns whatever
value now sits there. A common case is label reuse: a vendor keeps the label
"Total" for the pre-tax figure and moves the payable amount to a new label
"Amount Due". The extractor then reads "Total" exactly as before, reports its
highest confidence, and delivers a plausible but wrong amount to an ERP or
ledger.

[004] The prevailing safeguard is confidence-based review: fields below a
confidence threshold are routed to a person. Confidence expresses how
certainly a value was located, not whether the layout still means what the
template assumes. An exact anchor match on a reused label is, by construction,
a maximum-confidence match. Such errors pass confidence review regardless of
threshold. Regex-template engines, which report no graded confidence at all,
pass every such error.

[005] Known approaches do not close this gap. Visual layout fingerprinting
(for example layout hashes of edge-density grids, or pixel-level clustering of
unmatched pages) detects that a page looks different and responds by
creating a new template or layout; it does not detect a changed meaning under
an unchanged label, and template generation is itself the response the
present invention avoids. Cross-field validation rules for extracted data
exist, but are declared by administrators per document type and are used to
validate values, not to detect that a template has drifted. Schema-drift
handling in data pipelines operates on database records whose columns are
already bound, applies stored transformation rules automatically, and reuses
them. Language models have been used to propose correspondences between two
relational schemas for a person to verify, but not to repair the field
bindings of a single held document with a check of the result before release.

[006] There is therefore a need for a technical mechanism that (a) detects,
from the extractor's own output, that a document no longer fits its template,
including when every anchor still matches; (b) physically prevents that
document's values from reaching downstream systems; and (c) restores correct
extraction of that document without regenerating the template and without
accumulating mappings that could silently apply to other documents.

## OBJECTS OF THE INVENTION

[007] An object of the invention is to prevent high-confidence incorrect
values produced by a template-based extractor after a layout change from
propagating into downstream systems.

[008] Another object is to detect such layout changes from text and
field-schema signals of the extraction output, without image, pixel,
bounding-box or font features.

[009] Another object is to learn, rather than require an administrator to
declare, relations between field values that characterise a template, and to
use them both to detect drift and to verify any repair before release.

[010] Another object is to repair extraction for a held document with a
language-model proposal that can only refer to labels present in that
document, approved by a person, applied to that document alone, and verified
against the learned relations before release.

## SUMMARY OF THE INVENTION

[011] In one aspect, a computer-implemented method comprises: learning, for a
document type, a structural baseline from the extraction output of a plurality
of reference documents, the baseline comprising a label vocabulary, per-field
label bindings, value kinds and formats, null rates, section and label
ordering, and a set of value invariants discovered from the extraction output,
each invariant being a relation among values of two or more fields that holds
in at least a predetermined fraction of the reference documents; for an
incoming document, computing a fingerprint of its extraction output and a
drift score against the baseline, the drift score including a component for
violated invariants; on the drift score exceeding a calibrated threshold,
setting the document to a quarantined state that a delivery component refuses
to deliver downstream; generating, with a language model, a proposed mapping
from each template field to a label observed in the quarantined document;
receiving approval of the mapping from a reviewer; re-extracting the document
using the approved mapping as a patch scoped to that document; verifying the
re-extracted values against the value invariants and value checks of the same
baseline; and only on successful verification, setting the document to a
released state and delivering its values downstream; wherein neither the
extraction template nor the baseline is modified and the patch is not applied
to any other document.

[012] The invention thereby turns a failure that confidence review cannot
observe into a blocking state change, and ensures that the repair itself
cannot release values that contradict what the template's own history says
must hold.

## BRIEF DESCRIPTION OF THE DRAWINGS

[013] FIG. 1 is a block diagram of the system (`drawings/fig1-system.svg`).
FIG. 2 is a flow chart of the method (`drawings/fig2-method.svg`).
FIG. 3 is a state diagram of a document (`drawings/fig3-states.svg`).

## DETAILED DESCRIPTION OF THE INVENTION

### System overview (FIG. 1)

[014] The system (100) sits between a template-based extractor (110) and one
or more downstream systems (180). It comprises a baseline learner (120), a
drift scorer (130), a quarantine gate (140) with a delivery component (145)
that is the sole writer to the downstream store, a remap proposer (150) using a
language model (155), a review interface (160), and a release verifier (170).
An audit store (190) records every state change.

[015] The extractor (110) is any template-based extractor that, for each
template field, returns a value and the label, section and position it was
read from. Two embodiments were implemented: an anchor extractor with exact,
cross-section, fuzzy and positional fallbacks that reports graded confidence,
and a regular-expression template engine that reports a binary match.

### Step 1 — Baseline learning (120)

[016] Reference documents of one document type are extracted. A fingerprint
is computed per document from the extraction output and the document's
labelled lines: (i) the set of labels and sections present; (ii) for each
template field, the label, section and position it was read from; (iii) the
value's kind (date, money, integer, identifier, code, text); (iv) its format
shape, with digit-run lengths folded so magnitude does not change the shape;
(v) for identifiers, an exact pattern keeping letters and replacing each digit
by a placeholder (for example "INV-99999"); (vi) whether the field is empty;
and (vii) the normalised value.

[017] The baseline aggregates these into label frequencies, per-field label,
kind, shape and identifier-pattern distributions, null rates, section order and
per-section label order.

[018] **Value invariants.** The learner tests candidate relations over the
normalised values of the reference documents and keeps those holding in at
least a predetermined fraction (in the embodiment 99 %) of the documents in
which all fields involved are present, with at least a minimum support (in the
embodiment 20 documents). In the embodiment the candidate families are
additive relations among monetary fields (a + b = c within a tolerance of the
larger of 0.02 or 0.5 % of c) and order relations among date fields (a ≤ b,
kept only if a < b in at least half the documents). Other families, such as
ratios (tax = rate × base) or containment, can be added. No invariant is
declared by a person; for an invoice template the learner discovers, for
example, subtotal + tax = total and invoice_date ≤ due_date.

[019] A threshold is calibrated on a held-out portion of the reference
documents as the 99.5th percentile of their drift scores plus a margin, with a
floor.

### Step 2 — Drift check (130)

[020] Each incoming document is extracted normally and fingerprinted. The drift
score is a weighted sum of components: label-set deviation (missing expected
labels weighted by baseline frequency, plus unseen labels); binding deviation
(fields read from a label they were never bound to); kind deviation; format
deviation, including identifier-pattern deviation; required-field nulls;
section and label order distance (Kendall distance); and invariant violations.
Per-field counts saturate after a small number of fields (three in the
embodiment) so that one strongly anomalous field in a wide template is not
diluted. No pixel, image, bounding-box or font feature is used.

[021] The invariant component is what exposes label reuse: the reused label
still binds, its value is still of the right kind and format, so every other
component is unchanged, but the learned relation among the values no longer
holds.

### Step 3 — Hard quarantine (140, 145)

[022] If the score exceeds the threshold, the document's state is set to
QUARANTINED and an audit event records the score and reasons. The delivery
component (145) is the only code path that writes to the downstream store and
raises an error for any document not in the PASSED or RELEASED state.
Quarantine is therefore a blocking state, not a lowered score or a log entry.

[023] **Batch hold.** When documents from a source arrive together, all are
screened before any is delivered. If any is quarantined for drift, the others
are held with a batch reason and are released only by an explicit reviewer
action, which is audited.

### Step 4 — Remap proposal, approval, verified release (150–170)

[024] For a quarantined document, the proposer builds a context containing
the baseline schema of each template field (usual labels, kind, formats,
example values), every labelled line observed in the document with its
section, position and value, and the drift reasons.

[025] **Constrained output.** The proposer generates, for that document, an
output schema in which the field name is restricted to the template's fields
and the label is restricted to the labels observed in the document or null. A
language model that decodes against the schema can then only emit mappings to
labels that exist in the document. The proposal is validated (known fields,
labels present, no label used twice, every field mapped); on failure the
errors are returned to the model for another attempt, up to a limit.

[026] A reviewer approves, edits or rejects the proposal. On approval or
edit, the mapping becomes a **patch** stored only with that document. The
document is re-extracted with the patch taking precedence over the template's
anchors.

[027] **Release verification (170).** The re-extracted values are checked
against the same baseline: value kinds, identifier patterns, the learned value
invariants and required fields. Display formats of dates and amounts are not
checked here because values are delivered normalised. If any check fails, the
document stays QUARANTINED, the proposal remains pending, and the failure is
audited. A reviewer may override with a mandatory note, which is audited.
Only on success is the document set to RELEASED and delivered.

[028] The template and the baseline are never modified by this process, no
new template is generated, and no patch is looked up for any other document.
Each quarantined document is resolved on its own evidence.

### Worked example

[029] Baseline for invoices: label "Total" bound to total_amount in 100 % of
documents; invariant subtotal + tax = total_amount. A vendor's new layout has
"Total: 12,400.00" (pre-tax) and "Amount Due: 14,632.00". The anchor extractor
reads "Total" at confidence 0.97 and delivers 12,400.00 in the prior art. In
the invention the invariant is violated (12,400 + 2,232 ≠ 12,400) and the
document is quarantined. The language model, restricted to the document's
labels, proposes total_amount → "Amount Due"; the reviewer approves; the
patched values satisfy the invariant; the document is released with
14,632.00. Had the reviewer approved a proposal mapping total_amount → "Tax",
release verification would have blocked it.

### Experimental results

[030] See `evidence.md` for the full protocol and numbers. In summary, on
three document types and eight kinds of layout change, averaged over five
random seeds:

- With the anchor extractor, 59.8 % of silent wrong values carry confidence
  ≥ 0.8. Confidence routing catches 42.4 % of documents with wrong values at
  threshold 0.8 and at most 71.9 % at any threshold below 0.99; at 0.99 it
  sends 100 % of clean documents to review. The invention catches 94.5 %
  (± 0.7) of documents with wrong values and 92.8 % of high-confidence wrong
  values, with 0.0 % of clean documents quarantined.
- With the regex-template engine, 100 % of silent wrong values are at full
  confidence and confidence routing catches none at any threshold; the
  invention catches 80.7 % (± 2.5), again with no false quarantines.
- Removing the invariant component lowers high-confidence wrong values caught
  from 92.1 % to 77.6 %; removing the format component lowers it to 81.1 %.
- The drift check takes about 0.14 ms per document on a CPU; the language
  model is invoked only for quarantined documents.
- With a freely available 7-billion-parameter language model run locally
  and the per-document constrained output schema, 18 of 30 quarantined
  documents received a fully correct remap (95.5 % of fields correct). All 12
  proposals containing a wrong field were blocked at release by the learned
  invariants and formats; none was released, and no correct proposal was
  blocked.
- On 41 drifted documents written by a language model of a different family
  that had no access to the detector, every drifted document was
  quarantined, every document carrying a wrong value was caught (including
  three with a wrong value at extractor confidence ≥ 0.95), and no wrong
  value was released. 36 of the 41 received a fully correct remap; the 5
  wrong proposals were all blocked at release.

### Technical effect

[031] The invention improves the reliability and data integrity of a
computer-implemented extraction pipeline: it converts a class of errors that
the pipeline's own confidence signal cannot represent into a blocking state
before those values are written to downstream systems, measured as the share
of wrong values stopped (above) at no measurable false-quarantine rate on
normal documents. It also limits language-model computation to quarantined
documents rather than all documents, and bounds the model's output space to
labels observed in the document, which removes invalid-label outputs by
construction.

---

## CLAIMS

We claim:

1. A computer-implemented method for preventing incorrect data extracted from
documents by a template-based extractor from reaching a downstream system,
the method comprising:
   (a) learning, by a processor, for a document type, a baseline from
   extraction outputs of a plurality of reference documents of the document
   type, the baseline comprising, for each of a plurality of template fields,
   a distribution of labels from which the field was extracted and a
   distribution of value kinds and value formats, and further comprising a set
   of value invariants, each value invariant being a relation among the
   extracted values of two or more of the template fields that is determined
   by the processor to hold in at least a predetermined fraction of the
   reference documents;
   (b) extracting, by the template-based extractor, values of the template
   fields from an incoming document of the document type, and computing a
   drift score of the incoming document with respect to the baseline, the drift
   score comprising a component based on the value invariants violated by the
   extracted values of the incoming document;
   (c) in response to the drift score exceeding a threshold, setting a state
   of the incoming document to a quarantined state, wherein a delivery
   component that writes extracted values to the downstream system refuses to
   write the values of any document in the quarantined state;
   (d) generating, using a language model, a proposed mapping that associates
   each template field with a label observed in the incoming document or with
   no label;
   (e) receiving, from a reviewer, an approval of the proposed mapping or of an
   edited version thereof;
   (f) re-extracting the values of the template fields from the incoming
   document using the approved mapping in place of the template's bindings for
   that document only;
   (g) verifying the re-extracted values against the value invariants of the
   baseline; and
   (h) only upon the re-extracted values satisfying the value invariants,
   setting the state of the incoming document to a released state and writing
   the re-extracted values to the downstream system by the delivery component,
   wherein the template and the baseline are not modified in response to the
   approved mapping, and the approved mapping is not applied to the
   extraction of any other document.

2. The method of claim 1, wherein learning the value invariants comprises
testing, for each combination of three fields having a monetary value kind,
whether the value of one equals the sum of the values of the other two within
a tolerance, and, for each ordered pair of fields having a date value kind,
whether the value of the first precedes or equals the value of the second, and
retaining a relation only when it holds in at least the predetermined fraction
of reference documents in which all fields of the relation are present and
the number of such documents is at least a minimum support.

3. The method of claim 1, wherein the drift score is computed without using
pixel, image, bounding-box or font features of the incoming document.

4. The method of claim 1, wherein the baseline further comprises, for each
template field of an identifier kind, a distribution of identifier patterns in
which letters are retained and each digit is replaced by a placeholder, and
the drift score comprises a component for an extracted identifier whose
pattern is absent from the distribution.

5. The method of claim 1, wherein the drift score further comprises
components for labels expected by the baseline but absent from the incoming
document, labels present in the incoming document but absent from the
baseline, template fields extracted from a label to which the baseline never
binds them, and ordering of labels within sections, and wherein per-field
counts contributing to a component are saturated at a predetermined number of
fields.

6. The method of claim 1, wherein the threshold is calibrated as a percentile
of the drift scores of held-out reference documents plus a margin.

7. The method of claim 1, wherein generating the proposed mapping comprises
constructing, for the incoming document, an output schema in which a label
value is restricted to the labels observed in the incoming document or to a
null value, and causing the language model to generate output conforming to
the output schema.

8. The method of claim 7, further comprising validating the proposed mapping
for template fields not mapped and labels mapped to more than one template
field, and, upon a validation failure, providing the validation errors to the
language model and generating a further proposed mapping, up to a
predetermined number of attempts.

9. The method of claim 1, wherein verifying further comprises verifying that
each re-extracted value has the value kind of its template field in the
baseline, that each re-extracted identifier has an identifier pattern present
in the baseline, and that each template field whose null rate in the baseline
is below a predetermined rate is non-empty; and wherein, upon a failed
verification, the incoming document remains in the quarantined state and the
failure is recorded in an audit store.

10. The method of claim 9, further comprising releasing the incoming document
despite a failed verification only upon receiving from the reviewer an
override accompanied by a note, and recording the override and the note in the
audit store.

11. The method of claim 1, further comprising receiving a batch of documents
from a source, computing the drift score of each document of the batch before
writing the values of any document of the batch to the downstream system, and,
in response to the drift score of at least one document of the batch exceeding
the threshold, setting every document of the batch to the quarantined state.

12. The method of claim 11, further comprising setting a document of the batch
whose own drift score does not exceed the threshold to the released state only
upon an explicit release instruction from a reviewer, and recording the
instruction in an audit store.

13. The method of claim 1, wherein the language model is invoked only for
documents in the quarantined state.

14. A system for preventing incorrect data extracted from documents by a
template-based extractor from reaching a downstream system, comprising one or
more processors and a memory storing instructions that, when executed by the
one or more processors, cause the system to perform the method of any one of
claims 1 to 13.

15. A non-transitory computer-readable medium storing instructions that, when
executed by one or more processors, cause the one or more processors to
perform the method of any one of claims 1 to 13.

Dated this ___ day of ________, 20__.

[Signature of applicant / patent agent]

---

## ABSTRACT

A system and method stop high-confidence wrong values produced by a
template-based document extractor after a layout change. A baseline is
learned per document type from extraction outputs, including label bindings,
value kinds and formats and relations among field values that the system
discovers (for example subtotal + tax = total). Each incoming document's
extraction output is scored against the baseline without visual features; a
document over a calibrated threshold is set to a quarantined state that the
only delivery path refuses. A language model, constrained to labels present in
the held document, proposes a field-to-label mapping; after reviewer approval
the document alone is re-extracted with it, the new values are verified
against the same learned relations, and only then released. The template and
baseline are unchanged and no mapping is reused. (FIG. 2)

---

## Filing notes (not part of the specification)

- **Inventorship.** Only natural persons who conceived the claimed features
  are inventors. List who conceived what; AI tools used in drafting or coding
  are not inventors.
- **Section 3(k).** Lead with the technical effect in [031]: data integrity of
  a computer pipeline, a failure class the pipeline's own signals cannot
  represent, a blocking state change, bounded model output. Avoid framing
  around labour or cost savings.
- **Claim 15.** Confirm with the agent how the current CRI Guidelines treat
  computer-readable-medium claims; keep claims 1 and 14 as the core.
- **Provisional option.** A provisional application (Form 1 + Form 2
  provisional) secures the priority date; the complete specification is due
  within 12 months.
- **Before filing, read** the full claims of US 12,417,214 and SurePrep
  US 11,860,950 against claim 1, and run the classification search listed in
  `prior-art.md`.
