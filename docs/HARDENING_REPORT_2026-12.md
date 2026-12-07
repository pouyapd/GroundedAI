# Engineering report: hardening round, December 2026

Branch `upgrade/hardening-2026-12`, started from `main` at `7aa1e8a` on 2026-12-07. Local commits
only: nothing was pushed, merged, released or deployed, and the live API and demo still run `main`.
All figures come from report files and test runs on the development laptop (Windows 11, i7-1255U,
Python 3.12.7, Node 24). Each figure notes whether it was measured on mains or battery power
where timing matters.

## Outcome in one paragraph

The work closed the security gap and the lost-on-reload gap. It made refusals of scanned pages
explainable, built a public regulatory benchmark with a held-out test split, and put an
answer-quality gate in CI. It did not make answers good on unseen regulatory text. On the
held-out MDR test the default pipeline answered 14 of 33 answerable questions correctly and
refused 14 of them. Every quote was verbatim and on the right page, and all 4 unanswerable
questions were refused. GroundedAI is therefore not production-ready for confidential or
regulated use ([RELEASE_READINESS.md](RELEASE_READINESS.md)).

## The eight concerns

| # | Concern | Verified at the start | Now |
|---|---|---|---|
| 1 | The API answers extractively only | True on the live server (512 MB; no model fits). Ollama and transformers generators exist for local use | Unchanged. The status now says when an Ollama server at a network address receives questions and passages |
| 2 | Hashing embeddings | True by default; bge-small optional | Measured: bge-small ranks better (MDR development recall@1 0.25 to 0.60) but gave no more correct answers with the extractive generator (0.60 both; NIST validation 0.667 to 0.600), and costs about 590 MiB and 2 to 4 times the latency (battery). Hashing stays the default; bge-small stays optional |
| 3 | One shared key, no isolation, weak rate limits | True: any key read every document, metrics and bulk re-indexing | **Fixed:** tenants with member keys, isolation in every route and both search back-ends, operator-only endpoints, failed-key and read rate limits |
| 4 | Browser demo loses documents on reload | True | **Fixed as an opt-in:** IndexedDB storage, off by default, deleted on opt-out or reset |
| 5 | English, text PDFs only, no OCR | True; scanned pages were skipped silently | **Partly:** pages without text are recorded, listed and named in refusals; extraction has a time limit; AES-encrypted PDFs are read; placeholder titles ignored. No OCR; English-only checks remain |
| 6 | Correctness, false refusals, unsupported answers | Development: 7 of 20 MDR answerable questions refused | **Partly:** relevance v3 cut development false refusals (7 to 4, 6 to 5, 14 to 13) with no correct refusal lost. Held-out MDR: 14 of 33 refused, 14 of 33 correct |
| 7 | Weak version-change detection | 0 of 4 real NIST edition changes; 16 of 18 fictional | **Not improved.** The two fictional misses were analysed (a relevance refusal; amounts in pence such as "20p" are not read as figures). No document-to-document comparison |
| 8 | No real customer validation | True | Unchanged. None was invented; no one was contacted |

## Before and after

| Measure | Before (`main` 7aa1e8a) | After (branch) | Source |
|---|---|---|---|
| Backend tests | 596 passed, 8 skipped | 650 passed, 11 skipped | pytest, SQLite |
| PostgreSQL + pgvector tests | 8 | 11 passed | `scripts/dev_postgres.py` |
| Front-end tests | 100 test definitions | 114 tests passed (111 definitions) | vitest |
| Online demo browser checks | 16 | 20 of 20 | `scripts/e2e_demo.py` |
| Browser journey (full app) | 24 | 24 of 24 | `scripts/e2e_browser.py` |
| `npm audit`, all dependencies | 12 (1 critical, 2 high, 9 moderate; development tools) | 0 | npm |
| `pip-audit` prod / dev / ml | ml and dev locks: `filelock` with CVE-2026-144388 | clean (`filelock` 4.3.3; `cryptography` 51.0.1 added at a version without advisories) | pip-audit 2.10.1 |
| Tenant isolation | none | every route, both back-ends | `test_tenancy_api.py`, `test_postgres.py` |
| Regression gate | none | 61 limits on 6 sets; 3 offline sets in CI | `scripts/eval_gate.py` |

Answer quality, extractive generator and hashing embedder, relevance v2 (before) and v3 (after):

| Set (split) | Answerable correct | False refusals | Unanswerable refused | Conflicts reported |
|---|---|---|---|---|
| MDR development | 10 → 12 of 20 | 7 → 4 | 4 of 4 → 4 of 4 | n/a |
| dev-v1 (development) | 10 → 11 of 17 | 6 → 5 | 6 of 6 → 6 of 6 | 1 → 1 |
| synthetic-v1 (evaluation) | 24 → 24 of 41 | 14 → 13 | 9 of 10 → 9 of 10 | 0 → 0 |
| versions-v1 (development and validation) | 20 → 20 of 24 | 3 → 3 | 10 of 10 → 10 of 10 | 16 → 16 of 18 |
| NIST validation | 10 → 10 of 15 | 1 → 1 | 3 of 3 → 3 of 3 | n/a |
| NIST validation, relevance | 2 → 2 of 7 | 3 → 3 | 7 of 7 → 7 of 7 | n/a |

Held-out tests, run once with the final settings (mains power, commit `c94d648`):

| Set | Answerable correct | False refusals | Unanswerable refused | Quotes verbatim, right page | Recall@5 |
|---|---|---|---|---|---|
| MDR test (first run) | 14 of 33 (0.42, 95% CI 0.24–0.61) | 14 | 4 of 4 | 100%, 100% | 0.68 |
| NIST test (used in earlier rounds) | 25 of 40 (0.625), same as before | 10, same as before | 4 of 6, same | 100%, 100% | 0.86 |

The MDR test has no "before" run by design: it was written before any run and used once. Failure
analysis of the MDR test: all 14 false refusals came from the relevance gate (8 with the evidence
retrieved, 6 without), and 5 answers quoted real text that does not answer the question. No
setting was changed afterwards.

## What was done, by commit

| Commit | Change |
|---|---|
| `73bda8a` | Per-tenant keys, document isolation, operator-only endpoints, auth-failure and read rate limits, `whoami`, pgvector iterative scans; a tenant bug in processing found on PostgreSQL and fixed |
| `ea67fbb` | Pages without text recorded and named; parse time limit; AES-encrypted PDFs; `cryptography` 51.0.1, `filelock` 4.3.3 |
| `cdea0e3` | EU medical-device benchmark (development and held-out test), hash-checked fetching, evidence validation |
| `d4fa7d0` | Relevance gate v3, with development reports and the bge-small comparison |
| `48710b5` | Front end: workspace and role, member keys kept off operator screens, unsearched pages shown |
| `4a88e7a` | Placeholder PDF titles ignored |
| `c94d648` | Browser demo: keep documents after a reload (opt-in); a reset race found by the e2e check and fixed |
| `18b1afd` | Held-out test runs |
| `b3fe9dc` | Answer-quality regression gate, in CI |
| `72ddbb2` | Status note when text goes to an Ollama server at a network address |
| `74c948e` | Front-end development tools updated (npm audit 12 → 0) |
| (docs) | README, ARCHITECTURE, SECURITY, TESTING, EVALUATION, ONLINE_DEMO, CHANGELOG updated; PRIVACY, KNOWN_LIMITATIONS, RELEASE_READINESS, REGULATORY_WORKFLOW and this report added |

## Decisions

* **Hashing stays the default embedder.** The semantic model improved ranking but not answers,
  and does not fit the free server.
* **Relevance v3 is the default; v1 and v2 stay selectable.** It was developed on development
  and validation sets only.
* **The free instance keeps its 100-page limit.** The MDR (175 pages) needs a local run or a
  higher limit. Indexing it locally took 143 MB and 26 s; the instance's 0.1 CPU has not been
  measured, and changing it would be a deployment.
* **Browser storage is opt-in.** It stores documents unencrypted on the visitor's device, so it
  must be the visitor's choice.
* **No word lists were tuned on the held-out test.** The words it exposed ("deadline", "maker",
  "define") are evidence for a semantic relevance signal, to be built on new development data.
* **Amounts in pence ("20p") were not added to the figure reader.** They hardly matter for EU
  regulatory text, and the obvious pattern also matches strings such as "720p".

## Not done

* OCR, a document-to-document version comparison, a semantic relevance signal, user accounts,
  per-document permissions, audit logging, encryption at rest.
* A CI run of this branch (it has not been pushed), a deployment, or a measurement on the free
  instance.
* Any customer or consultant contact or validation.

## Next steps, in order

1. Owner review; push the branch and open a pull request; CI including the new gate.
2. Deploy with a database copy first; migrations 0003 and 0004 run at start
   ([RELEASE_READINESS.md](RELEASE_READINESS.md#deploying-this-branch-to-the-live-service-owner-decision)).
3. A semantic relevance signal (for example the bge-small similarity between question and
   passage, or the browser's NLI model on the server), developed on new development questions,
   then a new held-out test split with a second annotator.
4. A pilot with users on public MDR/IVDR/MDCG documents, recording where answers fail.
