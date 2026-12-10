# groundedai-regdocs-dev-v3 (development split)

34 questions on the same four public MDCG guidance documents as `groundedai-regdocs-dev-v2`,
written to cover what that set has little of. Use it to choose methods and settings, never to
report final quality.

| Kind | Count |
|---|---|
| Answerable, most of them worded differently from the document | 23 |
| Answerable only from more than one passage | 3 |
| Unanswerable: the subject is in the documents, the asked detail is not | 8 |

## How the questions were made

- Written on 2026-12-10 **by the same AI-assisted session that developed the answer pipeline**,
  from the text of the documents, after the main design was chosen. The set is therefore not
  independent: results on it are likely to be better than on questions from someone else.
- Every quote was copied from the extracted text. `scripts/check_dataset_evidence.py` confirms
  each quote and page with both clean-up versions and both PDF engines.
- For unanswerable questions, `notes` says what the documents do state.
- No regulatory professional reviewed the questions or labels.
- Two rules of the answer pipeline ("When will ...?" needs a date to come; a measure needs its
  subject in the passages) were added after looking at failures in this set and others. Its
  abstention result is not an unbiased estimate.

The documents are not committed: `python scripts/fetch_regulatory_corpus.py` downloads them and
checks the SHA-256 hashes in `manifest.json`.
