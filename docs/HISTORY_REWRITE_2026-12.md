# History rewrite of the development branch (2026-12-14)

## What happened

On 2026-12-14 the branch `upgrade/evidence-quality-2026-12` was pushed to GitHub for the first
time. It contained the raw questions, reference answers and labels of two held-out test sets:

| Removed from every commit of the branch | Content |
|---|---|
| `evaluation/datasets/groundedai-regdocs-test-v2/questions.jsonl` | 60 test questions with answers and evidence quotes |
| `evaluation/datasets/groundedai-regdocs-test-v2/editions.jsonl` | 6 labelled edition changes |
| `evaluation/datasets/groundedai-mdr-test-v1/questions.jsonl` | 37 test questions with answers and evidence quotes |

Two reports also carried the per-question records of those runs (questions' answers, quotes and
claims). Their `per_question` lists were removed from every commit; the aggregate results, the
settings and the environment fields are unchanged, and a `per_question_removed` field says so:

* `evaluation/reports/evidence-quality-2026-12/regdocs-test-v2.json` (60 records removed)
* `evaluation/reports/hardening-2026-12/mdr-test-v1-final.json` (37 records removed)

The material was public for about 30 minutes (GitHub activity log: branch created 17:25:55 UTC,
history replaced 17:55:31 UTC). It is evaluation material, not credentials or personal data. No
other branch, tag or release contained it, and `main` was never changed. No pull request had been
opened from the branch.

## What was done

* A complete copy of the material and a Git bundle of every ref were kept outside the repository
  before anything was changed.
* The 67 commits of the branch that are not on `main` were rewritten with `git filter-repo`
  (`--refs ^7aa1e8a upgrade/evidence-quality-2026-12`, a file-info callback that dropped the
  three files and emptied the two `per_question` lists). Commits on `main` were not touched; the
  branch still starts from `main` at `7aa1e8a`. 65 commits got new IDs (table below); the two
  oldest did not contain the files and kept theirs.
* Checks on the rewritten branch: none of the three files is in any commit; no `per_question`
  list is in either report in any commit; a search for the text of all 97 questions finds nothing
  in any commit or commit message. The code, documents, aggregate reports and gates are otherwise
  identical to the old tip (`bae8423` -> `c10ddc4`).
* The branch was replaced with `git push --force-with-lease` (expected old tip `bae8423`).
* Commit IDs quoted in the documentation were changed to the new IDs. Reports keep the commit
  ID that was recorded when they were produced; use the table below to find the new one.

## What this cannot undo

* GitHub may keep the old commits reachable by their full ID until its garbage collection runs or
  GitHub support removes them; old IDs can still open on github.com in the meantime.
* Anyone who fetched or cloned the branch during those 30 minutes, or any cache of it, still has
  the material.

For this reason both sets are **retired**: `groundedai-regdocs-test-v2` and
`groundedai-mdr-test-v1` are permanently unsuitable for independent validation and are not run
again for a release. Their recorded results stay as historical evidence only. The next held-out
test (`evaluation/PREREGISTRATION_V3.md`) uses new documents, and its questions stay out of the
public repository until after its single run.

## Old and new commit IDs

| Old | New | Commit |
|---|---|---|
| `bae8423` | `c10ddc4` | README: workflow as two short horizontal diagrams |
| `8cda741` | `5067a16` | README: keep both workflow rows horizontal |
| `af36bed` | `9905113` | README: workflow diagram in two rows so it stays readable |
| `6980b6c` | `3ef43ba` | README: product overview with public and development features labelled apart |
| `940a991` | `8a32583` | Docs: final T6 cycle on development data |
| `6c44bff` | `2459ade` | Lists across pages, long procedures, and lists that refer back (T6, final cycle) |
| `8ca22d1` | `bbdb676` | Docs: T6 and T11 follow-up on development data |
| `c542b39` | `121401e` | Answers to list and procedure questions keep the whole list (T6) |
| `cb669b0` | `906ae75` | Edition comparison: short fragments re-cut at the same place and lone section numbers (T11) |
| `6e89556` | `6dd7cb1` | Docs: test results of the evidence-quality round |
| `70fc0ae` | `fb0ddc5` | e2e_browser.py: follow the interface of this round (Your documents, Show text, Read again, quoted answers, refusals that say why) |
| `2ee9b17` | `2293f91` | Docs: Compare page and full quality in the regulatory workflow; pointer in EVALUATION |
| `3618afc` | `24adefa` | README and release readiness: held-out result, failed gate, what would change the verdict |
| `de9ba7c` | `4ce1931` | Report of the evidence-quality round; pre-register the next held-out test (v3) |
| `dc5ed87` | `5a1ef89` | Release run on regdocs-test-v2 (held out, one run): T6 and T11 not met |
| `ad1fae0` | `05dc5db` | models status says which quality is in use; README: full quality, configuration defaults |
| `ec547f9` | `a95d8a9` | Docs: full-quality and OCR settings in .env.example |
| `3a6c9e8` | `4a59a7e` | Docs: security changes of this round and what attack_check.py does |
| `9711ed8` | `dc2418c` | Docs: known limitations of both qualities, OCR and the edition comparison |
| `c01ed52` | `a0417a6` | Leave orjson out of the dependency locks |
| `e441bf8` | `e67b56f` | Remove running headers and page numbers from pages read by OCR |
| `011406d` | `7f981a3` | Docs: full quality in MODELS and DEPLOYMENT (checked in Docker Compose); changelog of this round |
| `76779ea` | `b4069a4` | Freeze the settings of the regdocs-test-v2 release run |
| `d841bcb` | `a965803` | eval_scanned.py: address the test client as 127.0.0.1 (the rebinding guard refuses other hosts) |
| `79e888c` | `269113f` | Regression gate for the full-quality pipeline; measure answers on scanned copies |
| `8fca4e6` | `81961ac` | Say why an answer used more passages than the setting |
| `e8bb4fc` | `de91fd5` | Treat a cover line that only gains the document number as an edition label |
| `2f2263e` | `738a930` | Switch off the usage reporting of the model runtime; complete the dependency locks |
| `4e0ab3d` | `d5d4a30` | Fix server errors when one file is uploaded twice at once; add attack_check.py |
| `614e366` | `6c21434` | Mark changed powers in the word diff; say what the Compare page points out |
| `daa6688` | `ac02e50` | Never lose a sign, a symbol or a decimal point in an edition comparison |
| `c1c4455` | `b7e988a` | Tell references from figures in one place, and make Documents usable on a phone |
| `7026da4` | `aa1ce91` | Stop reporting article and footnote numbers as disagreements |
| `d5a772c` | `ad7eb4a` | Tidy the new tests for the linter |
| `3ca8835` | `ad54cf6` | Show quoted answers as quotes, and keep list items with their heading |
| `63c1896` | `fd0ce42` | Answer questions asked of a whole workspace |
| `8074c3f` | `5521a28` | Compare editions in the app: changes side by side, moved passages, export |
| `bb9064c` | `7e835e7` | Full-quality pipeline: search and answer by meaning when the local models are installed |
| `60c1c2c` | `6f7d67d` | Add development set regdocs-dev-v3: reworded, multi-passage and unanswerable questions |
| `524dd38` | `d8d5687` | OCR for scanned PDF pages, marked as such everywhere |
| `2e9f203` | `05f11d5` | Sentence chunk boundaries and better sentence choice in relevance v5 |
| `6bbcdf9` | `f7164d0` | Edition comparison: tell footnote markers from figures by their type size |
| `a8f9645` | `2ecd7db` | Add PDFium text engine, ONNX model runtime and semantic answers (v5) |
| `0305e77` | `9f518f7` | Frontend tests: cap vitest at 3 workers; per-core jsdom start-ups timed tests out at random |
| `e5790a5` | `566ac22` | Refuse cross-site writes and rebinding hosts; hide URL credentials |
| `2948bd6` | `d0dbb7b` | Claim check: a figure the answer asserts must be in the passage (QA-004) |
| `4f8b4ad` | `14300c1` | Evaluation: questions of the regulatory v2 benchmark (dev and held-out test) |
| `47a729b` | `6bcc5b6` | Extractive answers: relevance v4 (default), fewer false refusals |
| `f54c61c` | `d942f0a` | PDF text: keep numbered content lines and sentences that cross a page |
| `4988212` | `b820825` | Answer page: honest labels, open at page, exportable evidence record |
| `42c0ddb` | `f7150fd` | Answers: say why no answer is shown (refusal kinds) |
| `2a2081c` | `85c40f1` | Comparison: fix hidden figure changes and bound the cost; serve the original file |
| `a5e6bd8` | `cdfbffd` | Comparison: compare two editions of a document (added, removed, changed passages with pages) |
| `26271b6` | `a4a54c7` | Evaluation: pre-register release thresholds for a new held-out regulatory benchmark (v2) |
| `2f14851` | `35be2af` | Docs: backend test count at the final commit (652 passed, 11 skipped) |
| `8da0878` | `5be281d` | Docs: privacy, known limitations, release readiness, regulatory workflow and the hardening report |
| `74c948e` | `7a955b7` | Frontend: update development tooling with known vulnerabilities |
| `72ddbb2` | `5505bbf` | Status: say when documents and questions are sent to an Ollama server over the network |
| `b3fe9dc` | `37a8f6b` | Evaluation: answer-quality regression gate on the development sets, in CI |
| `18b1afd` | `c24f054` | Evaluation: held-out test runs with the final settings |
| `c94d648` | `8221e7a` | Browser demo: keep documents in this browser after a reload (opt-in) |
| `4a88e7a` | `c11eac8` | Ingestion: ignore PDF metadata titles that name no document |
| `48710b5` | `f6c87be` | Frontend: show the workspace and role, keep member keys off operator screens, name unsearched pages |
| `d4fa7d0` | `a9c7e91` | Answers: relevance v3 stops refusing over function words and framing verbs |
| `cdea0e3` | `ffce2d6` | Evaluation: public EU medical-device benchmark (dev and held-out test) with evidence validation |
