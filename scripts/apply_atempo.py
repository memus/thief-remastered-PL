#!/usr/bin/env python3
"""Selectively apply ffmpeg atempo speedup to must-sync Polish WAV files and verify KEX audio."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
import subprocess
import sys
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

try:
    from scripts.dub_pipeline.atomic_io import locked_read_modify_write_json
    from scripts.dub_pipeline.runtime import run_media_subprocess
except ImportError:
    from dub_pipeline.atomic_io import locked_read_modify_write_json
    from dub_pipeline.runtime import run_media_subprocess

DEFAULT_SYNC_CONFIG = REPO_DIR / "dub_work" / "sync_policy.json"


@dataclass
class VoiceStats:
    total: int = 0
    must_sync: int = 0
    free_duration: int = 0
    ok: int = 0
    fixed: int = 0
    free_over: int = 0
    must_sync_over: int = 0
    missing_en: int = 0
    bad_format: int = 0
    max_factor: float = 1.0
    manifest_updated: int = 0


def probe_wav(path: Path) -> tuple[float, str, int, int]:
    """Return (duration_s, codec, sample_rate, channels) via ffprobe."""
    res = run_media_subprocess(
        [
            "ffprobe",
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=codec_name,sample_rate,channels:format=duration",
            "-of",
            "json",
            str(path),
        ],
        text=True,
    )
    try:
        data = json.loads(res.stdout)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Malformed ffprobe JSON for {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Malformed ffprobe output for {path}: expected JSON object")
    streams = data.get("streams")
    if not isinstance(streams, list) or not streams or not isinstance(streams[0], dict):
        raise ValueError(f"Malformed ffprobe output for {path}: missing audio stream")
    stream = streams[0]
    fmt = data.get("format")
    if not isinstance(fmt, dict) or fmt.get("duration") is None:
        raise ValueError(f"Malformed ffprobe output for {path}: missing format.duration")
    try:
        dur = float(fmt["duration"])
        codec = str(stream["codec_name"])
        sample_rate = int(stream["sample_rate"])
        channels = int(stream["channels"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError(f"Malformed ffprobe stream fields for {path}: {exc}") from exc
    return dur, codec, sample_rate, channels


def _load_must_sync_entries(config_path: Path) -> list[dict[str, object]]:
    """Load and validate raw must_sync entries from sync_policy.json."""
    if not config_path.is_file():
        raise FileNotFoundError(f"Sync policy config not found: {config_path}")
    data = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get("must_sync"), list):
        raise ValueError(
            f"Invalid sync policy config {config_path}: expected JSON object with 'must_sync' list"
        )
    entries: list[dict[str, object]] = []
    for entry in data["must_sync"]:
        if not isinstance(entry, dict) or not entry.get("voice") or not entry.get("stem"):
            raise ValueError(
                f"Invalid must_sync entry in {config_path}: expected object with 'voice' and 'stem'"
            )
        entries.append(entry)
    return entries


def resolve_effective_sync_limit(
    configured_limit: float | None, en_dur: float | None
) -> float | None:
    """Return configured sync_limit_s when positive, otherwise fall back to en_dur."""
    if configured_limit is not None and configured_limit > 0.0:
        return configured_limit
    return en_dur


def _load_must_sync_limits_and_langs(
    config_path: Path,
) -> tuple[dict[tuple[str, str], float | None], dict[tuple[str, str], str]]:
    """Parse sync_policy.json once into (limits, limit_langs) maps."""
    limits: dict[tuple[str, str], float | None] = {}
    langs: dict[tuple[str, str], str] = {}
    for entry in _load_must_sync_entries(config_path):
        key = (str(entry["voice"]).strip().lower(), str(entry["stem"]).strip().upper())
        raw_limit = entry.get("sync_limit_s")
        if (
            isinstance(raw_limit, (int, float))
            and not isinstance(raw_limit, bool)
            and float(raw_limit) > 0.0
        ):
            limits[key] = float(raw_limit)
        else:
            limits[key] = None
        raw_lang = entry.get("sync_limit_lang")
        if isinstance(raw_lang, str) and raw_lang.strip():
            langs[key] = raw_lang.strip().upper()
    return limits, langs


def load_must_sync_limits(config_path: Path) -> dict[tuple[str, str], float | None]:
    """Load (voice_lower, stem_upper) -> sync_limit_s (or None) from sync_policy.json."""
    limits, _ = _load_must_sync_limits_and_langs(config_path)
    return limits


def load_must_sync_limit_langs(config_path: Path) -> dict[tuple[str, str], str]:
    """Load (voice_lower, stem_upper) -> sync_limit_lang (EN/DE/FR) when present."""
    _, langs = _load_must_sync_limits_and_langs(config_path)
    return langs


def load_must_sync_set(config_path: Path) -> set[tuple[str, str]]:
    """Load (voice_lower, stem_upper) pairs from sync_policy.json."""
    return set(load_must_sync_limits(config_path).keys())


def build_atempo_chain(factor: float) -> str:
    """Build ffmpeg atempo filter chain supporting factors > 2.0."""
    parts: list[str] = []
    remaining = factor
    while remaining > 2.0:
        parts.append("atempo=2.0")
        remaining /= 2.0
    parts.append(f"atempo={remaining:.6f}")
    return ",".join(parts)


def compute_atempo_target_and_factor(
    pl_dur: float, effective_limit: float
) -> tuple[float, float]:
    """Compute (target_dur, atempo_factor) strictly below effective_limit even when < 0.05s."""
    if effective_limit <= 0.0:
        raise ValueError(f"effective_limit must be > 0, got {effective_limit}")
    raw_target = (
        min(effective_limit - 0.03, effective_limit * 0.985)
        if effective_limit > 0.2
        else effective_limit * 0.96
    )
    min_target = min(effective_limit * 0.5, 0.001)
    target_dur = max(raw_target, min_target)
    factor = pl_dur / target_dur
    return target_dur, factor


def apply_atempo(wav_path: Path, factor: float) -> None:
    """Speed up wav_path in-place using ffmpeg atempo, preserving KEX format."""
    tmp_path = wav_path.with_suffix(".atempo.tmp.wav")
    af = build_atempo_chain(factor)
    try:
        run_media_subprocess(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(wav_path),
                "-af",
                af,
                "-ar",
                "22050",
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                str(tmp_path),
            ],
            text=True,
        )
        tmp_path.replace(wav_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def trim_wav_duration(wav_path: Path, target_dur: float) -> None:
    """Trim wav_path in-place to target_dur seconds, preserving KEX PCM format."""
    tmp_path = wav_path.with_suffix(".trim.tmp.wav")
    try:
        run_media_subprocess(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(wav_path),
                "-t",
                f"{target_dur:.6f}",
                "-ar",
                "22050",
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                str(tmp_path),
            ],
            text=True,
        )
        tmp_path.replace(wav_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def update_manifest(
    manifest_path: Path, voice: str, updates: dict[str, tuple[float, float]]
) -> int:
    """Update duration_s and atempo_factor in dub_work/manifest.json."""
    if not manifest_path.exists() or not updates:
        return 0
    count = 0
    prefixes = (f"thief.kpf:{voice.lower()}/", f"thief-ttm.kpf:{voice.lower()}/")

    def _modify(manifest: dict) -> dict:
        nonlocal count
        count = 0
        items = manifest.get("items", {})
        lower_lookup = {
            k.lower(): k
            for k in items
            if k.lower().startswith(prefixes)
        }
        for fname_lower, (new_dur, factor) in updates.items():
            for prefix in prefixes:
                key = lower_lookup.get(f"{prefix}{fname_lower}")
                if not key:
                    continue
                entry = items[key]
                entry["duration_s"] = round(new_dur, 3)
                entry["atempo_factor"] = round(factor, 4)
                if isinstance(entry.get("postprocess"), dict):
                    entry["postprocess"]["duration_s"] = round(new_dur, 3)
                count += 1
        return manifest

    locked_read_modify_write_json(manifest_path, _modify)
    return count


def is_valid_kex_format(codec: str, sample_rate: int, channels: int) -> bool:
    """Return True if WAV stream matches KEX PCM 16-bit 22050 Hz mono."""
    return codec == "pcm_s16le" and sample_rate == 22050 and channels == 1


def process_voice(
    voice: str,
    must_sync_set: set[tuple[str, str]] | None,
    wanted_stems: set[str] | None,
    dry_run: bool,
    verify_only: bool,
    must_sync_limits: dict[tuple[str, str], float | None] | None = None,
    must_sync_langs: dict[tuple[str, str], str] | None = None,
) -> VoiceStats | None:
    """Process or verify all Polish WAV files for a single voice."""
    pl_dir = REPO_DIR / "local" / "snd" / voice / "Polish"
    en_dir = REPO_DIR / "dub_work" / "src" / voice
    manifest_path = REPO_DIR / "dub_work" / "manifest.json"

    if not pl_dir.is_dir():
        print(f"Missing Polish audio directory: {pl_dir}", file=sys.stderr)
        return None

    en_by_lower = (
        {p.name.lower(): p for p in en_dir.iterdir() if p.is_file()}
        if en_dir.is_dir()
        else {}
    )
    pl_files = sorted(
        p for p in pl_dir.iterdir() if p.is_file() and p.suffix.lower() == ".wav"
    )
    if wanted_stems is not None:
        pl_files = [p for p in pl_files if p.stem.upper() in wanted_stems]

    stats = VoiceStats(total=len(pl_files))
    manifest_updates: dict[str, tuple[float, float]] = {}
    voice_lower = voice.lower()

    for pl_path in pl_files:
        key = (voice_lower, pl_path.stem.upper())
        if must_sync_limits is not None:
            is_must_sync = key in must_sync_limits
        else:
            is_must_sync = must_sync_set is None or key in must_sync_set

        if is_must_sync:
            stats.must_sync += 1
        else:
            stats.free_duration += 1

        try:
            pl_dur, codec, sr, ch = probe_wav(pl_path)
        except (ValueError, subprocess.SubprocessError, OSError) as exc:
            stats.bad_format += 1
            print(f"BADFMT {voice}/{pl_path.name}: {exc}", file=sys.stderr)
            continue

        initial_bad_format = not is_valid_kex_format(codec, sr, ch)

        def report_initial_bad_format() -> None:
            if initial_bad_format:
                stats.bad_format += 1
                print(f"BADFMT {voice}/{pl_path.name}: {codec} {sr} {ch}", file=sys.stderr)

        en_path = en_by_lower.get(pl_path.name.lower())
        en_dur: float | None = None
        if en_path:
            try:
                en_dur = probe_wav(en_path)[0]
            except (ValueError, subprocess.SubprocessError, OSError) as exc:
                print(f"WARN {voice}/{pl_path.name}: EN probe failed ({exc})", file=sys.stderr)

        if not is_must_sync:
            report_initial_bad_format()
            if en_dur is not None and pl_dur > en_dur:
                stats.free_over += 1
            stats.ok += 1
            continue

        configured_limit = (
            must_sync_limits.get(key) if must_sync_limits is not None else None
        )
        limit_dur = resolve_effective_sync_limit(configured_limit, en_dur)
        limit_lang = (
            (must_sync_langs or {}).get(key) or "EN"
            if (configured_limit is not None and configured_limit > 0.0)
            else "EN"
        )

        if limit_dur is None:
            report_initial_bad_format()
            stats.missing_en += 1
            print(
                f"WARN {voice}/{pl_path.name}: missing EN reference in {en_dir}",
                file=sys.stderr,
            )
            continue

        if pl_dur <= limit_dur:
            report_initial_bad_format()
            stats.ok += 1
            continue

        target_dur, factor = compute_atempo_target_and_factor(pl_dur, limit_dur)
        stats.max_factor = max(stats.max_factor, factor)

        if en_dur is not None:
            limit_desc = f"EN={en_dur:.3f}s LIMIT={limit_dur:.3f}s ({limit_lang})"
        else:
            limit_desc = f"LIMIT={limit_dur:.3f}s ({limit_lang})"

        if verify_only:
            report_initial_bad_format()
            stats.must_sync_over += 1
            print(
                f"OVER {voice}/{pl_path.name}: {limit_desc} PL={pl_dur:.3f}s "
                f"(must-sync exceeded)",
                file=sys.stderr,
            )
            continue

        if dry_run:
            report_initial_bad_format()
            print(
                f"{voice}/{pl_path.name}: {limit_desc} PL={pl_dur:.3f}s "
                f"factor={factor:.3f}"
            )
            stats.fixed += 1
            continue

        apply_atempo(pl_path, factor)
        new_dur, codec, sr, ch = probe_wav(pl_path)
        if new_dur > limit_dur:
            # Second pass if ffmpeg frame rounding left it slightly over
            factor2 = new_dur / target_dur
            apply_atempo(pl_path, factor2)
            new_dur, codec, sr, ch = probe_wav(pl_path)
            factor *= factor2

        if new_dur > limit_dur:
            stats.must_sync_over += 1
            print(
                f"WARN {voice}/{pl_path.name}: {limit_desc} NEW={new_dur:.3f}s",
                file=sys.stderr,
            )
        if not is_valid_kex_format(codec, sr, ch):
            stats.bad_format += 1
            print(f"BADFMT {voice}/{pl_path.name}: {codec} {sr} {ch}", file=sys.stderr)

        manifest_updates[pl_path.name.lower()] = (new_dur, factor)
        stats.fixed += 1

    if not dry_run and not verify_only:
        stats.manifest_updated = update_manifest(manifest_path, voice, manifest_updates)

    print(
        f"voice={voice} total={stats.total} must_sync={stats.must_sync} "
        f"free_duration={stats.free_duration} ok={stats.ok} fixed={stats.fixed} "
        f"free_over={stats.free_over} must_sync_over={stats.must_sync_over} "
        f"missing_en={stats.missing_en} bad_format={stats.bad_format} "
        f"max_factor={stats.max_factor:.3f} manifest_updated={stats.manifest_updated}"
    )
    return stats


def discover_voices() -> list[str]:
    """Return sorted voice names under local/snd/ that contain a Polish/ directory."""
    snd_dir = REPO_DIR / "local" / "snd"
    if not snd_dir.is_dir():
        return []
    return sorted(
        p.name
        for p in snd_dir.iterdir()
        if p.is_dir() and (p / "Polish").is_dir()
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    voice_group = parser.add_mutually_exclusive_group(required=True)
    voice_group.add_argument(
        "--voice",
        help="Voice directory name (e.g. Cutty, Garrett)",
    )
    voice_group.add_argument(
        "--all-voices",
        action="store_true",
        help="Process or verify all voices under local/snd/<Voice>/Polish",
    )
    parser.add_argument(
        "--files",
        default=None,
        help="Comma-separated list of file stems to process (e.g. HMA1201,HMA1202)",
    )
    parser.add_argument(
        "--sync-config",
        type=Path,
        default=DEFAULT_SYNC_CONFIG,
        help=f"Path to must-sync policy JSON (default: {DEFAULT_SYNC_CONFIG})",
    )
    parser.add_argument(
        "--all",
        action="store_true",
        help="Ignore must-sync policy and apply atempo to all files exceeding EN duration",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Only report must-sync files needing atempo without modifying files",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Verify KEX format and must-sync duration constraints without modifying files",
    )
    args = parser.parse_args()

    must_sync_set: set[tuple[str, str]] | None = None
    must_sync_limits: dict[tuple[str, str], float | None] | None = None
    must_sync_langs: dict[tuple[str, str], str] | None = None
    if not args.all:
        try:
            must_sync_limits, must_sync_langs = _load_must_sync_limits_and_langs(
                args.sync_config
            )
            must_sync_set = set(must_sync_limits.keys())
        except (FileNotFoundError, json.JSONDecodeError, KeyError, ValueError) as exc:
            print(f"Failed to load sync config: {exc}", file=sys.stderr)
            return 1

    wanted_stems = (
        {s.strip().upper() for s in args.files.split(",") if s.strip()}
        if args.files
        else None
    )
    voices = discover_voices() if args.all_voices else [args.voice]
    if not voices:
        print("No voices found to process.", file=sys.stderr)
        return 1

    has_error = False
    for voice in voices:
        stats = process_voice(
            voice=voice,
            must_sync_set=must_sync_set,
            wanted_stems=wanted_stems,
            dry_run=args.dry_run,
            verify_only=args.verify,
            must_sync_limits=must_sync_limits,
            must_sync_langs=must_sync_langs,
        )
        if (
            stats is None
            or stats.must_sync_over > 0
            or stats.bad_format > 0
            or (args.verify and stats.missing_en > 0)
        ):
            has_error = True

    return 1 if has_error else 0


if __name__ == "__main__":
    raise SystemExit(main())
