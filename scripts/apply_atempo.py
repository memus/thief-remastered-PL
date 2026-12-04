#!/usr/bin/env python3
"""Apply ffmpeg atempo speedup to Polish WAV files that exceed EN duration."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent


def probe_wav(path: Path) -> tuple[float, str, int, int]:
    """Return (duration_s, codec, sample_rate, channels) via ffprobe."""
    res = subprocess.run(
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
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(res.stdout)
    stream = data["streams"][0]
    dur = float(data["format"]["duration"])
    return (
        dur,
        str(stream["codec_name"]),
        int(stream["sample_rate"]),
        int(stream["channels"]),
    )


def build_atempo_chain(factor: float) -> str:
    """Build ffmpeg atempo filter chain supporting factors > 2.0."""
    parts: list[str] = []
    remaining = factor
    while remaining > 2.0:
        parts.append("atempo=2.0")
        remaining /= 2.0
    parts.append(f"atempo={remaining:.6f}")
    return ",".join(parts)


def apply_atempo(wav_path: Path, factor: float) -> None:
    """Speed up wav_path in-place using ffmpeg atempo, preserving KEX format."""
    tmp_path = wav_path.with_suffix(".atempo.tmp.wav")
    af = build_atempo_chain(factor)
    subprocess.run(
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
        check=True,
    )
    tmp_path.replace(wav_path)


def update_manifest(
    manifest_path: Path, voice: str, updates: dict[str, tuple[float, float]]
) -> int:
    """Update duration_s and atempo_factor in dub_work/manifest.json."""
    if not manifest_path.exists() or not updates:
        return 0
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    items = manifest.get("items", {})
    lower_lookup = {
        k.lower(): k
        for k in items
        if k.lower().startswith(f"thief.kpf:{voice.lower()}/")
    }
    count = 0
    for fname_lower, (new_dur, factor) in updates.items():
        key = lower_lookup.get(f"thief.kpf:{voice.lower()}/{fname_lower}")
        if not key:
            continue
        entry = items[key]
        entry["duration_s"] = round(new_dur, 3)
        entry["atempo_factor"] = round(factor, 4)
        if isinstance(entry.get("postprocess"), dict):
            entry["postprocess"]["duration_s"] = round(new_dur, 3)
        count += 1
    manifest_path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--voice", required=True, help="Voice directory name (e.g. Cutty, Garrett)")
    parser.add_argument("--files", default=None, help="Comma-separated list of file stems to process (e.g. HMA1201,HMA1202)")
    parser.add_argument("--dry-run", action="store_true", help="Only report files needing atempo")
    args = parser.parse_args()

    pl_dir = REPO_DIR / "local" / "snd" / args.voice / "Polish"
    en_dir = REPO_DIR / "dub_work" / "src" / args.voice
    manifest_path = REPO_DIR / "dub_work" / "manifest.json"

    if not pl_dir.is_dir() or not en_dir.is_dir():
        print(f"Missing directory: {pl_dir} or {en_dir}", file=sys.stderr)
        return 1

    en_by_lower = {p.name.lower(): p for p in en_dir.iterdir() if p.is_file()}
    pl_files = sorted(p for p in pl_dir.iterdir() if p.is_file() and p.suffix.lower() == ".wav")
    if args.files:
        wanted = {s.strip().upper() for s in args.files.split(",") if s.strip()}
        pl_files = [p for p in pl_files if p.stem.upper() in wanted]

    ok_count = 0
    fixed_count = 0
    still_over = 0
    bad_format = 0
    max_factor = 1.0
    manifest_updates: dict[str, tuple[float, float]] = {}

    for pl_path in pl_files:
        en_path = en_by_lower.get(pl_path.name.lower())
        if not en_path:
            continue
        en_dur, _, _, _ = probe_wav(en_path)
        pl_dur, codec, sr, ch = probe_wav(pl_path)

        if pl_dur <= en_dur:
            ok_count += 1
            if codec != "pcm_s16le" or sr != 22050 or ch != 1:
                bad_format += 1
            continue

        target_dur = min(en_dur - 0.03, en_dur * 0.985) if en_dur > 0.2 else en_dur * 0.96
        factor = pl_dur / max(target_dur, 0.05)
        max_factor = max(max_factor, factor)

        if args.dry_run:
            print(f"{pl_path.name}: EN={en_dur:.3f}s PL={pl_dur:.3f}s factor={factor:.3f}")
            fixed_count += 1
            continue

        apply_atempo(pl_path, factor)
        new_dur, codec, sr, ch = probe_wav(pl_path)
        if new_dur > en_dur:
            # Second pass if ffmpeg frame rounding left it slightly over
            factor2 = new_dur / max(target_dur, 0.05)
            apply_atempo(pl_path, factor2)
            new_dur, codec, sr, ch = probe_wav(pl_path)
            factor *= factor2

        if new_dur > en_dur:
            still_over += 1
            print(f"WARN {pl_path.name}: EN={en_dur:.3f}s NEW={new_dur:.3f}s", file=sys.stderr)
        if codec != "pcm_s16le" or sr != 22050 or ch != 1:
            bad_format += 1
            print(f"BADFMT {pl_path.name}: {codec} {sr} {ch}", file=sys.stderr)

        manifest_updates[pl_path.name.lower()] = (new_dur, factor)
        fixed_count += 1

    updated_manifest = 0
    if not args.dry_run:
        updated_manifest = update_manifest(manifest_path, args.voice, manifest_updates)

    print(
        f"voice={args.voice} total={len(pl_files)} ok={ok_count} fixed={fixed_count} "
        f"still_over={still_over} bad_format={bad_format} max_factor={max_factor:.3f} "
        f"manifest_updated={updated_manifest}"
    )
    return 1 if (still_over > 0 or bad_format > 0) else 0


if __name__ == "__main__":
    raise SystemExit(main())
