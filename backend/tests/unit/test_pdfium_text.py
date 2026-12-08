"""PDFium engine: footnote markers are not read as part of a number or a word."""

from __future__ import annotations

from groundedai.core.text import find_evidence_span, find_normalized_span
from groundedai.ingestion.parsers import parse_pdf


def _pdf(content: str) -> bytes:
    """A one-page PDF (Helvetica) whose page content stream is ``content``."""
    stream = content.encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return bytes(out)


# "until 31 December 2027" followed by footnote 1 (6 pt, raised 5 pt), then more text.
FOOTNOTE_AFTER_YEAR = _pdf(
    "BT /F1 11 Tf 72 700 Td (Devices may be placed on the market until 31 December 2027) Tj "
    "/F1 6 Tf 5 Ts (1) Tj /F1 11 Tf 0 Ts ( provided the conditions are met.) Tj ET"
)
# Digits of normal size are left as they are.
PLAIN_DIGITS = _pdf("BT /F1 11 Tf 72 700 Td (Rule 11 gives class IIb for 2027 devices.) Tj ET")


def _text(pdf: bytes) -> tuple[str, int]:
    parsed = parse_pdf(pdf, max_pages=5, max_chars=10_000, engine="pdfium")
    return parsed.pages[0].text, parsed.footnote_markers


def test_a_raised_footnote_marker_is_kept_apart_from_the_year() -> None:
    text, markers = _text(FOOTNOTE_AFTER_YEAR)
    assert "31 December 2027¹" in text
    assert "20271" not in text
    assert markers == 1


def test_the_pure_python_engine_glues_the_marker_to_the_year() -> None:
    """Why PDFium is the default: pypdf reads the same page as the year 20271."""
    parsed = parse_pdf(FOOTNOTE_AFTER_YEAR, max_pages=5, max_chars=10_000, engine="pypdf")
    assert "20271" in parsed.pages[0].text


def test_digits_of_normal_size_are_not_marked() -> None:
    text, markers = _text(PLAIN_DIGITS)
    assert text == "Rule 11 gives class IIb for 2027 devices."
    assert markers == 0


def test_quotes_still_match_text_with_markers_and_other_spacing() -> None:
    text, _ = _text(FOOTNOTE_AFTER_YEAR)
    # a quote recorded from glued text still matches (NFKC reads ¹ as 1)
    assert find_normalized_span(text, "until 31 December 20271") is not None
    # reference quotes recorded with spurious spaces still locate the passage
    assert find_evidence_span(text, "placed on the mar ket until 31 Dec ember") is not None
    assert find_evidence_span(text, "placed on the market until 1 January") is None
