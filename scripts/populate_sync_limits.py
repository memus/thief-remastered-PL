#!/usr/bin/env python3
"""Precompute EN/DE/FR WAV durations and max sync_limit_s in dub_work/sync_policy.json."""

from __future__ import annotations

import argparse
import io
import json
import subprocess
import sys
import tempfile
import wave
import zipfile
from pathlib import Path
from typing import Any

REPO_DIR = Path(__file__).resolve().parent.parent
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from scripts import game_paths

DEFAULT_SYNC_CONFIG = REPO_DIR / "dub_work" / "sync_policy.json"

LANG_SPECS: tuple[tuple[str, str, str], ...] = (
    ("english", "duration_en_s", "EN"),
    ("german", "duration_de_s", "DE"),
    ("french", "duration_fr_s", "FR"),
)
LANG_SET = frozenset(lang for lang, _, _ in LANG_SPECS)


def probe_wav_bytes_duration(raw_bytes: bytes) -> float:
    """Return WAV duration in seconds from raw bytes (PCM fast path, ffprobe fallback)."""
    try:
        with wave.open(io.BytesIO(raw_bytes), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            if rate > 0:
                return frames / float(rate)
    except (wave.Error, EOFError):
        pass

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=True) as tmp:
        tmp.write(raw_bytes)
        tmp.flush()
        res = subprocess.run(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "json",
                tmp.name,
            ],
            capture_output=True,
            text=True,
            check=True,
        )
    data = json.loads(res.stdout)
    return float(data["format"]["duration"])


def build_kpf_wav_index(zf: zipfile.ZipFile) -> dict[tuple[str, str, str], str]:
    """Build case-insensitive map (voice_lower, lang_lower, stem_upper) -> member path."""
    index: dict[tuple[str, str, str], str] = {}
    for name in zf.namelist():
        parts = name.split("/")
        if len(parts) != 4:
            continue
        if parts[0].lower() != "snd":
            continue
        lang_lower = parts[2].lower()
        if lang_lower not in LANG_SET:
            continue
        filename = parts[3]
        if not filename.lower().endswith(".wav"):
            continue
        voice_lower = parts[1].lower()
        stem_upper = Path(filename).stem.upper()
        index[(voice_lower, lang_lower, stem_upper)] = name
    return index


def populate_sync_limits(
    kpf_path: Path,
    sync_policy_path: Path = DEFAULT_SYNC_CONFIG,
    *,
    write: bool = True,
) -> dict[str, Any]:
    """Populate EN/DE/FR durations and sync_limit_s/sync_limit_lang for all must_sync entries."""
    if not kpf_path.is_file():
        raise FileNotFoundError(f"KPF archive not found: {kpf_path}")
    if not sync_policy_path.is_file():
        raise FileNotFoundError(f"Sync policy config not found: {sync_policy_path}")

    data = json.loads(sync_policy_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("must_sync"), list):
        raise ValueError(
            f"Invalid sync policy config {sync_policy_path}: expected object with 'must_sync' list"
        )

    with zipfile.ZipFile(kpf_path, "r") as zf:
        index = build_kpf_wav_index(zf)
        for entry in data["must_sync"]:
            voice_lower = str(entry["voice"]).strip().lower()
            stem_upper = str(entry["stem"]).strip().upper()

            best_dur: float | None = None
            best_lang: str | None = None

            for lang_lower, field_name, lang_code in LANG_SPECS:
                member = index.get((voice_lower, lang_lower, stem_upper))
                if member is None:
                    entry[field_name] = None
                    continue
                dur = round(probe_wav_bytes_duration(zf.read(member)), 3)
                entry[field_name] = dur
                if best_dur is None or dur > best_dur:
                    best_dur = dur
                    best_lang = lang_code

            entry["sync_limit_s"] = best_dur
            entry["sync_limit_lang"] = best_lang

    if write:
        sync_policy_path.write_text(
            json.dumps(data, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
    return data


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--kpf",
        type=Path,
        default=None,
        help="Path to thief.kpf (default: resolved from --game-dir / THIEF_GAME_DIR / Steam)",
    )
    parser.add_argument(
        "--game-dir",
        type=Path,
        default=None,
        help="Path to Thief Remastered game directory",
    )
    parser.add_argument(
        "--sync-config",
        type=Path,
        default=DEFAULT_SYNC_CONFIG,
        help=f"Path to sync_policy.json (default: {DEFAULT_SYNC_CONFIG})",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Compute limits and print summary without writing sync_policy.json",
    )
    args = parser.parse_args(argv)

    if args.kpf is not None:
        kpf_path = args.kpf.expanduser()
    else:
        game_dir = game_paths.resolve_game_dir(args.game_dir, repo_dir=REPO_DIR)
        if game_dir is None:
            print(game_paths.missing_game_dir_message(), file=sys.stderr)
            return 1
        kpf_path = game_dir / "thief.kpf"

    data = populate_sync_limits(
        kpf_path=kpf_path,
        sync_policy_path=args.sync_config,
        write=not args.dry_run,
    )
    entries = data["must_sync"]
    by_lang: dict[str, int] = {}
    missing_en = 0
    for e in entries:
        lang = str(e.get("sync_limit_lang") or "NONE")
        by_lang[lang] = by_lang.get(lang, 0) + 1
        if e.get("duration_en_s") is None:
            missing_en += 1

    print(
        f"Updated {len(entries)} entries "
        f"(limit_lang={by_lang}, missing_en={missing_en}, written={not args.dry_run})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
