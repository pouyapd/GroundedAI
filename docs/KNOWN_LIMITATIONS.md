# Known limitations

Each item says what is limited, how it shows, and the measurement behind it. Figures come from
the reports named; none of them is a guarantee about other documents. Last updated 2026-12-07
(branch `upgrade/hardening-2026-12`).

## Answers

**The extractive generator refuses many answerable questions.** It answers only with sentences
from the retrieved passages, and its relevance gate refuses when a content word of the question
appears in no passage. That keeps refusals of unanswerable questions reliable, but a question that
uses other words than the document ("deadline" for "within 15 days", "maker" for "manufacturer")
is refused.

| Set | Answerable questions correct | False refusals | Unanswerable questions refused |
|---|---|---|---|
| MDR test (held out, first run) | 14 of 33 (0.42) | 14 of 33 | 4 of 4 |
| NIST test (protected, used before) | 25 of 40 (0.625) | 10 of 40 | 4 of 6 |
| MDR development | 12 of 20 (0.60) | 4 of 20 | 4 of 4 |

On the MDR test, all 14 false refusals came from the relevance gate: in 8 the evidence had been
retrieved, in 6 it had not. Relevance v3 (2026-12) removed refusals caused by function words and
framing verbs on the development sets; it changed nothing on the NIST test. Reports:
`evaluation/reports/hardening-2026-12/`.

**A verbatim quote is not a correct answer.** Every quote shown is found word for word on the
page given (100% on every set), but on the MDR test 5 answers quoted real text that does not
answer the question. Read the quote and its page.

**The claim check is lexical.** It asks whether a statement's words and figures occur in a
retrieved passage, not whether the passage means the same. It misses negation, swapped
entities, a different unit ("£1 per minute" for "£1 per 15 minutes"), and true statements about
something other than what was asked. The NLI meaning check exists only in the browser demo and is
a model's judgement.

**Language models are optional and small.** Tested local models (qwen2.5:1.5b in Ollama,
Qwen2.5-1.5B in the browser) usually find the fact but rarely follow the citation format and
sometimes answer questions they should refuse. The LoRA-fine-tuned model is not used: it answered
fewer real-document questions correctly ([FINETUNING.md](FINETUNING.md)).

## Retrieval

**The default embedder matches words, not meaning.** The hashing embedder needs no model and
fits a 512 MB server. The optional bge-small model ranks better (MDR development: recall@1 0.25
to 0.60, recall@5 0.65 to 0.80) but did not raise correct answers with the extractive generator
(0.60 to 0.60 on MDR development, 0.667 to 0.600 on NIST validation), adds about 590 MiB of
memory for PyTorch and made questions 2 to 4 times slower on the development laptop (measured on battery
power). It stays optional ([MODELS.md](MODELS.md)).

**Recall on long regulations is modest.** On the MDR test (the 175-page regulation and a 59-page
guidance document) the evidence was in the top 5 passages for 68% of questions.

## Documents

* **OCR needs the `ocr` extra and a model download.** Scanned pages are read by OCR (RapidOCR
  with PaddleOCR PP-OCRv5 mobile models on ONNX Runtime) when `pip install -e 'backend[ocr]'` and
  `groundedai models download ocr-latin` have been run and `GROUNDEDAI_OCR` is `auto` (default).
  Each page read by OCR must reach a mean recognition confidence of 0.8
  (`GROUNDEDAI_OCR_MIN_CONFIDENCE`); pages below it, pages beyond `GROUNDEDAI_OCR_MAX_PAGES` (50)
  and all scanned pages when OCR is off or not installed are not searched. Each document lists
  them with the reason, and every "not enough evidence" answer names them. Passages from OCR
  pages are marked "Read by OCR": recognition errors are possible (1.0 to 1.6 % of characters on
  rendered MDCG pages), so check quotes from them against the page. OCR takes several seconds
  per page on a laptop CPU. Handwriting, rotated pages and non-Latin scripts are not supported.
* **No table or image understanding.** Table cells are extracted as running text in pypdf's order.
* **English-focused.** Text clean-up, word-form matching, the relevance gate's word lists and the
  claim check are written for English. Other languages can be uploaded and searched by words but
  have not been evaluated.
* **Running-header removal can remove real text** in rare layouts (a repeated table header, pages
  whose lines all sit at the page edges).
* **Page limits.** The default limit is 300 pages; the free cloud instance allows 100 pages and
  5 MB, so it refuses the 175-page MDR. Indexing the two MDR test documents (1,251 chunks) peaked
  at 143 MB of process memory and took 26 s on the development laptop; the free instance has 0.1
  CPU, and a higher limit there has not been measured.
* **A quote's page is the page on which it starts.**

## Versions and conflicts

* **Changes between real editions are still missed.** The question-time check found 0 of 4
  changes between the 2017 and 2025 editions of NIST SP 800-63B (protected test; no false
  reports on the other 49 questions). Between fictional editions it reports 16 of 18 expected
  conflicts with no false report (`groundedai-versions-v1`, development and validation
  questions). One miss is a question the relevance gate refused (c01); in the other (n04) the
  answer quotes both editions' amounts, "20p" and "25p", but amounts written in pence with "p"
  are not read as figures, so there is nothing to compare.
* **There is no document-to-document comparison.** The check runs when a question retrieves
  passages from two editions; it does not list all changes between two versions.
* **It never decides which source is right**, and it can pair statements about different groups
  when a sentence does not name its group.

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
* **The NIST test set has been used in earlier rounds.** Its figures are not an unbiased estimate.
  The MDR test set has now been run once; after any change made because of it, a new test split is
  needed.
* **The MDR corpus is the original 2017 text** (OJ L 117), not the consolidated version, so later
  amendments, for example to the transitional provisions, are not in it. IVDR documents are not in
  the benchmark.
* **No customer validation.** No customer or regulatory consultant has used or assessed
  GroundedAI; there is no evidence yet of demand or of fitness for their work.
