#!/usr/bin/env python3
"""Pomocnik środowiska uruchomieniowego dla komponentów ML/MCP pipeline'u QA."""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path
from typing import Sequence

REPO_DIR = Path(__file__).resolve().parents[2]
REEXEC_ENV_VAR = "THIEF_QA_REEXEC"


def _has_module(name: str) -> bool:
    try:
        return importlib.util.find_spec(name) is not None
    except (ModuleNotFoundError, ValueError):
        return False


def has_all_modules(required_modules: Sequence[str]) -> bool:
    """Zwraca True, jeśli wszystkie wskazane moduły są dostępne w bieżącym interpreterze."""
    return all(_has_module(mod) for mod in required_modules)


def ensure_qa_venv(
    required_modules: Sequence[str] = ("faster_whisper",),
    *,
    argv: Sequence[str] | None = None,
    allow_whisper_venv: bool = False,
    repo_dir: Path = REPO_DIR,
) -> None:
    """Jeśli brakuje wymaganych modułów ML/MCP, przełącza proces na `.venv-qa/bin/python`."""
    if has_all_modules(required_modules):
        return
    if os.environ.get(REEXEC_ENV_VAR) == "1":
        return

    candidates = [repo_dir / ".venv-qa" / "bin" / "python"]
    if allow_whisper_venv:
        candidates.append(repo_dir / "dub_work" / ".venv_whisper" / "bin" / "python")

    current_prefix = Path(sys.prefix).resolve()
    current_exe = os.path.abspath(sys.executable)

    for venv_python in candidates:
        if not venv_python.is_file():
            continue
        venv_root = venv_python.parent.parent.resolve()
        if current_prefix == venv_root or current_exe == os.path.abspath(str(venv_python)):
            continue

        os.environ[REEXEC_ENV_VAR] = "1"
        target_argv = list(argv) if argv is not None else list(sys.argv)
        os.execv(str(venv_python), [str(venv_python), *target_argv])
        return

    missing = [mod for mod in required_modules if not _has_module(mod)]
    raise RuntimeError(
        f"Brak wymaganych modułów ({', '.join(missing)}) oraz środowiska .venv-qa w "
        f"{repo_dir / '.venv-qa'}. Utwórz i skonfiguruj .venv-qa przed uruchomieniem."
    )
