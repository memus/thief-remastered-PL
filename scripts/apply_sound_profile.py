#!/usr/bin/env python3
"""Apply voice_profiles.json sound_profile FX (convolution_dungeon_discrete) to Polish WAVs."""

from __future__ import annotations

import argparse
import json
import math
import sys
import wave
from pathlib import Path
from typing import Any

import numpy as np

REPO_DIR = Path(__file__).resolve().parent.parent
DEFAULT_PROFILES_PATH = REPO_DIR / "dub_work" / "voice_profiles.json"
EXPECTED_SAMPLE_RATE = 22050
MAX_PEAK_DB = -0.5

BUILTIN_PRESETS: dict[str, dict[str, Any]] = {
    "dungeon_cell_subtle_v2": {
        "preset_name": "dungeon_cell_subtle_v2",
        "fx_chain": {
            "engine": "numpy convolution IR",
            "reverb": {
                "type": "convolution_dungeon_discrete",
                "early_reflections_ms": [
                    [18.0, 1.0],
                    [31.0, 0.78],
                    [46.0, 0.65],
                    [67.0, 0.48],
                    [92.0, 0.35],
                    [125.0, 0.24],
                ],
                "late_start_s": 0.045,
                "late_density": 0.04,
                "late_gain": 0.35,
                "rt60_s": 0.45,
                "ir_length_s": 0.65,
                "hf_damp_hz": 2200.0,
                "hp_hz": 110.0,
                "ir_seed": 101,
                "ir_norm": "l2",
                "dry_gain": 0.94,
                "wet_gain": 0.2,
                "tail_s": 0.3,
            },
        },
    },
    "cave_v2": {
        "preset_name": "cave_v2",
        "fx_chain": {
            "engine": "numpy convolution IR",
            "reverb": {
                "type": "convolution_dungeon_discrete",
                "early_reflections_ms": [
                    [26.0, 1.0],
                    [44.0, 0.76],
                    [68.0, 0.58],
                    [98.0, 0.42],
                    [138.0, 0.28],
                ],
                "late_start_s": 0.065,
                "late_density": 0.05,
                "late_gain": 0.30,
                "rt60_s": 0.80,
                "ir_length_s": 1.0,
                "hf_damp_hz": 1900.0,
                "hp_hz": 105.0,
                "ir_seed": 303,
                "ir_norm": "l2",
                "dry_gain": 0.96,
                "wet_gain": 0.13,
                "tail_s": 0.40,
            },
        },
    },
}


def load_voice_sound_profile(profiles_path: Path, voice: str) -> tuple[str, dict[str, Any]]:
    """Load (canonical_voice_name, sound_profile) from voice_profiles.json."""
    if not profiles_path.is_file():
        raise FileNotFoundError(f"Voice profiles not found: {profiles_path}")
    data = json.loads(profiles_path.read_text(encoding="utf-8"))
    for key, val in data.items():
        if key.lower() == voice.strip().lower():
            profile = val.get("sound_profile")
            if not isinstance(profile, dict):
                raise ValueError(f"Voice '{key}' has no sound_profile in {profiles_path}")
            return key, profile
    raise ValueError(f"Voice '{voice}' not found in {profiles_path}")


def read_wav_mono_f64(wav_path: Path) -> tuple[np.ndarray, int]:
    """Read a 16-bit mono PCM WAV file into a float64 array in [-1.0, 1.0]."""
    with wave.open(str(wav_path), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sr = wf.getframerate()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)
    if channels != 1 or sampwidth != 2 or sr != EXPECTED_SAMPLE_RATE:
        raise ValueError(
            f"{wav_path}: expected mono 16-bit {EXPECTED_SAMPLE_RATE} Hz, "
            f"got ch={channels} sw={sampwidth * 8}-bit sr={sr}"
        )
    samples = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
    return samples, sr


def write_wav_mono_s16(wav_path: Path, samples: np.ndarray, sr: int) -> None:
    """Atomically write a float64 array in [-1.0, 1.0] as a 16-bit mono PCM WAV."""
    pcm = np.clip(np.round(samples * 32767.0), -32768, 32767).astype("<i2")
    tmp_path = wav_path.with_suffix(".fx.tmp.wav")
    try:
        with wave.open(str(tmp_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm.tobytes())
        tmp_path.replace(wav_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def build_dungeon_ir(reverb_cfg: dict[str, Any], sr: int) -> np.ndarray:
    """Build discrete early-reflection + sparse late-tail dungeon impulse response."""
    ir_len = int(round(float(reverb_cfg["ir_length_s"]) * sr))
    ir = np.zeros(ir_len, dtype=np.float64)

    for delay_ms, amp in reverb_cfg["early_reflections_ms"]:
        idx = int(round(float(delay_ms) * 0.001 * sr))
        if 0 <= idx < ir_len:
            ir[idx] += float(amp)

    late_start = int(round(float(reverb_cfg["late_start_s"]) * sr))
    if late_start < ir_len:
        n_late = ir_len - late_start
        rng = np.random.default_rng(int(reverb_cfg["ir_seed"]))
        mask = rng.random(n_late) < float(reverb_cfg["late_density"])
        noise = rng.standard_normal(n_late) * mask
        t = np.arange(n_late, dtype=np.float64) / sr
        decay = np.exp(-math.log(1000.0) * t / float(reverb_cfg["rt60_s"]))
        ir[late_start:] += float(reverb_cfg["late_gain"]) * noise * decay

    freqs = np.fft.rfftfreq(ir_len, 1.0 / sr)
    hp_hz = float(reverb_cfg["hp_hz"])
    hf_damp_hz = float(reverb_cfg["hf_damp_hz"])
    hp_resp = freqs / np.sqrt(freqs**2 + hp_hz**2) if hp_hz > 0 else 1.0
    lp_resp = 1.0 / np.sqrt(1.0 + (freqs / hf_damp_hz) ** 2) if hf_damp_hz > 0 else 1.0
    ir = np.fft.irfft(np.fft.rfft(ir) * hp_resp * lp_resp, n=ir_len)

    if reverb_cfg.get("ir_norm") == "l2":
        norm = float(np.linalg.norm(ir))
        if norm > 0.0:
            ir /= norm
    return ir


def apply_convolution_reverb(
    samples: np.ndarray, ir: np.ndarray, reverb_cfg: dict[str, Any], sr: int
) -> np.ndarray:
    """Convolve samples with IR, mix dry/wet, add tail, match RMS, and limit peak."""
    tail_samples = int(round(float(reverb_cfg["tail_s"]) * sr))
    out_len = len(samples) + tail_samples
    n_fft = 1 << (len(samples) + len(ir) - 2).bit_length()
    wet_full = np.fft.irfft(np.fft.rfft(samples, n=n_fft) * np.fft.rfft(ir, n=n_fft), n=n_fft)

    dry = np.pad(samples, (0, tail_samples))
    wet = wet_full[:out_len]
    mixed = float(reverb_cfg["dry_gain"]) * dry + float(reverb_cfg["wet_gain"]) * wet

    orig_rms = float(np.sqrt(np.mean(samples**2)))
    out_rms = float(np.sqrt(np.mean(mixed[: len(samples)] ** 2)))
    if orig_rms > 0.0 and out_rms > 0.0:
        mixed *= orig_rms / out_rms

    max_peak = 10.0 ** (MAX_PEAK_DB / 20.0)
    peak = float(np.max(np.abs(mixed)))
    if peak > max_peak:
        mixed *= max_peak / peak
    return mixed


def undo_convolution_reverb(
    samples: np.ndarray, ir: np.ndarray, reverb_cfg: dict[str, Any], sr: int
) -> np.ndarray:
    """Invert a previously applied LTI convolution reverb via Wiener deconvolution."""
    tail_samples = int(round(float(reverb_cfg["tail_s"]) * sr))
    kernel = np.zeros(len(ir), dtype=np.float64)
    kernel[0] = float(reverb_cfg["dry_gain"])
    kernel += float(reverb_cfg["wet_gain"]) * ir

    n_fft = 1 << (len(samples) + len(kernel) - 2).bit_length()
    h_spec = np.fft.rfft(kernel, n=n_fft)
    y_spec = np.fft.rfft(samples, n=n_fft)
    inv_spec = np.conj(h_spec) / (np.abs(h_spec) ** 2 + 1e-4)
    recovered = np.fft.irfft(y_spec * inv_spec, n=n_fft)

    orig_len = max(1, len(samples) - tail_samples)
    return recovered[:orig_len]


def collect_wav_files(voice_dir: Path, files_arg: str | None) -> list[Path]:
    """Collect target WAV files in local/snd/<Voice>/Polish, optionally filtered by stems."""
    if not voice_dir.is_dir():
        raise FileNotFoundError(f"Voice Polish directory not found: {voice_dir}")
    wavs = sorted(p for p in voice_dir.iterdir() if p.is_file() and p.suffix.lower() == ".wav")
    if not files_arg:
        return wavs
    wanted = {s.strip().upper() for s in files_arg.split(",") if s.strip()}
    return [p for p in wavs if p.stem.upper() in wanted]


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Apply sound_profile FX from voice_profiles.json to Polish WAV files."
    )
    parser.add_argument("--voice", required=True, help="Voice directory name (e.g. GUARD2, GUARD3)")
    parser.add_argument("--files", help="Comma-separated list of file stems to process")
    parser.add_argument(
        "--preset",
        choices=sorted(BUILTIN_PRESETS),
        help="Optional built-in FX preset overriding voice_profiles.json",
    )
    parser.add_argument(
        "--undo-preset",
        action="append",
        choices=sorted(BUILTIN_PRESETS),
        default=[],
        help="Undo previously applied built-in preset(s) via deconvolution before applying target preset",
    )
    parser.add_argument(
        "--only-undo",
        action="store_true",
        help="Only undo --undo-preset without applying a new preset",
    )
    parser.add_argument(
        "--profiles",
        type=Path,
        default=DEFAULT_PROFILES_PATH,
        help=f"Path to voice_profiles.json (default: {DEFAULT_PROFILES_PATH})",
    )
    parser.add_argument("--dry-run", action="store_true", help="Report files without modifying")
    args = parser.parse_args()

    if args.preset:
        voice_name = args.voice.strip()
        profile = BUILTIN_PRESETS[args.preset]
    else:
        voice_name, profile = load_voice_sound_profile(args.profiles, args.voice)
    fx_chain = profile.get("fx_chain", {})
    reverb_cfg = fx_chain.get("reverb", {})
    if reverb_cfg.get("type") != "convolution_dungeon_discrete":
        print(
            f"Unsupported reverb type for {voice_name}: {reverb_cfg.get('type')}",
            file=sys.stderr,
        )
        return 1

    voice_dir = REPO_DIR / "local" / "snd" / voice_name / "Polish"
    wavs = collect_wav_files(voice_dir, args.files)
    if not wavs:
        print(f"No matching WAV files found in {voice_dir}", file=sys.stderr)
        return 1

    ir = build_dungeon_ir(reverb_cfg, EXPECTED_SAMPLE_RATE)
    undo_steps = [
        (
            name,
            BUILTIN_PRESETS[name]["fx_chain"]["reverb"],
            build_dungeon_ir(BUILTIN_PRESETS[name]["fx_chain"]["reverb"], EXPECTED_SAMPLE_RATE),
        )
        for name in args.undo_preset
    ]
    print(
        f"voice={voice_name} preset={profile.get('preset_name')} "
        f"undo={args.undo_preset} files={len(wavs)} dry_run={args.dry_run}"
    )

    for wav_path in wavs:
        samples, sr = read_wav_mono_f64(wav_path)
        if args.dry_run:
            continue
        cur = samples
        for _, u_cfg, u_ir in undo_steps:
            cur = undo_convolution_reverb(cur, u_ir, u_cfg, sr)
        processed = cur if args.only_undo else apply_convolution_reverb(cur, ir, reverb_cfg, sr)
        write_wav_mono_s16(wav_path, processed, sr)

    print(f"Done: {'checked' if args.dry_run else 'processed'} {len(wavs)} WAV files for {voice_name}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
