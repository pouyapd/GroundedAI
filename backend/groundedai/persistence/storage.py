"""Storage for original uploaded files (needed for safe re-ingestion).

File names are derived only from the server-generated document id and an
allow-listed extension, so user-supplied names can never influence the path.
"""

from __future__ import annotations

import re
import secrets
import time
from pathlib import Path

DOCUMENT_ID_RE = re.compile(r"^doc_[0-9a-f]{20}$")
ALLOWED_EXTENSIONS = frozenset({".pdf", ".txt", ".md"})
# Text read by OCR from a stored PDF, kept next to it (written by the server, never uploaded).
OCR_TEXT_EXTENSION = ".ocr.json"
_STORED_EXTENSIONS = ALLOWED_EXTENSIONS | {OCR_TEXT_EXTENSION}

PARTIAL_SUFFIX = ".part"
PARTIAL_MAX_AGE_S = 3600.0


class FileStore:
    def __init__(self, root: Path):
        self.root = root.resolve()

    def _path(self, document_id: str, extension: str) -> Path:
        if not DOCUMENT_ID_RE.fullmatch(document_id):
            raise ValueError("invalid document id")
        if extension not in _STORED_EXTENSIONS:
            raise ValueError("invalid extension")
        path = (self.root / f"{document_id}{extension}").resolve()
        if path.parent != self.root:  # defence in depth; cannot happen with the checks above
            raise ValueError("path escapes storage root")
        return path

    def save(self, document_id: str, extension: str, data: bytes) -> Path:
        """Write the file whole or not at all.

        Each write has a temporary file of its own: the same file uploaded twice at once has the
        same name, and sharing the temporary file failed on Windows ("used by another process")
        and could mix two half-written files elsewhere."""
        self.root.mkdir(parents=True, exist_ok=True)
        path = self._path(document_id, extension)
        temporary = path.with_name(f"{path.name}.{secrets.token_hex(8)}{PARTIAL_SUFFIX}")
        try:
            temporary.write_bytes(data)
            for attempt in range(20):
                try:
                    temporary.replace(path)
                    break
                except PermissionError:  # Windows: another request is writing or reading it
                    if attempt == 19:
                        raise
                    time.sleep(0.05)
        finally:
            temporary.unlink(missing_ok=True)
        return path

    def remove_partial_files(self) -> int:
        """Delete what writes that were cut off (a crash, a full disk) left behind."""
        removed = 0
        if self.root.is_dir():
            for path in self.root.glob(f"*{PARTIAL_SUFFIX}"):
                try:
                    if time.time() - path.stat().st_mtime > PARTIAL_MAX_AGE_S:
                        path.unlink()
                        removed += 1
                except OSError:
                    continue  # in use, or already gone
        return removed

    def load(self, document_id: str, extension: str) -> bytes:
        return self._path(document_id, extension).read_bytes()

    def exists(self, document_id: str, extension: str) -> bool:
        return self._path(document_id, extension).is_file()

    def delete(self, document_id: str, extension: str) -> None:
        self._path(document_id, extension).unlink(missing_ok=True)
