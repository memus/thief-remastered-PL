#!/usr/bin/env python3
"""Wspólne fixture'y pytest — deterministyczny generator Golden WAVs (§7.2)."""

from __future__ import annotations

import sys
import wave
from pathlib import Path

import numpy as np
import pytest

_REPO_DIR = Path(__file__).resolve().parent.parent
if str(_REPO_DIR) not in sys.path:
    sys.path.insert(0, str(_REPO_DIR))

from scripts.dub_pipeline.runtime import ensure_qa_venv, has_all_modules  # noqa: E402

_QA_REQUIRED_MODULES = ("faster_whisper", "ctranslate2", "onnxruntime", "audonnx", "mcp")


def pytest_configure(config: pytest.Config) -> None:
    if has_all_modules(_QA_REQUIRED_MODULES):
        return
    capman = config.pluginmanager.get_plugin("capturemanager")
    if capman is not None:
        capman.suspend_global_capture(in_=True)
    ensure_qa_venv(_QA_REQUIRED_MODULES, argv=["-m", "pytest", *sys.argv[1:]])

GOLDEN_SAMPLE_RATE = 22050


def _write_mono_s16_wav(path: Path, samples: np.ndarray, sr: int = GOLDEN_SAMPLE_RATE) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = np.clip(np.round(samples * 32767.0), -32768, 32767).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return path


def _synth_speech_like(
    duration_s: float,
    *,
    peak: float = 0.65,
    sr: int = GOLDEN_SAMPLE_RATE,
    fade_in_s: float = 0.03,
    fade_out_s: float = 0.15,
    lead_silence_s: float = 0.05,
    trail_silence_s: float = 0.08,
    noise_amp: float = 0.001,
    f0_hz: float = 150.0,
    seed: int = 42,
) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n_total = max(1, int(round(duration_s * sr)))
    out = rng.normal(0.0, noise_amp, n_total).astype(np.float64)

    lead_n = min(n_total, int(round(lead_silence_s * sr)))
    trail_n = min(n_total - lead_n, int(round(trail_silence_s * sr)))
    active_n = n_total - lead_n - trail_n
    if active_n <= 0:
        return out

    t = np.arange(active_n, dtype=np.float64) / sr
    # Harmoniczna mowa + obwiednia sylabowa ~4 Hz
    carrier = (
        0.60 * np.sin(2.0 * np.pi * f0_hz * t)
        + 0.25 * np.sin(2.0 * np.pi * (2.0 * f0_hz) * t)
        + 0.15 * np.sin(2.0 * np.pi * (3.0 * f0_hz) * t)
    )
    syllable_env = 0.65 + 0.35 * np.sin(2.0 * np.pi * 4.0 * t)
    sig = carrier * syllable_env
    max_sig = float(np.max(np.abs(sig)))
    if max_sig > 0:
        sig = sig * (peak / max_sig)

    fi_n = min(active_n // 2, int(round(fade_in_s * sr)))
    fo_n = min(active_n // 2, int(round(fade_out_s * sr)))
    if fi_n > 0:
        sig[:fi_n] *= np.linspace(0.0, 1.0, fi_n)
    if fo_n > 0:
        sig[-fo_n:] *= np.linspace(1.0, 0.0, fo_n)

    out[lead_n : lead_n + active_n] += sig
    return out


@pytest.fixture()
def golden_wavs(tmp_path: Path) -> dict[str, Path]:
    """Syntetyzuje w `tmp_path` 7 deterministycznych plików Golden WAVs (§7.2)."""
    wav_dir = tmp_path / "golden_wavs"
    sr = GOLDEN_SAMPLE_RATE

    # 1. clean_speech.wav — czysty sygnał mowy z łagodnym fade-out (peak ~0.65, 1.8 s)
    clean = _synth_speech_like(1.8, peak=0.65, fade_out_s=0.18, trail_silence_s=0.10, seed=1)

    # 2. clipped_raw.wav — sygnał z przesterem max(|y|) == 1.0
    clipped = _synth_speech_like(1.5, peak=1.0, fade_out_s=0.12, trail_silence_s=0.05, seed=2)
    clipped[len(clipped) // 2] = 1.0

    # 3. silence_only.wav — sam szum tła -60 dBFS
    rng3 = np.random.default_rng(3)
    silence = rng3.normal(0.0, 0.001, int(round(1.2 * sr))).astype(np.float64)

    # 4. tail_clipped.wav — wysoka energia aż do ostatniej próbki bez wygaszenia
    tail_clipped = _synth_speech_like(
        1.4,
        peak=0.65,
        fade_out_s=0.0,
        trail_silence_s=0.0,
        lead_silence_s=0.08,
        seed=4,
    )
    # Wzmocnij ostatnie 60 ms, aby zasymulować ucięcie w środku sylaby
    tail_n = int(round(0.06 * sr))
    t_tail = np.arange(tail_n, dtype=np.float64) / sr
    tail_clipped[-tail_n:] = 0.55 * np.sin(2.0 * np.pi * 180.0 * t_tail)

    # 5. whisper_quiet.wav — cichy sygnał -32 dBFS z SNR > +12 dB
    whisper_peak = 10.0 ** (-29.0 / 20.0)  # RMS ~ -32 dBFS
    whisper_quiet = _synth_speech_like(
        1.5,
        peak=whisper_peak,
        noise_amp=0.0005,  # ~ -66 dBFS -> SNR > 30 dB
        fade_out_s=0.15,
        trail_silence_s=0.15,
        lead_silence_s=0.15,
        seed=5,
    )

    # 6. short_bark.wav — 0.35 s wyraźnego sygnału (z łagodnym fade-out)
    short_bark = _synth_speech_like(
        0.35,
        peak=0.65,
        fade_in_s=0.02,
        fade_out_s=0.08,
        lead_silence_s=0.03,
        trail_silence_s=0.04,
        seed=6,
    )

    # 7. overlong_must_sync.wav — 2.6 s wobec EN 1.8 s (ratio = 1.44 > 1.30)
    overlong = _synth_speech_like(2.6, peak=0.60, fade_out_s=0.15, trail_silence_s=0.08, seed=7)

    # Referencyjne EN 1.8 s
    en_ref = _synth_speech_like(1.8, peak=0.60, fade_out_s=0.15, trail_silence_s=0.08, seed=8)

    files = {
        "clean_speech": _write_mono_s16_wav(wav_dir / "clean_speech.wav", clean, sr),
        "clipped_raw": _write_mono_s16_wav(wav_dir / "clipped_raw.wav", clipped, sr),
        "silence_only": _write_mono_s16_wav(wav_dir / "silence_only.wav", silence, sr),
        "tail_clipped": _write_mono_s16_wav(wav_dir / "tail_clipped.wav", tail_clipped, sr),
        "whisper_quiet": _write_mono_s16_wav(wav_dir / "whisper_quiet.wav", whisper_quiet, sr),
        "short_bark": _write_mono_s16_wav(wav_dir / "short_bark.wav", short_bark, sr),
        "overlong_must_sync": _write_mono_s16_wav(wav_dir / "overlong_must_sync.wav", overlong, sr),
        "en_ref_1_8s": _write_mono_s16_wav(wav_dir / "en_ref_1_8s.wav", en_ref, sr),
    }
    return files
