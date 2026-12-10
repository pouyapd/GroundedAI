# Privacy: where documents and questions go

This page describes what GroundedAI does with the documents and questions it is given, in each
way it can run. It describes the software, not a legal assessment. Whoever runs a copy decides
which documents may be uploaded to it.

## Summary

| Where it runs | Documents are processed | Documents are stored | Questions |
|---|---|---|---|
| Your own machine (`groundedai serve`, Docker Compose) | in the server process | `./data` (originals and SQLite) or your PostgreSQL | not stored; not logged unless `GROUNDEDAI_LOG_QUERY_TEXT=true` |
| The cloud API on Render's free tier | in the Render container (Frankfurt) | indexed text in the Neon PostgreSQL database (Frankfurt) until deleted; originals on the container disk until the next restart | as above |
| The browser demo on GitHub Pages | in the visitor's browser (WebAssembly) | in the tab's memory; in this browser's IndexedDB only if the visitor ticks *Keep my documents* | stay in the browser |

Nothing is sent to an outside service by default. The only outbound connections the server can
make are to an Ollama server whose address the operator sets (below), and to Hugging Face and
ModelScope when the operator runs `groundedai models download`.

**Usage reporting of the libraries is switched off.** The official ONNX Runtime package, which
runs the models for search by meaning, answer scoring and OCR, reports usage events to Microsoft
by default. GroundedAI sets `ORT_DISABLE_TELEMETRY=1` before it is loaded, whatever the
environment says, and does the same for huggingface_hub and for LangSmith tracing
(`backend/groundedai/__init__.py`). Measured in the Docker image on 2026-12-10: with the package's
default, loading a model opened a connection to a Microsoft address; through GroundedAI, none.

## The server (local, Docker or cloud)

**Stored.**

* The uploaded file, under `<data dir>/uploads/<document id>.<extension>`. The user's file name
  is kept as a display name only.
* In the database: the document's metadata (display name, title, size, SHA-256 hash, tenant,
  status, pages without a text layer), its extracted text in chunks, and one vector per chunk.
* `query_events`: one row per question with its outcome, timings, provider, model, counts and
  the question's length in characters. Never the question or the answer.
* Evaluation runs (operator key only) store their reports, which are about the evaluation
  datasets, not about uploaded documents.

**Logged.** JSON logs to standard output: request id, method, path, status, timings and the
tenant name. No API key, no question text (unless `GROUNDEDAI_LOG_QUERY_TEXT=true`), and no
document text. Log fields named like secrets are redacted.

**Deleted.** Deleting a document removes its database row, its chunks and vectors, and the stored
file. SQLite and PostgreSQL free the space but do not overwrite it at once; the old pages
disappear after `VACUUM` or when the space is reused. Backups and disk snapshots keep their own
copies; the application does not manage them. There is no automatic retention period: a document
stays until someone deletes it.

**Separated.** With member keys (`GROUNDEDAI_TENANT_API_KEYS`), each key sees only its own
tenant's documents, in every route and in both search back-ends. Everyone holding the same key
sees the same documents. The operator key reads server-wide counters (which contain no text).
See [SECURITY.md](SECURITY.md).

**Not encrypted by the application.** Files and the database are stored as they are. Use disk
encryption on the host, and TLS in front of the API.

### Models and outside servers

| Component | Default | Where the text goes |
|---|---|---|
| Answer generator | extractive (in the server process, no model) | nowhere |
| Answer generator: `huggingface-local` | a model loaded into the server process | nowhere (the model is downloaded only by an explicit script) |
| Answer generator: `ollama` | `http://localhost:11434` | each question and its retrieved passages go to the Ollama server at `GROUNDEDAI_OLLAMA_BASE_URL` |
| Embeddings | hashing (in the server process, no model) | nowhere |
| Embeddings, reranking, answer scoring: `onnx` (full quality) | models in the server process, downloaded once by `groundedai models download` | nowhere |
| OCR of scanned pages | RapidOCR models in the server process | nowhere |
| Embeddings: `sentence-transformers` | a local model in the server process | nowhere |
| Embeddings: `ollama` | `http://localhost:11434` | the text of every document and every question goes to the Ollama server |

If `GROUNDEDAI_OLLAMA_BASE_URL` is not a loopback address, the status shown on the
**Operations** page and by `GET /api/v1/system/status` says that questions, passages or
document text are sent to that server. GroundedAI never chooses such an address itself.

### Answers kept in the web interface

The interface keeps the last answers, with their quotes, in the browser tab, so that a reload
does not lose them; they are gone when the tab is closed. Only when the user ticks *Keep after
closing this tab* are they kept in this browser's local storage, until *Clear the list*. The server
does not get or store them.

### The cloud API

The public instance runs the repository's container on Render's free tier with a free Neon
PostgreSQL database, both in Frankfurt. Render and Neon process the data under their own terms.
The container's disk is reset at every restart, so original files do not survive one; the
indexed text stays in the database until the document is deleted. The instance uses the
extractive generator and the hashing embedder, so no text goes to a model service. Access needs
an API key. It is a demonstration service: do not upload confidential documents to it.

## The browser demo

* **Processing.** Upload checks, PDF extraction, retrieval and the answer checks run as Python
  compiled to WebAssembly in a Web Worker. Documents and questions are not sent to this project
  or to any server.
* **Storage, by default.** The tab's memory. A reload, closing the tab or *Reset demo* deletes
  everything.
* **Storage, if the visitor ticks *Keep my documents in this browser after a reload*.** The
  demo's database and uploaded files are also saved in this browser's IndexedDB (a database
  named `/data`), on that device only, unencrypted, after every change. The choice itself is
  remembered in `localStorage` (`groundedai.demo.keepDocuments`). Unticking the box, or *Reset
  demo*, deletes the stored copy. Clearing the site's data in the browser does the same. Anyone
  who can use that browser profile can read the stored documents.
* **Downloads the browser makes.** The pinned Pyodide release from jsDelivr on every first
  visit. Only if the visitor chooses them: the Qwen2.5 model from Hugging Face and its WebGPU
  library through the MLC project's URLs; the NLI model files from Hugging Face. These services
  see the visitor's IP address and browser, as for any download; they do not receive documents
  or questions. Downloaded models are kept in the browser's Cache Storage.

## Before confidential documents are used

A local installation on the user's own machine, with the default generator and embedder, keeps
everything on that machine. A shared deployment for confidential documents needs more than this
repository provides today:

* user accounts or single sign-on instead of shared keys, and per-document permissions;
* an audit log of who read or asked what;
* encryption at rest, and a backup and retention policy with deletion that reaches backups;
* a data-processing agreement with the hosting provider, and a decision on where the data may be
  processed;
* an external security review.

[RELEASE_READINESS.md](RELEASE_READINESS.md) lists these together with the other open items.
