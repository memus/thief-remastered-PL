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


def test_whisper_second_pass_skipped_when_pass1_ok(
    tmp_path: Path, golden_wavs: dict[str, Path]
) -> None:
    cfg = _setup_repo(tmp_path)
    whisper = FakeWhisperBackend(
        base_hyp="zdrada garrettcie uciekaj",
        prompt_hyp="zdrada garrettcie uciekaj",
    )
    res = evaluate_candidate(
        candidate_id="cand_ok",
        wav_path=golden_wavs["clean_speech"],
        expected_text="Zdrada, Garrettcie, uciekaj!",
        voice="Cutty",
        stem="CUT01",
        config=cfg,
        confirm_words_with_prompt=["Garrettcie"],
        vad_backend=FakeVADBackend(),
        whisper_backend=whisper,
        ser_backend=FakeSERBackend(),
    )
    assert res.passed is True
    assert whisper.calls == [None]
    assert res.layer2.whisper_prompt_hyp is None
    assert res.layer2.whisper_prompt_confirmed is None


@pytest.mark.parametrize(
    "expected_text,base_hyp,prompt_hyp",
    [
        (
            "Stój łotrze i nie ruszaj się!",
            "stój taffer i nie ruszaj się",
            "stój łotrze i nie ruszaj się",
        ),
        (
            "Stój tam i nie ruszaj się z miejsca!",
            "stój",
            "stój tam i nie ruszaj się z miejsca",
        ),
        (
            "Stój tam teraz!",
            "stój tam teraz i jeszcze siedem dodatkowych słów halucynacji",
            "stój tam teraz",
        ),
    ],
)
def test_whisper_second_pass_never_downgrades_high_severity_flags(
    tmp_path: Path,
    golden_wavs: dict[str, Path],
    expected_text: str,
    base_hyp: str,
    prompt_hyp: str,
) -> None:
    cfg = _setup_repo(tmp_path)
    whisper = FakeWhisperBackend(base_hyp=base_hyp, prompt_hyp=prompt_hyp)
    res = evaluate_candidate(
        candidate_id="cand_high",
        wav_path=golden_wavs["clean_speech"],
        expected_text=expected_text,
        voice="Cutty",
        stem="CUT01",
        config=cfg,
        confirm_words_with_prompt=["łotrze"],
        vad_backend=FakeVADBackend(),
        whisper_backend=whisper,
        ser_backend=FakeSERBackend(),
    )
    assert res.layer2.whisper_severity == "high"
    assert res.passed is False


def test_evaluate_layer1_rejects_non_finite_audio() -> None:
    from scripts.dub_pipeline.qa_engine import evaluate_layer1

    vad = FakeVADBackend()
    good = np.zeros(1600, dtype=np.float32)

    bad_nat = np.array([0.0, float("nan"), 0.1], dtype=np.float32)
    with pytest.raises(ValueError, match="finite|NaN|Inf"):
        evaluate_layer1(bad_nat, good, 0.1, vad)

    bad_16k = np.array([0.0, float("inf"), 0.1], dtype=np.float32)
    with pytest.raises(ValueError, match="finite|NaN|Inf"):
        evaluate_layer1(good, bad_16k, 0.1, vad)

    with pytest.raises(ValueError, match="finite|NaN|Inf"):
        evaluate_layer1(good, good, float("nan"), vad)


def test_audonnx_ser_backend_rejects_non_finite_input_and_output(tmp_path: Path) -> None:
    from scripts.dub_pipeline.qa_backends import AudonnxSERBackend

    backend = AudonnxSERBackend(model_dir=tmp_path)
    backend._model = lambda sig, sr: {"logits": np.array([[0.5, 0.1, 0.2]], dtype=np.float32)}

    with pytest.raises(ValueError, match="finite|NaN|Inf"):
        backend.predict_arousal(np.array([0.0, float("nan")], dtype=np.float32), 16000)

    backend._model = lambda sig, sr: {"logits": np.array([[float("nan"), 0.1, 0.2]], dtype=np.float32)}
    with pytest.raises(ValueError, match="finite|NaN|Inf"):
        backend.predict_arousal(np.zeros(4000, dtype=np.float32), 16000)


def test_rank_candidates_rejects_non_finite_metrics() -> None:
    bad_res = QAEvaluationResult(
        candidate_id="cand_nan",
        passed=True,
        recommended_action="pass",
        warnings=[],
        layer1=Layer1Result(False, [], 0.5, 1.0, 1.0, False),
        layer2=Layer2Result(
            short_utterance_guard=False,
            whisper_severity="ok",
            whisper_cer=float("nan"),
            whisper_wer=0.0,
            whisper_hyp="ok",
            whisper_prompt_hyp=None,
            whisper_prompt_confirmed=None,
            suspect_words=[],
            duration_raw_s=1.0,
            duration_en_s=1.0,
            sync_mode="free_duration",
            predicted_atempo=1.0,
            atempo_exceeds_limit=False,
            register_en="normal",
            register_pl="normal",
            register_mismatch=False,
        ),
        layer3=Layer3Result(0.5, 0.5, 0.1, False),
        duration_ratio=1.0,
    )
    with pytest.raises(ValueError, match="finite|NaN|Inf"):
        rank_candidates([bad_res])


def test_calibration_rejects_non_finite_metrics_and_disallows_nan_json() -> None:
    from scripts.dub_pipeline.calibration import _compute_baseline_stats

    bad_sample = {
        "feats_pl": {
            "rms_dbfs": float("nan"),
            "f0_median": 140.0,
            "voiced_ratio": 0.7,
            "spectral_flatness": 0.05,
            "spectral_centroid": 1200.0,
        },
        "feats_en": {
            "rms_dbfs": -20.0,
            "f0_median": 140.0,
            "voiced_ratio": 0.7,
            "spectral_flatness": 0.05,
            "spectral_centroid": 1200.0,
        },
        "arousal_en": 0.5,
        "arousal_pl": 0.5,
        "duration_ratio": 1.0,
    }
    with pytest.raises(ValueError, match="finite|NaN|Inf"):
        _compute_baseline_stats([bad_sample])


def test_resolve_voice_baseline_uses_dynamic_min_voice_samples() -> None:
    from scripts.dub_pipeline.qa_engine import _resolve_voice_baseline

    global_def = {"register": {"rms_dbfs": {"median": -20.0, "mad": 2.0}}, "arousal": {"p95_z_delta": 2.0}}
    voice_stats = {"sample_count": 5, "register": {"rms_dbfs": {"median": -12.0, "mad": 1.0}}, "arousal": {"p95_z_delta": 1.5}}

    # With min_voice_samples=5, sample_count=5 resolves to voice_stats
    baselines_5 = {"min_voice_samples": 5, "GLOBAL_DEFAULT": global_def, "voices": {"Cutty": voice_stats}}
    resolved = _resolve_voice_baseline(baselines_5, "Cutty")
    assert resolved["sample_count"] == 5

    # With min_voice_samples=20, sample_count=15 falls back to GLOBAL_DEFAULT
    voice_stats_15 = dict(voice_stats, sample_count=15)
    baselines_20 = {"min_voice_samples": 20, "GLOBAL_DEFAULT": global_def, "voices": {"Cutty": voice_stats_15}}
    resolved_fb = _resolve_voice_baseline(baselines_20, "Cutty")
    assert resolved_fb == global_def


def test_tail_clipped_uses_highpass_filtered_audio() -> None:
    from scripts.dub_pipeline.qa_engine import evaluate_layer1

    sr = 16000
    t = np.arange(sr, dtype=np.float64) / sr
    # Speech-like 250 Hz in 0.0..0.4s, silence in 0.4..0.9s, then DC offset in last 0.1s (tail)
    audio = np.zeros(sr, dtype=np.float32)
    audio[: int(0.4 * sr)] = (0.3 * np.sin(2.0 * np.pi * 250.0 * t[: int(0.4 * sr)])).astype(np.float32)
    audio[int(0.9 * sr) :] = np.float32(0.25)

    class _SpeechFirstHalfVAD:
        def detect_speech_segments(self, audio_16k: np.ndarray, sample_rate: int = 16000) -> list[tuple[float, float]]:
            return [(0.0, 0.5)]

    l1, _ = evaluate_layer1(audio, audio, 1.0, _SpeechFirstHalfVAD())
    assert l1.tail_clipped is False
    assert "tail_clipped" not in l1.flags


def test_calibration_spawn_context_gpu_guard_and_validation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import concurrent.futures
    import sys
    import types
    from scripts.dub_pipeline import calibration

    cfg = _setup_repo(tmp_path)
    cfg.review_state_path.write_text('{"flagged": [], "reviewed": []}', encoding="utf-8")

    with pytest.raises(ValueError, match="workers"):
        calibrate_from_review_state(cfg, workers=0, save=False)
    with pytest.raises(ValueError, match="min_samples"):
        calibrate_from_review_state(cfg, min_samples=0, save=False)
    with pytest.raises(ValueError, match="max_pairs"):
        calibrate_from_review_state(cfg, max_pairs=0, save=False)

    # _extract_many_pairs must respect gpu_available even when workers=4 is passed
    fake_ort = types.SimpleNamespace(get_available_providers=lambda: ["CUDAExecutionProvider", "CPUExecutionProvider"])
    monkeypatch.setitem(sys.modules, "onnxruntime", fake_ort)

    pool_calls: list[dict[str, Any]] = []

    class _FakePool:
        def __init__(self, **kwargs: Any) -> None:
            pool_calls.append(kwargs)

        def __enter__(self) -> "_FakePool":
            return self

        def __exit__(self, *args: Any) -> None:
            return None

        def map(self, fn: Any, tasks: Any, chunksize: int = 1) -> list[Any]:
            return [(t[0], t[1], {"ok": 1}) for t in tasks]

    monkeypatch.setattr(concurrent.futures, "ProcessPoolExecutor", _FakePool)
    monkeypatch.setattr(calibration, "SileroVADBackend", lambda: FakeVADBackend())
    monkeypatch.setattr(calibration, "AudonnxSERBackend", lambda: FakeSERBackend())
    monkeypatch.setattr(
        calibration,
        "_extract_pair_metrics",
        lambda en, pl, vad, ser: {"ok": 1},
    )

    items = [("Cutty", f"CUT{i:02d}", tmp_path / "a.wav", tmp_path / "b.wav") for i in range(10)]
    calibration._extract_many_pairs(items, None, None, workers=4)
    assert pool_calls == []

    # Without GPU, ProcessPoolExecutor must be created with spawn mp_context
    fake_ort_cpu = types.SimpleNamespace(get_available_providers=lambda: ["CPUExecutionProvider"])
    monkeypatch.setitem(sys.modules, "onnxruntime", fake_ort_cpu)
    calibration._extract_many_pairs(items, None, None, workers=4)
    assert len(pool_calls) == 1
    assert pool_calls[0]["mp_context"].get_start_method() == "spawn"


@pytest.mark.parametrize(
    "argv",
    [
        ["--min-samples", "0"],
        ["--max-pairs", "0"],
        ["--workers", "0"],
        ["--workers", "-2"],
    ],
)
def test_calibrate_qa_thresholds_cli_rejects_non_positive_args(argv: list[str]) -> None:
    from scripts import calibrate_qa_thresholds

    with pytest.raises(SystemExit) as exc_info:
        calibrate_qa_thresholds.main(argv)
    assert exc_info.value.code != 0


def test_audonnx_ser_backend_verifies_zenodo_sha256_before_extraction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import hashlib
    import sys
    import types
    from scripts.dub_pipeline.qa_backends import AudonnxSERBackend

    archive_path = tmp_path / "model.zip"
    archive_bytes = b"corrupted-or-tampered-zip"
    archive_path.write_bytes(archive_bytes)

    extract_calls: list[str] = []
    fake_audeer = types.SimpleNamespace(
        download_url=lambda url, dst, verbose=False: str(archive_path),
        extract_archive=lambda zp, dst, verbose=False: extract_calls.append(str(zp)),
    )
    fake_model = types.SimpleNamespace(sess=types.SimpleNamespace(set_providers=lambda _p: None))
    fake_audonnx = types.SimpleNamespace(load=lambda _d: fake_model)
    fake_ort = types.SimpleNamespace(get_available_providers=lambda: ["CPUExecutionProvider"])

    monkeypatch.setitem(sys.modules, "audeer", fake_audeer)
    monkeypatch.setitem(sys.modules, "audonnx", fake_audonnx)
    monkeypatch.setitem(sys.modules, "onnxruntime", fake_ort)

    backend = AudonnxSERBackend(model_dir=tmp_path / "cache")
    with pytest.raises(ValueError, match="SHA-256"):
        backend._ensure_model()
    assert extract_calls == []

    # Matching digest proceeds to extraction and load
    archive_path.write_bytes(archive_bytes)
    expected_sha = hashlib.sha256(archive_bytes).hexdigest()
    monkeypatch.setattr(backend, "ZENODO_SHA256", expected_sha)
    loaded = backend._ensure_model()
    assert loaded is fake_model
    assert extract_calls == [str(archive_path)]


def test_preload_nvidia_libs_shared_across_backends_and_audit_whisper() -> None:
    from scripts import audit_whisper
    from scripts.dub_pipeline import qa_backends, runtime

    assert hasattr(runtime, "preload_nvidia_libs")
    assert qa_backends._preload_nvidia_libs is runtime.preload_nvidia_libs
    assert audit_whisper.preload_nvidia_libs is runtime.preload_nvidia_libs


def test_run_media_subprocess_enforces_timeout_and_captures_stderr(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import subprocess
    from scripts.dub_pipeline import runtime

    recorded_kwargs: list[dict[str, object]] = []

    def fake_run(cmd, **kwargs):
        recorded_kwargs.append({"cmd": cmd, **kwargs})
        if cmd[0] == "fail_cmd":
            raise subprocess.CalledProcessError(1, cmd, output="", stderr="codec boom")
        if cmd[0] == "slow_cmd":
            raise subprocess.TimeoutExpired(cmd, kwargs["timeout"], stderr="hung")
        return subprocess.CompletedProcess(cmd, 0, stdout="ok", stderr="")

    monkeypatch.setattr(subprocess, "run", fake_run)

    res = runtime.run_media_subprocess(["echo", "hi"], timeout_s=12.5)
    assert res.stdout == "ok"
    assert recorded_kwargs[0]["timeout"] == 12.5
    assert recorded_kwargs[0]["capture_output"] is True

    with pytest.raises(subprocess.CalledProcessError) as exc_info:
        runtime.run_media_subprocess(["fail_cmd"], timeout_s=5.0)
    assert "codec boom" in str(exc_info.value)

    with pytest.raises(subprocess.TimeoutExpired):
        runtime.run_media_subprocess(["slow_cmd"], timeout_s=3.0)


def test_decode_wav_audio_anti_aliased_16k_resampling(tmp_path: Path) -> None:
    import wave
    from scripts.dub_pipeline import qa_dsp

    sr = 22050
    duration_s = 0.5
    t = np.arange(int(sr * duration_s), dtype=np.float64) / sr
    sig = 0.4 * np.sin(2.0 * np.pi * 1000.0 * t) + 0.4 * np.sin(2.0 * np.pi * 10000.0 * t)
    pcm = np.clip(np.round(sig * 32767.0), -32768, 32767).astype("<i2")

    wav_path = tmp_path / "tone_mix.wav"
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())

    _nat, nat_sr, audio_16k, dur = qa_dsp.decode_wav_audio(wav_path)
    assert nat_sr == sr
    assert abs(dur - duration_s) < 1e-3

    # Verify decode_wav_16k returns the same 16 kHz signal
    a16_shared, dur_shared = qa_dsp.decode_wav_16k(wav_path)
    assert abs(dur_shared - dur) < 1e-6
    assert np.allclose(a16_shared, audio_16k)

    # Check spectrum at 16 kHz: 1 kHz preserved, 10 kHz (aliased to 6 kHz) suppressed > 40 dB
    spec = np.abs(np.fft.rfft(audio_16k.astype(np.float64)))
    freqs = np.fft.rfftfreq(len(audio_16k), d=1.0 / 16000.0)
    amp_1k = float(spec[np.argmin(np.abs(freqs - 1000.0))])
    amp_6k = float(spec[np.argmin(np.abs(freqs - 6000.0))])
    assert amp_1k > 0.0
    attenuation_db = 20.0 * np.log10(max(amp_6k, 1e-12) / amp_1k)
    assert attenuation_db < -40.0


def test_decode_wav_audio_rejects_non_positive_sr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import wave
    from scripts.dub_pipeline import qa_dsp

    samples = np.zeros(100, dtype=np.float64)
    with pytest.raises(ValueError, match="sample rate"):
        qa_dsp.resample_to_16k(samples, 0)
    with pytest.raises(ValueError, match="sample rate"):
        qa_dsp.resample_to_16k(samples, -16000)

    wav_path = tmp_path / "bad_sr.wav"
    with wave.open(str(wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(22050)
        wf.writeframes(b"\x00\x00" * 16)

    orig_open = wave.open

    class _ZeroSrReader:
        def __init__(self, inner):
            self._inner = inner

        def __enter__(self):
            self._inner.__enter__()
            return self

        def __exit__(self, *args):
            return self._inner.__exit__(*args)

        def getframerate(self) -> int:
            return 0

        def __getattr__(self, name: str):
            return getattr(self._inner, name)

    monkeypatch.setattr(wave, "open", lambda path, mode="rb": _ZeroSrReader(orig_open(path, mode)))
    with pytest.raises(ValueError, match="sample rate"):
        qa_dsp.decode_wav_audio(wav_path)


def test_audit_whisper_shares_decode_wav_16k() -> None:
    from scripts import audit_whisper
    from scripts.dub_pipeline import qa_dsp

    assert audit_whisper.decode_wav_16k is qa_dsp.decode_wav_16k


def test_audit_whisper_cache_key_includes_language_and_case_insensitive_overrides(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, golden_wavs: dict[str, Path]
) -> None:
    import json
    import sys
    import types
    from scripts import audit_whisper

    snd_dir = tmp_path / "local" / "snd"
    wav_path = snd_dir / "GUARD1" / "Polish" / "g1_01.wav"
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    wav_path.write_bytes(golden_wavs["clean_speech"].read_bytes())

    ov_dir = tmp_path / "dub_work" / "overrides"
    ov_dir.mkdir(parents=True, exist_ok=True)
    (ov_dir / "Guard1.json").write_text(
        json.dumps(
            {
                "voice": "Guard1",
                "items": {"g1_01": {"text_tts": "Witaj w mieście"}},
            }
        ),
        encoding="utf-8",
    )
    out_dir = tmp_path / "out"

    transcribe_calls: list[str] = []

    class _FakeModel:
        def __init__(self, *args, **kwargs):
            pass

        def transcribe(self, audio, *, language="pl", **kwargs):
            transcribe_calls.append(language)
            seg = types.SimpleNamespace(text="Witaj w mieście")
            info = types.SimpleNamespace(language_probability=0.99)
            return [seg], info

    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=_FakeModel))
    monkeypatch.setattr(audit_whisper, "REPO_DIR", tmp_path)
    monkeypatch.setattr(audit_whisper, "DEFAULT_SND_DIR", snd_dir)
    monkeypatch.setattr(audit_whisper, "DEFAULT_OVERRIDES_DIR", ov_dir)

    rc_pl = audit_whisper.main(["--voice", "GUARD1", "--language", "pl", "--out-dir", str(out_dir)])
    assert rc_pl == 0
    assert transcribe_calls == ["pl"]

    report_pl = json.loads((out_dir / "report.json").read_text(encoding="utf-8"))
    assert report_pl["summary"]["missing_override_count"] == 0

    # Running with --language en must NOT hit the pl cache
    rc_en = audit_whisper.main(["--voice", "GUARD1", "--language", "en", "--out-dir", str(out_dir)])
    assert rc_en == 0
    assert transcribe_calls == ["pl", "en"]

    # Re-running --language pl hits cache
    rc_pl2 = audit_whisper.main(["--voice", "GUARD1", "--language", "pl", "--out-dir", str(out_dir)])
    assert rc_pl2 == 0
    assert transcribe_calls == ["pl", "en"]
