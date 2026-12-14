# groundedai-regdocs-dev-v5 (development challenge set)

18 questions on the development documents (MDCG 2019-16 Rev.1, MDCG 2020-3 Rev.1, MDCG 2019-11
Rev.1), written to work on the answer types that were weakest in the December 2026 release run:
lists (1 of 4 correct there), procedures (3 of 8) and questions in everyday words (3 of 10).

| Kind | Count |
|---|---|
| Lists: every item, or the named items, must be in the answer | 12 |
| Procedures and steps | 4 |
| Everyday wording for the document's terms | 5 |
| Unanswerable: the subject is in the document, the asked detail is not | 3 |

(A question can have more than one tag.)

## What this set is, and what it is not

- **Development data.** It was written on 2026-12-14 by the AI-assisted session that develops the
  answer pipeline, after reading the development documents. It was used to find and check the
  fixes of that day. Results on it are development results and must never be reported as
  independent validation or as release evidence.
- It was written **without** looking at the questions or answers of `groundedai-regdocs-test-v2`;
  only that run's totals per tag were known (lists, procedures, vocabulary were weak).
- Every quote was copied from the extracted text. `scripts/check_dataset_evidence.py` confirms
  each quote and page with both clean-up versions and both PDF engines.
- No regulatory professional reviewed the questions or labels.

The documents are not committed: `python scripts/fetch_regulatory_corpus.py` downloads them and
checks the SHA-256 hashes in `manifest.json`.
