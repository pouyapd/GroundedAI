# Models

GroundedAI runs in one of two qualities (`GROUNDEDAI_QUALITY`, default `auto`):

* **light**: no model. Words are matched (BM25 and a hashing embedder) and the extractive
  generator picks sentences. Little memory; this is what the free cloud instance runs.
* **full**: three small local models run in the server process with ONNX Runtime, on the CPU.
  `auto` switches to full as soon as they are in `GROUNDEDAI_MODELS_DIR` (default
  `<data_dir>/models`).

## Full quality: the local models

| Name in settings | Role | Download | Licence |
|---|---|---|---|
| `BAAI/bge-small-en-v1.5` | search by meaning (384-dimensional vectors) | 133 MB + tokenizer | MIT |
| `cross-encoder/ms-marco-MiniLM-L-6-v2` | reranking passages, and scoring which sentence answers the question | 91 MB + tokenizer | Apache-2.0 (trained on MS MARCO; check its data terms before commercial use) |
| `ocr-latin` | OCR of scanned pages (RapidOCR, PP-OCRv5 mobile detection and Latin recognition) | 13 MB | Apache-2.0 |
| `ocr-en` | OCR, English-only recognition (optional, `GROUNDEDAI_OCR_MODEL=ocr-en`) | 8 MB | Apache-2.0 |

```bash
pip install --no-deps -r backend/requirements/prod.txt   # includes ONNX Runtime and RapidOCR
groundedai models download        # all of the above, about 250 MB, once
groundedai models status          # what is there, and which quality is in use
groundedai reindex                # documents indexed before need vectors of the new model
```

Docker Compose: `docker compose exec api groundedai models download`, then
`docker compose restart api` (the models are kept in the `appdata` volume).

Every file is pinned to a repository revision and a SHA-256 hash
(`backend/groundedai/models/registry.py`); a changed file is refused, not loaded. Files come from
Hugging Face, the OCR models from ModelScope. After the download nothing is fetched again and no
document text leaves the machine; ONNX Runtime's usage reporting is switched off
([PRIVACY.md](PRIVACY.md)).

Measured on the development laptop (i7-1255U, no GPU, mains power, 2026-12-10): about 0.7 GB
of process memory with three regulatory PDFs indexed; a question takes 2.6 s (median, 28
questions, p90 4.7 s). The models are loaded when the server starts, so the first question is
not slower. OCR takes several seconds per page. Answer quality of both modes:
[EVIDENCE_QUALITY_2026-12.md](EVIDENCE_QUALITY_2026-12.md).

## Optional: other embedding models and language models

These need the `ml` extra (PyTorch, about 1 GB) or Ollama. None is downloaded automatically: use
`scripts/download_models.py` (Hugging Face models) or `ollama pull` (Ollama models). Licences were
taken from the model cards.

| Model | Role | Size on disk | Licence | Notes |
|---|---|---|---|---|
| `BAAI/bge-small-en-v1.5` | Dense embeddings (384 dims) | ~130 MB | MIT | Uses the query instruction `Represent this sentence for searching relevant passages: ` (set `GROUNDEDAI_EMBEDDING_QUERY_PREFIX`) |
| `sentence-transformers/all-MiniLM-L6-v2` | Dense embeddings (384 dims) | ~90 MB (175 MB cache incl. extra formats) | Apache-2.0 | No query prefix |
| `cross-encoder/ms-marco-MiniLM-L-6-v2` | Reranker | ~90 MB | Apache-2.0 | Trained on MS MARCO; check the MS MARCO data terms before commercial use |
| `Qwen/Qwen2.5-0.5B-Instruct` | Generation via transformers (`huggingface-local`) | ~1 GB | Apache-2.0 | Fast on CPU but weak at following the citation format (see evaluation) |
| `qwen2.5:1.5b` (Ollama, Q4_K_M, digest `65ec06548149`) | Generation via Ollama (default Ollama model in the settings) | 986 MB on disk; about 1.3 GB in memory with a 4096-token context | Apache-2.0 (Qwen2.5-1.5B-Instruct) | Measured on 2026-10-13 with Ollama 0.40.3: 10 s per answer (median) on an i7-1255U without a GPU; gets most facts right but rarely uses the `[S#]` citation format (see `docs/EVALUATION.md`) |

Other Ollama models work by setting `GROUNDEDAI_OLLAMA_MODEL`. Check each model's licence;
some Qwen2.5 sizes and other model families use more restrictive licences.

## Activating models

```bash
# Python ML extra (sentence-transformers, transformers, langchain-huggingface)
pip install --no-deps --extra-index-url https://download.pytorch.org/whl/cpu -r backend/requirements/ml.txt
pip install --no-deps -e backend

# download, after a size/licence summary and confirmation
python scripts/download_models.py --preset recommended    # bge-small + reranker (~220 MB)
python scripts/download_models.py --generation Qwen/Qwen2.5-0.5B-Instruct
```

```bash
# .env for real embeddings + reranker + Ollama
GROUNDEDAI_EMBEDDING_PROVIDER=sentence-transformers
GROUNDEDAI_EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
GROUNDEDAI_EMBEDDING_DIM=384
GROUNDEDAI_EMBEDDING_QUERY_PREFIX="Represent this sentence for searching relevant passages: "
GROUNDEDAI_RERANKER=cross-encoder
GROUNDEDAI_GENERATION_PROVIDER=ollama
GROUNDEDAI_OLLAMA_MODEL=qwen2.5:1.5b
```

Ollama: install it from https://ollama.com, run `ollama serve`, then `ollama pull qwen2.5:1.5b`.
The UI and `/api/v1/system/status` show whether the configured model is reachable. If it is not,
questions fail with `503 model_unavailable`; GroundedAI never switches to another model by itself.

After changing the embedding model, re-ingest documents (Documents → Re-ingest, or
`POST /api/v1/documents/{id}/reingest`). Documents indexed with another model are excluded from
dense search until then, and responses carry a warning saying so.

## Verified in this repository

* Ollama 0.14.2 with `qwen2.5:1.5b` (2026-10-19): installed with the Windows installer (per
  user); `OLLAMA_MODELS` may point elsewhere (here `D:\ollama_models`). Median 18 s per answer on
  an i7-1255U without a GPU, mains power ([results](EVALUATION.md#2026-10-19-qwen2515b-through-ollama)).

* sentence-transformers embeddings (bge-small, MiniLM) and the cross-encoder reranker: used in
  the published retrieval benchmark.
* `huggingface-local` with Qwen2.5-0.5B-Instruct: used in the generation evaluation (see
  `docs/EVALUATION.md`).
* Ollama: the `ChatOllama` integration is tested against a fake Ollama HTTP server (request
  options, streaming, token counts, missing model, unreachable server). On 2026-10-13 it was also
  run against a real server (portable Ollama 0.40.3, `qwen2.5:1.5b`) through the API, the UI and
  the 56-question evaluation. That portable build and its model were deleted afterwards; the
  claim and disagreement checks added on 2026-10-14 were measured on the recorded outputs, not
  with a new model run.
* `scripts/download_models.py`: its listing, cache detection and confirmation prompt were run;
  the download step itself was not exercised because all models were already cached.
