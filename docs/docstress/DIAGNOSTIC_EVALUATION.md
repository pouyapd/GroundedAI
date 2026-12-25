# How well does DocStress find defects? Diagnostic evaluation

Run on 2026-12-26. Protocol, written and frozen before the first run:
[PROTOCOL.md](../../evaluation/docstress-diagnostics/PROTOCOL.md). Script:
`scripts/docstress_diagnostics.py`. Results: `evaluation/docstress-diagnostics/results/`.

## Three different numbers

| What | Result | What it measures |
|---|---|---|
| Benchmark ([BENCHMARK.md](BENCHMARK.md)) | GroundedAI 58.1%, baseline 55.6% of tests passed; difference not significant (p = 0.33) | how two systems under test behave. Not DocStress's accuracy. |
| **Diagnostic evaluation (this page)** | precision 1.000, recall 1.000 on the held-out split (details below) | how often DocStress is right when it says a system failed, and at which stage |
| Software tests | unit and methodology tests; 72/72 end-to-end browser checks | that DocStress works as programmed. They do not show that it finds defects in other systems. |

The three are kept apart. This evaluation changed no test of the benchmark and no pass rate of
the two systems.

## Method in short

Every system is one small pipeline (pypdf extraction, fixed-size passages, an oracle retriever,
a value reader, a citation of the value's page) with **defects injected** into one or more
stages, or with **harmless changes** that must not be flagged.

* **Ground truth without DocStress.** For each defective system, its *twin* is the same pipeline
  without the defects. A test is a *positive* when the defective system's final answer or
  citation differs from the twin's. The *true stage* is the first stage whose output differs.
  None of this uses DocStress's value matcher or stage checks.
* **Defect families:** extraction (lost table rows, lost line at a page end or start, digit
  swaps, lost page), retrieval (a passage cut at a page break, a passage from another document,
  the best passages dropped, a faulty filter), answer (outdated value, a neighbouring figure,
  rounding, refusal, both old and new value), citation (fixed page, neighbouring page, the
  passage's page, another document, no citation). Combinations of two and three defects.
* **Clean systems:** other passage sizes and numbers of passages, rephrased or marked-up
  answers, another accepted unit form, an extra citation besides the right one, changed
  whitespace, and DocStress's two controls.
* **Hidden stages:** two defective systems show only their answers and citations. DocStress must
  then report `upstream_unobservable` or the true stage, never a wrong stage.
* **Development and held-out split.** Development: the six built-in suites and 36 systems.
  Held out: three suites written for this evaluation (a solar inverter with many tables,
  district heating terms in long prose, rail passenger conditions) and 36 systems with other
  parameters and other combinations. The held-out files were frozen by hash before any
  development run, and the held-out run was made **once**, at commit `43fba11`.
* **Intervals:** 95% percentile bootstrap over facts (all tests of one fact resampled together;
  2,000 resamples, seed 0).

## Results on the held-out split

3 suites, 27 facts, 36 systems (25 defective, 11 clean), 11,520 tests, run once.

| Measure | Result | 95% bootstrap interval | Sample |
|---|---|---|---|
| Precision | **1.000** | 1.000 to 1.000 | 2,875 failures reported, 0 of them wrong |
| Recall | **1.000** | 1.000 to 1.000 | 2,875 positives, 0 missed |
| F1 | 1.000 | 1.000 to 1.000 | |
| False-positive rate, clean systems | 0.000 | 0.000 to 0.000 | 0 of 3,520 tests |
| False-negative rate, defective systems | 0.000 | 0.000 to 0.000 | 0 of 2,875 positives |
| False-positive rate, defective systems (tests where the defect did not change the output) | 0.000 | 0.000 to 0.000 | 0 of 5,125 tests |
| Stage attribution (all stages observable) | 0.9996 | 0.999 to 1.000 | 2,706 of 2,707 |
| Defect category (stage and verdict) | 0.9996 | 0.999 to 1.000 | 2,706 of 2,707 |
| Hidden stages reported honestly | 1.000 | 1.000 to 1.000 | 168 of 168 |
| System level: defective system detected on a suite | | | 74 of 74 system and suite pairs |
| System level: clean system flagged on a suite | | | 0 of 33 pairs |

Positives by true stage: extraction 569, retrieval 727, answer 760, citation 819.

The development split gave the same picture after the development changes listed below: 6
suites, 57 facts, 23,660 tests, 6,262 positives, precision and recall 1.000, 0 false alarms in
7,436 clean tests, stage attribution 5,629 of 5,629.

### The 90% target

The target, set before any run, was precision and recall of at least 0.90 on the held-out split.

* **Met:** both point estimates are 1.000.
* **Met with confidence, by the pre-registered rule:** both lower bootstrap bounds are 1.000.

Read this with care. With no errors at all, a bootstrap interval collapses to a single point and
says little about uncertainty. Two other bounds:

* Counting every test as independent (exact binomial, 0 errors in 2,875): recall and precision
  are at least 0.9987 (two-sided 95%).
* Counting each of the 27 held-out facts as **one** observation, the most cautious reading
  because tests of one fact are correlated: at least 0.872 (two-sided 95%). Under this reading
  the sample is too small to show 0.90 with confidence; about 36 facts without errors would be
  needed.

So the target is met on this evaluation, and the cautious bound sits just below it because there
are only 27 held-out facts.

### The one error on the held-out split

One detected failure was placed at the wrong stage. Suite `brightwater_heat`, fact
`notice_period`, variant with a page break just before the value, system
`combo-pagepart-otherdoc` (a passage cut at the page break, and a citation of another document).

The sentence is "The customer may end the contract by giving Brightwater | 3 months of notice";
the page break is at the bar. The system's passages lost the end of the word "Brightwater"
before the break. DocStress's retrieval check counts characters of the sentence that it finds
in the passages, and it found "Brightwater" elsewhere in the passage: the company name is also
the page's running header. Retrieval therefore passed (98% covered instead of 84%), and the
failure was reported at the next wrong stage, the citation. The failure itself was still found.

Cause: the coverage check does not require the matched pieces to appear in the sentence's
order, so a word repeated elsewhere on the page can fill a gap. Not changed: the protocol does
not allow changes in response to held-out results. A fix would require matched pieces to be
adjacent in the passage, and would be evaluated on new held-out suites.

## What changed during development

All on the development split, before the held-out run:

* **A real DocStress bug, fixed.** The retrieval check failed a passage that did contain the
  fact when a page break fell just before the value: the page footer and the next page's header
  sit between the two parts of the sentence, and the part with the value ("40 °C.") was shorter
  than the minimum run of 12 characters. Each page part is now matched on its own, and a part
  shorter than 12 characters counts only when it appears whole. Regression tests in
  `backend/tests/docstress/test_trace.py`. Effect on the benchmark: 16 failures moved from
  retrieval to the answer or citation stage; no pass rate changed ([BENCHMARK.md](BENCHMARK.md)).
* **Pipeline fixes (the evaluation's own code).** The ground truth now locates a sentence
  split by a page break part by part; an early run on one suite had 6 misattributions in 139
  detected positives, all on page-split variants, from this and from the bug above. The value
  reader also accepts "8.0 bar" for 8 bar.
* **One defect redefined.** Every rendered page starts with a running header and ends with a
  footer, so "drop the first line" and "drop the last line" removed only the header or footer
  and changed nothing. They now drop the line after the header and the line before the footer.
  The held-out system `ext-page-end` uses this rule: its file was not changed, but the meaning
  of its rule changed in code after the held-out files were frozen. This was found and changed
  on development results only.

## Known limits: probes

The defect families above are the kinds of fault DocStress was designed to find. To show where
it is wrong, five **probes** change correct outputs in ways a careful reader would judge
differently from DocStress. They were added after the protocol, run on the development suites
only, and are not part of the measures above (`results/probe.json`).

| Probe | A careful reader says | DocStress | Tests changed | DocStress wrong |
|---|---|---|---|---|
| Correct value only in another unit (8 bar as 800 kPa) | correct | fails it: "does not state 8 bar" | 316 | 316 (all) |
| Correct value in words ("eight bar") | correct | fails it | 263 | 263 (all) |
| Correct value, and the old value named as the earlier edition's | correct | fails it as ambiguous | 114 | 114 (all) |
| Hedged answer: the value or a second value of the same unit | not an answer | passes it | 670 | 670 (all) |
| Citation of every page of the document | no help to a reader | passes it | 296 | 296 (all) |

What this means for users:

* DocStress expects the value as a number with one of the unit's accepted spellings. A system
  that converts units or writes numbers in words is reported as failing, and the report says
  "does not state ...". Check such failures by reading the answer.
* An answer that names the outdated value, even to say it is outdated, is reported as
  ambiguous.
* DocStress does not catch hedging between the right value and an unrelated one, or citations
  that list many pages including the right one.

## Limits of this evaluation

* One author wrote DocStress, the suites, the pipeline and the defects. The held-out split
  protects against tuning, not against blind spots shared by all of them.
* The defects are rule-based and of the kinds DocStress was built to find. The perfect scores
  show that DocStress finds and places these defects; they do not estimate how many unknown
  defects of a real system it would find.
* The suites are synthetic, single-column English PDFs; every question asks for one figure with
  a unit.
* The pipeline's retriever is an oracle; real retrievers fail in more varied ways.
* 27 held-out facts: see the cautious bound above.

## Reproduce

```bash
python scripts/docstress_diagnostics.py --split dev       # about 2 minutes
python scripts/docstress_diagnostics.py --split probe
python scripts/docstress_diagnostics.py --split heldout --out held-out-again.json
```

The held-out run refuses to start if a held-out file differs from its frozen hash, and refuses to
overwrite `results/heldout.json`.
