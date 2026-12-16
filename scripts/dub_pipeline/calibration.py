#!/usr/bin/env python3
"""Offline'owa kalibracja progów Warstw 2–3 QA na parach z `review_state.json`.

Zbiera zaakceptowane pary `(EN WAV, PL WAV)` z `reviewed \\ flagged`, oblicza:
- statystyki rejestru (`median` i `MAD`) na klatkach aktywnych VAD (po filtrze HP 85 Hz),
- statystyki `Arousal` (ONNX) i próg `P95` dla `|Δz_arousal|` (klamra `[1.2, 2.5]`),
- zagregowany fallback `GLOBAL_DEFAULT` dla głosów z `N < 15`,
- raport `false_warning_rate` na zbiorze zaakceptowanym oraz sanity-check na `flagged`.
"""

from __future__ import annotations

import concurrent.futures
import datetime as dt
import json
import math
import multiprocessing
import os
from pathlib import Path
from typing import Any

import numpy as np

from scripts import batch_queue
from scripts.dub_pipeline.config import (
    PipelineConfig,
    find_case_insensitive_dir,
    find_case_insensitive_wav,
    find_en_wav,
)
from scripts.dub_pipeline.qa_engine import (
    DEFAULT_AROUSAL_P95_MAX,
    DEFAULT_AROUSAL_P95_MIN,
    SAMPLE_RATE_16K,
    AudonnxSERBackend,
    SERBackend,
    SileroVADBackend,
    VADBackend,
    classify_register,
    compute_arousal_z_delta,
    decode_wav_audio,
    extract_acoustic_features,
)
from scripts.dub_pipeline.state import _atomic_write_json, _now_iso, canonical_key

SCHEMA_VERSION = 1
MIN_VOICE_SAMPLES = 15
REGISTER_FEATURE_KEYS = (
    "rms_dbfs",
    "f0_median",
    "voiced_ratio",
    "spectral_flatness",
    "spectral_centroid",
)


def _resolve_pair_paths(
    config: PipelineConfig,
    rel_path_str: str,
) -> tuple[str, str, Path, Path] | None:
    voice = batch_queue.extract_voice(rel_path_str)
    stem = Path(rel_path_str).stem
    if not voice or not stem:
        return None

    pl_candidate = Path(rel_path_str)
    if not pl_candidate.is_absolute():
        pl_candidate = config.repo_dir / pl_candidate
    if not pl_candidate.is_file():
        voice_snd_dir = find_case_insensitive_dir(config.local_snd_dir, voice)
        if voice_snd_dir is None:
            return None
        polish_dir = find_case_insensitive_dir(voice_snd_dir, "Polish")
        if polish_dir is None:
            return None
        found_pl = find_case_insensitive_wav(polish_dir, stem)
        if found_pl is None:
            return None
        pl_candidate = found_pl

    en_candidate = find_en_wav(config, voice, stem)
    if en_candidate is None:
        return None

    return voice, stem, en_candidate, pl_candidate


def _extract_pair_metrics(
    en_wav: Path,
    pl_wav: Path,
    vad: VADBackend,
    ser: SERBackend,
) -> dict[str, Any]:
    _en_nat, _en_sr, en_16k, dur_en = decode_wav_audio(en_wav)
    _pl_nat, _pl_sr, pl_16k, dur_pl = decode_wav_audio(pl_wav)

    vad_en = vad.detect_speech_segments(en_16k, SAMPLE_RATE_16K)
    vad_pl = vad.detect_speech_segments(pl_16k, SAMPLE_RATE_16K)

    feats_pl = extract_acoustic_features(pl_16k, vad_pl, SAMPLE_RATE_16K)
    feats_en = extract_acoustic_features(en_16k, vad_en, SAMPLE_RATE_16K)

    arousal_en = ser.predict_arousal(en_16k, SAMPLE_RATE_16K)
    arousal_pl = ser.predict_arousal(pl_16k, SAMPLE_RATE_16K)
    duration_ratio = (dur_pl / dur_en) if dur_en > 0 else 1.0

    for name, val in (
        ("dur_en", dur_en),
        ("dur_pl", dur_pl),
        ("arousal_en", arousal_en),
        ("arousal_pl", arousal_pl),
        ("duration_ratio", duration_ratio),
    ):
        if not math.isfinite(float(val)):
            raise ValueError(f"Non-finite metric {name}: {val!r}")
    for feat_dict_name, feat_dict in (("feats_pl", feats_pl), ("feats_en", feats_en)):
        for k, v in feat_dict.items():
            if not math.isfinite(float(v)):
                raise ValueError(f"Non-finite {feat_dict_name}[{k!r}]: {v!r}")

    return {
        "feats_pl": feats_pl,
        "feats_en": feats_en,
        "arousal_en": arousal_en,
        "arousal_pl": arousal_pl,
        "duration_ratio": duration_ratio,
    }


def _compute_baseline_stats(samples: list[dict[str, Any]]) -> dict[str, Any]:
    register: dict[str, dict[str, float]] = {}
    for key in REGISTER_FEATURE_KEYS:
        vals = np.array([float(s["feats_pl"][key]) for s in samples], dtype=np.float64)
        if not np.all(np.isfinite(vals)):
            raise ValueError(f"Non-finite values in register feature {key!r}")
        med = float(np.median(vals))
        mad = float(np.median(np.abs(vals - med)))
        if not (math.isfinite(med) and math.isfinite(mad)):
            raise ValueError(f"Non-finite aggregate for register feature {key!r}")
        register[key] = {
            "median": round(med, 5),
            "mad": round(mad, 5),
        }

    ar_en = np.array([float(s["arousal_en"]) for s in samples], dtype=np.float64)
    ar_pl = np.array([float(s["arousal_pl"]) for s in samples], dtype=np.float64)
    if not (np.all(np.isfinite(ar_en)) and np.all(np.isfinite(ar_pl))):
        raise ValueError("Non-finite arousal values in calibration samples")
    en_mean = float(np.mean(ar_en))
    en_std = max(float(np.std(ar_en)), 1e-4)
    pl_mean = float(np.mean(ar_pl))
    pl_std = max(float(np.std(ar_pl)), 1e-4)

    z_deltas = np.abs(((ar_pl - pl_mean) / pl_std) - ((ar_en - en_mean) / en_std))
    raw_p95 = float(np.percentile(z_deltas, 95, method="higher"))
    clamped_p95 = min(max(raw_p95, DEFAULT_AROUSAL_P95_MIN), DEFAULT_AROUSAL_P95_MAX)
    clamped_p95_rounded = round(clamped_p95, 5)
    if clamped_p95_rounded < clamped_p95:
        clamped_p95_rounded = round(clamped_p95 + 1e-5, 5)
    false_warn_count = int(np.sum(z_deltas > clamped_p95_rounded))

    dur_ratios = np.array([float(s["duration_ratio"]) for s in samples], dtype=np.float64)
    if not np.all(np.isfinite(dur_ratios)):
        raise ValueError("Non-finite duration_ratio values in calibration samples")

    return {
        "sample_count": len(samples),
        "register": register,
        "arousal": {
            "en_mean": round(en_mean, 5),
            "en_std": round(en_std, 5),
            "pl_mean": round(pl_mean, 5),
            "pl_std": round(pl_std, 5),
            "raw_p95_z_delta": round(raw_p95, 5),
            "p95_z_delta": clamped_p95_rounded,
        },
        "duration_ratio": {
            "median": round(float(np.median(dur_ratios)), 4),
            "p95": round(float(np.percentile(dur_ratios, 95)), 4),
        },
        "false_warning_count": false_warn_count,
        "false_warning_rate": round(false_warn_count / max(1, len(samples)), 5),
    }


def _evaluate_flagged_sanity(
    flagged_samples: list[dict[str, Any]],
    baseline: dict[str, Any],
) -> dict[str, Any]:
    if not flagged_samples:
        return {"count": 0, "warned": 0, "recall": None}
    ar = baseline["arousal"]
    p95 = float(ar["p95_z_delta"])
    warned = 0
    for s in flagged_samples:
        arousal_warn = compute_arousal_z_delta(s["arousal_en"], s["arousal_pl"], ar) > p95
        reg_en = classify_register(s["feats_en"], baseline)
        reg_pl = classify_register(s["feats_pl"], baseline)
        if arousal_warn or (reg_en != reg_pl):
            warned += 1
    return {
        "count": len(flagged_samples),
        "warned": warned,
        "recall": round(warned / len(flagged_samples), 4),
    }


_WORKER_VAD: VADBackend | None = None
_WORKER_SER: SERBackend | None = None


def _init_worker() -> None:
    global _WORKER_VAD, _WORKER_SER
    os.environ.setdefault("OMP_NUM_THREADS", "1")
    os.environ.setdefault("MKL_NUM_THREADS", "1")
    _WORKER_VAD = SileroVADBackend()
    _WORKER_SER = AudonnxSERBackend()


def _worker_extract(item: tuple[int, str, Path, Path]) -> tuple[int, str, dict[str, Any]]:
    idx, voice, en_wav, pl_wav = item
    assert _WORKER_VAD is not None and _WORKER_SER is not None
    metrics = _extract_pair_metrics(en_wav, pl_wav, _WORKER_VAD, _WORKER_SER)
    return idx, voice, metrics


def _extract_many_pairs(
    resolved_items: list[tuple[str, str, Path, Path]],
    vad_backend: VADBackend | None,
    ser_backend: SERBackend | None,
    workers: int | None,
) -> list[tuple[str, dict[str, Any]]]:
    if not resolved_items:
        return []

    if workers is not None and workers < 1:
        raise ValueError(f"workers must be >= 1, got {workers}")

    gpu_available = False
    if vad_backend is None and ser_backend is None:
        try:
            import onnxruntime as ort

            gpu_available = "CUDAExecutionProvider" in ort.get_available_providers()
        except Exception:
            gpu_available = False

    use_parallel = (
        not gpu_available
        and vad_backend is None
        and ser_backend is None
        and len(resolved_items) >= 8
        and (workers is None or workers > 1)
    )
    if not use_parallel:
        vad = vad_backend if vad_backend is not None else SileroVADBackend()
        ser = ser_backend if ser_backend is not None else AudonnxSERBackend()
        return [
            (voice, _extract_pair_metrics(en_wav, pl_wav, vad, ser))
            for voice, _stem, en_wav, pl_wav in resolved_items
        ]

    n_workers = workers if workers is not None else min(12, max(2, (os.cpu_count() or 4) // 2))
    tasks = [
        (idx, voice, en_wav, pl_wav)
        for idx, (voice, _stem, en_wav, pl_wav) in enumerate(resolved_items)
    ]
    ordered: list[tuple[str, dict[str, Any]] | None] = [None] * len(tasks)
    with concurrent.futures.ProcessPoolExecutor(
        max_workers=n_workers,
        mp_context=multiprocessing.get_context("spawn"),
        initializer=_init_worker,
    ) as pool:
        for idx, voice, metrics in pool.map(_worker_extract, tasks, chunksize=8):
            ordered[idx] = (voice, metrics)
    return [item for item in ordered if item is not None]


def calibrate_from_review_state(
    config: PipelineConfig | None = None,
    *,
    vad_backend: VADBackend | None = None,
    ser_backend: SERBackend | None = None,
    min_samples: int = MIN_VOICE_SAMPLES,
    include_flagged_sanity: bool = True,
    max_pairs: int | None = None,
    workers: int | None = None,
    save: bool = True,
) -> dict[str, Any]:
    """Przeprowadza kalibrację progów QA na podstawie `dub_work/review_state.json`."""
    if min_samples < 1:
        raise ValueError(f"min_samples must be >= 1, got {min_samples}")
    if max_pairs is not None and max_pairs < 1:
        raise ValueError(f"max_pairs must be >= 1, got {max_pairs}")
    if workers is not None and workers < 1:
        raise ValueError(f"workers must be >= 1, got {workers}")

    cfg = config if config is not None else PipelineConfig.from_env()
    if not cfg.review_state_path.is_file():
        raise FileNotFoundError(f"Brak review_state.json: {cfg.review_state_path}")

    review_data = json.loads(cfg.review_state_path.read_text(encoding="utf-8"))
    flagged_raw = [str(p) for p in review_data.get("flagged", [])]
    reviewed_raw = [str(p) for p in review_data.get("reviewed", [])]

    flagged_keys = {
        canonical_key(batch_queue.extract_voice(p), Path(p).stem)
        for p in flagged_raw
    }

    accepted_paths: list[str] = []
    seen_keys: set[str] = set()
    for p in reviewed_raw:
        k = canonical_key(batch_queue.extract_voice(p), Path(p).stem)
        if k in flagged_keys or k in seen_keys:
            continue
        seen_keys.add(k)
        accepted_paths.append(p)

    if max_pairs is not None and max_pairs > 0:
        accepted_paths = accepted_paths[:max_pairs]

    resolved_accepted: list[tuple[str, str, Path, Path]] = []
    skipped_missing = 0
    for rel_path in accepted_paths:
        resolved = _resolve_pair_paths(cfg, rel_path)
        if resolved is None:
            skipped_missing += 1
        else:
            resolved_accepted.append(resolved)

    if not resolved_accepted:
        raise RuntimeError("Nie znaleziono żadnych par (EN, PL) do kalibracji.")

    resolved_flagged: list[tuple[str, str, Path, Path]] = []
    if include_flagged_sanity:
        for rel_path in flagged_raw:
            resolved = _resolve_pair_paths(cfg, rel_path)
            if resolved is not None:
                resolved_flagged.append(resolved)

    extracted_accepted = _extract_many_pairs(
        resolved_accepted, vad_backend, ser_backend, workers
    )
    by_voice: dict[str, list[dict[str, Any]]] = {}
    all_accepted: list[dict[str, Any]] = []
    for voice, metrics in extracted_accepted:
        by_voice.setdefault(voice, []).append(metrics)
        all_accepted.append(metrics)

    global_default = _compute_baseline_stats(all_accepted)

    flagged_by_voice: dict[str, list[dict[str, Any]]] = {}
    if include_flagged_sanity and resolved_flagged:
        extracted_flagged = _extract_many_pairs(
            resolved_flagged, vad_backend, ser_backend, workers
        )
        for voice, metrics in extracted_flagged:
            flagged_by_voice.setdefault(voice, []).append(metrics)

    voices_payload: dict[str, Any] = {}
    total_false_warnings = 0
    total_evaluated_accepted = 0

    for voice in sorted(by_voice):
        samples = by_voice[voice]
        if len(samples) >= min_samples:
            stats = _compute_baseline_stats(samples)
            stats["uses_global_fallback"] = False
            effective_baseline = stats
        else:
            stats = {
                "sample_count": len(samples),
                "uses_global_fallback": True,
                "register": global_default["register"],
                "arousal": global_default["arousal"],
                "duration_ratio": global_default["duration_ratio"],
            }
            # Policz false warnings względem GLOBAL_DEFAULT
            ar = global_default["arousal"]
            p95 = float(ar["p95_z_delta"])
            fw = sum(
                1
                for s in samples
                if compute_arousal_z_delta(s["arousal_en"], s["arousal_pl"], ar) > p95
            )
            stats["false_warning_count"] = fw
            stats["false_warning_rate"] = round(fw / max(1, len(samples)), 5)
            effective_baseline = global_default

        total_false_warnings += int(stats["false_warning_count"])
        total_evaluated_accepted += len(samples)

        if include_flagged_sanity and voice in flagged_by_voice:
            stats["flagged_sanity"] = _evaluate_flagged_sanity(
                flagged_by_voice[voice],
                effective_baseline,
            )

        voices_payload[voice] = stats

    overall_fwr = round(total_false_warnings / max(1, total_evaluated_accepted), 5)

    payload: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "updated_at": _now_iso(),
        "min_voice_samples": min_samples,
        "summary": {
            "accepted_pairs_calibrated": len(all_accepted),
            "skipped_missing_pairs": skipped_missing,
            "voices_total": len(voices_payload),
            "voices_per_voice": sum(
                1 for v in voices_payload.values() if not v.get("uses_global_fallback")
            ),
            "voices_fallback_global": sum(
                1 for v in voices_payload.values() if v.get("uses_global_fallback")
            ),
            "overall_false_warning_count": total_false_warnings,
            "overall_false_warning_rate": overall_fwr,
        },
        "GLOBAL_DEFAULT": global_default,
        "voices": voices_payload,
    }

    if save:
        cfg.qa_baselines_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = cfg.qa_baselines_path.with_suffix(cfg.qa_baselines_path.suffix + ".tmp")
        tmp_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        os.replace(tmp_path, cfg.qa_baselines_path)

    return payload
