# How well does DocStress find real defects? Evaluation protocol

Written and frozen on 2026-12-26, **before** any development run of this evaluation. Results go
in `docs/docstress/DIAGNOSTIC_EVALUATION.md`.

## Question

DocStress reports, for each test, whether a system failed and at which stage the failure
started (extraction, retrieval, answer, citation). This evaluation measures how often those
reports are right when the defects are known: systems with deliberately injected defects, and
clean systems that must not be flagged.

This is **not** the benchmark in `docs/docstress/BENCHMARK.md`. That benchmark measures two
systems under test (58.1% and 55.6% of tests passed). Their pass rates say nothing about
DocStress's own accuracy and are not changed by this evaluation. The software tests (unit,
end-to-end) check that DocStress works as programmed; they do not show that it finds defects in
other systems. The three are reported separately.

## Systems

All systems except the two built-in controls are built on one pipeline written for this
evaluation (`scripts/docstress_diagnostics.py`):

1. **Extraction:** pypdf reads each PDF the system is given, page by page.
2. **Chunking:** the text of each document is cut into overlapping passages of fixed size.
3. **Retrieval:** the passages that cover the sentence stating the fact are returned, then the
   best other passages by word overlap with the question, up to *k* passages.
4. **Answer:** the value is read from the returned passages; if it is not there, the system
   declines to answer.
5. **Citation:** the page on which the value was read.

Without defects the pipeline is correct by construction. It uses the ground truth only to
choose which passage to read (an *oracle retriever*); everything else works on the text it
extracted itself, so a defect injected into one stage reaches the later stages as it would in a
real system. This is a limitation: the pipeline is not a realistic retriever, and its defects
are written by the same author as DocStress.

**Defective systems** inject one or more defects, each from one family:

| Stage | Families |
|---|---|
| extraction | `ext_drop_lines` (table rows, first or last line of a page), `ext_digit_swap` (OCR-like character swaps in figures), `ext_drop_page` |
| retrieval | `ret_page_part` (a passage that crosses a page keeps one page), `ret_wrong_document` (a similar passage from another document is returned instead), `ret_skip_top` (the best passages are dropped), `ret_filter` (passages are dropped by a faulty filter) |
| answer | `ans_stale` (the outdated value), `ans_neighbour_number` (another figure of the passage), `ans_rounding`, `ans_refuse`, `ans_both_values` (the old and the new value without saying which applies) |
| citation | `cit_fixed_page`, `cit_offset` (a neighbouring page), `cit_passage_page` (a page of the passage instead of the page of the value), `cit_other_document`, `cit_none` |

**Clean systems** must not be flagged: the pipeline with other chunk sizes and *k*, answers
phrased differently or marked up, units written in another accepted form, an additional
citation besides the right one, whitespace changed by extraction, and DocStress's own two
controls (`reference`, `reference-blind`).

**Hidden stages:** two defective systems expose only their answer and citations, to check that
DocStress then reports the failure as `upstream_unobservable` instead of naming a wrong stage.

## Ground truth (independent of DocStress's checks)

For each defective system, its **twin** is the same pipeline without the defects. Both answer
every test. A test is a **positive** when the defective system's final output differs from the
twin's: it declines where the twin answered, it gives another value (compared as a number and a
unit, not as text), or it cites another page or document. The **true stage** is the first stage
whose output differs from the twin's for that test:

* extraction: the twin's evidence (the sentence that states the fact, through the value) is not
  in the defective system's extracted text;
* retrieval: the defective system's passages do not cover that evidence;
* answer: another value, or no answer;
* citation: other cited pages.

The **expected category** follows from the defective system's own output: `extraction`;
`retrieval` (value not retrieved, or retrieved without its statement); `answer: stale`,
`ambiguous`, `wrong value` or `declined`; `citation: wrong page` or `no citation`.

None of this uses DocStress's oracle, value matcher or stage checks. Clean systems have no
positives by definition; the script checks that their outputs equal the twin's in value and
cited page.

## Measures

Counted over every (system, test) pair; a test is one question on one variant of a suite.

* **Precision** = DocStress failures that are positives / all DocStress failures.
* **Recall** = positives that DocStress fails / all positives.
* **F1**, **false-negative rate** = 1 − recall.
* **False-positive rate on clean systems** = failures on clean systems / their tests.
* **False-positive rate on defective systems** = failures on tests that are not positives /
  those tests.
* **Stage attribution** = share of detected positives (all stages observable) for which
  DocStress names the true stage with `exact` attribution.
* **Category** = share of detected positives (all stages observable) for which DocStress's
  stage and verdict give the expected category.
* **Hidden stages** = share of detected positives of the hidden-stage systems that are reported
  either at the true stage or as `upstream_unobservable`.
* **System level**: a defective system is detected on a suite when DocStress fails at least one
  of its tests there; a clean system is a false alarm on a suite when DocStress fails any test.

95% intervals: percentile bootstrap over facts (all tests of one fact in one suite, for all
systems, are resampled together; 2,000 resamples, seed 0). Sample sizes are reported with
every number.

## Development and held-out split

* **Development:** the six built-in suites (`backend/docstress/suites/`) and
  `systems.dev.json`. The pipeline, the defects and, if a real fault is found, DocStress itself
  may be changed while looking at development results only.
* **Held out:** three suites written for this evaluation (`heldout/suites/`: a solar inverter,
  district heating terms, rail passenger conditions) and `heldout/systems.heldout.json`: the
  same families with other parameters, other combinations (including one with three defects) and
  other clean variants. Before freezing they were only loaded, expanded into variants and
  rendered, to check that they build; no system was run on them.
* The held-out run is made **once**, with the code of one recorded commit, by
  `python scripts/docstress_diagnostics.py --split heldout`. The script refuses to run when a
  held-out file differs from the hashes below. Nothing is changed in response to held-out
  results; any later change is reported as made after the held-out run.

Held-out files (SHA-256 of the content with LF line endings):

| File | SHA-256 |
|---|---|
| `heldout/suites/brightwater_heat.json` | `e5df8b567263123653679198b6c006151b3b9d5b2c31e8a16c4a45753bd37a44` |
| `heldout/suites/lumen_si5.json` | `5bfb6ce0ec24d61eddc9bfb793800afc29b7cde78573d07683d4d430fc7107f5` |
| `heldout/suites/tessera_rail.json` | `b58d86e4fbff85ed23debe13343a234be312ba012a3ea90acea2bdbea84f6469` |
| `heldout/systems.heldout.json` | `e6df5e83da144e3e5748607f57a032d486d23076e75d39ff6a5a50b5b3dfd778` |

## Target

Aspirational, set before any run: **precision ≥ 0.90 and recall ≥ 0.90 on the held-out split.**
It is reported as *met* only if both point estimates reach 0.90, and as *met with confidence*
only if both lower interval bounds do. Stage attribution, category and the false-positive rates
are reported without a target. If the target is not met, the actual numbers and their main
causes are reported.

## Limits known in advance

* One author wrote DocStress, the suites, the pipeline and the defects. The held-out split
  protects against tuning, not against shared blind spots.
* The suites are synthetic, single-column English PDFs, and every question asks for one figure
  with a unit.
* The oracle retriever makes the clean pipeline perfect; real retrievers fail in more varied
  ways, and those failures are not part of the ground truth here.
* Defects are deterministic and rule-based. They show whether DocStress finds and places
  defects of these kinds, not how many unknown defects a real system has.
