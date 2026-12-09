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
from pathlib import Path

try:
    from scripts.game_paths import resolve_game_dir
except ImportError:
    from game_paths import resolve_game_dir

DEFAULT_ROOT = Path("local/snd")
DEFAULT_STATE = Path("dub_work/review_state.json")
DEFAULT_EXPORT = Path("dub_work/review_flagged.txt")
DEFAULT_MANIFEST = Path("dub_work/manifest.json")
DEFAULT_STT_DIR = Path("dub_work/stt")
DEFAULT_SRC_DIR = Path("dub_work/src")
DEFAULT_REF_DIR = Path("dub_work/ref")


def parse_args() -> argparse.Namespace:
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
    return parser.parse_args()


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
        text_pl = item.get("text_pl") or item.get("text_tts")
        if rel and text_pl:
            clean = " ".join(text_pl.split())
            texts[rel.lower()] = clean
            texts[f"local/{rel}".lower()] = clean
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
    if not state_path.exists():
        return {"flagged": [], "reviewed": [], "last_file": None}
    try:
        data = json.loads(state_path.read_text(encoding="utf-8"))
        return {
            "flagged": list(data.get("flagged", [])),
            "reviewed": list(data.get("reviewed", [])),
            "last_file": data.get("last_file"),
        }
    except (OSError, json.JSONDecodeError):
        return {"flagged": [], "reviewed": [], "last_file": None}


def save_state(
    state_path: Path,
    export_path: Path,
    flagged: set[str],
    reviewed: set[str],
    last_file: str | None,
) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "flagged": sorted(flagged),
        "reviewed": sorted(reviewed),
        "last_file": last_file,
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }
    tmp_state = state_path.with_suffix(".tmp")
    tmp_state.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(tmp_state, state_path)

    export_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_export = export_path.with_suffix(".tmp")
    content = "\n".join(sorted(flagged)) + ("\n" if flagged else "")
    tmp_export.write_text(content, encoding="utf-8")
    os.replace(tmp_export, export_path)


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
        p = Path(path)
        parts = p.parts
        lower_parts = [part.lower() for part in parts]
        if "snd" in lower_parts:
            snd_idx = lower_parts.index("snd")
            if snd_idx + 1 < len(parts):
                return parts[snd_idx + 1], p.name
        if len(parts) >= 3 and lower_parts[-2] == "polish":
            return parts[-3], p.name
        if len(parts) >= 2:
            return parts[-2], p.name
        return "", p.name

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
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(kpf_path, "r") as zf:
                with zf.open(inner_path) as src, dest_path.open("wb") as dst:
                    shutil.copyfileobj(src, dst)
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
    ) -> None:
        self.stdscr = stdscr
        self.files = [f.as_posix() for f in files]
        self.state_path = state_path
        self.export_path = export_path
        self.texts_pl = texts_pl
        self.texts_en = texts_en
        self.en_resolver = en_resolver

        state = load_state(state_path)
        self.flagged: set[str] = set(state["flagged"])
        self.reviewed: set[str] = set(state["reviewed"])

        self.cursor = self._find_resume_index(state.get("last_file"))
        self.scroll_offset = 0
        self.playing_idx: int | None = None
        self.proc: subprocess.Popen[bytes] | None = None
        self.lang = "pl"
        self.status_msg = "Gotowy"
        self.quit_btn_rect: tuple[int, int, int] | None = None  # (y, x1, x2)

    def _get_texts(self, path: str) -> tuple[str, str]:
        low = path.lower()
        pl = self.texts_pl.get(low, "")
        if not pl:
            idx = low.find("snd/")
            if idx != -1:
                pl = self.texts_pl.get(low[idx:], "")

        p = Path(low)
        en = ""
        parts = p.parts
        if "snd" in parts:
            snd_idx = parts.index("snd")
            if snd_idx + 1 < len(parts):
                voice = parts[snd_idx + 1]
                en = self.texts_en.get(f"{voice}/{p.name}", "")
        elif len(parts) >= 2:
            en = self.texts_en.get(f"{parts[-2]}/{p.name}", "")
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

    def _start_play(self, idx: int) -> None:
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

        self.playing_idx = idx
        self.proc = subprocess.Popen(
            ["mpv", "--no-video", "--really-quiet", play_path],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        self.status_msg = f"{status_prefix}: {play_path}"

    def _toggle_flag(self, idx: int) -> None:
        path = self.files[idx]
        if path in self.flagged:
            self.flagged.remove(path)
            self.status_msg = f"Odznaczono 'do poprawy': {path}"
        else:
            self.flagged.add(path)
            self.reviewed.discard(path)
            self.status_msg = f"Oznaczono do poprawy: {path}"

    def _toggle_reviewed(self, idx: int) -> None:
        path = self.files[idx]
        if path in self.reviewed:
            self.reviewed.remove(path)
            self.status_msg = f"Odznaczono 'OK': {path}"
        else:
            self.reviewed.add(path)
            self.flagged.discard(path)
            self.status_msg = f"Oznaczono jako OK: {path}"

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
            self.status_msg = (
                "Odtworzono. Spacja: OK | X: Do poprawy | ↑/↓: następny/poprzedni | R: powtórz"
            )

    def _handle_key(self, key: int) -> bool:
        if key in (ord("q"), ord("Q"), curses.KEY_F10, 27):
            return False
        if key == ord(" "):
            self._toggle_reviewed(self.cursor)
        elif key in (ord("x"), ord("X")):
            self._toggle_flag(self.cursor)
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
        list_top = 4
        row_idx = self.scroll_offset + (my - list_top)
        if my >= list_top and 0 <= row_idx < len(self.files):
            if mx <= 6:
                self._toggle_flag(row_idx)
            elif mx <= 9:
                self._toggle_reviewed(row_idx)
            else:
                self._start_play(row_idx)
        return True

    def _draw(self) -> None:
        self.stdscr.erase()
        height, width = self.stdscr.getmaxyx()
        if height < 10 or width < 40:
            self.stdscr.addnstr(0, 0, "Powiększ okno terminala.", width - 1)
            self.stdscr.refresh()
            return

        total = len(self.files)
        rev_count = sum(1 for f in self.files if f in self.reviewed)
        flag_count = sum(1 for f in self.files if f in self.flagged)

        lang_label = self.lang.upper()
        header = (
            f" Przegląd WAV [{lang_label}] | Plik {self.cursor + 1}/{total} | "
            f"OK: {rev_count}/{total} | Do poprawy: {flag_count} "
        )
        self.stdscr.attron(curses.A_REVERSE)
        self.stdscr.addnstr(0, 0, header.ljust(width - 1), width - 1)
        self.stdscr.attroff(curses.A_REVERSE)

        cur_path = self.files[self.cursor]
        text_pl, text_en = self._get_texts(cur_path)
        active_text = text_pl if self.lang == "pl" else text_en
        info_line = f"Aktywny: {cur_path}"
        self.stdscr.addnstr(1, 0, info_line, width - 1, curses.A_BOLD)
        wrapped = textwrap.wrap(
            f"{lang_label}: {active_text}" if active_text else f"{lang_label}: -",
            width=max(10, width - 1),
        )
        line2 = wrapped[0] if wrapped else f"{lang_label}: -"
        line3 = wrapped[1] if len(wrapped) > 1 else ""
        if len(wrapped) > 2 and len(line3) >= 1:
            line3 = line3[: max(0, width - 2)] + "…"
        self.stdscr.addnstr(2, 0, line2, width - 1)
        self.stdscr.addnstr(3, 0, line3, width - 1)

        list_top = 4
        footer_height = 3
        list_height = max(1, height - list_top - footer_height)

        if self.cursor < self.scroll_offset:
            self.scroll_offset = self.cursor
        elif self.cursor >= self.scroll_offset + list_height:
            self.scroll_offset = self.cursor - list_height + 1

        label_width = min(30, max((len(self._short_label(p)) for p in self.files), default=20))
        prefix_width = 10 + label_width + 3
        rem_width = max(10, width - 1 - prefix_width)

        for row in range(list_height):
            idx = self.scroll_offset + row
            if idx >= total:
                break
            path = self.files[idx]
            is_cur = idx == self.cursor
            is_playing = idx == self.playing_idx and self.proc is not None
            tick = "[x]" if path in self.flagged else "[ ]"
            rev = "✓" if path in self.reviewed else " "
            play_mark = "▶" if is_playing else ("•" if is_cur else " ")
            label = self._short_label(path)
            if len(label) > label_width:
                label = "…" + label[-(label_width - 1):]
            row_pl, row_en = self._get_texts(path)
            row_text = row_pl if self.lang == "pl" else row_en
            if row_text:
                text_part = (
                    (row_text[: rem_width - 1] + "…")
                    if len(row_text) > rem_width
                    else row_text
                )
                line = f" {play_mark} {tick} {rev} {label:<{label_width}} | {text_part}"
            else:
                line = f" {play_mark} {tick} {rev} {label}"

            attr = curses.A_NORMAL
            if is_cur:
                attr = curses.A_REVERSE | curses.A_BOLD
            elif path in self.flagged and curses.has_colors():
                attr = curses.color_pair(1)
            elif path in self.reviewed and curses.has_colors():
                attr = curses.color_pair(2)

            self.stdscr.addnstr(list_top + row, 0, line.ljust(width - 1), width - 1, attr)

        status_y = height - 3
        self.stdscr.addnstr(status_y, 0, f"Status: {self.status_msg}", width - 1)

        help_y = height - 2
        help_text = "Spacja: OK | X: Do poprawy | Tab: PL/EN | ↑/↓: Nawiguj | P: Stop/Graj | R: Powtórz | Q: Zapisz"
        self.stdscr.addnstr(help_y, 0, help_text, width - 1)

        btn_y = height - 1
        btn_label = "[ Zakończ i zapisz (Q) ]"
        btn_x = max(0, width - len(btn_label) - 2)
        self.stdscr.attron(curses.A_REVERSE | curses.A_BOLD)
        self.stdscr.addnstr(btn_y, btn_x, btn_label, width - 1)
        self.stdscr.attroff(curses.A_REVERSE | curses.A_BOLD)
        self.quit_btn_rect = (btn_y, btn_x, btn_x + len(btn_label) - 1)

        self.stdscr.refresh()

    def run(self) -> None:
        curses.curs_set(0)
        self.stdscr.timeout(100)
        curses.mousemask(curses.ALL_MOUSE_EVENTS | curses.REPORT_MOUSE_POSITION)
        if curses.has_colors():
            curses.start_color()
            curses.use_default_colors()
            curses.init_pair(1, curses.COLOR_YELLOW, -1)
            curses.init_pair(2, curses.COLOR_GREEN, -1)

        self._start_play(self.cursor)
        try:
            while True:
                self._step_playback()
                self._draw()
                key = self.stdscr.getch()
                if key != -1:
                    if not self._handle_key(key):
                        break
        finally:
            self._stop_mpv()
            last_file = self.files[self.cursor] if self.files else None
            save_state(
                self.state_path,
                self.export_path,
                self.flagged,
                self.reviewed,
                last_file,
            )


def main() -> int:
    args = parse_args()
    files = collect_wav_files(args.paths, args.voice)
    if not files:
        print("Nie znaleziono żadnych plików .wav.", file=sys.stderr)
        return 1

    texts_pl = load_manifest_texts(args.manifest)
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
        ).run()
    )
    print(f"Zapisano stan: {args.state}")
    print(f"Lista plików do poprawy: {args.export}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
