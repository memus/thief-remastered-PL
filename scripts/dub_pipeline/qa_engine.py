#!/usr/bin/env python3
"""3-warstwowy silnik QA dla surowych kandydatów WAV dubbingu AI.

Warstwa 1 (Hard Fail, surowy WAV przed post-processingiem):
  - clipping: max(|y|) >= 0.99
  - pusta mowa: silero-vad (próg 0.27 z histerezą) + fallback energetyczny RMS > noise_floor + 10 dB
  - ucięta końcówka: aktywna mowa w ostatnich 50 ms bez spadku RMS

Warstwa 2 (Język, czas i rejestr):
  - lokalny faster-whisper (language="pl") + normalizacja z lexicon.py
  - ochrona krótkich kwestii (<= 2 słowa lub < 1.0 s)
  - opcjonalne 2. przejście z initial_prompt do potwierdzenia błędu lokalnego
  - prognozowany atempo dla must-sync (z ogonem sound_profile, próg <= 1.30)
  - klasyfikacja rejestru (whisper | normal | shout) per-voice

Warstwa 3 (Soft Warning / Ranking — SER):
  - Arousal z audeering/wav2vec2-large-robust-12-ft-emotion-msp-dim (ONNX, per-voice z-score)

Oraz deterministyczny ranking leksykograficzny kandydatów.
"""

from __future__ import annotations

import argparse
import ctypes
import difflib
import json
import math
import os
import sys
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Mapping, Protocol

import numpy as np

from scripts import apply_atempo, game_paths
from scripts.dub_pipeline.config import PipelineConfig, build_arg_parser
from scripts.dub_pipeline.lexicon import (
    LexiconEntry,
    classify_issue,
    compute_metrics,
    load_lexicon,
    normalize_text,
)

SAMPLE_RATE_16K = 16000
CLIPPING_THRESHOLD = 0.99
VAD_THRESHOLD = 0.27
VAD_NEG_THRESHOLD = 0.15
ENERGY_SNR_DB = 10.0
ENERGY_MIN_SPEECH_DB = -55.0
MIN_ENERGY_SPEECH_S = 0.04
TAIL_WINDOW_S = 0.050
TAIL_END_WINDOW_S = 0.025
ATEMPO_MAX_AUTO = 1.30
FREE_DURATION_MIN_RATIO = 0.50
FREE_DURATION_MAX_RATIO = 2.00
DEFAULT_AROUSAL_P95_MIN = 1.2
DEFAULT_AROUSAL_P95_MAX = 2.5
DEFAULT_AROUSAL_P95 = 2.0

SEVERITY_ORDER = {"ok": 0, "minor": 1, "high": 2}

DEFAULT_REGISTER_STATS: dict[str, dict[str, float]] = {
    "rms_dbfs": {"median": -22.0, "mad": 4.0},
    "f0_median": {"median": 145.0, "mad": 25.0},
    "voiced_ratio": {"median": 0.65, "mad": 0.12},
    "spectral_flatness": {"median": 0.08, "mad": 0.04},
    "spectral_centroid": {"median": 1200.0, "mad": 300.0},
}

DEFAULT_AROUSAL_STATS: dict[str, float] = {
    "en_mean": 0.50,
    "en_std": 0.15,
    "pl_mean": 0.50,
    "pl_std": 0.15,
    "p95_z_delta": DEFAULT_AROUSAL_P95,
}


# ---------------------------------------------------------------------------
# Backends (Protocols + production lazy loaders)
# ---------------------------------------------------------------------------


class VADBackend(Protocol):
    """Protokół detektora aktywności mowy (zwraca segmenty w sekundach)."""

    def detect_speech_segments(
        self, audio_16k: np.ndarray, sample_rate: int = SAMPLE_RATE_16K
    ) -> list[tuple[float, float]]:
        ...


class WhisperBackend(Protocol):
    """Protokół lokalnego STT Whisper."""

    def transcribe(
        self,
        audio_16k: np.ndarray,
        *,
        language: str = "pl",
        initial_prompt: str | None = None,
    ) -> str:
        ...


class SERBackend(Protocol):
    """Protokół modelu SER zwracającego wartość Arousal."""

    def predict_arousal(
        self, audio_16k: np.ndarray, sample_rate: int = SAMPLE_RATE_16K
    ) -> float:
        ...


class SileroVADBackend:
    """Produkcyjny VAD oparty o silero_vad_v6.onnx (ONNXRuntime z faster_whisper.vad)."""

    def __init__(
        self,
        threshold: float = VAD_THRESHOLD,
        neg_threshold: float = VAD_NEG_THRESHOLD,
        min_speech_duration_ms: int = 40,
        min_silence_duration_ms: int = 100,
        speech_pad_ms: int = 30,
    ) -> None:
        self.threshold = threshold
        self.neg_threshold = neg_threshold
        self.min_speech_duration_ms = min_speech_duration_ms
        self.min_silence_duration_ms = min_silence_duration_ms
        self.speech_pad_ms = speech_pad_ms

    def detect_speech_segments(
        self, audio_16k: np.ndarray, sample_rate: int = SAMPLE_RATE_16K
    ) -> list[tuple[float, float]]:
        if len(audio_16k) == 0:
            return []
        from faster_whisper.vad import VadOptions, get_speech_timestamps

        opts = VadOptions(
            threshold=self.threshold,
            neg_threshold=self.neg_threshold,
            min_speech_duration_ms=self.min_speech_duration_ms,
            min_silence_duration_ms=self.min_silence_duration_ms,
            speech_pad_ms=self.speech_pad_ms,
        )
        raw_segments = get_speech_timestamps(
            audio_16k.astype(np.float32, copy=False),
            vad_options=opts,
            sampling_rate=sample_rate,
        )
        return [
            (float(seg["start"]) / sample_rate, float(seg["end"]) / sample_rate)
            for seg in raw_segments
            if seg["end"] > seg["start"]
        ]


def _preload_nvidia_libs() -> None:
    venv_lib = Path(sys.prefix) / "lib"
    for lib_dir in venv_lib.glob("python*/site-packages/nvidia/*/lib"):
        for so_name in ("libcublas.so.12", "libcublasLt.so.12", "libcudnn.so.9"):
            candidate = lib_dir / so_name
            if candidate.exists():
                try:
                    ctypes.CDLL(str(candidate), mode=ctypes.RTLD_GLOBAL)
                except OSError:
                    pass


class FasterWhisperBackend:
    """Leniwie ładowany lokalny faster-whisper (CUDA z fallbackiem na CPU)."""

    def __init__(
        self,
        model_name: str = "large-v3-turbo",
        device: str = "auto",
        compute_type: str = "auto",
    ) -> None:
        self.model_name = model_name
        self.device = device
        self.compute_type = compute_type
        self._model: Any = None

    def _ensure_model(self) -> Any:
        if self._model is not None:
            return self._model
        _preload_nvidia_libs()
        from faster_whisper import WhisperModel

        device = self.device
        compute_type = self.compute_type
        if device == "auto":
            try:
                import ctranslate2

                device = "cuda" if ctranslate2.get_cuda_device_count() > 0 else "cpu"
            except Exception:
                device = "cpu"
        if compute_type == "auto":
            compute_type = "float16" if device == "cuda" else "int8"
        try:
            self._model = WhisperModel(self.model_name, device=device, compute_type=compute_type)
        except Exception:
            if device != "cpu":
                self._model = WhisperModel(self.model_name, device="cpu", compute_type="int8")
            else:
                raise
        return self._model

    def transcribe(
        self,
        audio_16k: np.ndarray,
        *,
        language: str = "pl",
        initial_prompt: str | None = None,
    ) -> str:
        if len(audio_16k) == 0:
            return ""
        model = self._ensure_model()
        kwargs: dict[str, Any] = {
            "language": language,
            "beam_size": 5,
            "vad_filter": False,
            "condition_on_previous_text": False,
        }
        if initial_prompt:
            kwargs["initial_prompt"] = initial_prompt
        segments, _ = model.transcribe(audio_16k.astype(np.float32, copy=False), **kwargs)
        return " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()


class AudonnxSERBackend:
    """Leniwie ładowany model audEERING Arousal (ONNX via audonnx)."""

    DEFAULT_CACHE_DIR = Path.home() / ".cache" / "audonnx" / "w2v2-L-robust-12"
    ZENODO_URL = "https://zenodo.org/record/6221127/files/w2v2-L-robust-12.6bc4a7fd-1.1.0.zip"

    def __init__(self, model_dir: Path | None = None) -> None:
        env_dir = game_paths.read_env_var("THIEF_SER_MODEL_DIR")
        if model_dir is not None:
            self.model_dir = Path(model_dir)
        elif env_dir:
            self.model_dir = Path(env_dir).expanduser()
        else:
            self.model_dir = self.DEFAULT_CACHE_DIR
        self._model: Any = None

    def _ensure_model(self) -> Any:
        if self._model is not None:
            return self._model
        import audonnx
        import onnxruntime as ort

        if not (self.model_dir / "model.yaml").is_file():
            import audeer

            self.model_dir.mkdir(parents=True, exist_ok=True)
            zip_path = audeer.download_url(self.ZENODO_URL, str(self.model_dir), verbose=False)
            audeer.extract_archive(zip_path, str(self.model_dir), verbose=False)

        model = audonnx.load(str(self.model_dir))
        available = ort.get_available_providers()
        if "CUDAExecutionProvider" in available:
            _preload_nvidia_libs()
            try:
                model.sess.set_providers(["CUDAExecutionProvider", "CPUExecutionProvider"])
            except Exception:
                pass
        self._model = model
        return self._model

    def predict_arousal(
        self, audio_16k: np.ndarray, sample_rate: int = SAMPLE_RATE_16K
    ) -> float:
        if len(audio_16k) == 0:
            return 0.0
        model = self._ensure_model()
        # Model wymaga min. kilkuset próbek
        sig = audio_16k.astype(np.float32, copy=False)
        if len(sig) < 4000:
            sig = np.pad(sig, (0, 4000 - len(sig)))
        out = model(sig, sample_rate)
        logits = out["logits"]
        # Kolumny audEERING msp-dim: arousal (0), dominance (1), valence (2)
        return float(np.asarray(logits).reshape(-1)[0])


# ---------------------------------------------------------------------------
# Audio decoding & acoustic features
# ---------------------------------------------------------------------------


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
        import subprocess

        sr = 22050
        res = subprocess.run(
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
            capture_output=True,
            check=True,
        )
        audio = np.frombuffer(res.stdout, dtype="<i2").astype(np.float64) / 32768.0

    duration_s = len(audio) / float(sr) if sr > 0 else 0.0
    if sr == SAMPLE_RATE_16K or len(audio) == 0:
        audio_16k = audio.astype(np.float32)
    else:
        target_len = max(1, int(round(len(audio) * SAMPLE_RATE_16K / float(sr))))
        x_old = np.arange(len(audio), dtype=np.float64)
        x_new = np.linspace(0.0, len(audio) - 1.0, target_len, dtype=np.float64)
        audio_16k = np.interp(x_new, x_old, audio).astype(np.float32)

    return audio, sr, audio_16k, duration_s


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


# ---------------------------------------------------------------------------
# Results & Layer 1/2/3 evaluation
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Layer1Result:
    hard_fail: bool
    flags: list[str]
    peak_abs: float
    vad_speech_s: float
    energy_speech_s: float
    tail_clipped: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "hard_fail": self.hard_fail,
            "flags": list(self.flags),
            "peak_abs": round(self.peak_abs, 4),
            "vad_speech_s": round(self.vad_speech_s, 3),
            "tail_clipped": self.tail_clipped,
        }


@dataclass(frozen=True)
class Layer2Result:
    short_utterance_guard: bool
    whisper_severity: str
    whisper_cer: float
    whisper_wer: float
    whisper_hyp: str
    whisper_prompt_hyp: str | None
    whisper_prompt_confirmed: bool | None
    suspect_words: list[str]
    duration_raw_s: float
    duration_en_s: float | None
    sync_mode: str
    predicted_atempo: float
    atempo_exceeds_limit: bool
    register_en: str | None
    register_pl: str
    register_mismatch: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "short_utterance_guard": self.short_utterance_guard,
            "whisper_severity": self.whisper_severity,
            "whisper_cer": round(self.whisper_cer, 4),
            "whisper_wer": round(self.whisper_wer, 4),
            "whisper_hyp": self.whisper_hyp,
            "whisper_prompt_hyp": self.whisper_prompt_hyp,
            "whisper_prompt_confirmed": self.whisper_prompt_confirmed,
            "suspect_words": list(self.suspect_words),
            "duration_raw_s": round(self.duration_raw_s, 3),
            "duration_en_s": round(self.duration_en_s, 3) if self.duration_en_s is not None else None,
            "sync_mode": self.sync_mode,
            "predicted_atempo": round(self.predicted_atempo, 4),
            "atempo_exceeds_limit": self.atempo_exceeds_limit,
            "register_en": self.register_en,
            "register_pl": self.register_pl,
            "register_mismatch": self.register_mismatch,
        }


@dataclass(frozen=True)
class Layer3Result:
    arousal_en: float | None
    arousal_pl: float
    arousal_z_delta: float | None
    soft_warning: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "arousal_en": round(self.arousal_en, 4) if self.arousal_en is not None else None,
            "arousal_pl": round(self.arousal_pl, 4),
            "arousal_z_delta": round(self.arousal_z_delta, 4) if self.arousal_z_delta is not None else None,
            "soft_warning": self.soft_warning,
        }


@dataclass(frozen=True)
class QAEvaluationResult:
    candidate_id: str
    passed: bool
    recommended_action: str
    warnings: list[str]
    layer1: Layer1Result
    layer2: Layer2Result
    layer3: Layer3Result
    duration_ratio: float | None = None

    def to_dict(self, ranking: list[str] | None = None) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "candidate_id": self.candidate_id,
            "passed": self.passed,
            "recommended_action": self.recommended_action,
            "warnings": list(self.warnings),
            "layer1": self.layer1.to_dict(),
            "layer2": self.layer2.to_dict(),
            "layer3": self.layer3.to_dict(),
        }
        if ranking is not None:
            payload["ranking"] = list(ranking)
        return payload

    def to_candidate_qa_dict(self) -> dict[str, Any]:
        """Format kompatybilny ze schematem `candidates[].qa` w `pipeline_state.json`."""
        return {
            "layer1_hard_fail": self.layer1.hard_fail,
            "layer1_flags": list(self.layer1.flags),
            "whisper_severity": self.layer2.whisper_severity,
            "whisper_cer": round(self.layer2.whisper_cer, 4),
            "whisper_wer": round(self.layer2.whisper_wer, 4),
            "whisper_hyp": self.layer2.whisper_hyp,
            "whisper_prompt_confirmed": self.layer2.whisper_prompt_confirmed,
            "duration_raw_s": round(self.layer2.duration_raw_s, 3),
            "duration_en_s": (
                round(self.layer2.duration_en_s, 3)
                if self.layer2.duration_en_s is not None
                else None
            ),
            "predicted_atempo": round(self.layer2.predicted_atempo, 4),
            "sync_mode": self.layer2.sync_mode,
            "register_en": self.layer2.register_en,
            "register_pl": self.layer2.register_pl,
            "arousal_z_delta": (
                round(self.layer3.arousal_z_delta, 4)
                if self.layer3.arousal_z_delta is not None
                else None
            ),
            "warnings": list(self.warnings),
            "passed": self.passed,
        }


def evaluate_layer1(
    native_audio: np.ndarray,
    audio_16k: np.ndarray,
    duration_s: float,
    vad_backend: VADBackend,
) -> tuple[Layer1Result, list[tuple[float, float]]]:
    """Warstwa 1 (Hard Fail): clipping, pusta mowa (VAD + fallback), ucięta końcówka."""
    flags: list[str] = []
    if len(native_audio) == 0:
        return (
            Layer1Result(
                hard_fail=True,
                flags=["empty_speech"],
                peak_abs=0.0,
                vad_speech_s=0.0,
                energy_speech_s=0.0,
                tail_clipped=False,
            ),
            [],
        )

    peak_abs = float(np.max(np.abs(native_audio)))
    if peak_abs >= CLIPPING_THRESHOLD:
        flags.append("clipping")

    vad_segments = vad_backend.detect_speech_segments(audio_16k, SAMPLE_RATE_16K)
    vad_speech_s = sum(max(0.0, e - s) for s, e in vad_segments)

    rms_arr, db_arr = _frame_rms_db(audio_16k, frame_len=320, hop_len=160)
    noise_floor_db = float(np.percentile(db_arr, 10)) if len(db_arr) > 0 else -80.0
    energy_mask = (db_arr > noise_floor_db + ENERGY_SNR_DB) & (db_arr > ENERGY_MIN_SPEECH_DB)
    energy_speech_s = float(np.sum(energy_mask)) * 0.010

    speech_present = (vad_speech_s > 0.0) or (energy_speech_s >= MIN_ENERGY_SPEECH_S)
    if not speech_present:
        flags.append("empty_speech")

    tail_clipped = False
    if speech_present and duration_s >= 0.060:
        tail_50_n = min(len(audio_16k), int(round(TAIL_WINDOW_S * SAMPLE_RATE_16K)))
        tail_25_n = min(len(audio_16k), int(round(TAIL_END_WINDOW_S * SAMPLE_RATE_16K)))
        rms_tail_50 = float(np.sqrt(np.mean(audio_16k[-tail_50_n:].astype(np.float64) ** 2)))
        rms_tail_25 = float(np.sqrt(np.mean(audio_16k[-tail_25_n:].astype(np.float64) ** 2)))
        tail_50_db = 20.0 * math.log10(max(rms_tail_50, 1e-12))

        vad_in_tail = any(end >= duration_s - TAIL_WINDOW_S for _, end in vad_segments)
        energy_in_tail = tail_50_db > max(noise_floor_db + ENERGY_SNR_DB, ENERGY_MIN_SPEECH_DB)

        if vad_in_tail or energy_in_tail:
            if np.any(energy_mask):
                active_rms = float(np.mean(rms_arr[energy_mask]))
            else:
                active_rms = float(np.percentile(rms_arr, 85)) if len(rms_arr) > 0 else rms_tail_50
            if active_rms > 1e-6 and rms_tail_50 >= 0.35 * active_rms and rms_tail_25 >= 0.25 * active_rms:
                tail_clipped = True
                flags.append("tail_clipped")

    return (
        Layer1Result(
            hard_fail=bool(flags),
            flags=flags,
            peak_abs=peak_abs,
            vad_speech_s=vad_speech_s,
            energy_speech_s=energy_speech_s,
            tail_clipped=tail_clipped,
        ),
        vad_segments,
    )


def _find_suspect_words(ref_norm: str, hyp_norm: str) -> list[str]:
    ref_words = ref_norm.split()
    hyp_words = hyp_norm.split()
    if not ref_words:
        return []
    matcher = difflib.SequenceMatcher(None, ref_words, hyp_words)
    suspect: list[str] = []
    for tag, i1, i2, _j1, _j2 in matcher.get_opcodes():
        if tag in {"replace", "delete"}:
            for word in ref_words[i1:i2]:
                if word not in suspect:
                    suspect.append(word)
    return suspect


def load_qa_baselines(path: Path | None) -> dict[str, Any]:
    if path is None or not path.is_file():
        return {"voices": {}, "GLOBAL_DEFAULT": {}}
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return {"voices": {}, "GLOBAL_DEFAULT": {}}
    return data


def _resolve_voice_baseline(baselines: Mapping[str, Any], voice: str) -> dict[str, Any]:
    voices = baselines.get("voices", {})
    if isinstance(voices, Mapping):
        voice_lower = voice.strip().lower()
        for k, v in voices.items():
            if str(k).strip().lower() == voice_lower and isinstance(v, Mapping):
                if int(v.get("sample_count", 0)) >= 15:
                    return dict(v)
    global_def = baselines.get("GLOBAL_DEFAULT")
    if isinstance(global_def, Mapping) and global_def:
        return dict(global_def)
    return {
        "register": DEFAULT_REGISTER_STATS,
        "arousal": DEFAULT_AROUSAL_STATS,
    }


def classify_register(features: Mapping[str, float], baseline: Mapping[str, Any]) -> str:
    """Klasyfikuje rejestr (`whisper | normal | shout`) względem baseline'u głosu."""
    reg_stats = baseline.get("register", DEFAULT_REGISTER_STATS)

    def _z(feat_name: str, min_scale: float) -> float:
        stat = reg_stats.get(feat_name, DEFAULT_REGISTER_STATS[feat_name])
        med = float(stat.get("median", DEFAULT_REGISTER_STATS[feat_name]["median"]))
        mad = float(stat.get("mad", DEFAULT_REGISTER_STATS[feat_name]["mad"]))
        scale = max(mad * 1.4826, min_scale)
        return (float(features.get(feat_name, med)) - med) / scale

    z_rms = _z("rms_dbfs", 2.0)
    z_voiced = _z("voiced_ratio", 0.10)
    z_flat = _z("spectral_flatness", 0.03)
    z_f0 = _z("f0_median", 15.0)

    if z_rms < -1.2 and (z_voiced < -1.0 or z_flat > 1.2):
        return "whisper"
    if z_rms > 1.2 and (z_f0 > 0.8 or z_rms > 2.0):
        return "shout"
    return "normal"


def estimate_sound_profile_tail_s(
    voice_profiles_path: Path,
    voice: str,
) -> float:
    """Szacuje ogon pogłosu (s) dodawany przez `sound_profile` dla danego głosu."""
    if not voice_profiles_path.is_file():
        return 0.0
    data = json.loads(voice_profiles_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return 0.0
    voice_lower = voice.strip().lower()
    for key, val in data.items():
        if str(key).strip().lower() == voice_lower and isinstance(val, dict):
            profile = val.get("sound_profile")
            if not isinstance(profile, dict):
                return 0.0
            reverb = profile.get("fx_chain", {}).get("reverb", {})
            if isinstance(reverb, dict):
                if "tail_s" in reverb:
                    return max(0.0, float(reverb["tail_s"]))
                if "ir_length_s" in reverb:
                    return max(0.0, float(reverb["ir_length_s"]) * 0.5)
    return 0.0


def compute_arousal_z_delta(
    arousal_en: float,
    arousal_pl: float,
    ar_stats: Mapping[str, Any],
) -> float:
    """Oblicza |z_pl - z_en| względem statystyk Arousal głosu."""
    en_mean = float(ar_stats.get("en_mean", 0.5))
    en_std = max(float(ar_stats.get("en_std", 0.15)), 1e-4)
    pl_mean = float(ar_stats.get("pl_mean", 0.5))
    pl_std = max(float(ar_stats.get("pl_std", 0.15)), 1e-4)
    z_en = (float(arousal_en) - en_mean) / en_std
    z_pl = (float(arousal_pl) - pl_mean) / pl_std
    return abs(z_pl - z_en)


def _load_must_sync_safe(sync_policy_path: Path) -> set[tuple[str, str]]:
    if not sync_policy_path.is_file():
        return set()
    return apply_atempo.load_must_sync_set(sync_policy_path)


def evaluate_candidate(
    *,
    candidate_id: str,
    wav_path: Path,
    expected_text: str,
    voice: str,
    stem: str,
    config: PipelineConfig | None = None,
    en_wav_path: Path | None = None,
    duration_en_s: float | None = None,
    confirm_words_with_prompt: list[str] | None = None,
    lexicon_entries: Iterable[LexiconEntry] | None = None,
    include_entry_ids: set[str] | None = None,
    vad_backend: VADBackend | None = None,
    whisper_backend: WhisperBackend | None = None,
    ser_backend: SERBackend | None = None,
) -> QAEvaluationResult:
    """Przeprowadza pełną 3-warstwową ewaluację QA pojedynczego kandydata WAV."""
    cfg = config if config is not None else PipelineConfig.from_env()
    vad = vad_backend if vad_backend is not None else SileroVADBackend()
    whisper = whisper_backend if whisper_backend is not None else FasterWhisperBackend()
    ser = ser_backend if ser_backend is not None else AudonnxSERBackend()

    native_audio, _native_sr, audio_16k, duration_raw_s = decode_wav_audio(wav_path)
    layer1, vad_segments_pl = evaluate_layer1(native_audio, audio_16k, duration_raw_s, vad)

    entries = (
        list(lexicon_entries)
        if lexicon_entries is not None
        else load_lexicon(cfg.tts_lexicon_path)
    )
    ref_norm = normalize_text(
        expected_text,
        strip_tts_tags=True,
        entries=entries,
        voice=voice,
        include_entry_ids=include_entry_ids,
    )
    ref_words_count = len(ref_norm.split()) if ref_norm else 0
    short_utterance_guard = (ref_words_count <= 2) or (duration_raw_s < 1.0)

    # Whisper pass 1 (pomijamy przy empty_speech żeby oszczędzić czas)
    if "empty_speech" in layer1.flags:
        whisper_hyp = ""
    else:
        whisper_hyp = whisper.transcribe(audio_16k, language="pl")

    hyp_norm = normalize_text(
        whisper_hyp,
        strip_tts_tags=False,
        entries=entries,
        voice=voice,
        include_entry_ids=include_entry_ids,
    )
    metrics = compute_metrics(ref_norm, hyp_norm)
    severity, _wflags = classify_issue(metrics, ref_norm, hyp_norm)
    suspect_words = _find_suspect_words(ref_norm, hyp_norm)

    whisper_prompt_hyp: str | None = None
    whisper_prompt_confirmed: bool | None = None
    effective_severity = severity
    effective_metrics = metrics

    if confirm_words_with_prompt and "empty_speech" not in layer1.flags:
        prompt_text = " ".join(str(w).strip() for w in confirm_words_with_prompt if str(w).strip())
        if prompt_text:
            whisper_prompt_hyp = whisper.transcribe(
                audio_16k,
                language="pl",
                initial_prompt=prompt_text,
            )
            prompt_hyp_norm = normalize_text(
                whisper_prompt_hyp,
                strip_tts_tags=False,
                entries=entries,
                voice=voice,
                include_entry_ids=include_entry_ids,
            )
            prompt_metrics = compute_metrics(ref_norm, prompt_hyp_norm)
            prompt_severity, _ = classify_issue(prompt_metrics, ref_norm, prompt_hyp_norm)
            prompt_suspect = _find_suspect_words(ref_norm, prompt_hyp_norm)
            whisper_prompt_confirmed = (
                (severity != "ok") and (prompt_severity != "ok") and bool(prompt_suspect)
            )
            if not whisper_prompt_confirmed:
                effective_severity = "ok"
                effective_metrics = prompt_metrics
                suspect_words = []
            else:
                suspect_words = prompt_suspect

    # Czas / must-sync / sound_profile tail
    must_sync_set = _load_must_sync_safe(cfg.sync_policy_path)
    is_must_sync = (voice.strip().lower(), stem.strip().upper()) in must_sync_set
    sync_mode = "must_sync" if is_must_sync else "free_duration"

    en_audio_16k: np.ndarray | None = None
    if en_wav_path is not None and en_wav_path.is_file():
        _en_nat, _en_sr, en_audio_16k, en_dur_file = decode_wav_audio(en_wav_path)
        if duration_en_s is None:
            duration_en_s = en_dur_file

    tail_s = estimate_sound_profile_tail_s(cfg.voice_profiles_path, voice)
    predicted_dur_s = duration_raw_s + tail_s

    duration_ratio: float | None = None
    if duration_en_s is not None and duration_en_s > 0.0:
        duration_ratio = predicted_dur_s / duration_en_s

    if is_must_sync and duration_en_s is not None and duration_en_s > 0.0:
        predicted_atempo = max(1.0, predicted_dur_s / duration_en_s)
        atempo_exceeds_limit = predicted_atempo > ATEMPO_MAX_AUTO
    else:
        predicted_atempo = 1.0
        atempo_exceeds_limit = False

    # Rejestr (Warstwa 2) i Arousal (Warstwa 3)
    baselines = load_qa_baselines(cfg.qa_baselines_path)
    voice_baseline = _resolve_voice_baseline(baselines, voice)

    feats_pl = extract_acoustic_features(audio_16k, vad_segments_pl, SAMPLE_RATE_16K)
    register_pl = classify_register(feats_pl, voice_baseline)

    arousal_pl = ser.predict_arousal(audio_16k, SAMPLE_RATE_16K)
    arousal_en: float | None = None
    register_en: str | None = None
    arousal_z_delta: float | None = None

    if en_audio_16k is not None and len(en_audio_16k) > 0:
        vad_segments_en = vad.detect_speech_segments(en_audio_16k, SAMPLE_RATE_16K)
        feats_en = extract_acoustic_features(en_audio_16k, vad_segments_en, SAMPLE_RATE_16K)
        register_en = classify_register(feats_en, voice_baseline)
        arousal_en = ser.predict_arousal(en_audio_16k, SAMPLE_RATE_16K)

        ar_stats = voice_baseline.get("arousal", DEFAULT_AROUSAL_STATS)
        arousal_z_delta = compute_arousal_z_delta(arousal_en, arousal_pl, ar_stats)

    register_mismatch = (register_en is not None) and (register_pl != register_en)

    ar_stats = voice_baseline.get("arousal", DEFAULT_AROUSAL_STATS)
    p95_thresh = float(ar_stats.get("p95_z_delta", DEFAULT_AROUSAL_P95))
    p95_thresh = min(max(p95_thresh, DEFAULT_AROUSAL_P95_MIN), DEFAULT_AROUSAL_P95_MAX)
    layer3_soft_warning = (arousal_z_delta is not None) and (arousal_z_delta > p95_thresh)

    warnings: list[str] = []
    if short_utterance_guard and effective_severity != "ok":
        warnings.append("short_utterance_whisper_warning")
    if atempo_exceeds_limit:
        warnings.append("atempo_exceeds_limit")
    if not is_must_sync and duration_ratio is not None:
        if duration_ratio < FREE_DURATION_MIN_RATIO or duration_ratio > FREE_DURATION_MAX_RATIO:
            warnings.append("free_duration_ratio_extreme")
    if register_mismatch:
        warnings.append("register_mismatch")
    if layer3_soft_warning:
        warnings.append("arousal_z_delta_high")

    whisper_ok = short_utterance_guard or (effective_severity == "ok")
    passed = (not layer1.hard_fail) and whisper_ok and (not atempo_exceeds_limit)

    if passed:
        recommended_action = "pass"
    elif layer1.hard_fail or atempo_exceeds_limit:
        recommended_action = "retry_a_params"
    elif whisper_prompt_confirmed is True and 1 <= len(suspect_words) <= 2:
        recommended_action = "escalate_b_phonetic"
    elif (
        effective_severity != "ok"
        and 1 <= len(suspect_words) <= 2
        and whisper_prompt_confirmed is None
    ):
        recommended_action = "confirm_local_error"
    else:
        recommended_action = "retry_a_params"

    layer2 = Layer2Result(
        short_utterance_guard=short_utterance_guard,
        whisper_severity=effective_severity,
        whisper_cer=float(effective_metrics["cer"]),
        whisper_wer=float(effective_metrics["wer"]),
        whisper_hyp=whisper_hyp,
        whisper_prompt_hyp=whisper_prompt_hyp,
        whisper_prompt_confirmed=whisper_prompt_confirmed,
        suspect_words=suspect_words,
        duration_raw_s=duration_raw_s,
        duration_en_s=duration_en_s,
        sync_mode=sync_mode,
        predicted_atempo=predicted_atempo,
        atempo_exceeds_limit=atempo_exceeds_limit,
        register_en=register_en,
        register_pl=register_pl,
        register_mismatch=register_mismatch,
    )
    layer3 = Layer3Result(
        arousal_en=arousal_en,
        arousal_pl=arousal_pl,
        arousal_z_delta=arousal_z_delta,
        soft_warning=layer3_soft_warning,
    )

    return QAEvaluationResult(
        candidate_id=candidate_id,
        passed=passed,
        recommended_action=recommended_action,
        warnings=warnings,
        layer1=layer1,
        layer2=layer2,
        layer3=layer3,
        duration_ratio=duration_ratio,
    )


def rank_candidates(results: Iterable[QAEvaluationResult]) -> list[str]:
    """Deterministyczny ranking leksykograficzny kandydatów (§4.4).

    Kolejność priorytetów (mniejsze = lepsze):
    1. brak Hard Fail z Warstwy 1
    2. najniższa whisper_severity (ok < minor < high) i najniższy whisper_cer
    3. zgodność czasu z sync_policy (must_sync: <= 1.30, najbliżej 1.0)
    4. najmniejszy rozjazd rejestru i |Δz_arousal|
    """

    def _sort_key(res: QAEvaluationResult) -> tuple[Any, ...]:
        hard_fail_rank = 1 if res.layer1.hard_fail else 0
        sev_rank = SEVERITY_ORDER.get(res.layer2.whisper_severity, 2)
        cer_rank = round(res.layer2.whisper_cer, 6)

        if res.layer2.sync_mode == "must_sync":
            atempo_over = 1 if res.layer2.atempo_exceeds_limit else 0
            dur_penalty = round(abs(res.layer2.predicted_atempo - 1.0), 6)
        else:
            atempo_over = 0
            dur_penalty = (
                round(abs(res.duration_ratio - 1.0), 6)
                if res.duration_ratio is not None
                else 0.0
            )

        reg_penalty = 1 if res.layer2.register_mismatch else 0
        arousal_penalty = (
            round(res.layer3.arousal_z_delta, 6)
            if res.layer3.arousal_z_delta is not None
            else 0.0
        )
        return (
            hard_fail_rank,
            sev_rank,
            cer_rank,
            atempo_over,
            dur_penalty,
            reg_penalty,
            arousal_penalty,
            res.candidate_id,
        )

    ordered = sorted(results, key=_sort_key)
    return [r.candidate_id for r in ordered]


def main(argv: list[str] | None = None) -> int:
    parent = build_arg_parser(add_help=False)
    parser = argparse.ArgumentParser(
        parents=[parent],
        description="3-warstwowy silnik QA dla surowych kandydatów WAV.",
    )
    parser.add_argument("--wav", type=Path, required=True, help="Ścieżka do surowego pliku WAV kandydata")
    parser.add_argument("--text", required=True, help="Oczekiwany tekst PL (loc_pl / text_tts)")
    parser.add_argument("--voice", required=True, help="Nazwa głosu (np. Hammer3)")
    parser.add_argument("--stem", required=True, help="Stem kwestii (np. HM3BAK_1)")
    parser.add_argument("--candidate-id", default="cand_01", help="ID kandydata")
    parser.add_argument("--en-wav", type=Path, default=None, help="Opcjonalny plik referencyjny EN WAV")
    parser.add_argument("--duration-en", type=float, default=None, help="Opcjonalny czas EN w sekundach")
    parser.add_argument(
        "--confirm-word",
        action="append",
        default=[],
        help="Słowo do 2. przejścia Whispera z initial_prompt",
    )
    args = parser.parse_args(argv)

    overrides = {
        k: v
        for k, v in vars(args).items()
        if k in {"repo_dir", "game_dir", "dub_work_dir", "local_snd_dir", "tts_lexicon_path", "tts_mock"}
        and v is not None
    }
    cfg = PipelineConfig.from_env(overrides=overrides)
    res = evaluate_candidate(
        candidate_id=args.candidate_id,
        wav_path=args.wav,
        expected_text=args.text,
        voice=args.voice,
        stem=args.stem,
        config=cfg,
        en_wav_path=args.en_wav,
        duration_en_s=args.duration_en,
        confirm_words_with_prompt=args.confirm_word or None,
    )
    print(json.dumps(res.to_dict(ranking=[res.candidate_id]), ensure_ascii=False, indent=2))
    return 0 if res.passed else 2


if __name__ == "__main__":
    raise SystemExit(main())
