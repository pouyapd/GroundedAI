"""Numbers that say where a text is, or which text is meant, and not how much of something.

"Article 120(3c)", "Rules 3 to 5", "3.3. Software driving ...", "Regulation (EU) 2017/745" and
"ISO 13485" contain numbers, and none of them is a limit, a class or an amount. The disagreement
check must not report "Article 120" against "Rule 22" as two different values, and the edition
comparison must not list a regulation's number among the figures that changed.

The patterns are narrow on purpose: a number that could be an amount ("Section 3 and 15
visitors", "at this point 15 patients") is never a reference, because a hidden change of a limit
is worse than a reference shown as a figure.
"""

from __future__ import annotations

import re

# A number with its letters and sub-points: "120(3c)", "4.2.1", "5a". Atomic, so "15 visitors"
# is not read as "1" and a rest.
_NUMBER = r"(?>\d[\w.]*)(?:\(\w{1,4}\))*(?!\s*[%°€$£])"
# Words that introduce a reference whatever follows, and words that also occur before amounts.
_PLACE = (
    r"art(?:icle|s)?|annex(?:es)?|rule|sub-?rule|section|sect|chapter|appendix|paragraph|para|"
    r"recital|footnote|clause"
)
_PERHAPS_PLACE = r"point|part|step|note|table|figure|fig|page|pp?|chart|version|revision|rev"
_FOLLOWS_A_REFERENCE = r"of|and|or|to|in|on|is|are|for|above|below|applies|shows|shall|may"
_NOT_AN_AMOUNT = rf"(?!\s+(?!(?:{_FOLLOWS_A_REFERENCE})\b)[a-z])"
_UNIT_NEXT = (
    r"(?!\s*-?\s*(?:percent|per cent|seconds?|minutes?|hours?|days?|weeks?|months?|years?|"
    r"mm|cm|m|km|g|kg|mg|ml|l|V|W|kW|A|mA|Hz|kHz|MHz|dB|bar|Pa|kPa)\b)"
)
_PLACE_RE = re.compile(
    rf"(?:\b(?:{_PLACE})s?\b\.?\s*|§+\s*)(?:no\.?\s*)?{_NUMBER}{_UNIT_NEXT}"
    rf"(?:\s*(?:,|-|–|and|or|to)\s*{_NUMBER}{_NOT_AN_AMOUNT})*"
    rf"|\b(?:{_PERHAPS_PLACE})s?\b\.?\s*(?:no\.?\s*)?{_NUMBER}{_NOT_AN_AMOUNT}",
    re.IGNORECASE,
)
# An act or a standard: "2017/745", "93/42/EEC", "ISO 13485:2016", "MDCG 2019-11".
_NAMED_TEXT_RE = re.compile(
    r"\b(?:19|20)\d{2}/\d{2,4}\b|\b\d{2,4}/\d{1,4}/E[A-Z]{1,2}\b"
    r"|\b(?:ISO|IEC|EN|DIN|ASTM|MDCG|MEDDEV|IMDRF|NIST|SP|RFC|FIPS)"
    r"(?:[ /-](?:ISO|IEC|EN|TR|TS|SP))*"
    r"[ -]?\d[\d.:/-]*"
)
# "3.3. 'Software driving ...", "29 Specific rules ...", "(1)": a heading, footnote or list mark.
OPENING_LABEL_RE = re.compile(r"\(\d{1,2}\)|^\W*[A-Z]?\d{1,3}(?:\.\d+)*\.?\s+(?=[‘“'\"(]?[A-Z])")
# A footnote mark the text extraction glued to a word or a stop: "devices.10 The ...".
GLUED_MARK_RE = re.compile(
    r"(?<=[A-Za-z;)\]’”])\d{1,3}\b|(?<=[A-Za-z)\]][.,;])\d{1,3}(?![\d.,]*\d)"
)


def reference_spans(text: str) -> list[tuple[int, int]]:
    """Where ``text`` names a place in a document, an act or a standard."""
    return [m.span() for pattern in (_PLACE_RE, _NAMED_TEXT_RE) for m in pattern.finditer(text)]


def label_spans(text: str) -> list[tuple[int, int]]:
    """Where a sentence has the number of its heading, footnote or list item."""
    return [
        m.span() for pattern in (OPENING_LABEL_RE, GLUED_MARK_RE) for m in pattern.finditer(text)
    ]


def without_references(text: str) -> tuple[str, frozenset[str]]:
    """``text`` with its references blanked out, and the references, for comparing both apart."""
    kept = list(text)
    found = set()
    for start, end in reference_spans(text):
        found.add(re.sub(r"\s+", " ", text[start:end]).casefold().strip(" .,"))
        kept[start:end] = " " * (end - start)
    return "".join(kept), frozenset(found)
