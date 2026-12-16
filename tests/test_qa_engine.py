#!/usr/bin/env python3
"""Testy offline dla 3-warstwowego silnika QA, Golden WAVs, rankingu i kalibracji."""

from __future__ import annotations

import json
import wave
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from scripts.dub_pipeline.calibration import calibrate_from_review_state
from scripts.dub_pipeline.config import PipelineConfig
from scripts.dub_pipeline.qa_engine import (
    Layer1Result,
    Layer2Result,
    Layer3Result,
    QAEvaluationResult,
    classify_register,
    evaluate_candidate,
    rank_candidates,
)


class FakeVADBackend:
    """Deterministyczny mock VAD do testów offline."""

    def detect_speech_segments(
        self, audio_16k: np.ndarray, sample_rate: int = 16000
    ) -> list[tuple[float, float]]:
        dur = len(audio_16k) / float(sample_rate)
        rms = float(np.sqrt(np.mean(audio_16k.astype(np.float64) ** 2))) if len(audio_16k) else 0.0
        if rms < 0.003:
            return []
        if rms < 0.03:
            # Symulacja cichego szeptu, gdzie Silero VAD nie łapie -> test fallbacku energetycznego
            return []
        return [(0.05, max(0.06, dur - 0.08))]


class FakeWhisperBackend:
    """Deterministyczny mock Whispera obsługujący 2. przejście z initial_prompt."""

    def __init__(self, base_hyp: str, prompt_hyp: str | None = None) -> None:
        self.base_hyp = base_hyp
        self.prompt_hyp = prompt_hyp
        self.calls: list[str | None] = []

    def transcribe(
        self,
        audio_16k: np.ndarray,
        *,
        language: str = "pl",
        initial_prompt: str | None = None,
    ) -> str:
        self.calls.append(initial_prompt)
        if initial_prompt and self.prompt_hyp is not None:
            return self.prompt_hyp
        return self.base_hyp


class FakeSERBackend:
    """Deterministyczny mock audEERING Arousal."""

    def __init__(self, arousal: float = 0.55) -> None:
        self.arousal = arousal

    def predict_arousal(self, audio_16k: np.ndarray, sample_rate: int = 16000) -> float:
        return self.arousal


def _setup_repo(tmp_path: Path) -> PipelineConfig:
    cfg = PipelineConfig.from_env(repo_dir=tmp_path)
    cfg.dub_work_dir.mkdir(parents=True, exist_ok=True)
    cfg.sync_policy_path.write_text(
        json.dumps(
            {"must_sync": [{"voice": "Hammer3", "stem": "HM3SYNC"}]},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    cfg.voice_profiles_path.write_text(
        json.dumps(
            {
                "Hammer3": {
                    "voice_id": "v1",
                    "sound_profile": {
                        "preset_name": "cave_v2",
                        "fx_chain": {"reverb": {"type": "convolution_dungeon_discrete", "tail_s": 0.40}},
                    },
                }
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    cfg.tts_lexicon_path.write_text(
        json.dumps({"schema_version": 1, "entries": []}, ensure_ascii=False),
        encoding="utf-8",
    )
    return cfg


def test_golden_clean_speech_passes(tmp_path: Path, golden_wavs: dict[str, Path]) -> None:
    cfg = _setup_repo(tmp_path)
    res = evaluate_candidate(
        candidate_id="cand_01",
        wav_path=golden_wavs["clean_speech"],
        expected_text="Stój tam i nie ruszaj się z miejsca!",
        voice="Cutty",
        stem="CUT01",
        config=cfg,
        en_wav_path=golden_wavs["en_ref_1_8s"],
        vad_backend=FakeVADBackend(),
        whisper_backend=FakeWhisperBackend("stój tam i nie ruszaj się z miejsca"),
        ser_backend=FakeSERBackend(0.55),
    )
    assert res.passed is True
    assert res.layer1.hard_fail is False
    assert res.layer1.flags == []
    assert res.layer1.tail_clipped is False
    assert res.recommended_action == "pass"


def test_golden_clipped_raw_fails_layer1(tmp_path: Path, golden_wavs: dict[str, Path]) -> None:
    cfg = _setup_repo(tmp_path)
    res = evaluate_candidate(
        candidate_id="cand_01",
        wav_path=golden_wavs["clipped_raw"],
        expected_text="Stój tam i nie ruszaj się!",
        voice="Cutty",
        stem="CUT01",
        config=cfg,
        vad_backend=FakeVADBackend(),
        whisper_backend=FakeWhisperBackend("stój tam i nie ruszaj się"),
        ser_backend=FakeSERBackend(),
    )
    assert res.passed is False
    assert res.layer1.hard_fail is True
    assert "clipping" in res.layer1.flags
    assert res.layer1.peak_abs >= 0.99


def test_golden_silence_only_fails_empty_speech(tmp_path: Path, golden_wavs: dict[str, Path]) -> None:
    cfg = _setup_repo(tmp_path)
    whisper = FakeWhisperBackend("halucynacja")
    res = evaluate_candidate(
        candidate_id="cand_01",
        wav_path=golden_wavs["silence_only"],
        expected_text="Cicho tam!",
        voice="Cutty",
        stem="CUT01",
        config=cfg,
        vad_backend=FakeVADBackend(),
        whisper_backend=whisper,
        ser_backend=FakeSERBackend(),
    )
    assert res.passed is False
    assert res.layer1.hard_fail is True
    assert "empty_speech" in res.layer1.flags
    assert whisper.calls == []  # empty_speech nie marnuje przejścia Whispera


def test_golden_tail_clipped_fails_layer1(tmp_path: Path, golden_wavs: dict[str, Path]) -> None:
    cfg = _setup_repo(tmp_path)
    res = evaluate_candidate(
        candidate_id="cand_01",
        wav_path=golden_wavs["tail_clipped"],
        expected_text="Kto tam idzie w ciemności?",
        voice="Cutty",
        stem="CUT01",
        config=cfg,
        vad_backend=FakeVADBackend(),
        whisper_backend=FakeWhisperBackend("kto tam idzie w ciemności"),
        ser_backend=FakeSERBackend(),
    )
    assert res.passed is False
    assert res.layer1.hard_fail is True
    assert res.layer1.tail_clipped is True
    assert "tail_clipped" in res.layer1.flags


def test_golden_whisper_quiet_passes_via_energy_fallback(
    tmp_path: Path, golden_wavs: dict[str, Path]
) -> None:
    cfg = _setup_repo(tmp_path)
    # FakeVADBackend zwraca [] dla cichego sygnału -> test fallbacku RMS > noise_floor + 10 dB
    res = evaluate_candidate(
        candidate_id="cand_01",
        wav_path=golden_wavs["whisper_quiet"],
        expected_text="Cicho, ktoś tu idzie korytarzem.",
        voice="Cutty",
        stem="CUT01",
        config=cfg,
        vad_backend=FakeVADBackend(),
        whisper_backend=FakeWhisperBackend("cicho ktoś tu idzie korytarzem"),
        ser_backend=FakeSERBackend(),
    )
    assert res.layer1.hard_fail is False
    assert res.layer1.energy_speech_s > 0.5
    assert res.passed is True


def test_golden_short_bark_protected_from_whisper_reject(
    tmp_path: Path, golden_wavs: dict[str, Path]
) -> None:
    cfg = _setup_repo(tmp_path)
    res = evaluate_candidate(
        candidate_id="cand_01",
        wav_path=golden_wavs["short_bark"],
        expected_text="Hej!",
        voice="Cutty",
        stem="CUT01",
        config=cfg,
        vad_backend=FakeVADBackend(),
        whisper_backend=FakeWhisperBackend("e"),  # zły wynik Whispera na krótkim okrzyku
        ser_backend=FakeSERBackend(),
    )
    assert res.layer1.hard_fail is False
    assert res.layer2.short_utterance_guard is True
    assert res.passed is True
    assert "short_utterance_whisper_warning" in res.warnings


def test_golden_overlong_must_sync_fails_atempo_threshold(
    tmp_path: Path, golden_wavs: dict[str, Path]
) -> None:
    cfg = _setup_repo(tmp_path)
    # Hammer3/HM3SYNC ma must_sync=True oraz cave_v2 tail_s=0.40 -> (2.6 + 0.40) / 1.8 = 1.667 > 1.30
    res = evaluate_candidate(
        candidate_id="cand_01",
        wav_path=golden_wavs["overlong_must_sync"],
        expected_text="Budowniczy czuwa nad każdym naszym krokiem w tej krypcie.",
        voice="Hammer3",
        stem="HM3SYNC",
        config=cfg,
        en_wav_path=golden_wavs["en_ref_1_8s"],
        vad_backend=FakeVADBackend(),
        whisper_backend=FakeWhisperBackend("budowniczy czuwa nad każdym naszym krokiem w tej krypcie"),
        ser_backend=FakeSERBackend(),
    )
    assert res.layer2.sync_mode == "must_sync"
    assert res.layer2.predicted_atempo > 1.30
    assert res.layer2.atempo_exceeds_limit is True
    assert res.passed is False
    assert "atempo_exceeds_limit" in res.warnings
    assert res.recommended_action == "retry_a_params"


def test_must_sync_qa_uses_sync_limit_s_over_en_duration(
    tmp_path: Path, golden_wavs: dict[str, Path]
) -> None:
    cfg = _setup_repo(tmp_path)
    cfg.sync_policy_path.write_text(
        json.dumps(
            {
                "must_sync": [
                    {
                        "voice": "THIEF1",
                        "stem": "TH106100",
                        "duration_en_s": 1.732,
                        "duration_de_s": 2.208,
                        "duration_fr_s": 1.732,
                        "sync_limit_s": 2.208,
                        "sync_limit_lang": "DE",
                    },
                    {
                        "voice": "Hammer3",
                        "stem": "HM3DE",
                        "duration_en_s": 1.732,
                        "duration_de_s": 2.208,
                        "sync_limit_s": 2.208,
                        "sync_limit_lang": "DE",
                    },
                ]
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    # 1. PL (clean_speech ~1.8s) między EN (1.732s) a DE (2.208s) -> predicted_atempo == 1.0, passed
    res_between = evaluate_candidate(
        candidate_id="cand_01",
        wav_path=golden_wavs["clean_speech"],
        expected_text="Stój tam i nie ruszaj się z miejsca!",
        voice="THIEF1",
        stem="TH106100",
        config=cfg,
        duration_en_s=1.732,
        vad_backend=FakeVADBackend(),
        whisper_backend=FakeWhisperBackend("stój tam i nie ruszaj się z miejsca"),
        ser_backend=FakeSERBackend(),
    )
    assert res_between.layer2.sync_mode == "must_sync"
    assert res_between.layer2.predicted_atempo == 1.0
    assert res_between.layer2.atempo_exceeds_limit is False
    assert res_between.passed is True

    # 2. PL = 2.6s > DE limit (2.208s): 2.6 / 2.208 = 1.178 <= 1.30 -> passed (wobec EN 1.732s byłoby 1.50 > 1.30)
    res_over_within_auto = evaluate_candidate(
        candidate_id="cand_02",
        wav_path=golden_wavs["overlong_must_sync"],
        expected_text="Budowniczy czuwa nad każdym naszym krokiem w tej krypcie.",
        voice="THIEF1",
        stem="TH106100",
        config=cfg,
        duration_en_s=1.732,
        vad_backend=FakeVADBackend(),
        whisper_backend=FakeWhisperBackend("budowniczy czuwa nad każdym naszym krokiem w tej krypcie"),
        ser_backend=FakeSERBackend(),
    )
    assert res_over_within_auto.layer2.sync_mode == "must_sync"
    assert res_over_within_auto.layer2.predicted_atempo == pytest.approx(2.6 / 2.208, abs=0.02)
    assert res_over_within_auto.layer2.atempo_exceeds_limit is False
    assert res_over_within_auto.passed is True

    # 3. PL = 2.6s + cave_v2 tail 0.40s = 3.0s > 1.30 * 2.208 -> fails atempo_exceeds_limit
    res_over_exceeds = evaluate_candidate(
        candidate_id="cand_03",
        wav_path=golden_wavs["overlong_must_sync"],
        expected_text="Budowniczy czuwa nad każdym naszym krokiem w tej krypcie.",
        voice="Hammer3",
        stem="HM3DE",
        config=cfg,
        duration_en_s=1.732,
        vad_backend=FakeVADBackend(),
        whisper_backend=FakeWhisperBackend("budowniczy czuwa nad każdym naszym krokiem w tej krypcie"),
        ser_backend=FakeSERBackend(),
    )
    assert res_over_exceeds.layer2.predicted_atempo == pytest.approx(3.0 / 2.208, abs=0.02)
    assert res_over_exceeds.layer2.atempo_exceeds_limit is True
    assert res_over_exceeds.passed is False
    assert "atempo_exceeds_limit" in res_over_exceeds.warnings


def test_whisper_second_pass_initial_prompt_confirms_or_resolves(
    tmp_path: Path, golden_wavs: dict[str, Path]
) -> None:
    cfg = _setup_repo(tmp_path)

    # Scenariusz A: 2. przejście naprawia błąd lokalny -> passed=True
    w_resolved = FakeWhisperBackend(
        base_hyp="zdrada karetki uciekaj",
        prompt_hyp="zdrada garrettcie uciekaj",
    )
    res_ok = evaluate_candidate(
        candidate_id="cand_01",
        wav_path=golden_wavs["clean_speech"],
        expected_text="Zdrada, Garrettcie, uciekaj!",
        voice="Cutty",
        stem="CUT01",
        config=cfg,
        confirm_words_with_prompt=["Garrettcie"],
        vad_backend=FakeVADBackend(),
        whisper_backend=w_resolved,
        ser_backend=FakeSERBackend(),
    )
    assert res_ok.layer2.whisper_prompt_confirmed is False
    assert res_ok.passed is True

    # Scenariusz B: 2. przejście potwierdza błąd -> escalate_b_phonetic
    w_confirmed = FakeWhisperBackend(
        base_hyp="zdrada karetki uciekaj",
        prompt_hyp="zdrada karetki uciekaj",
    )
    res_fail = evaluate_candidate(
        candidate_id="cand_02",
        wav_path=golden_wavs["clean_speech"],
        expected_text="Zdrada, Garrettcie, uciekaj!",
        voice="Cutty",
        stem="CUT01",
        config=cfg,
        confirm_words_with_prompt=["Garrettcie"],
        vad_backend=FakeVADBackend(),
        whisper_backend=w_confirmed,
        ser_backend=FakeSERBackend(),
    )
    assert res_fail.layer2.whisper_prompt_confirmed is True
    assert res_fail.passed is False
    assert res_fail.recommended_action == "escalate_b_phonetic"


def test_real_silero_vad_on_golden_wavs(golden_wavs: dict[str, Path]) -> None:
    from scripts.dub_pipeline.qa_engine import SileroVADBackend, decode_wav_audio, evaluate_layer1

    vad = SileroVADBackend()
    for name, expect_empty in [("clean_speech", False), ("silence_only", True), ("short_bark", False)]:
        nat, _sr, a16, dur = decode_wav_audio(golden_wavs[name])
        l1, _segs = evaluate_layer1(nat, a16, dur, vad)
        assert ("empty_speech" in l1.flags) is expect_empty, f"Unexpected empty_speech for {name}: {l1}"


def test_register_classification_whisper_normal_shout() -> None:
    baseline = {
        "register": {
            "rms_dbfs": {"median": -20.0, "mad": 2.0},
            "f0_median": {"median": 140.0, "mad": 15.0},
            "voiced_ratio": {"median": 0.70, "mad": 0.08},
            "spectral_flatness": {"median": 0.05, "mad": 0.02},
        }
    }
    assert (
        classify_register(
            {"rms_dbfs": -30.0, "f0_median": 0.0, "voiced_ratio": 0.10, "spectral_flatness": 0.25},
            baseline,
        )
        == "whisper"
    )
    assert (
        classify_register(
            {"rms_dbfs": -20.5, "f0_median": 142.0, "voiced_ratio": 0.68, "spectral_flatness": 0.05},
            baseline,
        )
        == "normal"
    )
    assert (
        classify_register(
            {"rms_dbfs": -10.0, "f0_median": 210.0, "voiced_ratio": 0.85, "spectral_flatness": 0.03},
            baseline,
        )
        == "shout"
    )


def test_lexicographic_ranking_deterministic() -> None:
    def _make(
        cid: str,
        *,
        hard_fail: bool = False,
        sev: str = "ok",
        cer: float = 0.0,
        atempo: float = 1.0,
        atempo_over: bool = False,
        reg_mismatch: bool = False,
        z_delta: float = 0.2,
    ) -> QAEvaluationResult:
        return QAEvaluationResult(
            candidate_id=cid,
            passed=(not hard_fail and sev == "ok" and not atempo_over),
            recommended_action="pass",
            warnings=[],
            layer1=Layer1Result(hard_fail, ["clipping"] if hard_fail else [], 0.5, 1.5, 1.5, False),
            layer2=Layer2Result(
                False, sev, cer, cer, "", None, None, [],
                1.5, 1.5, "must_sync", atempo, atempo_over, "normal", "normal", reg_mismatch,
            ),
            layer3=Layer3Result(0.5, 0.5, z_delta, False),
            duration_ratio=atempo,
        )

    cands = [
        _make("cand_hard_fail", hard_fail=True, sev="ok", cer=0.0),
        _make("cand_minor", sev="minor", cer=0.12),
        _make("cand_ok_high_z", sev="ok", cer=0.0, atempo=1.05, z_delta=1.8),
        _make("cand_ok_best", sev="ok", cer=0.0, atempo=1.05, z_delta=0.3),
    ]
    assert rank_candidates(cands) == [
        "cand_ok_best",
        "cand_ok_high_z",
        "cand_minor",
        "cand_hard_fail",
    ]


def test_calibration_per_voice_and_global_fallback(
    tmp_path: Path, golden_wavs: dict[str, Path]
) -> None:
    cfg = _setup_repo(tmp_path)
    reviewed: list[str] = []
    flagged: list[str] = []

    # Hammer3 ma 16 par (>= 15 -> per-voice), Cutty ma 3 pary (< 15 -> GLOBAL_DEFAULT)
    for i in range(16):
        stem = f"HM3_{i:02d}"
        en_p = cfg.dub_work_dir / "src" / "Hammer3" / f"{stem}.WAV"
        pl_p = cfg.local_snd_dir / "Hammer3" / "Polish" / f"{stem}.WAV"
        en_p.parent.mkdir(parents=True, exist_ok=True)
        pl_p.parent.mkdir(parents=True, exist_ok=True)
        en_p.write_bytes(golden_wavs["en_ref_1_8s"].read_bytes())
        pl_p.write_bytes(golden_wavs["clean_speech"].read_bytes())
        reviewed.append(f"local/snd/Hammer3/Polish/{stem}.WAV")

    for i in range(3):
        stem = f"CUT_{i:02d}"
        en_p = cfg.dub_work_dir / "src" / "Cutty" / f"{stem}.WAV"
        pl_p = cfg.local_snd_dir / "Cutty" / "Polish" / f"{stem}.WAV"
        en_p.parent.mkdir(parents=True, exist_ok=True)
        pl_p.parent.mkdir(parents=True, exist_ok=True)
        en_p.write_bytes(golden_wavs["en_ref_1_8s"].read_bytes())
        pl_p.write_bytes(golden_wavs["clean_speech"].read_bytes())
        reviewed.append(f"local/snd/Cutty/Polish/{stem}.WAV")

    cfg.review_state_path.write_text(
        json.dumps({"flagged": flagged, "reviewed": reviewed}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    res = calibrate_from_review_state(
        cfg,
        vad_backend=FakeVADBackend(),
        ser_backend=FakeSERBackend(0.60),
        min_samples=15,
        save=True,
    )
    assert cfg.qa_baselines_path.is_file()
    assert res["summary"]["accepted_pairs_calibrated"] == 19
    assert res["summary"]["overall_false_warning_rate"] <= 0.05
    assert res["voices"]["Hammer3"]["uses_global_fallback"] is False
    assert res["voices"]["Cutty"]["uses_global_fallback"] is True


def test_shared_lookups_and_module_split(tmp_path: Path, golden_wavs: dict[str, Path]) -> None:
    from scripts.dub_pipeline import qa_backends, qa_dsp, qa_engine
    from scripts.dub_pipeline.config import find_en_wav, lookup_sound_profile

    cfg = _setup_repo(tmp_path)

    # 1. Wspólny lookup sound_profile (case-insensitive) + estymacja ogona
    prof = lookup_sound_profile(cfg.voice_profiles_path, "hammer3")
    assert prof is not None
    assert prof["preset_name"] == "cave_v2"
    assert qa_engine.estimate_sound_profile_tail_s(cfg.voice_profiles_path, "HAMMER3") == pytest.approx(0.40)
    assert lookup_sound_profile(cfg.voice_profiles_path, "Cutty") is None

    # 2. Wspólny lookup EN WAV (case-insensitive katalog głosu i rozszerzenie)
    en_wav = cfg.dub_work_dir / "src" / "Hammer3" / "hm3_case.WAV"
    en_wav.parent.mkdir(parents=True, exist_ok=True)
    en_wav.write_bytes(golden_wavs["en_ref_1_8s"].read_bytes())
    found = find_en_wav(cfg, "hammer3", "HM3_CASE")
    assert found == en_wav

    # 3. Wsteczna kompatybilność re-eksportów z qa_engine po wydzieleniu qa_backends i qa_dsp
    assert qa_engine.SileroVADBackend is qa_backends.SileroVADBackend
    assert qa_engine.FasterWhisperBackend is qa_backends.FasterWhisperBackend
    assert qa_engine.AudonnxSERBackend is qa_backends.AudonnxSERBackend
    assert qa_engine.decode_wav_audio is qa_dsp.decode_wav_audio
    assert qa_engine.extract_acoustic_features is qa_dsp.extract_acoustic_features

    # 4. Kontrakt QAEvaluationResult.to_dict() zawiera warnings
    res = evaluate_candidate(
        candidate_id="cand_01",
        wav_path=golden_wavs["short_bark"],
        expected_text="Hej!",
        voice="Cutty",
        stem="CUT01",
        config=cfg,
        vad_backend=FakeVADBackend(),
        whisper_backend=FakeWhisperBackend("e"),
        ser_backend=FakeSERBackend(),
    )
    payload = res.to_dict(ranking=["cand_01"])
    assert "warnings" in payload
    assert "short_utterance_whisper_warning" in payload["warnings"]


def test_ensure_qa_venv_reexec_and_guards(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import os
    from scripts.dub_pipeline import runtime

    fake_venv_py = tmp_path / ".venv-qa" / "bin" / "python"
    fake_venv_py.parent.mkdir(parents=True, exist_ok=True)
    fake_venv_py.write_text("#!/bin/sh\n", encoding="utf-8")

    exec_calls: list[tuple[str, list[str]]] = []
    monkeypatch.setattr(os, "execv", lambda path, argv: exec_calls.append((path, list(argv))))

    # 1. Brakujący moduł i brak strażnika -> wywołuje os.execv na .venv-qa/bin/python
    monkeypatch.delenv(runtime.REEXEC_ENV_VAR, raising=False)
    monkeypatch.setattr(runtime, "_has_module", lambda name: name != "missing_mod")
    runtime.ensure_qa_venv(
        ("faster_whisper", "missing_mod"),
        argv=["-m", "pytest", "-q"],
        repo_dir=tmp_path,
    )
    assert exec_calls == [(str(fake_venv_py), [str(fake_venv_py), "-m", "pytest", "-q"])]
    assert os.environ.get(runtime.REEXEC_ENV_VAR) == "1"

    # 2. Strażnik THIEF_QA_REEXEC=1 blokuje ponowny re-exec (brak pętli)
    exec_calls.clear()
    runtime.ensure_qa_venv(("missing_mod",), argv=["-m", "pytest"], repo_dir=tmp_path)
    assert exec_calls == []

    # 3. Gdy wszystkie moduły są dostępne -> brak re-execu
    monkeypatch.delenv(runtime.REEXEC_ENV_VAR, raising=False)
    monkeypatch.setattr(runtime, "_has_module", lambda _name: True)
    runtime.ensure_qa_venv(("faster_whisper",), argv=["-m", "pytest"], repo_dir=tmp_path)
    assert exec_calls == []
