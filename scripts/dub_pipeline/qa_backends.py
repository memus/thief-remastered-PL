#!/usr/bin/env python3
"""Protokoły i leniwie ładowane backendy ML (Silero VAD, faster-whisper, audonnx SER)."""

from __future__ import annotations

import ctypes
import hashlib
import math
import sys
from pathlib import Path
from typing import Any, Protocol

import numpy as np

from scripts import game_paths
from scripts.dub_pipeline.qa_dsp import SAMPLE_RATE_16K

VAD_THRESHOLD = 0.27
VAD_NEG_THRESHOLD = 0.15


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
    ZENODO_SHA256 = "01813761eff4a74f9b809ca966224d26b3bd6064878bf4f6ade4918177b5e777"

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
            zip_path = Path(audeer.download_url(self.ZENODO_URL, str(self.model_dir), verbose=False))
            hasher = hashlib.sha256()
            with zip_path.open("rb") as fh:
                for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                    hasher.update(chunk)
            actual_sha256 = hasher.hexdigest().lower()
            if actual_sha256 != self.ZENODO_SHA256.lower():
                zip_path.unlink(missing_ok=True)
                raise ValueError(
                    f"Zenodo archive SHA-256 mismatch: expected {self.ZENODO_SHA256}, got {actual_sha256}"
                )
            audeer.extract_archive(str(zip_path), str(self.model_dir), verbose=False)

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
        if not np.all(np.isfinite(audio_16k)):
            raise ValueError("audio_16k must contain only finite values (no NaN/Inf)")
        model = self._ensure_model()
        # Model wymaga min. kilkuset próbek
        sig = audio_16k.astype(np.float32, copy=False)
        if len(sig) < 4000:
            sig = np.pad(sig, (0, 4000 - len(sig)))
        out = model(sig, sample_rate)
        logits = out["logits"]
        # Kolumny audEERING msp-dim: arousal (0), dominance (1), valence (2)
        arousal = float(np.asarray(logits).reshape(-1)[0])
        if not math.isfinite(arousal):
            raise ValueError(f"SER backend returned non-finite arousal: {arousal!r}")
        return arousal
