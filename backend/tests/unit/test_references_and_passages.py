"""What a question asks versus where it looks, and passages cut inside a list or sentence."""

from __future__ import annotations

from typing import Any

import pytest

from groundedai.ingestion.chunking import ChunkingConfig, chunk_pages, join_pages, page_at
from groundedai.ingestion.parsers import PageText
from groundedai.retrieval.passages import complete_passage, joined, only_footnotes
from groundedai.retrieval.references import designation, without_references
from groundedai.retrieval.types import ChunkScores, RetrievedChunk

TITLES = [
    "MDCG 2020-3 Rev.1: Guidance on significant changes",
    "MDCG 2019-11 Rev.1: Guidance on software",
]


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        (
            "Under MDCG 2020-3 Rev.1, is a new battery a significant change?",
            "Is a new battery a significant change?",
        ),
        ("Is a new battery significant according to MDCG 2020-3?", "Is a new battery significant?"),
        # The article of another law is part of the question.
        (
            "What does Article 120 of Regulation (EU) 2017/745 say about changes?",
            "What does Article 120 of Regulation (EU) 2017/745 say about changes?",
        ),
        # A document that is not searched keeps its number: the passages may cite it.
        ("Does MDCG 2021-24 define an implant?", "Does MDCG 2021-24 define an implant?"),
        # MDCG 2020-3 is not MDCG 2020-31.
        ("Does MDCG 2020-31 apply to implants?", "Does MDCG 2020-31 apply to implants?"),
    ],
)
def test_only_numbers_of_searched_documents_are_taken_out(question: str, expected: str) -> None:
    assert without_references(question, TITLES) == expected


def test_a_question_that_only_names_a_document_is_kept() -> None:
    assert without_references("What is MDCG 2020-3?", TITLES).endswith("?")
    assert designation("Employee handbook 2026") is None


def _retrieved(pages: list[PageText], config: ChunkingConfig) -> list[RetrievedChunk]:
    scores: Any = ChunkScores()
    return [
        RetrievedChunk(
            chunk_id=str(chunk.index),
            document_id="d",
            document_title="Doc",
            chunk_index=chunk.index,
            text=chunk.text,
            char_start=chunk.char_start,
            char_end=chunk.char_end,
            page_start=chunk.page_start,
            page_end=chunk.page_end,
            page_breaks=chunk.page_breaks,
            scores=scores,
        )
        for chunk in chunk_pages(pages, config)
    ]


FIRST_PAGE = (
    "Software is described in this guidance in general terms. " * 4
    + "\nThe following changes are non-significant:\n"
    + "\u2022 a new colour of the housing of a device;\n\u2022 a corrected spelling error;\n"
)
SECOND_PAGE = (
    "\u2022 a bug fix that restores the intended operation;\n"
    "\u2022 a new language of the user interface.\n"
    + "Manufacturers keep records of every change they make. "
    * 6
)


@pytest.mark.parametrize("boundaries", ["line", "sentence"])
def test_completed_passages_are_exact_slices_with_the_right_pages(boundaries: Any) -> None:
    pages = [PageText(1, FIRST_PAGE), PageText(2, SECOND_PAGE)]
    text = join_pages(pages)[0]
    config = ChunkingConfig(chunk_size=320, chunk_overlap=0, boundaries=boundaries)
    chunks = _retrieved(pages, config)
    assert len(chunks) > 2
    extended = 0
    for i, chunk in enumerate(chunks):
        previous = chunks[i - 1] if i else None
        following = chunks[i + 1] if i + 1 < len(chunks) else None
        full = complete_passage(chunk, previous, following)
        # Compared without white space: cut points in "line" mode do not keep it.
        assert "".join(full.text.split()) == "".join(text[full.char_start : full.char_end].split())
        assert chunk.text in full.text
        extended += full is not chunk
        for word in ("spelling", "restores", "records"):
            if word in full.text:
                offset = full.text.index(word)
                page = page_at(offset, full.page_start, full.page_end, full.page_breaks)
                assert page == (1 if word == "spelling" else 2)
    assert extended >= 1


def test_the_items_of_a_cut_list_get_the_line_that_introduces_them() -> None:
    text = FIRST_PAGE + SECOND_PAGE
    cut = text.index("\u2022 a bug fix")

    def piece(index: int, start: int, end: int, page: int) -> RetrievedChunk:
        body = text[start:end].rstrip()
        scores: Any = ChunkScores()
        return RetrievedChunk(
            str(index), "d", "Doc", index, body, start, start + len(body), page, page, scores
        )

    first, second = piece(0, 0, cut, 1), piece(1, cut, len(text), 2)
    full = complete_passage(second, first, None)
    assert full.text.startswith("The following changes are non-significant:")
    assert full.page_start == 1
    assert page_at(full.text.index("bug fix"), 1, full.page_end, full.page_breaks) == 2
    # A passage that ends with a complete sentence and starts with one is left alone.
    whole = piece(0, 0, text.index("\nThe following"), 1)
    assert complete_passage(whole, None, second) is whole


def test_footnotes_between_a_list_and_its_items_do_not_cut_the_heading_off() -> None:
    texts = [
        "Some text.\nSignificant change:\nExamples:",
        "22 This section is considered for every kind of software.",
        "• new operating system;\n• new architecture.",
    ]
    chunks, start = [], 0
    for index, text in enumerate(texts):
        chunks.append(
            RetrievedChunk(
                f"d:{index}", "d", "Guide", index, text, start, start + len(text),
                13 if index == 2 else 12, 13 if index == 2 else 12, ChunkScores(),
            )
        )  # fmt: skip
        start += len(text) + 2
    assert only_footnotes(texts[1])
    assert not only_footnotes(texts[2])
    before = joined(chunks[0], chunks[1])
    assert before.text == f"{texts[0]}\n\n{texts[1]}"
    completed = complete_passage(chunks[2], before, None)
    assert completed.text.startswith("Significant change:\nExamples:")
    assert (completed.page_start, completed.page_end) == (12, 13)
    document = "\n\n".join(texts)
    assert document[completed.char_start : completed.char_end] == completed.text
