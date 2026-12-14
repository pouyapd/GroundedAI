"""A deterministic extractive "chat model" for tests and the no-model demo mode.

It is NOT a language model. It reads the sources from the prompt, picks the
sentences with the highest word overlap with the question and returns them
verbatim with citations, or abstains when overlap is low. It implements
LangChain's ``BaseChatModel`` so the real prompt -> model -> parser chain is
exercised end to end without downloading anything. API responses mark its
output with ``is_llm: false`` and the UI labels it as demo output.
"""

from __future__ import annotations

import html
import re
from typing import Any, Literal

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import Field

from groundedai.core.errors import ProviderUnavailable
from groundedai.core.text import answer_words, content_tokens, split_sentences, tokenize
from groundedai.generation.prompts import ABSTAIN_MARKER
from groundedai.generation.relevance import (
    NUMBER_WORDS,
    Relevance,
    lemmas,
    question_lemmas,
    question_relevance,
    shared_prefix,
    words_match,
)
from groundedai.generation.safety import looks_like_instruction
from groundedai.generation.semantic_answer import LIST_MAX_CHARS, SemanticAnswer, compose_semantic

_QUESTION_RE = re.compile(r"<question>\s*(.*?)\s*</question>", re.DOTALL)
_SOURCE_RE = re.compile(r'<source id="(S\d+)"[^>]*>\n(.*?)\n</source>', re.DOTALL)
_SOURCE_TITLE_RE = re.compile(r'<source id="S\d+" title="([^"]*)"')

EXTRACTIVE_MODEL_NAME = "extractive-demo-v1"
EXTRACTIVE_PREFIX_MODEL_NAME = "extractive-demo-v2-prefix"
NOT_ANSWERED = "The sources do not appear to answer this question."
# v4: a sentence shorter than this (a heading, a list stub) is not selected as an answer.
MIN_ANSWER_WORDS = 5
_COMPOUND_RE = re.compile(r"[^\W_]+(?:-[^\W_]+)+")
_ACRONYM_RE = re.compile(r"\b[A-Z][A-Z0-9]{1,9}s?\b")


_WH_WORDS = frozenset(["what", "which", "who", "whom", "whose", "when", "where", "how"])
FOCUS_WORDS = 2
_DO_WORDS = frozenset(["do", "does", "did"])


def _focus_words(question: str, asked: frozenset[str]) -> set[str]:
    """The first asked words after the question word: what is asked for ("How many vacation
    days", "What is the monthly price", "By what percentage"). If the passages miss one of
    them, they do not state what is asked, however much else they share with the question."""
    words = tokenize(question)
    start = next((i for i, word in enumerate(words) if word in _WH_WORDS), None)
    if start is None:
        return set()  # a yes/no question: no asked-for value
    focus: list[str] = []
    for word in words[start + 1 :]:
        stems = [token for token in content_tokens(word) if token in asked]
        focus.extend(stem for stem in stems if stem not in focus)
        if len(focus) >= FOCUS_WORDS:
            break
    result = set(focus[:FOCUS_WORDS])
    # "Which method does NIST certify?": with do-support, the closing verb is the relation
    # asked about.
    if any(word in _DO_WORDS for word in words[start + 1 :]):
        result |= {token for token in content_tokens(words[-1]) if token in asked}
    return result


def _compound_parts(question: str) -> set[str]:
    """Parts of hyphenated words ("e-books", "workout-tracking"): a compound narrows what is
    asked about, so a passage without one of its parts is about something else."""
    return {
        token
        for compound in _COMPOUND_RE.findall(question)
        for part in compound.split("-")
        for token in content_tokens(part)
    }


# v4: what is carried with a selected sentence, so a quote is not cut from what completes it.
CARRY_CHARS = 500
CARRY_ITEMS = 6
_CONDITION_RE = re.compile(
    r"^(however|but|unless|except|this does not apply|this applies only|only if|provided that|"
    r"otherwise|in that case|this is not the case)\b",
    re.IGNORECASE,
)


def _carried(sentences: list[str], index: int) -> list[str]:
    """Sentences that complete the selected one: the items of a list it introduces ("...
    manufacturers are to specify:"), up to CARRY_CHARS, or a qualifying sentence that follows
    it ("However, ...", "Unless ..."), which can change what the selected sentence means."""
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
                break  # the last item of the list
        return carried
    if following and _CONDITION_RE.match(following[0].lstrip()):
        return following[:1]
    return []


def _is_number(word: str) -> bool:
    return word.isdigit() or word in NUMBER_WORDS


def _is_identifier(word: str) -> bool:
    return any(c.isdigit() for c in word) and any(c.isalpha() for c in word)


__all__ = ["ExtractiveDemoChatModel", "extractive_model_name", "shared_prefix", "words_match"]


def extractive_model_name(matching: str, relevance: str = "v1") -> str:
    name = EXTRACTIVE_MODEL_NAME if matching == "exact" else EXTRACTIVE_PREFIX_MODEL_NAME
    return name if relevance == "v1" else f"{name}-relevance-{relevance}"


class ExtractiveDemoChatModel(BaseChatModel):
    min_overlap: float = 0.5
    max_sentences: int = 3
    # "exact": a question word counts only when the sentence has the same word (v1, published
    # results); "prefix": also when it has another form of it (see words_match).
    matching: Literal["exact", "prefix"] = "exact"
    # "v1": every question word counts (published results); "v2": title words do not count, so
    # a sentence must cover half of what the question asks about beyond the document's name;
    # "v3": as v2, and function words and framing verbs are not required (see relevance.py).
    # "v4": as v3, and another inflection of a word counts ("paid" / "pay"); sentences are
    # scored on the asked words only, and questions and fragments are not selected.
    # "v5": sentences chosen by meaning with a cross-encoder (see semantic_answer.py).
    relevance: Literal["v1", "v2", "v3", "v4", "v5"] = "v1"
    # v4: share of the asked words the passages must mention (when no specific word is missing).
    min_asked_coverage: float = 0.67
    # v5: the sentence scorer (question, sentences) -> logits, and the lowest answer score.
    scorer: Any = Field(default=None, exclude=True)
    min_answer_score: float = 0.5
    list_max_chars: int = LIST_MAX_CHARS

    @property
    def _llm_type(self) -> str:
        return "groundedai-extractive-demo"

    @property
    def _identifying_params(self) -> dict[str, Any]:
        return {
            "min_overlap": self.min_overlap,
            "max_sentences": self.max_sentences,
            "matching": self.matching,
            "relevance": self.relevance,
            **(
                {"min_answer_score": self.min_answer_score, "list_max_chars": self.list_max_chars}
                if self.relevance == "v5"
                else {}
            ),
        }

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        prompt = "\n".join(str(message.content) for message in messages)
        question_match = _QUESTION_RE.search(prompt)
        question = question_match.group(1) if question_match else ""
        sources = _SOURCE_RE.findall(prompt)
        titles = [html.unescape(title) for title in _SOURCE_TITLE_RE.findall(prompt)]
        metadata: dict[str, Any] = {
            "model_name": extractive_model_name(self.matching, self.relevance)
        }
        if self.relevance == "v5":
            result = self.compose_by_meaning(question, sources, titles)
            answer = result.text
            if result.unanswered:
                metadata["unanswered_parts"] = list(result.unanswered)
            if result.missing:
                metadata["missing_terms"] = list(result.missing)
        else:
            answer = self.compose(question, sources, titles)
        message = AIMessage(content=answer, response_metadata=metadata)
        return ChatResult(generations=[ChatGeneration(message=message)])

    def compose_by_meaning(
        self, question: str, sources: list[tuple[str, str]], titles: list[str] | None = None
    ) -> SemanticAnswer:
        if self.scorer is None:
            raise ProviderUnavailable("Relevance v5 needs a sentence scorer (cross-encoder).")
        return compose_semantic(
            question,
            sources,
            titles or [],
            self.scorer,
            min_answer_score=self.min_answer_score,
            list_max_chars=self.list_max_chars,
        )

    def compose(
        self, question: str, sources: list[tuple[str, str]], titles: list[str] | None = None
    ) -> str:
        if self.relevance == "v5":
            return self.compose_by_meaning(question, sources, titles).text
        question_tokens = set(content_tokens(question))
        v4 = self.relevance == "v4"
        base_forms = question_lemmas(question) if v4 else {}
        if self.relevance in ("v2", "v3", "v4") and question_tokens and sources:
            relevance = question_relevance(
                question,
                titles or [],
                [body for _, body in sources],
                version="v2" if self.relevance == "v2" else self.relevance,
            )
            if relevance.unmatched and (not v4 or self._refuses(question, relevance)):
                missing = ", ".join(f'"{word}"' for word in relevance.unmatched)
                return (
                    f"{ABSTAIN_MARKER}: The sources do not mention {missing}, which the question "
                    "asks about."
                )
            # Scored on every question word except title words; the generic words left out
            # above only decide whether the passages mention what is asked.
            question_tokens = set(relevance.scored) or question_tokens
            if v4 and relevance.asked:
                # Score on what the question asks about, not on framing words ("how", "many",
                # "documents") that also make question-like and generic sentences score.
                # Numbers ("four considerations") are left out of the gate, as they are worded
                # differently ("4"), but a sentence that has them is more likely the answer.
                numbers = {word for word in relevance.left_out if _is_number(word)}
                question_tokens = set(relevance.asked) | (numbers & set(relevance.scored))
        if not question_tokens or not sources:
            return f"{ABSTAIN_MARKER}: No relevant sources were provided for this question."

        candidates: list[tuple[float, int, int, str, str]] = []
        split = [split_sentences(body) for _, body in sources]
        for source_index, (label, _body) in enumerate(sources):
            for sentence_index, sentence in enumerate(split[source_index]):
                if looks_like_instruction(sentence):
                    continue  # never repeat instruction-like text from documents
                if v4 and (
                    sentence.rstrip().endswith("?") or answer_words(sentence) < MIN_ANSWER_WORDS
                ):
                    continue  # a question in the document, or a heading, does not answer
                overlap = self._overlap(
                    question_tokens,
                    set(content_tokens(sentence)),
                    lemmas(sentence) if v4 else frozenset(),
                    base_forms if v4 else None,
                )
                if overlap > 0:
                    candidates.append((overlap, source_index, sentence_index, label, sentence))
        if not candidates:
            return f"{ABSTAIN_MARKER}: The sources do not appear to answer this question."

        candidates.sort(key=lambda item: (-item[0], item[1], item[2]))
        best = candidates[0][0]
        if best < self.min_overlap:
            return f"{ABSTAIN_MARKER}: The sources do not appear to answer this question."

        threshold = max(self.min_overlap, 0.6 * best)
        eligible = [item for item in candidates if item[0] >= threshold]
        selected: list[tuple[float, int, int, str, str]] = []
        used_labels: set[str] = set()
        # First prefer one sentence per source, then fill with the remaining best ones.
        for item in eligible:
            if len(selected) < self.max_sentences and item[3] not in used_labels:
                selected.append(item)
                used_labels.add(item[3])
        for item in eligible:
            if len(selected) >= self.max_sentences:
                break
            if item not in selected:
                selected.append(item)

        parts = []
        seen_text: set[str] = set()
        for _, source_index, sentence_index, label, sentence in selected:
            texts = [sentence]
            if v4:
                texts += _carried(split[source_index], sentence_index)
            for text in texts:
                key = text.casefold()
                if key in seen_text:
                    continue
                seen_text.add(key)
                body = text.rstrip()
                ending = body[-1] if body and body[-1] in ".!?" else "."
                body = body[:-1] if body and body[-1] in ".!?" else body
                parts.append(f"{body} [{label}]{ending}")
        return " ".join(parts)

    def _refuses(self, question: str, relevance: Relevance) -> bool:
        """v4: refuse when the passages miss a specific asked word (an identifier with digits,
        an acronym the question writes in capitals: "SBOM", "E07") or more than a third of the
        asked words. A missing generic word ("point", "count", "main") alone does not refuse:
        questions are worded differently from guidance documents."""
        acronyms = {word.casefold() for word in _ACRONYM_RE.findall(question)}
        specific = _focus_words(question, relevance.asked) | _compound_parts(question)
        for word in relevance.unmatched:
            if any(c.isdigit() for c in word) or word in acronyms or word in specific:
                return True
        covered = 1 - len(relevance.unmatched) / max(1, len(relevance.asked))
        return covered < self.min_asked_coverage

    def _overlap(
        self,
        question_tokens: set[str],
        sentence_tokens: set[str],
        sentence_lemmas: frozenset[str] = frozenset(),
        base_forms: dict[str, str] | None = None,
    ) -> float:
        if self.matching == "exact":
            return len(question_tokens & sentence_tokens) / len(question_tokens)
        forms = base_forms or {}
        # v4: when the question names one identifier made of letters and digits ("E07",
        # "ISO13485"), it asks about that one thing: the identifier counts twice. With several
        # ("SEV1 and SEV2") each answer sentence may name only one of them, so all count once.
        identifiers = [word for word in question_tokens if _is_identifier(word)]
        single = base_forms is not None and len(identifiers) == 1

        def weight(word: str) -> float:
            return 2.0 if single and _is_identifier(word) else 1.0

        matched = sum(
            weight(word)
            for word in question_tokens
            if word in sentence_tokens
            or any(words_match(word, other) for other in sentence_tokens)
            or forms.get(word, word) in sentence_lemmas
        )
        return matched / sum(weight(word) for word in question_tokens)
