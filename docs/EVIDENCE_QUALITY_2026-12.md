# Evidence quality and product round (December 2026)

Branch `upgrade/evidence-quality-2026-12`, 2026-12-08 to 2026-12-12, on top of the hardening
round (`9f518f7`). Nothing was pushed, merged, released or deployed; the live API and the live
demo still run `main`. All figures come from report files named below; timings are from the
development laptop (Intel i7-1255U, no GPU, Windows 11), on mains power unless marked.

## Result in one paragraph

A full-quality mode with three small local models now answers 0.77 to 0.81 of the answerable
questions of the regulatory development sets correctly (0.33 to 0.60 at the start of the round),
with every quote verbatim and on the right page. On the held-out regulatory test set, run once
with settings frozen beforehand, it met 9 of the 10 pre-registered answer thresholds: 0.60 of
answerable questions correct (threshold 0.60), 2 of 43 refused, 8 of 10 unanswerable questions
refused, recall@5 0.82, every quote verbatim and on the right page. **It failed answer precision:
26 of 43 shown answers were correct (0.60; threshold 0.75).** The edition comparison found all 4
changes the test document lists itself (T10 met), but 10 of its 37 reported changes were text
that stands in the other edition too (T11: 0.73, threshold 0.75; failed). The release candidate
therefore **does not meet the release criteria.** Edition comparison, OCR, workspace-wide
questions, the answer workflow and the security fixes are implemented and tested; the Docker
Compose stack runs full quality end to end.

## 1. Answer quality

### What was wrong

At the start of the round the default (light) pipeline answered 0.33 of the answerable
regdocs-dev-v2 questions correctly and refused 0.51 of them. The causes, from the failures of
the development sets:

* **Word matching only.** The hashing embedder and BM25 find a passage only through the
  question's own words; a question worded differently from the guidance ("maker" for
  "manufacturer") did not reach the evidence (recall@5 0.65).
* **A lexical relevance gate.** The extractive generator refused whenever a content word of the
  question was in no passage, which is what most false refusals were.
* **Sentence choice by word overlap.** When the evidence was retrieved, the sentence with most
  shared words was picked, often a neighbour of the answer.
* **Passages cut at fixed sizes** split lists from their headings and sentences across chunks.
* **pypdf's reading order** mixed columns and footnotes into sentences.

### What was built

A second mode, **full quality**, that runs three small local models on the CPU with ONNX
Runtime and is used automatically once they are downloaded (`GROUNDEDAI_QUALITY=auto`;
[MODELS.md](MODELS.md)):

| Stage | Light | Full |
|---|---|---|
| PDF text | pypdf | PDFium (reading order, type sizes for footnote markers) |
| Passages | fixed size at line ends | end at sentences; a passage that cuts a list is completed |
| Search | BM25 + hashing vectors | BM25 + bge-small-en-v1.5 vectors, 50 candidates reranked by a cross-encoder (with the document title); each part of a multi-part question searched apart; document numbers in the question left out of the search; copies of one passage in two editions take one place |
| Answer | sentences with most shared words; lexical relevance gate (v3) | every sentence of the passages scored by the cross-encoder against the question; refusal when none scores 0.3 or a code asked about is in no passage (v5); each part of a multi-part question answered |
| Scanned pages | not read | OCR (RapidOCR, PP-OCRv5) |

Everything the light mode guaranteed is kept: answers are sentences copied from the documents,
every quote is checked against the stored text and its page, refusals say why.

### Development results (full quality)

`python scripts/eval_gate.py --gate evaluation/gates/full-development.json --sets all`, which
also records the limits of the new regression gate (81 limits, all met). Start = light mode at
the start of the round.

| Set | Correct | Precision | False refusals | Unanswerable refused | Recall@5 | Start: correct / false refusals / recall@5 |
|---|---|---|---|---|---|---|
| regdocs-dev-v2 (n = 43 + 10) | 0.79 | 0.81 | 0.02 | 10 of 10 | 0.90 | 0.33 / 0.51 / 0.65 |
| regdocs-dev-v3 (26 + 8) | 0.81 | 0.78 | 0.04 | 6 of 8 | 0.98 | not measured |
| regdocs-dev-v4, whole workspace (22 + 6) | 0.77 | 0.81 | 0.09 | 5 of 6 | 0.89 | 0.50 / 0.18 / 0.73 |
| mdr-dev-v1 (20 + 4) | 0.80 | 0.80 | 0.00 | 4 of 4 | 0.90 | 0.60 / 0.20 / 0.65 |
| nist-val-v1 (15 + 3) | 0.73 | 0.69 | 0.00 | 2 of 3 | 0.93 | 0.67 / 0.07 / – |
| dev-v1 | 0.88 | 0.94 | 0.06 | 6 of 6 | 1.00 | 0.65 / 0.29 / – |
| synthetic-v1 | 0.88 | 0.90 | 0.05 | 9 of 10 | 1.00 | 0.59 / 0.32 / – |
| versions-v1 | 1.00 | 1.00 | 0.00 | all | 1.00 | 0.83 / 0.12 / – |

On every set: quotes verbatim 1.0, quotes on the right page 1.0, no invalid citation labels, no
errors, no false conflict reports. The development gates of the mission (correct ≥ 0.60,
precision ≥ 0.75, false refusals ≤ 0.25, recall@5 ≥ 0.80 on regdocs-dev-v2) are met. nist-val
precision is 0.69.

The light mode is unchanged: `python scripts/eval_gate.py --sets all`, 61 of 61 limits met.

### Held-out test (regdocs-test-v2, one run)

`python scripts/eval_gate.py --gate evaluation/gates/release-v2.json --sets all`, on 2026-12-13
at commit `05dc5db`, with the settings frozen in `b4069a4` (extractive generator, quality=full),
after the development gate had passed on the same code. Reports, unchanged:
`evaluation/reports/evidence-quality-2026-12/`. Documents: MDCG 2019-9 (2019 and Rev.1 2022) and
the MHRA guidance on stand-alone software (UK), none used in development. 60 questions written
without access to GroundedAI (`evaluation/PREREGISTRATION_V2.md`). The laptop was on battery,
which affects only the timings.

| # | Requirement | Threshold | Result (95% interval) | |
|---|---|---|---|---|
| T1 | Answers citing a passage that was not supplied | 0 | 0 | met |
| T2 | Quotes verbatim | 1.0 | 1.0 (129 quotes) | met |
| T3 | Quotes on the right page | ≥ 0.98 | 1.0 (129) | met |
| T4 | Unanswerable questions refused | ≥ 0.80 | 0.80, 8 of 10 (0.49 to 0.94) | met |
| T5 | Answerable questions correct | ≥ 0.60 | 0.605, 26 of 43 (0.47 to 0.74) | met |
| T6 | Shown answers correct (precision) | ≥ 0.75 | **0.605, 26 of 43 (0.46 to 0.74)** | **not met** |
| T7 | False refusals | ≤ 0.25 | 0.047, 2 of 43 (0.01 to 0.16) | met |
| T8 | Evidence among the top 5 passages | ≥ 0.80 | 0.82 (0.72 to 0.91), n = 50 | met |
| T9 | Errors and invalid outputs | 0 | 0 | met |
| T10 | Changes the revision lists itself, found on the right page | 2 of 2 | 4 of 4 | met |
| T11 | Reported changes that are not layout noise | ≥ 0.75 | **0.73, 27 of 37 (0.57 to 0.85)** | **not met** |

Reported without threshold: recall@1 0.59; MRR@10 0.75; citation precision 0.63 and recall 0.73.
Answerable questions correct by tag: entity 10 of 12, qualifier 7 of 8, definition 3 of 3,
multi-passage 3 of 5, procedure 3 of 8, vocabulary (question worded unlike the document) 3 of
10, list 1 of 4. The 3 ambiguous questions were all answered; none was refused or asked back.
The test set has no conflicting-sources questions; the application reported 1 conflict where
none was expected. Median 2.5 s per question, p90 4.4 s (battery); 1.24 GB peak memory for the
evaluation process (364 passages, all three models).

**What the result means.** Correctness held up (0.60 on unseen documents of another regulator,
against 0.79 on development) and refusals stayed rare. But almost every answerable question is
now answered, so every miss is a wrong answer shown, not a refusal: 15 of 43. The development
sets overstated precision by about 0.2. The weak spots match the tags: questions worded unlike
the document, procedures and lists, where the extractive generator quotes a related sentence or
only part of a list. In the edition comparison, the 10 noise items are sentences reported as
added or removed although their text stands in the other edition too, typically because it is
cut into sentences differently.

**Handling.** No individual test question or answer was read, and nothing was changed because
of the result. One incident: on 2026-12-14 a documentation command of mine accidentally started
the release-gate command a second time. It wrote no report (the models folder was not set in
that shell, so it most likely stopped before answering), and its output was not seen. Only the
run above counts. A further claim of quality needs a new held-out set (section 8).

## 2. Documents and OCR

* **OCR** for pages without a text layer, in full quality; each page must reach a mean
  recognition confidence of 0.8. Pages that are not read are listed with the reason and named in
  refusals; OCR passages are marked in documents, answers and exports.
* **OCR pages were not cleaned** (found with `scripts/eval_scanned.py`): the running header was
  glued to the first sentence of each scanned page and quoted. Fixed in `e67b56f`; headers and
  page numbers are now found on all pages together.
* **Scanned copies** (`scripts/eval_scanned.py`: each page printed at 150 dpi, turned by 0.4°,
  grey, JPEG; same questions, same pipeline):

| | Original PDFs | Scanned copies |
|---|---|---|
| Answerable questions correct | 22 of 29 | 16 of 29 |
| Refused although answerable | 1 | 1 |
| Answered with a quote from a labelled evidence page | 24 of 28 | 17 of 28 |
| Unanswerable questions refused | 6 of 6 | 6 of 6 |

MDCG 2020-3 Rev.1 and MDCG 2019-16 Rev.1 (67 pages), development questions; report
`evaluation/reports/local/scanned-dev-v2-b.json`, after the clean-up fix (before it: 17 of 29).
OCR loses about a quarter of the correct answers, mostly through misread characters ("class
Ilb" for "IIb", quotation marks) and footnote numbers glued to words, which change what the
search and the answer scorer see. Refusals do not increase. Quotes are verbatim with the OCR
text, and their pages match the stored passages (checked by hand on one scanned document). The
scans here are clean; worn or photographed pages will be worse.

* PDFium text, sentences that cross a page kept together, numbered content lines kept, footnote
  markers told from figures by type size.

## 3. Edition comparison

New: the Compare page and `POST /api/v1/documents/compare`. Two editions are split into
sentences after running headers, page numbers, contents pages and footnote markers are left out,
and aligned word by word. Changed, added and removed sentences are listed with their page in
each edition; moved sentences are counted. Each change names what to check: changed figures,
units, signs, decimal points, limits, intervals, conditions, obligation words (shall, should,
may), negations, classes and references. Cover labels, footnote renumbering and abbreviations are
listed apart. Export as CSV or Markdown.

Root causes fixed on the way: only letters and digits were compared, so −20 °C to 20 °C, ≥ to ≤,
€100 to £100 and 1.5 ml to 15 ml were hidden (`ac02e50`); footnote numbers counted as changed
figures (`f7164d0`); a cover line that gained the document number led the list (`de91fd5`).

`python scripts/eval_editions.py`, development pair MDCG 2019-11 (2019 and Rev.1 2025): all 35
changes the revision lists in its own history found on the right page (T10 measure), all 62
listed changes found; 106 of 107 reported changes are not layout noise; 1.6 s.

Held-out pair MDCG 2019-9 (2019 and Rev.1): all 4 changes the revision lists found on the right
page (T10 met); 27 of 37 reported changes are not layout noise (T11 0.73, not met).

## 4. Security and reliability

See [SECURITY.md](SECURITY.md#evidence-quality-round-2026-12-08-to-2026-12-12-branch-upgradeevidence-quality-2026-12).
In short: cross-site writes and DNS rebinding refused; an upload race that gave server errors
fixed; ONNX Runtime's usage reporting to Microsoft switched off (measured in the container);
the production lock completed (it could not run full quality); orjson left out (unfixed
advisories); `scripts/attack_check.py` stops 32 of 32 attacks; pip-audit and npm audit clean.
Tenant isolation is checked on every document route by the attack script and the test suite.

## 5. The application

* Ask: questions to one document or the whole workspace; quoted answers shown as quotes with the
  page and an "Open this page" link; list items keep their heading or say to check it; refusals
  say why; the last 20 answers stay in the browser tab (optionally on the device) and reopen
  with their evidence; evidence record as Markdown or JSON.
* Documents: status, pages, passages, OCR pages and pages not searched, "Show text", "Read
  again"; usable at phone width.
* Compare: as above.
* Checked in a browser on 2026-12-11 with a full-quality server: upload of two MDCG editions,
  a question across both (class IIb, page 18), page opening, export, the answer list after a
  reload, the comparison and its exports, and phone width (375 px, no sideways scrolling).

## 6. Deployment and resources

| | Light | Full |
|---|---|---|
| Models | none | about 250 MB, downloaded once |
| Memory | 0.12 to 0.15 GB peak per evaluation run (development sets, battery) | about 0.7 GB working set (3 regulatory PDFs, 359 passages, mains power) |
| Question, median | 40 to 60 ms (development sets, battery) | 2.6 s, p90 4.7 s (28 questions on 3 PDFs through the API, mains power) |
| Indexing | seconds | 15 s for a 29-page PDF in Docker; OCR several seconds per page |

Docker Compose was run end to end with PostgreSQL 16 + pgvector 0.8.7: light at start, `docker
compose exec api groundedai models download` (18 s), restart, full; upload, OCR, questions,
comparison, restart; 0.56 GB for the API container. The free cloud instance (512 MB, 0.1 CPU)
stays light; full quality there has not been tried and would not fit its memory.

## 7. Release criteria

| Criterion | Status |
|---|---|
| Development gates on regdocs-dev-v2 (correct ≥ 0.60, precision ≥ 0.75, false refusals ≤ 0.25, recall@5 ≥ 0.80; quotes and pages kept) | met: 0.79, 0.81, 0.02, 0.90; quotes 1.0 verbatim and 1.0 on the right page |
| Pre-registered held-out gate (T1 to T11) | **not met**: T6 precision 0.60 (threshold 0.75), T11 0.73 (0.75) |
| No Critical or High security finding open | met for what was tested (`scripts/attack_check.py` 32 of 32; dependency audits clean); no external review |
| Tests, lint, types, build | met (see TESTING.md, 2026-12-14) |
| Deployment of this branch | not done (by instruction) |

**The product is not release-ready by its own pre-registered criteria.** It is ready for
technical evaluation on public documents, locally or in Docker Compose.

## 8. Not done

* **A new held-out test.** regdocs-test-v2 has been used, and on 2026-12-14 it was also exposed
  publicly and retired ([HISTORY_REWRITE_2026-12.md](HISTORY_REWRITE_2026-12.md)); any change
  made from now on needs a new split. `evaluation/PREREGISTRATION_V3.md` fixes the procedure and thresholds for it. Its
  questions must be written by someone without access to GroundedAI's code and results; they
  were not written in this round.
* **Precision.** The next step, to be chosen on development data only, is to refuse or ask back
  when the best sentence answers only part of the question (lists, procedures), and to require
  the answer sentence to be about the question's subject. Both trade wrong answers for refusals.
* **Edition comparison noise:** a sentence cut differently in two editions is still reported as
  added and removed when one side is a fragment.
* **Conflicting-sources questions** exist in the development sets (versions-v1, regdocs-dev-v2)
  but not in the held-out set, so conflicts have no held-out measure.
* **OCR development cases** are the scanned copies above; there is no set of real scanned
  documents.
* No accessibility audit with a screen reader; the interface was checked for keyboard use,
  labels and phone width only.
* No customer, consultant or regulatory professional has used or assessed GroundedAI.

## 9. Follow-up on T6 and T11 (2026-12-14, development data only)

The consumed test set `regdocs-test-v2` was not run again and its questions were not opened. Its
reported results above stay the release evidence. Everything below is **development** data and
is not independent validation.

**T11 root causes** (found on the development pair MDCG 2019-11 and on MDCG 2020-3 2020 -> Rev.1,
an unlabelled pair added for this check; `scripts/eval_editions.py` and the 0.75 limit unchanged):

- the filter for text that was only cut into sentences differently applied to sentences of six
  words or more, so figure labels, headings and cover fragments were reported as added or
  removed although the same words stand at the same place of the other edition;
- a section number on its own line ("11.") was a sentence of its own, so a renumbered heading
  showed as a lone removed number. It now joins its heading; a change made only of a leading
  section number is listed apart as `numbering`, as footnote numbers are.

Short fragments with digits are always reported, so a changed figure cannot disappear.

| Pair | T11 before | T11 after | T10 |
|---|---|---|---|
| MDCG 2019-11 -> Rev.1 (labelled) | 106/107 | 108/108 | 35/35, unchanged |
| MDCG 2020-3 -> Rev.1 (unlabelled) | 95/101 = 0.94 | 94/98 = 0.96 | - |

The four left on the second pair are two figure labels with digits ("B1", "C4"), kept on
purpose, and two cover or title lines.

**T6 root causes** (found on the development sets; two iterations):

- a numbered item on its own line lost its number to the line before ("take into account: 1."),
  so the list introduction lost its colon and no items were carried into the answer;
- carried items stopped at the first item ending in a full stop; a statement was quoted without
  the "This includes for example:" list after it;
- collecting a list ran past its end (every item ends in ";") into the next paragraph and spent
  the size limit there before taking the earlier items; footnotes between items stopped it.

| Set (full quality) | Precision before | Precision after | False refusals | Unanswerable refused | Quotes verbatim / page |
|---|---|---|---|---|---|
| regdocs-dev-v5 challenge (new, 15 + 3 questions) | 0.60 | 0.73 | 0 -> 0 | 3/3 -> 3/3 | 1.0 / 1.0 |
| regdocs-dev-v2 | 0.81 | 0.81 | 0.02 | 10/10 | 1.0 / 1.0 |
| regdocs-dev-v3 | 0.78 | 0.78 | 0.04 | 6/8 | 1.0 / 1.0 |
| regdocs-dev-v4 | 0.81 | 0.81 | 0.09 | 5/6 | 1.0 / 1.0 |

On the existing sets 13 answers changed and none lost a key fact; two partial answers gained one
(v014, v015). Recall@5 is unchanged everywhere. Full development gate 81/81, light gate 61/61.

**Not reached:** precision 0.75 on the challenge set (0.73, 11 of 15). Remaining causes:

- a list that continues on the next page after the footnotes is not completed when the next
  chunk is not appended to the passage (c001, v015);
- step-by-step procedures longer than the 700-character list limit are cut after two steps
  (c014);
- a question in everyday words ("moving production to another factory") is answered with a
  general sentence instead of the list item that answers it (c010), and safety is confused with
  security in a two-list passage (c004). These are ranking errors of the small cross-encoder.

Smallest next fix: append the following chunk in `complete_passages` when a passage ends inside a
list before its footnotes, and give numbered steps their own larger limit. The ranking errors
need a better sentence scorer, which is out of scope.

### Final T6 cycle (2026-12-14, development data only)

Causes fixed: lists continued on the next page after a chunk holding only the page's footnotes
were not completed; a passage ending inside a numbered step was not continued; lists and
procedures were cut at 700 characters (now `answer_list_max_chars`, default 1700 = chunk size
800 + the 900 characters a passage is completed by); a list was not collected backwards across
footnotes; items after "a) ...;" and a page's footnotes were not carried; "For security, a
similar approach can be taken:" was scored without the sentence it refers to.

| Set (full quality) | Precision before this cycle | After | False refusals | Unanswerable refused |
|---|---|---|---|---|
| regdocs-dev-v5 challenge | 0.73 | 0.87 (13/15) | 0 | 3/3 |
| regdocs-dev-v2 | 0.81 | 0.81 | 0.02 | 10/10 |
| regdocs-dev-v3 | 0.78 | 0.85 | 0.04 | 6/8 |
| regdocs-dev-v4 | 0.81 | 0.81 | 0.09 | 5/6 |

No development answer lost a key fact; v014 and v015 became correct, d040 gained one of two.
Quotes verbatim and on the right page 1.0, recall@5 unchanged, full development gate 81/81,
light gate 61/61, T11 on the development pairs unchanged (108/108; 0.96).

Ranking errors, investigated with the cross-encoder's scores:

- safety vs security (c004): the scorer gave the safety list 2.37 and the security list -8.02,
  because "For security, a similar approach can be taken:" has none of the question's words.
  Scored with the sentence it refers to, the security list leads for three security wordings
  (3.19 vs 2.37, 0.32 vs 0.22, -2.54 vs -5.10) and the safety list still leads for two safety
  wordings (8.49 vs 7.79, 8.41 vs 7.79). c004 now quotes the security list first but still
  misses items b) and c) in the full pipeline (1 of 3 facts).
- everyday wording (c010, "moving production to another factory"): the generic sentence about
  significant changes scores 1.91 and the right list item -6.69; with "relocating
  manufacturing to a new site" the right item leads (1.56 vs 0.54). This is the small model
  matching words, not meaning; no small change to the scoring logic fixes it without a larger
  model, which is out of scope.

The median answer time in this run was 3.9 s (2.8 s in the run before), on mains power; the
search step was slower as well (2.1 s against 1.5 s), so the cause is not isolated.

