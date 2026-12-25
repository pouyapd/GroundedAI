# Changelog

## Unreleased

## DocStress 0.1.0 (release candidate, 2026-12-25)

First release of DocStress; notes for readers in `docs/docstress/RELEASE_NOTES.md`.

### Diagnostic evaluation and fixes (2026-12-26)

- **New:** a diagnostic evaluation of DocStress itself: systems with injected defects and clean
  systems, a ground truth computed without DocStress's checks, a development split (the six
  built-in suites) and a held-out split (three new suites) frozen by hash and run once. Held-out
  result: precision and recall 1.000 (2,875 positives, no misses, no false alarms in 3,520 clean
  tests), stage attribution 2,706 of 2,707. Five probes document known limits of the answer and
  citation checks. Protocol in `evaluation/docstress-diagnostics/PROTOCOL.md`, results in
  `docs/docstress/DIAGNOSTIC_EVALUATION.md`, script `scripts/docstress_diagnostics.py`.
- **Fixed:** the retrieval check failed a passage that contained the fact when a page break fell
  just before the value (the footer and the next page's header sit between the two parts of the
  sentence). Each page part is now matched on its own. Benchmark stage counts corrected: 16
  failures moved from retrieval to the answer or citation stage; pass rates unchanged.
- **Changed:** the Pages workflow builds the GroundedAI demo at `/GroundedAI/` from the frozen
  tag `groundedai-final`, so merging DocStress does not deploy the GroundedAI development code.
  The DocStress demo is built from the branch and served under `/docstress/`.

### DocStress release preparation (2026-12-25)

- **New:** five more built-in suites (staff handbook, cloud service terms, laboratory centrifuge,
  e-bike, fire safety plan): six suites, 57 facts, 676 tests per target. Suites can set their own
  filler text and superseded-edition notice. New units: seconds, days, weeks, GB, rpm, mL, Wh,
  km, km/h.
- **New:** stricter suite validation: a fact's value, alternative or restated form written
  anywhere else in the documents, two facts that can read as the same value, labels too long for
  the table layout, and digits in filler text are refused.
- **New:** `scripts/docstress_benchmark.py` runs every suite against the controls, the baseline
  and GroundedAI, with a fact-level bootstrap; results in `docs/docstress/BENCHMARK.md`, and CI
  checks that they reproduce. How the suites are built: `docs/docstress/SUITES.md`.
- **New:** methodology tests for every suite (controls, planted bugs, edit coverage,
  deterministic rendering, replay and shrink, interval and McNemar values) and an end-to-end
  browser check of the whole interface in both modes (`scripts/e2e_docstress.py`), run in CI.
- **New:** the interface loads one precomputed sample run per suite when that suite is first
  shown; the run shown always belongs to the suite selected.
- **Changed:** the 3D view of the failure heatmap was removed: it showed the same numbers as the
  heatmap and added no analysis.
- **Changed:** the repository README now presents DocStress; the GroundedAI README moved to
  `docs/GROUNDEDAI.md`. The Pages site adds the DocStress demo under `/docstress/`; the GroundedAI
  demo keeps its URL.
- **Fixed:** Wilson interval bounds at 0 and n events are exact (the upper bound was
  0.9999999999999999). The local app did not serve the per-suite samples. Icon buttons in the run
  history had no distinct accessible names. The run lists of the Failure Explorer and the
  Overview mixed runs of other suites.
- **Accessibility:** wide tables, page previews and commands scroll with the keyboard; the
  "Skip to content" link no longer changes the page shown; text and chart labels meet WCAG AA
  contrast in both themes; a part of the pipeline that was not reached is drawn dashed instead of
  faded. `scripts/a11y_docstress.py` runs axe-core on every page (no violations found), and the
  end-to-end check covers keyboard use.
- **Removed:** the remaining files of the two retired GroundedAI held-out sets
  (`groundedai-regdocs-test-v2`, `groundedai-mdr-test-v1`: READMEs, manifests, the question
  specification and three aggregate reports). Nothing current used them; they stay unchanged in
  the tag `groundedai-dev-final`. `fetch_regulatory_corpus.py` no longer downloads their PDFs.
- **Security:** the local app (`docstress ui`) answers only requests addressed to 127.0.0.1 or
  localhost, refuses POST requests from other web sites, and forbids framing. Replaying or
  shrinking an HTTP case needs a confirmation of the URL it will call. `HttpTarget` itself now
  refuses URLs with credentials or without a host. opentelemetry-api in the browser lock was
  updated to 1.45.2. Details: `docs/SECURITY.md`.

### DocStress (2026-12-23, branch `docstress/foundation`)

- **New:** DocStress, a tester for document question answering systems, in `backend/docstress`:
  six edit families with known answers, deterministic PDF rendering, checks of four stages
  (extraction, retrieval, answer, citation), Wilson intervals and exact McNemar comparisons,
  reproducible case files with replay and shrinking, an HTTP protocol for outside systems,
  and four planted-bug targets that validate the checks. Command: `docstress`.
- **New:** a report explorer (`docstress ui`, `frontend/docstress.html`) with a heatmap and a
  stage-by-stage failure view, which also runs in the browser with Pyodide.
- **New:** the DocStress interface was redesigned as a full application: overview with
  intervals, suites, systems (HTTP connection check in the local app), runs with real
  per-variant progress and stop, a failure explorer with filters and replay/shrink,
  analytics (heatmap, comparisons, an optional 3D view), reports with JSON/CSV export,
  settings, dark and light themes, and phone layouts. Runs are kept in the browser
  (IndexedDB). The engine gained a progress hook and cancellation
  (`docstress/execution.py`); the methodology and results are unchanged.
- **Fixed (quality review):** 3D labels overlapping the hint and the 0 tick among the bars; the
  run and suite selects were hidden below 960 px wide (now a bar at the top of each page); the
  top bar overflowed between 960 and 1100 px; opening the same report twice added a copy; the
  selected run was lost on reload and could differ from the run of an opened failure link;
  stages a target does not expose were counted as 0 failures; light-theme secondary text was
  below 4.5:1 contrast; layouts overflowed on 360 px phones; opening a case file as a report
  and failed connection checks gave unclear messages.
- GroundedAI is frozen as the first reference target (`grounded`); its final state is kept in
  the tags `groundedai-final` and `groundedai-dev-final` and the branch `legacy/groundedai`.
  See `docs/docstress/README.md`.

### Dependency security updates (2026-12-23)

- **Security:** pypdf 6.21.4 → 7.4.2 (GHSA-vxwm-8m4v-3m2w, memory use through crafted CMap
  entries) in all locks and in the browser runtime; the bound in `pyproject.toml` is now `<8`. The
  full backend suite passes, and a full DocStress run gives the same verdict and failed stage for
  every test as with 6.21.4.
- **Security:** transformers 5.19.0 → 5.25.0 (GHSA-p9cj-vqc4-6qf6) in the ML lock and the Colab
  requirements. It needs huggingface-hub 2, so the ML lock also moves to huggingface-hub 2.8.0,
  sentence-transformers 6.3.0 and langchain-huggingface 1.3.0. The local ML path was not re-run.
- **Security:** vite 8.3.4 → 8.3.7 (GHSA-p4f5-76q4-ffq7, development server), parse5 8.1.1 and
  semver 6.3.2 in the front end's build and test tools. `npm audit` reports nothing.

## GroundedAI after 0.1.0 (October to December 2026, before DocStress)

### Dependencies and README (2026-12-15)

- **Security:** orjson 3.13.0 removed from the dependency locks (PYSEC-2026-4403 to -4406, no fixed
  release). Only `langsmith` asked for it and it works without it; GroundedAI never imported it. The
  locks are now installed with `--no-deps` in CI and in the Docker image.
- **Security:** filelock 4.2.10 → 4.3.3 in the development and ML locks (known vulnerabilities fixed
  in 4.3.0); cross-spawn, undici, zod, eslint and typescript-eslint updated in the front end's build
  tools (12 npm advisories, none in the shipped bundle).
- **CI:** the dependency audit now also covers the development lock and the front end's build tools.
- **Browser demo of this branch starts again:** the server start-up always began a thread to load
  models, which WebAssembly cannot do. The thread now starts only when a local model is configured.
  orjson is no longer loaded in the browser either. The live demo (`main`) was not affected.
- **Tests:** the re-index panel test waits for the call it checks (it failed now and then in CI);
  `scripts/e2e_demo.py` follows the current answer card.
- **README:** opens with a screenshot of the live demo, the main points and a table of what is in
  the live demo, the API and the development branch.

### Held-out test sets retired (2026-12-14)

- The raw questions, answers and labels of `groundedai-regdocs-test-v2` and
  `groundedai-mdr-test-v1`, published with this branch by mistake, were removed from its history;
  the per-question records of their two reports were removed too, the aggregate results are
  unchanged. Both sets are retired from independent validation
  ([docs/HISTORY_REWRITE_2026-12.md](docs/HISTORY_REWRITE_2026-12.md)). Commit IDs in reports and
  gates were changed to the rewritten history (2026-12-15). The next held-out split keeps its questions out of the public repository until
  after its run.

### Documentation (2026-12-14)

- **README rewritten** for first-time readers: the problem, what differs from a PDF chatbot, the
  workflow, architecture, verification pipeline, edition comparison, security, technology,
  evaluation with the failed held-out thresholds, limitations and next priorities. Features of
  this branch are labelled apart from the public version (`main`, live demo, deployed API).
- **Development-preview screenshots** `docs/images/dev-preview-answer.png` and
  `docs/images/dev-preview-compare.png`, taken from the running application.

### T6 and T11 follow-up (2026-12-14)

- **Lists and procedures in answers:** numbered items keep their number and their list; a list is
  collected from its start to its end, across page footnotes; "This includes for example:" lists
  are quoted with the statement they belong to. Development challenge set: precision 0.60 to 0.73.
- **Lists across pages and long procedures:** a list continued after a page's footnotes is
  completed from the next page; numbered steps are followed across chunks; the list limit is the
  setting `answer_list_max_chars` (default 1700, was 700). A list that refers back ("a similar
  approach") is scored with the sentence it refers to. Challenge set: precision 0.73 to 0.87.
- **Edition comparison:** short fragments cut differently at the same place and lone section
  numbers are no longer reported as changes; a change of a leading section number only is listed
  apart as `numbering`. Figures are always reported.

### Evidence quality and product round (2026-12-08 to 2026-12-11)

Branch `upgrade/evidence-quality-2026-12`; report: `docs/EVIDENCE_QUALITY_2026-12.md`.

- **Full quality:** with three small local models (`groundedai models download`, about 250 MB,
  pinned by SHA-256) the server searches by meaning (bge-small, ONNX Runtime), reranks and scores
  answer sentences with a cross-encoder, searches each part of a multi-part question, keeps copies
  of one passage in two editions from crowding out other passages, and completes lists cut by a
  chunk boundary. `GROUNDEDAI_QUALITY=auto` uses it when the models are there; the light mode is
  unchanged. regdocs-dev-v2: 0.33 to 0.79 of answerable questions correct, false refusals 0.51
  to 0.02, recall@5 0.65 to 0.90; every quote still verbatim and on the right page.
- **Documents:** PDFium text engine; OCR of scanned pages (RapidOCR, PP-OCRv5) marked as OCR
  in documents and answers; sentence chunk boundaries; numbered lines and sentences that cross a
  page kept; footnote markers told from figures by type size.
- **Edition comparison:** a Compare page and `POST /api/v1/documents/compare` list the changed,
  added and removed sentences of two editions with the page in each, point out changed figures,
  units, signs, limits, conditions, obligation words, classes and references, count moved text,
  and separate running headers, page numbers, cover labels, footnote numbers and abbreviations.
  Export as CSV or Markdown. Dev pair: 35 of 35 changes the revision lists itself found on the
  right page.
- **Answers:** questions to a whole workspace; quoted answers shown as quotes, list items with
  their heading; article, rule and footnote numbers no longer reported as disagreeing values;
  refusals say why; answer list kept in the browser tab (optionally on the device); evidence
  record export (Markdown, JSON).
- **Security and reliability:** cross-site writes and DNS-rebinding hosts refused; URL
  credentials hidden; two uploads of one file at the same moment no longer fail with a server
  error; `scripts/attack_check.py` runs 32 attacks against a live server (all stopped); ONNX
  Runtime's usage reporting to Microsoft switched off.
- **Dependencies:** the locks now include ONNX Runtime, tokenizers, pypdfium2 and the OCR
  packages (the production image could not start full quality before), with the headless OpenCV
  build; installed with `--no-deps`.
- **Evaluation:** development sets regdocs-dev-v3 and -v4 (reworded, multi-part, workspace-wide
  and unanswerable questions), `scripts/eval_editions.py`, `scripts/eval_scanned.py`, and a
  regression gate for the full pipeline (`evaluation/gates/full-development.json`).

### Hardening round (2026-12-07)

Branch `upgrade/hardening-2026-12`; report: `docs/HARDENING_REPORT_2026-12.md`.

- **Security:** per-tenant member keys (`GROUNDEDAI_TENANT_API_KEYS`) next to the operator key;
  documents carry a tenant and every document, question and retrieval route and both search
  back-ends filter by it (migration 0003); metrics, bulk re-indexing and evaluation runs need the
  operator key; failed keys are rate limited per client address; `GET /api/v1/whoami`. The status
  says when questions or document text go to an Ollama server at a network address.
- **Documents:** pages without a text layer are recorded (migration 0004), listed per document
  and named in refusals; text extraction has a time limit (`GROUNDEDAI_MAX_PARSE_SECONDS`);
  AES-encrypted PDFs without a password are read; word-processor placeholder titles are ignored.
- **Answers:** relevance gate v3 (the default) no longer refuses over function words and framing
  verbs. Development sets: false refusals 7 → 4 (MDR), 6 → 5, 14 → 13, no correct refusal lost.
- **Browser demo:** optional *Keep my documents in this browser after a reload* (IndexedDB, off by
  default; deleted when switched off or on reset).
- **Front end:** the header names the workspace; member keys do not see operator screens.
- **Evaluation:** EU medical-device benchmark (24 development and 37 held-out test questions on
  MDR 2017/745 and MDCG guidance, PDFs fetched with SHA-256 checks, evidence validated);
  held-out result 14 of 33 answerable questions correct, 14 false refusals, 4 of 4 refusals
  right. `scripts/eval_gate.py` checks the development sets against recorded limits in CI.
- **Dependencies:** `cryptography` 51.0.1 added; `filelock` 4.3.3; front-end development tools
  updated (cross-spawn, undici, zod, eslint, typescript-eslint); `pip-audit` and `npm audit` clean.
- **Docs:** new PRIVACY, KNOWN_LIMITATIONS, RELEASE_READINESS and REGULATORY_WORKFLOW pages.

### LoRA fine-tuning results (2026-11-17)

- **Documented:** the first complete LoRA run (Qwen2.5-1.5B-Instruct, rank 16, free Colab Tesla
  T4, 180 steps, 40 min) in `docs/FINETUNING.md`; the run's JSON records and reports in
  `evaluation/reports/finetuning-2026-11/run1/` with a SHA-256 manifest (weights not committed).
- **Result:** the adapter followed the application's format in every reply (protected test set:
  53 of 53, base 27) and refused all 6 questions it should refuse (base 5), but answered fewer
  questions correctly (34 → 23 of 40; paired −.275, CI −.425 to −.150), with the same drop on both
  NIST validation sets. **The adapter is not used;** the application's models and code are
  unchanged.
- **Added:** `docs/PORTFOLIO_SUMMARY.md`; `backend/tests/unit/test_finetuning_results.py` checks
  the committed reports against the manifest and the figures quoted in the documentation.

### Added-detail rule made optional (2026-11-15)

- **Changed default:** `GROUNDEDAI_CLAIM_DETAIL_CHECK` is now `off` by default; `on` (or `v1`)
  turns the added-detail rule on. On the 108 protected test claims the rule lowered macro-F1
  (.409 → .388), flagged 3 more correct claims and did not lower false "supported" (.078). The
  implementation is unchanged; no new score is claimed. The UI says "Added details: not checked
  (optional rule, off by default)" when it did not run. The NLI meaning check is unaffected.

### Reliability round 3 (November 2026)

Full write-up: `docs/RELIABILITY_V3.md`; reports in `evaluation/reports/reliability-v3/`.

- **Changed defaults:**
  - `GROUNDEDAI_CONFLICT_CHECK=disagreement-v3`: two editions of one document are compared, and differences are reported as `different_versions` with both quotes, editions and pages; GroundedAI does not decide which edition applies.
  - `GROUNDEDAI_EXTRACTIVE_RELEVANCE=v2`: the extractive generator refuses when an asked word appears in no retrieved passage, and names the word.
  - `GROUNDEDAI_CLAIM_DETAIL_CHECK=v1`: statements that add two or more consecutive words found in no passage are partial (made optional and off by default on 2026-11-15, see above).
  - The old behaviour stays available with `disagreement-v1`, `v1` and `off`.
- **Added:** every answer reports `relevance` and `checks_run`. The UI lists the checks that ran as separate rows: retrieval, citation labels, lexical match, added details, relevance, meaning, correctness.
- **Added (online demo):** an optional meaning check with an NLI model (DeBERTa-v3-xsmall, int8 ONNX, ONNX Runtime Web on WebAssembly), shown next to the lexical check and never merged with it. `scripts/bench_meaning_check.py` measures it in a real browser.
- **Added:** detection of documents indexed with older settings (text clean-up, chunking, embedding model). Safe bulk re-indexing comes with it:
  - available through `POST /api/v1/documents/reindex`, the Documents page and `groundedai reindex`;
  - each document stays searchable and keeps its previous index if re-indexing fails;
  - ids are kept.
- **Fixed:** re-ingesting a document that had been indexed before deleted its stored file when the current settings found no text in it.
- **Added:** validation data written before the checks: `groundedai-versions-v1` (fictional editions) and `groundedai-nist-val-relevance-v1`.
- **Added scripts:**
  - `scripts/eval_disagreement.py`;
  - `scripts/compare_rag_reports.py` (paired bootstrap);
  - `scripts/evaluate_conflict_cases.py --check`;
  - `train_lora.py --max-steps/--smoke`.
- **Measured, protected test set:**
  - version changes found: 0 of 4 (unchanged);
  - unanswerable questions refused by the extractive generator: 4 of 6 (from 1);
  - extractive correct answers: .625 (from .725) and false refusals: 10 (from 3);
  - test claims: NLI macro-F1 .716, against .388 for the lexical default;
  - the added-detail rule did not help on the test claims.
- **Not completed:** LoRA training (about 3.7 hours per epoch on the CPU; smoke test only).

### Real-document evaluation and experiments (November 2026)

Full write-up: `docs/RESEARCH_EVALUATION.md`.

- **Changed defaults:** `GROUNDEDAI_TEXT_CLEANUP=v2` and `GROUNDEDAI_EXTRACTIVE_MATCHING=prefix`
  (Experiment A), after checks on every other document and question set
  (`docs/RESEARCH_EVALUATION.md`, "Making Experiment A the default"). Documents indexed earlier
  keep their text until they are re-ingested; `v1` and `exact` restore the old behaviour.
  Reports recorded before these settings existed are replayed with `v1` and `exact`.
- **Changed:** text clean-up v2 removes a line that is only a number only when it follows the
  page order, and counts only valid lower-case roman numerals as page numbers.
- **Security:** pypdf 6.21.4 (from 6.20.0) and certifi 2026.10.23, for published advisories;
  also in the online demo's runtime.
- **Security:** filelock 4.2.10 and setuptools 84.2.1 in the development and ML locks.
- **Online demo:** when the model cannot be loaded, the message now says how to retry (choose
  the model again) and keeps its sentences apart; found by blocking the download on the live
  site. The live site was re-tested after deployment (`docs/RESEARCH_EVALUATION.md`, "Live demo
  after deployment").

- **Fixed:** facts written before an `INSUFFICIENT_EVIDENCE` marker were treated as part of a
  refusal and never checked; they are now checked and shown as a partial answer, with a warning.
- **Fixed:** the chunk viewer showed only the first 50 chunks of a document; it now pages
  ("Show more chunks").
- **Added (opt-in at first):** `GROUNDEDAI_TEXT_CLEANUP=v2` removes repeated page headers and footers,
  joins words hyphenated at line ends and expands ligatures in PDF text;
  `GROUNDEDAI_EXTRACTIVE_MATCHING=prefix` lets the extractive generator match other forms of the
  question's words.
- **Added:** real-PDF datasets on NIST publications (`groundedai-nist-v1`, 53 test questions;
  `groundedai-nist-val-v1`, validation; `groundedai-claims-nist-v1`, 108 hand-written claims),
  `scripts/fetch_nist_corpus.py` (PDFs are downloaded and hash-checked, not committed), and an
  end-to-end evaluation (`groundedai.evaluation.rag_eval`, `scripts/rag_eval.py`): retrieval,
  correctness, abstention, citations, quotes, pages, conflicts and time, reported separately.
- **Added:** `experiments/` (not used by the application): embedding fine-tuning, a claim
  verifier (rule-based, pretrained NLI, fine-tuned), an answer-level check, ONNX export and int8
  quantization, and the data and code for a LoRA run that was not completed.
- **Measured:** reports in `evaluation/reports/research-2026-11/`. The clean-up and matching
  settings raised correct extractive answers on the test set from .600 to .725; fine-tuned
  embeddings and the fine-tuned verifier showed no reliable gain; a pretrained NLI model
  verified hand-written claims much better than the lexical check (macro-F1 .723 against .409).

### Earlier

- `scripts/record_demo_preview.py`: an animated preview recorded from the live demo (real
  screenshots of a real answer); `scripts/make_social_preview.py`: the repository's social
  preview image from two real fragments of a live answer.
- `scripts/e2e_demo.py` accepts refusals in the model step and takes card screenshots without
  the sticky header.
- The in-browser model was checked end to end on the live site (`docs/ONLINE_DEMO.md`).
- Launch visuals (`docs/images/linkedin-launch*.png`) built around crops of a real answer card
  from the live demo: `scripts/capture_launch_fragments.py`, `scripts/make_linkedin_visual.py`.

## 0.1.0 — 2026-10-19

The first public version. Everything below runs locally on a CPU, and the online demo runs in
the visitor's browser; no hosted inference service is part of the release.

### Online demo

- **Live:** https://pouyapd.github.io/GroundedAI/ (GitHub Pages, static files only).
- The unchanged FastAPI application runs in the browser (Pyodide in a Web Worker): uploads,
  PDF extraction, indexing, retrieval, the prompt and all checks. Two synthetic sample PDFs
  and example questions; files uploaded by visitors stay in the tab.
- Optional language model in the page: Qwen2.5-1.5B-Instruct (MLC 4-bit build) on WebGPU
  through WebLLM, asked in two steps so its reply goes through the same claim check.
- Pinned runtime: wheels with SHA-256 in `frontend/browser-runtime.lock.json`;
  `scripts/build_browser_runtime.py` builds it, `scripts/e2e_demo.py` checks the demo in a
  browser (also the deployed URL, from the Pages workflow). See `docs/ONLINE_DEMO.md`.
- Interface: demo panel with start-up progress, generator choice and reset; sample questions;
  refined styling (header, cards, answer, evidence quotes); header static on phones.

### Application

- PDF, text and Markdown upload with validation (type, size, magic bytes, encoding), page-aware
  chunking, and deletion of unreadable files with the reason kept; re-upload retries.
- Hybrid retrieval (BM25 + embeddings, Reciprocal Rank Fusion, optional cross-encoder rerank) on
  SQLite FTS5 or PostgreSQL + pgvector; questions can be limited to selected documents.
- Generators: a deterministic extractive demo (default), Ollama (tested with qwen2.5:1.5b) and
  transformers (tested with Qwen2.5-0.5B-Instruct). A missing model gives `503
  model_unavailable` with setup guidance, never a silent fallback.
- After generation: citation-label validation, a claim check that gives every statement a
  status with the exact quote and page, refusal recognition, and `invalid_output` for replies
  without answer text.
- Before generation: a disagreement check that shows conflicting sources with both quotes
  (values for different dates or groups kept apart), and flags for instruction-like passages.
- React UI: Documents, Ask (document selector, claim check, disagreement panel, evidence with
  pages), Evaluation dashboards and Operations status; light and dark themes; phone layout.
- FastAPI with OpenAPI docs, Alembic migrations, health and readiness probes, Prometheus metrics,
  rate limits, optional API key; Docker image and Compose file.

### Checks, two versions

- `claims-v1` (default) and `claims-v2` (opt-in, `GROUNDEDAI_CLAIM_CHECK=claims-v2`): claims-v2
  judges each statement on the few sentences that carry it, reads a short list of equivalent
  wordings, compares negation sentence by sentence, reads ordinals and names, reports
  unresolvable citation labels, gives separate evidence / citation / relevance verdicts, and
  warns when an answer does not mention a conflict.
- `disagreement-v1` (default) and `disagreement-v2` (opt-in): ranges compared as a whole,
  validity dates kept apart from edit dates, requirement wording, equivalent words.

### Evaluation

- Retrieval and answer benchmarks on a 56-question synthetic set, a 25-question development set,
  and a 660-case reliability suite for the checks (frozen test split, model-written labels).
- Recorded runs with qwen2.5:1.5b (Ollama) and Qwen2.5-0.5B (transformers), with hardware,
  model revision and power source in every report.
- `groundedai-claims-review-v1` and `scripts/claim_review.py`: real model answers on a new
  question set, exported statement by statement, with a scorer that compares labels with both
  claim-check versions.

### Fixed in the release candidate

- A section heading on its own line is no longer part of the next sentence, so quotes and
  extractive answers no longer start with it ("Tickets A single adult ticket ..."). No
  evaluation measure changed.
- Conflict reports no longer pair statements from a document that never mentions the
  organisation the question names (both check versions).
- claims-v2 no longer hides a whole answer that a model wrapped in brackets.
- `scripts/claim_review.py score` scores only statements on which every label file agrees (it
  used the first file alone) and lists disputed statements; the review page announces labels
  restored from the browser and can clear them.
- `scripts/e2e_browser.py` no longer leaves its test folder (uploaded files and database)
  behind on Windows.
- `scripts/answer_behaviours.py` splits answer-evaluation reports into separate behaviours.

### Known limitations

See the README's Limitations section: lexical checks, small local models, synthetic and small
evaluation data, no OCR, single-tenant.
