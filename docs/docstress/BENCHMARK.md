# Benchmark: six synthetic suites

This page reports one run of every built-in suite against two document question answering
systems and two controls. All numbers come from
[`benchmark.json`](benchmark.json), written by:

```bash
python scripts/docstress_benchmark.py --out docstress-benchmark            # about 4-5 minutes
python scripts/docstress_benchmark.py --check docs/docstress/benchmark.json  # same numbers?
```

The run is deterministic: the same code gives the same numbers, and CI checks this with
`--check`. The full reports (`report-<suite>.json`) can be opened in the DocStress app.

## What was tested

| Target | What it is |
|---|---|
| `reference` | control: answers from the ground truth; must pass every test |
| `reference-blind` | the same control, exposing only its answer |
| `naive` | an independent baseline written for DocStress: pypdf text, 500-character chunks, BM25, the best-matching sentence as the answer |
| `grounded` | GroundedAI, the frozen legacy system of this repository, in-process, with the settings of its public demo (hashing embedder, extractive answers, no language model). The code is that of the tag `groundedai-dev-final` (its last development version), not the older released code that the GroundedAI live demo runs |

Neither system is a modern LLM-based RAG pipeline. They are small, deterministic systems that
make the method easy to check. The results describe these two systems on these suites only.

The six suites are described in [SUITES.md](SUITES.md): 57 facts, 676 tests per target.

## Checks on DocStress itself

| Check | Result |
|---|---|
| Reference control | 676 of 676 tests pass on every suite; 0 flips |
| Blind reference control | 676 of 676 pass; its unexposed stages are reported as unobservable, never as passed or failed |
| Planted bugs (`docstress validate`) | every planted failure found at its own stage, with 0 misses, 0 misattributions and 0 false alarms, on all six suites (table below) |

| Suite | extraction (lost table rows) | retrieval (missed after a page break) | answer (outdated value) | citation (always page 1) |
|---|---|---|---|---|
| arden_hx200 | 38 / 38 | 8 / 8 | 22 / 22 | 35 / 35 |
| harbor_ebike | 46 / 46 | 6 / 6 | 20 / 20 | 6 / 6 |
| kestrel_sla | 54 / 54 | 4 / 4 | 18 / 18 | 4 / 4 |
| northwind_handbook | 25 / 25 | 7 / 7 | 18 / 18 | 60 / 60 |
| orchard_fire_safety | 24 / 24 | 6 / 6 | 16 / 16 | 6 / 6 |
| vela_centrifuge | 35 / 35 | 7 / 7 | 20 / 20 | 12 / 12 |

(found / tests where the bug can show)

These checks show that the ground truth, the stage checks and the attribution work as designed.
They do not show how many real bugs DocStress finds in other systems.

## Results per suite

Pass rate over all tests of the suite, with 95% Wilson intervals. "Original" is the pass rate on
the unedited documents (one question per fact).

| Suite | Tests | naive: original | naive: all | grounded: original | grounded: all | only naive passed / only grounded passed | McNemar p |
|---|---|---|---|---|---|---|---|
| arden_hx200 | 134 | 8/11 | 55.2% (46.8-63.4) | 9/11 | 64.2% (55.8-71.8) | 15 / 27 | 0.088 |
| harbor_ebike | 119 | 7/10 | 51.3% (42.4-60.1) | 8/10 | 60.5% (51.5-68.8) | 26 / 37 | 0.21 |
| kestrel_sla | 105 | 6/9 | 58.1% (48.5-67.1) | 7/9 | 63.8% (54.3-72.4) | 17 / 23 | 0.43 |
| northwind_handbook | 104 | 9/9 | 77.9% (69.0-84.8) | 6/9 | 53.8% (44.3-63.1) | 31 / 6 | 0.00004 |
| orchard_fire_safety | 97 | 4/8 | 45.4% (35.8-55.3) | 6/8 | 60.8% (50.9-70.0) | 14 / 29 | 0.032 |
| vela_centrifuge | 117 | 6/10 | 47.0% (38.2-56.0) | 6/10 | 45.3% (36.6-54.3) | 24 / 22 | 0.88 |
| **all six** | **676** | **40/57** | **55.6% (51.9-59.3)** | **42/57** | **58.1% (54.4-61.8)** | **127 / 144** | **0.33** |

**Reading the comparison.** Six suites are six tests, so a p-value below 0.05 can appear by
chance. With a Bonferroni correction for six comparisons (threshold 0.0083), only
`northwind_handbook` shows a difference, and there the naive baseline does better. Pooled over all
suites the two systems are not distinguishable (p = 0.33).

**Clustering.** Tests of the same fact are not independent: one fact has up to 13 tests, and a
system that cannot read a fact fails most of them. The Wilson intervals above treat every test as
independent and are therefore too narrow. A bootstrap that resamples facts (57 facts, 2000
rounds, fixed seed) gives:

| | 95% interval, resampling facts |
|---|---|
| naive pass rate | 48.0% to 62.9% |
| grounded pass rate | 50.0% to 65.5% |
| grounded minus naive | -8.8 to +12.8 percentage points |

The difference interval contains zero. This benchmark does not show that either system is more
accurate than the other.

## Results per edit family

Pooled over the six suites. A flip is a test that passed on the original documents and fails
after the edit.

| Edit family | naive: pass | naive: flips | grounded: pass | grounded: flips |
|---|---|---|---|---|
| original | 40/57 (70%) | | 42/57 (74%) | |
| value_change | 40/57 (70%) | 0 | 42/57 (74%) | 0 |
| unit_restate | 27/41 (66%) | 0 | 29/41 (71%) | 0 |
| boundary_shift | 165/295 (56%) | 68 | 192/295 (65%) | 36 |
| structure_change | 23/55 (42%) | 21 | 33/55 (60%) | 16 |
| superseded_edition | 24/57 (42%) | 16 | 1/57 (2%) | 41 |
| question_paraphrase | 57/114 (50%) | 31 | 54/114 (47%) | 36 |

Where failures start (all six suites): naive retrieval 78, answer 187, citation 35; grounded
retrieval 3, answer 279, citation 1. No failure started at extraction: both systems extracted
the text of every fact from the generated PDFs.

These stage counts were corrected on 2026-12-26 (earlier: naive retrieval 86, answer 185,
citation 29; grounded retrieval 11, answer 271). The diagnostic evaluation
([DIAGNOSTIC_EVALUATION.md](DIAGNOSTIC_EVALUATION.md)) found that the retrieval check failed a
passage that did contain the fact when a page break fell just before the value: the page footer
and the next page's header sit between the two parts of the sentence, and the short part with
the value was too short to count. Such parts are now matched on their own. Pass rates, flips
and every comparison are unchanged; 16 failures moved from retrieval to the answer or citation
stage.

## What the failures are

Every kind of failure below was checked by reading the system's own output in the reports.

* **Superseded editions (GroundedAI).** With an older edition next to the current document,
  GroundedAI states both figures in 40 of 57 tests (verdict `ambiguous`) and warns in 52 of 57
  that its sources disagree. It does not use the "superseded" marking to choose the current
  figure. The naive baseline gives the outdated figure in 19 of 57 tests (verdict `stale`).
* **Abstentions (GroundedAI).** Its answer guard refuses when a question word is not found in
  the retrieved passages. This causes most of its failures on paraphrased questions (47 of 60)
  and several on the original documents, for example "How many days of annual leave …" in
  `northwind_handbook` although the passage with the figure was retrieved.
* **Neighbouring sentence (GroundedAI).** The retrieved passage contains the value, but the answer is
  the sentence next to it: "The battery is guaranteed for 24 months …" for the battery capacity,
  "Until a modified seal is available, a lower speed limit applies …" for the rotor speed limit.
* **Headings in the answer (naive).** pypdf text has no break between a heading and the next
  sentence, so the baseline often answers with a document title and the first sentence of the
  page. This is a weakness of the baseline, not of the documents: the reference control and
  GroundedAI read the same pages correctly.
* **Page breaks.** After a page break before or after the value, the baseline's chunks split
  the value from its sentence (68 flips); GroundedAI loses fewer (36). In one `arden_hx200` case its
  extractive answer runs into the page footer ("... every Page 1 of 2.").
* **Tables.** Turning a sentence into a one-row table, or a row into a sentence, flips 21 tests
  of the baseline and 16 of GroundedAI. Part of this effect comes from the changed wording,
  not only from the changed structure (see Limits).

## Limits of this benchmark

* **Synthetic documents, one author.** The suites are fictional, clean, single-column PDFs in
  English, written in one style. The results show how two systems react to controlled changes;
  they do not estimate accuracy on real document collections.
* **Two small systems.** Neither system uses a language model. Results for LLM-based pipelines
  could be very different; testing one needs the HTTP target and a test instance of it.
* **57 facts.** Intervals are wide, and tests of one fact are correlated (see Clustering).
* **One question type.** Every question asks for a single figure with a unit.
* **`value_change` and `unit_restate` show no flips** because every variant is indexed from
  scratch. They check number handling, not stale indexes. Stale information is tested by
  `superseded_edition`.
* **`structure_change` also changes wording**, so its flips are not purely structural.
* **Planted bugs validate the checks**, not the power to find unknown bugs.
