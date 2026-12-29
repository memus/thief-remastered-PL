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
import difflib
import json
import math
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping

import numpy as np

_REPO_DIR = Path(__file__).resolve().parents[2]
if str(_REPO_DIR) not in sys.path:
    sys.path.insert(0, str(_REPO_DIR))

from scripts import apply_atempo
from scripts.dub_pipeline.runtime import ensure_qa_venv
from scripts.dub_pipeline.config import (
    PipelineConfig,
    build_arg_parser,
    lookup_sound_profile,
)
from scripts.dub_pipeline.lexicon import (
    LexiconEntry,
    classify_issue,
    compute_metrics,
    load_lexicon,
    normalize_text,
)
from scripts.dub_pipeline.qa_backends import (
    VAD_NEG_THRESHOLD,
    VAD_THRESHOLD,
    AudonnxSERBackend,
    FasterWhisperBackend,
    SERBackend,
    SileroVADBackend,
    VADBackend,
    WhisperBackend,
)
from scripts.dub_pipeline.qa_dsp import (
    SAMPLE_RATE_16K,
    _frame_rms_db,
    decode_wav_audio,
    extract_acoustic_features,
    highpass_filter,
)

CLIPPING_THRESHOLD = 0.99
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
DEFAULT_MIN_VOICE_SAMPLES = 15

SEVERITY_ORDER = {"ok": 0, "minor": 1, "high": 2}
NON_DOWNGRADABLE_HIGH_FLAGS = frozenset(
    {"outdated_taffer_audio", "possible_truncation", "possible_hallucination"}
)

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


# Backends oraz DSP są wydzielone do `qa_backends.py` i `qa_dsp.py`
# i re-eksportowane powyżej dla wstecznej kompatybilności.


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
    if not math.isfinite(duration_s):
        raise ValueError(f"duration_s must be finite (no NaN/Inf): {duration_s!r}")
    if len(native_audio) > 0 and not np.all(np.isfinite(native_audio)):
        raise ValueError("native_audio must contain only finite values (no NaN/Inf)")
    if len(audio_16k) > 0 and not np.all(np.isfinite(audio_16k)):
        raise ValueError("audio_16k must contain only finite values (no NaN/Inf)")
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
        audio_hp = highpass_filter(audio_16k, cutoff_hz=85.0, sample_rate=SAMPLE_RATE_16K)
        hp_rms_arr, hp_db_arr = _frame_rms_db(audio_hp, frame_len=320, hop_len=160)
        hp_noise_floor_db = float(np.percentile(hp_db_arr, 10)) if len(hp_db_arr) > 0 else -80.0
        hp_energy_mask = (hp_db_arr > hp_noise_floor_db + ENERGY_SNR_DB) & (
            hp_db_arr > ENERGY_MIN_SPEECH_DB
        )

        tail_50_n = min(len(audio_hp), int(round(TAIL_WINDOW_S * SAMPLE_RATE_16K)))
        tail_25_n = min(len(audio_hp), int(round(TAIL_END_WINDOW_S * SAMPLE_RATE_16K)))
        rms_tail_50 = float(np.sqrt(np.mean(audio_hp[-tail_50_n:].astype(np.float64) ** 2)))
        rms_tail_25 = float(np.sqrt(np.mean(audio_hp[-tail_25_n:].astype(np.float64) ** 2)))
        tail_50_db = 20.0 * math.log10(max(rms_tail_50, 1e-12))

        # `energy_in_tail` uzupełnia `vad_in_tail` dla cichych szeptów poniżej progu VAD.
        vad_in_tail = any(end >= duration_s - TAIL_WINDOW_S for _, end in vad_segments)
        energy_in_tail = tail_50_db > max(hp_noise_floor_db + ENERGY_SNR_DB, ENERGY_MIN_SPEECH_DB)

        if vad_in_tail or energy_in_tail:
            if np.any(hp_energy_mask):
                active_rms = float(np.mean(hp_rms_arr[hp_energy_mask]))
            else:
                active_rms = (
                    float(np.percentile(hp_rms_arr, 85)) if len(hp_rms_arr) > 0 else rms_tail_50
                )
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
    raw_min = baselines.get("min_voice_samples", DEFAULT_MIN_VOICE_SAMPLES)
    try:
        min_samples = max(1, int(raw_min))
    except (TypeError, ValueError):
        min_samples = DEFAULT_MIN_VOICE_SAMPLES
    voices = baselines.get("voices", {})
    if isinstance(voices, Mapping):
        voice_lower = voice.strip().lower()
        for k, v in voices.items():
            if str(k).strip().lower() == voice_lower and isinstance(v, Mapping):
                if int(v.get("sample_count", 0)) >= min_samples:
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
    stem: str | None = None,
) -> float:
    """Szacuje ogon pogłosu (s) dodawany przez `sound_profile` dla danego głosu."""
    profile = lookup_sound_profile(voice_profiles_path, voice, stem=stem)
    if profile is None:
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


def _load_must_sync_limits_safe(sync_policy_path: Path) -> dict[tuple[str, str], float | None]:
    if not sync_policy_path.is_file():
        return {}
    return apply_atempo.load_must_sync_limits(sync_policy_path)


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

    if confirm_words_with_prompt and "empty_speech" not in layer1.flags and severity != "ok":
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
            has_non_downgradable_high = any(
                f in NON_DOWNGRADABLE_HIGH_FLAGS for f in _wflags
            )
            whisper_prompt_confirmed = (
                (prompt_severity != "ok") and bool(prompt_suspect)
            )
            if not whisper_prompt_confirmed:
                if not has_non_downgradable_high:
                    effective_severity = "ok"
                    effective_metrics = prompt_metrics
                    suspect_words = []
            else:
                suspect_words = prompt_suspect

    # Czas / must-sync / sound_profile tail
    must_sync_limits = _load_must_sync_limits_safe(cfg.sync_policy_path)
    sync_key = (voice.strip().lower(), stem.strip().upper())
    is_must_sync = sync_key in must_sync_limits
    sync_mode = "must_sync" if is_must_sync else "free_duration"

    en_audio_16k: np.ndarray | None = None
    if en_wav_path is not None and en_wav_path.is_file():
        _en_nat, _en_sr, en_audio_16k, en_dur_file = decode_wav_audio(en_wav_path)
        if duration_en_s is None:
            duration_en_s = en_dur_file

    tail_s = estimate_sound_profile_tail_s(cfg.voice_profiles_path, voice, stem=stem)
    predicted_dur_s = duration_raw_s + tail_s

    duration_ratio: float | None = None
    if duration_en_s is not None and duration_en_s > 0.0:
        duration_ratio = predicted_dur_s / duration_en_s

    configured_limit = must_sync_limits.get(sync_key) if is_must_sync else None
    effective_limit_s = apply_atempo.resolve_effective_sync_limit(
        configured_limit, duration_en_s
    )

    if is_must_sync and effective_limit_s is not None and effective_limit_s > 0.0:
        predicted_atempo = max(1.0, predicted_dur_s / effective_limit_s)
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
        for name, val in (
            ("whisper_cer", res.layer2.whisper_cer),
            ("predicted_atempo", res.layer2.predicted_atempo),
            ("duration_ratio", res.duration_ratio),
            ("arousal_z_delta", res.layer3.arousal_z_delta),
        ):
            if val is not None and not math.isfinite(val):
                raise ValueError(f"Non-finite ranking metric {name}: {val!r}")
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
    ensure_qa_venv(("faster_whisper", "ctranslate2", "onnxruntime", "audonnx"))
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
