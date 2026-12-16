#!/usr/bin/env python3
"""Dekodowanie WAV oraz ekstrakcja cech akustycznych DSP dla silnika QA."""

from __future__ import annotations

import math
import wave
from pathlib import Path

import numpy as np

from scripts.dub_pipeline.runtime import run_media_subprocess

SAMPLE_RATE_16K = 16000


def resample_to_16k(
    audio: np.ndarray, sr: int, target_sr: int = SAMPLE_RATE_16K
) -> np.ndarray:
    """Resampluje sygnał mono do target_sr (domyślnie 16 kHz) filtrem polifazowym sinc+Kaiser."""
    if sr <= 0:
        raise ValueError(f"Invalid sample rate: {sr} (expected > 0)")
    if target_sr <= 0:
        raise ValueError(f"Invalid target sample rate: {target_sr} (expected > 0)")
    if len(audio) == 0 or sr == target_sr:
        return audio.astype(np.float32, copy=False)

    g = math.gcd(sr, target_sr)
    up = target_sr // g
    down = sr // g
    cutoff = min(1.0, float(up) / float(down))
    half_width = 16
    beta = 6.0
    i0_beta = float(np.i0(beta))

    n_in = len(audio)
    n_out = max(1, int(round(n_in * float(up) / float(down))))

    padded = np.pad(audio.astype(np.float64, copy=False), (half_width, half_width))
    offsets = np.arange(-half_width, half_width + 1, dtype=np.float64)
    tap_offsets = np.arange(0, 2 * half_width + 1, dtype=np.int64)

    out = np.empty(n_out, dtype=np.float32)
    chunk_size = 65536
    step = float(down) / float(up)
    for start in range(0, n_out, chunk_size):
        end = min(n_out, start + chunk_size)
        pos = np.arange(start, end, dtype=np.float64) * step
        center = np.minimum(np.floor(pos).astype(np.int64), n_in - 1)
        frac = pos - center
        dt = offsets[None, :] - frac[:, None]
        arg = dt * cutoff
        win_arg = dt / float(half_width)
        inside = np.abs(win_arg) <= 1.0
        win = np.where(
            inside,
            np.i0(beta * np.sqrt(np.maximum(0.0, 1.0 - win_arg * win_arg))) / i0_beta,
            0.0,
        )
        weights = cutoff * np.sinc(arg) * win
        weight_sum = weights.sum(axis=1, keepdims=True)
        weights /= np.where(weight_sum > 0.0, weight_sum, 1.0)
        idx = center[:, None] + tap_offsets[None, :]
        out[start:end] = np.einsum("ij,ij->i", padded[idx], weights).astype(np.float32)
    return out


def decode_wav_audio(wav_path: Path) -> tuple[np.ndarray, int, np.ndarray, float]:
    """Dekoduje WAV (PCM lub ADPCM przez ffmpeg fallback) do `(native_mono_f64, native_sr, audio_16k_f32, duration_s)`."""
    if not wav_path.is_file():
        raise FileNotFoundError(f"Brak pliku WAV: {wav_path}")

    try:
        with wave.open(str(wav_path), "rb") as wf:
            sr = wf.getframerate()
            channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            nframes = wf.getnframes()
            raw = wf.readframes(nframes)

        if sr <= 0:
            raise ValueError(f"Invalid sample rate {sr} in {wav_path}")

        if sampwidth == 2:
            audio = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
        elif sampwidth == 4:
            audio = np.frombuffer(raw, dtype="<i4").astype(np.float64) / 2147483648.0
        elif sampwidth == 1:
            audio = (np.frombuffer(raw, dtype=np.uint8).astype(np.float64) - 128.0) / 128.0
        elif sampwidth == 3:
            raw_u8 = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
            padded = np.zeros((len(raw_u8), 4), dtype=np.uint8)
            padded[:, 1:4] = raw_u8
            vals = padded.view("<i4").reshape(-1) >> 8
            audio = vals.astype(np.float64) / 8388608.0
        else:
            raise ValueError(f"Nieobsługiwana szerokość próbki {sampwidth} B w {wav_path}")

        if channels > 1:
            audio = audio.reshape(-1, channels).mean(axis=1)
    except wave.Error:
        sr = 22050
        res = run_media_subprocess(
            [
                "ffmpeg",
                "-v",
                "error",
                "-i",
                str(wav_path),
                "-f",
                "s16le",
                "-acodec",
                "pcm_s16le",
                "-ac",
                "1",
                "-ar",
                str(sr),
                "pipe:1",
            ],
            text=False,
        )
        audio = np.frombuffer(res.stdout, dtype="<i2").astype(np.float64) / 32768.0

    duration_s = len(audio) / float(sr)
    audio_16k = resample_to_16k(audio, sr, SAMPLE_RATE_16K)
    return audio, sr, audio_16k, duration_s


def decode_wav_16k(wav_path: Path) -> tuple[np.ndarray, float]:
    """Dekoduje WAV do mono 16 kHz float32 oraz zwraca `(audio_16k_f32, duration_s)`."""
    _native_audio, _sr, audio_16k, duration_s = decode_wav_audio(wav_path)
    return audio_16k, duration_s


def highpass_filter(
    samples: np.ndarray, cutoff_hz: float = 85.0, sample_rate: int = SAMPLE_RATE_16K
) -> np.ndarray:
    """Wektorowy filtr górnoprzepustowy I rzędu (80–100 Hz) w dziedzinie częstotliwości."""
    if len(samples) < 2 or cutoff_hz <= 0:
        return samples.astype(np.float32, copy=True)
    n = len(samples)
    freqs = np.fft.rfftfreq(n, d=1.0 / float(sample_rate))
    resp = freqs / np.sqrt(freqs**2 + cutoff_hz**2)
    filtered = np.fft.irfft(np.fft.rfft(samples.astype(np.float64, copy=False)) * resp, n=n)
    return filtered.astype(np.float32)


def _frame_rms_db(
    audio_16k: np.ndarray,
    frame_len: int = 320,
    hop_len: int = 160,
) -> tuple[np.ndarray, np.ndarray]:
    """Zwraca `(frame_rms_linear, frame_rms_db)` dla okien 20 ms co 10 ms."""
    if len(audio_16k) == 0:
        return np.array([], dtype=np.float64), np.array([], dtype=np.float64)
    if len(audio_16k) < frame_len:
        rms = float(np.sqrt(np.mean(audio_16k.astype(np.float64) ** 2)))
        db = 20.0 * math.log10(max(rms, 1e-12))
        return np.array([rms], dtype=np.float64), np.array([db], dtype=np.float64)

    n_frames = 1 + (len(audio_16k) - frame_len) // hop_len
    rms_arr = np.empty(n_frames, dtype=np.float64)
    for i in range(n_frames):
        start = i * hop_len
        chunk = audio_16k[start : start + frame_len].astype(np.float64)
        rms_arr[i] = math.sqrt(float(np.mean(chunk * chunk)))
    db_arr = 20.0 * np.log10(np.maximum(rms_arr, 1e-12))
    return rms_arr, db_arr


def extract_acoustic_features(
    audio_16k: np.ndarray,
    vad_segments: list[tuple[float, float]] | None = None,
    sample_rate: int = SAMPLE_RATE_16K,
) -> dict[str, float]:
    """Liczy cechy rejestru na klatkach aktywnych VAD po filtrze HP 85 Hz."""
    if len(audio_16k) == 0:
        return {
            "rms_dbfs": -80.0,
            "f0_median": 0.0,
            "voiced_ratio": 0.0,
            "spectral_flatness": 1.0,
            "spectral_centroid": 0.0,
        }

    hp = highpass_filter(audio_16k, cutoff_hz=85.0, sample_rate=sample_rate)

    if vad_segments:
        chunks = [
            hp[max(0, int(round(s * sample_rate))) : min(len(hp), int(round(e * sample_rate)))]
            for s, e in vad_segments
        ]
        chunks = [c for c in chunks if len(c) > 0]
        active = np.concatenate(chunks) if chunks else hp
    else:
        active = hp

    rms_lin = float(np.sqrt(np.mean(active.astype(np.float64) ** 2)))
    rms_dbfs = 20.0 * math.log10(max(rms_lin, 1e-12))

    frame_len = int(0.025 * sample_rate)  # 400 próbek (25 ms)
    hop_len = int(0.010 * sample_rate)    # 160 próbek (10 ms)
    if len(active) < frame_len:
        active = np.pad(active, (0, frame_len - len(active)))

    min_lag = max(1, int(sample_rate / 450.0))
    max_lag = min(frame_len - 1, int(sample_rate / 70.0))
    window = np.hanning(frame_len)
    freqs = np.fft.rfftfreq(frame_len, 1.0 / sample_rate)

    f0_values: list[float] = []
    flatness_values: list[float] = []
    centroid_values: list[float] = []
    n_frames = 1 + (len(active) - frame_len) // hop_len

    for i in range(n_frames):
        frame = active[i * hop_len : i * hop_len + frame_len].astype(np.float64)
        frame_rms = math.sqrt(float(np.mean(frame * frame)))
        if frame_rms < 1e-4:
            continue

        # Widmo (flatness + centroid)
        mag2 = np.abs(np.fft.rfft(frame * window)) ** 2 + 1e-18
        arith_mean = float(np.mean(mag2))
        geom_mean = float(np.exp(np.mean(np.log(mag2))))
        flatness_values.append(geom_mean / max(arith_mean, 1e-18))
        mag = np.sqrt(mag2)
        centroid_values.append(float(np.sum(freqs * mag) / max(np.sum(mag), 1e-18)))

        # Autokorelacja F0
        centered = frame - np.mean(frame)
        energy0 = float(np.dot(centered, centered))
        if energy0 <= 1e-12 or max_lag <= min_lag:
            continue
        acf = np.correlate(centered, centered, mode="full")[len(centered) - 1 :]
        search = acf[min_lag : max_lag + 1] / energy0
        best_idx = int(np.argmax(search))
        if float(search[best_idx]) >= 0.35:
            lag = min_lag + best_idx
            f0_values.append(float(sample_rate) / float(lag))

    total_evaluated = max(1, len(flatness_values))
    voiced_ratio = len(f0_values) / float(total_evaluated)
    f0_median = float(np.median(f0_values)) if f0_values else 0.0
    spectral_flatness = float(np.mean(flatness_values)) if flatness_values else 1.0
    spectral_centroid = float(np.mean(centroid_values)) if centroid_values else 0.0

    return {
        "rms_dbfs": round(rms_dbfs, 3),
        "f0_median": round(f0_median, 2),
        "voiced_ratio": round(voiced_ratio, 4),
        "spectral_flatness": round(spectral_flatness, 5),
        "spectral_centroid": round(spectral_centroid, 2),
    }
