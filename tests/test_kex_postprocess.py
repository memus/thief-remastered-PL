#!/usr/bin/env python3
"""Testy regresji dla scripts/dub_pipeline/kex_postprocess.py (integracja z ffmpeg)."""

from __future__ import annotations

import json
import tempfile
import unittest
import wave
from pathlib import Path

import numpy as np

from scripts import apply_atempo, apply_sound_profile
from scripts.dub_pipeline.config import PipelineConfig
from scripts.dub_pipeline.kex_postprocess import run_kex_postprocess


def _write_pcm_wav(path: Path, duration_s: float, sr: int = 44100, channels: int = 2) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n_samples = int(round(duration_s * sr))
    t = np.arange(n_samples, dtype=np.float64) / sr
    mono = 0.35 * np.sin(2.0 * np.pi * 220.0 * t)
    if channels > 1:
        data = np.column_stack([mono] * channels)
    else:
        data = mono
    pcm = np.clip(np.round(data * 32767.0), -32768, 32767).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


class KexPostprocessTestCase(unittest.TestCase):
    """Testy konwersji KEX, kolejności sound_profile -> atempo i weryfikacji."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name).resolve()
        self.cfg = PipelineConfig.from_env(repo_dir=self.root)

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_converts_raw_audio_to_kex_pcm_s16le_22050_mono(self) -> None:
        raw_wav = self.root / "dub_work" / "candidates" / "Cutty" / "CUT01" / "cand_01.wav"
        out_wav = self.root / "local" / "snd" / "Cutty" / "Polish" / "CUT01.WAV"
        _write_pcm_wav(raw_wav, duration_s=1.0, sr=44100, channels=2)

        res = run_kex_postprocess(
            raw_wav=raw_wav,
            output_wav=out_wav,
            voice="Cutty",
            stem="CUT01",
            config=self.cfg,
        )

        self.assertTrue(res.kex_verified)
        self.assertIsNone(res.applied_sound_profile)
        self.assertEqual(res.applied_atempo, 1.0)
        self.assertEqual(res.sync_mode, "free_duration")

        dur, codec, sr, ch = apply_atempo.probe_wav(out_wav)
        self.assertTrue(apply_atempo.is_valid_kex_format(codec, sr, ch))
        self.assertAlmostEqual(dur, 1.0, delta=0.05)

    def test_applies_sound_profile_before_must_sync_atempo(self) -> None:
        self.cfg.dub_work_dir.mkdir(parents=True, exist_ok=True)
        self.cfg.voice_profiles_path.write_text(
            json.dumps(
                {
                    "Hammer3": {
                        "voice_id": "v1",
                        "sound_profile": apply_sound_profile.BUILTIN_PRESETS["cave_v2"],
                    }
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        self.cfg.sync_policy_path.write_text(
            json.dumps(
                {"must_sync": [{"voice": "Hammer3", "stem": "HM3SYNC"}]},
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        en_wav = self.cfg.dub_work_dir / "src" / "Hammer3" / "HM3SYNC.WAV"
        _write_pcm_wav(en_wav, duration_s=1.5, sr=22050, channels=1)

        raw_wav = self.cfg.candidates_dir / "Hammer3" / "HM3SYNC" / "cand_01.wav"
        _write_pcm_wav(raw_wav, duration_s=1.4, sr=22050, channels=1)
        # cave_v2 dodaje 0.40s ogona -> 1.80s > 1.50s EN, więc atempo musi przyśpieszyć po FX

        out_wav = self.cfg.local_snd_dir / "Hammer3" / "Polish" / "HM3SYNC.WAV"
        res = run_kex_postprocess(
            raw_wav=raw_wav,
            output_wav=out_wav,
            voice="Hammer3",
            stem="HM3SYNC",
            config=self.cfg,
        )

        self.assertTrue(res.kex_verified)
        self.assertEqual(res.applied_sound_profile, "cave_v2")
        self.assertEqual(res.sync_mode, "must_sync")
        self.assertGreater(res.applied_atempo, 1.0)
        self.assertLessEqual(res.final_duration_s, 1.5)

        _, codec, sr, ch = apply_atempo.probe_wav(out_wav)
        self.assertTrue(apply_atempo.is_valid_kex_format(codec, sr, ch))
        self.assertIsNotNone(res.sync_limit_s)
        self.assertAlmostEqual(res.sync_limit_s, 1.5, delta=0.05)

    def test_must_sync_uses_sync_limit_s_skips_atempo_between_en_and_limit(self) -> None:
        self.cfg.dub_work_dir.mkdir(parents=True, exist_ok=True)
        self.cfg.sync_policy_path.write_text(
            json.dumps(
                {
                    "must_sync": [
                        {
                            "voice": "THIEF1",
                            "stem": "TH106100",
                            "duration_en_s": 1.732,
                            "duration_de_s": 2.208,
                            "sync_limit_s": 2.208,
                            "sync_limit_lang": "DE",
                        }
                    ]
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        en_wav = self.cfg.dub_work_dir / "src" / "THIEF1" / "TH106100.WAV"
        _write_pcm_wav(en_wav, duration_s=1.732, sr=22050, channels=1)

        raw_wav = self.cfg.candidates_dir / "THIEF1" / "TH106100" / "cand_01.wav"
        _write_pcm_wav(raw_wav, duration_s=2.000, sr=22050, channels=1)

        out_wav = self.cfg.local_snd_dir / "THIEF1" / "Polish" / "TH106100.WAV"
        res = run_kex_postprocess(
            raw_wav=raw_wav,
            output_wav=out_wav,
            voice="THIEF1",
            stem="TH106100",
            config=self.cfg,
        )

        self.assertTrue(res.kex_verified)
        self.assertEqual(res.sync_mode, "must_sync")
        self.assertEqual(res.applied_atempo, 1.0)
        self.assertAlmostEqual(res.final_duration_s, 2.000, delta=0.02)
        self.assertAlmostEqual(res.sync_limit_s, 2.208, delta=0.001)
        self.assertEqual(res.to_dict()["sync_limit_s"], 2.208)

    def test_must_sync_speeds_up_to_sync_limit_s_when_over_limit(self) -> None:
        self.cfg.dub_work_dir.mkdir(parents=True, exist_ok=True)
        self.cfg.sync_policy_path.write_text(
            json.dumps(
                {
                    "must_sync": [
                        {
                            "voice": "THIEF1",
                            "stem": "TH106100",
                            "duration_en_s": 1.732,
                            "duration_de_s": 2.208,
                            "sync_limit_s": 2.208,
                            "sync_limit_lang": "DE",
                        }
                    ]
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        en_wav = self.cfg.dub_work_dir / "src" / "THIEF1" / "TH106100.WAV"
        _write_pcm_wav(en_wav, duration_s=1.732, sr=22050, channels=1)

        raw_wav = self.cfg.candidates_dir / "THIEF1" / "TH106100" / "cand_01.wav"
        _write_pcm_wav(raw_wav, duration_s=2.600, sr=22050, channels=1)

        out_wav = self.cfg.local_snd_dir / "THIEF1" / "Polish" / "TH106100.WAV"
        res = run_kex_postprocess(
            raw_wav=raw_wav,
            output_wav=out_wav,
            voice="THIEF1",
            stem="TH106100",
            config=self.cfg,
        )

        self.assertTrue(res.kex_verified)
        self.assertEqual(res.sync_mode, "must_sync")
        self.assertGreater(res.applied_atempo, 1.0)
        self.assertLessEqual(res.final_duration_s, 2.208)
        self.assertGreater(res.final_duration_s, 1.90)
        self.assertAlmostEqual(res.sync_limit_s, 2.208, delta=0.001)

    def test_must_sync_under_50ms_sync_limit_s_and_en_dur_fallback(self) -> None:
        self.cfg.dub_work_dir.mkdir(parents=True, exist_ok=True)
        self.cfg.sync_policy_path.write_text(
            json.dumps(
                {
                    "must_sync": [
                        {"voice": "THIEF1", "stem": "SHORT_CFG", "sync_limit_s": 0.040},
                        {"voice": "THIEF1", "stem": "SHORT_EN"},
                    ]
                }
            ),
            encoding="utf-8",
        )

        # Case 1: explicit sync_limit_s = 0.040 (< 0.05s)
        raw1 = self.cfg.candidates_dir / "THIEF1" / "SHORT_CFG" / "cand_01.wav"
        _write_pcm_wav(raw1, duration_s=0.120, sr=22050, channels=1)
        out1 = self.cfg.local_snd_dir / "THIEF1" / "Polish" / "SHORT_CFG.WAV"
        res1 = run_kex_postprocess(
            raw_wav=raw1, output_wav=out1, voice="THIEF1", stem="SHORT_CFG", config=self.cfg
        )
        self.assertTrue(res1.kex_verified)
        self.assertLessEqual(res1.final_duration_s, 0.040)

        # Case 2: en_dur fallback = 0.040 (< 0.05s)
        en2 = self.cfg.dub_work_dir / "src" / "THIEF1" / "SHORT_EN.WAV"
        _write_pcm_wav(en2, duration_s=0.040, sr=22050, channels=1)
        raw2 = self.cfg.candidates_dir / "THIEF1" / "SHORT_EN" / "cand_01.wav"
        _write_pcm_wav(raw2, duration_s=0.120, sr=22050, channels=1)
        out2 = self.cfg.local_snd_dir / "THIEF1" / "Polish" / "SHORT_EN.WAV"
        res2 = run_kex_postprocess(
            raw_wav=raw2, output_wav=out2, voice="THIEF1", stem="SHORT_EN", config=self.cfg
        )
        self.assertTrue(res2.kex_verified)
        self.assertLessEqual(res2.final_duration_s, 0.040)

    def test_null_or_missing_sound_profile_keys_raise_kex_verify_error(self) -> None:
        from scripts.dub_pipeline.kex_postprocess import KexVerifyError, _apply_voice_sound_profile

        wav_path = self.root / "dummy.wav"
        _write_pcm_wav(wav_path, duration_s=0.2, sr=22050, channels=1)
        for bad_profile in (
            {},
            {"fx_chain": None},
            {"fx_chain": {}},
            {"fx_chain": {"reverb": None}},
        ):
            with self.assertRaises(KexVerifyError):
                _apply_voice_sound_profile(wav_path, bad_profile)

    def test_apply_sound_profile_validates_schema_and_bounds(self) -> None:
        import copy
        from scripts import apply_sound_profile

        valid = apply_sound_profile.BUILTIN_PRESETS["cave_v2"]
        reverb_cfg = apply_sound_profile.validate_sound_profile(valid)
        self.assertEqual(reverb_cfg["type"], "convolution_dungeon_discrete")

        for bad in (
            {},
            {"fx_chain": None},
            {"fx_chain": {"reverb": None}},
        ):
            with self.assertRaises(ValueError):
                apply_sound_profile.validate_sound_profile(bad)

        for field, bad_val in (
            ("ir_length_s", 0.0),
            ("ir_length_s", -1.0),
            ("rt60_s", 0.0),
            ("tail_s", -0.1),
            ("late_density", 1.5),
            ("early_reflections_ms", "bad"),
        ):
            broken = copy.deepcopy(valid)
            broken["fx_chain"]["reverb"][field] = bad_val
            with self.assertRaises(ValueError):
                apply_sound_profile.validate_sound_profile(broken)

    def test_apply_sound_profile_idempotent_manifest_tracking(self) -> None:
        from unittest import mock
        from scripts import apply_sound_profile

        wav_path = self.root / "local" / "snd" / "GUARD2" / "Polish" / "G2_01.WAV"
        _write_pcm_wav(wav_path, duration_s=0.500, sr=22050, channels=1)

        manifest_path = self.root / "dub_work" / "manifest.json"
        manifest_path.parent.mkdir(parents=True, exist_ok=True)
        manifest_path.write_text(
            json.dumps(
                {
                    "items": {
                        "thief.kpf:guard2/g2_01.wav": {
                            "duration_s": 0.5,
                            "postprocess": {"duration_s": 0.5},
                        }
                    }
                }
            ),
            encoding="utf-8",
        )

        with mock.patch.object(apply_sound_profile, "REPO_DIR", self.root):
            rc1 = apply_sound_profile.main(
                ["--voice", "GUARD2", "--preset", "cave_v2", "--manifest", str(manifest_path)]
            )
            self.assertEqual(rc1, 0)
            after1_bytes = wav_path.read_bytes()
            dur1, _, _, _ = apply_atempo.probe_wav(wav_path)
            self.assertAlmostEqual(dur1, 0.900, delta=0.02)

            m1 = json.loads(manifest_path.read_text(encoding="utf-8"))
            entry1 = m1["items"]["thief.kpf:guard2/g2_01.wav"]
            self.assertAlmostEqual(entry1["duration_s"], dur1, delta=0.002)
            self.assertAlmostEqual(entry1["postprocess"]["duration_s"], dur1, delta=0.002)
            self.assertEqual(entry1["sound_profile"]["preset_name"], "cave_v2")
            self.assertEqual(
                entry1["sound_profile"]["preset_hash"],
                apply_sound_profile.compute_sound_profile_hash(
                    apply_sound_profile.BUILTIN_PRESETS["cave_v2"]
                ),
            )

            # Second run without --force must NOT double-apply reverb
            rc2 = apply_sound_profile.main(
                ["--voice", "GUARD2", "--preset", "cave_v2", "--manifest", str(manifest_path)]
            )
            self.assertEqual(rc2, 0)
            self.assertEqual(wav_path.read_bytes(), after1_bytes)

            # Third run WITH --force re-applies reverb
            rc3 = apply_sound_profile.main(
                [
                    "--voice",
                    "GUARD2",
                    "--preset",
                    "cave_v2",
                    "--manifest",
                    str(manifest_path),
                    "--force",
                ]
            )
            self.assertEqual(rc3, 0)
            dur3, _, _, _ = apply_atempo.probe_wav(wav_path)
            self.assertAlmostEqual(dur3, 1.300, delta=0.02)


if __name__ == "__main__":
    unittest.main()
