# groundedai-regdocs-dev-v2 (development split)

60 questions on four public MDCG guidance documents: MDCG 2019-11 (October 2019 and Rev.1,
June 2025), MDCG 2019-16 Rev.1 and MDCG 2020-3 Rev.1. Use it to choose methods and settings,
never to report final quality; the held-out split is `groundedai-regdocs-test-v2`
(see `evaluation/PREREGISTRATION_V2.md`).

| Kind | Count |
|---|---|
| Direct factual | 20 |
| Vocabulary (worded differently from the document) | 10 |
| Qualifier (the answer depends on a condition or exception) | 8 |
| multi_chunk | 5 |
| unanswerable | 6 |
| out_of_scope | 4 |
| ambiguous | 3 |
| conflicting (the two editions differ) | 4 |

`editions.jsonl` lists 62 changes between the two editions of MDCG 2019-11, 35 of them covered
by the change table of Rev.1 (`official`). `EDITIONS.md` explains how the list was made.

## How the questions were made

- Written on 2026-12-07/08 by a separate AI-assisted writing session that received only the
  specification ([`SPEC.md`](https://github.com/pouyapd/GroundedAI/blob/groundedai-dev-final/evaluation/datasets/groundedai-regdocs-test-v2/SPEC.md), archived in the
  tag `groundedai-dev-final`) and the extracted text of the
  documents. It had no access to GroundedAI's code, settings, datasets or results.
- Every quote was copied from the extracted text; `scripts/check_dataset_evidence.py` confirms
  that each quote is on its recorded page with text clean-up v1 and v2.
- For unanswerable and out-of-scope questions, `notes` lists the terms searched for to confirm
  the detail is not in the documents.
- No regulatory professional reviewed the questions or labels. An independent label review was
  started but did not finish; labels may contain errors. The writer listed its own doubts about
  d023, d030, d036, d054-d056 and d060.

The documents are not committed: `python scripts/fetch_regulatory_corpus.py` downloads them and
checks the SHA-256 hashes in `manifest.json`.
