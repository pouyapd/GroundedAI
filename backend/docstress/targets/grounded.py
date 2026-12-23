"""GroundedAI, the frozen legacy pipeline, as a system under test.

Runs in-process with the settings of the public browser demo ("light" quality: pypdf, BM25 plus
hashing vectors fused with RRF, the extractive answer generator, claim checks), on a temporary
SQLite database. It exposes every stage: the text it extracted per page, the passages given to
the generator and the page it shows next to each quoted statement.
"""

from __future__ import annotations

import logging
import re
import shutil
import tempfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from docstress.render import RenderedDocument
from docstress.targets.base import Citation, Observation, Passage, Target

MARKER = re.compile(r"\s*\[S\d+\]")


class GroundedTarget(Target):
    name = "grounded"

    def __init__(self, **settings: Any) -> None:
        self.overrides = settings
        self._dir: Path | None = None
        self._services: Any = None
        self._files: dict[str, str] = {}  # document id -> filename
        self._failed: dict[str, str] = {}  # filename -> ingestion error

    def describe(self) -> dict[str, Any]:
        from groundedai import __version__

        return {"name": self.name, "version": __version__, "settings": self._settings_record()}

    def _settings_record(self) -> dict[str, Any]:
        return {
            "quality": "light",
            "generation_provider": "extractive-demo",
            "pdf_engine": "pypdf",
            **self.overrides,
        }

    def open(self, documents: Sequence[RenderedDocument]) -> None:
        from groundedai.core.config import Settings
        from groundedai.services.container import build_services

        logging.getLogger("groundedai").setLevel(logging.WARNING)
        logging.getLogger("alembic").setLevel(logging.WARNING)
        self._dir = Path(tempfile.mkdtemp(prefix="docstress-grounded-"))
        settings = Settings(_env_file=None, data_dir=self._dir, **self._settings_record())
        self._services = build_services(settings)
        for document in documents:
            row = self._services.ingestion.ingest_bytes(
                document.filename, "application/pdf", document.pdf, title=document.title
            )
            if row.status == "ready":
                self._files[row.id] = document.filename
            else:
                self._failed[document.filename] = f"{row.error_code}: {row.error_message}"

    def extracted_pages(self) -> dict[str, list[str]]:
        pages: dict[str, list[str]] = {}
        for document_id, filename in self._files.items():
            _, numbered = self._services.ingestion.document_pages(document_id)
            pages[filename] = [text for _, text in numbered]
        return pages

    def ask(self, question: str) -> Observation:
        from groundedai.schemas.query import QueryRequest

        response = self._services.qa.answer(QueryRequest(question=question))
        passages = tuple(
            Passage(
                self._files.get(source.document_id, source.document_title),
                tuple(range(source.page_start, (source.page_end or source.page_start) + 1))
                if source.page_start
                else (),
                source.text,
            )
            for source in response.sources
        )
        answered = response.status == "answered" and bool(response.answer)
        citations: list[Citation] = []
        for claim in response.claims:
            for evidence in claim.evidence:
                page = evidence.page or evidence.page_start
                if page:
                    citations.append(Citation(self._files.get(evidence.document_id, ""), page))
        if answered and not citations:
            citations = [
                Citation(self._files.get(s.document_id, ""), s.page_start)
                for s in response.sources
                if s.cited and s.page_start
            ]
        return Observation(
            answer=MARKER.sub("", response.answer).strip() if answered else None,
            abstained=not answered,
            passages=passages,
            citations=tuple(dict.fromkeys(citations)),
            detail={
                "status": response.status,
                "grounding": response.grounding,
                "refusal": response.refusal.kind if response.refusal else None,
                # What GroundedAI told the user about disagreeing sources; recorded, not scored.
                "conflicts": [conflict.kind for conflict in response.conflicts],
                "warnings": list(response.warnings),
            },
            warned=bool(response.conflicts),
        )

    def close(self) -> None:
        if self._services is not None:
            self._services.close()
            self._services = None
        if self._dir is not None:
            shutil.rmtree(self._dir, ignore_errors=True)
            self._dir = None
