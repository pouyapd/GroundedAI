"""Embedding and cross-encoder inference with ONNX Runtime and Hugging Face ``tokenizers``.

The same models sentence-transformers runs with PyTorch, without PyTorch: the runtime is about
a tenth of the size and memory, which makes semantic search and answer scoring practical in a
small container. Outputs match sentence-transformers (CLS pooling and L2 normalisation for the
BGE embedding model; the raw logit for cross-encoders); ``tests/ml`` checks the match.
"""

from __future__ import annotations

import hashlib
import threading
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import numpy as np
from langchain_core.embeddings import Embeddings

from groundedai.core.errors import ProviderUnavailable
from groundedai.models.registry import ModelSpec, file_path, missing_files

# Small batches of texts of similar length: less padding and less memory, and a question waits
# for one batch at most.
BATCH_SIZE = 8
# Indexing lets questions go first, but not for longer than this before each batch.
MAX_YIELD_SECONDS = 5.0


class _Questions:
    """Counts the questions being answered, so that indexing can let them use the processor."""

    def __init__(self) -> None:
        self._condition = threading.Condition()
        self._active = 0

    @contextmanager
    def answering(self) -> Iterator[None]:
        with self._condition:
            self._active += 1
        try:
            yield
        finally:
            with self._condition:
                self._active -= 1
                self._condition.notify_all()

    def let_pass(self, seconds: float = MAX_YIELD_SECONDS) -> None:
        with self._condition:
            self._condition.wait_for(lambda: not self._active, timeout=seconds)


questions = _Questions()


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


class _OnnxModel:
    """A tokenizer and an inference session, loaded on first use and checked against the pins."""

    def __init__(self, spec: ModelSpec, models_dir: Path, threads: int = 0):
        self.spec = spec
        self.models_dir = models_dir
        self.threads = threads
        self._session: Any = None
        self._tokenizer: Any = None
        self._inputs: set[str] = set()
        self._lock = threading.Lock()

    def _load(self) -> tuple[Any, Any]:
        with self._lock:
            if self._session is None:
                try:
                    import onnxruntime
                    from tokenizers import Tokenizer
                except ImportError as exc:
                    raise ProviderUnavailable(
                        "Semantic search and answer scoring need the 'models' extra: "
                        "pip install -e 'backend[models]'"
                    ) from exc
                if missing_files(self.models_dir, self.spec):
                    raise ProviderUnavailable(
                        f"Model '{self.spec.name}' is not downloaded. Run: groundedai models "
                        "download (it fetches the pinned files once; nothing is downloaded "
                        "while documents are processed)."
                    )
                for file in self.spec.files:
                    path = file_path(self.models_dir, self.spec, file)
                    if sha256_of(path) != file.sha256:
                        raise ProviderUnavailable(
                            f"The file {path} does not match the pinned SHA-256 of model "
                            f"'{self.spec.name}'. Delete it and run: groundedai models download"
                        )
                tokenizer = Tokenizer.from_file(
                    str(file_path(self.models_dir, self.spec, self.spec.tokenizer))
                )
                tokenizer.enable_truncation(max_length=self.spec.max_length)
                tokenizer.enable_padding()
                options = onnxruntime.SessionOptions()
                if self.threads:
                    options.intra_op_num_threads = self.threads
                session = onnxruntime.InferenceSession(
                    str(file_path(self.models_dir, self.spec, self.spec.model)),
                    sess_options=options,
                    providers=["CPUExecutionProvider"],
                )
                self._inputs = {item.name for item in session.get_inputs()}
                self._tokenizer, self._session = tokenizer, session
            return self._tokenizer, self._session

    def _run(self, encodings: list[Any]) -> np.ndarray:
        _, session = self._load()
        feed = {
            "input_ids": np.asarray([e.ids for e in encodings], dtype=np.int64),
            "attention_mask": np.asarray([e.attention_mask for e in encodings], dtype=np.int64),
        }
        if "token_type_ids" in self._inputs:
            feed["token_type_ids"] = np.asarray([e.type_ids for e in encodings], dtype=np.int64)
        return np.asarray(session.run(None, feed)[0])


class OnnxEmbeddings(_OnnxModel, Embeddings):
    """Sentence embeddings: the [CLS] vector, L2-normalised (as BGE models are trained)."""

    def __init__(self, spec: ModelSpec, models_dir: Path, query_prefix: str = "", threads: int = 0):
        super().__init__(spec, models_dir, threads)
        self.query_prefix = query_prefix

    def _embed(self, texts: Sequence[str], *, yielding: bool = False) -> list[list[float]]:
        tokenizer, _ = self._load()
        vectors: list[list[float]] = [[] for _ in texts]
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))
        for start in range(0, len(order), BATCH_SIZE):
            if yielding:
                questions.let_pass()
            batch = order[start : start + BATCH_SIZE]
            hidden = self._run(tokenizer.encode_batch([texts[i] for i in batch]))
            cls = hidden[:, 0, :]
            norms = np.linalg.norm(cls, axis=1, keepdims=True)
            unit = (cls / np.maximum(norms, 1e-12)).astype(np.float32)
            for i, vector in zip(batch, unit, strict=True):
                vectors[i] = vector.tolist()
        return vectors

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return self._embed(texts, yielding=True)

    def embed_query(self, text: str) -> list[float]:
        return self._embed([f"{self.query_prefix}{text}"])[0]


class OnnxCrossEncoder(_OnnxModel):
    """Relevance of (query, passage) pairs: one logit per pair, higher is more relevant."""

    def __init__(self, spec: ModelSpec, models_dir: Path, threads: int = 0):
        super().__init__(spec, models_dir, threads)
        self.name = f"cross-encoder:{spec.name}"

    def score(self, query: str, passages: Sequence[str]) -> list[float]:
        if not passages:
            return []
        tokenizer, _ = self._load()
        scores = [0.0] * len(passages)
        order = sorted(range(len(passages)), key=lambda i: len(passages[i]))
        for start in range(0, len(order), BATCH_SIZE):
            batch = order[start : start + BATCH_SIZE]
            logits = self._run(tokenizer.encode_batch([(query, passages[i]) for i in batch]))
            for i, value in zip(batch, logits.reshape(len(batch), -1)[:, 0], strict=True):
                scores[i] = float(value)
        return scores
