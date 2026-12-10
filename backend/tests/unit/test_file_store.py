"""Storing an upload: whole or not at all, also when the same file arrives twice at once."""

from __future__ import annotations

import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from groundedai.persistence.storage import FileStore

DOCUMENT = "doc_" + "0a" * 10


def test_the_same_file_saved_by_many_threads_at_once(tmp_path: Path) -> None:
    # 2026-12-10: eight uploads of one file at once gave four server errors; the writers shared
    # one temporary file.
    store = FileStore(tmp_path)
    data = b"Widgets are safe. " * 20_000
    with ThreadPoolExecutor(16) as pool:
        list(pool.map(lambda _: store.save(DOCUMENT, ".txt", data), range(48)))
    assert store.load(DOCUMENT, ".txt") == data
    assert [path.name for path in tmp_path.iterdir()] == [f"{DOCUMENT}.txt"]


def test_a_failed_write_leaves_the_old_file_and_no_rest(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = FileStore(tmp_path)
    store.save(DOCUMENT, ".txt", b"old")

    def full(self: Path, data: bytes) -> int:
        raise OSError("no space left on device")

    monkeypatch.setattr(Path, "write_bytes", full)
    with pytest.raises(OSError, match="no space"):
        store.save(DOCUMENT, ".txt", b"new")
    assert store.load(DOCUMENT, ".txt") == b"old"
    assert len(list(tmp_path.iterdir())) == 1


def test_only_old_partial_files_are_cleaned_up(tmp_path: Path) -> None:
    store = FileStore(tmp_path)
    store.save(DOCUMENT, ".txt", b"kept")
    old, fresh = tmp_path / "a.txt.1.part", tmp_path / "b.txt.2.part"
    old.write_bytes(b"x")
    fresh.write_bytes(b"x")
    yesterday = time.time() - 86_400
    os.utime(old, (yesterday, yesterday))
    assert store.remove_partial_files() == 1
    assert not old.exists()
    assert fresh.exists()
    assert store.load(DOCUMENT, ".txt") == b"kept"
