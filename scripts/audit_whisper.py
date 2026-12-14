#!/usr/bin/env python3
"""Local Whisper STT quality audit for generated Polish WAV dubbing files.

Processes all WAV files in local/snd/<Voice>/Polish/*.WAV using faster-whisper
(language="pl") and compares transcriptions against expected text_tts / loc_pl
from dub_work/overrides/<Voice>.json, accounting for GLOSSARY.md phonetic rules.
"""

from __future__ import annotations

import argparse
import ctypes
import datetime as dt
import json
import sys
import time
import wave
from pathlib import Path
from typing import Any

import numpy as np

REPO_DIR = Path(__file__).resolve().parent.parent
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from scripts.dub_pipeline.config import PipelineConfig  # noqa: E402
from scripts.dub_pipeline.runtime import ensure_qa_venv  # noqa: E402
from scripts.dub_pipeline.lexicon import (  # noqa: E402
    FORBIDDEN_AUDIO_RE,
    classify_issue,
    compute_metrics,
    levenshtein_distance,
    load_lexicon,
    normalize_text,
)

_CFG = PipelineConfig.from_env(repo_dir=REPO_DIR)
DEFAULT_SND_DIR = _CFG.local_snd_dir
DEFAULT_OVERRIDES_DIR = _CFG.overrides_dir
DEFAULT_OUT_DIR = _CFG.dub_work_dir / "whisper_audit"


def preload_nvidia_libs() -> None:
    """Preload pip-installed CUDA 12 cublas/cudnn shared libraries if present."""
    venv_lib = Path(sys.prefix) / "lib"
    nvidia_dirs = list(venv_lib.glob("python*/site-packages/nvidia/*/lib"))
    for lib_dir in nvidia_dirs:
        for so_name in ("libcublas.so.12", "libcublasLt.so.12", "libcudnn.so.9"):
            candidate = lib_dir / so_name
            if candidate.exists():
                try:
                    ctypes.CDLL(str(candidate), mode=ctypes.RTLD_GLOBAL)
                except OSError:
                    pass


def decode_wav_16k(wav_path: Path) -> tuple[np.ndarray, float]:
    """Decode PCM WAV to 16 kHz mono float32 numpy array and return (audio, duration_s)."""
    with wave.open(str(wav_path), "rb") as wf:
        sr = wf.getframerate()
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)

    if sampwidth == 2:
        audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    elif sampwidth == 4:
        audio = np.frombuffer(raw, dtype=np.int32).astype(np.float32) / 2147483648.0
    elif sampwidth == 1:
        audio = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    else:
        raise ValueError(f"Unsupported sample width {sampwidth} in {wav_path}")

    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)

    duration_s = len(audio) / float(sr) if sr > 0 else 0.0
    if sr != 16000 and len(audio) > 0:
        target_len = max(1, int(round(len(audio) * 16000.0 / sr)))
        x_old = np.arange(len(audio), dtype=np.float32)
        x_new = np.linspace(0, len(audio) - 1, target_len, dtype=np.float32)
        audio = np.interp(x_new, x_old, audio).astype(np.float32)

    return audio, duration_s


def load_voice_overrides(overrides_dir: Path) -> dict[str, dict[str, dict[str, Any]]]:
    """Load all dub_work/overrides/<Voice>.json keyed by (voice, STEM_UPPER)."""
    result: dict[str, dict[str, dict[str, Any]]] = {}
    for path in sorted(overrides_dir.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        voice = data.get("voice") or path.stem
        items = data.get("items", {})
        by_stem: dict[str, dict[str, Any]] = {}
        for stem, entry in items.items():
            if isinstance(entry, dict):
                by_stem[stem.upper()] = entry
        result[voice] = by_stem
    return result


def collect_wav_files(snd_dir: Path, voice_filter: str | None) -> list[tuple[str, Path]]:
    """Collect all (voice, wav_path) pairs under local/snd/<Voice>/Polish/*.wav."""
    pairs: list[tuple[str, Path]] = []
    for voice_dir in sorted(snd_dir.iterdir(), key=lambda p: p.name.lower()):
        if not voice_dir.is_dir():
            continue
        if voice_filter and voice_dir.name.lower() != voice_filter.lower():
            continue
        polish_dir = voice_dir / "Polish"
        if not polish_dir.is_dir():
            continue
        wavs = sorted(
            (p for p in polish_dir.iterdir() if p.is_file() and p.suffix.lower() == ".wav"),
            key=lambda p: p.name.lower(),
        )
        for wav in wavs:
            pairs.append((voice_dir.name, wav))
    return pairs


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def generate_markdown_report(report: dict[str, Any]) -> str:
    """Render a human-readable Markdown audit report."""
    s = report["summary"]
    lines = [
        "# Audyt STT (Whisper) — raport zgodności dubbingu PL",
        "",
        f"- **Data**: {report['generated_at']}",
        f"- **Model**: `{report['model']}` (`language={report['language']}`)",
        f"- **Przetworzone pliki WAV**: {s['total_wavs']}",
        f"- **Zgodne (`ok`)**: {s['ok_count']} ({s['ok_pct']:.1f}%)",
        f"- **Drobne rozbieżności (`minor`)**: {s['minor_count']}",
        f"- **Podejrzane / do weryfikacji (`high`)**: {s['high_count']}",
        f"- **Brak wpisu w overrides**: {s['missing_override_count']}",
        f"- **Średnie WER / CER**: {s['avg_wer']:.4f} / {s['avg_cer']:.4f}",
        "",
        "## Podsumowanie per głos",
        "",
        "| Głos | Pliki | OK | Minor | High | Śr. WER | Śr. CER |",
        "|------|------:|---:|------:|-----:|--------:|--------:|",
    ]
    for voice, vs in sorted(report["by_voice"].items(), key=lambda kv: (-kv[1]["high"], kv[0].lower())):
        lines.append(
            f"| {voice} | {vs['total']} | {vs['ok']} | {vs['minor']} | {vs['high']} | {vs['avg_wer']:.3f} | {vs['avg_cer']:.3f} |"
        )

    high_items = [item for item in report["items"] if item["severity"] == "high"]
    high_items.sort(key=lambda x: (-x["wer"], -x["cer"], x["voice"].lower(), x["filename"]))

    lines.extend([
        "",
        f"## Pliki o wysokiej rozbieżności (`high`: {len(high_items)})",
        "",
    ])
    for item in high_items:
        flags_str = ", ".join(item["flags"])
        lines.append(f"### `{item['voice']}/{item['filename']}` ({flags_str})")
        lines.append(f"- **Metryki**: WER={item['wer']:.2f}, CER={item['cer']:.2f}, seq={item['seq_ratio']:.2f}, czas={item['duration_s']:.2f}s")
        lines.append(f"- **Oczekiwane (`text_tts`)**: {item['expected_raw']}")
        lines.append(f"- **Whisper STT**: {item['whisper_text']}")
        lines.append("")

    minor_items = [item for item in report["items"] if item["severity"] == "minor"]
    minor_items.sort(key=lambda x: (-x["wer"], x["voice"].lower(), x["filename"]))
    lines.extend([
        f"## Drobne rozbieżności (`minor`: {len(minor_items)})",
        "",
        "| Plik | WER | CER | Oczekiwane (norm) | Whisper (norm) |",
        "|------|----:|----:|-------------------|----------------|",
    ])
    for item in minor_items[:200]:
        exp_esc = item["expected_norm"].replace("|", "\\|")
        hyp_esc = item["whisper_norm"].replace("|", "\\|")
        lines.append(f"| `{item['voice']}/{item['filename']}` | {item['wer']:.2f} | {item['cer']:.2f} | {exp_esc} | {hyp_esc} |")
    if len(minor_items) > 200:
        lines.append(f"| ... | | | *(pominięto {len(minor_items) - 200} kolejnych wpisów — pełna lista w `report.json`)* | |")

    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    ensure_qa_venv(("faster_whisper", "ctranslate2"), allow_whisper_venv=True)
    parser = argparse.ArgumentParser(description="Audit Polish WAV dubbing with local Whisper STT.")
    parser.add_argument("--model", default="large-v3-turbo", help="Whisper model name (default: large-v3-turbo)")
    parser.add_argument("--device", default="cuda", help="Inference device (default: cuda)")
    parser.add_argument("--compute-type", default="float16", help="CTranslate2 compute type (default: float16)")
    parser.add_argument("--language", default="pl", help="Whisper language code (default: pl)")
    parser.add_argument("--voice", default=None, help="Audit only a single voice directory")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT_DIR, help="Output directory for cache and reports")
    parser.add_argument("--force", action="store_true", help="Re-transcribe even if cached with matching mtime/size")
    args = parser.parse_args(argv)

    preload_nvidia_libs()
    from faster_whisper import WhisperModel

    wav_pairs = collect_wav_files(DEFAULT_SND_DIR, args.voice)
    if not wav_pairs:
        print("No WAV files found.", file=sys.stderr)
        return 1

    overrides = load_voice_overrides(DEFAULT_OVERRIDES_DIR)
    cache_path = args.out_dir / "transcripts.json"
    cache: dict[str, Any] = {}
    if cache_path.exists():
        cache = json.loads(cache_path.read_text(encoding="utf-8"))

    print(f"Loading WhisperModel({args.model!r}, device={args.device!r}, compute_type={args.compute_type!r})...")
    model = WhisperModel(args.model, device=args.device, compute_type=args.compute_type)

    total = len(wav_pairs)
    transcribed_new = 0
    t0 = time.monotonic()

    for idx, (voice, wav_path) in enumerate(wav_pairs, start=1):
        rel_key = wav_path.relative_to(REPO_DIR).as_posix()
        stat = wav_path.stat()
        cached = cache.get(rel_key)
        if (
            not args.force
            and isinstance(cached, dict)
            and cached.get("mtime_ns") == stat.st_mtime_ns
            and cached.get("size") == stat.st_size
            and cached.get("model") == args.model
        ):
            continue

        audio, duration_s = decode_wav_16k(wav_path)
        segments, info = model.transcribe(
            audio,
            language=args.language,
            beam_size=5,
            vad_filter=False,
            condition_on_previous_text=False,
        )
        text = " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()
        cache[rel_key] = {
            "voice": voice,
            "filename": wav_path.name,
            "stem": wav_path.stem,
            "mtime_ns": stat.st_mtime_ns,
            "size": stat.st_size,
            "duration_s": round(duration_s, 3),
            "model": args.model,
            "language": args.language,
            "language_probability": round(float(getattr(info, "language_probability", 1.0)), 4),
            "text": text,
        }
        transcribed_new += 1

        if transcribed_new % 100 == 0 or idx == total:
            elapsed = time.monotonic() - t0
            save_json(cache_path, cache)
            print(f"[{idx}/{total}] transcribed_new={transcribed_new} elapsed={elapsed:.1f}s")

    save_json(cache_path, cache)

    report_items: list[dict[str, Any]] = []
    by_voice: dict[str, dict[str, Any]] = {}
    missing_override = 0
    lexicon_entries = load_lexicon(_CFG.tts_lexicon_path)

    for voice, wav_path in wav_pairs:
        rel_key = wav_path.relative_to(REPO_DIR).as_posix()
        entry_stt = cache[rel_key]
        voice_ov = overrides.get(voice, {})
        ov_item = voice_ov.get(wav_path.stem.upper())

        if ov_item is None:
            missing_override += 1
            expected_raw = ""
        else:
            expected_raw = str(ov_item.get("text_tts") or ov_item.get("loc_pl") or "").strip()

        expected_norm = normalize_text(
            expected_raw,
            strip_tts_tags=True,
            entries=lexicon_entries,
            voice=voice,
        )
        whisper_text = entry_stt["text"]
        whisper_norm = normalize_text(
            whisper_text,
            strip_tts_tags=False,
            entries=lexicon_entries,
            voice=voice,
        )

        metrics = compute_metrics(expected_norm, whisper_norm)
        severity, flags = classify_issue(metrics, expected_norm, whisper_norm)
        if ov_item is None:
            flags.append("missing_override")

        item_report = {
            "voice": voice,
            "filename": wav_path.name,
            "rel_path": rel_key,
            "duration_s": entry_stt["duration_s"],
            "expected_raw": expected_raw,
            "expected_norm": expected_norm,
            "whisper_text": whisper_text,
            "whisper_norm": whisper_norm,
            "severity": severity,
            "flags": flags,
            **metrics,
        }
        report_items.append(item_report)

        vs = by_voice.setdefault(voice, {"total": 0, "ok": 0, "minor": 0, "high": 0, "wer_sum": 0.0, "cer_sum": 0.0})
        vs["total"] += 1
        vs[severity] += 1
        vs["wer_sum"] += metrics["wer"]
        vs["cer_sum"] += metrics["cer"]

    for vs in by_voice.values():
        n = max(1, vs["total"])
        vs["avg_wer"] = round(vs.pop("wer_sum") / n, 4)
        vs["avg_cer"] = round(vs.pop("cer_sum") / n, 4)

    ok_count = sum(1 for x in report_items if x["severity"] == "ok")
    minor_count = sum(1 for x in report_items if x["severity"] == "minor")
    high_count = sum(1 for x in report_items if x["severity"] == "high")
    avg_wer = sum(x["wer"] for x in report_items) / max(1, len(report_items))
    avg_cer = sum(x["cer"] for x in report_items) / max(1, len(report_items))

    report = {
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "model": args.model,
        "language": args.language,
        "summary": {
            "total_wavs": len(report_items),
            "ok_count": ok_count,
            "ok_pct": round(100.0 * ok_count / max(1, len(report_items)), 2),
            "minor_count": minor_count,
            "high_count": high_count,
            "missing_override_count": missing_override,
            "avg_wer": round(avg_wer, 4),
            "avg_cer": round(avg_cer, 4),
        },
        "by_voice": by_voice,
        "items": report_items,
    }

    save_json(args.out_dir / "report.json", report)
    (args.out_dir / "report.md").write_text(generate_markdown_report(report), encoding="utf-8")
    print(
        f"Audit complete: total={len(report_items)}, ok={ok_count}, minor={minor_count}, "
        f"high={high_count}, avg_wer={avg_wer:.4f}, avg_cer={avg_cer:.4f}"
    )
    print(f"Reports written to {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
