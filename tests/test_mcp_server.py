#!/usr/bin/env python3
"""Testy kontraktu serwera MCP (`scripts/dub_mcp_server.py`) in-memory z FakeTTSClient."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from scripts.dub_mcp_server import create_mcp_server
from scripts.dub_pipeline import kex_postprocess, lexicon as lex_mod
from scripts.dub_pipeline.config import PipelineConfig
from scripts.dub_pipeline.tts_client import (
    FakeTTSClient,
    TTSAPIError,
    TTSRateLimitedError,
)


class _FakeVADBackend:
    def detect_speech_segments(
        self, audio_16k: np.ndarray, sample_rate: int = 16000
    ) -> list[tuple[float, float]]:
        dur = len(audio_16k) / float(sample_rate)
        if dur <= 0.1:
            return []
        return [(0.05, max(0.06, dur - 0.08))]


class _FakeWhisperBackend:
    def __init__(self, responses: list[str] | None = None, prompt_response: str | None = None) -> None:
        self._responses = list(responses or ["stój garecie"])
        self._prompt_response = prompt_response
        self.calls: list[dict[str, Any]] = []

    def transcribe(
        self,
        audio_16k: np.ndarray,
        *,
        language: str = "pl",
        initial_prompt: str | None = None,
    ) -> str:
        self.calls.append({"language": language, "initial_prompt": initial_prompt})
        if initial_prompt is not None and self._prompt_response is not None:
            return self._prompt_response
        if len(self._responses) > 1:
            return self._responses.pop(0)
        return self._responses[0]


class _FakeSERBackend:
    def __init__(self, arousal: float = 0.55) -> None:
        self._arousal = arousal

    def predict_arousal(self, audio_16k: np.ndarray, sample_rate: int = 16000) -> float:
        return self._arousal


def _call_tool(server: Any, name: str, args: dict[str, Any]) -> dict[str, Any]:
    res = asyncio.run(server.call_tool(name, args))
    assert res.content, f"Brak odpowiedzi z narzędzia {name}"
    return json.loads(res.content[0].text)


def _setup_repo(tmp_path: Path, golden_wavs: dict[str, Path]) -> PipelineConfig:
    cfg = PipelineConfig.from_env(repo_dir=tmp_path)
    cfg.dub_work_dir.mkdir(parents=True, exist_ok=True)
    cfg.overrides_dir.mkdir(parents=True, exist_ok=True)
    cfg.stt_dir.mkdir(parents=True, exist_ok=True)
    (cfg.local_snd_dir / "Hammer3" / "Polish").mkdir(parents=True, exist_ok=True)

    # voice_profiles.json
    cfg.voice_profiles_path.write_text(
        json.dumps(
            {
                "Hammer3": {
                    "voice_id": "voice_hammer3_id",
                    "voice_settings": {
                        "model_id": "eleven_v4_turbo",
                        "stability": 0.5,
                        "similarity_boost": 0.75,
                    },
                }
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    # GLOSSARY.md
    cfg.glossary_path.write_text(
        "# Glossary\n\n"
        "**Budowniczy / Mistrz Budowniczy** *(The Builder)*:\nBóstwo Młotowców.\n\n"
        "**Cragscleft** *(Cragscleft)*:\nWięzienie.\n",
        encoding="utf-8",
    )

    # tts_lexicon.json z 1 zatwierdzoną regułą respelling
    lex_mod.save_lexicon(
        [
            lex_mod.LexiconEntry(
                id="lex_garrettcie_garecie",
                canonical="Garrettcie",
                target="Garecie",
                kind="respelling",
                scope="global",
                status="approved",
                source={"voice": "GLOBAL", "stem": "GLOSSARY", "date": "2026-12-14"},
            )
        ],
        cfg.tts_lexicon_path,
    )

    # Kilka plików WAV na dysku
    for stem in ("HM3OK_1", "HM3FLG_1", "HM3NEW_1"):
        p = cfg.local_snd_dir / "Hammer3" / "Polish" / f"{stem}.WAV"
        p.write_bytes(golden_wavs["clean_speech"].read_bytes())

    cfg.review_state_path.write_text(
        json.dumps(
            {
                "flagged": ["local/snd/Hammer3/Polish/HM3FLG_1.WAV"],
                "reviewed": ["local/snd/Hammer3/Polish/HM3OK_1.WAV"],
                "last_file": None,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    cfg.overrides_dir.joinpath("Hammer3.json").write_text(
        json.dumps(
            {
                "voice": "Hammer3",
                "items": {
                    "HM3FLG_1": {
                        "loc_en": "Halt, Garrett!",
                        "loc_pl": "Stój, Garrettcie!",
                        "text_tts": "Stój, Garrettcie!",
                    }
                },
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    return cfg


def test_mcp_tools_registered(tmp_path: Path, golden_wavs: dict[str, Path]) -> None:
    cfg = _setup_repo(tmp_path, golden_wavs)
    server = create_mcp_server(config=cfg, tts_client_override=FakeTTSClient())
    tools = asyncio.run(server.list_tools())
    names = {t.name for t in tools}
    assert names == {
        "dub_reconcile",
        "dub_next_batch",
        "dub_synthesize_candidate",
        "dub_evaluate_candidate",
        "dub_deploy_candidate",
        "dub_lexicon_propose",
        "dub_glossary_propose",
        "dub_voice_status",
    }


def test_dub_voice_status_and_next_batch(tmp_path: Path, golden_wavs: dict[str, Path]) -> None:
    cfg = _setup_repo(tmp_path, golden_wavs)
    server = create_mcp_server(config=cfg, tts_client_override=FakeTTSClient())

    bad_voice = _call_tool(server, "dub_voice_status", {"voice": "NieMaTakiegoGlosu"})
    assert bad_voice["ok"] is False
    assert bad_voice["error"]["code"] == "VOICE_NOT_FOUND"

    status_res = _call_tool(server, "dub_voice_status", {"voice": "Hammer3"})
    assert status_res["ok"] is True
    assert status_res["data"]["total"] == 3
    assert status_res["data"]["human_accepted"] == 1
    assert status_res["data"]["flagged"] == 1
    assert status_res["data"]["unreviewed"] == 1
    assert not cfg.pipeline_state_path.exists()

    bad_batch = _call_tool(server, "dub_next_batch", {"voice": "Hammer3", "limit": 0})
    assert bad_batch["ok"] is False
    assert bad_batch["error"]["code"] == "INVALID_ARGUMENT"

    batch_res = _call_tool(server, "dub_next_batch", {"voice": "Hammer3", "limit": 5})
    assert batch_res["ok"] is True
    items = batch_res["data"]["items"]
    assert [it["stem"] for it in items] == ["HM3FLG_1", "HM3NEW_1"]
    assert [it["source_bucket"] for it in items] == ["flagged", "unreviewed"]


def test_synthesize_evaluate_deploy_happy_path(tmp_path: Path, golden_wavs: dict[str, Path]) -> None:
    cfg = _setup_repo(tmp_path, golden_wavs)
    fake_tts = FakeTTSClient(default_wav=golden_wavs["clean_speech"])
    fake_whisper = _FakeWhisperBackend(responses=["stój garecie"])
    server = create_mcp_server(
        config=cfg,
        tts_client_override=fake_tts,
        vad_backend=_FakeVADBackend(),
        whisper_backend=fake_whisper,
        ser_backend=_FakeSERBackend(),
    )

    _call_tool(server, "dub_next_batch", {"voice": "Hammer3", "limit": 5})

    synth = _call_tool(
        server,
        "dub_synthesize_candidate",
        {
            "voice": "Hammer3",
            "stem": "HM3FLG_1",
            "text_tts": "[sternly] Stój, Garrettcie!",
            "voice_settings": {"stability": 0.45, "style": 0.9},
            "seed": 42,
        },
    )
    assert synth["ok"] is True
    assert synth["data"]["candidate_id"] == "cand_01"
    assert synth["data"]["effective_text_tts"] == "[sternly] Stój, Garecie!"
    assert synth["data"]["attempts_used"] == 1
    assert synth["data"]["attempts_remaining"] == 2
    assert "style" not in fake_tts.recorded_calls[0]["voice_settings"]

    ev = _call_tool(
        server,
        "dub_evaluate_candidate",
        {"voice": "Hammer3", "stem": "HM3FLG_1", "candidate_id": "cand_01"},
    )
    assert ev["ok"] is True
    assert ev["data"]["passed"] is True
    assert ev["data"]["ranking"] == ["cand_01"]

    dep = _call_tool(
        server,
        "dub_deploy_candidate",
        {
            "voice": "Hammer3",
            "stem": "HM3FLG_1",
            "final_ai_status": "qa_passed",
            "ai_note": "OK po 1 próbie",
            "mark_ready_to_listen": True,
        },
    )
    assert dep["ok"] is True
    assert dep["data"]["kex_verified"] is True
    assert dep["data"]["batch_queue_status"] == "ready_to_listen"
    assert dep["data"]["ai_status"] == "qa_passed"

    bq = json.loads(cfg.batch_queue_path.read_text(encoding="utf-8"))
    item = next(i for i in bq["items"] if "HM3FLG_1" in i["path"])
    assert item["status"] == "ready_to_listen"
    assert item["ai_status"] == "qa_passed"
    assert item["ai_note"] == "OK po 1 próbie"


def test_evaluate_second_pass_initial_prompt(tmp_path: Path, golden_wavs: dict[str, Path]) -> None:
    cfg = _setup_repo(tmp_path, golden_wavs)
    fake_tts = FakeTTSClient(default_wav=golden_wavs["clean_speech"])
    fake_whisper = _FakeWhisperBackend(
        responses=["stój bobrowi w mieście"],
        prompt_response="stój budowniczemu w mieście",
    )
    server = create_mcp_server(
        config=cfg,
        tts_client_override=fake_tts,
        vad_backend=_FakeVADBackend(),
        whisper_backend=fake_whisper,
        ser_backend=_FakeSERBackend(),
    )

    _call_tool(
        server,
        "dub_synthesize_candidate",
        {"voice": "Hammer3", "stem": "HM3FLG_1", "text_tts": "Stój, budowniczemu w mieście!"},
    )
    ev1 = _call_tool(server, "dub_evaluate_candidate", {"voice": "Hammer3", "stem": "HM3FLG_1"})
    assert ev1["ok"] is True
    assert ev1["data"]["passed"] is False
    assert ev1["data"]["recommended_action"] == "confirm_local_error"

    ev2 = _call_tool(
        server,
        "dub_evaluate_candidate",
        {
            "voice": "Hammer3",
            "stem": "HM3FLG_1",
            "confirm_words_with_prompt": ["budowniczemu"],
        },
    )
    assert ev2["ok"] is True
    assert ev2["data"]["passed"] is True
    assert ev2["data"]["layer2"]["whisper_prompt_hyp"] == "stój budowniczemu w mieście"


def test_human_accepted_locked_blocks_synthesize_and_deploy(
    tmp_path: Path, golden_wavs: dict[str, Path]
) -> None:
    cfg = _setup_repo(tmp_path, golden_wavs)
    fake_tts = FakeTTSClient(default_wav=golden_wavs["clean_speech"])
    server = create_mcp_server(config=cfg, tts_client_override=fake_tts)

    rec = _call_tool(server, "dub_reconcile", {"voice": "Hammer3"})
    assert rec["ok"] is True
    assert "hammer3/hm3ok_1" in rec["data"]["newly_accepted"]

    synth = _call_tool(
        server,
        "dub_synthesize_candidate",
        {"voice": "Hammer3", "stem": "HM3OK_1", "text_tts": "Próba nadpisania"},
    )
    assert synth["ok"] is False
    assert synth["error"]["code"] == "HUMAN_ACCEPTED_LOCKED"
    assert synth["error"]["retryable"] is False
    assert len(fake_tts.recorded_calls) == 0

    dep = _call_tool(
        server,
        "dub_deploy_candidate",
        {"voice": "Hammer3", "stem": "HM3OK_1"},
    )
    assert dep["ok"] is False
    assert dep["error"]["code"] == "HUMAN_ACCEPTED_LOCKED"


def test_budget_exhausted_and_glossary_term_protected(
    tmp_path: Path, golden_wavs: dict[str, Path]
) -> None:
    cfg = _setup_repo(tmp_path, golden_wavs)
    fake_tts = FakeTTSClient(default_wav=golden_wavs["clean_speech"])
    server = create_mcp_server(config=cfg, tts_client_override=fake_tts)

    _call_tool(server, "dub_next_batch", {"voice": "Hammer3", "attempt_budget": 2})

    # Próba (c) na chronionym terminie z GLOSSARY.md
    prot = _call_tool(
        server,
        "dub_synthesize_candidate",
        {
            "voice": "Hammer3",
            "stem": "HM3FLG_1",
            "text_tts": "Chwała Stwórcy!",
            "escalation_step": "c_synonym",
            "synonym_substitution": {"original": "Budowniczego", "replacement": "Stwórcy"},
        },
    )
    assert prot["ok"] is False
    assert prot["error"]["code"] == "GLOSSARY_TERM_PROTECTED"
    assert len(fake_tts.recorded_calls) == 0

    # 2 dozwolone próby wyczerpują budżet
    r1 = _call_tool(
        server,
        "dub_synthesize_candidate",
        {"voice": "Hammer3", "stem": "HM3FLG_1", "text_tts": "Próba 1"},
    )
    r2 = _call_tool(
        server,
        "dub_synthesize_candidate",
        {
            "voice": "Hammer3",
            "stem": "HM3FLG_1",
            "text_tts": "Próba 2",
            "escalation_step": "c_synonym",
            "synonym_substitution": {"original": "szybko", "replacement": "prędko"},
        },
    )
    assert r1["ok"] is True
    assert r2["ok"] is True

    r3 = _call_tool(
        server,
        "dub_synthesize_candidate",
        {"voice": "Hammer3", "stem": "HM3FLG_1", "text_tts": "Próba 3"},
    )
    assert r3["ok"] is False
    assert r3["error"]["code"] == "BUDGET_EXHAUSTED"


def test_tts_rate_limited_and_api_errors(tmp_path: Path, golden_wavs: dict[str, Path]) -> None:
    cfg = _setup_repo(tmp_path, golden_wavs)
    fake_tts = FakeTTSClient(
        scenarios={
            ("HM3FLG_1", 1): TTSRateLimitedError("429 rate limit"),
            ("HM3FLG_1", 2): TTSAPIError("500 internal error"),
        }
    )
    server = create_mcp_server(config=cfg, tts_client_override=fake_tts)

    e1 = _call_tool(
        server,
        "dub_synthesize_candidate",
        {"voice": "Hammer3", "stem": "HM3FLG_1", "text_tts": "Test 1"},
    )
    assert e1["ok"] is False
    assert e1["error"]["code"] == "TTS_RATE_LIMITED"
    assert e1["error"]["retryable"] is True

    e2 = _call_tool(
        server,
        "dub_synthesize_candidate",
        {"voice": "Hammer3", "stem": "HM3FLG_1", "text_tts": "Test 2"},
    )
    assert e2["ok"] is False
    assert e2["error"]["code"] == "TTS_API_ERROR"
    assert e2["error"]["retryable"] is True


def test_lexicon_and_glossary_propose_guardrails(
    tmp_path: Path, golden_wavs: dict[str, Path]
) -> None:
    cfg = _setup_repo(tmp_path, golden_wavs)
    glossary_before = cfg.glossary_path.read_text(encoding="utf-8")
    fake_tts = FakeTTSClient(default_wav=golden_wavs["clean_speech"])
    server = create_mcp_server(config=cfg, tts_client_override=fake_tts)

    _call_tool(server, "dub_next_batch", {"voice": "Hammer3"})
    _call_tool(
        server,
        "dub_synthesize_candidate",
        {"voice": "Hammer3", "stem": "HM3FLG_1", "text_tts": "W Kragskleft!"},
    )

    p1 = _call_tool(
        server,
        "dub_lexicon_propose",
        {
            "canonical": "Cragscleft",
            "target": "Kragskleft",
            "kind": "respelling",
            "scope": "global",
            "voice": "Hammer3",
            "stem": "HM3FLG_1",
            "candidate_id": "cand_01",
            "note": "Wymowa więzienia",
        },
    )
    assert p1["ok"] is True
    assert p1["data"]["status"] == "proposed"
    assert p1["data"]["duplicate"] is False

    p2 = _call_tool(
        server,
        "dub_lexicon_propose",
        {"canonical": "Cragscleft", "target": "Kragskleft", "kind": "respelling"},
    )
    assert p2["ok"] is True
    assert p2["data"]["duplicate"] is True

    g1 = _call_tool(
        server,
        "dub_glossary_propose",
        {
            "term_en": "Keepers' Compound",
            "proposed_pl": "Siedziba Opiekunów",
            "context_voice": "Hammer3",
            "context_stem": "HM3FLG_1",
            "rationale": "Spójność z Opiekunami",
        },
    )
    assert g1["ok"] is True
    assert g1["data"]["appended"] is True
    assert cfg.glossary_proposals_path.is_file()
    assert cfg.glossary_path.read_text(encoding="utf-8") == glossary_before

    # Symulacja akceptacji człowieka (Spacja w TUI) -> reconcile promuje wpis do approved
    from scripts import batch_queue as bq_mod

    bq_mod.set_item_status(
        path="local/snd/Hammer3/Polish/HM3FLG_1.WAV",
        status="fixed",
        queue_path=cfg.batch_queue_path,
        state_path=cfg.review_state_path,
        export_path=cfg.review_export_path,
    )

    rec = _call_tool(server, "dub_reconcile", {"voice": "Hammer3"})
    assert rec["ok"] is True
    assert p1["data"]["entry_id"] in rec["data"]["lexicon_promoted"]


def test_line_not_found_and_kex_verify_failed(
    tmp_path: Path, golden_wavs: dict[str, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = _setup_repo(tmp_path, golden_wavs)
    fake_tts = FakeTTSClient(default_wav=golden_wavs["clean_speech"])
    server = create_mcp_server(config=cfg, tts_client_override=fake_tts)

    missing_ev = _call_tool(server, "dub_evaluate_candidate", {"voice": "Hammer3", "stem": "BRAK"})
    assert missing_ev["ok"] is False
    assert missing_ev["error"]["code"] == "LINE_NOT_FOUND"

    _call_tool(
        server,
        "dub_synthesize_candidate",
        {"voice": "Hammer3", "stem": "HM3FLG_1", "text_tts": "Test"},
    )

    def _fail_kex(*args: Any, **kwargs: Any) -> Any:
        raise kex_postprocess.KexVerifyError("Przekroczony czas must-sync")

    monkeypatch.setattr(kex_postprocess, "run_kex_postprocess", _fail_kex)
    kex_err = _call_tool(server, "dub_deploy_candidate", {"voice": "Hammer3", "stem": "HM3FLG_1"})
    assert kex_err["ok"] is False
    assert kex_err["error"]["code"] == "KEX_VERIFY_FAILED"


def test_external_human_accepted_without_reconcile_blocks_synth_and_deploy(
    tmp_path: Path, golden_wavs: dict[str, Path]
) -> None:
    cfg = _setup_repo(tmp_path, golden_wavs)
    fake_tts = FakeTTSClient(default_wav=golden_wavs["clean_speech"])
    server = create_mcp_server(config=cfg, tts_client_override=fake_tts)

    # Najpierw synteza linii HM3FLG_1 (jeszcze jako flagged)
    s1 = _call_tool(
        server,
        "dub_synthesize_candidate",
        {"voice": "Hammer3", "stem": "HM3FLG_1", "text_tts": "Stój!"},
    )
    assert s1["ok"] is True

    # Zewnętrzna akceptacja w review_state.json bez wywołania dub_reconcile
    cfg.review_state_path.write_text(
        json.dumps(
            {
                "flagged": [],
                "reviewed": [
                    "local/snd/Hammer3/Polish/HM3OK_1.WAV",
                    "local/snd/Hammer3/Polish/HM3FLG_1.WAV",
                ],
                "last_file": None,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    s2 = _call_tool(
        server,
        "dub_synthesize_candidate",
        {"voice": "Hammer3", "stem": "HM3FLG_1", "text_tts": "Próba nadpisania"},
    )
    assert s2["ok"] is False
    assert s2["error"]["code"] == "HUMAN_ACCEPTED_LOCKED"
    assert len(fake_tts.recorded_calls) == 1

    dep = _call_tool(
        server,
        "dub_deploy_candidate",
        {"voice": "Hammer3", "stem": "HM3FLG_1"},
    )
    assert dep["ok"] is False
    assert dep["error"]["code"] == "HUMAN_ACCEPTED_LOCKED"


def test_path_traversal_rejected_with_invalid_argument(
    tmp_path: Path, golden_wavs: dict[str, Path]
) -> None:
    cfg = _setup_repo(tmp_path, golden_wavs)
    fake_tts = FakeTTSClient(default_wav=golden_wavs["clean_speech"])
    server = create_mcp_server(config=cfg, tts_client_override=fake_tts)

    for bad_stem in ("../etc", "..\\etc", "a/b", "a\\b", ".."):
        s_res = _call_tool(
            server,
            "dub_synthesize_candidate",
            {"voice": "Hammer3", "stem": bad_stem, "text_tts": "Test"},
        )
        assert s_res["ok"] is False
        assert s_res["error"]["code"] == "INVALID_ARGUMENT"

        e_res = _call_tool(
            server,
            "dub_evaluate_candidate",
            {"voice": "Hammer3", "stem": bad_stem},
        )
        assert e_res["ok"] is False
        assert e_res["error"]["code"] == "INVALID_ARGUMENT"

        d_res = _call_tool(
            server,
            "dub_deploy_candidate",
            {"voice": "Hammer3", "stem": bad_stem},
        )
        assert d_res["ok"] is False
        assert d_res["error"]["code"] == "INVALID_ARGUMENT"

    for bad_voice in ("../etc", "Hammer3/../../x", "..\\etc"):
        s_res = _call_tool(
            server,
            "dub_synthesize_candidate",
            {"voice": bad_voice, "stem": "HM3FLG_1", "text_tts": "Test"},
        )
        assert s_res["ok"] is False
        assert s_res["error"]["code"] == "INVALID_ARGUMENT"

        e_res = _call_tool(
            server,
            "dub_evaluate_candidate",
            {"voice": bad_voice, "stem": "HM3FLG_1"},
        )
        assert e_res["ok"] is False
        assert e_res["error"]["code"] == "INVALID_ARGUMENT"

        d_res = _call_tool(
            server,
            "dub_deploy_candidate",
            {"voice": bad_voice, "stem": "HM3FLG_1"},
        )
        assert d_res["ok"] is False
        assert d_res["error"]["code"] == "INVALID_ARGUMENT"


def test_deploy_qa_passed_clears_stale_escalation_reason(
    tmp_path: Path, golden_wavs: dict[str, Path]
) -> None:
    cfg = _setup_repo(tmp_path, golden_wavs)
    fake_tts = FakeTTSClient(default_wav=golden_wavs["clean_speech"])
    server = create_mcp_server(config=cfg, tts_client_override=fake_tts)

    _call_tool(
        server,
        "dub_synthesize_candidate",
        {"voice": "Hammer3", "stem": "HM3FLG_1", "text_tts": "Stój, Garecie!"},
    )

    dep1 = _call_tool(
        server,
        "dub_deploy_candidate",
        {
            "voice": "Hammer3",
            "stem": "HM3FLG_1",
            "final_ai_status": "manual_review",
            "ai_note": "Whisper niepewny",
        },
    )
    assert dep1["ok"] is True
    ps1 = json.loads(cfg.pipeline_state_path.read_text(encoding="utf-8"))
    assert ps1["lines"]["hammer3/hm3flg_1"]["escalation_reason"] == "Whisper niepewny"

    dep2 = _call_tool(
        server,
        "dub_deploy_candidate",
        {
            "voice": "Hammer3",
            "stem": "HM3FLG_1",
            "final_ai_status": "qa_passed",
            "ai_note": "Poprawione po weryfikacji",
        },
    )
    assert dep2["ok"] is True
    ps2 = json.loads(cfg.pipeline_state_path.read_text(encoding="utf-8"))
    assert ps2["lines"]["hammer3/hm3flg_1"]["escalation_reason"] is None


def test_reflagged_human_accepted_line_unlocks_for_mcp_synthesis_without_reconcile(
    tmp_path: Path, golden_wavs: dict[str, Path]
) -> None:
    cfg = _setup_repo(tmp_path, golden_wavs)
    fake_tts = FakeTTSClient(default_wav=golden_wavs["clean_speech"])
    server = create_mcp_server(config=cfg, tts_client_override=fake_tts)

    # HM3REV_1 jest w pipeline_state jako human_accepted (z _setup_repo lub ręcznie)
    ps = json.loads(cfg.pipeline_state_path.read_text(encoding="utf-8")) if cfg.pipeline_state_path.is_file() else {"schema_version": 1, "lines": {}}
    ps.setdefault("lines", {})["hammer3/hm3rev_1"] = {
        "path": "local/snd/Hammer3/Polish/HM3REV_1.WAV",
        "voice": "Hammer3",
        "stem": "HM3REV_1",
        "status": "human_accepted",
        "attempt_budget": 3,
        "attempts_used_in_turn": 0,
        "candidates": [],
    }
    cfg.pipeline_state_path.write_text(json.dumps(ps), encoding="utf-8")

    # Zablokowane przed ponownym oflagowaniem
    locked_res = _call_tool(
        server,
        "dub_synthesize_candidate",
        {"voice": "Hammer3", "stem": "HM3REV_1", "text_tts": "Stój!"},
    )
    assert locked_res["ok"] is False
    assert locked_res["error"]["code"] == "HUMAN_ACCEPTED_LOCKED"

    # Ponowne oflagowanie w review_state.json bez wywołania dub_reconcile odblokowuje linię
    rs = json.loads(cfg.review_state_path.read_text(encoding="utf-8"))
    rs["reviewed"] = [p for p in rs.get("reviewed", []) if "HM3REV_1" not in p]
    rs.setdefault("flagged", []).append("local/snd/Hammer3/Polish/HM3REV_1.WAV")
    cfg.review_state_path.write_text(json.dumps(rs), encoding="utf-8")

    unlocked_res = _call_tool(
        server,
        "dub_synthesize_candidate",
        {"voice": "Hammer3", "stem": "HM3REV_1", "text_tts": "Stój!"},
    )
    assert unlocked_res["ok"] is True
