# groundedai-regdocs-test-v2 (held-out test split)

> **Retired: publicly exposed on 2026-12-14.** The raw questions, answers and edition labels of this
> held-out set were public on the development branch for about 30 minutes (17:26 to 17:56 UTC)
> and were then removed from that branch's history
> ([docs/HISTORY_REWRITE_2026-12.md](../../../docs/HISTORY_REWRITE_2026-12.md)). Copies may exist
> outside this repository, so the set is **permanently unsuitable for independent validation**.
> Do not run it again for a release or report new results on it. Its one recorded run
> (2026-12-13) stays in the reports as historical evidence only.

**Protected.** Do not read these questions while developing, and do not tune anything on them.
They are run once, with the settings frozen in `evaluation/gates/release-v2.json`, as described
in `evaluation/PREREGISTRATION_V2.md`.

60 questions on the MHRA guidance on software and AI as a medical device (v1.10g) and on
MDCG 2019-9 (2019 and Rev.1), with the same mix of kinds as the development split.
`editions.jsonl` lists 6 changes between the two editions of MDCG 2019-9 (4 covered by the
change table of Rev.1).

## How the questions were made

- Written by the same separate AI-assisted writing session as the development split, from the
  specification in `SPEC.md` and the extracted text only, without access to GroundedAI's code,
  settings or results. The project's lead did not read the questions before the release run.
- `scripts/check_dataset_evidence.py` confirms that every quote is on its recorded page with
  text clean-up v1 and v2 (t022 and t023 quote headings that recur on several pages; the
  recorded page is one of them).
- No regulatory professional reviewed the questions or labels, and the independent label review
  did not finish. The writer listed doubts about t006, t031, t042, t054, t056, t058-t060, and
  edition changes e005 and e006 (footnotes missing from Rev.1, marked not official).

The documents are not committed: `python scripts/fetch_regulatory_corpus.py` downloads them and
checks the SHA-256 hashes in `manifest.json`.
