"""Completes a retrieved passage that was cut inside a list or a sentence.

Guidance documents put much of what they require in lists: "Software ... is classified as class
IIa, except if such decisions have an impact that may cause:" followed by the exceptions. Chunks
have a size limit, so a list can be divided between two chunks, and the retrieved one may hold
the introduction without the items, or items without the line that says what they are (for
example "non-significant changes"). Quoting either half is misleading.

A passage that ends inside a list or a sentence is extended with the start of the next chunk of
the same document up to the end of that list or sentence; one that starts with a list item is
extended back to the line that introduces the list. Only text of the document is added, at its
own place, and the offsets and page breaks are kept, so quotes and pages stay exact.
"""

from __future__ import annotations

import re
from dataclasses import replace

from groundedai.core.text import find_normalized_span, split_sentences
from groundedai.retrieval.types import RetrievedChunk

MAX_FORWARD_CHARS = 900
MAX_BACKWARD_CHARS = 900
STEP_SENTENCES = 2  # sentences of a numbered step after its first, before the next number
LIST_ITEM_RE = re.compile(r"^[•▪◦·‣–\-*]\s|^\(?(?:[a-z]|[ivx]{1,4}|\d{1,2})\)\s")
_SENTENCE_END = (".", "!", "?", '."', ".”", ".)")


# The text of a footnote at the end of a page ("22 This section should be considered ...").
_FOOTNOTE_RE = re.compile(r"^\d{1,3}\s+[A-Z‘“\"(]")


def is_footnote(sentence: str) -> bool:
    """A footnote's text, which stands between a list and its items when a page ends there."""
    return bool(_FOOTNOTE_RE.match(sentence))


def only_footnotes(text: str) -> bool:
    sentences = split_sentences(text)
    return bool(sentences) and is_footnote(sentences[0]) and not any(map(is_list_item, sentences))


_ITEM_NUMBER_RE = re.compile(r"^(?:(\d{1,2})[.)]\s+\S|(?:[A-Z][a-z]+ )?[Ss]tep (\d{1,2})\b)")


def item_number(sentence: str) -> int | None:
    """The number of a numbered list item ("2. Security vulnerabilities ...") or of a step
    ("Decision step 3: ..."), else None. A
    numbered heading looks the same, so callers follow numbers only in sequence (1, 2, 3)."""
    match = _ITEM_NUMBER_RE.match(sentence.lstrip())
    return int(match.group(1) or match.group(2)) if match else None


def next_in_numbered_list(previous: str, sentence: str) -> bool:
    """``sentence`` is the item that follows ``previous`` in a numbered list, or the first item
    after the line that introduces the list."""
    number = item_number(sentence)
    if number is None:
        return False
    before = item_number(previous)
    return (
        number == before + 1
        if before is not None
        else (number == 1 and previous.rstrip().endswith(":"))
    )


def is_list_item(sentence: str) -> bool:
    return bool(LIST_ITEM_RE.match(sentence)) or sentence.rstrip().endswith((";", "; and", "; or"))


def _is_item(sentence: str) -> bool:
    return is_list_item(sentence) or item_number(sentence) is not None


def _forward_length(text: str, rest: str) -> int:
    """How many characters of ``rest``, the text that follows ``text``, finish what it starts:
    the rest of a cut sentence, or the further items of a list it ends in. The footnotes of a
    page between two items, and the further sentences of a numbered step ("... If it is not,
    proceed to step 3."), are taken only when the list goes on after them; a new paragraph
    after the last item ends the list."""
    sentences = split_sentences(text)
    while len(sentences) > 1 and is_footnote(sentences[-1]):
        sentences.pop()  # the footnotes of a page stand between a list and its next items
    if not sentences:
        return 0
    last = sentences[-1].rstrip()
    numbered = next(
        (s for s in reversed(sentences[-(STEP_SENTENCES + 1) :]) if item_number(s) is not None),
        None,
    )
    in_list = last.endswith((":", ";", ",", " and", " or")) or _is_item(last)
    if not in_list and numbered is None and last.endswith(_SENTENCE_END):
        return 0
    length = cursor = pending = 0
    previous = last
    for number, sentence in enumerate(split_sentences(rest)):
        span = find_normalized_span(rest[cursor:], sentence)
        if span is None or cursor + span[1] > MAX_FORWARD_CHARS:
            break
        cursor += span[1]
        if numbered is not None and next_in_numbered_list(numbered, sentence):
            length, previous, numbered, pending = cursor, sentence.rstrip(), sentence, 0
            continue
        if (in_list or numbered is not None) and is_footnote(sentence):
            continue  # kept only if an item follows
        continues = previous.endswith((":", ";", ",", " and", " or")) or not previous.endswith(
            _SENTENCE_END
        )
        new_paragraph = _is_item(previous) and sentence[:1].isupper() and not _is_item(sentence)
        if not pending and (
            is_list_item(sentence)
            or next_in_numbered_list(previous, sentence)
            or (continues and (number == 0 or in_list) and not new_paragraph)
        ):
            length, previous, pending = cursor, sentence.rstrip(), 0
            if item_number(sentence) is not None:
                numbered = sentence
            continue
        if numbered is not None and pending < STEP_SENTENCES and not is_list_item(sentence):
            pending += 1  # a further sentence of the step, kept if the next number follows
            continue
        break
    return length


def _backward_length(text: str, before: str) -> int:
    """How many characters at the end of ``before`` introduce the list ``text`` starts with."""
    sentences = split_sentences(text)
    if not sentences or not is_list_item(sentences[0]):
        return 0
    earlier = split_sentences(before)
    for sentence in reversed(earlier):
        if sentence.rstrip().endswith(":"):
            # The last place where the introduction occurs.
            start, offset = -1, 0
            while (span := find_normalized_span(before[offset:], sentence)) is not None:
                start, offset = offset + span[0], offset + span[1]
            length = len(before) - start
            return length if start >= 0 and length <= MAX_BACKWARD_CHARS else 0
        if not (is_list_item(sentence) or is_footnote(sentence)):
            return 0
    return 0


def joined(first: RetrievedChunk, second: RetrievedChunk) -> RetrievedChunk:
    """Two chunks that follow each other, as one."""
    overlap = max(0, first.char_end - second.char_start)
    gap = "\n" * max(0, second.char_start - first.char_end)
    breaks = [list(item) for item in first.page_breaks or []]
    shift = second.char_start - first.char_start
    if second.page_start is not None and second.page_start != first.page_end:
        breaks.append([shift, second.page_start])
    breaks.extend([int(offset) + shift, int(page)] for offset, page in second.page_breaks or [])
    return replace(
        first,
        text=f"{first.text}{gap}{second.text[overlap:]}",
        char_end=second.char_end,
        page_end=second.page_end,
        page_breaks=breaks or None,
    )


def complete_passage(
    chunk: RetrievedChunk, previous: RetrievedChunk | None, following: RetrievedChunk | None
) -> RetrievedChunk:
    """``chunk`` extended into its neighbours where it cuts a list or a sentence."""
    text, start, end = chunk.text, chunk.char_start, chunk.char_end
    breaks = {int(offset) + start: int(page) for offset, page in chunk.page_breaks or []}
    page_start, page_end = chunk.page_start, chunk.page_end

    if following is not None and following.char_end > end:
        # Chunks are cut at white space, which neither of them keeps.
        gap = "\n" * max(0, following.char_start - end)
        rest = following.text[max(0, end - following.char_start) :]
        length = _forward_length(text, rest)
        if length:
            for offset, page in following.page_breaks or []:
                breaks[int(offset) + following.char_start] = int(page)
            if following.page_start is not None and following.page_start != page_end:
                breaks.setdefault(following.char_start, following.page_start)
            text = f"{text}{gap}{rest[:length]}"
            end = start + len(text)

    if previous is not None and previous.char_start < start:
        gap = "\n" * max(0, start - previous.char_end)
        before = previous.text[: max(0, start - previous.char_start)]
        length = _backward_length(text, before)
        if length:
            new_start = start - len(gap) - length
            if page_start is not None and previous.page_end != page_start:
                breaks.setdefault(start, page_start)
            for offset, page in previous.page_breaks or []:
                breaks[int(offset) + previous.char_start] = int(page)
            page_start = previous.page_start
            text = f"{before[len(before) - length :]}{gap}{text}"
            start = new_start

    if start == chunk.char_start and end == chunk.char_end:
        return chunk
    for offset in sorted(breaks):
        if offset <= start:
            page_start = breaks[offset]
    inside = [[offset - start, breaks[offset]] for offset in sorted(breaks) if start < offset < end]
    page_end = inside[-1][1] if inside else page_start
    return replace(
        chunk,
        text=text,
        char_start=start,
        char_end=end,
        page_start=page_start,
        page_end=page_end,
        page_breaks=inside or None,
    )
