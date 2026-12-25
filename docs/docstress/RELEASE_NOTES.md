# DocStress 0.1.0

First release. DocStress tests document question answering (RAG) systems with controlled edits
to their documents, and traces every wrong answer to the stage where it starts.

## What is in it

* **Engine** (`backend/docstress`, command `docstress`):
  * six edit families with known answers (value change, unit restatement, boundary shift, prose
    and table, superseded edition, question paraphrase);
  * deterministic PDF rendering;
  * checks of four stages (extraction, retrieval, answer, citation);
  * Wilson intervals, exact McNemar comparisons and a bootstrap over facts;
  * case files that replay byte for byte, and shrinking to a minimal case.
* **Suites:** six synthetic suites with 57 facts and 676 tests per target. They are fictional
  documents written for DocStress, and they contain no real or protected data
  ([SUITES.md](SUITES.md)).
* **Targets:**
  * a naive baseline;
  * GroundedAI (frozen, in-process);
  * two controls;
  * four planted bugs;
  * any outside system, over a four-endpoint HTTP protocol.
* **Interface:**
  * a local app (`docstress ui`) and a static browser demo running the same engine with Pyodide;
  * overview, suites, systems, runs, failure explorer with replay and shrink, analytics,
    reports with JSON, CSV and print export, and settings;
  * dark and light themes, and phone layouts.
* **Benchmark:** [BENCHMARK.md](BENCHMARK.md). CI checks that it reproduces exactly.

## Results in one paragraph

On the six suites, GroundedAI passed 58.1% of the tests and the naive baseline 55.6%. The
difference is not significant (exact McNemar p = 0.33). Its bootstrap interval over facts is
−8.8 to +12.8 points.

The two systems fail at different stages:

* the baseline at retrieval and answer;
* GroundedAI almost only at answer. With an outdated edition next to the current one, it
  states both figures in 40 of 57 tests.

The controls pass every test, and every planted bug is found at its own stage.

## Limits

* The suites are synthetic, clean, single-column English PDFs written by one author.
* Neither tested system uses a language model.
* Every question asks for one figure.
* The results describe these systems on these suites, not accuracy on real documents.
* More: [README.md](README.md#limits).

## Security

* The local app listens on 127.0.0.1. It refuses requests from other web sites and requests
  addressed to other host names.
* Replaying an HTTP case needs the URL confirmed.
* The browser demo loads only its own files and the Pyodide runtime from jsDelivr.
* Details: [SECURITY.md](../SECURITY.md#docstress-review-of-2026-12-25-branch-docstressfoundation).

## Checked for this release

* Backend tests; ruff and mypy.
* Interface tests, type checks and lint.
* `npm audit` and `pip-audit`, including the browser lock.
* End-to-end browser checks of the local app and the browser demo, including a run without the
  CDN.
* A clean install on Python 3.13.
* A local build of the whole Pages site, with both demos checked.

## Compatibility

* Python 3.12 or 3.13.
* The browser demo needs WebAssembly and module workers. It is tested in Chromium only (desktop
  and a 390 px phone viewport); other current browsers were not tested.
* GroundedAI's demo and API URLs are unchanged.
