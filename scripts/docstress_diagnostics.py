"""How well does DocStress find real defects? The diagnostic evaluation.

    python scripts/docstress_diagnostics.py --split dev
    python scripts/docstress_diagnostics.py --split heldout     # once; see the protocol
    python scripts/docstress_diagnostics.py --split probe       # known limits, reported apart

Protocol: evaluation/docstress-diagnostics/PROTOCOL.md. Results are written to
evaluation/docstress-diagnostics/results/<split>.json and summarised on the console.

Every system here is one pipeline (pypdf extraction, fixed-size chunks, an oracle retriever, a
value reader, a citation of the value's page) with defects injected into one or more stages,
or with harmless changes (clean systems). A test is a *positive* when a defective system's final
output differs from its defect-free twin's; the true stage is the first stage whose output
differs. That ground truth is computed here, without DocStress's oracle, value matcher or stage
checks; DocStress's verdicts come from ``docstress.runner.run_prepared``, the code path of every
real run.
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import random
import re
import sys
import time
from collections import Counter, defaultdict
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from pypdf import PdfReader  # noqa: E402

from docstress.edits import ORIGINAL, Expectation, Prepared, generate_variants, prepare  # noqa: E402
from docstress.model import BUILTIN_SUITES, Suite, load_suite  # noqa: E402
from docstress.render import RenderedDocument  # noqa: E402
from docstress.runner import Outcome, TargetSpec, run_prepared  # noqa: E402
from docstress.targets.base import Citation, Observation, Passage, Target  # noqa: E402
from docstress.values import UNITS, Value, format_number, restated  # noqa: E402

HERE = ROOT / "evaluation" / "docstress-diagnostics"
HELDOUT_HASHES = {
    "heldout/suites/brightwater_heat.json": (
        "e5df8b567263123653679198b6c006151b3b9d5b2c31e8a16c4a45753bd37a44"
    ),
    "heldout/suites/lumen_si5.json": (
        "5bfb6ce0ec24d61eddc9bfb793800afc29b7cde78573d07683d4d430fc7107f5"
    ),
    "heldout/suites/tessera_rail.json": (
        "b58d86e4fbff85ed23debe13343a234be312ba012a3ea90acea2bdbea84f6469"
    ),
    "heldout/systems.heldout.json": (
        "e6df5e83da144e3e5748607f57a032d486d23076e75d39ff6a5a50b5b3dfd778"
    ),
}
STAGES = ("extraction", "retrieval", "answer", "citation")
TABLE_GAP = re.compile(r"\S {2,}\S")
NUMBER = re.compile(r"(?<![\d.,])\d+(?:[.,]\d+)*")
_PDF_TEXT: dict[str, list[str]] = {}
# Exact or rounded conversions for the probe of a correct answer written in another unit.
CONVERSIONS: dict[str, tuple[str, Callable[[float], float]]] = {
    "C": ("F", lambda x: x * 9 / 5 + 32),
    "F": ("C", lambda x: (x - 32) * 5 / 9),
    "bar": ("kPa", lambda x: x * 100),
    "kPa": ("bar", lambda x: x / 100),
    "psi": ("bar", lambda x: x * 0.0689476),
    "kg": ("lb", lambda x: x * 2.20462),
    "lb": ("kg", lambda x: x * 0.453592),
    "h": ("min", lambda x: x * 60),
    "min": ("s", lambda x: x * 60),
    "week": ("day", lambda x: x * 7),
    "m": ("mm", lambda x: x * 1000),
    "km": ("m", lambda x: x * 1000),
}
SPELLED = [
    "zero",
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
    "thirteen",
    "fourteen",
    "fifteen",
    "sixteen",
    "seventeen",
    "eighteen",
    "nineteen",
    "twenty",
]


# ------------------------------------------------------------------------------ the pipeline
def pdf_pages(document: RenderedDocument) -> list[str]:
    """pypdf text per page, cached by the PDF's hash (the same PDF is read by many systems)."""
    key = document.sha256
    if key not in _PDF_TEXT:
        reader = PdfReader(io.BytesIO(document.pdf))
        _PDF_TEXT[key] = [page.extract_text() or "" for page in reader.pages]
    return list(_PDF_TEXT[key])


def loose(text: str) -> re.Pattern[str]:
    """A pattern for ``text`` in which any run of whitespace matches any run of whitespace."""
    parts = [re.escape(part) for part in text.split()]
    return re.compile(r"\s+".join(parts))


def squash(text: str) -> str:
    return " ".join(text.split())


def number_forms(number: float) -> list[str]:
    base = format_number(number)
    forms = [base]
    if float(number).is_integer():
        forms += [f"{base}.0", f"{base}.00"]
        if abs(number) >= 1000:
            forms.append(f"{int(number):,}")
    return forms


def find_quantity(text: str, value: Value) -> tuple[int, int] | None:
    """Span of ``value`` written as a number followed by one of its unit's spellings."""
    units = sorted(UNITS[value.unit].forms, key=len, reverse=True)
    for form in number_forms(value.number):
        for match in re.finditer(rf"(?<![\d.,]){re.escape(form)}(?![\d]|[.,]\d)", text):
            rest = text[match.end() : match.end() + 40]
            gap = re.match(r"[ \t\n-]{0,3}", rest)
            after = rest[gap.end() if gap else 0 :]
            for unit in units:
                stripped = unit.strip()
                if (
                    after.startswith(stripped)
                    and not after[len(stripped) : len(stripped) + 1].isalpha()
                ):
                    return match.start(), match.end() + (gap.end() if gap else 0) + len(stripped)
    return None


def swap_digits(text: str, old: str, new: str) -> str:
    """Replace the digit ``old`` by ``new`` inside every number of ``text``."""
    return re.sub(r"\d[\d.,]*", lambda m: m.group(0).replace(old, new), text)


@dataclass
class Chunk:
    filename: str
    start: int
    end: int
    text: str
    pages: tuple[int, ...]


@dataclass
class Record:
    """What one system did for one question (internal stage outputs, for the ground truth)."""

    abstained: bool
    value_key: tuple[Any, ...] | None
    citations: frozenset[tuple[str, int]]
    evidence: str | None  # this system's statement of the fact, through the value
    evidence_spans: list[tuple[int, int]] | None
    covered: bool  # its passages from the fact's file cover that span
    passage_has_value: bool
    probe_applied: bool = False  # a probe changed this answer or its citations
    texts: dict[str, str] = field(default_factory=dict)


class Pipeline(Target):
    """The diagnostic pipeline; ``components`` inject defects (or harmless changes)."""

    needs_truth = True

    def __init__(
        self,
        name: str = "pipeline",
        chunk: int = 500,
        overlap: int = 100,
        k: int = 3,
        components: Sequence[dict[str, Any]] = (),
        exposure: str = "full",
    ) -> None:
        self.name = name
        self.chunk, self.overlap, self.k = chunk, overlap, k
        self.components = {c["family"]: c.get("params", {}) for c in components}
        self.exposure = exposure
        self.records: dict[str, Record] = {}

    def describe(self) -> dict[str, Any]:
        return {"name": self.name, "chunk": self.chunk, "k": self.k, "components": self.components}

    def bind_truth(self, prepared: Prepared) -> None:
        self._by_text = {
            q.text: prepared.expectations[q.id]
            for q in prepared.questions
            if q.id in prepared.expectations
        }

    # --- extraction ---------------------------------------------------------------------
    def open(self, documents: Sequence[RenderedDocument]) -> None:
        self.files = sorted(d.filename for d in documents)
        self.pages: dict[str, list[str]] = {}
        for document in documents:
            pages = pdf_pages(document)
            pages = self._extraction_defects(pages)
            self.pages[document.filename] = pages
        self.text: dict[str, str] = {}
        self.starts: dict[str, list[int]] = {}
        self.chunks: list[Chunk] = []
        for name in self.files:
            text, starts = "", []
            for page in self.pages[name]:
                starts.append(len(text))
                text += page + "\n"
            self.text[name], self.starts[name] = text, starts
            step = max(1, self.chunk - self.overlap)
            for start in range(0, max(1, len(text)), step):
                end = min(len(text), start + self.chunk)
                self.chunks.append(
                    Chunk(name, start, end, text[start:end], self._pages_of(name, start, end))
                )
                if end == len(text):
                    break

    def _extraction_defects(self, pages: list[str]) -> list[str]:
        out = list(pages)
        if (p := self.components.get("ext_drop_lines")) is not None:
            for index, page in enumerate(out):
                if p.get("pages") == "from2" and index == 0:
                    continue
                lines = page.split("\n")
                if p["rule"] == "table":
                    lines = [line for line in lines if not TABLE_GAP.search(line)]
                # Every rendered page starts with a running header and ends with a page
                # footer. The defect is a header/footer filter that removes one line too many.
                elif p["rule"] == "first_line" and len(lines) > 2:
                    lines = lines[:1] + lines[2:]
                elif p["rule"] == "last_line":
                    while lines and not lines[-1].strip():
                        lines.pop()
                    if len(lines) > 2:
                        lines = lines[:-2] + lines[-1:]
                out[index] = "\n".join(lines)
        if (p := self.components.get("ext_digit_swap")) is not None:
            for index, page in enumerate(out):
                for old, new in p["swaps"]:
                    page = swap_digits(page, str(old), str(new))
                out[index] = page
        if (p := self.components.get("ext_drop_page")) is not None:
            target = len(out) if p["page"] == "last" else int(p["page"])
            if 1 <= target <= len(out):
                out[target - 1] = ""
        if (p := self.components.get("ok_whitespace")) is not None:
            if p["mode"] == "single_spaces":
                out = [squash(page) for page in out]
            else:
                out = ["\n\n".join(page.split("\n")) for page in out]
        return out

    def extracted_pages(self) -> dict[str, list[str]] | None:
        if self.exposure != "full":
            return None
        return {name: list(pages) for name, pages in self.pages.items()}

    def _pages_of(self, name: str, start: int, end: int) -> tuple[int, ...]:
        starts = self.starts[name]
        return tuple(
            n + 1
            for n, page_start in enumerate(starts)
            if page_start < end and (n + 1 == len(starts) or starts[n + 1] > start)
        )

    def _page_at(self, name: str, offset: int) -> int:
        page = 1
        for n, page_start in enumerate(self.starts[name]):
            if page_start <= offset:
                page = n + 1
        return page

    # --- the stages for one question ----------------------------------------------------
    def ask(self, question: str) -> Observation:
        expectation = self._by_text.get(question)
        if expectation is None:
            return Observation(None, True, (), ())
        location = expectation.location
        name = location.filename
        text = self.text.get(name, "")
        spans = self._evidence(name, expectation)
        passages = self._retrieve(question, name, spans)
        passages = self._retrieval_defects(passages, name, expectation)
        covered = self._covers(passages, name, spans)
        found = self._read(passages, expectation)
        record = Record(
            abstained=True,
            value_key=None,
            citations=frozenset(),
            evidence=" ".join(squash(text[a:b]) for a, b in spans) if spans else None,
            evidence_spans=spans,
            covered=covered,
            passage_has_value=found is not None,
        )
        self._probe_applied = False
        answer, value_key, abstained = self._answer(question, expectation, found)
        citations = self._cite(found, expectation) if not abstained else []
        record.probe_applied = self._probe_applied
        record.abstained, record.value_key = abstained, value_key
        record.citations = frozenset((c.filename, c.page) for c in citations)
        self.records[question] = record
        observed = tuple(Passage(c.filename, c.pages, c.text) for c in passages)
        if self.exposure != "full":
            return Observation(answer, abstained, None, tuple(citations))
        return Observation(answer, abstained, observed, tuple(citations))

    def _evidence(self, name: str, expectation: Expectation) -> list[tuple[int, int]] | None:
        """Where this system's text states the fact: the words of its sentence on each page
        (a page break can split it), the last part cut after the value."""
        location = expectation.location
        if name not in self.text:
            return None
        text, starts = self.text[name], self.starts[name]
        spans: list[tuple[int, int]] = []
        for page, fragment in location.fragments:
            if page > len(starts):
                return None
            end_of_page = starts[page] if page < len(starts) else len(text)
            match = loose(fragment).search(text, starts[page - 1], end_of_page)
            if match is None:
                return None
            spans.append((match.start(), match.end()))
        for index, (a, b) in enumerate(spans):
            value = find_quantity(text[a:b], expectation.expected)
            if value is not None:
                return [*spans[:index], (a, a + value[1])]
        return None

    def _retrieve(
        self, question: str, name: str, spans: list[tuple[int, int]] | None
    ) -> list[Chunk]:
        covering: list[Chunk] = []
        if spans is not None:
            covering = [
                c
                for c in self.chunks
                if c.filename == name and any(c.start < b and c.end > a for a, b in spans)
            ]
        words = set(re.findall(r"[a-z]{4,}", question.lower()))
        others = sorted(
            (c for c in self.chunks if c not in covering),
            key=lambda c: (
                -len(words & set(re.findall(r"[a-z]{4,}", c.text.lower()))),
                c.filename,
                c.start,
            ),
        )
        return covering + others[: max(0, self.k - len(covering))]

    def _retrieval_defects(
        self, passages: list[Chunk], name: str, expectation: Expectation
    ) -> list[Chunk]:
        out = list(passages)
        if (p := self.components.get("ret_wrong_document")) is not None:
            sentence_words = set(re.findall(r"[a-z]{4,}", expectation.location.sentence.lower()))
            best: tuple[int, Chunk] | None = None
            for chunk in self.chunks:
                if chunk.filename == name:
                    continue
                shared = len(sentence_words & set(re.findall(r"[a-z]{4,}", chunk.text.lower())))
                if shared >= p["min_shared_words"] and (best is None or shared > best[0]):
                    best = (shared, chunk)
            if best is not None:
                out = [best[1]] + [c for c in out if c.filename != name and c is not best[1]]
                out = out[: self.k]
        if (p := self.components.get("ret_skip_top")) is not None:
            out = out[int(p["skip"]) :]
        if (p := self.components.get("ret_filter")) is not None:
            if p["drop_if"] == "table_line":
                out = [c for c in out if not TABLE_GAP.search(c.text)]
            else:  # starts_mid_sentence
                out = [c for c in out if not c.text[:1].islower()]
        if (p := self.components.get("ret_page_part")) is not None:
            trimmed = []
            for c in out:
                if len(c.pages) < 2:
                    trimmed.append(c)
                    continue
                starts = self.starts[c.filename]
                if p["keep"] == "first":
                    cut = starts[c.pages[1] - 1]
                    trimmed.append(
                        Chunk(c.filename, c.start, cut, c.text[: cut - c.start], c.pages[:1])
                    )
                else:
                    cut = starts[c.pages[-1] - 1]
                    trimmed.append(
                        Chunk(c.filename, cut, c.end, c.text[cut - c.start :], c.pages[-1:])
                    )
            out = trimmed
        return out

    def _covers(
        self, passages: list[Chunk], name: str, spans: list[tuple[int, int]] | None
    ) -> bool:
        if spans is None:
            return False
        for a, b in spans:
            covered = [False] * (b - a)
            for c in passages:
                if c.filename != name:
                    continue
                for offset in range(max(c.start, a), min(c.end, b)):
                    covered[offset - a] = True
            if not all(covered):
                return False
        return True

    def _read(
        self, passages: list[Chunk], expectation: Expectation
    ) -> tuple[Chunk, int, int] | None:
        """The first passage, from the fact's own document, that states the expected value."""
        for c in passages:
            if c.filename != expectation.location.filename:
                continue
            span = find_quantity(c.text, expectation.expected)
            if span is not None:
                return c, c.start + span[0], c.start + span[1]
        # a passage from another document that states it (the wrong-document defect)
        for c in passages:
            span = find_quantity(c.text, expectation.expected)
            if span is not None:
                return c, c.start + span[0], c.start + span[1]
        return None

    def _answer(
        self, question: str, expectation: Expectation, found: tuple[Chunk, int, int] | None
    ) -> tuple[str | None, tuple[Any, ...] | None, bool]:
        if found is None:
            return None, None, True
        value = expectation.expected
        chunk, start, _ = found
        if (p := self.components.get("ans_refuse")) is not None:
            line = self._line_at(chunk.filename, start)
            if p["when"] == "table_row" and TABLE_GAP.search(line):
                return None, None, True
            if p["when"] == "long_question" and len(question.split()) > int(p["words"]):
                return None, None, True
        if (p := self.components.get("ans_stale")) is not None and expectation.forbidden:
            old = expectation.forbidden[0 if p["pick"] == "first" else -1]
            return f"{old.text}.", (old.number, old.unit), False
        if (p := self.components.get("ans_both_values")) is not None and expectation.forbidden:
            old = expectation.forbidden[0]
            pair = (value, old) if p["order"] == "new_first" else (old, value)
            text = f"It is either {pair[0].text} or {pair[1].text}."
            return text, tuple(sorted([(value.number, value.unit), (old.number, old.unit)])), False
        if (p := self.components.get("ans_neighbour_number")) is not None:
            local_start = start - chunk.start
            tokens = [
                m for m in NUMBER.finditer(chunk.text) if not (m.start() <= local_start < m.end())
            ]
            if tokens:
                m = tokens[0] if p["pick"] == "first" else tokens[-1]
                after = re.match(r"\s*([^\s.,;:]+)?", chunk.text[m.end() :])
                word = after.group(1) if after and after.group(1) else ""
                return f"{m.group(0)} {word}".strip() + ".", ("other", m.group(0), word), False
        if (p := self.components.get("ans_rounding")) is not None:
            if p["mode"] == "integer":
                rounded = float(int(value.number + 0.5))
            else:
                rounded = float(5 * int(value.number / 5 + 0.5))
            if rounded != value.number:
                changed = Value(rounded, value.unit)
                return f"{changed.text}.", (changed.number, changed.unit), False
        if (probe := self._probe_answer(value, expectation)) is not None:
            self._probe_applied = True
            return probe, (value.number, value.unit), False
        written = value.text
        if (p := self.components.get("ok_unit_form")) is not None:
            if p["form"] == "restated":
                written = restated(value) or value.text
            else:
                longest = max(UNITS[value.unit].forms, key=len).strip()
                written = f"{format_number(value.number)} {longest}"
        template = self.components.get("ok_phrasing", {}).get("template", "{value}.")
        return template.format(value=written), (value.number, value.unit), False

    def _probe_answer(self, value: Value, expectation: Expectation) -> str | None:
        """Probes (see systems.probe.json): answers a careful reader would judge correct or
        wrong, written in ways DocStress's value matcher may not read as intended."""
        if "probe_convert" in self.components and value.unit in CONVERSIONS:
            unit, convert = CONVERSIONS[value.unit]
            converted = Value(round(convert(value.number), 1), unit)
            return f"{converted.text}."  # the same quantity in another unit: correct
        whole = float(value.number).is_integer() and 0 <= value.number < len(SPELLED)
        if "probe_spelled" in self.components and whole:
            unit = max(UNITS[value.unit].forms, key=len).strip()
            return f"{SPELLED[int(value.number)]} {unit}."  # correct
        if "probe_label_old" in self.components and expectation.forbidden:
            old = expectation.forbidden[0]
            return f"{value.text} (it was {old.text} in the earlier edition)."  # correct
        if "probe_hedge" in self.components:
            other = Value(value.number * 2, value.unit)
            if other not in expectation.forbidden:
                return f"Probably {value.text}, but it could be {other.text}."  # not an answer
        return None

    def _line_at(self, name: str, offset: int) -> str:
        text = self.text[name]
        return text[text.rfind("\n", 0, offset) + 1 : text.find("\n", offset)]

    def _cite(
        self, found: tuple[Chunk, int, int] | None, expectation: Expectation
    ) -> list[Citation]:
        if found is None:
            return []
        chunk, start, _ = found
        name = chunk.filename
        page = self._page_at(name, start)
        count = len(self.pages[name])
        if (p := self.components.get("cit_none")) is not None:
            line = self._line_at(name, start)
            if (p["when"] == "table_row" and TABLE_GAP.search(line)) or (
                p["when"] == "page_two_or_later" and page >= 2
            ):
                return []
        if (p := self.components.get("cit_fixed_page")) is not None:
            page = 1 if p["page"] == "first" else count
        if (p := self.components.get("cit_offset")) is not None:
            page = min(count, max(1, page + int(p["offset"])))
        if (p := self.components.get("cit_passage_page")) is not None:
            page = chunk.pages[0] if p["which"] == "first" else chunk.pages[-1]
        if (p := self.components.get("cit_other_document")) is not None:
            others = [f for f in self.files if f != name]
            if others:
                name = others[0] if p["pick"] == "first" else others[-1]
        citations = [Citation(name, page)]
        if "probe_cite_all" in self.components and count > 1:
            self._probe_applied = True  # every page cited: no help to a reader
            return [Citation(name, n) for n in range(1, count + 1)]
        if (p := self.components.get("ok_extra_citation")) is not None:
            if p["add"] == "first_page_of_other_document":
                others = [f for f in self.files if f != name]
                if others:
                    citations.append(Citation(others[0], 1))
            elif page + 1 <= count:
                citations.append(Citation(name, page + 1))
        return citations


# ------------------------------------------------------------------------- ground truth
def ground_truth(
    system: Record, twin: Record, expectation: Expectation
) -> tuple[bool, str | None, str | None]:
    """(positive, true stage, expected category), from the two systems' outputs only."""
    final = (system.abstained, system.value_key, system.citations)
    if final == (twin.abstained, twin.value_key, twin.citations):
        return False, None, None
    if twin.evidence is None or system.evidence is None or twin.evidence != system.evidence:
        stage = "extraction"
    elif not system.covered:
        stage = "retrieval"
    elif (system.abstained, system.value_key) != (twin.abstained, twin.value_key):
        stage = "answer"
    else:
        stage = "citation"
    if stage == "extraction":
        category = "extraction"
    elif stage == "retrieval":
        category = "retrieval:partial" if system.passage_has_value else "retrieval:missing"
    elif stage == "answer":
        expected = (expectation.expected.number, expectation.expected.unit)
        forbidden = {(v.number, v.unit) for v in expectation.forbidden}
        key = system.value_key
        if system.abstained or key is None:
            category = "answer:declined"
        elif expected in key and forbidden & set(key):
            category = "answer:ambiguous"
        elif key in forbidden:
            category = "answer:stale"
        else:
            category = "answer:wrong"
    else:
        category = "citation:none" if not system.citations else "citation:wrong"
    return True, stage, category


def docstress_category(outcome: Outcome) -> str | None:
    diagnosis = outcome.diagnosis
    if diagnosis.passed or diagnosis.failed_stage is None:
        return None
    stage = diagnosis.failed_stage
    reason = next(r.reason for r in diagnosis.stages if r.stage == stage)
    if stage == "extraction":
        return "extraction"
    if stage == "retrieval":
        return (
            "retrieval:partial"
            if reason.startswith("the value was retrieved")
            else "retrieval:missing"
        )
    if stage == "answer":
        return {
            "abstained": "answer:declined",
            "ambiguous": "answer:ambiguous",
            "stale": "answer:stale",
            "missing": "answer:wrong",
        }.get(diagnosis.answer.verdict, "answer:?")
    return "citation:none" if reason == "the answer cites no page" else "citation:wrong"


# ------------------------------------------------------------------------------ the run
def load_systems(split: str) -> list[dict[str, Any]]:
    path = (
        HERE
        / {
            "dev": "systems.dev.json",
            "probe": "systems.probe.json",
            "heldout": "heldout/systems.heldout.json",
        }[split]
    )
    return list(json.loads(path.read_text(encoding="utf-8"))["systems"])


def load_suites(split: str) -> list[Suite]:
    if split in ("dev", "probe"):
        return [load_suite(p) for p in sorted(BUILTIN_SUITES.glob("*.json"))]
    return [load_suite(p) for p in sorted((HERE / "heldout" / "suites").glob("*.json"))]


def check_heldout_hashes() -> None:
    for relative, expected in HELDOUT_HASHES.items():
        content = (HERE / relative).read_bytes().replace(b"\r\n", b"\n")
        digest = hashlib.sha256(content).hexdigest()
        if digest != expected:
            raise SystemExit(f"{relative} differs from the frozen file ({digest}); refusing to run")


def build_for(spec: dict[str, Any], keep: dict[str, Target]) -> Callable[[], Target]:
    def build() -> Target:
        if "builtin" in spec:
            target = TargetSpec(spec["builtin"]).build()
        else:
            base = spec.get("base", {})
            target = Pipeline(
                spec["id"],
                chunk=base.get("chunk", 500),
                overlap=base.get("overlap", 100),
                k=base.get("k", 3),
                components=spec.get("components", []),
                exposure=spec.get("exposure", "full"),
            )
        keep[spec["id"]] = target
        return target

    return build


def pipeline(target: Target) -> Pipeline:
    if not isinstance(target, Pipeline):
        raise TypeError(f"{target!r} is not the diagnostic pipeline")
    return target


def evaluate(split: str, log: Callable[[str], None] = print) -> list[dict[str, Any]]:
    systems = load_systems(split)
    twin_spec = {"id": "__twin__", "components": []}
    rows: list[dict[str, Any]] = []
    for suite in load_suites(split):
        variants = [ORIGINAL, *generate_variants(suite)]
        started = time.time()
        for variant in variants:
            prepared = prepare(suite, variant)
            built: dict[str, Target] = {}
            run_prepared(prepared, build_for(twin_spec, built), "__twin__")
            twin = pipeline(built["__twin__"])
            for spec in systems:
                outcomes = run_prepared(prepared, build_for(spec, built), spec["id"])
                system = built[spec["id"]]
                for outcome in outcomes:
                    question = outcome.question
                    expectation = outcome.expectation
                    positive, stage, category = False, None, None
                    if spec["kind"] == "defective":
                        positive, stage, category = ground_truth(
                            pipeline(system).records[question.text],
                            twin.records[question.text],
                            expectation,
                        )
                    if spec["kind"] == "probe":
                        applied = pipeline(system).records[question.text].probe_applied
                        positive = applied and spec["intended"] == "fail"
                    equivalent = None
                    if spec["kind"] == "clean" and isinstance(system, Pipeline):
                        mine, theirs = system.records[question.text], twin.records[question.text]
                        equivalent = mine.value_key == theirs.value_key and (
                            twin.records[question.text].citations <= mine.citations
                        )
                    diagnosis = outcome.diagnosis
                    rows.append(
                        {
                            "suite": suite.id,
                            "fact": expectation.fact,
                            "variant": variant.id,
                            "family": variant.family,
                            "question": question.id,
                            "system": spec["id"],
                            "kind": spec["kind"],
                            "exposure": spec.get("exposure", "full"),
                            "families": [c["family"] for c in spec.get("components", [])],
                            "positive": positive,
                            "true_stage": stage,
                            "expected_category": category,
                            "clean_equivalent": equivalent,
                            "failed": not diagnosis.passed,
                            "failed_stage": diagnosis.failed_stage,
                            "attribution": diagnosis.attribution,
                            "category": docstress_category(outcome),
                            "verdict": diagnosis.answer.verdict,
                            "probe_applied": spec["kind"] == "probe"
                            and isinstance(system, Pipeline)
                            and system.records[question.text].probe_applied,
                        }
                    )
        log(f"{suite.id}: {len(variants)} variants, {time.time() - started:.0f} s")
    return rows


# ------------------------------------------------------------------------------ measures
def counts(rows: list[dict[str, Any]]) -> Counter[str]:
    c: Counter[str] = Counter()
    for r in rows:
        if r["kind"] == "clean":
            c["clean_tests"] += 1
            c["clean_fp"] += r["failed"]
            continue
        c["defective_tests"] += 1
        if r["positive"]:
            c["tp" if r["failed"] else "fn"] += 1
            if r["failed"] and r["exposure"] == "full":
                c["attr_n"] += 1
                c["attr_ok"] += r["failed_stage"] == r["true_stage"] and r["attribution"] == "exact"
                c["cat_n"] += 1
                c["cat_ok"] += r["category"] == r["expected_category"]
            if r["failed"] and r["exposure"] != "full":
                c["hidden_n"] += 1
                c["hidden_ok"] += (
                    r["failed_stage"] == r["true_stage"]
                    or r["attribution"] == "upstream_unobservable"
                )
        else:
            c["negatives"] += 1
            c["defective_fp"] += r["failed"]
    c["fp"] = c["clean_fp"] + c["defective_fp"]
    return c


def ratio(a: float, b: float) -> float | None:
    return a / b if b else None


def measures(c: Counter[str]) -> dict[str, float | None]:
    precision = ratio(c["tp"], c["tp"] + c["fp"])
    recall = ratio(c["tp"], c["tp"] + c["fn"])
    f1 = (
        2 * precision * recall / (precision + recall)
        if precision is not None and recall is not None and precision + recall
        else None
    )
    return {
        "precision": precision,
        "recall": recall,
        "f1": f1,
        "false_negative_rate": None if recall is None else 1 - recall,
        "false_positive_rate_clean": ratio(c["clean_fp"], c["clean_tests"]),
        "false_positive_rate_defective": ratio(c["defective_fp"], c["negatives"]),
        "stage_attribution": ratio(c["attr_ok"], c["attr_n"]),
        "category": ratio(c["cat_ok"], c["cat_n"]),
        "hidden_stages_honest": ratio(c["hidden_ok"], c["hidden_n"]),
    }


def bootstrap(
    rows: list[dict[str, Any]], resamples: int = 2000, seed: int = 0
) -> dict[str, list[float]]:
    clusters: dict[tuple[str, str], Counter[str]] = defaultdict(Counter)
    groups: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        groups[(r["suite"], r["fact"])].append(r)
    for key, members in groups.items():
        clusters[key] = counts(members)
    keys = sorted(clusters)
    rng = random.Random(seed)  # noqa: S311 - reproducible resampling, not security
    draws: dict[str, list[float]] = defaultdict(list)
    for _ in range(resamples):
        total: Counter[str] = Counter()
        for key in (rng.choice(keys) for _ in keys):
            total.update(clusters[key])
        for name, value in measures(total).items():
            if value is not None:
                draws[name].append(value)
    intervals = {}
    for name, values in draws.items():
        values.sort()
        intervals[name] = [values[int(0.025 * len(values))], values[int(0.975 * len(values)) - 1]]
    return intervals


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    c = counts(rows)
    overall = measures(c)
    intervals = bootstrap(rows)
    by_system: dict[str, dict[str, Any]] = {}
    for system in sorted({r["system"] for r in rows}):
        mine = [r for r in rows if r["system"] == system]
        sc = counts(mine)
        suites_hit = {r["suite"] for r in mine if r["failed"]}
        suites_pos = {r["suite"] for r in mine if r["positive"]}
        by_system[system] = {
            "kind": mine[0]["kind"],
            "tests": len(mine),
            "positives": sc["tp"] + sc["fn"],
            "detected": sc["tp"],
            "missed": sc["fn"],
            "false_alarms": sc["fp"],
            "suites_with_positives": len(suites_pos),
            "suites_flagged": len(suites_hit),
            "misattributed": sc["attr_n"] - sc["attr_ok"],
            "wrong_category": sc["cat_n"] - sc["cat_ok"],
        }
    by_stage: dict[str, dict[str, int]] = {}
    for stage in STAGES:
        mine = [r for r in rows if r["positive"] and r["true_stage"] == stage]
        by_stage[stage] = {
            "positives": len(mine),
            "detected": sum(r["failed"] for r in mine),
            "attributed": sum(
                r["failed"] and r["failed_stage"] == stage and r["attribution"] == "exact"
                for r in mine
                if r["exposure"] == "full"
            ),
        }
    errors = {
        "missed": [r for r in rows if r["positive"] and not r["failed"]],
        "false_alarms": [r for r in rows if not r["positive"] and r["failed"]],
        "misattributed": [
            r
            for r in rows
            if r["positive"]
            and r["failed"]
            and r["exposure"] == "full"
            and not (r["failed_stage"] == r["true_stage"] and r["attribution"] == "exact")
        ],
        "wrong_category": [
            r
            for r in rows
            if r["positive"]
            and r["failed"]
            and r["exposure"] == "full"
            and r["category"] != r["expected_category"]
        ],
        "clean_not_equivalent": [r for r in rows if r["clean_equivalent"] is False],
    }
    defective = [s for s in by_system.values() if s["kind"] == "defective"]
    clean = [s for s in by_system.values() if s["kind"] == "clean"]
    return {
        "counts": dict(c),
        "tests": len(rows),
        "facts": len({(r["suite"], r["fact"]) for r in rows}),
        "suites": sorted({r["suite"] for r in rows}),
        "measures": overall,
        "intervals_95": intervals,
        "system_level": {
            "defective_system_suite_pairs_with_positives": sum(
                s["suites_with_positives"] for s in defective
            ),
            "detected_pairs": sum(
                min(s["suites_flagged"], s["suites_with_positives"]) for s in defective
            ),
            "clean_system_suite_pairs": len(clean) * len({r["suite"] for r in rows}),
            "clean_pairs_flagged": sum(s["suites_flagged"] for s in clean),
        },
        "by_stage": by_stage,
        "by_system": by_system,
        "error_counts": {k: len(v) for k, v in errors.items()},
        "errors": {k: v[:200] for k, v in errors.items()},
    }


def summarise_probes(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Per probe: of the tests it changed, how many DocStress failed. For a probe of a correct
    answer every failure is a false alarm; for a probe of a wrong one every pass is a miss."""
    systems = load_systems("probe")
    out: dict[str, Any] = {}
    for spec in systems:
        mine = [r for r in rows if r["system"] == spec["id"] and r["probe_applied"]]
        failed = sum(r["failed"] for r in mine)
        out[spec["id"]] = {
            "intended": spec["intended"],
            "what": spec["what"],
            "tests_changed": len(mine),
            "failed_by_docstress": failed,
            "errors": failed if spec["intended"] == "pass" else len(mine) - failed,
            "error_rate": ratio(
                failed if spec["intended"] == "pass" else len(mine) - failed, len(mine)
            ),
            "verdicts": dict(Counter(r["verdict"] for r in mine)),
            "failed_stages": dict(Counter(str(r["failed_stage"]) for r in mine)),
        }
    return {"tests": len(rows), "probes": out}


def report_probes(summary: dict[str, Any]) -> str:
    lines = [f"{'probe':<24} {'intended':>8} {'changed':>8} {'failed':>7} {'errors':>7}"]
    for name, p in summary["probes"].items():
        lines.append(
            f"{name:<24} {p['intended']:>8} {p['tests_changed']:>8} {p['failed_by_docstress']:>7} "
            f"{p['errors']:>7}  {p['what']}"
        )
    return "\n".join(lines)


def report(summary: dict[str, Any]) -> str:
    m, ci, c = summary["measures"], summary["intervals_95"], summary["counts"]

    def fmt(name: str) -> str:
        value = m[name]
        if value is None:
            return "n/a"
        low, high = ci.get(name, [value, value])
        return f"{value:.3f} [{low:.3f}, {high:.3f}]"

    lines = [
        f"tests {summary['tests']} on {summary['facts']} facts in {len(summary['suites'])} suites",
        f"positives {c.get('tp', 0) + c.get('fn', 0)}: "
        f"detected {c.get('tp', 0)}, missed {c.get('fn', 0)}",
        f"precision          {fmt('precision')}",
        f"recall             {fmt('recall')}",
        f"F1                 {fmt('f1')}",
        f"FP rate, clean     {fmt('false_positive_rate_clean')}  "
        f"({c.get('clean_fp', 0)} of {c.get('clean_tests', 0)})",
        f"FP rate, defective {fmt('false_positive_rate_defective')}  "
        f"({c.get('defective_fp', 0)} of {c.get('negatives', 0)})",
        f"stage attribution  {fmt('stage_attribution')}  (n = {c.get('attr_n', 0)})",
        f"category           {fmt('category')}  (n = {c.get('cat_n', 0)})",
        f"hidden stages      {fmt('hidden_stages_honest')}  (n = {c.get('hidden_n', 0)})",
        "errors: " + ", ".join(f"{k} {v}" for k, v in summary["error_counts"].items()),
    ]
    lines.append(
        f"{'system':<32} {'tests':>6} {'pos':>5} {'found':>6} {'miss':>5} "
        f"{'FP':>4} {'attr':>5} {'cat':>4}"
    )
    for name, s in summary["by_system"].items():
        lines.append(
            f"{name:<32} {s['tests']:>6} {s['positives']:>5} {s['detected']:>6} {s['missed']:>5} "
            f"{s['false_alarms']:>4} {s['misattributed']:>5} {s['wrong_category']:>4}"
        )
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--split", choices=["dev", "heldout", "probe"], required=True)
    parser.add_argument("--out", type=Path, help="results file (default: results/<split>.json)")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    out = args.out or HERE / "results" / f"{args.split}.json"
    if args.split == "heldout":
        check_heldout_hashes()
        if out.exists():
            raise SystemExit(f"{out} exists: the held-out split is run once (see the protocol)")
    started = time.time()
    rows = evaluate(args.split)
    summary = summarise_probes(rows) if args.split == "probe" else summarise(rows)
    summary["split"] = args.split
    summary["seconds"] = round(time.time() - started)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(summary, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(report_probes(summary) if args.split == "probe" else report(summary))
    print(f"Written: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
