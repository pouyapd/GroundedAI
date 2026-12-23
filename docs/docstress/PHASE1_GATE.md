# DocStress Phase 1: go/no-go gate

Date: 23 December 2026. Branch `docstress/foundation`.

This is the record of the Phase 1 gate, with the numbers measured then (two edit families, 81
tests per target, an earlier retrieval check). For the current method, edit families and
results, see [README.md](README.md).

## What was built

DocStress tests a document question answering system by editing the documents in controlled
ways and checking that the answers follow. Because DocStress writes the documents itself, the
correct answer after every edit is known in advance. No model judges the answers.

Pipeline: suite (JSON) -> controlled edit -> deterministic PDF rendering -> target system ->
deterministic checks of four stages (extraction, retrieval, answer, citation) -> report and
saved failure cases.

Edits in Phase 1:

| Family | What changes | What a correct system must do |
|---|---|---|
| `value_change` | one figure, e.g. 40 °C -> 45 °C | give the new figure and not the old one |
| `boundary_shift` | layout only: a page break inside the fact's sentence, or 150-600 characters of neutral text before it | give the same figure, cited on the page that now shows it |

Targets:

| Name | What it is | Stages it exposes |
|---|---|---|
| `grounded` | the frozen GroundedAI pipeline, in-process, public-demo settings | all four |
| `naive` | an independent baseline: pypdf, 500-character chunks, BM25, best sentence | all four |
| `reference` | a control that answers from the ground truth | all four |
| `reference-blind` | the same control exposing only its answer | answer only |

A stage a target does not expose is reported as `unobservable`. A failure that shows after an
unobservable stage is marked `upstream_unobservable`, because it may have started earlier.

## Gate results

Suite `arden_hx200` (a fictional compressor manual, datasheet and service bulletin; 11 facts,
70 edited variants, 81 tests per target).

| Target | Failures | Original pass | Boundary-shift flips (base correct -> edited wrong) |
|---|---|---|---|
| reference | 0 / 81 | 11 / 11 | 0 / 59 |
| reference-blind | 0 / 81 | 11 / 11 | 0 / 59 |
| naive | 27 / 81 | 8 / 11 | 15 / 46 (33%, 95% CI 21-47%) |
| grounded | 22 / 81 | 9 / 11 | 10 / 51 (20%, 95% CI 11-32%) |

Gate criteria:

1. **The edits work and keep ground truth.** For every variant, the text pypdf extracts from
   each rendered PDF equals the recorded page text, and every fact fragment is on its recorded
   page (tests `test_render.py`). Every variant changes the rendered PDFs; page splits that
   cannot change the layout (table rows, a value at the end of its sentence) are not generated.
2. **Real failures, attributed to the right stage.** Each failure below was checked by hand
   against the target's own output.
   * GroundedAI, page break just before "12 months": the retrieved passage contains the value,
     but the extractive answer ends the sentence at the page footer: "...carried out by an
     authorised service partner every Page 1 of 2." Stage: answer.
   * GroundedAI, page break just before "8 bar": the chunk holding the value is never retrieved.
     Answer: "The maximum operating pressure of the HX-200 is Page 1 of 3." Stage: retrieval.
   * GroundedAI, neutral text before the maximum temperature: the passage with "never rises
     above 40 °C" is still retrieved, but the unrelated passage that contained the question
     word "maximum" drops out of the top five, and the question-term guard refuses
     (`terms_not_found`). Stage: answer (the evidence was retrieved).
   * GroundedAI, table rows: "What is the net weight?" is answered with a prose sentence about
     the floor carrying the unit's weight; the table row "Net weight 86 kg" is never chosen.
     A baseline failure, so it is not counted as a flip.
   * Naive baseline: after a page split, it cites the first page of a chunk whose value is on
     the next page (stage: citation); a chunk boundary separates "Net weight" from "86 kg"
     (stage: retrieval).
3. **A passing system is not reported as failing.** The reference control passes 81 / 81; the
   blind control passes 81 / 81 with extraction, retrieval and citation `unobservable`.
4. **Results reproduce from the saved case.** All 49 saved failure cases replay with
   byte-identical PDFs (SHA-256) and the same diagnosis. Two complete runs give identical
   reports.

Decision: **go**.

## Known limits, found during the gate

* `value_change` produced no flips. Each variant is indexed from scratch, so a changed figure
  only tests number handling, which both targets do correctly. The realistic stale-answer risk
  is an index that is updated, or an old and a new edition side by side; those are the next
  edit families.
* The suite is small (11 facts), so intervals are wide. More suites are needed before any
  comparison between targets is meaningful (naive vs grounded: exact McNemar p = 0.41).

## Reproduce

```bash
cd backend
pip install -e .
docstress run --target reference --target naive --target grounded --out runs/gate
docstress replay runs/gate/cases/*.json
pytest tests/docstress
```
