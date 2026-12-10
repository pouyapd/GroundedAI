# groundedai-regdocs-dev-v4 (development split)

28 questions asked against a **whole workspace**: no document is chosen, and the workspace holds
the same four MDCG guidance documents as `groundedai-regdocs-dev-v2`, two of them editions of one
text. The earlier regulatory sets name the document in the question and search only that one, so
they could not show how well the right document is found. Use this set to choose methods and
settings, never to report final quality.

| Kind | Count |
|---|---|
| Answerable in everyday words | 18 |
| Two questions in one, three of the four answered in two different documents | 4 |
| Unanswerable: the subject is in the documents, the asked detail is not | 6 |

## How the questions were made

- Written on 2026-12-10 **by the same AI-assisted session that developed the answer pipeline**,
  after trying the application with these documents. The set is not independent: results on it
  are likely to be better than on questions from someone else.
- Every quote was copied from the extracted text. `scripts/check_dataset_evidence.py` confirms
  each quote and page with both clean-up versions and both PDF engines.
- Where both editions state the same, the evidence names Rev.1. An answer quoted from the other
  edition can be correct and still count as a miss for recall and citation precision.
- No regulatory professional reviewed the questions or labels.
- The set was then used to choose the search and scoring changes of 2026-12-10 (searching each
  part, document titles for ranking, passage-aware sentence choice). Its results after that date
  are development results.

The documents are not committed: `python scripts/fetch_regulatory_corpus.py` downloads them and
checks the SHA-256 hashes in `manifest.json`.
