# Known limitations

Each item says what is limited, how it shows, and the measurement behind it. Figures come from
the reports named; none of them is a guarantee about other documents. Last updated 2026-12-12
(branch `upgrade/evidence-quality-2026-12`).

## Two qualities

Most limits differ between the two modes (`GROUNDEDAI_QUALITY`, [MODELS.md](MODELS.md)):

* **full** (local models downloaded; the default when they are there): search by meaning,
  reranking, answer scoring, OCR. Needs about 250 MB of models and about 0.7 GB of memory.
* **light** (no model; the free cloud instance and the browser demo): words only.

## Answers

**Answers are sentences copied from the documents, not written text.** The extractive generator
picks the sentences that answer the question best; it does not combine facts from several
sentences into one statement, convert units or reason. A question whose answer is spread over a
table or needs a calculation gets the sentences, not the result.

**Full quality, development sets** (report `evaluation/reports/local/full-dev/`, limits in
`evaluation/gates/full-development.json`):

| Set | Answerable correct | Precision of shown answers | False refusals | Unanswerable refused | Evidence in top 5 |
|---|---|---|---|---|---|
| regdocs-dev-v2 (MDCG, 4 documents) | 34 of 43 (0.79) | 0.81 | 1 of 43 | 10 of 10 | 0.90 |
| regdocs-dev-v3 (reworded, multi-part) | 21 of 26 (0.81) | 0.78 | 1 of 26 | 6 of 8 | 0.98 |
| regdocs-dev-v4 (whole workspace) | 17 of 22 (0.77) | 0.81 | 2 of 22 | 5 of 6 | 0.89 |
| mdr-dev-v1 | 16 of 20 (0.80) | 0.80 | 0 | 4 of 4 | 0.90 |
| nist-val-v1 | 11 of 15 (0.73) | 0.69 | 0 | 2 of 3 | 0.93 |

These sets were used to develop the pipeline, so they overstate quality on new documents. The
held-out result is in [EVIDENCE_QUALITY_2026-12.md](EVIDENCE_QUALITY_2026-12.md).

**About one shown answer in five is wrong.** Precision 0.69 to 0.81 on the regulatory sets: the
answer quotes real text from the right document, but not the sentence that answers the
question, or only part of a list. Typical cases: a list item quoted without the heading it
stands under (the answer then says "From a list: check on the page which heading it stands
under"), and a nearby sentence about a related rule.

**Some unanswerable questions are answered.** 2 of 8 on regdocs-dev-v3 and 1 of 6 on
regdocs-dev-v4: a passage that shares the question's words is quoted although it does not
answer it. The light mode refuses these more reliably but refuses many answerable questions too.

**A verbatim quote is not a correct answer.** Every quote shown is found word for word on the
page given (100% on every set, both modes). Read the quote and its page.

**The claim check is lexical.** It asks whether a statement's words and figures occur in a
retrieved passage, not whether the passage means the same. The NLI meaning check exists only in
the browser demo.

**Light mode** keeps the earlier limits: it refuses questions worded differently from the
document (held-out MDR test of 2026-12-07: 14 of 33 correct, 14 false refusals).

**Language models are optional and small.** Tested local models (qwen2.5:1.5b in Ollama,
Qwen2.5-1.5B in the browser) usually find the fact but rarely follow the citation format and
sometimes answer questions they should refuse. The LoRA-fine-tuned model is not used
([FINETUNING.md](FINETUNING.md)).

## Documents

* **OCR of scanned pages is slower and less exact.** Pages without a text layer are read by OCR
  (RapidOCR, PP-OCRv5 mobile models) in full quality. Each page must reach a mean recognition
  confidence of 0.8 (`GROUNDEDAI_OCR_MIN_CONFIDENCE`); pages below it and pages beyond
  `GROUNDEDAI_OCR_MAX_PAGES` (50) are listed as not searched, with the reason, and named in
  refusals. OCR passages are marked "Read by OCR". On scanned copies of two development documents
  (150 dpi, slightly turned, JPEG; `scripts/eval_scanned.py`) fewer questions were answered
  correctly than on the originals; figures in [EVIDENCE_QUALITY_2026-12.md](EVIDENCE_QUALITY_2026-12.md).
  OCR cannot see type size, so footnote markers stay glued to words ("valid7"). A page takes
  several seconds on a laptop CPU. Handwriting, rotated pages and non-Latin scripts are not
  supported. In light mode scanned pages are not read.
* **Tables are read as running text.** Cells come in the order of the PDF's text; a table's
  structure (which cell belongs to which column header) is not kept.
* **English-focused.** Text clean-up, word matching, the relevance rules and the models are for
  English.
* **Running-header removal can remove real text** in rare layouts (a repeated table header, pages
  whose lines all sit at the page edges).
* **Page limits.** The default limit is 300 pages; the free cloud instance allows 100 pages and
  5 MB.
* **A quote's page is the page on which it starts.**

## Editions and conflicts

* **The edition comparison lists sentences, not meaning.** It aligns the sentences of two
  editions and lists changed, added and removed ones with their pages, pointing out changed
  figures, units, signs, limits, obligation words, classes and references. It does not judge
  whether a change matters, and a reworded sentence whose words changed by more than half is
  listed as one removal and one addition. On the development pair (MDCG 2019-11, 2019 and Rev.1)
  it found all 35 changes the revision lists itself, on the right page; 106 of 107 reported
  changes were not layout noise.
* **Answers to a question across two editions** show a note when the editions' quoted values
  differ (16 of 18 expected conflicts between fictional editions, no false report). It never
  decides which edition applies.
* **Real NIST edition changes:** the question-time check found 0 of 4 changes between the 2017
  and 2025 editions of NIST SP 800-63B in light mode (protected test). It has not been run again
  in full quality: the set has been used before and is not an unbiased test.

## Security and operations

* **Tenants, not users.** A key is shared by its holders; there are no accounts, roles within a
  tenant, per-document permissions, key rotation without restart, or read audit log.
* **Rate limits are per process and in memory.** Several replicas need a shared limiter.
* **No encryption at rest** by the application.
* **The free cloud instance sleeps** after 15 minutes; the first request then takes about a
  minute.
* **Prompt injection is reduced, not prevented.** Instruction-like passages are flagged and never
  count as evidence, but paraphrased attacks can pass the pattern list, and a language model can
  still follow them.

## Evaluation

* **Small, single-author datasets.** The MDR sets (24 development and 37 test questions) and the
  NIST sets were written and labelled by one person, with no second annotator.
* **The NIST test set has been used in earlier rounds,** and its questions are public in this
  repository. Its figures are not an unbiased estimate.
* **The two regulatory held-out sets are retired.** `groundedai-mdr-test-v1` (run once on
  2026-12-07) and `groundedai-regdocs-test-v2` (run once on 2026-12-13) were published on the
  development branch by mistake on 2026-12-14 for about 30 minutes, then removed from its history
  ([HISTORY_REWRITE_2026-12.md](HISTORY_REWRITE_2026-12.md)). They are not used for validation
  again; the next held-out test needs a new split (`evaluation/PREREGISTRATION_V3.md`).
* **The MDR corpus is the original 2017 text** (OJ L 117), not the consolidated version, so later
  amendments, for example to the transitional provisions, are not in it. IVDR documents are not in
  the benchmark.
* **No customer validation.** No customer or regulatory consultant has used or assessed
  GroundedAI; there is no evidence yet of demand or of fitness for their work.
