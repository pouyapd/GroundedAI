"""Lexical question relevance: does the evidence mention what the question asks about?

Evidence support and question relevance are different properties. A sentence can be copied
word for word from a passage (fully supported) and still not answer the question: asked "How
much is the late fee for e-books?", a passage that only states the late fee for adult books
supports a true sentence about adult books, but nothing in it is about e-books.

:func:`question_relevance` reads the question's content words and leaves out the ones that do
not name what is asked:

* words of the documents' own titles ("AI", "RMF" in a question about the AI RMF): every
  passage of a document is about its title;
* the word after "how" ("how long", "how many", "how often"), which asks for a kind of value;
* generic question verbs ("get", "happen", "say", "call") and numbers, which are worded
  differently in answers ("five" / "5");
* from version v3: function words that the stop-word list does not hold ("whose", "without",
  "every") and light or framing verbs ("make", "put", "keep", "want", "need", "regard",
  "consider", "deem"). These belong to closed or near-closed word classes that frame a question
  ("Which class applies to software whose ...", "Is X regarded as a medical device?") but never
  name the thing asked about. In v2 a single such word made the extractive generator refuse.

From version v4 a question word also matches another inflection of the same word, irregular
forms included ("paid" / "pay", "kept" / "keep", "written" / "write"), see :func:`lemma`.

What is left is matched against the retrieved passages with the same word-form rule as the
extractive generator (:func:`groundedai.generation.extractive.words_match`); from v3 a question
word also matches a passage identifier that is the word followed by digits ("IP" / "IP65"). An
asked word that no retrieved passage contains is reported as unmatched: the passages may not
state what the question asks for. It is a lexical signal with known limits: a passage that says
it in other words ("failed" for "wrong", a name without the word "author") counts as not
mentioning it, and a passage that mentions every asked word can still be about something else.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Literal

from groundedai.core.text import STOPWORDS, content_tokens, light_stem, tokenize

RelevanceVersion = Literal["v2", "v3", "v4"]

QUESTION_FORM_RE = re.compile(r"\bhow\s+(\w+)", re.IGNORECASE)
# v3: function words missing from core.text.STOPWORDS. Closed classes: wh- forms, determiners,
# quantifiers, prepositions, conjunctions, modal and negative adverbs.
_FUNCTION_WORD_TEXT = """
    whose whoever whomever whatever whichever whenever wherever however whether
    every another either neither many much several anyone anything everyone everything
    someone something nobody nothing none
    without within upon onto toward towards among across throughout beside besides beyond
    unless since although though yet ever never still even already
    might ought
"""
FUNCTION_WORDS = frozenset(_FUNCTION_WORD_TEXT.split())
# v3: light verbs and verbs of regarding, which frame a question instead of naming its topic.
_FRAMING_VERB_TEXT = """
    make makes made making put puts putting keep keeps kept keeping let lets
    want wants wanted need needs needed regard regards regarded consider considers considered
    deem deems deemed
"""
FRAMING_VERBS = frozenset(_FRAMING_VERB_TEXT.split())
GENERIC_QUESTION_VERBS = frozenset(
    [
        "get",
        "gets",
        "got",
        "happen",
        "happens",
        "happened",
        "say",
        "says",
        "said",
        "call",
        "called",
        "name",
        "named",
        "mean",
        "means",
        "stand",
        "stands",
        "give",
        "gives",
        "do",
        "does",
        "did",
        "take",
        "takes",
        "last",
        "lasts",
    ]
)
NUMBER_WORDS = frozenset(
    [
        "one",
        "two",
        "three",
        "four",
        "five",
        "six",
        "seven",
        "eight",
        "nine",
        "ten",
        "eleven",
        "twelve",
        "twenty",
        "hundred",
        "thousand",
        "once",
        "twice",
        "thrice",
        "first",
        "second",
        "third",
        "half",
    ]
)
MIN_SHARED_PREFIX = 5
# v4: irregular English verb forms -> base form (a general list, not taken from any dataset).
_IRREGULAR_TEXT = """
be was were been am is are; have has had; do does did done; go goes went gone; get got gotten;
make made; take took taken; give gave given; come came; see saw seen; know knew known;
think thought; find found; tell told; say said; pay paid; lose lost; send sent; spend spent;
build built; buy bought; bring brought; keep kept; leave left; lend lent; mean meant; meet met;
run ran; sell sold; hold held; stand stood; understand understood; write wrote written;
begin began begun; break broke broken; choose chose chosen; drive drove driven;
fall fell fallen; feel felt; forget forgot forgotten; grow grew grown; hear heard; hide hid hidden;
lead led; lie lay lain; ride rode ridden; rise rose risen; seek sought; sit sat;
speak spoke spoken; steal stole stolen; teach taught; wear wore worn; win won;
withdraw withdrew withdrawn
"""
IRREGULAR_FORMS: dict[str, str] = {
    form: forms[0]
    for group in _IRREGULAR_TEXT.replace("\n", " ").split(";")
    if (forms := group.split())
    for form in forms
}


@lru_cache(maxsize=65_536)
def lemma(word: str) -> str:
    """The base form of a word as the matching sees it: irregular verbs mapped, then the same
    light suffix stripping as everywhere else."""
    return light_stem(IRREGULAR_FORMS.get(word, word))


def lemmas(text: str) -> frozenset[str]:
    """Base forms of the content words of a text."""
    return frozenset(lemma(word) for word in tokenize(text) if word not in STOPWORDS)


def question_lemmas(question: str) -> dict[str, str]:
    """Each content token of the question (as content_tokens gives it) -> its base form."""
    found: dict[str, str] = {}
    for word in tokenize(question):
        if word not in STOPWORDS:
            found.setdefault(light_stem(word), lemma(word))
    return found


def shared_prefix(a: str, b: str) -> int:
    length = 0
    for left, right in zip(a, b, strict=False):
        if left != right:
            break
        length += 1
    return length


def words_match(a: str, b: str) -> bool:
    """Same word, or two forms of one word: a shared prefix of at least five letters that
    leaves at most three letters of the shorter word ("reauthenticated" / "reauthentication",
    "minutes" / "minute"). A heuristic; it also joins some unrelated words."""
    if a == b:
        return True
    return shared_prefix(a, b) >= max(MIN_SHARED_PREFIX, min(len(a), len(b)) - 3)


@dataclass(frozen=True, slots=True)
class Relevance:
    asked: frozenset[str]  # words that name what the question asks about
    left_out: frozenset[str]  # title words, question-form words, generic verbs, numbers
    unmatched: tuple[str, ...]  # asked words that no retrieved passage contains
    passage_words: frozenset[str] = field(default_factory=frozenset)
    # question words without the documents' title words: what a sentence is scored on
    scored: frozenset[str] = field(default_factory=frozenset)

    @property
    def all_mentioned(self) -> bool:
        return not self.unmatched

    def coverage(self, text: str) -> float:
        """Share of the asked words that ``text`` contains (word forms included)."""
        if not self.asked:
            return 1.0
        words = set(content_tokens(text))
        found = sum(1 for word in self.asked if any(words_match(word, other) for other in words))
        return found / len(self.asked)


def identifier_match(word: str, token: str) -> bool:
    """A question word names a passage identifier made of the word and digits ("ip" / "ip65",
    "iso" / "iso13485"). Only in that direction: "al3" in a question does not match "al2"."""
    return (
        len(word) >= 2
        and word.isalpha()
        and len(token) > len(word)
        and token.startswith(word)
        and token[len(word) :].isdigit()
    )


def _stemmed(words: frozenset[str]) -> frozenset[str]:
    return frozenset(words | {token for word in words for token in content_tokens(word)})


_GENERIC_V2 = _stemmed(GENERIC_QUESTION_VERBS)
_GENERIC_V3 = _GENERIC_V2 | _stemmed(FUNCTION_WORDS) | _stemmed(FRAMING_VERBS)


def question_relevance(
    question: str,
    titles: Sequence[str],
    passages: Sequence[str],
    version: RelevanceVersion = "v2",
) -> Relevance:
    words = set(content_tokens(question))
    title_words = {token for title in titles for token in content_tokens(title)}
    form = {match.group(1).lower() for match in QUESTION_FORM_RE.finditer(question)}
    form_words = {token for word in form for token in content_tokens(word)}
    generic_words = _GENERIC_V3 if version in ("v3", "v4") else _GENERIC_V2
    generic = {
        word for word in words if word in generic_words or word in NUMBER_WORDS or word.isdigit()
    }
    left_out = (words & title_words) | (words & form_words) | generic
    asked = words - left_out
    if not asked:  # a question made only of title words: keep them
        asked, left_out = words - form_words - generic, (words & form_words) | generic
    passage_words = frozenset(token for text in passages for token in content_tokens(text))
    newer = version in ("v3", "v4")
    if version == "v4":
        base_forms = question_lemmas(question)
        passage_lemmas = frozenset(base for text in passages for base in lemmas(text))

    def mentioned(word: str) -> bool:
        if any(words_match(word, other) for other in passage_words):
            return True
        if newer and any(identifier_match(word, other) for other in passage_words):
            return True
        return version == "v4" and base_forms.get(word, word) in passage_lemmas

    unmatched = tuple(sorted(word for word in asked if not mentioned(word)))
    scored = (words - title_words) or words
    return Relevance(
        frozenset(asked), frozenset(left_out), unmatched, passage_words, frozenset(scored)
    )
