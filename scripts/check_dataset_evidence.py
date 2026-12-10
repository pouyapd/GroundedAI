"""Check that every evidence quote of a dataset occurs in its document, on the recorded page.

    python scripts/check_dataset_evidence.py evaluation/datasets/groundedai-mdr-dev-v1
    python scripts/check_dataset_evidence.py evaluation/datasets/*mdr*

Each quote is looked up in the text GroundedAI extracts from the document, with both text
clean-up versions (v1 and v2) and both PDF engines (pdfium and pypdf), using the same matching
as the evaluation (case, whitespace and bullets ignored). A quote that is missing under any
combination, or that starts on another page than ``evidence_pages`` says, is reported and the
exit status is 1. Run it after writing or editing questions and before any evaluation run, so a
label error is not mistaken for a model error.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from groundedai.core.text import find_evidence_span  # noqa: E402
from groundedai.evaluation.dataset import DatasetError, load_dataset  # noqa: E402
from groundedai.ingestion.chunking import PageSpan, join_pages  # noqa: E402
from groundedai.ingestion.parsers import parse_document  # noqa: E402

CLEANUPS = ("v1", "v2")
# Quotes must be found in the text of both PDF engines.
ENGINES = ("pdfium", "pypdf")
MAX_PAGES = 2000
MAX_CHARS = 10_000_000


def _page_of(offset: int, spans: list[PageSpan]) -> int | None:
    for span in spans:
        if span.start <= offset < span.end:
            return span.number
    return None


def check(root: Path) -> list[str]:
    dataset = load_dataset(root)
    texts: dict[tuple[str, str], tuple[str, list[PageSpan]]] = {}
    variants = [(cleanup, engine) for cleanup in CLEANUPS for engine in ENGINES]
    for key, document in dataset.documents.items():
        data = dataset.document_bytes(key)
        for cleanup, engine in variants:
            parsed = parse_document(
                data,
                Path(document.file).suffix.lower(),
                max_pages=MAX_PAGES,
                max_chars=MAX_CHARS,
                cleanup=cleanup,
                engine=engine,
            )
            texts[(key, f"{cleanup}/{engine}")] = join_pages(parsed.pages, cleanup)

    problems: list[str] = []
    for question in dataset.questions:
        pages = question.evidence_pages
        if pages and len(pages) != len(question.evidence):
            problems.append(
                f"{question.id}: {len(pages)} pages for {len(question.evidence)} quotes"
            )
        for index, item in enumerate(question.evidence):
            for cleanup in (f"{c}/{e}" for c, e in variants):
                text, spans = texts[(item.doc, cleanup)]
                found = find_evidence_span(text, item.quote)
                if found is None:
                    problems.append(
                        f"{question.id}: quote not in {item.doc} (cleanup {cleanup}): "
                        f"{item.quote[:70]!r}"
                    )
                    continue
                if index < len(pages) and pages[index] is not None:
                    actual = _page_of(found[0], spans)
                    # A quote that recurs (a list heading on many pages) is right when one of
                    # its occurrences is on the recorded page, not only the first one.
                    on_page = any(
                        span.number == pages[index]
                        and find_evidence_span(text[span.start : span.end], item.quote)
                        for span in spans
                    )
                    if actual != pages[index] and not on_page:
                        problems.append(
                            f"{question.id}: quote {index + 1} is on page {actual}, "
                            f"not {pages[index]} (cleanup {cleanup})"
                        )
    return problems


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("datasets", nargs="+", type=Path)
    args = parser.parse_args()
    failed = False
    for root in args.datasets:
        try:
            problems = check(root)
        except DatasetError as exc:
            print(f"{root}: {exc}")
            failed = True
            continue
        count = len(load_dataset(root, verify_hashes=False).questions)
        if problems:
            failed = True
            print(f"{root}: {len(problems)} problem(s) in {count} questions")
            for problem in problems:
                print(f"  {problem}")
        else:
            print(
                f"{root}: ok ({count} questions, every quote found on its page, "
                "both clean-ups, both PDF engines)"
            )
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
