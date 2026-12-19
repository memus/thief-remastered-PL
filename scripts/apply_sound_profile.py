#!/usr/bin/env python3
"""Apply voice_profiles.json sound_profile FX (convolution_dungeon_discrete) to Polish WAVs."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import subprocess
import sys
import wave
from pathlib import Path
from typing import Any

import numpy as np

REPO_DIR = Path(__file__).resolve().parent.parent
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

try:
    from scripts.dub_pipeline.atomic_io import locked_read_modify_write_json
except ImportError:
    from dub_pipeline.atomic_io import locked_read_modify_write_json

DEFAULT_PROFILES_PATH = REPO_DIR / "dub_work" / "voice_profiles.json"
DEFAULT_MANIFEST_PATH = REPO_DIR / "dub_work" / "manifest.json"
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
    "mage_cCc_tight_shorter": {
        "preset_name": "mage_cCc_tight_shorter",
        "description": "Magowie (mage1, mage2): cave_v2 + zwarte c→C→c (reverse pre-echo 250 ms + echo po słowie 220/440 ms).",
        "fx_chain": {
            "engine": "numpy convolution IR + cCc pre/post echo",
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
            "pre_echo": {
                "len_s": 0.25,
                "gain": 0.36,
                "hp_hz": 200.0,
                "lp_hz": 2300.0,
                "seed": 404,
            },
            "post_echo": {
                "taps_ms_gain": [[220.0, 0.28], [440.0, 0.12]],
                "pad_s": 0.85,
                "hp_hz": 180.0,
                "lp_hz": 2800.0,
            },
            "loudness_target": "peak <= -0.5 dB",
            "output_format": "pcm_s16le, 16-bit, 22050 Hz, mono",
        },
    },
}


def _require_number(cfg: dict[str, Any], key: str) -> float:
    val = cfg.get(key)
    if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(float(val)):
        raise ValueError(f"sound_profile.fx_chain.reverb.{key} must be a finite number, got {val!r}")
    return float(val)


def validate_sound_profile(profile: dict[str, Any]) -> dict[str, Any]:
    """Validate sound_profile schema and numeric bounds, returning reverb_cfg."""
    if not isinstance(profile, dict):
        raise ValueError("sound_profile must be a JSON object")
    fx_chain = profile.get("fx_chain")
    if not isinstance(fx_chain, dict):
        raise ValueError("sound_profile.fx_chain must be a JSON object")
    reverb_cfg = fx_chain.get("reverb")
    if not isinstance(reverb_cfg, dict):
        raise ValueError("sound_profile.fx_chain.reverb must be a JSON object")
    if reverb_cfg.get("type") != "convolution_dungeon_discrete":
        raise ValueError(
            f"Unsupported reverb type: {reverb_cfg.get('type')!r}"
        )

    ir_length_s = _require_number(reverb_cfg, "ir_length_s")
    if not (0.0 < ir_length_s <= 30.0):
        raise ValueError(f"ir_length_s out of bounds (0, 30]: {ir_length_s}")
    rt60_s = _require_number(reverb_cfg, "rt60_s")
    if not (0.0 < rt60_s <= 30.0):
        raise ValueError(f"rt60_s out of bounds (0, 30]: {rt60_s}")
    tail_s = _require_number(reverb_cfg, "tail_s")
    if not (0.0 <= tail_s <= 30.0):
        raise ValueError(f"tail_s out of bounds [0, 30]: {tail_s}")
    late_start_s = _require_number(reverb_cfg, "late_start_s")
    if late_start_s < 0.0:
        raise ValueError(f"late_start_s must be >= 0: {late_start_s}")
    late_density = _require_number(reverb_cfg, "late_density")
    if not (0.0 <= late_density <= 1.0):
        raise ValueError(f"late_density out of bounds [0, 1]: {late_density}")
    for non_neg_key in ("late_gain", "hp_hz", "hf_damp_hz", "dry_gain", "wet_gain"):
        if _require_number(reverb_cfg, non_neg_key) < 0.0:
            raise ValueError(f"{non_neg_key} must be >= 0")

    ir_seed = reverb_cfg.get("ir_seed")
    if isinstance(ir_seed, bool) or not isinstance(ir_seed, int):
        raise ValueError(f"ir_seed must be an integer, got {ir_seed!r}")

    early = reverb_cfg.get("early_reflections_ms")
    if not isinstance(early, list):
        raise ValueError("early_reflections_ms must be a list of [delay_ms, amp] pairs")
    for idx, item in enumerate(early):
        if (
            not isinstance(item, (list, tuple))
            or len(item) != 2
            or isinstance(item[0], bool)
            or isinstance(item[1], bool)
            or not isinstance(item[0], (int, float))
            or not isinstance(item[1], (int, float))
            or float(item[0]) < 0.0
        ):
            raise ValueError(f"Invalid early_reflections_ms[{idx}]: {item!r}")

    return reverb_cfg


def compute_sound_profile_hash(profile: dict[str, Any]) -> str:
    """Compute a deterministic SHA-256 hex digest for a sound_profile dictionary."""
    canonical = json.dumps(profile, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def _manifest_keys_for_wav(voice_name: str, fname_lower: str) -> tuple[str, str]:
    v_lower = voice_name.strip().lower()
    return (f"thief.kpf:{v_lower}/{fname_lower}", f"thief-ttm.kpf:{v_lower}/{fname_lower}")


def _is_already_applied_in_manifest(
    manifest_items: dict[str, Any],
    voice_name: str,
    fname_lower: str,
    profile_hash: str,
) -> bool:
    prefixes = (f"thief.kpf:{voice_name.strip().lower()}/", f"thief-ttm.kpf:{voice_name.strip().lower()}/")
    for k, entry in manifest_items.items():
        if not isinstance(entry, dict):
            continue
        kl = k.lower()
        if any(kl == f"{p}{fname_lower}" for p in prefixes):
            sp = entry.get("sound_profile")
            if isinstance(sp, dict) and sp.get("preset_hash") == profile_hash:
                return True
    return False


def _update_manifest_sound_profile(
    manifest_path: Path,
    voice_name: str,
    updates: dict[str, tuple[float, str | None, str | None]],
) -> int:
    """Atomically update duration_s and sound_profile metadata in manifest.json."""
    if not manifest_path.is_file() or not updates:
        return 0
    count = 0
    prefixes = (f"thief.kpf:{voice_name.strip().lower()}/", f"thief-ttm.kpf:{voice_name.strip().lower()}/")
    now_iso = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

    def _modify(manifest: dict[str, Any]) -> dict[str, Any]:
        nonlocal count
        count = 0
        items = manifest.get("items", {})
        lower_lookup = {k.lower(): k for k in items if k.lower().startswith(prefixes)}
        for fname_lower, (new_dur, preset_name, preset_hash) in updates.items():
            for prefix in prefixes:
                key = lower_lookup.get(f"{prefix}{fname_lower}")
                if not key:
                    continue
                entry = items[key]
                entry["duration_s"] = round(new_dur, 3)
                if isinstance(entry.get("postprocess"), dict):
                    entry["postprocess"]["duration_s"] = round(new_dur, 3)
                if preset_hash is None:
                    entry.pop("sound_profile", None)
                else:
                    entry["sound_profile"] = {
                        "preset_name": preset_name,
                        "preset_hash": preset_hash,
                        "applied_at": now_iso,
                    }
                count += 1
        return manifest

    locked_read_modify_write_json(manifest_path, _modify)
    return count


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


def _bandpass_fft(x: np.ndarray, sr: int, hp_hz: float, lp_hz: float) -> np.ndarray:
    n = len(x)
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    hp = freqs / np.sqrt(freqs**2 + hp_hz**2) if hp_hz > 0 else 1.0
    lp = 1.0 / np.sqrt(1.0 + (freqs / lp_hz) ** 2) if lp_hz > 0 else 1.0
    return np.fft.irfft(np.fft.rfft(x) * hp * lp, n=n)


def _build_pre_echo_ir(duration_s: float, decay_s: float, sr: int, seed: int = 404) -> np.ndarray:
    n = max(1, int(round(duration_s * sr)))
    rng = np.random.default_rng(seed)
    t = np.arange(n, dtype=np.float64) / sr
    ir = rng.standard_normal(n) * np.exp(-math.log(1000.0) * t / max(0.05, decay_s))
    fade_in = min(n, int(round(0.015 * sr)))
    if fade_in > 0:
        ir[:fade_in] *= np.linspace(0.0, 1.0, fade_in)
    norm = float(np.linalg.norm(ir))
    if norm > 0.0:
        ir /= norm
    return ir


def apply_c_C_c_echo(
    dry_base: np.ndarray,
    reverb_base: np.ndarray,
    sr: int,
    pre_echo_cfg: dict[str, Any],
    post_echo_cfg: dict[str, Any] | None = None,
) -> np.ndarray:
    """Apply ghostly c -> C -> c effect: reverse pre-echo swell + cave_v2 main voice + trailing echo."""
    pre_len_s = float(pre_echo_cfg["len_s"])
    pre_gain = float(pre_echo_cfg["gain"])
    pre_hp = float(pre_echo_cfg.get("hp_hz", 200.0))
    pre_lp = float(pre_echo_cfg.get("lp_hz", 2300.0))
    pre_seed = int(pre_echo_cfg.get("seed", 404))

    post_cfg = post_echo_cfg or {}
    post_taps = post_cfg.get("taps_ms_gain", [])
    post_pad_s = float(post_cfg.get("pad_s", 0.0))
    post_hp = float(post_cfg.get("hp_hz", 180.0))
    post_lp = float(post_cfg.get("lp_hz", 2800.0))

    lead = int(round(pre_len_s * sr))
    tail = int(round(post_pad_s * sr))
    out_len = lead + max(len(reverb_base), len(dry_base)) + tail

    main = np.zeros(out_len, dtype=np.float64)
    main[lead : lead + len(reverb_base)] = reverb_base

    dry_shifted = np.zeros(out_len, dtype=np.float64)
    dry_shifted[lead : lead + len(dry_base)] = dry_base

    pre_src = _bandpass_fft(dry_shifted, sr, hp_hz=pre_hp, lp_hz=pre_lp)
    pre_ir = _build_pre_echo_ir(pre_len_s, decay_s=max(0.14, pre_len_s * 0.85), sr=sr, seed=pre_seed)
    rev_src = pre_src[::-1]
    n_fft = 1 << (len(rev_src) + len(pre_ir) - 2).bit_length()
    rev_wet = np.fft.irfft(np.fft.rfft(rev_src, n=n_fft) * np.fft.rfft(pre_ir, n=n_fft), n=n_fft)
    pre_echo = rev_wet[:out_len][::-1]

    dry_rms = float(np.sqrt(np.mean(dry_base**2))) if dry_base.size else 0.0
    pre_rms = float(np.sqrt(np.mean(pre_echo**2))) if pre_echo.size else 0.0
    if dry_rms > 0.0 and pre_rms > 0.0:
        pre_echo *= (dry_rms / pre_rms) * pre_gain

    post_echo = np.zeros(out_len, dtype=np.float64)
    if post_taps:
        post_src = _bandpass_fft(dry_shifted, sr, hp_hz=post_hp, lp_hz=post_lp)
        for delay_ms, gain in post_taps:
            d = int(round(float(delay_ms) * 0.001 * sr))
            if 0 < d < out_len:
                post_echo[d:] += float(gain) * post_src[:-d]

    mixed = main + pre_echo + post_echo
    max_peak = 10.0 ** (MAX_PEAK_DB / 20.0)
    peak = float(np.max(np.abs(mixed)))
    if peak > max_peak:
        mixed *= max_peak / peak
    return mixed


def apply_echo_filter(wav_path: Path, echo_filter: str, pad_s: float = 0.0) -> None:
    """Apply an ffmpeg echo/delay filter (e.g. aecho) to a mono 16-bit 22050 Hz WAV atomically."""
    if pad_s > 0.0:
        af = f"apad=pad_dur={pad_s:.2f},{echo_filter},alimiter=limit=0.94"
    else:
        af = f"{echo_filter},alimiter=limit=0.94"
    tmp_path = wav_path.with_suffix(".echo.tmp.wav")
    try:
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
                str(EXPECTED_SAMPLE_RATE),
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                str(tmp_path),
            ],
            check=True,
        )
        tmp_path.replace(wav_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def collect_wav_files(voice_dir: Path, files_arg: str | None) -> list[Path]:
    """Collect target WAV files in local/snd/<Voice>/Polish, optionally filtered by stems."""
    if not voice_dir.is_dir():
        raise FileNotFoundError(f"Voice Polish directory not found: {voice_dir}")
    wavs = sorted(p for p in voice_dir.iterdir() if p.is_file() and p.suffix.lower() == ".wav")
    if not files_arg:
        return wavs
    wanted = {s.strip().upper() for s in files_arg.split(",") if s.strip()}
    return [p for p in wavs if p.stem.upper() in wanted]


def main(argv: list[str] | None = None) -> int:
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
    parser.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help=f"Path to manifest.json (default: <REPO_DIR>/dub_work/manifest.json)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-apply sound_profile even if manifest already records the same preset_hash",
    )
    parser.add_argument("--dry-run", action="store_true", help="Report files without modifying")
    args = parser.parse_args(argv)

    if args.preset:
        voice_name = args.voice.strip()
        profile = BUILTIN_PRESETS[args.preset]
    else:
        voice_name, profile = load_voice_sound_profile(args.profiles, args.voice)

    try:
        reverb_cfg = validate_sound_profile(profile)
    except ValueError as exc:
        print(f"Invalid sound_profile for {voice_name}: {exc}", file=sys.stderr)
        return 1

    profile_hash = compute_sound_profile_hash(profile)
    preset_name = str(profile.get("preset_name") or reverb_cfg.get("type"))
    manifest_path = args.manifest if args.manifest is not None else (REPO_DIR / "dub_work" / "manifest.json")

    manifest_items: dict[str, Any] = {}
    if manifest_path.is_file():
        manifest_items = json.loads(manifest_path.read_text(encoding="utf-8")).get("items", {})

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
        f"voice={voice_name} preset={preset_name} hash={profile_hash} "
        f"undo={args.undo_preset} files={len(wavs)} force={args.force} dry_run={args.dry_run}"
    )

    manifest_updates: dict[str, tuple[float, str | None, str | None]] = {}
    skipped = 0
    processed_count = 0

    for wav_path in wavs:
        fname_lower = wav_path.name.lower()
        if (
            not args.force
            and not args.only_undo
            and not args.undo_preset
            and _is_already_applied_in_manifest(manifest_items, voice_name, fname_lower, profile_hash)
        ):
            skipped += 1
            continue

        samples, sr = read_wav_mono_f64(wav_path)
        if args.dry_run:
            processed_count += 1
            continue
        cur = samples
        for _, u_cfg, u_ir in undo_steps:
            cur = undo_convolution_reverb(cur, u_ir, u_cfg, sr)
        processed = cur if args.only_undo else apply_convolution_reverb(cur, ir, reverb_cfg, sr)
        fx_chain = profile.get("fx_chain") or {}
        if not args.only_undo and fx_chain.get("pre_echo"):
            processed = apply_c_C_c_echo(
                dry_base=cur,
                reverb_base=processed,
                sr=sr,
                pre_echo_cfg=fx_chain["pre_echo"],
                post_echo_cfg=fx_chain.get("post_echo"),
            )
            write_wav_mono_s16(wav_path, processed, sr)
            new_dur = len(processed) / float(sr)
        else:
            write_wav_mono_s16(wav_path, processed, sr)
            echo_filter = fx_chain.get("echo_filter")
            if not args.only_undo and echo_filter:
                echo_pad_s = float(fx_chain.get("echo_pad_s") or 0.0)
                apply_echo_filter(wav_path, str(echo_filter), echo_pad_s)
                with wave.open(str(wav_path), "rb") as wf:
                    new_dur = wf.getnframes() / float(wf.getframerate())
            else:
                new_dur = len(processed) / float(sr)
        if args.only_undo:
            manifest_updates[fname_lower] = (new_dur, None, None)
        else:
            manifest_updates[fname_lower] = (new_dur, preset_name, profile_hash)
        processed_count += 1

    if not args.dry_run and manifest_updates:
        _update_manifest_sound_profile(manifest_path, voice_name, manifest_updates)

    print(
        f"Done: {'checked' if args.dry_run else 'processed'} {processed_count} WAV files "
        f"(skipped={skipped}) for {voice_name}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
