#!/usr/bin/env python3
"""Testy jednostkowe i integracyjne dla scripts/dub_pipeline/dialogue_context.py."""

from __future__ import annotations

import json
from pathlib import Path

from scripts.dub_pipeline import state as state_mod
from scripts.dub_pipeline.config import PipelineConfig
from scripts.dub_pipeline.dialogue_context import (
    DialogueContextIndex,
    classify_conversation_key,
    format_context_text,
)


def _write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def test_classify_conversation_key_patterns() -> None:
    # Thief 1 C<id><seq> — rozdzielenie frakcji o tym samym numerze C06
    assert classify_conversation_key("SG1C0601") == ("SG_C06", 1)
    assert classify_conversation_key("sg3c0602") == ("SG_C06", 2)
    assert classify_conversation_key("HM1C0601") == ("HM_C06", 1)
    assert classify_conversation_key("SV2C0601") == ("SV_C06", 1)

    # Garrett + Cutty w Cragscleft
    assert classify_conversation_key("GARC0101") == ("GAR_CUT_C01", 1)
    assert classify_conversation_key("CUTC0102") == ("GAR_CUT_C01", 2)

    # Thief Gold 5-cyfrowe rozmowy wieloosobowe
    assert classify_conversation_key("TH106800") == ("TG_068", 0)
    assert classify_conversation_key("TH206801") == ("TG_068", 1)
    assert classify_conversation_key("SG107100") == ("TG_071", 0)
    assert classify_conversation_key("TH107101") == ("TG_071", 1)
    assert classify_conversation_key("TH207105") == ("TG_071", 5)

    # Komentarze solo Garretta nie mieszają się z rozmowami NPC
    assert classify_conversation_key("GAR06100") is None
    assert classify_conversation_key("GAR12103") is None

    # Warianty śpiewu Hermita (121) nie duplikują się między prefiksami
    assert classify_conversation_key("HMT12101") == ("TG_121_HMT", 1)
    assert classify_conversation_key("HMA12101") == ("TG_121_HMA", 1)

    # Znane sekwencje / rytuały
    assert classify_conversation_key("CONPOM3") == ("SEQ_CONPOM", 3)
    assert classify_conversation_key("HM1M1305") == ("SEQ_HM1M13_BRIEFING", 5)
    assert classify_conversation_key("HM1M1301") is None
    assert classify_conversation_key("MURRIT4") == ("SEQ_MURRIT", 4)

    # Zwykłe okrzyki / barks
    assert classify_conversation_key("TH2A0CO1") is None
    assert classify_conversation_key("SG1A1__1") is None
    assert classify_conversation_key("HM3FLG_1") is None


def test_dialogue_context_index_merges_overrides_stt_loc_and_sync_policy(tmp_path: Path) -> None:
    overrides_dir = tmp_path / "dub_work" / "overrides"
    stt_dir = tmp_path / "dub_work" / "stt"
    sync_policy = tmp_path / "dub_work" / "sync_policy.json"
    loc_en = tmp_path / "reference" / "loc_english.txt"
    loc_pl = tmp_path / "local" / "localization" / "loc_polish.txt"

    _write_json(
        overrides_dir / "THIEF1.json",
        {
            "voice": "THIEF1",
            "items": {
                "TH106800": {
                    "loc_en": "Hey, d'you hear what happened to Gibson?",
                    "loc_pl": "Stare tłumaczenie",
                    "text_tts": "Hej, słyszałeś, co się stało z Gibsonem?",
                }
            },
        },
    )
    _write_json(
        overrides_dir / "thief2.json",
        {
            "voice": "thief2",
            "items": {
                "TH206801": {
                    "stt_en": "Nah, what happened?",
                    "loc_pl": "Nie, a co?",
                },
                "TH2A0CO1": {
                    "loc_en": "Nothing here.",
                    "text_tts": "Nic tu nie ma.",
                },
            },
        },
    )
    _write_json(
        stt_dir / "THIEF1.json",
        {
            "voice": "THIEF1",
            "items": {
                "TH106802": {"text": "Got twenty years in Cragscleft!"},
            },
        },
    )
    _write_json(
        sync_policy,
        {
            "must_sync": [
                {
                    "voice": "thief2",
                    "stem": "TH206801",
                    "reason": "Skryptowana konwersacja misyjna Thief Gold. [Skrócony tekst TTS + speed]",
                }
            ]
        },
    )
    loc_en.parent.mkdir(parents=True, exist_ok=True)
    loc_en.write_text(
        '$TH106802 = "Got twenty years in Cragscleft!"\n'
        '$SG1C9901 = "Only one line in this conv."\n',
        encoding="utf-8",
    )
    loc_pl.parent.mkdir(parents=True, exist_ok=True)
    loc_pl.write_text(
        '$TH106802 = "Dostał dwadzieścia lat w Cragscleft!"\n',
        encoding="utf-8",
    )

    index = DialogueContextIndex.build(
        overrides_dir=overrides_dir,
        stt_dir=stt_dir,
        sync_policy_path=sync_policy,
        loc_en_path=loc_en,
        loc_pl_path=loc_pl,
    )

    ctx = index.get_context("TH206801", voice="thief2")
    assert ctx is not None
    assert ctx["conversation_id"] == "TG_068"
    assert ctx["description"] == "Skryptowana konwersacja misyjna Thief Gold."
    assert ctx["turn_index"] == 2
    assert ctx["total_turns"] == 3
    assert [t["stem"] for t in ctx["turns"]] == ["TH106800", "TH206801", "TH106802"]
    assert ctx["turns"][0]["pl"] == "Hej, słyszałeś, co się stało z Gibsonem?"
    assert ctx["turns"][1]["is_current"] is True
    assert ctx["turns"][2]["voice"] == "THIEF1"
    assert ctx["turns"][2]["pl"] == "Dostał dwadzieścia lat w Cragscleft!"

    rendered = format_context_text(ctx)
    assert "Conversation: TG_068 (turn 2/3)" in rendered
    assert ">>> [01] thief2 (TH206801)" in rendered

    # Samodzielny bark i pojedyncza sieroca linia zwracają None
    assert index.get_context("TH2A0CO1", voice="thief2") is None
    assert index.get_context("SG1C9901", voice="GUARD1") is None


def test_next_batch_attaches_dialogue_context(tmp_path: Path, golden_wavs: dict[str, Path]) -> None:
    repo = tmp_path / "repo"
    dub_work = repo / "dub_work"
    pl_dir = repo / "local" / "snd" / "thief2" / "Polish"
    pl_dir.mkdir(parents=True, exist_ok=True)

    # Jedna linia z rozmowy TG_068 + jeden zwykły bark
    for stem in ("TH206801", "TH2A0CO1"):
        (pl_dir / f"{stem}.WAV").write_bytes(golden_wavs["clean_speech"].read_bytes())

    _write_json(
        dub_work / "overrides" / "THIEF1.json",
        {
            "voice": "THIEF1",
            "items": {
                "TH106800": {
                    "loc_en": "Hey, d'you hear what happened to Gibson?",
                    "text_tts": "Hej, słyszałeś, co się stało z Gibsonem?",
                }
            },
        },
    )
    _write_json(
        dub_work / "overrides" / "thief2.json",
        {
            "voice": "thief2",
            "items": {
                "TH206801": {
                    "loc_en": "Nah, what happened?",
                    "text_tts": "Nie, a co?",
                },
                "TH2A0CO1": {
                    "loc_en": "Who's there?",
                    "text_tts": "Kto tam?",
                },
            },
        },
    )
    _write_json(
        dub_work / "review_state.json",
        {
            "flagged": [
                "local/snd/thief2/Polish/TH206801.WAV",
                "local/snd/thief2/Polish/TH2A0CO1.WAV",
            ],
            "reviewed": [],
            "last_file": None,
        },
    )

    cfg = PipelineConfig.from_env(repo_dir=repo)
    batch = state_mod.next_batch(cfg, voice="thief2", limit=5, run_reconcile=False)

    by_stem = {item["stem"]: item for item in batch["items"]}
    conv_ctx = by_stem["TH206801"]["dialogue_context"]
    assert conv_ctx is not None
    assert conv_ctx["conversation_id"] == "TG_068"
    assert conv_ctx["turn_index"] == 2
    assert conv_ctx["total_turns"] == 2
    assert conv_ctx["turns"][0]["stem"] == "TH106800"
    assert conv_ctx["turns"][1]["is_current"] is True

    assert by_stem["TH2A0CO1"]["dialogue_context"] is None
