"""Extractive answers chosen by meaning (relevance v5).

Relevance v1 to v4 choose answer sentences, and decide whether to refuse, by the words a
sentence shares with the question. Questions are worded differently from guidance documents
("maker" / "manufacturer", "relays and shows" / "transfers and displays"), so a lexical gate
refuses answerable questions, and word overlap prefers sentences that repeat the question over
sentences that answer it.

v5 scores every candidate sentence against the question with a cross-encoder (a model that
reads the question and the sentence together and estimates how well the sentence answers it):

* **What is asked.** A question with several parts ("who can contract the integrator, and what
  is the integrator's main responsibility?") is split into its parts; each part is answered by
  its own best sentence, so one part cannot crowd out the other.
* **Refusal.** A part is answered only when its best sentence scores at least
  ``min_answer_score``; when no part is, the answer is refused. In addition, as in v4, a
  specific identifier the question names (a code with digits such as "C1007" or an acronym in
  capitals such as "SBOM") must be in the passages: a model that reads meaning can still accept
  a passage about a neighbouring code.
* **Completeness.** As in v4, the items of a list a sentence introduces are quoted with it. A
  sentence that follows and qualifies it (an exception, a condition, "instead", "only when") is
  quoted too, and a list item is scored and quoted with the line that introduces the list
  ("Significant change: change of the design that alter:"), which says what the item is.
* **Statements first.** Headings, title lines and other fragments without sentence punctuation
  read as on-topic to the model but answer nothing; they are scored lower than sentences.

The answer is still made only of verbatim sentences from the passages, each cited.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from groundedai.core.text import split_sentences, tokenize
from groundedai.generation.prompts import ABSTAIN_MARKER
from groundedai.generation.relevance import question_relevance
from groundedai.generation.safety import looks_like_instruction

# (question, sentences) -> one raw score (a logit) per sentence.
SentenceScorer = Callable[[str, Sequence[str]], list[float]]

MIN_ANSWER_WORDS = 5
_ACRONYM_RE = re.compile(r"\b[A-Z][A-Z0-9]{1,9}s?\b")
_WH = r"(?:what|which|who|whom|whose|when|where|why|how|is|are|can|could|does|do|must|may|should)"
# ", and what is ...", " and who must ..." start a second question.
_PART_SPLIT_RE = re.compile(rf",?\s+and\s+(?={_WH}\b)", re.IGNORECASE)
# The context a question starts with ("Under MDCG 2019-16, ", "In the GDPR discussion of X, ").
_CONTEXT_RE = re.compile(r"^((?:under|in|according to|per|for)\b[^,?]{3,120},)\s*", re.IGNORECASE)
_CONDITION_RE = re.compile(
    r"^(?:however|but|unless|except|this does not apply|this applies only|only if|provided "
    r"that|otherwise|in that case|this is not the case|(?:this|that|these|such)\b[^.]{0,40}\b"
    r"(?:however|only|not)\b)",
    re.IGNORECASE,
)
# A following sentence that limits or replaces what was said is carried with it.
_QUALIFIER_RE = re.compile(
    r"\b(?:however|unless|except|exception|instead|only (?:if|when|where|in cases)|provided "
    r"that|does not apply|do not apply|shall not apply)\b",
    re.IGNORECASE,
)
_BULLET_START_RE = re.compile(r"^[•▪◦·\-*]\s|^\(?[a-z0-9]{1,3}\)\s")
_TERMINAL = (".", "!", "?", ";", ":", ")", '"', "”", "'", "’")
CARRY_CHARS = 500
CARRY_ITEMS = 6
QUALIFIER_MAX_CHARS = 400
LIST_LOOKBACK = 12
# Subtracted from the score of a fragment (no sentence punctuation at the end, or mostly the
# words of the document title), so a sentence that answers ranks first when there is one.
FRAGMENT_PENALTY = 0.3


@dataclass(frozen=True, slots=True)
class _Candidate:
    source: int
    index: int
    label: str
    text: str
    # The sentence that introduces the list this candidate is an item of, if any.
    intro: str = ""
    fragment: bool = False

    @property
    def scored_text(self) -> str:
        return f"{self.intro} {self.text}" if self.intro else self.text


def sigmoid(value: float) -> float:
    return 1.0 / (1.0 + math.exp(-value))


def question_parts(question: str) -> list[str]:
    """The questions a question asks: one, or several joined by "and" or written in turn."""
    question = " ".join(question.split())
    context_match = _CONTEXT_RE.match(question)
    context = context_match.group(1) if context_match else ""
    pieces: list[str] = []
    for chunk in re.split(r"(?<=\?)\s+", question):
        pieces.extend(part for part in _PART_SPLIT_RE.split(chunk) if part.strip())
    if len(pieces) <= 1:
        return [question]
    parts = [pieces[0].rstrip(" ?,") + "?"]
    for piece in pieces[1:]:
        piece = piece.strip().rstrip(" ?,") + "?"
        if context and not piece.lower().startswith(context.lower()):
            piece = f"{context} {piece[0].lower()}{piece[1:]}"
        parts.append(piece)
    return parts


def missing_identifiers(question: str, titles: Sequence[str], bodies: Sequence[str]) -> list[str]:
    """Specific names the question asks about that no passage mentions: words with digits
    ("C1007" is matched as in v4) and acronyms written in capitals. The clause that names the
    source ("Under MDCG 2019-16, ...") is not asked about: passages rarely repeat the number of
    their own document, and which documents are searched is decided by the scope."""
    question = _CONTEXT_RE.sub("", " ".join(question.split()), count=1)
    relevance = question_relevance(question, titles, bodies, version="v4")
    acronyms = {word.casefold() for word in _ACRONYM_RE.findall(question)}
    return [
        word
        for word in relevance.unmatched
        if any(char.isdigit() for char in word) or word in acronyms
    ]


def list_intro(sentences: Sequence[str], index: int) -> str:
    """The sentence ending in ":" that introduces the list ``sentences[index]`` belongs to, or
    "" when it is not a list item. Items are bullets or end in ";" or ","; the walk back stops
    at running text."""
    text = sentences[index].rstrip()
    previous = sentences[index - 1].rstrip() if index else ""
    is_item = (
        bool(_BULLET_START_RE.match(text)) or text.endswith((";", ",")) or (previous.endswith(":"))
    )
    if not is_item:
        return ""
    for back in range(index - 1, max(-1, index - 1 - LIST_LOOKBACK), -1):
        candidate = sentences[back].rstrip()
        if candidate.endswith(":"):
            return candidate
        if not (_BULLET_START_RE.match(candidate) or candidate.endswith((";", ","))):
            return ""
    return ""


def is_fragment(text: str, titles: Sequence[str]) -> bool:
    """A heading, title line or cut-off line rather than a statement."""
    stripped = text.rstrip()
    if not stripped.endswith(_TERMINAL):
        return True
    words = set(tokenize(stripped))
    return any(words and len(words & set(tokenize(title))) >= 0.7 * len(words) for title in titles)


def _carried(sentences: list[str], index: int) -> list[str]:
    following = [text for text in sentences[index + 1 :] if not looks_like_instruction(text)]
    if sentences[index].rstrip().endswith(":"):
        carried: list[str] = []
        size = 0
        for text in following[:CARRY_ITEMS]:
            if size + len(text) > CARRY_CHARS and carried:
                break
            carried.append(text)
            size += len(text)
            if not text.rstrip().endswith((";", ",", ":")) and len(carried) > 1:
                break
        return carried
    if following and (
        _CONDITION_RE.match(following[0].lstrip())
        or (
            len(following[0]) <= QUALIFIER_MAX_CHARS
            and _QUALIFIER_RE.search(following[0])
            and not _BULLET_START_RE.match(following[0])
        )
    ):
        return following[:1]
    return []


def compose_semantic(
    question: str,
    sources: Sequence[tuple[str, str]],
    titles: Sequence[str],
    scorer: SentenceScorer,
    *,
    min_answer_score: float,
    max_sentences: int = 3,
    close_margin: float = 0.15,
) -> str:
    if not question.strip() or not sources:
        return f"{ABSTAIN_MARKER}: No relevant sources were provided for this question."
    missing = missing_identifiers(question, titles, [body for _, body in sources])
    if missing:
        named = ", ".join(f'"{word}"' for word in missing)
        return (
            f"{ABSTAIN_MARKER}: The sources do not mention {named}, which the question asks about."
        )

    split = [split_sentences(body) for _, body in sources]
    candidates = [
        _Candidate(
            source_index,
            sentence_index,
            label,
            sentence,
            list_intro(split[source_index], sentence_index),
            is_fragment(sentence, titles),
        )
        for source_index, (label, _) in enumerate(sources)
        for sentence_index, sentence in enumerate(split[source_index])
        if not looks_like_instruction(sentence)
        and not sentence.rstrip().endswith("?")
        and len(tokenize(sentence)) >= MIN_ANSWER_WORDS
    ]
    if not candidates:
        return f"{ABSTAIN_MARKER}: The sources do not appear to answer this question."

    texts = [candidate.scored_text for candidate in candidates]
    chosen: list[_Candidate] = []
    for part in question_parts(question):
        scores = [
            sigmoid(value) - (FRAGMENT_PENALTY if candidate.fragment else 0.0)
            for value, candidate in zip(scorer(part, texts), candidates, strict=True)
        ]
        ranked = sorted(range(len(candidates)), key=lambda i: (-scores[i], i))
        best = scores[ranked[0]]
        if best < min_answer_score:
            continue
        picked = [candidates[ranked[0]]]
        for i in ranked[1:]:
            if len(picked) >= 2 or scores[i] < max(min_answer_score, best - close_margin):
                break
            if candidates[i] not in chosen and candidates[i] not in picked:
                picked.append(candidates[i])
        chosen.extend(candidate for candidate in picked if candidate not in chosen)
    if not chosen:
        return f"{ABSTAIN_MARKER}: The sources do not appear to answer this question."

    parts: list[str] = []
    seen: set[str] = set()
    for candidate in chosen[: max(max_sentences, len(question_parts(question)))]:
        intro = [candidate.intro] if candidate.intro else []
        carried = _carried(split[candidate.source], candidate.index)
        for text in [*intro, candidate.text, *carried]:
            key = text.casefold()
            if key in seen:
                continue
            seen.add(key)
            body = text.rstrip()
            ending = body[-1] if body and body[-1] in ".!?" else "."
            body = body[:-1] if body and body[-1] in ".!?" else body
            parts.append(f"{body} [{candidate.label}]{ending}")
    return " ".join(parts)
