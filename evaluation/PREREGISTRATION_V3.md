# Pre-registration: the next held-out regulatory test (v3)

Written on 2026-12-14, after the single run on `groundedai-regdocs-test-v2` failed answer
precision (T6) and the edition-noise threshold (T11)
([EVIDENCE_QUALITY_2026-12.md](../docs/EVIDENCE_QUALITY_2026-12.md)). regdocs-test-v2 is now
used: any change made after its run may only be measured on a new split. This page fixes that
split's procedure and thresholds **before any of its questions exist**. The thresholds are not
changed after a result is seen.

## Documents

Public guidance that does not occur in any existing dataset of this repository (the list is in
the `manifest.json` files: MDCG 2019-9, 2019-11, 2019-16, 2020-1, 2020-3, 2021-24, Regulation
(EU) 2017/745, the MHRA stand-alone software guidance, NIST publications and the synthetic
sets). The split must contain:

* at least one IVDR document (Regulation (EU) 2017/746 or MDCG guidance on in vitro diagnostic
  devices), because IVDR is not in any set yet;
* one guidance document in two editions whose later edition lists its changes, for T10 and T11;
* documents of at least two publishers;
* about 60 questions: at least 40 answerable, at least 10 unanswerable or out of scope, at least
  5 that need more than one passage, at least 5 with a numeric answer or a table, and at least 4
  where two documents or two editions give different values (conflicting sources, which
  regdocs-test-v2 did not have).

Each PDF is fetched by `scripts/fetch_regulatory_corpus.py` with its SHA-256 recorded in the
manifest, and is not committed.

## Who writes the questions

The questions, labels and edition changes are written by a person or session that has no
access to GroundedAI's code, settings, datasets or results, from the extracted text only,
following the specification of regdocs-test-v2 (`groundedai-regdocs-test-v2/SPEC.md`) with the
counts above. A second, separate review checks every question against the text.
`scripts/check_dataset_evidence.py` must pass. The development work on GroundedAI does not see
the questions until the single run.

**Storage (added 2026-12-14, before any question of this split exists).** The questions, labels
and edition changes of this split are kept outside the public repository until after the single
run; only the specification, the document manifest and the README are committed before it. The
earlier held-out sets `groundedai-regdocs-test-v2` and `groundedai-mdr-test-v1` were published on
the development branch by mistake on 2026-12-14 and are retired
([docs/HISTORY_REWRITE_2026-12.md](../docs/HISTORY_REWRITE_2026-12.md)); none of their documents
or questions may be reused here.

## Procedure

1. Development continues on the development and validation sets only
   (`evaluation/gates/full-development.json` and `regression.json` must keep passing).
2. The settings of the run are written into `evaluation/gates/release-v3.json` and committed,
   with `"frozen": true`, before the run.
3. One run: `python scripts/eval_gate.py --gate evaluation/gates/release-v3.json --sets all` and
   `python scripts/eval_editions.py evaluation/datasets/groundedai-regdocs-test-v3`, reports kept
   unchanged in `evaluation/reports/<round>/`, on mains power.
4. Every metric is reported with its sample size and 95% interval, met or not.

## Thresholds

The same as v2 (`PREREGISTRATION_V2.md`), so the two runs can be compared:

| # | Requirement | Threshold |
|---|---|---|
| T1 | Answers citing a passage that was not supplied | = 0 |
| T2 | Quotes verbatim | = 1.0 |
| T3 | Quotes on the right page | ≥ 0.98 |
| T4 | Unanswerable questions refused | ≥ 0.80 |
| T5 | Answerable questions correct | ≥ 0.60 |
| T6 | Shown answers correct (precision) | ≥ 0.75 |
| T7 | False refusals | ≤ 0.25 |
| T8 | Evidence among the top 5 passages | ≥ 0.80 |
| T9 | Errors and invalid outputs | = 0 |
| T10 | Changes the revised document lists itself, found on the right page | all |
| T11 | Reported edition changes that are not layout noise | ≥ 0.75 |

Added, reported without threshold: conflicting-sources questions where both values are shown,
and the share of wrong answers among answers shown for each question tag.

## Status

No question of this split exists yet (2026-12-14). Writing them is the next step and is outside
what the development work may do itself.
