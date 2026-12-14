"""Extractive answers chosen by meaning (relevance v5).

Relevance v1 to v4 choose answer sentences, and decide whether to refuse, by the words a
sentence shares with the question. Questions are worded differently from guidance documents
("maker" / "manufacturer", "relays and shows" / "transfers and displays"), so a lexical gate
refuses answerable questions, and word overlap prefers sentences that repeat the question over
sentences that answer it.

v5 scores every candidate sentence against the question with a cross-encoder (a model that
reads the question and the sentence together and estimates how well the sentence answers it):

* **Where and what.** The numbers of the searched documents ("Under MDCG 2020-3, ...") say where
  to look, not what is asked; they are taken out before scoring (see ``retrieval.references``),
  because only title pages and paragraphs about the document's scope repeat them.
* **Parts.** A question with several parts ("who can contract the integrator, and what
  is the integrator's main responsibility?") is split into its parts; each part is answered by
  its own best statements, so one part cannot crowd out the other. A part that refers back ("and
  what can it provide instead?") is scored with the whole question.
* **Refusal.** A part is answered only when its best sentence scores at least
  ``min_answer_score``; when no part is, the answer is refused. In addition, as in v4, a
  specific identifier the question names (a code with digits such as "C1007" or an acronym in
  capitals such as "SBOM") must be in the passages: a model that reads meaning can still accept
  a passage about a neighbouring code. And a part that asks for a duration, a percentage or a
  risk class is answered only by a statement that gives one: "within how many days" is not
  answered by a sentence that says a report is required. The subject of such a question must also
  be named in the passages: the price of a car permit is no answer to what a motorcycle permit
  costs.
* **Completeness.** A second statement is quoted for a part when it scores nearly as well. When
  the question asks for a list, the whole list is quoted, not one item. A
  sentence that follows and qualifies it (an exception, a condition, "instead", "only when") is
  quoted too, and a list item is scored and quoted with the line that introduces the list
  ("Significant change: change of the design that alter:"), which says what the item is; under
  a bare "Examples:" the line above it is included too.
* **Context.** "HIS are not in themselves qualified as medical devices", "This app should be
  classified as class I" and "However, ..." cannot be understood, by the model or by a reader,
  without what comes before. A sentence that starts by referring back is scored and quoted with
  the sentence before it, and abbreviations the passages define ("Hospital Information Systems
  (HIS)") are written out for scoring.
* **Statements first.** Headings, title lines and other fragments without sentence punctuation
  read as on-topic to the model but answer nothing; they are scored lower than sentences.

The answer is still made only of verbatim sentences from the passages, each cited.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from groundedai.core.quantities import read_quantities
from groundedai.core.text import (
    abbreviations,
    answer_words,
    content_tokens,
    split_sentences,
    tokenize,
)
from groundedai.generation.answer_checks import expected_answer_type, gives_value
from groundedai.generation.prompts import ABSTAIN_MARKER
from groundedai.generation.relevance import question_relevance
from groundedai.generation.safety import looks_like_instruction
from groundedai.retrieval.parts import (
    CONTEXT_RE,
    REFERS_BACK_RE,
    question_parts,
    same_statement,
)
from groundedai.retrieval.passages import (
    STEP_SENTENCES,
    is_footnote,
    is_list_item,
    item_number,
    next_in_numbered_list,
)
from groundedai.retrieval.references import without_references

# (question, sentences) -> one raw score (a logit) per sentence.
SentenceScorer = Callable[[str, Sequence[str]], list[float]]

MIN_ANSWER_WORDS = 5
_ACRONYM_RE = re.compile(r"\b[A-Z][A-Z0-9]{1,9}s?\b")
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
CARRY_ITEMS = 6
QUALIFIER_MAX_CHARS = 400
LIST_LOOKBACK = 12
# A short line after a statement that introduces examples or parts of it ("This includes for
# example:", "These are:", "For example:"): carried with its items.
_REFERS_BACK_RE = re.compile(
    r"^(?:(?:this|these|they|such \w+) (?:\w+ ){0,2}(?:include|includes|cover|covers|are|is|"
    r"comprise|comprises)\b[^.!?]{0,40}|for example|for instance|"
    r"examples? (?:are|include)[^.!?]{0,30}|e\.g\.)[,]?:$",
    re.IGNORECASE,
)
# A whole list is quoted up to this length (and at most this far around the chosen item).
# The longest list quoted with an answer (its introduction and items, or the carried items of
# a list a sentence introduces). Default: chunk_size (800) + MAX_FORWARD_CHARS (900), the most a
# completed passage holds from a chunk on, so a list that a passage holds is quoted whole and a
# procedure is not cut after two long steps. Setting: answer_list_max_chars.
LIST_MAX_CHARS = 1700
# A list introduction with at most this many content words ("Examples:", "They are:") does not
# say what its items are.
BARE_INTRO_WORDS = 2
# How far after the chosen sentence the asked value (a class, a duration) may be stated.
VALUE_LOOKAHEAD = 3
VALUE_MAX_CHARS = 600
STATEMENTS_PER_PART = 2
# Subtracted from the score of a fragment (no sentence punctuation at the end, or mostly the
# words of the document title), so a sentence that answers ranks first when there is one.
FRAGMENT_PENALTY = 0.3
COMMON_TERM_SHARE = 0.1
# How much a sentence loses, in logits, per logit its passage is behind the best passage. The
# scorer reads a sentence alone; how well its whole passage fits the question says whether the
# sentence is where the question is answered or only uses the same words.
PASSAGE_WEIGHT = 0.75

# A list item ("change of battery chemistry;") says little without its document: it is also
# scored with the document's title, and so are sentences, but for them being on the topic of the
# document is no answer, so that score is lowered. Such a score can make a sentence acceptable;
# it is capped, so that it does not pass a sentence that answers by itself.
TITLED_DISCOUNT = 4.0
TITLED_CAP = 1.0
# No sentence needs that help when one scores at least this much by itself.
CONVINCING = 2.0


_YES_NO_RE = re.compile(
    r"^(?:(?:if|when|under|in|for)\b[^?]*,\s*)?(?:is|are|was|were|do|does|did|can|could|may|must|"
    r"should|shall|will|would|has|have)\b",
    re.IGNORECASE,
)
_ASKS_CLASS_RE = re.compile(
    r"\b(?:which|what)\b[^?]{0,40}\bclass(?:es|ification)?\b", re.IGNORECASE
)
_CLASS_RE = re.compile(r"\b[Cc]lass(?:es)?\s+(?:I{1,3}[abmrs]{0,2}|IV|[A-D])\b|\bsame class\b")
# Numeric questions, and the words of one that do not name its subject.
_NUMERIC_KINDS = frozenset({"amount", "count", "duration", "percentage"})
_NO_SUBJECT = frozenset(
    {
        "average", "become", "current", "exact", "last", "maximum", "minimum", "normal", "remain",
        "stay", "take", "total", "typical", "usual",
    }
)  # fmt: skip
_DO_SUPPORT = frozenset({"do", "does", "did"})
# "... cost for a motorcycle?" ends in a noun, "... does the SX-5 accept?" in the verb.
_BEFORE_NOUN = frozenset(
    {"a", "an", "the", "per", "for", "in", "of", "on", "at", "to", "by", "from", "with", "each"}
)
_COMPOUND_RE = re.compile(r"[^\W_]+(?:-[^\W_]+)+")
_WITHIN_TIME_RE = re.compile(r"\bwithin (?:what|which) (?:time|period|timeframe|deadline)\b", re.I)
_FEE_RE = re.compile(
    r"\b(?:what|which|how (?:much|high))\b[^?]{0,30}\b(?:fees?|prices?|costs?|budget|salary)\b",
    re.I,
)
_MEASURE_RE = re.compile(
    r"\b(?:what|which)\b[^?]{0,40}\b(?:scores?|accuracy|sensitivity|specificity|temperature|"
    r"concentration|hardness|pressure|voltage|frequency|capacity|weight|speed)\b",
    re.IGNORECASE,
)
# "When was it published?" asks for a date; "When will it be revised?" for one to come.
_WHEN_WAS_RE = re.compile(r"^when\s+(?:was|were|did)\b", re.IGNORECASE)
_WHEN_WILL_RE = re.compile(r"^when\s+will\b", re.IGNORECASE)
_TO_COME_RE = re.compile(
    r"\b(?:will|shall|is to|are to|planned|scheduled|expected|due|from|until|by|as of)\b",
    re.IGNORECASE,
)
# Acts that differ in law and in quality systems, however alike they sound.
_ACTS: dict[str, re.Pattern[str]] = {
    act: re.compile(rf"\b(?:{forms})\w*", re.IGNORECASE)
    for act, forms in {
        "accept": "accept",
        "approve": "approv",
        "authorise": "authoris|authoriz",
        "certify": "certif",
        "designate": "designat",
        "validate": "validat",
        "verify": "verif",
    }.items()
}
_REQUIRED_KINDS = frozenset({"percentage", "duration"})
# A sentence that starts like this is about what the sentence before it says.
_CONTINUES_RE = re.compile(
    r"^(?:(?:This|These|Those|Such|They)\b|It (?!is\b|must\b|should be noted\b)|"
    r"(?:However|Therefore|Otherwise|In (?:this|that|such|these|those) cases?)\b)"
)


@dataclass(frozen=True, slots=True)
class _Candidate:
    source: int
    index: int
    # The sentences it cannot be read without: the introduction of its list, or the sentence a
    # "This ..." or "However, ..." refers to.
    intro: tuple[int, ...]
    scored_text: str
    fragment: bool = False


def sigmoid(value: float) -> float:
    return 1.0 / (1.0 + math.exp(-value))


def missing_identifiers(question: str, titles: Sequence[str], bodies: Sequence[str]) -> list[str]:
    """Specific names the question asks about that no passage mentions: words with digits
    ("C1007" is matched as in v4) and acronyms written in capitals. The clause that names the
    source ("Under MDCG 2019-16, ...") is not asked about: passages rarely repeat the number of
    their own document, and which documents are searched is decided by the scope."""
    question = CONTEXT_RE.sub("", " ".join(question.split()), count=1)
    relevance = question_relevance(question, titles, bodies, version="v4")
    acronyms = {word.casefold() for word in _ACRONYM_RE.findall(question)}
    return [
        word
        for word in relevance.unmatched
        if any(char.isdigit() for char in word) or word in acronyms
    ]


def _intro_before(sentences: Sequence[str], index: int) -> int | None:
    """The index of the sentence ending in ":" that introduces the list item ``index``; the walk
    back stops at running text."""
    for back in range(index - 1, max(-1, index - 1 - LIST_LOOKBACK), -1):
        candidate = sentences[back].rstrip()
        if candidate.endswith(":"):
            return back
        if not (
            _BULLET_START_RE.match(candidate)
            or candidate.endswith((";", ","))
            or is_footnote(candidate)
            or next_in_numbered_list(sentences[back - 1] if back else "", candidate)
        ):
            return None
    return None


def list_intro(sentences: Sequence[str], index: int) -> tuple[int, ...]:
    """The sentences that say what the list item ``sentences[index]`` is: the line that
    introduces the list and, when that line is bare ("Examples:"), what stands above it. Empty
    when the sentence is not a list item. Items are bullets or end in ";" or ","."""
    text = sentences[index].rstrip()
    previous = sentences[index - 1].rstrip() if index else ""
    if not (
        _BULLET_START_RE.match(text)
        or text.endswith((";", ","))
        or previous.endswith(":")
        or (index and next_in_numbered_list(previous, text))
    ):
        return ()
    inner = _intro_before(sentences, index)
    if inner is None:
        return ()
    if inner and len(content_tokens(sentences[inner])) <= BARE_INTRO_WORDS:
        outer = _intro_before(sentences, inner)
        if outer is not None:
            return (outer, inner)
        if not is_list_item(sentences[inner - 1]):
            return (inner - 1, inner)
    if inner and is_list_item(sentences[inner]):
        # A list within a list: "new user interface, such as:" below "Significant change:".
        return (*list_intro(sentences, inner), inner)
    return (inner,)


def is_title(text: str, titles: Sequence[str]) -> bool:
    """A line made of the words of a document title: a cover page or a running header."""
    words = set(tokenize(text))
    return any(words and len(words & set(tokenize(title))) >= 0.7 * len(words) for title in titles)


def is_fragment(text: str) -> bool:
    """A heading or a cut-off line rather than a statement."""
    return not text.rstrip().endswith(_TERMINAL)


def _carried_items(sentences: Sequence[str], following: Sequence[int], limit: int) -> list[int]:
    """The items of a list from ``following`` on, up to ``limit`` characters."""
    carried: list[int] = []
    size = 0
    for i in following[:CARRY_ITEMS]:
        if size + len(sentences[i]) > limit and carried:
            break
        carried.append(i)
        size += len(sentences[i])
        following_item = i + 1 < len(sentences) and next_in_numbered_list(
            sentences[i], sentences[i + 1]
        )
        if (
            not sentences[i].rstrip().endswith((";", ",", ":"))
            and len(carried) > 1
            and not following_item
        ):
            break
    return carried


def _carried(sentences: Sequence[str], index: int, limit: int = LIST_MAX_CHARS) -> list[int]:
    """The sentences after ``index`` that belong with it: the items of the list it introduces,
    or a sentence that limits what it says."""
    following = [
        i for i in range(index + 1, len(sentences)) if not looks_like_instruction(sentences[i])
    ]
    after_notes = [i for i in following if not is_footnote(sentences[i])]
    goes_on = (
        sentences[index].rstrip().endswith(";")
        and not _BULLET_START_RE.match(sentences[index])  # not an item itself
        and bool(after_notes)
    )
    if goes_on and is_list_item(sentences[after_notes[0]]):
        # "a) Eliminate ...;" at the foot of a page: the items b), c) follow the footnotes.
        items: list[int] = []
        size = 0
        for i in after_notes:
            size += len(sentences[i])
            if not is_list_item(sentences[i]) or (size > limit and items):
                break
            items.append(i)
            if not sentences[i].rstrip().endswith((";", ",")):
                break  # the last item
        return items
    if sentences[index].rstrip().endswith(":"):
        return _carried_items(sentences, following, limit)
    if following and _REFERS_BACK_RE.match(sentences[following[0]].strip()):
        # "This includes for example:" + its items: what the statement covers.
        return [following[0], *_carried(sentences, following[0], limit)]
    if following:
        text = sentences[following[0]]
        if _CONDITION_RE.match(text.lstrip()) or (
            len(text) <= QUALIFIER_MAX_CHARS
            and _QUALIFIER_RE.search(text)
            and not _BULLET_START_RE.match(text)
        ):
            return following[:1]
    return []


def _whole_list(
    sentences: Sequence[str], index: int, intro: Sequence[int], limit: int = LIST_MAX_CHARS
) -> list[int]:
    """The items around ``index`` in its list, as many as fit: first the items before it, back to
    the introduction, then the items after it. The list ends at a sentence that is no item and
    introduces something else ("... with regards to:"); the footnotes of a page between two items
    are stepped over and not quoted."""

    def continues(last: int, following: int) -> bool:
        text, previous = sentences[following], sentences[last].rstrip()
        if is_list_item(text) or next_in_numbered_list(previous, text):
            return True
        if text.rstrip().endswith(":"):
            return False  # a new statement that introduces a list of its own
        return previous.endswith((";", ",", " and", " or"))

    first = last = index
    size = len(sentences[index])
    skipped: set[int] = set()
    while first > 0:
        before = first - 1
        notes = []
        while before > 0 and before not in intro and is_footnote(sentences[before]):
            notes.append(before)
            before -= 1
        if before in intro or not (
            is_list_item(sentences[before])
            or next_in_numbered_list(sentences[before], sentences[first])
        ):
            break
        size += len(sentences[before])
        if size > limit:
            break
        skipped.update(notes)
        first = before
    while last + 1 < len(sentences):
        following = last + 1
        notes = []
        while following < len(sentences) - 1 and is_footnote(sentences[following]):
            notes.append(following)
            following += 1
        if continues(last, following):
            added = [following]
        else:
            # A numbered step can run over more than one sentence ("... If it is not, proceed
            # to step 3."): the sentences up to the next number in sequence belong to it.
            numbered = max(
                (i for i in range(first, last + 1) if item_number(sentences[i]) is not None),
                default=None,
            )
            ahead = [
                j
                for j in range(following, min(following + STEP_SENTENCES, len(sentences) - 1))
                if numbered is not None
                and next_in_numbered_list(sentences[numbered], sentences[j + 1])
            ]
            if not ahead:
                break
            added = list(range(following, ahead[0] + 2))
        size += sum(len(sentences[i]) for i in added)
        if size > limit:
            break
        skipped.update(notes)
        last = added[-1]
    return [
        i
        for i in range(first, last + 1)
        if i not in skipped and not looks_like_instruction(sentences[i])
    ]


def asked_value(part: str) -> str | None:
    """The kind of value only whose statement can answer the part, if it asks for one."""
    if _ASKS_CLASS_RE.search(part):
        return "class"
    if _WITHIN_TIME_RE.search(part):
        return "duration"
    if _FEE_RE.search(part):
        return "amount"
    if _MEASURE_RE.search(part):
        return "measure"
    if _WHEN_WAS_RE.match(part):
        return "date"
    if _WHEN_WILL_RE.match(part):
        return "date_to_come"
    answer_type = expected_answer_type(part)
    return answer_type if answer_type in _REQUIRED_KINDS else None


def other_act(question: str, quoted: str) -> tuple[str, str] | None:
    """(asked act, stated act) when the question asks about one act ("certify") and the quoted
    text only speaks of another ("validated"): not the same thing in a regulated field."""
    asked = [act for act, pattern in _ACTS.items() if pattern.search(question)]
    stated = [act for act, pattern in _ACTS.items() if pattern.search(quoted)]
    if not asked or not stated or any(act in stated for act in asked):
        return None
    return asked[0], stated[0]


def states_value(kind: str, text: str) -> bool:
    if kind == "date_to_come":
        return states_value("date", text) and bool(_TO_COME_RE.search(text))
    if kind == "class":
        return bool(_CLASS_RE.search(text))
    if kind == "measure":
        return any(
            quantity.kind not in ("date", "year", "time_of_day", "money", "duration")
            for quantity in read_quantities(text).quantities
        )
    return gives_value(text, kind)  # type: ignore[arg-type]


def unnamed_subject(part: str, titles: Sequence[str], bodies: Sequence[str]) -> list[str]:
    """Words that say what an asked amount, number, duration or percentage is of and that no
    passage mentions. A figure is easily given for the wrong thing, and reads as an answer."""
    if expected_answer_type(part) not in _NUMERIC_KINDS and asked_value(part) != "measure":
        return []
    missing = question_relevance(part, titles, bodies, version="v4").unmatched
    # "What voltage range does the SX-5 accept?": the closing verb is how the passages may put
    # it in other words, not what the figure is of.
    words = tokenize(part)
    ends_in_verb = _DO_SUPPORT & set(words) and not _BEFORE_NOUN & set(words[-2:-1])
    verb = set(content_tokens(words[-1])) if ends_in_verb else set()
    return [word for word in missing if word not in _NO_SUBJECT and word not in verb]


def _written_out(text: str, long_forms: dict[str, str]) -> str:
    for short, long in long_forms.items():
        if long.casefold() not in text.casefold():
            text = re.sub(rf"\b{short}\b", f"{long} ({short})", text, count=1)
    return text


def _quote(
    sentences: Sequence[str], candidate: _Candidate, part: str, limit: int = LIST_MAX_CHARS
) -> list[int] | None:
    """The sentences to quote for a chosen candidate, in reading order; None when the part asks
    for a value that neither it nor the sentences right after it give."""
    chosen = {candidate.index}
    here = candidate.index
    in_list = (
        bool(list_intro(sentences, here))
        or is_list_item(sentences[here])
        or (here > 0 and next_in_numbered_list(sentences[here - 1], sentences[here]))
        or (
            here + 1 < len(sentences)
            and next_in_numbered_list(sentences[here], sentences[here + 1])
        )
    )
    if in_list and not _YES_NO_RE.match(part):
        chosen.update(_whole_list(sentences, candidate.index, candidate.intro, limit))
    chosen.update(candidate.intro)
    chosen.update(_carried(sentences, max(chosen), limit))
    kind = asked_value(part)
    if kind is not None:
        size = 0
        after = max(chosen) + 1
        for i in range(after, after + VALUE_LOOKAHEAD + 1):
            if states_value(kind, " ".join(sentences[j] for j in sorted(chosen))):
                break
            if i == after + VALUE_LOOKAHEAD or i >= len(sentences):
                return None
            size += len(sentences[i])
            if size > VALUE_MAX_CHARS or looks_like_instruction(sentences[i]):
                return None
            chosen.add(i)
    return sorted(chosen)


def _repeats(
    first: tuple[int, list[int]], second: tuple[int, list[int]], split: Sequence[Sequence[str]]
) -> bool:
    """Two editions of a document say the same: the second adds nothing to the answer. A changed
    figure does."""
    if first[0] == second[0]:
        return False
    a, b = (" ".join(split[source][i] for i in indices) for source, indices in (first, second))
    return same_statement(a, b)


def _context(sentences: Sequence[str], index: int) -> tuple[int, ...]:
    """The sentences a statement cannot be read without: the introduction of its list, or the
    sentence before it when it refers back."""
    intro = list_intro(sentences, index)
    if intro or not index or not _CONTINUES_RE.match(sentences[index]):
        return intro
    before = sentences[index - 1]
    readable = len(tokenize(before)) >= MIN_ANSWER_WORDS and not looks_like_instruction(before)
    return (index - 1,) if readable and not before.rstrip().endswith("?") else ()


_SIMILAR_RE = re.compile(
    r"^(?:for [^,:]{1,40}, )?(?:an? |the )?(?:similar|same|comparable|analogous) "
    r"(?:approach|principles?|order|rules?|procedure|steps?)\b|^(?:similarly|likewise|in the same "
    r"way)\b",
    re.IGNORECASE,
)


def _with_antecedent(sentences: Sequence[str], first: int, text: str) -> str:
    """``text`` (starting at sentence ``first``) with the sentence it refers back to, when it
    opens with "a similar approach", "the same principles", "likewise" and the like."""
    if not first or not _SIMILAR_RE.match(sentences[first].lstrip()):
        return text
    before = first - 1
    if is_list_item(sentences[before]) and (intro := list_intro(sentences, before)):
        before = intro[0]  # the list above: what it is a list of
    return f"{sentences[before]} {text}"


def _candidates(split: Sequence[Sequence[str]], titles: Sequence[str]) -> list[_Candidate]:
    found: list[_Candidate] = []
    seen: set[str] = set()
    everything = [text for sentences in split for text in sentences]
    # A term in every other sentence (what the documents are about) tells none of them apart,
    # and writing it out everywhere only buries what each sentence says.
    long_forms = {
        short: long
        for short, long in abbreviations("\n".join(everything)).items()
        if sum(short in text for text in everything) <= COMMON_TERM_SHARE * len(everything)
    }
    for source, sentences in enumerate(split):
        for index, sentence in enumerate(sentences):
            if (
                looks_like_instruction(sentence)
                or sentence.rstrip().endswith("?")
                or is_title(sentence, titles)
            ):
                continue
            intro = _context(sentences, index)
            text = " ".join([*(sentences[i] for i in intro), sentence])
            # "For security, a similar approach can be taken:" says what it is about only with
            # the sentence it refers to ("... in the following order of priority:"); the
            # scorer sees both, the answer quotes what it quoted before.
            scored = _with_antecedent(sentences, intro[0] if intro else index, text)
            # A list item ("the incident date;") may be short: its introduction completes it.
            if answer_words(text) < MIN_ANSWER_WORDS:
                continue
            # Overlapping chunks hold the same sentence twice.
            if text.casefold() in seen:
                continue
            seen.add(text.casefold())
            found.append(
                _Candidate(
                    source,
                    index,
                    intro,
                    _written_out(scored, long_forms),
                    is_fragment(sentence),
                )
            )
    return found


NOT_ANSWERED = "The sources do not appear to answer this question."


def _refusal(reason: str, missing: Sequence[str] = ()) -> SemanticAnswer:
    return SemanticAnswer(f"{ABSTAIN_MARKER}: {reason}", missing=tuple(missing))


def words_as_asked(question: str, stems: Sequence[str]) -> list[str]:
    """The words of the question the stems come from."""
    by_stem = {stem: word for word in tokenize(question) for stem in content_tokens(word)}
    for compound in _COMPOUND_RE.findall(question):  # "e-books", not "e"
        by_stem.update((stem, compound) for stem in content_tokens(compound))
    return [by_stem.get(stem, stem) for stem in stems]


@dataclass(frozen=True, slots=True)
class SemanticAnswer:
    text: str
    # Parts of the question no passage answers, when others were answered.
    unanswered: tuple[str, ...] = ()
    # For a refusal: words of the question whose absence from the passages is the reason.
    missing: tuple[str, ...] = ()


def compose_semantic(
    question: str,
    sources: Sequence[tuple[str, str]],
    titles: Sequence[str],
    scorer: SentenceScorer,
    *,
    min_answer_score: float,
    statements_per_part: int = STATEMENTS_PER_PART,
    close_margin: float = 0.5,
    list_max_chars: int = LIST_MAX_CHARS,
) -> SemanticAnswer:
    if not question.strip() or not sources:
        return _refusal("No relevant sources were provided for this question.")
    missing = missing_identifiers(question, titles, [body for _, body in sources])
    if missing:
        named = ", ".join(f'"{word}"' for word in missing)
        return _refusal(
            f"The sources do not mention {named}, which the question asks about.", missing
        )

    split = [split_sentences(body) for _, body in sources]
    candidates = _candidates(split, titles)
    if not candidates:
        return _refusal(NOT_ANSWERED)

    topic = without_references(question, titles)
    texts = [candidate.scored_text for candidate in candidates]
    titled = (
        [f"{titles[c.source]}\n{c.scored_text}" for c in candidates]
        if len(titles) == len(sources)
        else []
    )
    discounts = [
        0.0 if c.intro or is_list_item(split[c.source][c.index]) else TITLED_DISCOUNT
        for c in candidates
    ]
    quoted: list[tuple[int, list[int]]] = []
    used: set[tuple[int, int]] = set()
    unanswered: list[str] = []
    unnamed: list[str] = []
    bodies = [body for _, body in sources]
    passages = (
        [f"{title}\n{body}" for title, body in zip(titles, bodies, strict=True)]
        if len(titles) == len(bodies)
        else bodies
    )
    for number, part in enumerate(question_parts(topic)):
        if subject := unnamed_subject(part, titles, bodies):
            unnamed.extend(subject)
            unanswered.append(part)
            continue
        asked = topic if number and REFERS_BACK_RE.search(part) else part
        raw = scorer(asked, texts)
        if titled and max(raw) < CONVINCING:
            raw = [
                max(alone, min(TITLED_CAP, with_title - discount))
                for alone, with_title, discount in zip(
                    raw, scorer(asked, titled), discounts, strict=True
                )
            ]
        scores = [
            sigmoid(value) - (FRAGMENT_PENALTY if candidate.fragment else 0.0)
            for value, candidate in zip(raw, candidates, strict=True)
        ]
        fit = scorer(asked, passages)
        behind = [PASSAGE_WEIGHT * (max(fit) - value) for value in fit]
        rank = [
            sigmoid(value - behind[candidate.source])
            - (FRAGMENT_PENALTY if candidate.fragment else 0.0)
            for value, candidate in zip(raw, candidates, strict=True)
        ]
        best: float | None = None
        taken = 0
        for i in sorted(range(len(candidates)), key=lambda i: (-rank[i], i)):
            if taken >= statements_per_part:
                break
            if scores[i] < min_answer_score:
                continue
            if best is not None and rank[i] < best - close_margin:
                break
            candidate = candidates[i]
            if candidate.fragment and taken:
                continue  # a heading is no second statement
            if (candidate.source, candidate.index) in used:
                continue
            indices = _quote(split[candidate.source], candidate, part, list_max_chars)
            if indices is None:
                continue
            if taken and _repeats(quoted[-1], (candidate.source, indices), split):
                continue
            best = rank[i] if best is None else best
            taken += 1
            quoted.append((candidate.source, indices))
            used.update((candidate.source, index) for index in indices)
        if not taken:
            unanswered.append(part)
    if not quoted:
        if unnamed:
            absent = list(dict.fromkeys(words_as_asked(question, unnamed)))
            named = ", ".join(f'"{word}"' for word in absent)
            return _refusal(
                f"The sources do not mention {named}, which the figure asked for is about.", absent
            )
        return _refusal(NOT_ANSWERED)

    parts: list[str] = []
    seen: set[str] = set()
    for source, indices in quoted:
        label = sources[source][0]
        for index in indices:
            text = split[source][index]
            key = text.casefold()
            if key in seen:
                continue
            seen.add(key)
            body = text.rstrip()
            ending = body[-1] if body and body[-1] in ".!?" else "."
            body = body[:-1] if body and body[-1] in ".!?" else body
            parts.append(f"{body} [{label}]{ending}")
    return SemanticAnswer(" ".join(parts), tuple(unanswered))
