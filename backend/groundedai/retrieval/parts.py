"""The questions one question asks, and passages that two editions share.

"When does X happen, and who reports it?" asks two things, usually answered in two places: each
part is searched for by itself, so that the part with the stronger matches does not fill the
whole list of passages. Two editions of a document repeat most of their text; a passage found in
both is one finding, so its copy does not take the place of another passage.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from itertools import zip_longest

from groundedai.comparison.editions import signals
from groundedai.core.text import tokenize
from groundedai.retrieval.types import RetrievedChunk

# Two passages with this share of words in common, and no change that matters, say the same.
COPY_SIMILARITY = 0.85
# Copies that may be listed in addition to the passages asked for.
MAX_COPIES = 4
MAX_PARTS = 4

_WH = r"(?:what|which|who|whom|whose|when|where|why|how|is|are|can|could|does|do|must|may|should)"
# ", and what is ...", " and who must ..." start a second question.
_PART_SPLIT_RE = re.compile(rf",?\s+and\s+(?={_WH}\b)", re.IGNORECASE)
# The context a question starts with ("Under MDCG 2019-16, ", "In the GDPR discussion of X, ").
CONTEXT_RE = re.compile(r"^((?:under|in|according to|per|for)\b[^,?]{3,120},)\s*", re.IGNORECASE)
# Words that refer back to an earlier part of the question.
REFERS_BACK_RE = re.compile(r"\b(?:it|its|they|their|them|this|these|those|there)\b", re.IGNORECASE)

# "loan periods for books and for DVDs", "the meal allowance ... and the receipt threshold ..."
_PARALLEL_RE = re.compile(
    r"^(?P<head>(?:what|which|how|when|where|who)\b.*?)\b(?P<word>for|in|on|at|the|by|from|to)"
    r"\s+(?P<first>[^,?]+?)\s+and\s+(?P=word)\s+(?P<second>[^?]+)\??$",
    re.IGNORECASE,
)


def _parallel_parts(part: str) -> list[str]:
    """The two questions of a question that asks the same thing about two things."""
    match = _PARALLEL_RE.match(part)
    if (
        match is None
        or len(match["head"].split()) < 2
        or re.search(r"\b(?:between|both)\b", part, re.IGNORECASE)
    ):
        return [part]
    head, word = match["head"], match["word"]
    return [f"{head}{word} {match['first']}?", f"{head}{word} {match['second'].strip()}?"]


def question_parts(question: str) -> list[str]:
    """The questions a question asks: one, or several joined by "and" or written in turn."""
    question = " ".join(question.split())
    context_match = CONTEXT_RE.match(question)
    context = context_match.group(1) if context_match else ""
    pieces: list[str] = []
    for chunk in re.split(r"(?<=\?)\s+", question):
        pieces.extend(part for part in _PART_SPLIT_RE.split(chunk) if part.strip())
    if len(pieces) <= 1:
        return _parallel_parts(question)
    parts = [pieces[0].rstrip(" ?,") + "?"]
    for piece in pieces[1:]:
        piece = piece.strip().rstrip(" ?,") + "?"
        if context and not piece.lower().startswith(context.lower()):
            piece = f"{context} {piece[0].lower()}{piece[1:]}"
        parts.append(piece)
    return parts


def searches(question: str) -> list[str]:
    """What to search for: each part of the question, or the whole when a part refers back."""
    parts = question_parts(question)
    if len(parts) < 2:
        return [question]
    found = [parts[0]]
    for part in parts[1:]:
        found.append(question if REFERS_BACK_RE.search(part) else part)
    return list(dict.fromkeys(found))[:MAX_PARTS]


def merge_rankings(rankings: Sequence[Sequence[RetrievedChunk]]) -> list[RetrievedChunk]:
    """The best passage of each ranking, then the second best of each, and so on."""
    merged: dict[str, RetrievedChunk] = {}
    for row in zip_longest(*rankings):
        for chunk in row:
            if chunk is not None:
                merged.setdefault(chunk.chunk_id, chunk)
    return list(merged.values())


def same_statement(a: str, b: str) -> bool:
    """Nearly the same words, and no change in what matters: figures, classes, references,
    "shall" or "not"."""
    first, second = set(tokenize(a)), set(tokenize(b))
    if not first or len(first & second) < COPY_SIMILARITY * len(first | second):
        return False
    return not signals(a, b)


def is_copy(a: RetrievedChunk, b: RetrievedChunk) -> bool:
    """Two documents' versions of one passage. A changed figure makes it another passage."""
    return a.document_id != b.document_id and same_statement(a.text, b.text)


def distinct(chunks: Sequence[RetrievedChunk], top_k: int) -> list[RetrievedChunk]:
    """The first ``top_k`` passages that say something different, and the copies among them."""
    kept: list[RetrievedChunk] = []
    copies = 0
    for chunk in chunks:
        if len(kept) - copies >= top_k:
            break
        if any(is_copy(chunk, other) for other in kept):
            if copies >= MAX_COPIES:
                continue
            copies += 1
        kept.append(chunk)
    return kept
