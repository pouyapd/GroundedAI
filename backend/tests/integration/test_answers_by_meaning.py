"""The full-quality pipeline end to end, with a fake sentence scorer (no model download)."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest

from groundedai.core.config import FULL_QUALITY, Settings
from groundedai.evaluation.pdf_fixture import make_pdf
from groundedai.generation import providers
from groundedai.models import registry
from groundedai.schemas.query import AnswerResponse, QueryRequest
from groundedai.services.container import Services, build_services
from tests.conftest import SettingsFactory

# (a word of the question, a word of the sentence) that count as "the sentence answers it"
ANSWERS = (("handed over", "transmits"), ("stored", "keeps"), ("alarm", "alarm"))


class FakeScorer:
    def score(self, question: str, sentences: Sequence[str]) -> list[float]:
        q = question.lower()
        return [
            4.0 if any(a in q and b in text.lower() for a, b in ANSWERS) else -6.0
            for text in sentences
        ]


OLD = [
    "Corvane Monitoring Guide. Revision A, approved November 2018.",
    "Data\nThe monitor transmits each reading to the clinic without delay after every "
    "measurement taken at home.",
]
NEW = [
    "Corvane Monitoring Guide. Revision B, approved March 2024.",
    "Data\nThe monitor transmits each reading to the clinic without delay after every "
    "measurement taken at home or in a vehicle.",
]


@pytest.fixture
def services(
    make_settings: SettingsFactory, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[Services]:
    monkeypatch.setattr(providers, "shared_cross_encoder", lambda settings, name: FakeScorer())
    # Everything the full pipeline sets, except the two parts that need model files.
    values: dict[str, Any] = {**FULL_QUALITY, "embedding_provider": "hashing", "reranker": "none"}
    built = build_services(make_settings(data_dir=tmp_path / "data", **values))
    try:
        yield built
    finally:
        built.close()


def _add(services: Services, name: str, pages: list[str], title: str) -> str:
    return services.ingestion.ingest_bytes(name, "application/pdf", make_pdf(pages), title=title).id


def _ask(services: Services, question: str, **request: Any) -> AnswerResponse:
    return services.qa.answer(QueryRequest(question=question, **request))


def test_other_words_are_answered_with_a_hint_to_check(services: Services) -> None:
    _add(services, "b.pdf", NEW, "Corvane Monitoring Guide (Revision B)")
    response = _ask(services, "When are home readings handed over to the clinic?")
    assert response.status == "answered"
    assert "transmits each reading" in (response.answer or "")
    hint = next(w for w in response.warnings if "chosen by meaning" in w)
    assert '"handed"' in hint  # the word as asked, not its stem
    assert not any("do not mention" in w for w in response.warnings)


def test_a_refusal_says_why_in_words_of_the_question(services: Services) -> None:
    _add(services, "b.pdf", NEW, "Corvane Monitoring Guide (Revision B)")
    response = _ask(services, "What colour is the monitor of the clinic?")
    assert response.status == "insufficient_evidence"
    assert response.refusal is not None
    assert response.refusal.kind == "low_overlap"
    assert "none of their sentences answers the question" in response.refusal.message
    missing = _ask(services, "Does the monitor transmit each reading to the XQZ?")
    assert missing.refusal is not None
    assert missing.refusal.kind == "terms_not_found"
    assert missing.refusal.missing_terms == ["xqz"]


def test_an_unanswered_part_is_named(services: Services) -> None:
    _add(services, "b.pdf", NEW, "Corvane Monitoring Guide (Revision B)")
    response = _ask(
        services, "How are readings handed over, and who pays for the monitor in the clinic?"
    )
    assert response.status == "answered"
    assert any("No passage answers this part" in w and "who pays" in w for w in response.warnings)


def test_a_quoted_sentence_that_another_edition_words_differently_is_shown(
    services: Services,
) -> None:
    old = _add(services, "a.pdf", OLD, "Corvane Monitoring Guide (Revision A)")
    new = _add(services, "b.pdf", NEW, "Corvane Monitoring Guide (Revision B)")
    response = _ask(services, "When are home readings handed over to the clinic?")
    wording = [c for c in response.conflicts if c.kind == "different_wording"]
    assert len(wording) == 1
    sides = {side.document_id: side for side in wording[0].statements}
    assert set(sides) == {old, new}
    assert sides[old].only_here == ""
    assert sides[new].only_here == "or in a vehicle"
    assert sides[new].page == 2
    assert 'has: "or in a vehicle"' in wording[0].explanation
    # It is a note, never counted as sources that contradict each other.
    assert all(c.kind != "conflict" for c in response.conflicts)


def test_a_passage_cut_in_a_list_is_completed_and_its_place_is_reported(
    services: Services,
) -> None:
    items = "\n".join(f"\u2022 condition number {n} of the alarm list applies;" for n in range(40))
    text = "Alarms\nThe device raises an alarm when:\n" + items + "\nOther text follows here."
    document_id = services.ingestion.ingest_bytes(
        "list.txt", "text/plain", text.encode(), title="Alarm list"
    ).id
    response = _ask(services, "When is an alarm raised?", document_ids=[document_id])
    assert response.status == "answered"
    assert "The device raises an alarm when" in (response.answer or "")
    for source in response.sources:
        end = source.char_start + len(source.text)
        assert "".join(source.text.split()) == "".join(text[source.char_start : end].split())


# --- quality preset -------------------------------------------------------------------------


def test_light_is_used_without_models_and_changes_nothing(tmp_path: Path) -> None:
    settings = Settings(_env_file=None, data_dir=tmp_path)
    assert settings.quality == "auto"
    assert settings.quality_in_use == "light"
    defaults = {name: Settings.model_fields[name].default for name in FULL_QUALITY}
    assert {name: getattr(settings, name) for name in FULL_QUALITY} == defaults


def test_full_sets_every_value_that_is_not_set_explicitly(tmp_path: Path) -> None:
    settings = Settings(_env_file=None, data_dir=tmp_path, quality="full", top_k=3)
    assert settings.quality_in_use == "full"
    assert settings.top_k == 3
    expected = {**FULL_QUALITY, "top_k": 3}
    assert {name: getattr(settings, name) for name in FULL_QUALITY} == expected
    light = Settings(_env_file=None, data_dir=tmp_path, quality="light")
    assert light.embedding_provider == "hashing"


def test_auto_is_full_once_both_models_are_there(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    missing = {"cross-encoder/ms-marco-MiniLM-L-6-v2"}
    monkeypatch.setattr(
        registry, "missing_files", lambda directory, spec: list(missing & {spec.name})
    )
    assert Settings(_env_file=None, data_dir=tmp_path).quality_in_use == "light"
    missing.clear()
    settings = Settings(_env_file=None, data_dir=tmp_path)
    assert settings.quality_in_use == "full"
    assert settings.embedding_provider == "onnx"
