"""How much answer quality is lost when a document is a scan.

    python scripts/eval_scanned.py --dataset evaluation/datasets/groundedai-regdocs-dev-v2 \
        --documents mdcg-2020-3-rev1 mdcg-2019-16-rev1 --out report.json

Each document is printed to images (slightly turned, grey, JPEG) and saved as a PDF without any
text, like the output of an office scanner. The original and the scan are then uploaded to the
real API of two fresh installations with the same settings, and the dataset's questions about
that document are asked of both. Needs the models of ``groundedai models download``
(GROUNDEDAI_MODELS_DIR) and the ``ocr`` extra.

A question counts as correct when the answer has every key fact of the label, as in
scripts/rag_eval.py. "Right page" means that a quote comes from a page of the labelled evidence.
The scans are made by this script: they are cleaner than a worn or photographed page.
"""

from __future__ import annotations

import argparse
import io
import json
import os
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

DPI = 150
TURN_DEGREES = 0.4
JPEG_QUALITY = 70


def as_scan(pdf: bytes) -> bytes:
    """The same pages as pictures: no text layer, slightly turned, grey, compressed."""
    import pypdfium2 as pdfium
    from PIL import Image

    document = pdfium.PdfDocument(pdf)
    pages = []
    try:
        for number in range(len(document)):
            page = document[number].render(scale=DPI / 72).to_pil().convert("L")
            turn = TURN_DEGREES if number % 2 else -TURN_DEGREES
            page = page.rotate(turn, resample=Image.Resampling.BICUBIC, fillcolor=255)
            packed = io.BytesIO()
            page.save(packed, "JPEG", quality=JPEG_QUALITY)
            pages.append(Image.open(io.BytesIO(packed.getvalue())))
    finally:
        document.close()
    out = io.BytesIO()
    pages[0].save(out, "PDF", resolution=DPI, save_all=True, append_images=pages[1:])
    return out.getvalue()


def ask(pdfs: dict[str, bytes], questions: list[Any], models: Path) -> dict[str, Any]:
    """Uploads the documents to a fresh installation and asks every question."""
    from fastapi.testclient import TestClient

    from groundedai.core.config import Settings
    from groundedai.evaluation.metrics import key_fact_recall
    from groundedai.main import create_app

    folder = tempfile.mkdtemp(prefix="scan-eval-")
    settings = Settings(
        _env_file=None,
        data_dir=folder,
        models_dir=models,
        quality="full",
        rate_limit_enabled=False,
    )
    rows, documents = [], {}
    with TestClient(create_app(settings), base_url="http://127.0.0.1") as client:
        for key, data in pdfs.items():
            sent = client.post(
                "/api/v1/documents", files={"file": (f"{key}.pdf", data, "application/pdf")}
            )
            sent.raise_for_status()
            found = client.get(f"/api/v1/documents/{sent.json()['id']}").json()
            documents[key] = {
                name: found.get(name) for name in ("id", "status", "page_count", "ocr_pages")
            }
        for question in questions:
            answer = client.post(
                "/api/v1/query",
                json={
                    "question": question.question,
                    "document_ids": [documents[question.scope[0]]["id"]],
                },
            )
            answer.raise_for_status()
            body = answer.json()
            answered = body["status"] == "answered"
            quoted = {
                evidence["page"]
                for claim in body.get("claims", [])
                for evidence in claim.get("evidence", [])
            }
            rows.append(
                {
                    "question_id": question.id,
                    "expected": question.expected_behavior,
                    "answered": answered,
                    "correct": answered
                    and key_fact_recall(body["answer"] or "", question.answer_must_include) == 1.0,
                    "right_page": bool(quoted & set(question.evidence_pages or [])),
                    "answer": body["answer"],
                }
            )
    answerable = [row for row in rows if row["expected"] == "answer"]
    others = [row for row in rows if row["expected"] == "abstain"]
    shown = [row for row in answerable if row["answered"]]
    return {
        "documents": documents,
        "summary": {
            "answerable": len(answerable),
            "correct": sum(row["correct"] for row in answerable),
            "refused": len(answerable) - len(shown),
            "right_page_of_answered": sum(row["right_page"] for row in shown),
            "unanswerable": len(others),
            "unanswerable_refused": sum(not row["answered"] for row in others),
        },
        "questions": rows,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--documents", nargs="+", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if "-test-" in args.dataset.name:
        parser.error("a held-out test set is not for this comparison")

    from groundedai.core.config import Settings
    from groundedai.evaluation.dataset import load_dataset

    models = Path(os.environ.get("GROUNDEDAI_MODELS_DIR") or Settings().resolved_models_dir)
    dataset = load_dataset(args.dataset)
    originals = {
        item.key: (args.dataset / item.file).read_bytes()
        for item in dataset.manifest.documents
        if item.key in args.documents
    }
    questions = [
        question
        for question in dataset.questions
        if len(question.scope or []) == 1
        and question.scope[0] in originals
        and question.expected_behavior in ("answer", "abstain")
    ]
    report: dict[str, Any] = {
        "dataset": dataset.manifest.name,
        "scan": {"dpi": DPI, "turn_degrees": TURN_DEGREES, "jpeg_quality": JPEG_QUALITY},
        "original": ask(originals, questions, models),
        "scanned": ask({key: as_scan(pdf) for key, pdf in originals.items()}, questions, models),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps(report, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    for kind in ("original", "scanned"):
        print(kind, json.dumps(report[kind]["summary"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
