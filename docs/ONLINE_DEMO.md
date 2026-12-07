# Online demo

**Live:** https://pouyapd.github.io/GroundedAI/

The online demo is the real application, not a recording. GitHub Pages serves static files
only, and there is no server behind it: GroundedAI's Python package runs in the visitor's
browser.

## How it works

```mermaid
flowchart LR
  UI["React UI (same as the app)"] -- "HTTP requests as messages" --> W["Web Worker: Pyodide (CPython in WebAssembly)"]
  W --> APP["GroundedAI FastAPI app, unchanged: upload checks · pypdf · chunking · SQLite FTS5 + vectors · hybrid retrieval · prompt · claim, citation and disagreement checks"]
  UI -- "optional: prompt messages" --> L["WebLLM worker: Qwen2.5-1.5B-Instruct on WebGPU"]
  L -- "reply" --> UI
  UI -- "optional: statement and passage sentences" --> N["NLI worker: DeBERTa-v3-xsmall int8, ONNX Runtime Web (WebAssembly)"]
  N -- "entailment probabilities" --> UI
```

- **Backend in the browser.** The UI's normal API client (`LiveApi`) sends its requests to a Web
  Worker instead of a server ([`frontend/src/browser/`](../frontend/src/browser)). The worker
  starts Pyodide, installs the GroundedAI wheel and its pinned dependencies, and runs the
  FastAPI application through ASGI ([`groundedai/browser.py`](../backend/groundedai/browser.py)).
  WebAssembly Python has no threads, so thread-pool work runs inline
  ([`groundedai/webassembly.py`](../backend/groundedai/webassembly.py)); nothing else in the
  application changes.
- **Two generators.**
  - *Extractive* (default): the deterministic generator that copies sentences from the
    passages. It is not a language model.
  - *Qwen2.5-1.5B-Instruct on your GPU*: an optional real language model run with WebLLM on
    WebGPU. The application builds the prompt and records the exact messages; the page model
    answers; the application then checks that reply with the same claim check as any other
    model's. If the documents change between the two steps, the answer is refused.
- **Optional meaning check.** An entailment (NLI) model, cross-encoder/nli-deberta-v3-xsmall
  as int8 ONNX, runs in its own worker on WebAssembly (one thread; WebGPU is not used for it).
  When switched on, it compares each statement of an answer, from either generator, with the six
  closest sentence windows of the retrieved passages, and shows *entailed*, *contradicted* or
  *not entailed* next to the lexical check, never merged with it. It is off by default: the
  first use downloads about 111 MB (model files from Hugging Face, kept in the browser's Cache
  Storage, and the ONNX Runtime file from this site), and while it is on the tab uses about
  0.6 GB more memory; switching it off frees it. It is a model's judgement, not proof.
  Measurements: [RELIABILITY_V3.md](RELIABILITY_V3.md#c-meaning-check-nli-in-the-browser).
- **Data.** Two synthetic sample PDFs from [`examples/`](../examples) are indexed at start-up.
  Visitors can upload their own files; nothing is sent to a server. By default everything is
  kept in memory and gone after a reload or *Reset demo*. With *Keep my documents in this
  browser after a reload* (off by default) the demo's data directory is also saved in this
  browser's IndexedDB after every change and restored on the next visit; switching it off or
  *Reset demo* deletes the stored copy ([PRIVACY.md](PRIVACY.md#the-browser-demo)).
- **Supply chain.** Pyodide comes from its pinned release on jsDelivr. The other wheels are
  served from the site itself, with versions and SHA-256 hashes pinned in
  [`frontend/browser-runtime.lock.json`](../frontend/browser-runtime.lock.json); nothing is
  resolved from PyPI at run time. The model weights come from Hugging Face
  (`mlc-ai/Qwen2.5-1.5B-Instruct-q4f16_1-MLC`), only when a visitor chooses the model.

## What differs from the full application

| | Online demo | Full application |
|---|---|---|
| Generator | extractive (default) or Qwen2.5-1.5B, 4-bit MLC build, in the browser | extractive, Ollama (any model) or transformers |
| Embeddings | hashing embedder (word overlap, no model) | hashing or sentence-transformers (bge-small) |
| Storage | SQLite in the tab's memory; optionally kept in the browser's IndexedDB | SQLite or PostgreSQL + pgvector, persistent |
| Generation timeout | none (no threads in WebAssembly) | configurable |
| Evaluation runs | not available; the Evaluation tab shows the recorded reports | `groundedai eval …` and the API |
| First load | about 15–40 s (Python runtime, ~30 MB, cached afterwards) | instant |
| Model download | about 880 MB once, then cached by the browser | `ollama pull` |
| Meaning check (NLI) | optional, in the browser, about 111 MB once | `experiments/verifier` (not part of the API) |

**Checked on the live site again (2026-11-13, after the research round):** 16 of 16 checks, and
19 of 19 with the in-page model; 22 questions on three real NIST PDFs, every quote shown found
verbatim on the page given, and a blocked model download handled (message, extractive generator
still working, retry). Details: [RESEARCH_EVALUATION.md](RESEARCH_EVALUATION.md#live-demo-after-deployment-2026-11-13).

**Checked on the live site (2026-10-20, Chrome with WebGPU on an Intel Iris Xe laptop):** the
model downloaded and loaded (about 27 minutes on a 0.2–0.4 MB/s connection, with one resumed
download; 30 s on later visits, from the browser cache), answered the ticket question in 8–25 s,
and its answer went through the claim check: the price was supported by the cited passage on
page 2, a citation the model invented (`S2`) was flagged as invalid, and an uncited statement
was matched to its passage ([screenshot](images/demo-llm-answer-card.png)). It refused the
paraphrased children's-fare question. `scripts/e2e_demo.py --llm` passed 19 of 19.

The evaluation results in the README were measured with qwen2.5:1.5b through **Ollama**
(Q4_K_M build). The demo's model is the same base model in a different 4-bit build and
runtime, so its answers can differ; no evaluation was run on it.

## Requirements

- Any current browser with WebAssembly for the extractive generator, desktop or phone.
- For the language model: WebGPU (current Chrome or Edge on desktop; some other browsers and
  most phones do not offer it), about 2 GB of free GPU memory, and the one-time download. The
  page checks for WebGPU and disables the option, with the reason, when it is missing.
- On a slow or unstable connection a weight file can fail to download. The page then resumes
  automatically (up to three attempts; files already stored in the browser cache are kept), and
  if it still fails it says so and the extractive generator keeps working; choosing the model
  again continues from the cache.

## Build and test locally

```bash
python scripts/build_browser_runtime.py build     # pinned wheels + GroundedAI wheel + samples
cd frontend && npm ci && npm run build:browser && cd ..
python scripts/e2e_demo.py                        # serves frontend/dist under /GroundedAI/
python scripts/e2e_demo.py --llm --channel chrome --profile .cache/demo-browser   # + model
python scripts/e2e_demo.py --url https://pouyapd.github.io/GroundedAI/            # deployed
```

`e2e_demo.py` needs `playwright` with Chromium (not a project dependency). On Windows,
Playwright's own Chromium lacks the Direct3D shader compiler that WebGPU needs, so the model
check uses the installed Chrome (`--channel chrome`).

The Pages workflow ([`.github/workflows/pages.yml`](../.github/workflows/pages.yml)) builds the
site, runs `e2e_demo.py` on it, deploys it, and runs `e2e_demo.py` against the deployed URL.
CI runners have no GPU, so the model check runs only locally.
