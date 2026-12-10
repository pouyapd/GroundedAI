"""How a sentence is read for a comparison: its tokens, and what differs between two wordings.

**Tokens.** Case, punctuation, spacing and the forms of quotes and dashes never make two
sentences different. Everything that belongs to a value does, so nothing of it is dropped:
"1.5" is one token and not "15", "-20" keeps its sign, and "≥", "<", "%", "€" and "°" are tokens.
(Until 2026-12-10 only letters and digits were read: "-20 °C" against "20 °C", "≥ 10" against
"≤ 10" and "1.5 ml" against "15 ml" were counted as unchanged sentences.)

**Signals.** What a reviewer should look at first in a changed sentence: figures with their
units, limits ("at least" / "at most"), intervals, obligation words, negations, conditions, who
acts and what they do, device classes, references. A signal is a reason to look, never a verdict.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Sequence

from groundedai.core.quantities import NUMBER_WORDS as WRITTEN_NUMBERS
from groundedai.core.references import without_references

# Footnote markers glued to a word ("regulations1", "process.26", "process .31"): they are
# renumbered whenever a footnote is added, so they are left out of the comparison.
_FOOTNOTE_RE = re.compile(
    r"(?<=[A-Za-z]{3})\d{1,2}(?=[\s,;:)]|$)|(?<=[A-Za-z)])\s?\.\d{1,3}(?=\s|$)"
)
SUPERSCRIPT_RUN_RE = re.compile("[⁰¹²³⁴⁵⁶⁷⁸⁹]+")
# Superscripts that are part of a value: "10⁶", "10⁻³", "m²", "cm³".
_POWER_OF_TEN_RE = re.compile("(?<![0-9.,])10([⁺⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)")
_POWER_OF_LENGTH_RE = re.compile(r"(?<=\d)(\s?)([cdkmµμ]?m)([²³])(?!\w)")
_TO_DIGITS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻", "0123456789+-")

_NUMBER = r"\d+(?:[.,:/]\d+)*(?:\^[+-]?\d+)?"
# "10mg" is a figure and its unit; a code that starts with a letter ("SX5", "E07") is one word.
# A minus sign is glued to its number and follows no word or number ("-20", not "2019-11").
_TOKEN_RE = re.compile(
    rf"(?:(?<![\w)\]%°.])-)?{_NUMBER}|<=|>=|[<>≤≥≠±€£$¥%‰°]|[^\W\d_][^\W_]*(?:\^\d)?", re.UNICODE
)
_IS_NUMBER_RE = re.compile(rf"-?{_NUMBER}")
# "mW" and "MW" differ only in case: a capital M before a unit is written out.
_MEGA_RE = re.compile(r"(?<=\d)\s?M(?=(?:W|Pa|Hz|V|A|N|J|Bq|Sv|g|m|mol)\b)")

_OBLIGATION = [
    "shall",
    "must",
    "should",
    "may",
    "can",
    "required",
    "mandatory",
    "recommended",
    "optional",
    "need",
]
_NEGATION = ["not", "no", "never", "none", "without", "neither", "nor"]
NUMBER_WORDS = {name: f"{value:g}" for name, value in WRITTEN_NUMBERS.items()}
_CLASS_RE = re.compile(r"\bclass(?:es)?\s+(I{1,3}[ab]?|[A-D])\b", re.IGNORECASE)
_REFERENCE_RE = re.compile(
    r"\b(article|annex|rule|section|chapter|appendix)\s+([0-9IVXL]+(?:\.[0-9]+)*[a-z]?)\b",
    re.IGNORECASE,
)
# Units after a figure, as tokens, with the spellings of one unit under one name.
_UNITS = {
    spelling: names.split()[0]
    for names in (
        "second seconds sec secs s", "minute minutes min mins", "hour hours hr hrs h",
        "day days", "night nights", "week weeks", "month months", "year years yr yrs",
        "mm", "cm", "m metre metres meter meters", "km", "nm", "μm", "g gram grams",
        "kg kilogram kilograms", "mg", "μg mcg", "ng", "l litre litres liter liters", "ml", "dl",
        "μl", "% percent", "‰", "°c", "°f", "k", "kv", "mv", "v volt volts", "kw", "mw", "w watt",
        "ma", "a", "hz", "khz", "ghz", "pa", "kpa", "hpa", "bar", "mbar", "mmhg", "n", "j", "kj",
        "db", "gy", "mgy", "sv", "msv", "bq", "mol", "mmol", "iu", "euro euros eur €",
        "gbp £ pounds", "usd $ dollars", "times", "kb", "mb", "gb", "tb", "ppm",
        "mega-w", "mega-pa", "mega-hz", "mega-v", "mega-a", "mega-n", "mega-j", "mega-bq",
        "mega-sv", "mega-g", "mega-m", "mega-mol",
    )
    for spelling in names.split()
}  # fmt: skip
_BEFORE_FIGURE = frozenset(["<", ">", "≤", "≥", "≠", "±", "€", "£", "$", "¥", "<=", ">="])
_SAME_SYMBOL = {"<=": "≤", ">=": "≥"}
_LIMITS = [
    (name, re.compile(rf"\b(?:{pattern})\b", re.IGNORECASE))
    for name, pattern in (
        ("at least", r"at least|no(?:t)? less than|not fewer than|minimum|minimal|min"),
        ("at most", r"at most|no(?:t)? more than|not exceed(?:ing)?|up to|maximum|maximal|max"),
        ("more than", r"(?<!no )(?<!not )more than|(?<!not )exceed(?:s|ing)?|greater than|above"),
        ("less than", r"(?<!no )(?<!not )(?:less|fewer|lower) than|below"),
        ("before", r"before|prior to"),
        ("after", r"after|following"),
        ("until", r"until|till"),
    )
]  # fmt: skip
_INTERVALS = {
    "hourly": "hourly", "daily": "daily", "weekly": "weekly", "monthly": "monthly",
    "quarterly": "quarterly", "annual": "yearly", "annually": "yearly", "yearly": "yearly",
    "biennial": "every two years", "biennially": "every two years",
}  # fmt: skip
_CONDITIONS = [
    "if",
    "unless",
    "except",
    "excluding",
    "only",
    "provided",
    "all",
    "some",
    "and",
    "or",
]
_ACTS = [
    (name, re.compile(rf"(?:{pattern})$"))
    for name, pattern in (
        ("accept", r"accept\w*"), ("approve", r"approv\w+"), ("assess", r"assess\w*"),
        ("authorise", r"authori[sz]\w+"), ("certify", r"certif(?:y|ies|ied|ying)"),
        ("confirm", r"confirm\w*"), ("inform", r"inform(?:s|ed|ing)?"),
        ("notify", r"notif(?:y|ies|ied|ying)"),
        ("register", r"register(?:s|ed|ing)?"), ("report", r"report(?:s|ed|ing)?"),
        ("review", r"review\w*"), ("validate", r"validat\w+"), ("verify", r"verif\w+"),
    )
]  # fmt: skip
_ACTORS = [
    (name, re.compile(rf"\b{pattern}\b", re.IGNORECASE))
    for name, pattern in (
        ("manufacturer", "manufacturers?"), ("importer", "importers?"),
        ("distributor", "distributors?"), ("sponsor", "sponsors?"),
        ("authorised representative", "authori[sz]ed representatives?"),
        ("notified body", "notified bod(?:y|ies)"),
        ("competent authority", "competent authorit(?:y|ies)"), ("Commission", "commission"),
        ("user", "users?"), ("patient", "patients?"),
        ("health institution", "health institutions?"), ("supplier", "suppliers?"),
    )
]  # fmt: skip


def canonical(text: str) -> str:
    """One form for quotes, dashes, signs and compatibility characters."""
    text = unicodedata.normalize("NFKC", text.replace("º", "°")).replace("⁄", "/")
    text = re.sub(r"[‘’´`]", "'", text)
    text = re.sub(r"[“”]", '"', text)
    return re.sub(r"[‐-―−]", "-", text)


def without_footnotes(text: str) -> str:
    """The text without the marks of its footnotes. Powers ("10⁶", "5 m²") are kept."""
    text = _POWER_OF_TEN_RE.sub(lambda m: f"10^{m.group(1).translate(_TO_DIGITS)}", text)
    text = _POWER_OF_LENGTH_RE.sub(
        lambda m: f"{m.group(1)}{m.group(2)}^{m.group(3).translate(_TO_DIGITS)}", text
    )
    if SUPERSCRIPT_RUN_RE.search(text):
        # Markers are marked: nothing else is one (a figure glued to a word stays a figure).
        return SUPERSCRIPT_RUN_RE.sub("", text)
    return _FOOTNOTE_RE.sub(lambda match: "." if "." in match.group(0) else "", text)


def tokens(text: str) -> tuple[str, ...]:
    """The words, figures and symbols that make two sentences the same or different."""
    text = _MEGA_RE.sub(" mega-", canonical(without_footnotes(text)))
    text = text.replace("mega-", "megaunit ")
    found: list[str] = []
    for token in _TOKEN_RE.findall(text):
        token = _SAME_SYMBOL.get(token, token.casefold())
        if found and found[-1] == "megaunit":
            found[-1] = f"mega-{token}"
        else:
            found.append(token)
    return tuple(found)


def is_number(token: str) -> bool:
    return bool(_IS_NUMBER_RE.fullmatch(token))


def squashed(words: Iterable[str]) -> str:
    """The words without the spaces between them: "se rvice" and "service" are one word that
    the PDF extraction split in one edition only. Figures keep their borders, so "1 5" is not
    "15" and "is 1" is not the start of "is 15"."""
    return "".join(f"|{word}|" if is_number(word) else word for word in words)


def _figures(text: str) -> list[tuple[str, str]]:
    """The figures in order, each bare and as written with its sign, currency and unit."""
    words = list(tokens(text))
    found = []
    for index, word in enumerate(words):
        number = word if is_number(word) else NUMBER_WORDS.get(word)
        if number is None:
            continue
        shown = number
        if index and words[index - 1] in _BEFORE_FIGURE:
            shown = f"{words[index - 1]} {shown}"
        after = words[index + 1 : index + 3]
        if after[:1] in (["working"], ["business"], ["calendar"]) and len(after) > 1:
            shown += f" {'working' if after[0] == 'business' else after[0]} {after[1]}"
        elif len(after) > 1 and after[0] == "°":
            shown += f" °{after[1].upper()}"
        elif after and after[0] in _UNITS:
            shown += f" {_UNITS[after[0]]}"
        elif after and after[0].partition("^")[0] in _UNITS:
            shown += f" {after[0]}"
        found.append((number, shown))
    return found


def _listed(items: Iterable[str]) -> str:
    return ", ".join(sorted(items)) or "none"


def _figure_signal(old: str, new: str) -> str | None:
    before, after = _figures(old), _figures(new)
    old_bare, new_bare = {bare for bare, _ in before}, {bare for bare, _ in after}
    if old_bare != new_bare:
        return f"figures: {_listed(old_bare - new_bare)} -> {_listed(new_bare - old_bare)}"
    old_shown, new_shown = Counter(s for _, s in before), Counter(s for _, s in after)
    if old_shown != new_shown:
        return f"figures: {_listed(old_shown - new_shown)} -> {_listed(new_shown - old_shown)}"
    if before != after:
        return (
            f"figures in another order: {', '.join(shown for _, shown in before)} -> "
            f"{', '.join(shown for _, shown in after)}"
        )
    return None


def _swapped(name: str, old: Iterable[str], new: Iterable[str]) -> str | None:
    """One term replaced by another; a term only added or only dropped is not reported."""
    before, after = set(old), set(new)
    gone, came = before - after, after - before
    return f"{name}: {_listed(gone)} -> {_listed(came)}" if gone and came else None


def _terms(words: Sequence[str], vocabulary: Sequence[str]) -> list[str]:
    return [word for word in vocabulary if word in words]


def _condition_signal(old_words: Sequence[str], new_words: Sequence[str]) -> str | None:
    old, new = Counter(old_words), Counter(new_words)
    gone = {word for word in _CONDITIONS if old[word] > new[word]}
    came = {word for word in _CONDITIONS if new[word] > old[word]}
    for pair in ({"and", "or"}, {"all", "some"}):
        # These words are everywhere: only one in the place of the other is worth a look.
        if not (gone & pair and came & pair):
            gone -= pair
            came -= pair
    if not gone and not came:
        return None
    return f"conditions: {_listed(gone)} -> {_listed(came)}"


def signals(old: str, new: str) -> tuple[str, ...]:
    """What differs between two wordings that a reviewer should check first.

    The number of an article, an act or a standard is a reference, not a figure: "Regulation
    (EU) 2017/745" does not put 745 among the changed figures. Limits, intervals, conditions,
    actors and acts are compared only when there is a wording on both sides."""
    found: list[str] = []
    old_text, old_places = without_references(without_footnotes(old))
    new_text, new_places = without_references(without_footnotes(new))
    figure = _figure_signal(old_text, new_text)
    if figure:
        found.append(figure)
    old_words, new_words = tokens(old), tokens(new)
    both = bool(old_words and new_words)
    if both:
        old_limits = {name for name, pattern in _LIMITS if pattern.search(old)}
        new_limits = {name for name, pattern in _LIMITS if pattern.search(new)}
        if old_limits != new_limits:
            gone, came = old_limits - new_limits, new_limits - old_limits
            found.append(f"limit wording: {_listed(gone)} -> {_listed(came)}")
        interval = _swapped(
            "interval",
            (_INTERVALS[word] for word in old_words if word in _INTERVALS),
            (_INTERVALS[word] for word in new_words if word in _INTERVALS),
        )
        if interval:
            found.append(interval)
    old_obligation = _terms(old_words, _OBLIGATION)
    new_obligation = _terms(new_words, _OBLIGATION)
    if old_obligation != new_obligation:
        found.append(
            "obligation wording: "
            f"{'/'.join(old_obligation) or 'none'} -> {'/'.join(new_obligation) or 'none'}"
        )
    old_negations = sum(old_words.count(word) for word in _NEGATION)
    new_negations = sum(new_words.count(word) for word in _NEGATION)
    if old_negations != new_negations:
        found.append("negation added" if new_negations > old_negations else "negation removed")
    if both:
        for signal in (
            _condition_signal(old_words, new_words),
            _swapped(
                "who acts",
                (name for name, pattern in _ACTORS if pattern.search(old)),
                (name for name, pattern in _ACTORS if pattern.search(new)),
            ),
            _swapped(
                "what is done",
                (name for name, pattern in _ACTS if any(map(pattern.match, old_words))),
                (name for name, pattern in _ACTS if any(map(pattern.match, new_words))),
            ),
        ):
            if signal:
                found.append(signal)
    old_classes = {match.upper() for match in _CLASS_RE.findall(old)}
    new_classes = {match.upper() for match in _CLASS_RE.findall(new)}
    if old_classes != new_classes:
        found.append(f"classes: {_listed(old_classes)} -> {_listed(new_classes)}")
    old_refs = {" ".join(match).casefold() for match in _REFERENCE_RE.findall(old)}
    new_refs = {" ".join(match).casefold() for match in _REFERENCE_RE.findall(new)}
    if old_refs != new_refs or old_places != new_places:
        found.append("references changed")
    return tuple(found)
