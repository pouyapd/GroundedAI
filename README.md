<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/banner-dark.svg">
  <img alt="GroundedAI: answers from your documents, with every citation checked" src="docs/assets/banner-light.svg" width="100%">
</picture>

<p align="center">
  <a href="https://github.com/pouyapd/GroundedAI/actions/workflows/ci.yml"><img alt="CI" src="https://github.com/pouyapd/GroundedAI/actions/workflows/ci.yml/badge.svg"></a>
  <img alt="Python 3.12 and 3.13" src="https://img.shields.io/badge/python-3.12%20%7C%203.13-3776ab">
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-2ea043"></a>
</p>

# GroundedAI

**An evidence-grounded document question-answering application. Every statement in an answer
comes with the exact sentence it rests on, the document and the page, and with the checks that
ran on it. When the documents do not support an answer, GroundedAI says so and says why.**

[Live demo](https://pouyapd.github.io/GroundedAI/) (runs in your browser) ·
[API documentation](https://groundedai-api-jyza.onrender.com/docs) (deployed API) ·
[Architecture](docs/ARCHITECTURE.md) · [Evaluation](docs/EVALUATION.md) ·
[Known limitations](#known-limitations)

GroundedAI helps a person find evidence in long documents and inspect it at the source. It is
not a compliance system and does not replace professional judgement: it shows where a
statement comes from, and the reader decides what it means.

## Public version and development branch

The repository has two states. Please read the labels in this README with them in mind. This
page is on `main`; files that exist only on the development branch are linked there.

| | Where | What you can use |
|---|---|---|
| **Public version** | branch `main`; the [live demo](https://pouyapd.github.io/GroundedAI/) on GitHub Pages and the [deployed API](https://groundedai-api-jyza.onrender.com/docs) on Render | light mode (word-based search and answers), the browser demo with an optional in-browser language model and NLI meaning check, the lexical claim check, disagreement notes, one API key |
| **Development branch** | branch `upgrade/evidence-quality-2026-12`, not merged, not deployed | everything above, plus full quality with three local ONNX models, OCR of scanned pages, the **Compare** page for document editions, questions across a whole workspace, per-tenant API keys, browser security fixes, model integrity checks and new evaluation gates |

Features marked **(development branch)** below are implemented and tested on that branch but
are **not available in the live demo or the deployed API**. The development branch failed two of
its pre-registered release thresholds on a held-out test (see [Evaluation](#evaluation)), so it
needs further validation before release.

## The problem

Long regulatory, technical and policy documents are hard to search, and a fluent answer from a
generic chatbot is hard to check: it may paraphrase loosely, merge two sources, cite a page that
does not say what the answer says, or answer when the documents are silent. For many readers the
question is not "what does the model think?" but "where exactly does the document say this, and
does it really say it?"

## What makes it different from a PDF chatbot

| A generic PDF chatbot | GroundedAI |
|---|---|
| Writes a new answer text | In its default mode, quotes sentences word for word from the documents (development branch: "quote-only mode") |
| A source list at the end | A quote, document and page for **each statement**, with a link that opens the PDF at that page |
| Citations are trusted | Every citation label is checked against the passages actually supplied; every statement is matched against the retrieved text |
| Always answers | Refuses with a reason when the passages do not support an answer; names pages it could not read (development branch) |
| One confidence score | Separate checks, each shown with its result; answer correctness is never claimed |
| Silent when sources disagree | Shows conflicting values from two documents or two editions side by side, without choosing one |
| One document at a time | Questions across a whole workspace (development branch); comparison of two editions of a document (development branch) |

## Screenshots

<p align="center">
  <img src="docs/images/demo-checks-meaning.png" width="860"
       alt="The live demo answering a question about a sample ferry guide: the answer with its source label, the statement's quote and page, the meaning check (NLI) result, and the table of checks that ran">
</p>
<p align="center"><sub><b>Public version.</b> The live browser demo (2026-11-15) with the optional NLI meaning check switched on.</sub></p>

<p align="center">
  <img src="https://raw.githubusercontent.com/pouyapd/GroundedAI/upgrade/evidence-quality-2026-12/docs/images/dev-preview-answer.png" width="860"
       alt="Development branch, full quality: a question about software classification answered across two editions of the MDCG 2019-11 guidance with two quoted sentences, each with its document, page 14 and an Open this page link, plus a note to check the answer because a question word does not appear in the passages">
</p>
<p align="center"><sub><b>Development preview, not in the live demo.</b> Full quality on two editions of public EU guidance (MDCG 2019-11); captured from the local application on 2026-12-14.</sub></p>

<p align="center">
  <img src="https://raw.githubusercontent.com/pouyapd/GroundedAI/upgrade/evidence-quality-2026-12/docs/images/dev-preview-compare.png" width="860"
       alt="Development branch: the Compare page for MDCG 2019-11 (2019) and Rev.1 (2025) with counts of changed, added, removed and unchanged sentences, export buttons, and one change where 'shall also apply' became 'also applies', marked as a change of obligation wording, with page 4 and page 5">
</p>
<p align="center"><sub><b>Development preview, not in the live demo.</b> The Compare page: the summary and one listed change (two crops of the same page, joined at the dashed line).</sub></p>

## How it works

**Indexing**

```mermaid
flowchart LR
  U["Upload"] --> V["Validate"] --> X["Extract text<br/>per page, OCR*"] --> C["Chunk with<br/>page breaks"] --> I["Index<br/>BM25 + vectors"]
```

**Answering**

```mermaid
flowchart LR
  Q["Question"] --> R["Hybrid retrieval<br/>rerank*"] --> P["Disagreement and<br/>injection flags"] --> G["Quote sentences<br/>or local LLM"] --> K["Check citations,<br/>claims, relevance"] --> A["Answer: quotes,<br/>pages, checks"]
```

<sub>* full quality, development branch</sub>

1. **Upload.** Type, size, file header and page count are checked; damaged files are refused
   with a reason.
2. **Extract.** Each page's text is kept separately so that page numbers never move. Running
   headers, page numbers and hyphenation at line ends are cleaned. Pages without a text layer are
   read by OCR or listed as not searched (development branch).
3. **Chunk.** Passages of about 800 characters record the page breaks inside them, so a quote
   can be traced to its page. In full quality a passage that cuts a list or a numbered procedure
   is completed.
4. **Retrieve.** BM25 and vector search are fused with Reciprocal Rank Fusion. In full quality
   50 candidates are reranked by a cross-encoder.
5. **Before answering.** Passages from two documents or two editions that state different values
   for the same thing are paired. Instruction-like text inside a document is flagged and treated
   as data.
6. **Answer.** The default generator selects and quotes sentences from the passages; it is
   deterministic and not a language model. A local model through Ollama or transformers, or
   Qwen2.5-1.5B in the browser, can be used instead.
7. **Check.** Citation labels are checked against the passages supplied; every statement is
   matched to the retrieved text and gets a status, its exact quote and page; the answer is
   refused when the passages do not address the question.

## Architecture

```mermaid
flowchart LR
  UI["React 19 + TypeScript UI"] --> API["FastAPI /api/v1"]
  CLI["CLI"] --> SVC
  API --> SVC["Services: ingestion · QA · comparison* · evaluation · status"]
  SVC --> RET["Retrieval: BM25 + vectors → RRF → cross-encoder rerank*"]
  RET --> DB[("SQLite FTS5 + vectors  or  PostgreSQL + pgvector")]
  SVC --> PRE["Before generation: disagreement check · injection flags"]
  SVC --> GEN["Generators: extractive (default) · Ollama · transformers"]
  SVC --> CHK["After generation: citation check · claim check · relevance and refusal"]
  SVC --> ONNX["ONNX Runtime*: bge-small embeddings · MiniLM cross-encoder · RapidOCR"]
```

<sub>* development branch</sub>

* **One codebase, three ways to run it.** A local server (`groundedai serve`), a Docker image
  with PostgreSQL + pgvector, and the browser demo, where the same Python package runs in a Web
  Worker through Pyodide (WebAssembly) and the UI talks to it instead of a server.
* **Persistence.** SQLAlchemy with Alembic migrations (five on the development branch); SQLite
  FTS5 with an in-process vector search, or PostgreSQL with pgvector (HNSW, filtered scans).
* **Generators behind one interface.** A missing model returns `503 model_unavailable`, never a
  silent fallback to another generator.

Design decisions: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Retrieval and answer verification

Two qualities share the same pipeline and the same guarantees about quotes:

| Stage | Light (public version and development branch) | Full quality (development branch) |
|---|---|---|
| PDF text | pypdf, text clean-up v2 | PDFium (reading order, type sizes to tell footnote markers from figures); OCR with RapidOCR (PP-OCRv5) for pages without text |
| Passages | fixed size, ending at line breaks | end at sentences; a passage that cuts a list or numbered procedure is completed, also across page footnotes |
| Search | BM25 + hashing vectors (word overlap) | BM25 + bge-small-en-v1.5 vectors; 50 candidates reranked by a cross-encoder (ms-marco-MiniLM-L-6-v2); each part of a multi-part question searched separately |
| Answer selection | sentences with most shared words; lexical relevance check | every sentence of the passages scored against the question by the cross-encoder; lists quoted with their heading |
| Refusal | a content word of the question is in no passage | no sentence reaches the score threshold, or a code asked about is in no passage |
| Models | none | three ONNX models, about 250 MB, downloaded once with `groundedai models download`, pinned to a revision and a SHA-256 hash; no PyTorch needed |

After generation, the same checks run in both qualities:

* **Citation check.** A label such as `S2` when only `S1` was supplied is flagged as invented.
* **Claim check.** Each statement is compared with every retrieved passage, not only the cited
  one. The default check (`claims-v1`) is lexical: words, figures with units, dates and limit
  words such as "at least". An opt-in `claims-v2` judges each statement on the few sentences that
  carry it.
* **Meaning check (public browser demo only, optional).** An NLI model (DeBERTa-v3-xsmall, int8
  ONNX, run with ONNX Runtime Web) labels each statement entailed, contradicted or not entailed.
  It is a second opinion, not proof, and it is not part of the server API.
* **Relevance and refusal.** The answer is refused, with the missing words or the reason, when
  the passages do not address the question.

## Claim-to-source traceability

* **Exact quotes.** A quote is always the document's own text, stored with character offsets. On
  every development, validation and test set so far, 100% of quotes were found word for word on
  the page given.
* **Pages.** Chunks store their page breaks, so each quote has the page on which it starts.
  "Open this page" opens the stored PDF at that page (development branch; the public demo shows
  the page number).
* **Evidence record (development branch).** A reviewer can mark each quote as confirmed,
  rejected or needing review, add notes, and export the record as Markdown or JSON. The last 20
  answers stay in the browser tab and reopen with their evidence.
* **Statuses, not a score.** Each statement is shown as matched in the cited passage, matched in
  another passage, partly matched or not matched, so the reader sees which part failed.

## Document edition comparison (development branch)

The **Compare** page and `POST /api/v1/documents/compare` align the sentences of two editions of
a document and list changed, added and removed sentences with their page in each edition.

* Each change names what to check: changed figures, units, signs, decimal points, limits,
  intervals, conditions, obligation words (shall, should, may), negations, classes and
  references.
* Running headers, page numbers, contents pages and footnote markers are left out; cover labels,
  footnote renumbering, abbreviations and section-number-only changes are listed apart.
* Export as CSV or Markdown.
* It compares sentences, not meaning, and does not judge whether a change matters.

On the development pair (MDCG 2019-11, 2019 and Rev.1 2025) it found all 35 changes that the
revision lists in its own history, on the right page. On the held-out pair it found all 4 listed
changes, but 10 of its 37 reported changes were layout noise (threshold not met; see below).

## Security and privacy

* **Local by default.** The server binds to `127.0.0.1`; models are never downloaded
  implicitly. The browser demo keeps documents in the browser tab. Usage reporting of ONNX
  Runtime and tracing in libraries are switched off (development branch).
* **API keys.** The public version has one API key for the deployed service. The development
  branch adds per-tenant member keys with document isolation in every route and in both search
  back-ends, operator-only endpoints, and rate limits for failed keys.
* **Browser attacks (development branch).** Without a key, cross-site writes from another web
  page and DNS-rebinding requests with an unknown `Host` are refused. Database URLs in logs hide
  passwords.
* **Uploads.** Checked by content, size and page count (and parse time on the development branch); hostile PDFs (programs named
  `.pdf`, deeply nested objects, cut files) are refused.
* **Attack script (development branch).** `scripts/attack_check.py` starts its own servers and
  carries out 32 attacks over HTTP (cross-tenant access through every route, operator functions
  with a member key, cross-site requests, DNS rebinding, hostile uploads, SQL and search syntax,
  key guessing, path traversal, races). 32 of 32 were stopped on the development laptop.
* **Prompt injection is reduced, not prevented.** Instruction-like passages are flagged and never
  count as evidence.
* **Not there yet:** user accounts, per-document permissions, an audit log of reads, encryption
  at rest and an external security review. Do not use a shared deployment for confidential
  documents.

Details: [docs/SECURITY.md](docs/SECURITY.md); privacy notes on the development branch:
[docs/PRIVACY.md](https://github.com/pouyapd/GroundedAI/blob/upgrade/evidence-quality-2026-12/docs/PRIVACY.md).

## Technology

| Area | Used in this repository |
|---|---|
| Backend | Python 3.12 / 3.13, FastAPI, Pydantic, SQLAlchemy, Alembic, Uvicorn |
| Retrieval | SQLite FTS5 (BM25), PostgreSQL + pgvector, Reciprocal Rank Fusion, LangChain (prompts, text splitting, model interfaces) |
| Models | ONNX Runtime with bge-small-en-v1.5 and ms-marco-MiniLM-L-6-v2, RapidOCR (development branch); Ollama and transformers for optional local LLMs; sentence-transformers (optional) |
| PDF | pypdf; pypdfium2 (PDFium) on the development branch |
| Frontend | React 19, TypeScript, Vite |
| In the browser | Pyodide (Python in WebAssembly), WebLLM with WebGPU (Qwen2.5-1.5B-Instruct), ONNX Runtime Web (NLI) |
| Testing and delivery | pytest, Vitest, Playwright, ruff, mypy, pip-audit, npm audit, Docker, Docker Compose, GitHub Actions, GitHub Pages, Render + Neon (free tiers) |

## Running it locally

Requirements: Python 3.12 or 3.13, Node.js 22 or later, about 1 GB of disk without models.

```bash
git clone https://github.com/pouyapd/GroundedAI.git && cd GroundedAI
git checkout upgrade/evidence-quality-2026-12   # optional: the development branch
python -m venv .venv
source .venv/bin/activate          # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r backend/requirements/dev.txt
pip install --no-deps -e backend
cp .env.example .env               # optional: every setting has a safe default
groundedai serve                   # API on http://127.0.0.1:8000, OpenAPI docs at /docs
```

In a second terminal: `cd frontend && npm ci && npm run dev`, then open http://localhost:5173.
The SQLite database in `./data` is created and migrated at start-up.

**Full quality (development branch).** Download the three local models once (about 250 MB) and
restart the server; nothing is downloaded after that.

```bash
groundedai models download
groundedai models status           # ends with "quality in use: full (GROUNDEDAI_QUALITY=auto)"
```

**Try it.** On **Documents**, upload `examples/harbourline-ferry-guide.pdf` and
`examples/orchard-library-rules.pdf`, then ask "How much does a single adult ticket to Mirrow
cost?" (14 euros, quoted from page 2).

**A local language model (optional).** `ollama pull qwen2.5:1.5b`, then set
`GROUNDEDAI_GENERATION_PROVIDER=ollama`. If Ollama or the model is missing, questions return
`503 model_unavailable` with the fix.

**Docker Compose** with PostgreSQL + pgvector: [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
All settings use the `GROUNDEDAI_` prefix and are listed in [`.env.example`](.env.example).
Common problems: [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

## Live demo and deployed API (public version)

* **[Browser demo](https://pouyapd.github.io/GroundedAI/).** The application's Python code runs
  in your browser tab (Pyodide); no account and no server. Two synthetic sample PDFs are loaded,
  and you can upload your own. It runs in light mode with the hashing embedder. Optional:
  Qwen2.5-1.5B-Instruct on your GPU through WebLLM (about 880 MB, downloaded once) and the NLI
  meaning check (about 111 MB). The first load takes about 15 to 60 s. Details:
  [docs/ONLINE_DEMO.md](docs/ONLINE_DEMO.md).
* **[Deployed API](https://groundedai-api-jyza.onrender.com/docs).** The Docker image on Render's
  free tier with a free Neon PostgreSQL + pgvector database. Document and question endpoints
  need an `X-API-Key` (available on request); `/docs`, `/health` and `/ready` are public. It runs
  the extractive generator in light mode; it sleeps after 15 minutes without traffic, and the
  first request then takes about a minute.

Neither runs the development branch.

## Evaluation

GroundedAI is evaluated per behaviour (retrieval, correctness, precision, refusals, quote
fidelity, edition changes), never as one score, because the fixes differ for each.

**Method.**

* Questions, key facts and expected behaviour are written before a run. Development and test
  splits are separate; test sets are run once with settings frozen beforehand and the thresholds
  pre-registered ([`evaluation/PREREGISTRATION_V2.md`](https://github.com/pouyapd/GroundedAI/blob/upgrade/evidence-quality-2026-12/evaluation/PREREGISTRATION_V2.md),
  development branch).
* Reports record the commit, settings and hardware. On the development branch, regression gates
  (`scripts/eval_gate.py`, 61 limits in light mode and 81 in full quality on the development
  sets) stop changes that lower quality.
* "Correct" means the answer contains every key fact. "Precision" is the share of shown answers
  that are correct.

**Held-out test, development branch, full quality** (2026-12-13; public MDCG and MHRA guidance
not used in development; 60 questions written without access to GroundedAI; run once):

| Pre-registered requirement | Threshold | Result |
|---|---|---|
| Quotes verbatim / on the page given | 1.0 / ≥ 0.98 | 1.0 / 1.0 (129 quotes) |
| Answerable questions correct | ≥ 0.60 | 0.60 (26 of 43) |
| False refusals | ≤ 0.25 | 0.05 (2 of 43) |
| Unanswerable questions refused | ≥ 0.80 | 0.80 (8 of 10) |
| Evidence among the top 5 passages | ≥ 0.80 | 0.82 |
| Changes the revision lists itself, found on the right page | all | 4 of 4 |
| **Shown answers that are correct (precision)** | ≥ 0.75 | **0.60 (26 of 43): not met** |
| **Reported edition changes that are not layout noise** | ≥ 0.75 | **0.73 (27 of 37): not met** |

**The release candidate failed two of its eleven pre-registered thresholds**, so the development
branch is not released. Full table with intervals:
[docs/EVIDENCE_QUALITY_2026-12.md](https://github.com/pouyapd/GroundedAI/blob/upgrade/evidence-quality-2026-12/docs/EVIDENCE_QUALITY_2026-12.md). On 2026-12-14 the raw
questions of this test set (and of the earlier MDR test set) were published with this branch by
mistake for about 30 minutes, then removed from its history; both sets are retired and will not
be used to validate any later version ([docs/HISTORY_REWRITE_2026-12.md](https://github.com/pouyapd/GroundedAI/blob/upgrade/evidence-quality-2026-12/docs/HISTORY_REWRITE_2026-12.md)).

**After the held-out run** (development data only; the test set was not used again): lists that
continue across pages, long numbered procedures and edition-comparison noise were worked on.
On a development challenge set of 18 list, procedure and wording questions, written by the
author during this work, precision rose from 0.60 to 0.87 (13 of 15 shown answers); the other
development sets kept or improved their results. The edition comparison reported no layout
noise on the labelled development pair (108 of 108) and 0.96 on a second, unlabelled pair.
These are development results, not independent validation and not a measure of accuracy on new
documents. A new held-out test written by someone without access to the code is pre-registered
in [`evaluation/PREREGISTRATION_V3.md`](https://github.com/pouyapd/GroundedAI/blob/upgrade/evidence-quality-2026-12/evaluation/PREREGISTRATION_V3.md) and has not been run.

**Earlier rounds (public version).** Real NIST publications (53 hand-written test questions, 108
test claims): extractive answers 0.725 correct with the current defaults, qwen2.5:1.5b 0.775;
the browser NLI check reached macro-F1 0.716 on the test claims against 0.388 for the lexical
check. A LoRA fine-tune of Qwen2.5-1.5B on a free Colab T4 improved the citation format but
lowered correctness on real documents (34 to 23 of 40), so it is not used. Details:
[docs/RESEARCH_EVALUATION.md](docs/RESEARCH_EVALUATION.md),
[docs/RELIABILITY_V3.md](docs/RELIABILITY_V3.md), [docs/FINETUNING.md](docs/FINETUNING.md),
[docs/EVALUATION.md](docs/EVALUATION.md).

## Known limitations

* **A verbatim quote is not a correct answer.** In full quality about 4 in 10 shown answers on
  the held-out test were wrong: a related sentence or only part of a list was quoted. Read the
  quote and its page.
* **Answers are copied sentences.** The default generator does not combine facts, convert units
  or reason over tables.
* **Wording unlike the document** is still a weak spot; the small cross-encoder matches words
  more than meaning.
* **Light mode** (the public demo and API) refuses many answerable questions worded differently
  from the document.
* **The server's claim check is lexical.** The NLI meaning check exists only in the browser
  demo.
* **The edition comparison lists sentences, not meaning**, and reports some re-cut sentences as
  changes.
* **OCR is checked, not perfect.** On scanned copies of two documents 16 of 29 questions were
  answered correctly, against 22 of 29 on the originals.
* **Small datasets, one author.** Most questions were written by the project author; no second
  annotator and no customer or regulatory professional has assessed GroundedAI.
* **Tenants, not users.** No user accounts, per-document permissions, read audit log or
  encryption at rest.
* **Answer time in full quality** is a few seconds per question on a laptop CPU (median 2.6 s
  through the API in one measurement on mains power).

Every limitation with its measurement (development branch):
[docs/KNOWN_LIMITATIONS.md](https://github.com/pouyapd/GroundedAI/blob/upgrade/evidence-quality-2026-12/docs/KNOWN_LIMITATIONS.md).

## Next priorities

1. **A new held-out test** written by someone without access to GroundedAI, as pre-registered in
   [`evaluation/PREREGISTRATION_V3.md`](https://github.com/pouyapd/GroundedAI/blob/upgrade/evidence-quality-2026-12/evaluation/PREREGISTRATION_V3.md), run once.
2. **Answer precision:** refuse or ask back when the best sentence answers only part of the
   question, and handle questions worded unlike the document.
3. **Merging and deploying the development branch** only if the new test passes; the free
   cloud instance would stay in light mode.
4. **The meaning check on the server**, with its own evaluation.
5. **User accounts, permissions and an audit log** before any shared use with confidential
   documents.

## Testing

```bash
cd backend && ruff check groundedai tests && ruff format --check groundedai tests && mypy && pytest
cd frontend && npm run lint && npm run typecheck && npm test && npm run build
python scripts/eval_gate.py        # answer quality against recorded limits (development branch)
python scripts/attack_check.py     # 32 attacks over HTTP (development branch)
```

The default suite is offline: SQLite, deterministic providers and a fake Ollama server; no
model, key or network is needed.

* **Development branch** (2026-12-14, development laptop, not yet run in CI): backend 924
  passed and 12 skipped (the PostgreSQL tests, run separately); front end 142; ruff and mypy
  clean; attack script 32 of 32; regression gates 61 of 61 (light) and 81 of 81 (full).
* **Public version** (`main`, CI run
  [43980548263](https://github.com/pouyapd/GroundedAI/actions/runs/43980548263)): all 8 jobs
  passed; backend 596 passed on Python 3.12 and 3.13, 8 PostgreSQL + pgvector tests, 103
  front-end tests, the online demo in a browser.

Details: [docs/TESTING.md](docs/TESTING.md).

## Repository layout

```
backend/groundedai/   api · core · ingestion · retrieval · generation · comparison* · models*
                      services · evaluation · persistence (models, migrations, search) · security
backend/tests/        unit · integration · api · e2e
frontend/             React 19 + TypeScript UI
evaluation/           datasets · gates* · configs · reports · pre-registrations*
examples/             two small sample PDFs with known content
scripts/              evaluation, browser checks, attack check*, model download*
experiments/          research code (fine-tuning, claim verifier, ONNX); not used by the app
docs/                 architecture, API, evaluation, security, privacy*, deployment, testing
```

<sub>* development branch</sub>

More: [CHANGELOG.md](CHANGELOG.md) · [release readiness (development branch)](https://github.com/pouyapd/GroundedAI/blob/upgrade/evidence-quality-2026-12/docs/RELEASE_READINESS.md) ·
[docs/API.md](docs/API.md) · [docs/MODELS.md](docs/MODELS.md)

## Contributing and licence

Contributions are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md). Please report security
problems privately ([docs/SECURITY.md](docs/SECURITY.md)). MIT licence ([LICENSE](LICENSE));
third-party packages and models keep their own licences
([THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)).
