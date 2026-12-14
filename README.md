<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
  <img alt="GroundedAI: answers from your documents, with every citation checked" src="docs/assets/banner-light.svg" width="100%">
</picture>

<p align="center">
  <a href="https://github.com/pouyapd/GroundedAI/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/pouyapd/GroundedAI/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Python 3.12 and 3.13" src="https://img.shields.io/badge/python-3.12%20%7C%203.13-3776ab">
  <img alt="FastAPI, LangChain, React" src="https://img.shields.io/badge/FastAPI%20%C2%B7%20LangChain%20%C2%B7%20React-bf3989">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-2ea043"></a>
</p>

# GroundedAI

**Ask questions about your PDFs and get answers whose evidence you can check: every statement comes with the exact quote and page it rests on, and with a list of the checks that ran and what they found.**

<p align="center">
  <a href="https://pouyapd.github.io/GroundedAI/"><img src="https://img.shields.io/badge/▶%20Try%20the%20live%20demo-runs%20in%20your%20browser-2ea043?style=for-the-badge" alt="Try the live browser demo"></a>
</p>

The [live demo](https://pouyapd.github.io/GroundedAI/) is the real application running in your
browser tab (Python compiled to WebAssembly). No account and no server: what you type or upload
stays in your browser.

<p align="center">
  <img src="docs/images/demo-checks-meaning.png" width="860"
       alt="The live demo answering the ferry ticket question: the answer with its source label, the statement's quote and page, the meaning check (NLI) saying the statement is entailed by passage S1, and the table of checks that ran: retrieval, citation labels, lexical match, added details (not checked: optional rule, off by default), question relevance, meaning, and answer correctness not assessed">
</p>
<p align="center"><sub>A screenshot of the deployed demo (2026-11-15) with the optional meaning check switched on.</sub></p>

**What it does**

- **Evidence for each statement:** the supporting sentence, quoted exactly, with its page and source label.
- **Separate checks, never one score:** retrieval, citation labels, lexical match, question relevance and, optionally, added details (a
  lexical rule, off by default) and meaning (an NLI model) are shown as separate rows. Answer
  correctness is never claimed.
- **Refusals that say why:** when the passages do not mention what the question asks about, the
  extractive generator says which words are missing instead of answering.
- **Disagreements between sources:** two documents, or two editions of one document, that state
  different values or requirements are shown with both quotes, editions and pages. GroundedAI
  does not decide which one is right.
- **Local-first:** a deterministic extractive generator, a local model through Ollama or
  transformers, or Qwen2.5-1.5B on your GPU in the browser. No paid API is needed.
- **Operations:** FastAPI, SQLite or PostgreSQL + pgvector, migrations, safe re-indexing after a
  settings change, health checks, metrics, Docker, CI.

> **Important:** a checked citation is not a correct answer. The default claim check compares
> words and figures; the optional NLI check is a model's judgement, not proof. Open the source
> before relying on an answer. This is a research and portfolio prototype, evaluated on small
> datasets written mostly by its author.

**Built with:** Python 3.12, FastAPI, LangChain, SQLAlchemy + Alembic, SQLite FTS5 or
PostgreSQL + pgvector, sentence-transformers, Ollama, React 19 + TypeScript (Vite), Pyodide,
WebLLM, ONNX Runtime Web, pytest, Playwright, Docker, GitHub Actions.

<p align="center">
  <a href="#status">Status</a> ·
  <a href="#live-demo">Live demo</a> ·
  <a href="#cloud-api">Cloud API</a> ·
  <a href="#architecture">Architecture</a> ·
  <a href="#how-a-question-is-answered">Pipeline</a> ·
  <a href="#results">Results</a> ·
  <a href="#limitations">Limitations</a> ·
  <a href="#engineering-challenges">Engineering challenges</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#future-work">Future work</a>
</p>

## Status

| | |
|---|---|
| **Implemented and tested** | full quality with three local ONNX models (search by meaning, reranking, answer-sentence scoring, OCR of scanned pages); edition comparison of two documents with pages, changed figures and exports; questions to a whole workspace; upload checks and PDF extraction with pages; hybrid retrieval (BM25 + vectors, RRF); three generators; citation-label check; lexical claim check with exact quotes; optional added-detail flag (off by default); question-relevance check and refusal (extractive); disagreement check across documents and editions; safe bulk re-indexing; per-tenant API keys with document isolation and operator-only endpoints; pages without a text layer named in refusals; browser demo with an optional in-page language model, an optional NLI meaning check and optional storage of documents in the browser; an answer-quality regression gate in CI |
| **Evaluated** | public EU medical-device documents (MDR and MDCG guidance: 24 development and 37 held-out test questions, [results](#eu-medical-device-documents-december-2026)); synthetic sets (development, 56-question evaluation, 30 held-out conflict cases); real NIST PDFs (53 test questions, 108 hand-written test claims, validation and fictional-edition sets), each change compared with the previous defaults ([round 3](docs/RELIABILITY_V3.md), [round 2](docs/RESEARCH_EVALUATION.md)); LoRA fine-tuning of Qwen2.5-1.5B-Instruct on a free Colab T4, base against adapter ([results](#lora-fine-tuning-of-the-answer-model-november-2026)): format and refusals improved, correctness on real PDFs fell, so the adapter is not used |
| **Deployed** | the browser demo on GitHub Pages ([live](https://pouyapd.github.io/GroundedAI/)); the API on Render's free tier with a free Neon PostgreSQL + pgvector database ([cloud API](#cloud-api)), key-protected, checked end to end on the live URL |
| **Incomplete** | the meaning check is not part of the server API |
| **Known weaknesses** | in full quality, about 4 in 10 answers shown on the held-out regulatory test were wrong (precision 0.60, threshold 0.75): a related sentence or part of a list is quoted; scanned pages lose about a quarter of the correct answers; in light mode many answerable questions are refused; keys per tenant, no user accounts; small datasets ([all limitations](docs/KNOWN_LIMITATIONS.md)) |
| **Readiness** | the December 2026 release candidate **failed its pre-registered held-out gate** (precision and edition-comparison noise); not production-ready for confidential or regulated documents; suitable for technical evaluation on public documents, locally or in Docker Compose ([report](docs/EVIDENCE_QUALITY_2026-12.md), [release readiness](docs/RELEASE_READINESS.md)) |

## Live demo

**[Open the live demo →](https://pouyapd.github.io/GroundedAI/)**

- **The real backend, in your browser.** GroundedAI's Python code runs as WebAssembly
  (Pyodide): upload checks, PDF extraction, hybrid retrieval, the prompt and every check. Two
  synthetic sample PDFs are loaded, with example questions; you can also upload a PDF.
- **Two answer generators.** The *extractive* generator selects sentences from the retrieved
  passages by word matching; it is deterministic, instant and not a language model, and refuses
  when the passages do not mention what is asked. The optional *Qwen2.5-1.5B-Instruct* runs on
  your GPU through WebLLM and WebGPU (about 880 MB once, then cached); it handles freer wording
  but can still be wrong. Both go through the same checks.
- **Optional meaning check.** An NLI model (DeBERTa-v3-xsmall, int8 ONNX) runs on your CPU with
  ONNX Runtime Web (about 111 MB once, then cached; about 0.6 GB of memory while on). It marks
  each statement as entailed, contradicted or not entailed by the closest passage sentences.
- **Limits.** The first load takes about 15–60 s. The demo uses a hashing embedder (word
  overlap, not meaning). Your documents stay in the browser: by default they are gone after a
  reload; tick *Keep my documents in this browser after a reload* to keep them in this
  browser's storage until you switch it off or reset the demo. Details:
  [docs/ONLINE_DEMO.md](docs/ONLINE_DEMO.md), [docs/PRIVACY.md](docs/PRIVACY.md).

## Cloud API

**[groundedai-api-jyza.onrender.com](https://groundedai-api-jyza.onrender.com)** ·
**[API documentation](https://groundedai-api-jyza.onrender.com/docs)** ·
[`/health`](https://groundedai-api-jyza.onrender.com/health) ·
[`/ready`](https://groundedai-api-jyza.onrender.com/ready)

The same FastAPI application and web UI also run as a server: the repository's Dockerfile on a
free Render web service, with a free Neon PostgreSQL database that has pgvector (both in
Frankfurt). The container runs the database migrations before it starts; `/ready` reports the
database, the migration head and the vector column.

- **Protected.** The service runs with `GROUNDEDAI_ENV=production`: document, question,
  evaluation and metrics endpoints need an `X-API-Key` (available on request); `/docs`, `/health` and
  `/ready` are public. CORS allows only the service's own origin; uploads are limited to 5 MB
  and 100 pages and checked by content. Secrets are set in Render, never in the repository.
- **Verified on the live URL** with [`scripts/check_cloud_deployment.py`](scripts/check_cloud_deployment.py):
  19 of 19 checks (auth refusals, upload validation, two PDFs uploaded and indexed into
  PostgreSQL, answers with the quoted page), again after a redeploy.
- **Free-tier limits.** The service sleeps after 15 minutes without traffic, and the first
  request then takes about a minute. 512 MB and 0.1 CPU: the server uses the extractive
  generator and the hashing embedder; no language model runs on it. The optional Qwen model and
  the NLI meaning check exist only in the browser demo. Uploaded originals are not kept: the
  container disk is reset on every restart, while the indexed text stays in the database.

Configuration, provider choice and how to deploy your own copy:
[docs/DEPLOYMENT.md, section 5](docs/DEPLOYMENT.md#5-cloud-api-render-free-tier--neon-postgresql)
and [`render.yaml`](render.yaml).

## How answers are checked

Each statement gets one status. By default, the claim checker asks whether the statement's words and figures were **found** in a retrieved passage. This is lexical evidence matching, not semantic entailment, factual validation or a check that the answer addresses the question.

| Status shown | Meaning |
|---|---|
| Lexical match in cited passage | the cited passage meets the rule-based word-and-figure overlap threshold |
| Passage matched, not cited by model | another retrieved passage meets the threshold; GroundedAI attaches that evidence |
| Lexical match in another passage | the model's cited passage did not match, but another retrieved passage did |
| Partial lexical match | some statement content overlaps, but the passage does not meet the threshold |
| No lexical match in retrieved passages | no retrieved passage meets the matching rule |

The answer can also be *Not enough evidence* or *Invalid model output* (no usable answer text),
and it can come with warnings: conflicting sources (with both quotes), invented citation labels,
and instruction-like source text. Quotes are always the document's own text, with character
offsets.

The comparison is lexical and rule-based: word forms, figures with units, dates and limit
words such as "at least". `claims-v1` is the default. `claims-v2` is opt-in
(`GROUNDEDAI_CLAIM_CHECK=claims-v2`): it judges each statement on the few sentences that carry
it, reads equivalent wordings, ordinals and names, and compares negation sentence by sentence.
It stays opt-in because its gains were measured on development data that was also used to
design it ([details](docs/RELIABILITY_V2.md)).

## Architecture

```mermaid
flowchart LR
  UI["React UI"] --> API["FastAPI /api/v1"]
  CLI["CLI"] --> SVC
  API --> SVC["Services: ingestion · QA · evaluation · status"]
  SVC --> RET["Retrieval: BM25 + vectors → RRF → optional rerank"]
  RET --> DB[("SQLite FTS5 + vectors  or  PostgreSQL + pgvector")]
  SVC --> PRE["Before generation: disagreement check · injection flags"]
  SVC --> GEN["LangChain prompt → generator (extractive demo · Ollama · transformers)"]
  SVC --> CHK["After generation: citation check · claim check · refusal detection"]
```

Upload → validate → extract text with page numbers → chunk → embed and index → retrieve →
check for disagreement and planted instructions → generate from numbered passages → validate
citations and check every statement → answer with quotes, pages and warnings. Design
decisions: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

The [live demo](docs/ONLINE_DEMO.md) runs this same application in the browser: the UI sends
its requests to a Web Worker running the Python package in Pyodide instead of a server, and the
optional model runs on the visitor's GPU with WebLLM.

## How a question is answered

| Stage | What happens | Measured (see [Results](#results)) |
|---|---|---|
| **Upload** | Type, size (10 MB), file header and encoding are checked; unreadable or scanned PDFs are refused with a reason. | Damaged, scanned, empty and oversized files refused on the live demo. |
| **Text extraction** | pypdf extracts each page's text. Text clean-up `v2` (default) expands ligatures, joins words hyphenated at line ends, and removes running headers, footers and page numbers that repeat at page edges. Each page keeps its own text, so page numbers do not move. | On 10 NIST PDFs only layout text was removed (one repeated table header too); all quotes stayed verbatim and on the right page. |
| **Chunking** | LangChain's recursive splitter, 800 characters with 120 overlap; every chunk records its first and last page and the page breaks inside it. | 400 and 1,200 characters were tested; 800 kept. |
| **Indexing and retrieval** | BM25 (SQLite FTS5, Porter stemming) and vector search (hashing embedder by default, or sentence-transformers), fused with Reciprocal Rank Fusion (k = 60); top 5 passages, optional cross-encoder reranking; PostgreSQL + pgvector as an alternative store. | Recall@5 of the evidence page .864 on the real-PDF test set. A reranker reached 1.0 on validation but was 25 to 140 times slower. |
| **Before generation** | Passages that state different values for the same thing are paired (disagreement check). Two editions of one document (found from their titles) are compared statement by statement, by value and by SHALL/SHOULD wording; if only one edition was retrieved, the other's best passages are added. Instruction-like text in a passage is flagged and passed as data. | Synthetic held-out set: 12 of 16 disagreements found, 0 false alarms. Fictional editions: 10 of 11 (dev), 4 of 7 (validation, first run). Real version changes: 0 of 4 found. |
| **Generation** | A versioned LangChain prompt with numbered passages `[S1]`...; the model must cite or reply `INSUFFICIENT_EVIDENCE`. Generators: extractive (default, no model; copies the best-matching sentences, and refuses when an asked word appears in no passage), a local model through Ollama, transformers, or Qwen2.5-1.5B in the browser (WebLLM). | Correct answers on the real-PDF test set: extractive .625 (with the relevance check; .725 without), qwen2.5:1.5b .775. |
| **After generation** | Citation labels are checked against the passages actually given; every statement is matched to the passages (lexical claim check) and gets a status, the exact quote and its page; optionally (off by default), words a statement adds that no passage contains are flagged; partial answers before a refusal marker are checked too. In the browser demo, an NLI model can check meaning as a second, separate opinion. | Invented labels (such as `S2` when only `S1` was given) are flagged. On 108 hand-written test claims: lexical check macro-F1 .388, NLI (int8, as in the browser) .716. |

The server's claim check compares words and figures, not meaning: it cannot tell a
contradiction from a missing fact. The NLI meaning check does much better on hand-written claims
(macro-F1 .716 against .388), but it runs only in the browser demo, as an optional second
opinion, and it is still a model's judgement.

## Engineering challenges

| Challenge | Engineering decision | Evidence |
|---|---|---|
| **Fluent answers the sources don't support.** Model citations can't be taken on trust. | Check every statement against every passage the model received, not only the cited one. Return the exact sentence with character offsets and its page (chunks store page breaks). | 101 of 117 statements matched to an exact quote (qwen2.5:1.5b, 56-question set). The browser test checks the quoted sentence and its page. |
| **Citations in the wrong format.** qwen2.5:1.5b used the required `[S#]` labels in 30% of answers. | Separate "malformed citation" from "unsupported statement", and attach the passage that actually contains the statement. With claims-v2, bracket-only replies become *invalid output*. | No answer cited a label that does not exist; 80% of statements were cited to the passage that contains them. 17 of 47 answers still had malformed citations. |
| **Conflicts without false alarms.** The first heuristic missed both conflict questions and paired unrelated figures. | Replace it with a disagreement check measured on 30 held-out cases written before the check. It keeps values for different dates or groups apart and ignores documents that don't mention the organisation asked about. | 12 of 16 disagreements found, 0 false alarms in 14 cases (old heuristic: 6 found, 3 false alarms). |
| **False refusals.** Early runs refused answerable questions. | Diagnose before tuning: in 27 of 29 wrong refusals the evidence had been retrieved. Prompt drafts were tested only on a separate development set, under an acceptance rule fixed in advance. The next step was a larger local model, not more prompt tuning. | 56-question set: 42 of 43 answerable questions answered, 8 of 10 should-refuse questions refused. |
| **An evaluation that could grade its own work.** One author writes the checks, data and labels. | Separate development and test splits; the test split stays out of the repository, pinned by hashes and scored once per check version. Reports record commit, settings and hardware, and recorded outputs are replayed only if the rebuild reproduces them. | `claims-v2` stays opt-in. On the test split, its 2026-10-18 version caught 69% of off-target answers (`claims-v1`: none), but accepted fewer correct paraphrases (0.63 → 0.51). |
| **Changing the text pipeline without breaking the index.** Text clean-up v2 became the default, but documents indexed before kept v1 text, and re-ingesting could delete a stored file. | Record how each document was indexed and compare it with the current settings; rebuild outdated documents one at a time, swap chunks in one transaction under a row lock, keep the old index on any failure. | Tests for equality with a fresh ingestion, failures at every step, concurrent changes, a stopped job and a restart, on SQLite and PostgreSQL. |
| **Local-only inference, and broken PDFs.** | Three generators behind one interface. A missing model returns `503 model_unavailable`, never a silent fallback. Scanned pages are read by OCR when the `ocr` extra and its model are installed; otherwise, and for pages OCR cannot read reliably, the document and every refusal say which pages were not searched and why. | The 24-check browser journey passes with the default generator and with qwen2.5:1.5b; the default test suite needs no model or network. |

Each challenge in more detail: [docs/EVALUATION.md](docs/EVALUATION.md#engineering-challenges-in-detail).

## Results

There are two groups of results: synthetic documents (below) and
[real PDFs](#real-pdfs-november-2026). They use different documents and questions and are not
combined.

The synthetic datasets were written for this project and describe fictional organisations.
Expected behaviours and key facts were written by the project author; the reliability suite's
labels were written and reviewed by models. The numbers come from small samples on one laptop
and do not transfer to other domains.

The development set was used to develop the prompt. The 56-question evaluation set was run
once, with the frozen prompt.

| qwen2.5:1.5b via Ollama, CPU, default checks | Development set (25) | Evaluation set (56) |
|---|---|---|
| Answer questions: correct, every statement verified | 13 of 19 | 29 of 41 |
| — correct facts, not every statement verified | 3 | 10 |
| — partly correct / wrong | 1 / 0 | 0 / 1 |
| — false refusals | 2 | 1 |
| Should refuse: refused / answered anyway | 5 / 1 | 8 / 2 |
| Conflict questions: conflict stated by the model | 0 of 2 | 0 of 2 |
| Answers with malformed citations | 6 of 18 | 17 of 47 |
| Correct and fully verified with `claims-v2` (opt-in) | 14 of 19 | 26 of 41 (replay) |
| Median time per answer | 21 s | 18 s |

- **"Correct"** means the answer contains every key fact. **"Not every statement verified"**
  usually means that an extra sentence or a paraphrase was not matched to a passage. It is
  counted apart from wrong answers.
- **Conflict questions:** the development column counts its 2 among the 19 answer questions;
  the evaluation column counts them separately.
- **The `claims-v2` replay** re-checks the recorded answers without calling the model.
- **Retrieval:** on the development set, the evidence was among the 5 passages for all 19
  answerable questions, so both false refusals came from the model.
- **Retrieval (evaluation set):** on its 43 questions with evidence, BM25 alone reached
  Recall@5 0.965. Hybrid retrieval with bge-small matched it, and no configuration was
  distinguishable from BM25. The questions reuse the documents' wording, which favours
  lexical search.
- **Why the behaviours are scored separately:** a correct answer can carry an unsupported
  sentence, a supported statement can cite the wrong passage, and a refusal can be right or
  wrong. The fixes differ too (retrieval, prompt or model, claim check, conflict check), so a
  single combined score would hide which part failed.

Full tables and methodology: [docs/EVALUATION.md](docs/EVALUATION.md). Reproduce:
[docs/EVALUATION.md#reproducing](docs/EVALUATION.md#reproducing).

### Full quality on regulatory guidance (December 2026, held-out test)

With the three local models (`groundedai models download`), on public MDCG and MHRA guidance.
Development: four MDCG documents, 43 answerable and 10 unanswerable questions. Held-out test,
run once with settings frozen beforehand: MDCG 2019-9 in two editions and the MHRA stand-alone
software guidance (UK), 60 questions written without access to GroundedAI.

| | Development (regdocs-dev-v2) | Held-out test (regdocs-test-v2) | Threshold |
|---|---|---|---|
| Answerable questions answered correctly | 34 of 43 (0.79) | 26 of 43 (0.60) | ≥ 0.60 |
| Shown answers that are correct | 0.81 | **0.60** | ≥ 0.75, **not met** |
| Refused although answerable | 1 of 43 | 2 of 43 | ≤ 0.25 |
| Unanswerable questions refused | 10 of 10 | 8 of 10 | ≥ 0.80 |
| Evidence among the top 5 passages | 0.90 | 0.82 | ≥ 0.80 |
| Quotes verbatim / on the page given | 100% / 100% | 100% / 100% | 1.0 / ≥ 0.98 |
| Edition changes the revision lists, found on the right page | 35 of 35 | 4 of 4 | all |
| Reported edition changes that are not layout noise | 106 of 107 | **27 of 37 (0.73)** | ≥ 0.75, **not met** |

At the start of the round the light mode answered 0.33 of the development questions correctly
and refused 0.51. Full quality answers almost everything, so its misses are wrong answers
rather than refusals: read the quote and its page. Details, intervals and what was not done:
[docs/EVIDENCE_QUALITY_2026-12.md](docs/EVIDENCE_QUALITY_2026-12.md).

### EU medical-device documents, light mode (December 2026)

Questions on public EU documents, written from the PDF text before any run: 24 for development
(MDCG 2019-11 Rev.1, MDCG 2020-1) and 37 held out for one test run (Regulation (EU) 2017/745 as
published in 2017, MDCG 2021-24 Rev.1). Default settings: extractive generator, hashing
embedder, relevance check v3.

| | Development | Held-out test |
|---|---|---|
| Answerable questions answered correctly | 12 of 20 | 14 of 33 |
| Refused although answerable | 4 | 14 |
| Unanswerable questions refused | 4 of 4 | 4 of 4 |
| Quotes found verbatim on the page given | 100% | 100% |
| Evidence among the top 5 passages | 65% | 68% |

The test result is lower than development. All 14 false refusals came from the lexical relevance
check (a question word such as "deadline" or "maker" that the text does not use, or evidence that
was not retrieved), and 5 answers quoted real text that did not answer the question. How to use
GroundedAI on these documents, and what not to use it for:
[docs/REGULATORY_WORKFLOW.md](docs/REGULATORY_WORKFLOW.md). Details:
[docs/EVALUATION.md](docs/EVALUATION.md#eu-medical-device-benchmark-2026-12).

### Real PDFs (November 2026)

Ten public NIST publications, split by document: three for testing (two versions of SP 800-63B
and the AI Risk Management Framework), two for choosing settings, five for training data. The
53 test questions and the 108 test claims were written by hand before any run; settings were
chosen on the validation documents and each configuration was run once on the test set. One
laptop CPU, no GPU, no paid service. Differences are given with paired bootstrap 95% intervals;
with 40 answerable questions, one question is 2.5 points.

**End-to-end answers** (53 questions, 40 answerable):

| | Extractive generator | qwen2.5:1.5b (Ollama) |
|---|---|---|
| Recall@5 / MRR@10 of the evidence pages, old defaults | .807 / .753 | same retrieval |
| Correct answers, old defaults (`TEXT_CLEANUP=v1`, `EXTRACTIVE_MATCHING=exact`) | .600 | .750 |
| Correct answers, with `TEXT_CLEANUP=v2` and `EXTRACTIVE_MATCHING=prefix` (the new defaults) | .725 (+.125, CI +.025 to +.250) | .775 (+.025, CI -.100 to +.150) |
| Recall@5 / MRR@10 with those settings | .864 / .792 (+.057, CI .000 to +.136 / +.038, CI -.003 to +.094) | same retrieval |
| Should refuse (6): refused, old defaults / new defaults | 2 / 1 | 6 / 5 |
| Answers without a valid source label, old defaults | 0 of 46 | 28 of 45 |
| Quotes verbatim and on the right page | all | all |
| Version conflicts reported (4) | 0 | 0 |
| Median time per question | 0.1 s | 22 s |

**Reliability round 3** (November 2026; old defaults against new defaults at the same
commit, test sets run once after the defaults were fixed; details in
[docs/RELIABILITY_V3.md](docs/RELIABILITY_V3.md)):

| Change | Validation data | Protected test set |
|---|---|---|
| Version-aware disagreement (`disagreement-v3`) | fictional editions: 10 of 11 found (dev, v1: 5), 4 of 7 (validation, first run; v1: 1); no false alarm | real version changes: still 0 of 4; no false alarm in 49 questions |
| Relevance check and refusal, extractive (`extractive_relevance=v2`) | refused 20 of 20 questions to refuse (was 8); false refusals 7 of 46 (was 1); correct answers unchanged (32 of 46) | refused 4 of 6 (was 1; t38 fixed); correct .625 (was .725; paired −.100, CI −.225 to 0); false refusals 10 of 40 (was 3) |
| Added-detail flag (`claim_detail_check`; optional, off by default since 2026-11-15) | fewer false "supported" on fictional and rule-made claims (.294 → .118; .242 → .158) | no gain on the 108 test claims; 3 more correct claims flagged; therefore made optional |
| NLI meaning check in the browser (int8 ONNX) | validation answers: 1 of 1 wrong answer caught, 5 of 15 correct ones flagged (lexical: 6) | test claims macro-F1 .716 (lexical .388); wrong qwen2.5:1.5b answers caught 5 of 9 (lexical 1), correct ones flagged 6 of 30 (lexical 4); wrong extractive answers caught 0 of 7 |
| Browser cost of the meaning check (laptop CPU) | local build on mains power: about 96 ms per statement-sentence pair, 1.1–1.3 s start from the cache, about 0.6 GB of memory while on | deployed site: works the same (159 of 160 labels as in Python, 93 MB on first use); its timings were taken on battery and are slower |

**Experiments of round 2** (details, tables and limits in
[docs/RESEARCH_EVALUATION.md](docs/RESEARCH_EVALUATION.md)):

| Experiment | Result on the test set |
|---|---|
| A. PDF text clean-up and word-form matching (now the default) | More correct extractive answers (.600 to .725; the interval excludes zero). Retrieval gain small, interval touches zero. No clear change for the language model. |
| B. Fine-tuned embeddings (bge-small, 242 model-written training questions) | No measurable gain: hybrid Recall@5 -.011 (CI -.080 to +.057) against the base model; dense +.057 (CI -.045 to +.170). |
| C. LoRA fine-tuning of a small answer model | Not completed in round 2 (no GPU). Done later on a free Colab T4: see [LoRA fine-tuning](#lora-fine-tuning-of-the-answer-model-november-2026) below. |
| D. Claim verifier on 108 hand-written claims (macro-F1, four labels) | Lexical check .409; pretrained NLI model (zero-shot) .723; the same model fine-tuned on rule-made pairs .740 (difference +.016, CI -.081 to +.120: not reliable). |
| D on whole answers | For the language model, the NLI check flagged 7 and 5 of 9 wrong answers (lexical check: 4 and 1) and 6 and 5 of about 30 correct ones (lexical: 2 and 5). For the extractive generator it flags no more than the lexical check: those wrong answers are real sentences that do not answer the question. |
| Deployment of the verifier | ONNX int8: 83 MB (PyTorch 270 MB), 17-19 ms per claim on the CPU (PyTorch 59-60 ms); 4 and 9 of 108 labels change. Round 3 runs the int8 model of the same base in the browser. |

- The lexical claim check cannot tell a contradiction from a missing fact (F1 0 for
  "contradicted"), and a wrong answer made of real sentences can match every statement.
- The live demo was tested with three of these PDFs
  ([results](docs/RESEARCH_EVALUATION.md#live-demo-test)); two bugs found in this round are
  fixed.
- Experiment A's two settings are the defaults after checks on every other question set
  ([details](docs/RESEARCH_EVALUATION.md#making-experiment-a-the-default-2026-11-13)); set
  `GROUNDEDAI_TEXT_CLEANUP=v1` and `GROUNDEDAI_EXTRACTIVE_MATCHING=exact` for the old
  behaviour. Documents indexed earlier are listed as indexed with older settings and can be
  re-indexed safely (Documents page, `POST /api/v1/documents/reindex` or `groundedai reindex`).

### LoRA fine-tuning of the answer model (November 2026)

Qwen2.5-1.5B-Instruct was fine-tuned with LoRA (rank 16, alpha 32, all attention and MLP
projections, 18.5 M trainable parameters) on 713 examples in GroundedAI's own prompt format.
Targets answer from the retrieved passages with `[S#]` citations or refuse with
`INSUFFICIENT_EVIDENCE`. The run used a free Google Colab Tesla T4: fp16 base weights, 2
epochs, 180 optimizer steps, 40 minutes, 13.2 GB peak GPU memory. Validation loss fell from .150
to .064. The base model and the adapter were then run through the same evaluation code with the
same retrieval, prompt, checks and greedy decoding; the protected test set was run once at the
end.

| Protected NIST test set (53 questions) | Base model | With the adapter |
|---|---|---|
| Correct answers (40 answerable) | **34** | **23** (paired −.275, CI −.425 to −.150) |
| False refusals | 1 | 8 |
| Refused, of 6 that should be refused | 5 | 6 |
| Replies in the application's citation or refusal format | 27 of 53 | 53 of 53 |
| Answers with no valid source label | 24 of 46 | 0 of 35 |

- **What improved:** the format. Every reply followed it, and on held-out fictional documents
  the questions that should be refused were refused 57 of 62 times instead of 15.
- **What got worse:** answers on real documents. Correct answers fell from 14 to 6 of 15 on
  NIST validation and from 5 to 1 of 7 on NIST relevance validation. On the fictional documents
  correctness did not change measurably (.910 → .886, CI includes zero).
- **Retrieval was the same** in both runs, so the change comes from the model. Most new refusals
  had the evidence among the passages. The likely causes are in the training data: many refusal
  examples that differ only subtly from answer examples, and answer targets that are always one
  copied sentence. These are hypotheses, not tested causes.
- **Decision:** the adapter is not used. The base model stays the default because the adapter
  did not keep answer correctness.

Full write-up, the hypotheses and every figure:
[docs/FINETUNING.md](docs/FINETUNING.md#results-run1-2026-11-16). The raw reports are in
[evaluation/reports/finetuning-2026-11/run1/](evaluation/reports/finetuning-2026-11/run1/).

## Limitations

- **The server's claim check is lexical, not an entailment model.** A matching statement can
  still be wrong or beside the question, and a correct paraphrase can be a partial match. The
  NLI meaning check exists only in the browser demo, is optional, and is a model's judgement.
  Known misses of the lexical check:
  - a true statement about something other than what was asked;
  - a rate whose unit differs ("£1 per minute" accepted for "£1 per 15 minutes").
- **The tested local models are small** (qwen2.5:1.5b, Qwen2.5-0.5B). qwen2.5:1.5b usually
  gives the right fact, but rarely uses the required citation format, has never stated a
  conflict, and answers some questions it should refuse.
- **The disagreement check is pattern-based.** It misses conflicts that need world knowledge,
  can pair statements about different groups when a sentence doesn't name its group, and
  never decides which source is right.
- **Full quality answers almost everything, so its misses are wrong answers.** On the held-out
  regulatory test 26 of 43 answerable questions were answered correctly and 17 of 43 shown
  answers were wrong or answered an unanswerable question; a related sentence or part of a list
  is quoted. Read the quote and its page.
- **The edition comparison lists sentences, not meaning**, and reports some re-cut sentences as
  added and removed (10 of 37 reported changes on the held-out pair). It found every change the
  revisions list themselves (35 of 35, 4 of 4). Question-time conflict notes found 0 of 4 real
  NIST edition changes in light mode
  ([docs/RELIABILITY_V3.md](docs/RELIABILITY_V3.md#a-version-aware-disagreement)).
- **In light mode the relevance check is lexical and strict.** It makes the extractive generator
  refuse answerable questions whose words the document does not use: 10 of 40 on the NIST test,
  14 of 33 on the held-out MDR test. Full quality replaces it with a scored check.
  Version v3 (December 2026) stopped refusals caused by words such as "whose" or "regarded" on
  the development sets and changed nothing on the NIST test.
- **The evaluation data is small.** The synthetic sets are lexically easy; the real-PDF set has
  53 questions on three documents of one publisher, labelled by one person. GroundedAI does not
  eliminate hallucinations or guarantee that an answer is correct.
- **The defaults have known costs.** Text clean-up drops a table column header that repeats at
  the top of pages, and on pages whose lines all sit at the page edges it can remove everything
  (re-indexing then keeps the old index). The optional added-detail flag (off by default) marks some correct paraphrases.
- **Research results with limits.** The LoRA-fine-tuned answer model is not used: it followed
  the format and refused reliably but answered fewer real-document questions correctly (one
  run, one seed, 40 answerable test questions). The meaning check's browser numbers come from
  one laptop.
- **OCR is checked, not perfect.** Scanned pages are read by OCR (RapidOCR, PP-OCRv5 models,
  Latin alphabet) in full quality; OCR text is marked in documents and answers, and pages below
  the confidence threshold are listed as not searched. On scanned copies of two guidance
  documents 16 of 29 questions were answered correctly, against 22 of 29 on the originals. Tables and images are not understood. Text processing is English-focused. A quote's page is the page on which it starts.
- **Tenants, not users.** API keys separate tenants' documents; there are no user accounts,
  per-document permissions or read audit log, and nothing is encrypted at rest by the
  application.

All limitations with their measurements: [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md).

## Future work

Research directions, in order of expected value:

1. **Answer precision.** Refuse or ask back when the best sentence answers only part of the
   question (lists, procedures), and require the answer sentence to be about the question's
   subject; chosen on development data, then measured once on a new held-out split
   ([PREREGISTRATION_V3.md](evaluation/PREREGISTRATION_V3.md)).
2. **A new held-out test** with IVDR documents, conflicting sources and a second annotator,
   written without access to GroundedAI.
3. **The meaning check on the server.** The NLI check works in the browser; offering it through
   the API (and choosing when it may change an answer's status) needs its own evaluation.
4. **A second LoRA run with different training data.** Use fewer refusal examples that are
   hard to tell apart from answers, add answer targets that need paraphrase, several sentences or
   lists, and choose the checkpoint on NIST validation correctness instead of loss
   ([hypotheses](docs/FINETUNING.md#why-correctness-fell-hypotheses)). The final comparison
   would then need a new, unused test set.
5. **A larger real-document benchmark** with several publishers, a second annotator and
   agreement figures, and more local models (for example Mistral 7B through the existing Ollama
   provider) under the same settings and scoring.

## Quick start

Requirements: Python 3.12 or 3.13, Node.js 22 or later, and about 1 GB of disk without
models. Ollama is optional.

```bash
git clone https://github.com/pouyapd/GroundedAI.git && cd GroundedAI
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install --no-deps -r backend/requirements/dev.txt
pip install --no-deps -e backend
cp .env.example .env               # optional: every setting has a safe default
groundedai serve                   # API on http://127.0.0.1:8000, OpenAPI docs at /docs
```

**Full quality** (search by meaning, answer scoring, OCR of scanned pages): download the three
local models once, about 250 MB, then restart the server. Nothing is downloaded after that.

```bash
groundedai models download
groundedai models status           # ends with "quality in use: full (GROUNDEDAI_QUALITY=auto)"
```

In a second terminal: `cd frontend && npm ci && npm run dev`, then open http://localhost:5173.
The SQLite database in `./data` is created and migrated at startup.

**Try it.** On **Documents**, upload `examples/harbourline-ferry-guide.pdf` and
`examples/orchard-library-rules.pdf`, then press **Ask** next to the ferry guide:

- "How much does a single adult ticket to Mirrow cost?" → 14 euros, quoted from page 2.
- "How many items can members borrow?" → not enough evidence in the ferry guide. Choose the
  library rules under **Search in** and ask again → 12 items.

**A local model.** The default extractive generator copies sentences from the passages; it is
not a language model and needs no download. To answer with a local model instead:

```bash
ollama pull qwen2.5:1.5b                          # about 1 GB; install Ollama from https://ollama.com
export GROUNDEDAI_GENERATION_PROVIDER=ollama      # PowerShell: $env:GROUNDEDAI_GENERATION_PROVIDER="ollama"
groundedai serve
```

If Ollama or the model is missing, questions return `503 model_unavailable` with the fix.
Optional semantic embeddings: [docs/MODELS.md](docs/MODELS.md). Docker Compose (PostgreSQL +
pgvector): [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md). Common problems:
[docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).
The Compose stack (PostgreSQL + pgvector, full quality after `docker compose exec api groundedai
models download`) was last run end to end locally on 2026-12-10; CI builds and smoke-tests the
image and validates the Compose file on every pull request.

### Configuration

All settings use the `GROUNDEDAI_` prefix ([`.env.example`](.env.example) lists them).

| Setting | Default | Options |
|---|---|---|
| `QUALITY` | `auto` (full once the local models are downloaded) | `full`, `light` ([MODELS.md](docs/MODELS.md)) |
| `GENERATION_PROVIDER` | `extractive-demo` | `ollama`, `huggingface-local` |
| `EXTRACTIVE_MATCHING` | `prefix` (also other forms of a question word) | `exact` |
| `OLLAMA_MODEL`, `OLLAMA_BASE_URL` | `qwen2.5:1.5b`, `http://localhost:11434` | any pulled model; a local or remote Ollama |
| `EMBEDDING_PROVIDER` | `hashing` (light), `onnx` (full) | `sentence-transformers`, `ollama` |
| `TEXT_CLEANUP` | `v2` (ligatures, line-break hyphens, running headers and page numbers) | `v1`: text as extracted (re-ingest after changing it) |
| `RETRIEVAL_MODE`, `TOP_K` | `hybrid`; `5` (light), `8` (full) | `lexical`, `dense`; 1 to 50 |
| `OCR`, `OCR_MAX_PAGES` | `auto` (full quality only), `50` | `off`; any limit |
| `CLAIM_CHECK` | `claims-v1` | `claims-v2` |
| `CONFLICT_CHECK` | `disagreement-v3` (also compares two editions of one document) | `disagreement-v1`, `disagreement-v2`, `figures-v1` |
| `UNVERIFIED_ANSWERS` | `label` | `withhold`: return "not enough evidence" when no statement is found |
| `EXTRACTIVE_RELEVANCE` | `v3` (light), `v5` (full) | `v4`, `v2`, `v1` (earlier relevance gates) |
| `MAX_PDF_PAGES`, `MAX_UPLOAD_BYTES`, `MAX_PARSE_SECONDS` | `300`, 10 MB, `120` | any limit |
| `DATABASE_URL` | SQLite in `./data` | a PostgreSQL URL (pgvector) |
| `API_KEY`, `ENV` | none, `development` | required for `ENV=production`; the operator key |
| `TENANT_API_KEYS` | none | member keys, `tenant=key` or `tenant=sha256:<hex>`, comma-separated |

The HTTP API (`POST /api/v1/query` and the document, retrieval, evaluation and health
endpoints) is documented in [docs/API.md](docs/API.md); a CLI covers the same tasks.

## Testing

```bash
cd backend && ruff check groundedai tests && ruff format --check groundedai tests && mypy && pytest
cd frontend && npm run lint && npm run typecheck && npm test && npm run build
python scripts/dev_postgres.py -- python -m pytest backend/tests -m postgres   # real PostgreSQL, no Docker
python scripts/e2e_browser.py      # browser journey; needs playwright (not a project dependency)
python scripts/e2e_demo.py         # the online demo in a browser (see docs/ONLINE_DEMO.md)
python scripts/eval_gate.py        # answer quality on the development sets against recorded limits
```

The default suite is offline: SQLite, deterministic providers and a fake Ollama HTTP server.
No model, key or network is needed.

- **Hardening round (2026-12-07, branch `upgrade/hardening-2026-12`, development laptop, not
  yet in CI):** backend 652 passed and 11 skipped, plus 11 PostgreSQL + pgvector tests;
  front end 114; browser journey 24 of 24; online demo 20 of 20; answer-quality gate 61 of 61
  limits; `pip-audit` and `npm audit` clean ([details](docs/TESTING.md#hardening-round-2026-12-07-branch-upgradehardening-2026-12-development-laptop)).
- **Latest CI on `main` (2026-11-16, commit `33ad95b`, [run 43980548263](https://github.com/pouyapd/GroundedAI/actions/runs/43980548263)):** all 8 jobs passed; backend 596 tests passed and 8 skipped on Python 3.12 and on 3.13, 8 PostgreSQL + pgvector tests, 103 front-end tests.
- **Research and live-demo check (2026-11-13):** the recorded CI run passed all 8 jobs; backend, PostgreSQL, front-end, security, Docker and browser-demo checks are detailed in [docs/TESTING.md](docs/TESTING.md). The deployed demo passed 16 of 16 browser checks, and 19 of 19 with the in-page model. The live test also checked 22 questions on three real PDFs and verified all 64 displayed quotes against their stated pages ([full report](docs/RESEARCH_EVALUATION.md#live-demo-after-deployment-2026-11-13)).
- **Earlier full run (2026-10-19):**
  - backend: 487 tests passed, plus 7 PostgreSQL tests run separately against a local
    PostgreSQL + pgvector; strict mypy and ruff clean;
  - front end: 81 tests passed;
  - browser journey: 24 of 24, with the default generator and with qwen2.5:1.5b;
  - online demo: 16 of 16 browser checks, and 19 of 19 on the live site in Chrome including
    the in-browser model (loaded, answered, answer checked against the PDF).
- **CI** (Python 3.12 and 3.13, PostgreSQL + pgvector, front end, the online demo in a browser,
  offline benchmark, dependency audit, Docker image and Compose file): all 8 jobs pass on
  `main`. The Pages workflow checks the deployed demo in a browser after each deployment.

Details: [docs/TESTING.md](docs/TESTING.md).

## Privacy and security

- **Local by default.** The server binds to `127.0.0.1`, and the only outbound connection is
  to the Ollama URL you configure. Models are never downloaded implicitly.
- **Your files stay in `./data`** (or your PostgreSQL). Deleting a document deletes its file
  and chunks. Question text is not logged unless you enable it.
- **Prompt injection is reduced, not prevented.** Documents reach the model as data, and
  instruction-like passages are flagged and never count as evidence.
- **Tenants, not users.** The operator key and member keys per tenant
  (`GROUNDEDAI_TENANT_API_KEYS`); each key sees only its tenant's documents. No user accounts or
  per-document permissions.
- **Nothing leaves the machine by default.** If an Ollama server at a network address is
  configured, the status says that questions and passages are sent to it.

Details: [docs/SECURITY.md](docs/SECURITY.md), [docs/PRIVACY.md](docs/PRIVACY.md).

## Repository layout

```
backend/groundedai/   api · core · ingestion · retrieval · generation · services · evaluation
                      persistence (models, migrations, search) · observability · security
backend/tests/        unit · integration · api · e2e
frontend/             React 19 + TypeScript UI (src/) and static-demo data (public/demo/)
evaluation/           datasets/ · configs/ · reports/ · reviews/
examples/             two small sample PDFs with known content
scripts/              journey and browser checks, evaluation helpers, model download
experiments/          optional research code (fine-tuning, claim verifier, ONNX); not used by the app
docs/                 architecture, API, evaluation, security, deployment, testing
```

More: [CHANGELOG.md](CHANGELOG.md) · [docs/IMPLEMENTATION_STATUS.md](docs/IMPLEMENTATION_STATUS.md) ·
[docs/RELIABILITY_AUDIT.md](docs/RELIABILITY_AUDIT.md)

## Contributing and licence

Contributions are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Please report security
problems privately ([docs/SECURITY.md](docs/SECURITY.md)). MIT licence ([LICENSE](LICENSE));
third-party packages and models keep their own licences
([THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)).
