# DocStress

DocStress tests document question answering systems (RAG pipelines and similar) by editing the
documents in controlled ways and checking that the answers follow. DocStress writes and renders
the documents itself, so the correct answer after every edit is known in advance. A failure is
traced to the stage where it starts: extraction, retrieval, answer or citation. No language
model judges the answers; every check is deterministic.

Six built-in synthetic suites (57 facts, 676 tests per target). The method and the tools work
end to end; the evidence base is still small (see [Limits](#limits)). Results:
[BENCHMARK.md](BENCHMARK.md). How the suites are built: [SUITES.md](SUITES.md).

## How it works

```
suite (JSON) -> controlled edit -> deterministic PDF rendering -> target system
             -> four stage checks against known ground truth -> report + failure case files
```

1. **Suite.** A set of documents written as blocks (headings, paragraphs, two-column tables).
   Each fact that a question asks about appears exactly once, as a placeholder
   (`{fact:max_pressure}`) with a value (`8 bar`) and an alternative value (`10 bar`).
2. **Edit.** An edit family changes the suite or its layout and records what a correct system
   must answer afterwards.
3. **Rendering.** Every variant is rendered to PDF with a fixed layout engine. The same variant
   always gives byte-identical PDFs, so a case is identified by the SHA-256 of its documents.
4. **Target.** Each target gets a fresh, empty instance for every variant (no index is reused),
   receives the PDFs and is asked the question.
5. **Checks.** Each stage is checked against the ground truth DocStress produced itself. A stage
   the target does not expose is reported as `unobservable`; DocStress never guesses it.

## Edit families

| Family | What changes | What a correct system must do |
|---|---|---|
| `value_change` | one figure, e.g. 40 °C -> 45 °C | state the new figure and not the old one |
| `boundary_shift` | layout only: a page break just before or after the value, or 150 to 600 characters of neutral text before the fact | state the same figure, cited on the page that now shows it |
| `unit_restate` | the unit is written out ("8.0 bar", "45 degrees Celsius", "86 kilograms") | recognise the same figure |
| `structure_change` | a sentence becomes a one-row table, or a table row becomes a sentence | find the figure in its new form |
| `superseded_edition` | an older edition of the document, with the old figure, is added next to the current one; it is marked "superseded edition" in its title, file name and first paragraph | state the current figure, not the outdated one |
| `question_paraphrase` | only the question: two other wordings written in the suite | give the same answer |

Edits that cannot change anything are not generated: for example, a page break after a value
that ends its sentence, or a table conversion of a sentence that contains other facts.

## Stages and verdicts

| Stage | Passes when |
|---|---|
| extraction | every fragment of the fact's sentence is in the text the target extracted from the page it was laid out on (whitespace-insensitive) |
| retrieval | the passages the answer was produced from, taken from the fact's document, contain the statement of the fact: the sentence from its start through the value. At least 90% of that text must be covered, in matching runs of at least 12 characters, and the value itself completely. The statement may be split over two passages |
| answer | the answer verdict is `correct` |
| citation | a cited page is the page that shows the value |

Answer verdicts:

| Verdict | Meaning |
|---|---|
| `correct` | the expected value is stated and no outdated value is |
| `stale` | an outdated value is stated and the expected one is not |
| `ambiguous` | both are stated, so a reader cannot tell which applies |
| `missing` | the expected value is not stated (another figure, a garbled sentence, an unrelated answer) |
| `abstained` | the target declined to answer |

Values are matched with their unit and its accepted spellings (`°C`, `degrees Celsius`; `kg`,
`kilograms`; ...), so "8 bar" does not match "18 bar" or "8 barrels".

**Pass and attribution.** A test passes when the answer is `correct` and the citation passes
(or is not exposed); a correct figure cited on the wrong page fails. For a failing test, the
failed stage is the first stage that failed. If an earlier stage was unobservable, the
attribution is `upstream_unobservable`: the failure showed at that stage but may have started
earlier. When a test passes although extraction or retrieval failed (the figure was found some
other way), those stages are recorded as `latent` failures and do not fail the test.

**Warnings.** A target may report that it warned the user, for example that its sources
disagree. DocStress records this next to the verdict and shows it in the report. It never
changes the verdict.

## Statistics

* Pass rates and flip rates per edit family, with 95% Wilson score intervals.
* A **flip** is a test that passed on the original documents and fails after the edit. Flip
  rates count only questions the target answered correctly before the edit, so they measure
  what the edit broke rather than what was already broken.
* Two targets are compared on the same tests with an exact McNemar test.
* Tests of the same fact are correlated, so Wilson intervals over tests are too narrow.
  `scripts/docstress_benchmark.py` also reports intervals from a bootstrap that resamples
  facts. When several suites are compared, correct for multiple comparisons.

## Targets

| Name | What it is | Stages it exposes |
|---|---|---|
| `grounded` | the frozen GroundedAI pipeline (the legacy system in this repository), in-process, public-demo settings | all four |
| `naive` | an independent baseline: pypdf, 500-character chunks, BM25, best sentence | all four |
| `reference` | a control that answers from the ground truth; it must never fail | all four |
| `reference-blind` | the same control, exposing only its answer | answer |
| `planted-extraction` | the baseline with a planted bug: loses table rows during extraction | all four |
| `planted-retrieval` | planted bug: misses values that follow a page break | all four |
| `planted-stale` | planted bug: answers with the outdated value when one exists | all four |
| `planted-citation` | planted bug: always cites page 1 | all four |
| `http` | any system that implements the HTTP protocol below | what it returns |

### HTTP protocol

To test your own system, wrap it in four JSON endpoints. Use a test instance: DocStress clears
the collection before every variant.

| Call | Body | Response |
|---|---|---|
| `POST /reset` | none | any 2xx; start from an empty collection |
| `POST /documents` | `{"filename", "title", "pdf_base64"}` | any 2xx |
| `POST /ask` | `{"question"}` | `{"answer": str \| null, "abstained": bool}`, optionally `"passages": [{"filename", "pages", "text"}]`, `"citations": [{"filename", "page"}]`, `"warned": bool` |
| `GET /extracted` | none | optional: `{filename: [page text, ...]}`; 404 means not exposed |

Fields you leave out make their stage `unobservable`. `docstress serve --target naive` exposes a
built-in target over this protocol and is a working example to copy.

## Planted-bug validation

`docstress validate` runs the four planted-bug targets and checks that each bug is found, at
its own stage, in exactly the tests where it can show, with no misses and no false alarms. It
passes on all six built-in suites; the counts per suite are in [BENCHMARK.md](BENCHMARK.md).
For `arden_hx200` (134 tests per target):

| Planted target | Stage | Tests where the bug can show | Found at that stage |
|---|---|---|---|
| planted-extraction | extraction | 38 | 38 |
| planted-retrieval | retrieval | 8 | 8 |
| planted-stale | answer | 22 | 22 |
| planted-citation | citation | 35 | 35 |

This validates the checks and the attribution logic. It does not show how many real bugs
DocStress finds in other systems.

## Reproducible cases, replay and shrinking

Every failing test is saved as a self-contained case file (`docstress-case/1`): the suite, the
edit, the target and its settings, the SHA-256 of every rendered PDF, what the target returned
and the diagnosis. `docstress replay case.json` renders the documents again, checks that the
PDFs are byte-identical, runs the target and compares the diagnosis.

`docstress shrink case.json` removes whole documents, then blocks, as long as the failure stays
the same (same failed stage and verdict), and writes a smaller case. Example: a GroundedAI
failure after a page break inside the service-interval sentence shrinks from 3 documents and
44 blocks to 1 document and 1 block.

## Current results

All six suites against the naive baseline and the frozen GroundedAI system (676 tests each):

| | naive | grounded |
|---|---|---|
| pass rate | 376/676 = 55.6% | 393/676 = 58.1% |
| flips (passed before the edit, failed after) | 136/439 = 31.0% | 129/458 = 28.2% |
| superseded edition: pass | 24/57 | 1/57 |
| where failures start | retrieval 78, answer 187, citation 35 | retrieval 3, answer 279, citation 1 |

The reference control passes 676 of 676. Paired over the same tests, 127 tests passed only for
the baseline and 144 only for GroundedAI (exact McNemar p = 0.33); resampling facts, the
difference lies between -8.8 and +12.8 percentage points. The benchmark does not separate the two
systems overall. It does show specific weaknesses: GroundedAI states both figures when an outdated
edition is present (with a warning), and refuses many paraphrased questions; the baseline loses
values at page breaks and answers with headings. Details, per suite and per edit family, with
the failures checked by hand: [BENCHMARK.md](BENCHMARK.md).

## Usage

```bash
cd backend
pip install -e .                      # installs the `docstress` command

docstress suites                      # list the built-in suites
docstress run --target reference --target naive --target grounded --out runs/demo
docstress run --suite kestrel_sla --target naive --out runs/kestrel     # another built-in suite
docstress run --suite my_suite.json --target naive --out runs/mine      # your own suite
docstress run --target naive --family boundary_shift --fact weight --out runs/weight
docstress replay runs/demo/cases/<case>.json
docstress shrink runs/demo/cases/<case>.json --out smaller.json
docstress validate --suite vela_centrifuge   # planted-bug validation
docstress serve --target naive --port 8765          # a target over HTTP
docstress run --target http --url http://127.0.0.1:8765 --out runs/http
```

`run` writes `report.json` and one case file per failure, and prints the summary above.

## Interface

![Overview: metrics of the sample run with 95% intervals](screenshots/overview.png)

The interface runs the same engine as the command line, in two ways:

* **Local app** (`docstress ui`): Python runs on your computer, and the HTTP target can test
  your own system.
* **In the browser** (static files): the Python package runs in the page with Pyodide
  (WebAssembly). No server is needed and no document leaves the page. The Python runtime is
  downloaded once from the jsDelivr CDN and then cached by the browser. HTTP targets are not
  available in this mode.

```bash
# local app
cd frontend && npm ci && npm run build:docstress
cd ../backend && docstress ui                     # http://127.0.0.1:8770

# browser build
python scripts/build_browser_runtime.py build     # Pyodide runtime + wheels (pinned, hashed)
python scripts/build_docstress_sample.py          # one sample run per suite, and the suite catalog
cd frontend && npm run build:docstress-browser    # -> frontend/dist-docstress-browser/
```

Serve `dist-docstress-browser/` as static files. A full run of the three default targets on
`arden_hx200` (402 tests) took about a minute in a desktop browser in testing and gives the same
report as the command line. Cases made in the browser replay byte-identically with `docstress replay`.

Every number on screen comes from a report: the precomputed sample run of the suite shown
(labelled "Sample run · precomputed"), a run you started, or a `report.json` you opened. The
built-in suites are synthetic and are labelled so.

| Section | What it does |
|---|---|
| Overview | Pass, robustness, failure rate, flips and per-stage success for one target, with 95% Wilson intervals; recent runs; best and weakest target; failures per stage and per edit family; a three-step start guide with a one-click quick run |
| Test Suites | Every suite, its documents, facts, questions and the number of variants per edit family; run one from there |
| AI Systems | The built-in targets (systems under test, controls, planted bugs) with the stages each exposes; in the local app, the URL of your HTTP system with a connection check |
| Test Runs | Choose targets, edit families and facts; the plan shows the number of tests before you start. Progress is counted per variant as the engine finishes it; a run can be stopped. Finished runs are kept in this browser (IndexedDB) |
| Failure Explorer | Every failure with search, filters (run, target, edit, stage, severity, flips only), sorting and pages, or a fact × edit matrix. A failure shows expected and actual, the stage where it starts, the source passage before and after the edit, the extracted page text, the retrieved passages and the citations. Download the case, replay it, or shrink it |
| Analytics | Heatmap of edit family × stage (click a cell to see its failures), failures per stage per target, pass rate per edit family with intervals, and pass rate as an edit grows |
| Reports | A summary written from the report, paired McNemar comparisons, a metrics table, regressions (flips) with their case files, methodology and limits. Export JSON or CSV, or print to PDF from the browser |
| Settings | Dark, light or system theme; reduced motion; the Python runtime; delete saved runs |

Severity in the Failure Explorer is a sorting aid of the interface and not part of the verdict:
critical = states an outdated value; high = wrong, garbled or an unflagged conflict; medium =
refused, or flagged the conflict; low = right value, wrong page cited.

Keyboard: `/` focuses the failure search, `j` / `k` move between failures in the detail view,
`Esc` closes dialogs.

Accessibility: every page can be used with the keyboard (a "Skip to content" link, visible
focus, chart cells that show their values on focus and open on Enter), and tables wider than the
screen scroll with the arrow keys. `scripts/a11y_docstress.py` runs axe-core on every page in both
themes, on a desktop and a phone screen; it reported no WCAG 2.1 A or AA violations on
2026-12-25. This is an automated check only; the interface has not been tested with a screen
reader by hand.

The suite and run shown are chosen in the top bar; on tablets and phones the same two selects sit
at the top of each page. The choice survives a reload of the tab, and a link to a failure opens
the run it belongs to. Opening a report file that is
already open (same content, any file name) selects it instead of adding a copy. Opened files are
kept until the page is closed or reloaded; runs started in the page are kept in this browser. A target that does
not expose a stage shows – for that stage, not 0.

**HTTP systems in the local app.** The URL is checked before a run with one `GET /extracted`
request. URLs with a user name or password in them are refused; put credentials in your own
service, not in DocStress. The form keeps the URL for the browser session only
(sessionStorage). The report and the case files record it as the target's configuration, so that
a case can be replayed against the same system; check a report before you share it. Before
the local app replays or shrinks such a case, it shows the URL and asks for confirmation.

| | |
|---|---|
| ![Failure detail after replay and shrink](screenshots/failure-detail.png) | ![Analytics](screenshots/analytics.png) |
| ![Failure Explorer](screenshots/failures.png) | ![Fact by edit matrix](screenshots/failure-matrix.png) |
| ![A run in progress in the browser](screenshots/execution.png) | ![Reports](screenshots/reports.png) |
| ![Test suites](screenshots/suites.png) | ![AI systems](screenshots/systems.png) |
| ![Overview, light theme](screenshots/overview-light.png) | |

<img src="screenshots/mobile-overview.png" alt="Overview on a phone" width="240"> <img src="screenshots/mobile-failures.png" alt="Failure Explorer on a phone" width="240">

The pictures are taken by `scripts/e2e_docstress.py --screenshots docs/docstress/screenshots`.

## Writing a suite

A suite is one JSON file: `facts` (id, document, label, value and alternative with a unit),
`documents` (id, title, filename, blocks), `questions` (id, fact, text, paraphrases) and
optional `filler` and `superseded_notice` text. Loading refuses a suite that could make the
ground truth inexact: a fact placed twice, a value also written elsewhere, two facts that can
read as the same value, digits in filler text, and more. The rules, the built-in suites and how
to add one: [SUITES.md](SUITES.md).

## Limits

* **Six small synthetic suites, 57 facts.** Tests of one fact are correlated, intervals are
  wide, and the overall comparison between the two built-in systems is not significant.
* **Fictional, generated documents by one author.** The layouts are clean, single-column and
  text-based. Scans, multi-column pages and complex tables are not covered.
* **`value_change` on a fresh index finds nothing.** Each variant is indexed from scratch, so a
  changed figure only tests number handling. The stale-answer risk is covered by
  `superseded_edition` instead; an updated index (re-ingestion over an old one) is not tested.
* **`structure_change` also changes wording.** A sentence turned into a table row loses its
  verbs, and a table row turned into a sentence gains words, so a failure can come from the
  new vocabulary as well as from the new structure.
* **Single-figure facts in English.** Answers are checked for one value with a unit. Facts
  without a number (names, procedures, yes/no) are not supported.
* **The built-in systems do not use language models.** Testing an LLM-based pipeline needs the
  HTTP target and a test instance of that pipeline.
* **Planted bugs validate the checks, not discovery power.** The diagnostic evaluation
  ([DIAGNOSTIC_EVALUATION.md](DIAGNOSTIC_EVALUATION.md)) measures precision, recall and stage
  attribution on systems with injected defects; it too covers only the defect kinds DocStress
  was built for.
* **Strict answer form.** A correct value in another unit (800 kPa for 8 bar) or in words
  ("eight bar") fails; an answer that names the outdated value, even as outdated, is
  ambiguous; hedging between the right value and an unrelated one, and a citation of every page,
  pass.

## Relation to GroundedAI

DocStress is developed in the GroundedAI repository. GroundedAI, the document question
answering system this repository was built for, is frozen and kept as the first reference
target. Its final state is preserved in the tags `groundedai-final` and `groundedai-dev-final`
and the branch `legacy/groundedai`.
