"""An independent baseline: the simplest RAG pipeline many tutorials build.

pypdf text per page -> the pages joined -> fixed-size character chunks without overlap -> BM25 ->
the sentence of the best chunk that shares the most words with the question -> the page on
which that chunk starts as the citation. It shares no code with GroundedAI.
"""

from __future__ import annotations

import io
import math
import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from pypdf import PdfReader

from docstress.render import RenderedDocument
from docstress.targets.base import Citation, Observation, Passage, Target

_STOP_WORDS = (
    "a an and are as at be by does do for from how in is it its of on or the this to what when "
    "which who with must should can may"
)
STOP = frozenset(_STOP_WORDS.split(" "))


def tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP]


@dataclass(frozen=True, slots=True)
class _Chunk:
    filename: str
    text: str
    pages: tuple[int, ...]


class NaiveTarget(Target):
    name = "naive"

    def __init__(self, chunk_size: int = 500, top_k: int = 3) -> None:
        self.chunk_size = chunk_size
        self.top_k = top_k
        self._chunks: list[_Chunk] = []
        self._pages: dict[str, list[str]] = {}
        self._tf: list[Counter[str]] = []
        self._df: Counter[str] = Counter()
        self._avg = 1.0

    def describe(self) -> dict[str, Any]:
        return {"name": self.name, "chunk_size": self.chunk_size, "top_k": self.top_k}

    def open(self, documents: Sequence[RenderedDocument]) -> None:
        for document in documents:
            reader = PdfReader(io.BytesIO(document.pdf))
            pages = [page.extract_text() or "" for page in reader.pages]
            self._pages[document.filename] = pages
            text, starts = "", []
            for page in pages:
                starts.append(len(text))
                text += page + "\n"
            for start in range(0, len(text), self.chunk_size):
                end = min(len(text), start + self.chunk_size)
                covered = tuple(
                    n + 1
                    for n, page_start in enumerate(starts)
                    if page_start < end and (n + 1 == len(starts) or starts[n + 1] > start)
                )
                self._chunks.append(_Chunk(document.filename, text[start:end], covered))
        self._tf = [Counter(tokens(chunk.text)) for chunk in self._chunks]
        for tf in self._tf:
            self._df.update(tf.keys())
        self._avg = sum(sum(tf.values()) for tf in self._tf) / max(1, len(self._tf))

    def _bm25(self, query: list[str], index: int, k1: float = 1.5, b: float = 0.75) -> float:
        tf = self._tf[index]
        length = sum(tf.values())
        n = len(self._tf)
        score = 0.0
        for term in query:
            if term not in tf:
                continue
            idf = math.log(1 + (n - self._df[term] + 0.5) / (self._df[term] + 0.5))
            score += idf * tf[term] * (k1 + 1) / (tf[term] + k1 * (1 - b + b * length / self._avg))
        return score

    def ask(self, question: str) -> Observation:
        query = tokens(question)
        ranked = sorted(range(len(self._chunks)), key=lambda i: (-self._bm25(query, i), i))[
            : self.top_k
        ]
        top = [self._chunks[i] for i in ranked if self._bm25(query, i) > 0]
        passages = tuple(Passage(c.filename, c.pages, c.text) for c in top)
        if not top:
            return Observation(None, True, passages, ())
        wanted = set(query)
        best, best_overlap = "", 0
        for sentence in re.split(r"(?<=[.!?])\s+", " ".join(top[0].text.split())):
            overlap = len(wanted & set(tokens(sentence)))
            if overlap > best_overlap:
                best, best_overlap = sentence, overlap
        if not best_overlap:
            return Observation(None, True, passages, ())
        return Observation(best, False, passages, (Citation(top[0].filename, top[0].pages[0]),))

    def extracted_pages(self) -> dict[str, list[str]]:
        return {name: list(pages) for name, pages in self._pages.items()}
