# Prior-art search and claim chart

Searched: 2026-09-23. Searcher: project team, with an AI assistant. This is a
structured web and patent-database search, **not** a professional
freedom-to-operate or patentability opinion. Have a registered patent agent
run a classification-based search (CPC G06V 30/41, G06V 30/416, G06F 40/174,
G06F 16/215, G06Q 10/10) before filing.

## 1. How the search was done

| Source | What was run |
|---|---|
| Google Patents (query endpoint) | 8 Boolean queries, one per combination of claim elements. Raw results in `search/google-patents-queries.json` |
| Google Patents / USPTO full text | Claims read for US 12,463,819; US 11,860,950; US 12,417,214; US 12,147,395; US 10,120,537; US 11,720,961; US 12,307,799; US 2025/0390498 |
| Product documentation | Hyperscience Document Drift Management / Layout Triage (v40 docs) |
| Scholarly literature | Data validation (TFDV, Deequ, Auto-Validate-by-History), invariant mining (Daikon), LLM schema matching (2024–2025), document-extraction confidence (2026) |

Queries (priority date after 2015 unless noted):

| Id | Query elements | Hits |
|---|---|---|
| A | extracted fields/output + template + drift/layout/format change | 43 |
| B | baseline + extracted fields + document type + distance + template + quarantine/hold/prevent | 20 |
| C | large language model + field mapping/remap + document extraction + schema (after 2020) | 130 |
| D | language model + schema drift/change + mapping + approval (after 2020) | 8 |
| E | quarantine + extracted data + document + template/layout | 155 |
| F | high confidence + incorrect + extraction + layout/template + change | 2,555 |
| G | learned/inferred invariant or constraint + cross-field + extracted + document | 517 |
| H | invoice + vendor + format/layout change + detect | 6 |

No result in any query combined drift detection on extraction output, a hard
state gate, and an LLM remap. The top hits of each query were screened by
title and snippet; the relevant ones were read in full and are listed below.

## 2. References, closest first

Elements used in the chart:

- **E1** Baseline learned from the *extraction output* of a template's normal
  documents (labels, label binding, kinds, formats, null rates, ordering).
- **E2** Inter-field value invariants *discovered from* that output (sums, date
  order), not declared by a person.
- **E3** Drift score of each new document against E1+E2, text/field level, no
  pixel or geometry features.
- **E4** Hard gate: state change that the only delivery path refuses.
- **E5** LLM proposes a field → label remap for the held document.
- **E6** LLM output constrained to labels present in that document.
- **E7** Human approves or edits the proposal.
- **E8** Patch applies to that one document only; no template regeneration,
  no reusable mapping library.
- **E9** Patched values re-verified against the same learned baseline (E2
  invariants, kinds, identifier formats) before release.
- **E10** Batch hold: a drifted document holds the documents that arrived with it.

| Reference | Date (priority) | E1 | E2 | E3 | E4 | E5 | E6 | E7 | E8 | E9 | E10 |
|---|---|---|---|---|---|---|---|---|---|---|---|
| US 11,860,950 (SurePrep) | 2021-03-30 | partial | – | partial (visual + text) | partial | – | – | yes | – | – | – |
| US 12,463,819 / 820 (Legaci Labs) | 2025-07-17 | – | – | – (layout hash, pixels) | – | – | – | – | – (generates template) | – | – |
| US 12,417,214 (Althq) | 2025-04-23 | partial | – | partial | – | partial | – | partial | – (stored blueprints) | – | – |
| Hyperscience Layout Triage (product) | v40, 2024-10 | – | – | – (pixel clustering) | partial ("unmatched") | – | – | yes | – (new persistent layout) | – | – |
| US 10,120,537 (EMC) | 2012-12-19 | – | – (rules declared) | – | – | – | – | yes | – | – | – |
| US 11,720,961 (Softworks AI) | 2020-08-31 | – | – (rules declared) | – | partial (review) | – | – | yes | – | – | – |
| US 12,147,395 (Oracle) | 2018-10-19 | – (DB schema) | – | – | – | – (rules) | – | – | – (rules reused) | – | – |
| US 11,048,673 (StreamSets/IBM)¹ | 2018 | – (records) | – | – | – | – | – | – | – | – | – |
| US 11,003,636 (Tamr)¹ | 2018 | – | – | – | – | – | – | – | – (reusable graph) | – | – |
| TFDV (SysML 2019, SIGMOD 2020) | 2019 | partial (tabular schema) | – | partial (tabular) | – | – | – | – | – | – | – |
| Deequ (VLDB 2018) | 2018 | partial (single-column) | – | – | partial | – | – | – | – | – | – |
| Auto-Validate-by-History (KDD 2023) | 2023 | partial (pipeline history) | ? | partial (tables) | ? | – | – | – | – | – | – |
| Daikon (TSE 2001, SCP 2007) | 2001 | – | yes (programs) | – | – | – | – | – | – | – | – |
| Monte Carlo circuit breakers (product) | 2022-04 | – | – | – | yes (tables) | – | – | – | – | – | – |
| LLM schema matching (Parciak et al. 2024; LLM-Matcher 2025) | 2024 | – | – | – | – | yes (schemas) | – | yes | – | – | – |

¹ From the invention-context document; claims not re-read in this search
(Google Patents rate-limited the last fetches). Re-verify before filing.

### Notes on each

**US 11,860,950 (SurePrep, "Document matching and data extraction").** The
closest single reference. It compares a new document to historical documents
using *visual and textual* elements (logos, fonts, lines, layout, header
text), computes match metrics, runs integrity checks on extracted data, and on
failure defaults to human extraction instead of automated downstream
processing. Differences: the comparison is primarily visual and at match time,
not a learned statistical fingerprint of extraction output; no learned
inter-field invariants; no LLM remap; no post-remap verification.

**US 12,463,819 B1 (Legaci Labs).** Edge-density grid → layout hash →
template cache; unmatched layouts go to an AI extractor, and above 0.9
confidence a *new template* is generated and cached. Independent claims
recite this pipeline; nothing on quarantine, human review, remapping or drift
of a known template. Our invention does not generate templates, and uses no
visual features. Risk #2 in the context document (a dependent claim coupling
confidence routing with remapping) is not borne out by the claims as read.

**US 12,417,214 B1 (Althq, "adaptive semantic parsing").** Flags fields
"expected to persist across reporting periods" that are omitted, based on
"continuity expectations derived from prior extraction lineage", escalates
low-confidence or anomalous values to a reviewer, and refines prompts from
prior outcomes; blueprints and their revisions are stored and reused. This is
the closest *recent* reference for E1 (expectations learned from prior
extractions). Differences: its correction is automatic or prompt-refinement
based and stored for reuse (the opposite of E8); no hard gate; no invariants;
no document-scoped LLM remap with constrained labels. **Read its full claims
before filing**; its priority date (2025-04-23) is recent and a continuation
could move toward our space.

**Hyperscience Document Drift Management.** Pixel-level clustering of
unmatched pages, human triage, and creation of new persistent layouts. Visual
signal, persistent recovery. Confirms the exclusion of visual signals and of
layout creation.

**US 10,120,537 (EMC) and US 11,720,961 (Softworks AI).** Cross-field
validation of extracted values, e.g. one value must equal another, range and
regex rules, with human correction. The rules are **declared by an
administrator**, not discovered, and are used for validation, not to detect
that a template has drifted. They make "subtotal + tax = total" checking
itself old; the novelty must rest on *learning* the invariants from the
template's own extraction history and on *using* them both as a drift signal
and as the release check for an LLM-proposed patch.

**US 12,147,395 (Oracle) / StreamSets / Tamr.** Database or record schema
drift in ETL, handled by rule-based or stored transformations, applied
automatically and reused. Background art for "detect drift, don't fail
silently"; opposite design on E4, E7 and E8.

**TFDV, Deequ, Auto-Validate-by-History.** Learn a schema or constraints from
historical tabular data and flag anomalies in new batches. Deequ's constraint
suggestion is single-column profiling. These are the most likely
**obviousness** references for E1–E3 ("apply known data-validation schema
inference to extracted fields"). Our answer: they operate on tables whose
columns are already bound, so they cannot observe the failure this invention
targets, a *label-to-field binding* that is still intact while its meaning has
changed; and none couples detection to an LLM remap and a verified release.

**Daikon.** Mines likely invariants, including linear relations such as
y = ax + b and orderings, from program traces. Prior art for the *technique*
of mining sum and order invariants. An examiner may combine Daikon with a
validation patent to reject E2 in isolation; E2 therefore belongs in a claim
together with E4, E5 and E9, not alone.

**LLM schema matching (Parciak et al., arXiv 2407.11852, 2024; LLM-Matcher,
SIGMOD 2025 companion).** LLMs propose attribute correspondences between two
relational schemas, with human verification. Prior art for E5+E7 in general.
Differences: schema-to-schema, not a held document's observed labels; no
constrained decoding over one document's labels; no release verification.

## 3. What this means for the claims

1. **Nothing found anticipates the combination E1–E9.** Each element exists
   somewhere; the closest references each cover at most three or four.
2. **Obviousness is the real risk.** A plausible rejection is SurePrep
   (compare to history, human fallback) + Deequ/TFDV (learn constraints) +
   Parciak (LLM mapping). The claim should therefore rest on the parts that
   interlock and that none of them suggests:
   - invariants *learned from the template's own extraction output* (E2),
   - used **twice**: as a drift signal that fires while the label binding is
     unchanged (the high-confidence failure), and again as the release check
     on the LLM's patch (E9),
   - an LLM output schema generated per held document so that only its own
     labels can be emitted (E6),
   - a patch scoped to one document with no template regeneration or library (E8).
3. **Stay out of**: visual fingerprints (Xerox, Hyperscience, Legaci Labs),
   template generation (Legaci Labs), stored or reusable mappings (Tamr,
   Oracle, Althq), confidence-only routing (industry practice).
4. **Evidence needed for inventive step and technical effect** is in
   `evidence.md`: the combination catches errors that confidence routing
   structurally cannot, on two extractor styles and on an LLM-written corpus.

## 4. Still open

- Professional classification search (CPC above), including Indian (InPASS),
  EP and CN full text; the Google Patents queries were keyword-based.
- Full claims of US 12,417,214 and any continuations; claims of Tamr
  US 11,003,636 and StreamSets US 11,048,673 re-read directly.
- Non-patent: IDP vendor docs (ABBYY Vantage "skills", Rossum, UiPath
  Document Understanding) for any documented drift quarantine with learned
  cross-field checks.

## Sources

- US 12,463,819 B1: https://patents.google.com/patent/US12463819B1/en
- US 11,860,950 B2: https://patents.google.com/patent/US11860950B2/en
- US 12,417,214 B1: https://patents.google.com/patent/US12417214B1/en
- US 12,147,395 B2: https://patents.google.com/patent/US12147395B2/en
- US 10,120,537 B2: https://patents.google.com/patent/US10120537B2/en
- US 11,720,961 B2: https://patents.google.com/patent/US11720961B2/en
- US 12,307,799 B1: https://patents.google.com/patent/US12307799B1/en
- US 2025/0390498 A1: https://patents.google.com/patent/US20250390498A1/en
- Hyperscience Layout Triage: https://help.hyperscience.ai/v40/docs/document-drift-management-layout-triage
- TFDV: https://www.tensorflow.org/tfx/guide/tfdv ; https://dl.acm.org/doi/pdf/10.1145/3318464.3384707
- Deequ: https://www.vldb.org/pvldb/vol11/p1781-schelter.pdf
- Auto-Validate-by-History: https://arxiv.org/abs/2306.02421
- Daikon: https://homes.cs.washington.edu/~mernst/pubs/daikon-tool-scp2007.pdf
- Monte Carlo circuit breakers: https://docs.getmontecarlo.com/docs/circuit-breakers
- LLM schema matching: https://arxiv.org/abs/2407.11852 ; https://dl.acm.org/doi/10.1145/3722212.3725112
- Per-field selective risk control (confidence routing failure modes): https://arxiv.org/html/2608.14639
