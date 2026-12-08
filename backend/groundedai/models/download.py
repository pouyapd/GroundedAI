"""Fetch the pinned ONNX model files once, verified by SHA-256.

Only ``groundedai models download`` calls this; the application never downloads while it
processes documents or questions. A file is written under a temporary name, checked against
the pinned hash and size, and only then renamed into place, so an interrupted or tampered
download never leaves a file that would be loaded.
"""

from __future__ import annotations

import hashlib
import os
from collections.abc import Callable, Iterable
from pathlib import Path

import httpx

from groundedai.models.onnx_models import file_path, missing_files
from groundedai.models.registry import ModelFile, ModelSpec

Progress = Callable[[str], None]


class DownloadError(RuntimeError):
    pass


def file_url(spec: ModelSpec, file: ModelFile) -> str:
    return f"{spec.host}/{spec.repo}/resolve/{spec.revision}/{file.path}"


def download_models(
    specs: Iterable[ModelSpec],
    models_dir: Path,
    *,
    client: httpx.Client | None = None,
    progress: Progress = print,
) -> list[Path]:
    """Download what is missing; return the paths written. Raises DownloadError."""
    owned = client is None
    http = client or httpx.Client(follow_redirects=True, timeout=httpx.Timeout(60.0))
    written: list[Path] = []
    try:
        for spec in specs:
            for file in missing_files(models_dir, spec):
                target = file_path(models_dir, spec, file)
                progress(f"downloading {spec.name}: {file.path} ({file.size / 1e6:.1f} MB)")
                _fetch(http, file_url(spec, file), file, target)
                written.append(target)
            progress(f"{spec.name}: ready ({spec.licence})")
    finally:
        if owned:
            http.close()
    return written


def _fetch(client: httpx.Client, url: str, file: ModelFile, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    digest = hashlib.sha256()
    size = 0
    try:
        with client.stream("GET", url) as response:
            if response.status_code != 200:
                raise DownloadError(f"{url}: HTTP {response.status_code}")
            with partial.open("wb") as handle:
                for block in response.iter_bytes(1 << 20):
                    size += len(block)
                    if size > file.size:
                        raise DownloadError(f"{url}: larger than the pinned {file.size} bytes")
                    digest.update(block)
                    handle.write(block)
        if size != file.size or digest.hexdigest() != file.sha256:
            raise DownloadError(
                f"{url}: the file does not match the pinned size and SHA-256; not installed"
            )
        os.replace(partial, target)
    except httpx.HTTPError as exc:
        raise DownloadError(f"{url}: {type(exc).__name__}") from exc
    finally:
        partial.unlink(missing_ok=True)
