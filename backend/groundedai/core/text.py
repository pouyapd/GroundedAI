"""Small, dependency-free text utilities shared by retrieval, generation and evaluation.

These helpers are deliberately simple and deterministic. They are used for
the hashing test embedder, the extractive demo generator, the lexical
support heuristic and evaluation matching, so all of them must agree on how
text is tokenised.
"""

from __future__ import annotations

import re
import unicodedata

WORD_RE = re.compile(r"[^\W_]+", re.UNICODE)
NUMBER_RE = re.compile(r"(?<![\w.])\d+(?:[.,]\d+)*(?![\w])")
_WS_RE = re.compile(r"\s+")
# Sentence boundary: end punctuation followed by whitespace and an uppercase
# letter, digit, quote or bracket; or a blank line / bullet line break.
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[\"'“(\[A-Z0-9])")
# Blocks: paragraphs and list items. A list item up to BULLET_ITEM_MAX_CHARS stays one unit
# ("IEC 62443-4-1 Security for ... systems. Part 4-1: Secure product development ..."), so a
# quote does not lose the name the item is about.
_BLOCK_SPLIT_RE = re.compile(r"\n\s*\n|\n(?=\s*[-*•]\s)")
_BULLET_RE = re.compile(r"\s*(?:[-*•]|\d{1,2}[.)])\s")
# A numbered list item on its own line ("take into account:\n1. Security incidents ...\n2. ...")
# starts a block like a bullet. Without this the number ended the line before ("take into
# account: 1."), so the introduction lost its colon and each item its number.
# A list number left alone by the sentence split ("3." before "Changes in ...") belongs to the
# text after it.
_LONE_ITEM_NUMBER_RE = re.compile(r"^\d{1,2}[.)]$")
_NUMBERED_ITEM_RE = re.compile(r"\n(?=[ \t]*\d{1,2}[.)][ \t]+[\"'“(\[A-Za-z])")
BULLET_ITEM_MAX_CHARS = 300
_ITEM_END_RE = re.compile(r"(?<=[.!?;])\n(?=[A-Z])")
# Abbreviations after which a full stop does not end the sentence ("i.e. 26 May 2021").
_ABBREVIATION_END_RE = re.compile(
    r"(?:\b(?i:i\.e|e\.g|cf|vs|viz|approx|incl|resp)\.|"
    r"\b(?:U\.S|U\.K|U\.N)\.|"
    r"\b(?:No|Nos|Art|Arts|Fig|Figs|Ref|Vol|Ch|Sect|para|paras|pp|Rev)\.)$"
)
# A heading on its own line (as PDF text keeps section titles): short, capitalised, without
# sentence punctuation, followed by a line that starts a sentence. Wrapped lines of running
# text are longer or end in a connecting word, and stay in their sentence. A section number
# ("4.1", "4.1.", "d)") may come first.
_HEADING_LINE_RE = re.compile(
    r"(?m)^((?:(?:\d{1,2}(?:\.\d{1,2}){0,3}\.?|[a-z]\))\s+)?"
    r"[A-Z][^\n.!?;:,]{0,58}[^\s.!?;:,])\n(?=[\"'“(\[]?[A-Z0-9])"
)
_HEADING_MAX_WORDS = 8
# "As set out in Article" / "7 of MDR": the line ends in a reference and the next one has its
# number, so the line is not a heading.
_REFERENCE_WORD_RE = re.compile(
    r"\s(?:art(?:icle)?|annex|appendix|chapter|clause|directive|figure|paragraph|point|recital|"
    r"regulation|rule|section|step|table)(?:s|es)?$",
    re.IGNORECASE,
)
_REFERENCE_NUMBER_RE = re.compile(r"\(?(?:\d|[IVXL]+\b|[A-Z]\b|EU\b|EC\b)")
_CONNECTING_WORDS = frozenset(
    [
        "a",
        "an",
        "and",
        "as",
        "at",
        "by",
        "for",
        "from",
        "in",
        "into",
        "of",
        "on",
        "or",
        "per",
        "than",
        "that",
        "the",
        "to",
        "via",
        "with",
        # Prepositions, modal verbs and determiners: a line ending in one runs on (QA-005).
        "within",
        "under",
        "after",
        "before",
        "between",
        "during",
        "including",
        "without",
        "shall",
        "should",
        "must",
        "may",
        "can",
        "is",
        "are",
        "be",
        "not",
        "which",
        "who",
        "its",
        "their",
        "this",
        "these",
        "such",
        "any",
        "all",
        "each",
    ]
)

_STOPWORD_TEXT = """
a about above after again against all am an and any are as at be because been before being
below between both but by can could did do does doing down during each few for from further
had has have having he her here hers herself him himself his how i if in into is it its itself
just me more most my myself no nor not now of off on once only or other our ours ourselves out
over own same she should so some such than that the their theirs them themselves then there
these they this those through to too under until up very was we were what when where which
while who whom why will with would you your yours yourself yourselves also may must shall
per via etc please tell give list explain describe according document documents
"""
STOPWORDS: frozenset[str] = frozenset(_STOPWORD_TEXT.split())


def normalize_whitespace(text: str) -> str:
    return _WS_RE.sub(" ", text).strip()


def clean_extracted_text(text: str) -> str:
    """Normalise text extracted from files without changing its meaning.

    Removes NUL and other control characters (except newlines and tabs),
    applies Unicode NFC normalisation and normalises line endings.
    """
    text = unicodedata.normalize("NFC", text)
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch)[0] != "C")
    # Collapse runs of spaces/tabs but keep paragraph structure.
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def tokenize(text: str) -> list[str]:
    return [token.lower() for token in WORD_RE.findall(text)]


def light_stem(token: str) -> str:
    """A tiny suffix stripper; applied identically to queries and passages."""
    if len(token) <= 3 or token.isdigit():
        return token
    if token.endswith("ies") and len(token) > 4:
        return token[:-3] + "y"
    if token.endswith("sses"):
        return token[:-2]
    if token.endswith("ing") and len(token) > 5:
        return token[:-3]
    if token.endswith("ed") and len(token) > 4:
        return token[:-2]
    if token.endswith("s") and not token.endswith(("ss", "us", "is")):
        return token[:-1]
    return token


def content_tokens(text: str) -> list[str]:
    """Lower-cased, stop-word-free, lightly stemmed tokens."""
    return [light_stem(token) for token in tokenize(text) if token not in STOPWORDS]


def _heading_break(match: re.Match[str]) -> str:
    line = match.group(1)
    words = line.split()
    if len(words) > _HEADING_MAX_WORDS or words[-1].lower() in _CONNECTING_WORDS:
        return match.group(0)
    if _REFERENCE_WORD_RE.search(line) and _REFERENCE_NUMBER_RE.match(match.string, match.end()):
        return match.group(0)
    if not line[0].isupper():
        # A numbered heading also ends what came before it (a link, a table row).
        return "\n\n" + line + "\n\n"
    return line + "\n\n"


_LEADING_SECTION_NUMBER_RE = re.compile(
    r"^\s*(?:\d{1,2}(?:\.\d{1,2})*[.)]|\d{1,2}(?:\.\d{1,2})+)\s+"
)


def answer_words(sentence: str) -> int:
    """The words of a sentence without a leading section or item number, so that a numbered
    heading ("5. Meals and daily allowance") is not long enough to be quoted as an answer."""
    return len(tokenize(_LEADING_SECTION_NUMBER_RE.sub("", sentence, count=1)))


def _item_break(match: re.Match[str]) -> str:
    before = match.string[: match.start()].rsplit("\n", 1)[-1]
    if _REFERENCE_WORD_RE.search(before.rstrip()):
        return match.group(0)  # "... set out in Article\n10. of ..." is one sentence
    return "\n\n"


def split_sentences(text: str) -> list[str]:
    text = _HEADING_LINE_RE.sub(_heading_break, text)
    text = _NUMBERED_ITEM_RE.sub(_item_break, text)
    sentences: list[str] = []
    for block in _BLOCK_SPLIT_RE.split(text):
        pieces: list[str] = []
        if _BULLET_RE.match(block):
            # The item ends where a line ends a sentence and the next one starts a new one;
            # what follows is running text again.
            item, *rest = _ITEM_END_RE.split(block, maxsplit=1)
            if len(item) <= BULLET_ITEM_MAX_CHARS:
                pieces.append(item)
                block = rest[0] if rest else ""
        pieces += _SENTENCE_SPLIT_RE.split(block) if block else []
        merged: list[str] = []
        for piece in (normalize_whitespace(piece) for piece in pieces):
            if not piece:
                continue
            if merged and (
                _ABBREVIATION_END_RE.search(merged[-1]) or _LONE_ITEM_NUMBER_RE.match(merged[-1])
            ):
                merged[-1] = f"{merged[-1]} {piece}"
            else:
                merged.append(piece)
        sentences.extend(merged)
    return sentences


def extract_numbers(text: str) -> list[str]:
    """Numbers in a canonical form (thousands separators removed)."""
    numbers = []
    for match in NUMBER_RE.findall(text):
        value = match
        if re.fullmatch(r"\d{1,3}(,\d{3})+(\.\d+)?", value):
            value = value.replace(",", "")
        numbers.append(value)
    return numbers


def normalize_for_match(text: str) -> str:
    """Case-folded text with collapsed whitespace, used for evaluation matching."""
    return normalize_whitespace(unicodedata.normalize("NFKC", text)).casefold()


def find_normalized_span(haystack: str, needle: str) -> tuple[int, int] | None:
    """Locate ``needle`` in ``haystack`` ignoring case and whitespace differences.

    Returns the ``(start, end)`` character span in the *original* haystack, or
    ``None`` if the needle does not occur.
    """
    norm_chars: list[str] = []
    index_map: list[int] = []
    previous_space = True
    for position, char in enumerate(haystack):
        if char.isspace():
            if previous_space:
                continue
            norm_chars.append(" ")
            index_map.append(position)
            previous_space = True
        else:
            for folded in unicodedata.normalize("NFKC", char).casefold():
                norm_chars.append(folded)
                index_map.append(position)
            previous_space = False
    normalized_haystack = "".join(norm_chars)
    target = normalize_for_match(needle)
    if not target:
        return None
    found = normalized_haystack.find(target)
    if found < 0:
        return None
    start = index_map[found]
    end = index_map[found + len(target) - 1] + 1
    return start, end


_BULLETS = frozenset("•▪◦·")


def find_evidence_span(haystack: str, needle: str) -> tuple[int, int] | None:
    """Locate a reference quote (an evaluation dataset's evidence) in extracted text.

    Like ``find_normalized_span``, and when that fails, also ignoring spaces and list bullets:
    PDF engines differ in the spaces they insert inside words ("t he" against "the") and in
    whether they keep bullets drawn with symbol fonts, and a quote recorded with one engine must
    still locate the same passage in text from another. Only for locating reference evidence;
    answers are still checked with ``find_normalized_span``.
    """
    span = find_normalized_span(haystack, needle)
    if span is not None:
        return span
    chars: list[str] = []
    index_map: list[int] = []
    for position, char in enumerate(haystack):
        if char.isspace() or char in _BULLETS:
            continue
        for folded in unicodedata.normalize("NFKC", char).casefold():
            chars.append(folded)
            index_map.append(position)
    target = "".join(ch for ch in normalize_for_match(needle) if not ch.isspace())
    target = "".join(ch for ch in target if ch not in _BULLETS)
    if not target:
        return None
    found = "".join(chars).find(target)
    if found < 0:
        return None
    return index_map[found], index_map[found + len(target) - 1] + 1


# "Hospital Information Systems (HIS)", "Laboratory Information System (LIS)"
_ABBREVIATION_RE = re.compile(
    r"((?:[A-Z][\w-]*[ ](?:(?:of|and|for|on|the|to|in)[ ])?){1,7})\(([A-Z]{2,8})s?\)"
)


def _spells(letters: str, words: list[str]) -> bool:
    """Whether the words give the abbreviation: each adds its first letter, and may add later
    letters of its own ("Medical Device Software" -> "MDSW"). Small words may add nothing."""
    if not words:
        return not letters
    word = words[0]
    if word[0].islower() and _spells(letters, words[1:]):
        return True
    if not letters or word[0].upper() != letters[0]:
        return False
    rest, position = letters[1:], 1
    while not _spells(rest, words[1:]):
        position = word.upper().find(rest[0], position) + 1 if rest else 0
        if not position:
            return False
        rest = rest[1:]
    return True


def abbreviations(text: str) -> dict[str, str]:
    """Abbreviations the text defines, with the words they stand for: the shortest run of words
    before the bracket that spells the letters."""
    found: dict[str, str] = {}
    for match in _ABBREVIATION_RE.finditer(" ".join(text.split())):
        words = match.group(1).split()
        for start in range(len(words) - 1, -1, -1):
            if words[start][0].isupper() and _spells(match.group(2), words[start:]):
                found.setdefault(match.group(2), " ".join(words[start:]))
                break
    return found
