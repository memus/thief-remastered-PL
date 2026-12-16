#!/usr/bin/env python3
"""Interaktywny odtwarzacz TUI do przeglądu i oznaczania plików WAV (mpv + curses)."""

from __future__ import annotations

import argparse
import curses
import json
import os
import shutil
import subprocess
import sys
import textwrap
import time
import zipfile
from pathlib import Path, PurePosixPath

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

try:
    from scripts import batch_queue
    from scripts.dub_pipeline.atomic_io import (
        atomic_write_bytes,
        atomic_write_json,
        atomic_write_text,
        file_lock,
    )
    from scripts.dub_pipeline.config import PipelineConfig
    from scripts.dub_pipeline.state import key_from_wav_path, load_pipeline_state, save_pipeline_state
    from scripts.game_paths import resolve_game_dir
except ImportError:
    import batch_queue
    from dub_pipeline.atomic_io import (
        atomic_write_bytes,
        atomic_write_json,
        atomic_write_text,
        file_lock,
    )
    from dub_pipeline.config import PipelineConfig
    from dub_pipeline.state import key_from_wav_path, load_pipeline_state, save_pipeline_state
    from game_paths import resolve_game_dir

DEFAULT_ROOT = Path("local/snd")
DEFAULT_STATE = Path("dub_work/review_state.json")
DEFAULT_EXPORT = Path("dub_work/review_flagged.txt")
DEFAULT_MANIFEST = Path("dub_work/manifest.json")
DEFAULT_STT_DIR = Path("dub_work/stt")
DEFAULT_SRC_DIR = Path("dub_work/src")
DEFAULT_REF_DIR = Path("dub_work/ref")

BATCH_STATUS_ICONS = {
    "in_batch": "…",
    "ready_to_listen": "●",
    "fixed": "✓",
    "rework": "!",
}


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="TUI do odsłuchu plików WAV przez mpv i oznaczania plików do poprawy."
    )
    parser.add_argument(
        "paths",
        nargs="*",
        type=Path,
        default=[DEFAULT_ROOT],
        help="Katalogi lub pliki WAV do przeglądu (domyślnie: local/snd).",
    )
    parser.add_argument(
        "--state",
        type=Path,
        default=DEFAULT_STATE,
        help=f"Plik stanu sesji JSON (domyślnie: {DEFAULT_STATE}).",
    )
    parser.add_argument(
        "--export",
        type=Path,
        default=DEFAULT_EXPORT,
        help=f"Plik tekstowy z listą oznaczonych plików (domyślnie: {DEFAULT_EXPORT}).",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=DEFAULT_MANIFEST,
        help=f"Opcjonalny manifest dubbingu do podglądu tekstu PL (domyślnie: {DEFAULT_MANIFEST}).",
    )
    parser.add_argument(
        "--stt-dir",
        type=Path,
        default=DEFAULT_STT_DIR,
        help=f"Katalog cache STT do podglądu tekstu EN (domyślnie: {DEFAULT_STT_DIR}).",
    )
    parser.add_argument(
        "--src-dir",
        type=Path,
        default=DEFAULT_SRC_DIR,
        help=f"Katalog z oryginalnymi plikami WAV EN (domyślnie: {DEFAULT_SRC_DIR}).",
    )
    parser.add_argument(
        "--ref-dir",
        type=Path,
        default=DEFAULT_REF_DIR,
        help=f"Katalog zapasowy z referencyjnymi plikami WAV EN (domyślnie: {DEFAULT_REF_DIR}).",
    )
    parser.add_argument(
        "--game-dir",
        type=Path,
        default=None,
        help="Katalog gry z archiwami .kpf do ekstrakcji brakujących WAV EN (domyślnie: auto-detekcja THIEF_GAME_DIR / .env / Steam).",
    )
    parser.add_argument(
        "--voice",
        type=str,
        default=None,
        help="Filtruj tylko wybrany podkatalog głosu (np. Garrett).",
    )
    parser.add_argument(
        "--batch",
        action="store_true",
        help="Uruchom TUI bezpośrednio w widoku aktywnej paczki (dub_work/batch_queue.json).",
    )
    parser.add_argument(
        "--batch-queue",
        type=Path,
        default=batch_queue.DEFAULT_BATCH_QUEUE,
        help=f"Plik kolejki aktywnej paczki JSON (domyślnie: {batch_queue.DEFAULT_BATCH_QUEUE}).",
    )
    parser.add_argument(
        "--pipeline-state",
        type=Path,
        default=None,
        help="Plik stanu pipeline'u AI (domyślnie: THIEF_PIPELINE_STATE / dub_work/pipeline_state.json).",
    )
    return parser.parse_args(argv)


def collect_wav_files(paths: list[Path], voice_filter: str | None) -> list[Path]:
    files: list[Path] = []
    for base in paths:
        if not base.exists():
            continue
        if base.is_file() and base.suffix.lower() == ".wav":
            files.append(base)
        elif base.is_dir():
            for p in base.rglob("*"):
                if p.is_file() and p.suffix.lower() == ".wav":
                    if voice_filter and voice_filter.lower() not in [
                        part.lower() for part in p.parts
                    ]:
                        continue
                    files.append(p)
    unique = sorted(set(files), key=lambda p: p.as_posix().lower())
    return unique


def load_manifest_texts(manifest_path: Path) -> dict[str, str]:
    if not manifest_path.exists():
        return {}
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    texts: dict[str, str] = {}
    for item in data.get("items", {}).values():
        rel = item.get("target_rel_path")
        text_pl = item.get("text_tts") or item.get("text_pl")
        if rel and text_pl:
            clean = " ".join(text_pl.split())
            texts[rel.lower()] = clean
            texts[f"local/{rel}".lower()] = clean
    return texts


def load_override_texts(overrides_dir: Path) -> dict[str, str]:
    """Load TTS scripts (including expression tags) from dub_work/overrides/*.json."""
    if not overrides_dir.is_dir():
        return {}
    texts: dict[str, str] = {}
    for json_file in overrides_dir.glob("*.json"):
        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        voice = str(data.get("voice") or json_file.stem).lower()
        for item in data.get("items", {}).values():
            filename = item.get("filename")
            tts_text = item.get("text_tts")
            if filename and tts_text:
                clean = " ".join(str(tts_text).split())
                rel = f"snd/{voice}/polish/{str(filename).lower()}"
                texts[rel] = clean
                texts[f"local/{rel}"] = clean
    return texts


def load_pl_texts(manifest_path: Path, overrides_dir: Path | None = None) -> dict[str, str]:
    """Ładuje teksty PL z manifestu oraz katalogu overrides."""
    texts = load_manifest_texts(manifest_path)
    resolved_overrides = (
        overrides_dir if overrides_dir is not None else manifest_path.parent / "overrides"
    )
    texts.update(load_override_texts(resolved_overrides))
    return texts


def load_stt_texts(stt_dir: Path) -> dict[str, str]:
    if not stt_dir.is_dir():
        return {}
    texts: dict[str, str] = {}
    for json_file in stt_dir.glob("*.json"):
        try:
            data = json.loads(json_file.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        voice = str(data.get("voice") or json_file.stem).lower()
        for item in data.get("items", {}).values():
            filename = item.get("filename")
            en_text = item.get("text") or item.get("annotated_text")
            if filename and en_text:
                clean = " ".join(str(en_text).split())
                texts[f"{voice}/{str(filename).lower()}"] = clean
    return texts


def load_state(state_path: Path) -> dict:
    return batch_queue.load_review_state(state_path)


def save_state(
    state_path: Path,
    export_path: Path,
    flagged: set[str],
    reviewed: set[str],
    last_file: str | None,
) -> None:
    batch_queue.save_review_state(state_path, export_path, flagged, reviewed, last_file)


class EnglishWavResolver:
    """Znajduje (i w razie potrzeby wypakowuje z KPF) oryginalne pliki WAV EN."""

    def __init__(self, src_dir: Path, ref_dir: Path, game_dir: Path | None) -> None:
        self.src_dir = src_dir
        self.ref_dir = ref_dir
        self.game_dir = game_dir
        self._kpf_index: dict[str, tuple[Path, str, str, str]] | None = None
        self._dir_cache: dict[Path, dict[str, Path]] = {}

    @staticmethod
    def _extract_voice_and_name(path: str) -> tuple[str, str]:
        name = PurePosixPath(path.replace("\\", "/")).name
        return batch_queue.extract_voice(path), name

    def _find_in_dir(self, directory: Path, filename: str) -> Path | None:
        direct = directory / filename
        if direct.is_file():
            return direct
        if not directory.is_dir():
            return None
        cached = self._dir_cache.get(directory)
        if cached is None:
            cached = {
                entry.name.lower(): entry
                for entry in directory.iterdir()
                if entry.is_file()
            }
            self._dir_cache[directory] = cached
        return cached.get(filename.lower())

    def _find_voice_file(self, base_dir: Path, voice: str, filename: str) -> Path | None:
        if not voice or not base_dir.is_dir():
            return None
        direct_dir = base_dir / voice
        found = self._find_in_dir(direct_dir, filename)
        if found is not None:
            return found
        voice_low = voice.lower()
        for entry in base_dir.iterdir():
            if entry.is_dir() and entry.name.lower() == voice_low:
                return self._find_in_dir(entry, filename)
        return None

    def _ensure_kpf_index(self) -> dict[str, tuple[Path, str, str, str]]:
        if self._kpf_index is not None:
            return self._kpf_index
        index: dict[str, tuple[Path, str, str, str]] = {}
        if self.game_dir is None:
            self._kpf_index = index
            return index
        kpf_specs = [
            (self.game_dir / "thief.kpf", False),
            (self.game_dir / "fms" / "thief-ttm.kpf", True),
        ]
        for kpf_path, is_ttm in kpf_specs:
            if not kpf_path.is_file():
                continue
            try:
                with zipfile.ZipFile(kpf_path, "r") as zf:
                    for name in zf.namelist():
                        parts = name.split("/")
                        if not parts[-1].lower().endswith(".wav"):
                            continue
                        if is_ttm:
                            if len(parts) == 3 and parts[0].lower() == "snd":
                                key = f"{parts[1].lower()}/{parts[2].lower()}"
                                index.setdefault(key, (kpf_path, name, parts[1], parts[2]))
                        elif (
                            len(parts) == 4
                            and parts[0].lower() == "snd"
                            and parts[2].lower() == "english"
                        ):
                            key = f"{parts[1].lower()}/{parts[3].lower()}"
                            index.setdefault(key, (kpf_path, name, parts[1], parts[3]))
            except (OSError, zipfile.BadZipFile):
                continue
        self._kpf_index = index
        return index

    def resolve(self, pl_path: str) -> str | None:
        p = Path(pl_path)
        if len(p.parts) >= 2 and p.parts[-2].lower() == "polish":
            sibling_en = self._find_in_dir(p.parent.parent / "English", p.name)
            if sibling_en is not None:
                return sibling_en.as_posix()

        voice, filename = self._extract_voice_and_name(pl_path)
        for base_dir in (self.src_dir, self.ref_dir):
            found = self._find_voice_file(base_dir, voice, filename)
            if found is not None:
                return found.as_posix()

        if not voice:
            return None
        entry = self._ensure_kpf_index().get(f"{voice.lower()}/{filename.lower()}")
        if entry is None:
            return None
        kpf_path, inner_path, exact_voice, exact_filename = entry
        dest_path = self.src_dir / exact_voice / exact_filename
        try:
            with zipfile.ZipFile(kpf_path, "r") as zf:
                data = zf.read(inner_path)
            atomic_write_bytes(dest_path, data)
            self._dir_cache.pop(dest_path.parent, None)
            return dest_path.as_posix()
        except (OSError, KeyError, zipfile.BadZipFile):
            return None


class WavReviewTUI:
    def __init__(
        self,
        stdscr: curses.window,
        files: list[Path],
        state_path: Path,
        export_path: Path,
        texts_pl: dict[str, str],
        texts_en: dict[str, str],
        en_resolver: EnglishWavResolver,
        batch_queue_path: Path = batch_queue.DEFAULT_BATCH_QUEUE,
        batch_mode: bool = False,
        manifest_path: Path = DEFAULT_MANIFEST,
        overrides_dir: Path | None = None,
        pipeline_state_path: Path | None = None,
    ) -> None:
        self.stdscr = stdscr
        self.all_files = [f.as_posix() for f in files]
        self.state_path = state_path
        self.export_path = export_path
        self.texts_pl = texts_pl
        self.texts_en = texts_en
        self.en_resolver = en_resolver
        self.batch_queue_path = batch_queue_path
        self.manifest_path = manifest_path
        self.overrides_dir = (
            overrides_dir if overrides_dir is not None else manifest_path.parent / "overrides"
        )
        self.pipeline_state_path = (
            pipeline_state_path
            if pipeline_state_path is not None
            else PipelineConfig.from_env().pipeline_state_path
        )

        state = load_state(state_path)
        self.flagged: set[str] = set(state["flagged"])
        self.reviewed: set[str] = set(state["reviewed"])
        self._disk_flagged: set[str] = set(state["flagged"])
        self._disk_reviewed: set[str] = set(state["reviewed"])
        self._state_mtime: int | None = self._get_state_mtime()

        self.batch_queue: dict | None = self._safe_load_batch_queue()
        self._batch_mtime: int | None = self._get_batch_mtime()
        self.pipeline_state: dict = self._safe_load_pipeline_state()
        self._pipeline_mtime: int | None = self._get_pipeline_mtime()
        self.batch_mode = bool(batch_mode)
        self.files = self._compute_visible_files()

        self.cursor = self._initial_cursor(state.get("last_file"))
        self.scroll_offset = 0
        self.playing_idx: int | None = None
        self.proc: subprocess.Popen[bytes] | None = None
        self.lang = "pl"
        self.status_msg = "Gotowy"
        self.quit_btn_rect: tuple[int, int, int] | None = None  # (y, x1, x2)

    def _get_state_mtime(self) -> int | None:
        """Zwraca mtime_ns pliku review_state.json lub None, jeśli nie istnieje."""
        try:
            return self.state_path.stat().st_mtime_ns
        except OSError:
            return None

    def _merge_review_state_from_disk(self, disk_state: dict) -> None:
        """Scala zewnętrzne zmiany w review_state.json z lokalnymi zmianami w TUI (3-way merge)."""
        disk_flagged = set(disk_state.get("flagged", []))
        disk_reviewed = set(disk_state.get("reviewed", []))

        added_flagged = self.flagged - self._disk_flagged
        removed_flagged = self._disk_flagged - self.flagged
        added_reviewed = self.reviewed - self._disk_reviewed
        removed_reviewed = self._disk_reviewed - self.reviewed

        self.flagged = (disk_flagged | added_flagged) - removed_flagged - added_reviewed
        self.reviewed = (disk_reviewed | added_reviewed) - removed_reviewed - added_flagged
        self._disk_flagged = disk_flagged
        self._disk_reviewed = disk_reviewed

    def _save_state_on_exit(self, last_file: str | None) -> None:
        """Pod blokadą flock scala zewnętrzne zmiany z dysku i zapisuje stan przy wyjściu."""
        with file_lock(self.state_path):
            if self.state_path.exists():
                disk_state = load_state(self.state_path)
                self._merge_review_state_from_disk(disk_state)
            payload = {
                "flagged": sorted(self.flagged),
                "reviewed": sorted(self.reviewed),
                "last_file": last_file,
                "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            }
            content = "\n".join(sorted(self.flagged)) + ("\n" if self.flagged else "")
            atomic_write_json(self.state_path, payload, lock=False)
            atomic_write_text(self.export_path, content)

    def _get_batch_mtime(self) -> int | None:
        """Zwraca mtime_ns pliku batch_queue.json lub None, jeśli nie istnieje."""
        try:
            return self.batch_queue_path.stat().st_mtime_ns
        except OSError:
            return None

    def _safe_load_batch_queue(self) -> dict | None:
        """Bezpiecznie wczytuje kolejkę paczki z dysku."""
        try:
            return batch_queue.load_batch_queue(self.batch_queue_path)
        except (OSError, json.JSONDecodeError):
            return None

    def _get_pipeline_mtime(self) -> int | None:
        try:
            return self.pipeline_state_path.stat().st_mtime_ns
        except OSError:
            return None

    def _safe_load_pipeline_state(self) -> dict:
        try:
            if not self.pipeline_state_path.is_file():
                return {"schema_version": 1, "lines": {}}
            return load_pipeline_state(self.pipeline_state_path)
        except (OSError, ValueError, json.JSONDecodeError):
            return {"schema_version": 1, "lines": {}}

    def _pipeline_line(self, path: str) -> dict | None:
        lines = self.pipeline_state.get("lines")
        if not isinstance(lines, dict):
            return None
        line = lines.get(key_from_wav_path(path))
        return line if isinstance(line, dict) else None

    def _ai_badge_for_path(self, path: str) -> str:
        item = self._batch_items_by_path().get(path, {})
        ai_status = item.get("ai_status")
        if not ai_status:
            line = self._pipeline_line(path)
            ai_status = line.get("status") if line else None
        if ai_status == "qa_passed":
            return "[AI✓]"
        if ai_status == "manual_review":
            return "[AI!]"
        return ""

    def _candidate_info(self, path: str) -> tuple[int, int, str | None, str | None]:
        """Zwraca (k_1based, total, active_text_tts, ai_summary) dla ścieżki."""
        line = self._pipeline_line(path)
        item = self._batch_items_by_path().get(path, {})
        ai_note = item.get("ai_note")
        if not line:
            return 0, 0, None, str(ai_note) if ai_note else None
        candidates = line.get("candidates") or []
        if not isinstance(candidates, list) or not candidates:
            reason = ai_note or line.get("escalation_reason")
            return 0, 0, None, str(reason) if reason else None
        active_id = line.get("active_candidate")
        idx = next(
            (i for i, c in enumerate(candidates) if isinstance(c, dict) and c.get("id") == active_id),
            0,
        )
        cand = candidates[idx] if isinstance(candidates[idx], dict) else {}
        text_tts = cand.get("text_tts")
        summary = ai_note or line.get("escalation_reason")
        return idx + 1, len(candidates), str(text_tts) if text_tts else None, str(summary) if summary else None

    def _batch_items_by_path(self) -> dict[str, dict]:
        """Mapuje ścieżki aktywnej paczki na ich obiekty z batch_queue.json."""
        if not self.batch_queue:
            return {}
        return {
            item["path"]: item
            for item in self.batch_queue.get("items", [])
            if item.get("path")
        }

    def _compute_visible_files(self) -> list[str]:
        """Zwraca listę plików widocznych w bieżącym trybie (wszystkie vs paczka)."""
        if self.batch_mode:
            if not self.batch_queue:
                return []
            return [
                item["path"]
                for item in self.batch_queue.get("items", [])
                if item.get("path")
            ]
        return list(self.all_files)

    def _initial_cursor(self, last_file: str | None) -> int:
        """Wyznacza początkową pozycję kursora dla trybu zwykłego lub paczki."""
        if self.batch_mode:
            ready_idx = self._find_first_ready_index()
            return ready_idx if ready_idx is not None else 0
        return self._find_resume_index(last_file)

    def _find_first_ready_index(self) -> int | None:
        """Zwraca indeks pierwszej pozycji o statusie ready_to_listen w self.files."""
        items_map = self._batch_items_by_path()
        for idx, path in enumerate(self.files):
            if items_map.get(path, {}).get("status") == "ready_to_listen":
                return idx
        return None

    def _is_playing(self) -> bool:
        """Sprawdza, czy proces mpv jest aktualnie uruchomiony."""
        return self.proc is not None and self.proc.poll() is None

    def _current_playing_path(self) -> str | None:
        """Zwraca ścieżkę aktualnie odtwarzanego pliku lub None."""
        if self.playing_idx is not None and 0 <= self.playing_idx < len(self.files):
            return self.files[self.playing_idx]
        return None

    def _sync_playing_idx(self, playing_path: str | None) -> None:
        """Aktualizuje playing_idx po przebudowie listy self.files."""
        if playing_path and playing_path in self.files:
            self.playing_idx = self.files.index(playing_path)
        else:
            self.playing_idx = None

    def _active_note(self) -> str:
        """Zwraca notatkę lub podsumowanie AI aktywnej pozycji lub pusty napis."""
        if not self.files or not (0 <= self.cursor < len(self.files)):
            return ""
        cur_path = self.files[self.cursor]
        parts: list[str] = []
        if self.batch_mode:
            item = self._batch_items_by_path().get(cur_path, {})
            if item.get("note"):
                parts.append(f"Notatka: {item['note']}")
        _, _, _, ai_summary = self._candidate_info(cur_path)
        if ai_summary:
            parts.append(f"QA: {ai_summary}")
        return " | ".join(parts)

    def _list_top(self) -> int:
        """Zwraca indeks pierwszego wiersza listy plików."""
        return 5 if self._active_note() else 4

    def _get_texts(self, path: str) -> tuple[str, str]:
        low = path.lower()
        pl = self.texts_pl.get(low, "")
        if not pl:
            idx = low.find("snd/")
            if idx != -1:
                pl = self.texts_pl.get(low[idx:], "")

        voice = batch_queue.extract_voice(low)
        filename = PurePosixPath(low.replace("\\", "/")).name
        en = self.texts_en.get(f"{voice}/{filename}", "") if voice else ""
        return pl, en

    @staticmethod
    def _short_label(path: str) -> str:
        if path.startswith("local/snd/"):
            return path[len("local/snd/"):]
        return path

    def _find_resume_index(self, last_file: str | None) -> int:
        if last_file and last_file in self.files:
            idx = self.files.index(last_file)
            if last_file in self.reviewed and idx + 1 < len(self.files):
                return idx + 1
            return idx
        for i, path in enumerate(self.files):
            if path not in self.reviewed and path not in self.flagged:
                return i
        return 0

    def _stop_mpv(self) -> None:
        if self.proc is not None:
            if self.proc.poll() is None:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    self.proc.kill()
            self.proc = None

    def _start_play_raw(self, idx: int, play_path: str, status_prefix: str) -> None:
        self._stop_mpv()
        self.cursor = idx
        if not Path(play_path).is_file():
            self.playing_idx = None
            self.status_msg = f"Brak pliku audio: {play_path}"
            return
        try:
            self.proc = subprocess.Popen(
                ["mpv", "--no-video", "--really-quiet", play_path],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except (FileNotFoundError, OSError) as exc:
            self.proc = None
            self.playing_idx = None
            self.status_msg = f"Błąd odtwarzania ({exc}): {play_path}"
            return
        self.playing_idx = idx
        self.status_msg = f"{status_prefix}: {play_path}"

    def _start_play(self, idx: int) -> None:
        if not self.files or not (0 <= idx < len(self.files)):
            return
        self._stop_mpv()
        self.cursor = idx
        pl_path = self.files[idx]
        if self.lang == "en":
            play_path = self.en_resolver.resolve(pl_path)
            if play_path is None:
                self.playing_idx = None
                self.status_msg = f"Brak oryginalnego pliku EN dla: {pl_path}"
                return
            status_prefix = "Odtwarzanie [EN]"
        else:
            play_path = pl_path
            status_prefix = "Odtwarzanie [PL]"

        self._start_play_raw(idx, play_path, status_prefix)

    def cycle_candidate(self, idx: int) -> bool:
        """Przełącza cyklicznie active_candidate w pipeline_state.json i odtwarza surowy WAV."""
        if not self.files or not (0 <= idx < len(self.files)):
            return False
        path = self.files[idx]
        line = self._pipeline_line(path)
        if not line:
            return False
        candidates = line.get("candidates") or []
        if not isinstance(candidates, list) or len(candidates) < 2:
            return False

        active_id = line.get("active_candidate")
        cur_idx = next(
            (i for i, c in enumerate(candidates) if isinstance(c, dict) and c.get("id") == active_id),
            0,
        )
        nxt_idx = (cur_idx + 1) % len(candidates)
        nxt_cand = candidates[nxt_idx]
        if not isinstance(nxt_cand, dict) or not nxt_cand.get("id") or not nxt_cand.get("wav_path"):
            return False

        line["active_candidate"] = nxt_cand["id"]
        try:
            save_pipeline_state(self.pipeline_state, self.pipeline_state_path)
            self._pipeline_mtime = self._get_pipeline_mtime()
        except OSError as exc:
            self.status_msg = f"Błąd zapisu pipeline_state: {exc}"
            return False

        cand_wav = Path(str(nxt_cand["wav_path"]))
        if not cand_wav.is_absolute() and not cand_wav.exists():
            cand_wav = self.pipeline_state_path.parent.parent / cand_wav
        self._start_play_raw(
            idx,
            str(cand_wav),
            f"Odtwarzanie [Kandydat {nxt_idx + 1}/{len(candidates)}]",
        )
        return True

    def _toggle_flag(self, idx: int) -> None:
        if not self.files or not (0 <= idx < len(self.files)):
            return
        path = self.files[idx]
        if path in self.flagged:
            self.flagged.remove(path)
            self.status_msg = f"Odznaczono 'do poprawy': {path}"
        else:
            self.flagged.add(path)
            self.reviewed.discard(path)
            self.status_msg = f"Oznaczono do poprawy: {path}"

    def _toggle_reviewed(self, idx: int) -> None:
        if not self.files or not (0 <= idx < len(self.files)):
            return
        path = self.files[idx]
        if path in self.reviewed:
            self.reviewed.remove(path)
            self.status_msg = f"Odznaczono 'OK': {path}"
        else:
            self.reviewed.add(path)
            self.flagged.discard(path)
            self.status_msg = f"Oznaczono jako OK: {path}"

    def toggle_batch_mode(self) -> None:
        """Przełącza widok między listą wszystkich plików a aktywną paczką."""
        prev_cursor_path = (
            self.files[self.cursor] if self.files and 0 <= self.cursor < len(self.files) else None
        )
        playing_path = self._current_playing_path()

        if not self.batch_mode:
            queue = self._safe_load_batch_queue()
            self._batch_mtime = self._get_batch_mtime()
            if queue is None or not queue.get("items"):
                self.status_msg = f"Brak aktywnej paczki: {self.batch_queue_path}"
                return
            self.batch_queue = queue
            self.batch_mode = True
        else:
            self.batch_mode = False

        self.files = self._compute_visible_files()
        self._sync_playing_idx(playing_path)

        if prev_cursor_path and prev_cursor_path in self.files:
            self.cursor = self.files.index(prev_cursor_path)
        elif self.batch_mode:
            ready_idx = self._find_first_ready_index()
            self.cursor = ready_idx if ready_idx is not None else 0
        else:
            self.cursor = 0

        self.scroll_offset = 0
        if self.batch_mode:
            self.status_msg = f"Widok: aktywna paczka ({len(self.files)})"
        else:
            self.status_msg = f"Widok: wszystkie pliki ({len(self.files)})"

    def mark_batch_status(self, idx: int, status: str) -> bool:
        """Ustawia status (`fixed` / `rework`) bieżącej pozycji w aktywnej paczce."""
        if not self.files or not (0 <= idx < len(self.files)):
            return False
        path = self.files[idx]
        try:
            updated = batch_queue.set_item_status(
                path=path,
                status=status,
                queue_path=self.batch_queue_path,
                state_path=self.state_path,
                export_path=self.export_path,
            )
        except (ValueError, FileNotFoundError, OSError, json.JSONDecodeError) as exc:
            self.status_msg = f"Błąd paczki: {exc}"
            return False

        self.batch_queue = updated
        self._batch_mtime = self._get_batch_mtime()
        if status == "fixed":
            self.flagged.discard(path)
            self.reviewed.add(path)
            self._disk_flagged.discard(path)
            self._disk_reviewed.add(path)
            self._state_mtime = self._get_state_mtime()
            self.status_msg = f"Oznaczono jako fixed: {path}"
        elif status == "rework":
            self.reviewed.discard(path)
            self.flagged.add(path)
            self._disk_reviewed.discard(path)
            self._disk_flagged.add(path)
            self._state_mtime = self._get_state_mtime()
            self.status_msg = f"Oznaczono jako rework: {path}"
        else:
            self.status_msg = f"Status {status}: {path}"
        return True

    def set_batch_note(self, idx: int, note: str) -> bool:
        """Zapisuje lub usuwa opcjonalne pole `note` dla pozycji w batch_queue.json."""
        if not self.files or not (0 <= idx < len(self.files)):
            return False
        path = self.files[idx]
        item = self._batch_items_by_path().get(path, {})
        current_status = item.get("status", "in_batch")
        if current_status not in batch_queue.VALID_STATUSES:
            current_status = "in_batch"
        try:
            updated = batch_queue.set_item_status(
                path=path,
                status=current_status,
                note=note,
                queue_path=self.batch_queue_path,
                state_path=self.state_path,
                export_path=self.export_path,
            )
        except (ValueError, FileNotFoundError, OSError, json.JSONDecodeError) as exc:
            self.status_msg = f"Błąd notatki: {exc}"
            return False

        self.batch_queue = updated
        self._batch_mtime = self._get_batch_mtime()
        self.status_msg = (
            f"Zapisano notatkę dla: {path}" if note else f"Usunięto notatkę dla: {path}"
        )
        return True

    def check_batch_reload(self) -> bool:
        """Sprawdza mtime review_state.json, batch_queue.json i pipeline_state.json."""
        state_mtime = self._get_state_mtime()
        state_changed = False
        if state_mtime != self._state_mtime:
            if state_mtime is None:
                self._state_mtime = None
            else:
                try:
                    disk_state = load_state(self.state_path)
                except (OSError, ValueError):
                    self.status_msg = "Błąd odczytu review_state.json"
                else:
                    self._merge_review_state_from_disk(disk_state)
                    self._state_mtime = state_mtime
                    state_changed = True

        pipeline_mtime = self._get_pipeline_mtime()
        pipeline_changed = pipeline_mtime != self._pipeline_mtime
        if pipeline_changed:
            self.pipeline_state = self._safe_load_pipeline_state()
            self._pipeline_mtime = pipeline_mtime

        current_mtime = self._get_batch_mtime()
        if current_mtime == self._batch_mtime:
            return state_changed or pipeline_changed

        prev_statuses = {
            path: item.get("status") for path, item in self._batch_items_by_path().items()
        }

        if current_mtime is None:
            self._batch_mtime = None
            self.batch_queue = None
            if self.batch_mode:
                self.files = []
                self.cursor = 0
                self.playing_idx = None
            self.status_msg = "Plik paczki został usunięty"
            return True

        new_queue = self._safe_load_batch_queue()
        if new_queue is None:
            return False

        self._batch_mtime = current_mtime
        self.batch_queue = new_queue
        self.texts_pl = load_pl_texts(self.manifest_path, self.overrides_dir)

        new_items = new_queue.get("items", [])
        newly_ready = [
            item["path"]
            for item in new_items
            if item.get("path")
            and item.get("status") == "ready_to_listen"
            and prev_statuses.get(item["path"]) != "ready_to_listen"
        ]

        is_playing = self._is_playing()
        prev_cursor_path = (
            self.files[self.cursor] if self.files and 0 <= self.cursor < len(self.files) else None
        )
        prev_playing_path = self._current_playing_path()

        if self.batch_mode:
            self.files = self._compute_visible_files()
            self._sync_playing_idx(prev_playing_path)
            if not is_playing and newly_ready and newly_ready[0] in self.files:
                self.cursor = self.files.index(newly_ready[0])
            elif prev_cursor_path and prev_cursor_path in self.files:
                self.cursor = self.files.index(prev_cursor_path)
            else:
                self.cursor = min(self.cursor, max(0, len(self.files) - 1))

        if newly_ready:
            self.status_msg = (
                f"Przeładowano paczkę: nowa linia gotowa ({self._short_label(newly_ready[0])})"
            )
        else:
            self.status_msg = "Przeładowano paczkę i teksty PL"
        return True

    def _prompt_note(self) -> None:
        """Otwiera krótki prompt w stopce TUI do wpisania/edycji notatki."""
        if not self.files or not (0 <= self.cursor < len(self.files)):
            return
        path = self.files[self.cursor]
        buf = str(self._batch_items_by_path().get(path, {}).get("note") or "")
        try:
            curses.curs_set(1)
        except curses.error:
            pass
        try:
            while True:
                self._step_playback()
                try:
                    height, width = self.stdscr.getmaxyx()
                    status_y = max(0, height - 3)
                    prompt = f"Notatka (Enter zapisz, Esc anuluj): {buf}"
                    self.stdscr.move(status_y, 0)
                    self.stdscr.clrtoeol()
                    self.stdscr.addnstr(status_y, 0, prompt, max(1, width - 1))
                    cursor_x = min(max(0, width - 2), len(prompt))
                    self.stdscr.move(status_y, cursor_x)
                    self.stdscr.refresh()
                except curses.error:
                    pass
                try:
                    ch = self.stdscr.get_wch()
                except curses.error:
                    continue

                if ch in ("\n", "\r", curses.KEY_ENTER):
                    self.set_batch_note(self.cursor, buf.strip())
                    return
                if ch == "\x1b" or ch == 27:
                    self.status_msg = "Anulowano edycję notatki"
                    return
                if ch in (curses.KEY_BACKSPACE, "\x7f", "\b", 127, 8):
                    buf = buf[:-1]
                elif isinstance(ch, str) and ch.isprintable():
                    buf += ch
        finally:
            try:
                curses.curs_set(0)
            except curses.error:
                pass

    def _toggle_stop_play(self) -> None:
        if self.proc is not None and self.proc.poll() is None:
            self._stop_mpv()
            self.playing_idx = None
            self.status_msg = "Zatrzymano"
        else:
            self._start_play(self.cursor)

    def _step_playback(self) -> None:
        if self.proc is not None and self.proc.poll() is not None:
            self.proc = None
            self.playing_idx = None
            if self.batch_mode:
                self.status_msg = (
                    "Odtworzono. Spacja: Fixed | X: Rework | N: Notatka | ↑/↓: Nawiguj | R: Powtórz"
                )
            else:
                self.status_msg = (
                    "Odtworzono. Spacja: OK | X: Do poprawy | ↑/↓: następny/poprzedni | R: powtórz"
                )

    def _handle_key(self, key: int) -> bool:
        if key in (ord("q"), ord("Q"), curses.KEY_F10, 27):
            return False
        if key in (ord("b"), ord("B")):
            self.toggle_batch_mode()
            return True
        if not self.files:
            return True
        if key == ord(" "):
            if self.batch_mode:
                self.mark_batch_status(self.cursor, "fixed")
            else:
                self._toggle_reviewed(self.cursor)
        elif key in (ord("x"), ord("X")):
            if self.batch_mode:
                self.mark_batch_status(self.cursor, "rework")
            else:
                self._toggle_flag(self.cursor)
        elif key in (ord("n"), ord("N")):
            if self.batch_mode:
                self._prompt_note()
            else:
                self.status_msg = "Notatka dostępna tylko w trybie paczki (B)"
        elif key in (ord("c"), ord("C")):
            self.cycle_candidate(self.cursor)
        elif key == ord("\t"):
            self.lang = "en" if self.lang == "pl" else "pl"
            self._start_play(self.cursor)
        elif key in (ord("p"), ord("P")):
            self._toggle_stop_play()
        elif key in (ord("r"), ord("R")):
            self._start_play(self.cursor)
        elif key in (curses.KEY_DOWN, curses.KEY_RIGHT, ord("j")):
            if self.cursor + 1 < len(self.files):
                self._start_play(self.cursor + 1)
        elif key in (curses.KEY_UP, curses.KEY_LEFT, ord("k")):
            if self.cursor > 0:
                self._start_play(self.cursor - 1)
        elif key == curses.KEY_NPAGE:
            nxt = min(len(self.files) - 1, self.cursor + 15)
            self._start_play(nxt)
        elif key == curses.KEY_PPAGE:
            prv = max(0, self.cursor - 15)
            self._start_play(prv)
        elif key == curses.KEY_MOUSE:
            return self._handle_mouse()
        return True

    def _handle_mouse(self) -> bool:
        try:
            _, mx, my, _, bstate = curses.getmouse()
        except curses.error:
            return True
        if not (bstate & (curses.BUTTON1_CLICKED | curses.BUTTON1_PRESSED)):
            return True
        if self.quit_btn_rect is not None:
            by, bx1, bx2 = self.quit_btn_rect
            if my == by and bx1 <= mx <= bx2:
                return False
        list_top = self._list_top()
        row_idx = self.scroll_offset + (my - list_top)
        if my >= list_top and 0 <= row_idx < len(self.files):
            if self.batch_mode:
                self._start_play(row_idx)
            elif mx <= 6:
                self._toggle_flag(row_idx)
            elif mx <= 9:
                self._toggle_reviewed(row_idx)
            else:
                self._start_play(row_idx)
        return True

    def _format_header(self, lang_label: str) -> str:
        """Formatuje pasek nagłówka z licznikami sesji lub aktywnej paczki."""
        total = len(self.files)
        pos = self.cursor + 1 if total else 0
        if self.batch_mode:
            voice = (self.batch_queue or {}).get("voice") or "-"
            items_map = self._batch_items_by_path()
            counts = {status: 0 for status in BATCH_STATUS_ICONS}
            for path in self.files:
                status = items_map.get(path, {}).get("status", "in_batch")
                counts[status] = counts.get(status, 0) + 1
            return (
                f" Paczka [{voice}] [{lang_label}] | {pos}/{total} | "
                f"✓:{counts['fixed']} ●:{counts['ready_to_listen']} "
                f"!:{counts['rework']} …:{counts['in_batch']} "
            )
        rev_count = sum(1 for f in self.files if f in self.reviewed)
        flag_count = sum(1 for f in self.files if f in self.flagged)
        return (
            f" Przegląd WAV [{lang_label}] | Plik {pos}/{total} | "
            f"OK: {rev_count}/{total} | Do poprawy: {flag_count} "
        )

    def _batch_row_attr(self, status: str) -> int:
        """Zwraca atrybut koloru curses dla statusu pozycji w paczce."""
        if not curses.has_colors():
            return curses.A_NORMAL
        if status == "fixed":
            return curses.color_pair(2)
        if status == "ready_to_listen":
            return curses.color_pair(3)
        if status == "rework":
            return curses.color_pair(4)
        if status == "in_batch":
            return curses.color_pair(1)
        return curses.A_NORMAL

    def _safe_addnstr(self, y: int, x: int, text: str, n: int, attr: int | None = None) -> None:
        if n <= 0:
            return
        try:
            if attr is None:
                self.stdscr.addnstr(y, x, text, n)
            else:
                self.stdscr.addnstr(y, x, text, n, attr)
        except curses.error:
            pass

    def _draw(self) -> None:
        try:
            self.stdscr.erase()
            height, width = self.stdscr.getmaxyx()
            if height < 10 or width < 40:
                self._safe_addnstr(0, 0, "Powiększ okno terminala.", width - 1)
                self.stdscr.refresh()
                return

            total = len(self.files)
            lang_label = self.lang.upper()
            header = self._format_header(lang_label)
            self.stdscr.attron(curses.A_REVERSE)
            self._safe_addnstr(0, 0, header.ljust(width - 1), width - 1)
            self.stdscr.attroff(curses.A_REVERSE)

            active_note = self._active_note()
            if total > 0:
                cur_path = self.files[self.cursor]
                text_pl, text_en = self._get_texts(cur_path)
                cand_k, cand_n, cand_text_tts, _ = self._candidate_info(cur_path)
                badge = self._ai_badge_for_path(cur_path)
                active_text = (cand_text_tts or text_pl) if self.lang == "pl" else text_en
                info_line = f"Aktywny: {cur_path}"
                if cand_n > 0:
                    cand_suffix = f" {badge}" if badge else ""
                    info_line += f" | Kandydat: {cand_k}/{cand_n}{cand_suffix}"
                elif badge:
                    info_line += f" | {badge}"
                self._safe_addnstr(1, 0, info_line, width - 1, curses.A_BOLD)
                wrapped = textwrap.wrap(
                    f"{lang_label}: {active_text}" if active_text else f"{lang_label}: -",
                    width=max(10, width - 1),
                )
                line2 = wrapped[0] if wrapped else f"{lang_label}: -"
                line3 = wrapped[1] if len(wrapped) > 1 else ""
                if len(wrapped) > 2 and len(line3) >= 1:
                    line3 = line3[: max(0, width - 2)] + "…"
                self._safe_addnstr(2, 0, line2, width - 1)
                self._safe_addnstr(3, 0, line3, width - 1)
                if active_note:
                    note_attr = curses.color_pair(1) if curses.has_colors() else curses.A_BOLD
                    self._safe_addnstr(4, 0, active_note, width - 1, note_attr)
            else:
                empty_msg = "Brak plików w aktywnej paczce." if self.batch_mode else "Brak plików WAV."
                self._safe_addnstr(1, 0, empty_msg, width - 1, curses.A_BOLD)

            list_top = self._list_top()
            footer_height = 3
            list_height = max(1, height - list_top - footer_height)

            if self.cursor < self.scroll_offset:
                self.scroll_offset = self.cursor
            elif self.cursor >= self.scroll_offset + list_height:
                self.scroll_offset = self.cursor - list_height + 1

            label_width = min(30, max((len(self._short_label(p)) for p in self.files), default=20))
            prefix_width = (6 if self.batch_mode else 10) + label_width + 3
            rem_width = max(10, width - 1 - prefix_width)
            items_map = self._batch_items_by_path() if self.batch_mode else {}

            for row in range(list_height):
                idx = self.scroll_offset + row
                if idx >= total:
                    break
                path = self.files[idx]
                is_cur = idx == self.cursor
                is_playing = idx == self.playing_idx and self.proc is not None
                play_mark = "▶" if is_playing else ("•" if is_cur else " ")
                label = self._short_label(path)
                if len(label) > label_width:
                    label = "…" + label[-(label_width - 1):]
                row_pl, row_en = self._get_texts(path)
                row_text = row_pl if self.lang == "pl" else row_en
                text_part = (
                    (row_text[: rem_width - 1] + "…")
                    if row_text and len(row_text) > rem_width
                    else row_text
                )

                badge = self._ai_badge_for_path(path)
                badge_part = f"{badge} " if badge else ""

                if self.batch_mode:
                    status = items_map.get(path, {}).get("status", "in_batch")
                    icon = BATCH_STATUS_ICONS.get(status, "?")
                    if text_part:
                        line = f" {play_mark} {icon} {badge_part}{label:<{label_width}} | {text_part}"
                    else:
                        line = f" {play_mark} {icon} {badge_part}{label}"
                    attr = (
                        (curses.A_REVERSE | curses.A_BOLD)
                        if is_cur
                        else self._batch_row_attr(status)
                    )
                else:
                    tick = "[x]" if path in self.flagged else "[ ]"
                    rev = "✓" if path in self.reviewed else " "
                    if text_part:
                        line = f" {play_mark} {tick} {rev}  {badge_part}{label:<{label_width}} | {text_part}"
                    else:
                        line = f" {play_mark} {tick} {rev}  {badge_part}{label}"
                    attr = curses.A_NORMAL
                    if is_cur:
                        attr = curses.A_REVERSE | curses.A_BOLD
                    elif path in self.flagged and curses.has_colors():
                        attr = curses.color_pair(1)
                    elif path in self.reviewed and curses.has_colors():
                        attr = curses.color_pair(2)

                self._safe_addnstr(list_top + row, 0, line.ljust(width - 1), width - 1, attr)

            status_y = height - 3
            self._safe_addnstr(status_y, 0, f"Status: {self.status_msg}", width - 1)

            help_y = height - 2
            if self.batch_mode:
                help_text = (
                    "Spacja: Fixed | X: Rework | N: Notatka | C: Kandydat | B: Wszystkie | "
                    "Tab: PL/EN | ↑/↓: Nawiguj | P: Stop/Graj | Q: Zapisz"
                )
            else:
                help_text = (
                    "Spacja: OK | X: Do poprawy | C: Kandydat | B: Paczka | Tab: PL/EN | "
                    "↑/↓: Nawiguj | P: Stop/Graj | R: Powtórz | Q: Zapisz"
                )
            self._safe_addnstr(help_y, 0, help_text, width - 1)

            btn_y = height - 1
            btn_label = "[ Zakończ i zapisz (Q) ]"
            btn_x = max(0, width - len(btn_label) - 2)
            self.stdscr.attron(curses.A_REVERSE | curses.A_BOLD)
            self._safe_addnstr(btn_y, btn_x, btn_label, width - 1)
            self.stdscr.attroff(curses.A_REVERSE | curses.A_BOLD)
            self.quit_btn_rect = (btn_y, btn_x, btn_x + len(btn_label) - 1)

            self.stdscr.refresh()
        except curses.error:
            pass

    def run(self) -> None:
        try:
            curses.curs_set(0)
        except curses.error:
            pass
        self.stdscr.timeout(100)
        try:
            curses.mousemask(curses.ALL_MOUSE_EVENTS | curses.REPORT_MOUSE_POSITION)
        except curses.error:
            pass
        try:
            if curses.has_colors():
                curses.start_color()
                curses.use_default_colors()
                curses.init_pair(1, curses.COLOR_YELLOW, -1)
                curses.init_pair(2, curses.COLOR_GREEN, -1)
                curses.init_pair(3, curses.COLOR_CYAN, -1)
                curses.init_pair(4, curses.COLOR_RED, -1)
        except curses.error:
            pass

        if self.files:
            self._start_play(self.cursor)
        try:
            while True:
                self.check_batch_reload()
                self._step_playback()
                self._draw()
                try:
                    key = self.stdscr.getch()
                except curses.error:
                    continue
                if key != -1:
                    if not self._handle_key(key):
                        break
        finally:
            self._stop_mpv()
            last_file = self.files[self.cursor] if self.files and 0 <= self.cursor < len(self.files) else None
            self._save_state_on_exit(last_file)


def main() -> int:
    args = parse_args()
    if shutil.which("mpv") is None:
        print("Błąd: nie znaleziono odtwarzacza 'mpv' w PATH.", file=sys.stderr)
        return 1
    files = collect_wav_files(args.paths, args.voice)
    if args.batch and not args.batch_queue.exists():
        print(f"Brak pliku kolejki paczki: {args.batch_queue}", file=sys.stderr)
        return 1
    if not files and not args.batch:
        print("Nie znaleziono żadnych plików .wav.", file=sys.stderr)
        return 1

    overrides_dir = args.manifest.parent / "overrides"
    texts_pl = load_pl_texts(args.manifest, overrides_dir)
    texts_en = load_stt_texts(args.stt_dir)
    en_resolver = EnglishWavResolver(
        src_dir=args.src_dir,
        ref_dir=args.ref_dir,
        game_dir=resolve_game_dir(args.game_dir),
    )
    curses.wrapper(
        lambda stdscr: WavReviewTUI(
            stdscr=stdscr,
            files=files,
            state_path=args.state,
            export_path=args.export,
            texts_pl=texts_pl,
            texts_en=texts_en,
            en_resolver=en_resolver,
            batch_queue_path=args.batch_queue,
            batch_mode=args.batch,
            manifest_path=args.manifest,
            overrides_dir=overrides_dir,
            pipeline_state_path=args.pipeline_state,
        ).run()
    )
    print(f"Zapisano stan: {args.state}")
    print(f"Lista plików do poprawy: {args.export}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
