#!/usr/bin/env python3
"""Moduł i CLI do obsługi współdzielonej kolejki paczki (dub_work/batch_queue.json)."""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from pathlib import Path, PurePosixPath

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

try:
    from scripts.dub_pipeline.atomic_io import (
        atomic_write_json,
        atomic_write_text,
        file_lock,
    )
except ImportError:
    from dub_pipeline.atomic_io import (
        atomic_write_json,
        atomic_write_text,
        file_lock,
    )

VALID_STATUSES = ("in_batch", "ready_to_listen", "fixed", "rework")

DEFAULT_BATCH_QUEUE = Path("dub_work/batch_queue.json")
DEFAULT_REVIEW_STATE = Path("dub_work/review_state.json")
DEFAULT_REVIEW_EXPORT = Path("dub_work/review_flagged.txt")


def _now_iso() -> str:
    """Zwraca aktualny znacznik czasu w formacie ISO-8601 ze strefą czasową."""
    return time.strftime("%Y-%m-%dT%H:%M:%S%z")


def _atomic_write_text(path: Path, content: str) -> None:
    """Zapisuje tekst atomowo przez NamedTemporaryFile + os.replace pod blokadą flock."""
    atomic_write_text(path, content)


def _atomic_write_json(path: Path, payload: dict) -> None:
    """Serializuje słownik do JSON i zapisuje go atomowo pod blokadą flock."""
    atomic_write_json(path, payload)


def extract_voice(path: str) -> str:
    """Wyciąga nazwę głosu ze ścieżki pliku WAV (np. local/snd/Hammer3/Polish/X.WAV)."""
    parts = PurePosixPath(path.replace("\\", "/")).parts
    lower_parts = [part.lower() for part in parts]
    for idx in range(len(lower_parts) - 2, -1, -1):
        if lower_parts[idx] == "snd":
            return parts[idx + 1]
    if len(parts) >= 3 and lower_parts[-2] in ("polish", "english", "german", "french"):
        return parts[-3]
    if len(parts) >= 2:
        return parts[-2]
    return ""


def load_review_state(state_path: Path = DEFAULT_REVIEW_STATE) -> dict:
    """Wczytuje rejestr review_state.json bez jego modyfikacji."""
    if not state_path.exists():
        return {"flagged": [], "reviewed": [], "last_file": None}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Uszkodzony plik review_state.json ({state_path}): {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Nieprawidłowy format review_state.json (oczekiwano obiektu): {state_path}")
    return {
        "flagged": list(data.get("flagged", [])),
        "reviewed": list(data.get("reviewed", [])),
        "last_file": data.get("last_file"),
    }


def save_review_state(
    state_path: Path,
    export_path: Path,
    flagged: set[str],
    reviewed: set[str],
    last_file: str | None,
) -> None:
    """Atomowo zapisuje review_state.json oraz review_flagged.txt pod blokadą flock."""
    payload = {
        "flagged": sorted(flagged),
        "reviewed": sorted(reviewed),
        "last_file": last_file,
        "updated_at": _now_iso(),
    }
    export_content = "\n".join(sorted(flagged)) + ("\n" if flagged else "")
    with file_lock(state_path):
        atomic_write_json(state_path, payload, lock=False)
        atomic_write_text(export_path, export_content)


def load_batch_queue(queue_path: Path = DEFAULT_BATCH_QUEUE) -> dict | None:
    """Wczytuje aktywną paczkę z batch_queue.json lub zwraca None, jeśli brak pliku."""
    if not queue_path.exists():
        return None
    data = json.loads(queue_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Nieprawidłowy format batch_queue.json (oczekiwano obiektu): {queue_path}")
    return data


def init_batch(
    voice: str,
    limit: int = 5,
    queue_path: Path = DEFAULT_BATCH_QUEUE,
    state_path: Path = DEFAULT_REVIEW_STATE,
) -> dict:
    """Inicjalizuje paczkę do `limit` oflagowanych linii dla głosu bez dotykania review_state.json."""
    clean_voice = voice.strip()
    if not clean_voice:
        raise ValueError("Nazwa głosu nie może być pusta.")
    if limit <= 0:
        raise ValueError("Limit musi być liczbą dodatnią.")

    state = load_review_state(state_path)
    target_voice = clean_voice.lower()
    selected = [
        path
        for path in state["flagged"]
        if extract_voice(path).lower() == target_voice
    ][:limit]

    now = _now_iso()
    batch = {
        "batch_id": now,
        "voice": clean_voice,
        "updated_at": now,
        "items": [{"path": path, "status": "in_batch"} for path in selected],
    }
    _atomic_write_json(queue_path, batch)
    return batch


def set_item_status(
    path: str,
    status: str,
    note: str | None = None,
    queue_path: Path = DEFAULT_BATCH_QUEUE,
    state_path: Path = DEFAULT_REVIEW_STATE,
    export_path: Path = DEFAULT_REVIEW_EXPORT,
) -> dict:
    """Aktualizuje status linii w paczce; dla `fixed` przenosi ją też do `reviewed`."""
    if status not in VALID_STATUSES:
        raise ValueError(
            f"Nieprawidłowy status '{status}'. Dozwolone: {', '.join(VALID_STATUSES)}"
        )

    with file_lock(queue_path):
        queue = load_batch_queue(queue_path)
        if queue is None:
            raise FileNotFoundError(f"Brak pliku kolejki paczki: {queue_path}")

        target_item = next(
            (item for item in queue.get("items", []) if item.get("path") == path),
            None,
        )
        if target_item is None:
            raise ValueError(f"Ścieżka nie należy do aktywnej paczki: {path}")

        target_item["status"] = status
        if note is not None:
            if note:
                target_item["note"] = note
            else:
                target_item.pop("note", None)

        queue["updated_at"] = _now_iso()
        atomic_write_json(queue_path, queue, lock=False)

    if status in {"fixed", "rework"}:
        with file_lock(state_path):
            state = load_review_state(state_path)
            orig_flagged = set(state["flagged"])
            orig_reviewed = set(state["reviewed"])
            path_lower = path.lower()
            flagged = {p for p in orig_flagged if p.lower() != path_lower}
            reviewed = {p for p in orig_reviewed if p.lower() != path_lower}
            if status == "fixed":
                reviewed.add(path)
            else:
                flagged.add(path)
            if flagged != orig_flagged or reviewed != orig_reviewed:
                payload = {
                    "flagged": sorted(flagged),
                    "reviewed": sorted(reviewed),
                    "last_file": state.get("last_file"),
                    "updated_at": _now_iso(),
                }
                export_content = "\n".join(sorted(flagged)) + ("\n" if flagged else "")
                atomic_write_json(state_path, payload, lock=False)
                atomic_write_text(export_path, export_content)

    return queue


def format_batch_status(queue: dict | None) -> str:
    """Formatuje czytelne podsumowanie aktualnej paczki."""
    if queue is None:
        return "Brak aktywnej paczki (batch_queue.json nie istnieje)."

    items = queue.get("items", [])
    lines = [
        f"Batch: {queue.get('batch_id', '-')} | Głos: {queue.get('voice', '-')} | "
        f"Pozycje: {len(items)} | Aktualizacja: {queue.get('updated_at', '-')}"
    ]
    for item in items:
        note = item.get("note")
        suffix = f" ({note})" if note else ""
        lines.append(f"  [{item.get('status', '?')}] {item.get('path', '')}{suffix}")
    return "\n".join(lines)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parsuje argumenty wiersza poleceń dla batch_queue."""
    parser = argparse.ArgumentParser(
        description="Zarządzanie współdzieloną kolejką paczki dub_work/batch_queue.json."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser(
        "init", help="Inicjalizuje nową paczkę z review_state.json."
    )
    init_parser.add_argument("--voice", required=True, help="Nazwa głosu (np. Hammer3).")
    init_parser.add_argument(
        "--limit", type=int, default=5, help="Maksymalna liczba linii w paczce (domyślnie 5)."
    )
    init_parser.add_argument("--queue", type=Path, default=DEFAULT_BATCH_QUEUE)
    init_parser.add_argument("--state", type=Path, default=DEFAULT_REVIEW_STATE)

    status_set_parser = subparsers.add_parser(
        "set-status", help="Zmienia status wybranej linii w aktywnej paczce."
    )
    status_set_parser.add_argument("--path", required=True, help="Ścieżka pliku WAV z paczki.")
    status_set_parser.add_argument(
        "--status", required=True, choices=VALID_STATUSES, help="Nowy status linii."
    )
    status_set_parser.add_argument("--note", default=None, help="Opcjonalna notatka (np. przy rework).")
    status_set_parser.add_argument("--queue", type=Path, default=DEFAULT_BATCH_QUEUE)
    status_set_parser.add_argument("--state", type=Path, default=DEFAULT_REVIEW_STATE)
    status_set_parser.add_argument("--export", type=Path, default=DEFAULT_REVIEW_EXPORT)

    show_parser = subparsers.add_parser(
        "status", help="Wyświetla stan aktywnej paczki."
    )
    show_parser.add_argument("--queue", type=Path, default=DEFAULT_BATCH_QUEUE)
    show_parser.add_argument("--json", action="store_true", help="Wypisz surowy JSON.")

    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Punkt wejścia CLI."""
    args = parse_args(argv)
    try:
        if args.command == "init":
            batch = init_batch(
                voice=args.voice,
                limit=args.limit,
                queue_path=args.queue,
                state_path=args.state,
            )
            print(format_batch_status(batch))
            return 0

        if args.command == "set-status":
            batch = set_item_status(
                path=args.path,
                status=args.status,
                note=args.note,
                queue_path=args.queue,
                state_path=args.state,
                export_path=args.export,
            )
            print(format_batch_status(batch))
            return 0

        if args.command == "status":
            batch = load_batch_queue(args.queue)
            if args.json:
                print(json.dumps(batch, ensure_ascii=False, indent=2))
            else:
                print(format_batch_status(batch))
            return 0
    except (ValueError, FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"Błąd: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
