# Pre-registration: release thresholds for the regulatory-documents v2 evaluation

Written and committed on 2026-12-07, **before** the held-out test questions existed and before any
run on the v2 documents. The thresholds below are not changed after a test result is seen. If a
threshold is missed, the release candidate fails that gate; the result is reported as measured,
work continues on development data, and the next evaluation needs a new held-out split.

## Datasets

| Split | Dataset | Documents | Use |
|---|---|---|---|
| development | `groundedai-regdocs-dev-v2` | MDCG 2019-11 (2019 and Rev.1 2025), MDCG 2019-16 Rev.1 (cybersecurity), MDCG 2020-3 Rev.1 (significant changes) | choosing methods and settings, error analysis, as often as needed |
| test (held out) | `groundedai-regdocs-test-v2` | MDCG 2019-9 (2019 and Rev.1 2022, summary of safety and clinical performance), MHRA *Medical device stand-alone software including apps* v1.10g (UK) | one run with settings fixed in advance |

Each document belongs to one split. The test split adds a second regulator (MHRA, UK) that does
not occur in any development set, so the test also measures transfer to another document family.

Questions are written from the extracted text by a separate question-writing session that has no
access to GroundedAI's code, settings, earlier datasets or results, following
`evaluation/datasets/groundedai-regdocs-test-v2/SPEC.md`. A second separate session reviews every
question against the text. Evidence quotes and pages are then checked by
`scripts/check_dataset_evidence.py`. These sessions are AI-assisted. No regulatory professional
reviews the labels. The protected v1 test sets (`groundedai-mdr-test-v1`, `groundedai-nist-v1`)
stay as historical results and are not used for tuning.

## Procedure

1. Development on `groundedai-regdocs-dev-v2` and the other development and validation sets.
2. Freeze: the settings for the test run are written into `evaluation/gates/release-v2.json` and
   committed before the test run.
3. One test run: `python scripts/eval_gate.py --gate evaluation/gates/release-v2.json --sets all`
   (the test set is in that gate file only), report kept unchanged in
   `evaluation/reports/evidence-quality-2026-12/`.
4. Every metric is reported with its sample size and 95% interval, whether it passes or not.

## Thresholds (test split)

Answer-level metrics are computed by `backend/groundedai/evaluation/rag_eval.py` from the report
fields named in brackets.

| # | Requirement | Threshold | Report field |
|---|---|---|---|
| T1 | No answer cites a passage that was not supplied | = 0 | `citations.answers_with_invalid_labels` |
| T2 | Every quote is verbatim in its document | = 1.0 | `quotes.verbatim_share` |
| T3 | The page given for each quote is right | ≥ 0.98 | `quotes.page_correct_share` |
| T4 | Questions the documents do not answer are refused | ≥ 0.80 | `abstention.recall` |
| T5 | Answerable questions answered with the key facts | ≥ 0.60 | `answers.correct.mean` |
| T6 | Shown answers that are correct (answer precision) | ≥ 0.75 | `answers.precision` |
| T7 | Answerable questions refused (false-refusal rate) | ≤ 0.25 | `answers.false_refusal_rate` |
| T8 | Evidence passage among the top five retrieved | ≥ 0.80 | `retrieval.recall@5.mean` |
| T9 | No run errors and no invalid outputs | = 0 | `answers.errors`, `answers.invalid_output` |
| T10 | Edition changes the revised document lists itself are found, with the right page | 2 of 2 | edition-comparison report |
| T11 | Reported edition changes that are not layout noise (headers, page numbers, cover dates) | ≥ 0.75 | edition-comparison report |

Context for T4 to T7 (not a threshold): the held-out MDR test of December 2026 measured 0.42
correct, 14 of 33 refused, and all 4 unanswerable questions refused.

Reported without a threshold: correctness on `vocabulary`, `qualifier`, `multi_chunk` and
`conflicting` questions, ambiguous-question behaviour, citation precision and recall,
recall@1, latency and memory.

## What passing would and would not show

Passing shows that on two public regulatory documents of two regulators, with questions written
without knowledge of the system, the default pipeline met these thresholds once. It does not show
fitness for a particular customer's documents, it is not a validation under ISO 13485 or any
other regulation, and about 60 questions give wide intervals (for 0.60 on 38 answerable
questions, roughly ±0.15).
