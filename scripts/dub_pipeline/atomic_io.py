#!/usr/bin/env python3
"""Wspólny moduł atomowego zapisu plików (NamedTemporaryFile + os.replace) z blokadą fcntl.flock."""

from __future__ import annotations

import fcntl
import json
import os
import stat
import tempfile
from contextlib import contextmanager, nullcontext
from pathlib import Path
from typing import Any, Callable, Iterator


def _lock_path_for(path: Path) -> Path:
    return path.with_name(f"{path.name}.lock")


@contextmanager
def file_lock(path: Path, *, shared: bool = False) -> Iterator[None]:
    """Zakłada doradczą blokadę fcntl.flock na pliku pomocniczym `<path>.lock`."""
    lock_path = _lock_path_for(path)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    mode = fcntl.LOCK_SH if shared else fcntl.LOCK_EX
    with lock_path.open("a+", encoding="utf-8") as lock_file:
        fcntl.flock(lock_file.fileno(), mode)
        try:
            yield
        finally:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)


def atomic_write_bytes(path: Path, data: bytes, *, lock: bool = True) -> Path:
    """Atomowo zapisuje bajty przez plik tymczasowy w katalogu docelowym i os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    guard = file_lock(path) if lock else nullcontext()
    with guard:
        tmp_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb",
                dir=path.parent,
                prefix=f".{path.name}.",
                suffix=".tmp",
                delete=False,
            ) as tmp_file:
                tmp_path = Path(tmp_file.name)
                tmp_file.write(data)
                tmp_file.flush()
                os.fsync(tmp_file.fileno())
            if path.exists():
                os.chmod(tmp_path, stat.S_IMODE(path.stat().st_mode))
            os.replace(tmp_path, path)
            tmp_path = None
        finally:
            if tmp_path is not None:
                tmp_path.unlink(missing_ok=True)
    return path


def atomic_write_text(
    path: Path,
    text: str,
    *,
    encoding: str = "utf-8",
    lock: bool = True,
) -> Path:
    """Atomowo zapisuje tekst UTF-8 przez plik tymczasowy w katalogu docelowym i os.replace."""
    return atomic_write_bytes(path, text.encode(encoding), lock=lock)


def atomic_write_json(
    path: Path,
    payload: Any,
    *,
    indent: int = 2,
    ensure_ascii: bool = False,
    allow_nan: bool = True,
    trailing_newline: bool = True,
    lock: bool = True,
) -> Path:
    """Serializuje obiekt do JSON i zapisuje go atomowo pod blokadą flock."""
    content = json.dumps(payload, ensure_ascii=ensure_ascii, indent=indent, allow_nan=allow_nan)
    if trailing_newline:
        content += "\n"
    return atomic_write_text(path, content, encoding="utf-8", lock=lock)


def locked_read_modify_write_json(
    path: Path,
    modifier: Callable[[Any], Any],
    *,
    default_factory: Callable[[], Any] = dict,
    indent: int = 2,
    ensure_ascii: bool = False,
) -> Any:
    """Wykonuje atomowy cykl read-modify-write pliku JSON pod wyłączną blokadą fcntl.flock."""
    with file_lock(path):
        if path.is_file():
            data = json.loads(path.read_text(encoding="utf-8"))
        else:
            data = default_factory()
        updated = modifier(data)
        atomic_write_json(
            path,
            updated,
            indent=indent,
            ensure_ascii=ensure_ascii,
            lock=False,
        )
        return updated
