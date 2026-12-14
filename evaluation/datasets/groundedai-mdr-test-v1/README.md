# groundedai-mdr-test-v1 (test) and groundedai-mdr-dev-v1 (development)

> **Retired: publicly exposed on 2026-12-14.** The raw questions and answers of the test split of this
> held-out set were public on the development branch for about 30 minutes (17:26 to 17:56 UTC)
> and were then removed from that branch's history
> ([docs/HISTORY_REWRITE_2026-12.md](../../../docs/HISTORY_REWRITE_2026-12.md)). Copies may exist
> outside this repository, so the set is **permanently unsuitable for independent validation**.
> Do not run it again for a release or report new results on it. Its one recorded run
> (2026-12-07) stays in the reports as historical evidence only.

Question sets on **public EU medical-device regulatory documents**: Regulation (EU) 2017/745
(MDR) and guidance of the Medical Device Coordination Group (MDCG). They measure GroundedAI on
the kind of document its regulatory workflow is meant for: long, dense, numbered legal text
with cross-references, definitions and similar provisions that differ only in one value.

The documents are not committed. Download them and check their hashes with:

```bash
python scripts/fetch_regulatory_corpus.py        # downloads the PDFs, refuses changed files
python scripts/check_dataset_evidence.py evaluation/datasets/groundedai-mdr-dev-v1 evaluation/datasets/groundedai-mdr-test-v1
python scripts/rag_eval.py --dataset evaluation/datasets/groundedai-mdr-dev-v1 --generator extractive --out dev.json
```

## Splits

Each document belongs to one split only.

| Split | Dataset | Documents | Questions |
|---|---|---|---|
| development | `groundedai-mdr-dev-v1` | MDCG 2019-11 Rev.1 (software qualification and classification, June 2025, 36 pages), MDCG 2020-1 (clinical evaluation of medical device software, March 2020, 22 pages) | 24 |
| test | `groundedai-mdr-test-v1` | Regulation (EU) 2017/745 as published in OJ L 117 of 5 May 2017 (175 pages), MDCG 2021-24 Rev.1 (classification of medical devices, April 2026, 59 pages) | 37 |

The development split is for choosing settings and for diagnosing errors. The test split is run
only with settings fixed in advance; every reported test number names its settings, and a
change made after seeing a test result makes later test numbers no longer held-out.

## How the questions were written

All questions, key facts and evidence quotes were written on 2026-12-07 by one author (the
project's developer) from the text GroundedAI extracts from the PDFs, **before** any retrieval or
answer run on these documents. Evidence quotes are copied from that text and checked by
`scripts/check_dataset_evidence.py`: each must occur in its document with both text clean-up
versions (v1 and v2), on the page recorded in `evidence_pages`.

Categories: direct facts and numerical values (development 15, test 27; tags `numeric`, `date`,
`entity`, `terminology`), multi-passage questions (1 and 2), questions the documents do not
answer and that must be refused (4 and 4; tag `near-miss` when a passage on the same subject
exists, for example the MDR's article on notified-body fee lists for a question asking for an
amount), and paraphrases (4 and 4, tag `paraphrase:<id>`: the same question as an earlier one in
other words, e.g. "makers of class III devices" for "manufacturers").

Questions whose fact is stated in both documents of a split (durations of use, the "strictest
rule" principle) are scoped to one document, so that the evidence is complete; the other
questions are scoped to the document that contains the evidence, as a user would choose it under
"Search in". Refusal questions are asked against both documents of the split.

## Limitations

- One author wrote the questions and the labels; there is no second annotator and no review by
  a regulatory professional. The labels state what the documents say, not legal advice.
- 37 test questions give wide confidence intervals; reports include 95% bootstrap intervals.
- Key facts are matched as strings ("10 years|ten years"), which can miss a correct answer
  worded differently.
- The MDR file is the original 2017 text, not the consolidated version: answers about the
  transitional provisions (Article 120) are out of date for current practice. The benchmark
  measures whether answers are faithful to the supplied document, not whether the document is
  current.
- English only; all documents are text-based PDFs (no scanned pages except blank ones).
