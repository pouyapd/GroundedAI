# Contributing

Thank you for helping. Small, focused pull requests with tests are easiest to review.

## Set up

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\Activate.ps1
pip install --no-deps -r backend/requirements/dev.txt
pip install --no-deps -e backend
cd frontend && npm ci
```

## Before opening a pull request

```bash
cd backend && ruff check groundedai docstress tests && ruff format --check groundedai docstress tests && mypy && pytest
cd frontend && npm run lint && npm run typecheck && npm test && npm run build:docstress
python scripts/docstress_benchmark.py --check docs/docstress/benchmark.json
```

For changes to the interface, also run the end-to-end check in both modes (it needs
`pip install playwright && playwright install chromium`):

```bash
python scripts/build_browser_runtime.py build && python scripts/build_docstress_sample.py
cd frontend && npm run build:docstress-browser && cd ..
python scripts/e2e_docstress.py           # the in-browser demo
python scripts/e2e_docstress.py --local   # the local app (docstress ui)
```

* The default test suite must stay offline: no model downloads, no API keys, no network.
* Add a regression test for every bug fix.

## DocStress

* **Suites** are JSON files in `backend/docstress/suites/`, with fictional documents only. Loading
  a suite checks the rules in [docs/docstress/SUITES.md](docs/docstress/SUITES.md); the
  methodology tests cover every built-in suite automatically. A new suite must pass with the
  reference control (`docstress run --target reference`) and `docstress validate`.
* **The oracle, the edits and the statistics** decide every published number. A change to them
  must keep the reference control at 100% and the planted-bug validation without misses or false
  alarms. If it changes results, re-run `scripts/docstress_benchmark.py --out ...`, replace
  `docs/docstress/benchmark.json`, and update the numbers in `docs/docstress/BENCHMARK.md` and the
  README in the same pull request.
* **No real or private documents** in suites, tests, fixtures or screenshots.
* Do not change published benchmark reports by hand. Re-run the benchmark and add a new report
  file; describe the hardware and power source.
* Do not change files in `evaluation/datasets/groundedai-synthetic-v1/`. A dataset change needs
  a new dataset version (new directory), because reports refer to the dataset fingerprint.
* Never commit `.env` files, credentials, model weights, databases or uploaded documents.
* The held-out reliability test split (`evaluation/datasets/groundedai-reliability-v1/test/`
  and the other ignored folders listed in `.gitignore`) is private: it is not in the repository,
  and changes to the checks must not be tuned against it. Develop on the `dev` split.
* Changes to the claim or disagreement checks go into a new or opt-in version unless they fix a
  demonstrated bug; `claims-v1` and `disagreement-v1` reproduce the published reports.

## Labelling claims (human review)

`scripts/claim_review.py collect` exports real model answers from
`evaluation/datasets/groundedai-claims-review-v1` to a self-contained `review.html`. Label each
statement from the passages alone, without opening `checks.json`, download your labels file, and
add it to the review folder in a pull request. Two independent labellers per statement are
planned; see `evaluation/reviews/claims-review-v1/README.md`.

## Dependencies

Edit `backend/pyproject.toml`, then regenerate the locks (`backend/requirements/README.md`).
Every new dependency needs a clear purpose; add it to the table in `docs/ARCHITECTURE.md`.
