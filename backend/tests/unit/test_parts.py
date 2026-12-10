"""Questions that ask several things, passages two editions share, and cover-page titles."""

from __future__ import annotations

import threading

import pytest

from groundedai.ingestion.pdfium_text import cover_title, document_title
from groundedai.models.onnx_models import _Questions
from groundedai.retrieval.parts import distinct, merge_rankings, same_statement, searches
from groundedai.retrieval.types import ChunkScores, RetrievedChunk


def _chunk(chunk_id: str, text: str, document: str = "a") -> RetrievedChunk:
    return RetrievedChunk(chunk_id, document, document, 0, text, 0, len(text), 1, 1, ChunkScores())


def test_each_part_is_searched_and_a_part_that_refers_back_keeps_the_whole_question() -> None:
    question = "Which class does the software get, and is a bug fix a significant change?"
    assert searches(question) == [
        "Which class does the software get?",
        "is a bug fix a significant change?",
    ]
    refers = "Who assesses a change, and when must they report it?"
    assert searches(refers) == ["Who assesses a change?", refers]
    assert searches("Who assesses a change?") == ["Who assesses a change?"]


def test_the_parts_take_turns_in_the_list() -> None:
    a, b, c, d = (_chunk(name, name) for name in "abcd")
    assert [item.chunk_id for item in merge_rankings([[a, b, c], [d, a]])] == ["a", "d", "b", "c"]


OLD = "The manufacturer shall report serious incidents of a widget to the authority in 15 days."


def test_a_passage_two_editions_share_takes_one_place() -> None:
    copy = OLD.replace("widget", "device")
    other = "Widgets are stored in a dry place away from direct sunlight and children."
    ranked = [_chunk("1", OLD, "a"), _chunk("2", copy, "b"), _chunk("3", other, "a")]
    assert [item.chunk_id for item in distinct(ranked, 2)] == ["1", "2", "3"]
    same_document = [_chunk("1", OLD, "a"), _chunk("2", copy, "a"), _chunk("3", other, "a")]
    assert [item.chunk_id for item in distinct(same_document, 2)] == ["1", "2"]


@pytest.mark.parametrize(
    ("old", "new"), [("15 days", "10 days"), ("shall", "should"), ("shall", "shall not")]
)
def test_a_change_that_matters_makes_it_another_statement(old: str, new: str) -> None:
    assert same_statement(OLD, OLD.replace("widget", "device"))
    assert not same_statement(OLD, OLD.replace(old, new))


class _TextPage:
    def __init__(self, lines: list[tuple[str, float]]):
        self.text = "\n".join(line for line, _ in lines)
        self.heights = [height for line, height in lines for _ in range(len(line) + 1)]

    def count_chars(self) -> int:
        return len(self.text)

    def get_text_range(self, start: int, count: int) -> str:
        return self.text[start : start + count]

    def get_charbox(self, index: int, loose: bool = False) -> tuple[float, float, float, float]:
        return (0.0, 0.0, 1.0, self.heights[index])

    def close(self) -> None:
        pass


class _Page:
    def __init__(self, *lines: tuple[str, float]):
        self.lines = list(lines)

    def get_textpage(self) -> _TextPage:
        return _TextPage(self.lines)


BODY = ("This document was endorsed by the group and is not a legally binding document.", 11.0)


def test_the_title_is_the_largest_type_down_to_the_date() -> None:
    page = _Page(
        ("Coordination Group", 12), ("ABC 2020-3", 23), ("Rev.1", 19),
        ("Guidance on significant changes", 17), ("May 2023", 16), BODY,
    )  # fmt: skip
    assert cover_title(page) == "ABC 2020-3 Rev.1 Guidance on significant changes"
    assert cover_title(_Page(("Widget rules", 11.5), BODY)) is None  # nothing stands out


def test_the_cover_replaces_a_missing_made_up_or_partial_title_only() -> None:
    cover = "ABC 2020-3 Rev.1 Guidance on significant changes"
    for stored in (None, "", "2020-3 ", "Microsoft Word - final.docx", "scan0001"):
        assert document_title(stored, cover) == cover
    assert document_title("Guidance on significant changes", cover) == cover
    assert document_title("Handbook of widgets", cover) == "Handbook of widgets"
    assert document_title("Handbook of widgets", None) == "Handbook of widgets"


def test_indexing_waits_for_a_question_but_not_for_ever() -> None:
    questions = _Questions()
    passed = threading.Event()
    with questions.answering():
        questions.let_pass(0.01)  # gives up after the limit
        waiting = threading.Thread(target=lambda: (questions.let_pass(30), passed.set()))
        waiting.start()
        assert not passed.wait(0.05)
    assert passed.wait(5)
    waiting.join()
