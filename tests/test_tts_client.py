#!/usr/bin/env python3
"""Testy jednostkowe dla scripts/dub_pipeline/tts_client.py (0 wywołań sieciowych)."""

from __future__ import annotations

import io
import json
import os
import subprocess
import tempfile
import unittest
import urllib.error
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np

from scripts.dub_pipeline import lexicon as lex_mod
from scripts.dub_pipeline import state as state_mod
from scripts.dub_pipeline import tts_client
from scripts.dub_pipeline.config import PipelineConfig


def _make_valid_mp3_bytes() -> bytes:
    """Generuje minimalny poprawny strumień MP3 w pamięci przez ffmpeg (0 sieci)."""
    sr = 22050
    pcm = (np.sin(2.0 * np.pi * 220.0 * np.arange(sr // 4) / sr) * 8000.0).astype("<i2")
    proc = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-loglevel",
            "error",
            "-f",
            "s16le",
            "-ar",
            str(sr),
            "-ac",
            "1",
            "-i",
            "pipe:0",
            "-f",
            "mp3",
            "pipe:1",
        ],
        input=pcm.tobytes(),
        capture_output=True,
        check=True,
    )
    return proc.stdout


class TTSClientTestCase(unittest.TestCase):
    """Testy ElevenLabsTTSClient, FakeTTSClient oraz synthesize_candidate."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name).resolve()
        self.cfg = PipelineConfig.from_env(
            repo_dir=self.root,
            overrides={"tts_mock": True},
        )
        self.cfg.dub_work_dir.mkdir(parents=True, exist_ok=True)
        self.cfg.voice_profiles_path.write_text(
            json.dumps(
                {
                    "Hammer2": {
                        "voice_id": "v_h2",
                        "voice_settings": {"model_id": "eleven_v4_turbo", "stability": 0.5},
                    }
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        lex_mod.save_lexicon(
            [
                lex_mod.LexiconEntry(
                    id="lex_garecie",
                    canonical="Garrettcie",
                    target="Garecie",
                    kind="respelling",
                    scope="global",
                    status="approved",
                ),
                lex_mod.LexiconEntry(
                    id="lex_kref",
                    canonical="krew",
                    target="kref",
                    kind="respelling",
                    scope=["Hammer2"],
                    status="approved",
                ),
                lex_mod.LexiconEntry(
                    id="lex_prop",
                    canonical="Cragscleft",
                    target="Kragskleft",
                    kind="respelling",
                    scope="global",
                    status="proposed",
                ),
            ],
            path=self.cfg.tts_lexicon_path,
        )

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_sanitize_voice_settings_filters_unsupported_fields(self) -> None:
        filtered, warnings = tts_client.sanitize_voice_settings(
            {
                "stability": 0.45,
                "similarity_boost": 0.75,
                "clone_strength": 0.8,
                "style": 0.3,
                "speed": 1.1,
                "use_speaker_boost": True,
            }
        )
        self.assertEqual(
            filtered,
            {"stability": 0.45, "similarity_boost": 0.75, "clone_strength": 0.8},
        )
        self.assertEqual(len(warnings), 3)

    def test_elevenlabs_client_payload_and_error_mapping(self) -> None:
        captured: list[dict] = []
        mp3_bytes = _make_valid_mp3_bytes()

        def fake_transport(req, timeout):
            captured.append(json.loads(req.data.decode("utf-8")))
            return mp3_bytes

        client = tts_client.ElevenLabsTTSClient(api_key="test-key", transport=fake_transport)
        out_wav = self.root / "out.wav"
        res = client.synthesize(
            tts_client.TTSRequest(
                voice="Hammer2",
                voice_id="v_h2",
                stem="HM2_01",
                text_tts="[sternly] Stój, Garecie!",
                output_wav=out_wav,
                model_id="eleven_v4_turbo",
                voice_settings={"stability": 0.4, "style": 0.9, "speed": 1.2, "use_speaker_boost": True},
                seed=77,
                previous_text="Poprzednie.",
                next_text="Następne.",
            )
        )
        self.assertTrue(out_wav.is_file())
        self.assertEqual(res.chars_billed, len("[sternly] Stój, Garecie!"))
        self.assertEqual(len(res.ignored_settings_warnings), 3)

        sent = captured[0]
        self.assertEqual(sent["text"], "[sternly] Stój, Garecie!")
        self.assertEqual(sent["model_id"], "eleven_v4_turbo")
        self.assertEqual(sent["seed"], 77)
        self.assertEqual(sent["voice_settings"], {"stability": 0.4})
        self.assertNotIn("style", sent["voice_settings"])
        self.assertNotIn("speed", sent["voice_settings"])
        self.assertNotIn("use_speaker_boost", sent["voice_settings"])

        def rate_limit_transport(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {}, io.BytesIO(b"rate limit"))

        client_429 = tts_client.ElevenLabsTTSClient(api_key="k", transport=rate_limit_transport)
        with self.assertRaises(tts_client.TTSRateLimitedError):
            client_429.synthesize(
                tts_client.TTSRequest(
                    voice="Hammer2",
                    voice_id="v_h2",
                    stem="HM2_01",
                    text_tts="Test",
                    output_wav=out_wav,
                )
            )

        def server_err_transport(req, timeout):
            raise urllib.error.HTTPError(req.full_url, 502, "Bad Gateway", {}, io.BytesIO(b"bad gw"))

        client_502 = tts_client.ElevenLabsTTSClient(api_key="k", transport=server_err_transport)
        with self.assertRaises(tts_client.TTSAPIError):
            client_502.synthesize(
                tts_client.TTSRequest(
                    voice="Hammer2",
                    voice_id="v_h2",
                    stem="HM2_01",
                    text_tts="Test",
                    output_wav=out_wav,
                )
            )

    def test_synthesize_candidate_numbering_respelling_and_mock_factory(self) -> None:
        clean_env = {k: v for k, v in os.environ.items() if k != "ELEVENLABS_API_KEY"}
        clean_env["THIEF_TTS_MOCK"] = "1"
        with patch.dict(os.environ, clean_env, clear=True):
            mock_cfg = PipelineConfig.from_env(repo_dir=self.root)
            client = tts_client.create_tts_client(mock_cfg)
        self.assertIsInstance(client, tts_client.FakeTTSClient)

        res1 = tts_client.synthesize_candidate(
            self.cfg,
            voice="Hammer2",
            stem="HM2HIT_3",
            text_tts="[angry] Garrettcie, widzę krew w Cragscleft!",
            voice_settings={"stability": 0.45, "speed": 1.15},
            seed=42,
            client=client,
        )
        self.assertEqual(res1["candidate_id"], "cand_01")
        self.assertEqual(res1["effective_text_tts"], "[angry] Garecie, widzę kref w Cragscleft!")
        self.assertEqual(res1["attempts_used"], 1)
        self.assertEqual(res1["attempts_remaining"], 2)
        self.assertTrue((self.root / res1["wav_path"]).is_file())
        self.assertEqual(len(res1["warnings"]), 1)

        res2 = tts_client.synthesize_candidate(
            self.cfg,
            voice="Hammer2",
            stem="HM2HIT_3",
            text_tts="[sternly] Jeszcze raz, krew!",
            escalation_step="a_params",
            seed=43,
            client=client,
        )
        self.assertEqual(res2["candidate_id"], "cand_02")
        self.assertEqual(res2["attempts_used"], 2)
        self.assertEqual(res2["attempts_remaining"], 1)

        with wave.open(str(self.root / res2["wav_path"]), "rb") as wf:
            self.assertEqual(wf.getnchannels(), 1)
            self.assertEqual(wf.getsampwidth(), 2)

    def test_synthesize_candidate_enforces_human_accepted_and_budget(self) -> None:
        state_mod.save_pipeline_state(
            {
                "schema_version": 1,
                "lines": {
                    "hammer2/hm2locked": {
                        "path": "local/snd/Hammer2/Polish/HM2LOCKED.WAV",
                        "voice": "Hammer2",
                        "stem": "HM2LOCKED",
                        "status": "human_accepted",
                        "attempt_budget": 3,
                        "attempts_used_in_turn": 0,
                        "candidates": [],
                    },
                    "hammer2/hm2exhausted": {
                        "path": "local/snd/Hammer2/Polish/HM2EXHAUSTED.WAV",
                        "voice": "Hammer2",
                        "stem": "HM2EXHAUSTED",
                        "status": "pending",
                        "attempt_budget": 2,
                        "attempts_used_in_turn": 2,
                        "candidates": [],
                    },
                },
            },
            path=self.cfg.pipeline_state_path,
        )

        fake = tts_client.FakeTTSClient()
        with self.assertRaises(tts_client.HumanAcceptedLockedError):
            tts_client.synthesize_candidate(
                self.cfg,
                voice="Hammer2",
                stem="HM2LOCKED",
                text_tts="Test",
                client=fake,
            )

        with self.assertRaises(tts_client.BudgetExhaustedError):
            tts_client.synthesize_candidate(
                self.cfg,
                voice="Hammer2",
                stem="HM2EXHAUSTED",
                text_tts="Test",
                client=fake,
            )

    def test_synthesize_candidate_blocks_externally_accepted_without_reconcile(self) -> None:
        self.cfg.review_state_path.write_text(
            json.dumps(
                {
                    "flagged": ["local/snd/Hammer2/Polish/HM2BOTH.WAV"],
                    "reviewed": [
                        "local/snd/Hammer2/Polish/HM2EXT_REV.WAV",
                        "local/snd/Hammer2/Polish/HM2BOTH.WAV",
                        "local/snd/Hammer2/Polish/HM2REW.WAV",
                    ],
                    "last_file": None,
                }
            ),
            encoding="utf-8",
        )
        self.cfg.batch_queue_path.write_text(
            json.dumps(
                {
                    "batch_id": "b1",
                    "voice": "Hammer2",
                    "items": [
                        {"path": "local/snd/Hammer2/Polish/HM2EXT_FIX.WAV", "status": "fixed"},
                        {"path": "local/snd/Hammer2/Polish/HM2REW.WAV", "status": "rework"},
                    ],
                }
            ),
            encoding="utf-8",
        )
        state_mod.save_pipeline_state(
            {
                "schema_version": 1,
                "lines": {
                    "hammer2/hm2ext_fix": {
                        "path": "local/snd/Hammer2/Polish/HM2EXT_FIX.WAV",
                        "voice": "Hammer2",
                        "stem": "HM2EXT_FIX",
                        "status": "pending",
                        "attempt_budget": 3,
                        "attempts_used_in_turn": 0,
                        "candidates": [],
                    }
                },
            },
            path=self.cfg.pipeline_state_path,
        )

        fake = tts_client.FakeTTSClient()
        with self.assertRaises(tts_client.HumanAcceptedLockedError):
            tts_client.synthesize_candidate(
                self.cfg,
                voice="Hammer2",
                stem="HM2EXT_REV",
                text_tts="Test",
                client=fake,
            )

        with self.assertRaises(tts_client.HumanAcceptedLockedError):
            tts_client.synthesize_candidate(
                self.cfg,
                voice="Hammer2",
                stem="HM2EXT_FIX",
                text_tts="Test",
                client=fake,
            )

        # Flagged lub rework zdejmuje blokadę mimo obecności w reviewed
        r_both = tts_client.synthesize_candidate(
            self.cfg,
            voice="Hammer2",
            stem="HM2BOTH",
            text_tts="Test",
            client=fake,
        )
        self.assertEqual(r_both["candidate_id"], "cand_01")

        r_rew = tts_client.synthesize_candidate(
            self.cfg,
            voice="Hammer2",
            stem="HM2REW",
            text_tts="Test",
            client=fake,
        )
        self.assertEqual(r_rew["candidate_id"], "cand_01")

    def test_synthesize_candidate_rejects_path_traversal_stem_and_voice(self) -> None:
        fake = tts_client.FakeTTSClient()
        for bad_stem in ("", "   ", "../evil", "..\\evil", "a/b", "a\\b", "..", "."):
            with self.subTest(stem=bad_stem):
                with self.assertRaises(ValueError):
                    tts_client.synthesize_candidate(
                        self.cfg,
                        voice="Hammer2",
                        stem=bad_stem,
                        text_tts="Test",
                        client=fake,
                    )

        for bad_voice in ("", "  ", "../evil", "Hammer2/../../x", "..\\evil", "."):
            with self.subTest(voice=bad_voice):
                with self.assertRaises(ValueError):
                    tts_client.synthesize_candidate(
                        self.cfg,
                        voice=bad_voice,
                        stem="HM2_OK",
                        text_tts="Test",
                        client=fake,
                    )


if __name__ == "__main__":
    unittest.main()
