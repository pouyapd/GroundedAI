"""Separates *where* a question asks to look from *what* it asks.

"Under MDCG 2020-3 Rev.1, is a reduction of battery operating time a significant change?" names
a document and asks about battery operating time. Passages hardly ever repeat the number of the
document they are in, except its title page and the paragraphs about its scope and revisions.
When the number is left in the text that is searched and scored, those pages rank first and the
passage that answers the question is missed. The reference says which document to look in; only
the rest of the question is matched against passages.

Only references to documents that are actually searched are taken out, recognised by the
designation their title starts with ("MDCG 2019-11 Rev.1: Guidance on ..."). A number that is
part of the question ("Regulation (EU) 2017/745", "code C1007") is left alone.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

# "MDCG 2019-11 Rev.1: ...", "IEC 62304:2006 ...", "SP 800-63B, ...": a short prefix of words
# that start with a capital, then a number, at the start of a title.
_DESIGNATION_RE = re.compile(
    r"^(?P<prefix>(?:[A-Z][A-Za-z]{0,11}[ ]){1,3})(?P<number>\d[\dA-Za-z]*(?:[-/.]\d[\dA-Za-z]*)*)"
)
_REVISION = r"(?:,?\s*\(?(?:rev|revision|version|v)\.?\s*\d+(?:\.\d+)*\)?)?"
_PREPOSITION = (
    r"(?:according to|as per|pursuant to|based on|under|within|in|per|of|by|from|following)"
)


def designation(title: str) -> str | None:
    """The document number a title starts with ("MDCG 2019-11"), without its revision."""
    match = _DESIGNATION_RE.match(" ".join(title.split()))
    return f"{match['prefix'].strip()} {match['number']}" if match else None


def _reference_pattern(titles: Iterable[str]) -> str | None:
    names = {name for title in titles if (name := designation(title))}
    if not names:
        return None
    alternatives = []
    for name in sorted(names, key=lambda item: (-len(item), item)):
        words = [re.escape(word).replace(r"\-", "[-\u2010\u2011\u2013]") for word in name.split()]
        alternatives.append(r"\s+".join(words))
    return rf"\b(?:{'|'.join(alternatives)})(?![-/]?\d){_REVISION}"


def without_references(question: str, titles: Iterable[str]) -> str:
    """The question without the numbers of the searched documents; unchanged when it names none
    (or consists of nothing else)."""
    question = " ".join(question.split())
    reference = _reference_pattern(titles)
    if reference is None or not re.search(reference, question, re.IGNORECASE):
        return question
    text = question
    # "Under X, ...", "... according to X?": the whole clause goes.
    text = re.sub(
        rf"\b{_PREPOSITION}\s+{reference}(?:\s+and\s+{reference})*(?=\s*(?:[,?.;:]|$))",
        "",
        text,
        flags=re.IGNORECASE,
    )
    # "Under X Rule 11, ..." keeps the rule; "the X annex" its noun; "X says ..." a subject.
    text = re.sub(rf"\b({_PREPOSITION})\s+{reference}(?=\s+(?-i:[A-Z]))", r"\1", text, flags=re.I)
    text = re.sub(rf"\b(the|an?)\s+{reference}(?=\s+\w)", r"\1", text, flags=re.IGNORECASE)
    text = re.sub(reference, "the document", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+([,?.;:])", r"\1", text)
    text = re.sub(r",+(?=[?.;:,])", "", text)
    text = re.sub(r"^[\s,;:.]+", "", " ".join(text.split()))
    if len(re.findall(r"\w+", text)) < 3:
        return question
    return text[0].upper() + text[1:]
