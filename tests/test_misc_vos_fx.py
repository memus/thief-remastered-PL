#!/usr/bin/env python3
"""Unit and integration tests for MISC_VOS subprofiles, scope guard, and misc_vos_fx_v1 DSP."""

from __future__ import annotations

import copy
import hashlib
import json
import math
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

import numpy as np

from scripts import apply_atempo, apply_sound_profile
from scripts.dub_pipeline.config import PipelineConfig, lookup_sound_profile
from scripts.dub_pipeline.kex_postprocess import (
    KexVerifyError,
    _apply_voice_sound_profile,
    run_kex_postprocess,
)
from scripts.dub_pipeline.qa_engine import (
    Layer1Result,
    estimate_sound_profile_tail_s,
    evaluate_candidate,
)

REPO_DIR = Path(__file__).resolve().parent.parent
REAL_PROFILES_PATH = REPO_DIR / "dub_work" / "voice_profiles.json"
REAL_PROTOTYPES_DIR = REPO_DIR / "dub_work" / "prototypes" / "misc_vos_fx" / "prototypes"


def _write_speech_like_wav(
    path: Path,
    duration_s: float = 1.6,
    sr: int = 22050,
    channels: int = 1,
    amp: float = 0.35,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = int(round(duration_s * sr))
    t = np.arange(n, dtype=np.float64) / sr
    env = np.ones(n, dtype=np.float64)
    fade = min(n // 10, int(0.08 * sr))
    if fade > 0:
        env[:fade] = np.linspace(0.0, 1.0, fade)
        env[-fade:] = np.linspace(1.0, 0.0, fade)
    sig = amp * env * (
        0.65 * np.sin(2.0 * np.pi * 130.0 * t)
        + 0.25 * np.sin(2.0 * np.pi * 260.0 * t)
        + 0.10 * np.sin(2.0 * np.pi * 820.0 * t)
    )
    if channels > 1:
        data = np.column_stack([sig] * channels)
    else:
        data = sig
    pcm = np.clip(np.round(data * 32767.0), -32768, 32767).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def _peak_db(wav_path: Path) -> float:
    samples, _ = apply_sound_profile.read_wav_mono_f64(wav_path)
    return 20.0 * math.log10(float(np.max(np.abs(samples))) + 1e-12)


class _DummyVAD:
    def detect_speech_segments(
        self, audio_16k: np.ndarray, sample_rate: int = 16000
    ) -> list[tuple[float, float]]:
        dur = len(audio_16k) / float(sample_rate)
        return [(0.08, max(0.10, dur - 0.10))]


class _DummyWhisper:
    def transcribe(
        self,
        audio_16k: np.ndarray,
        *,
        language: str = "pl",
        initial_prompt: str | None = None,
    ) -> str:
        return "zejdź mi z oczu złodzieju bo pożałujesz"


class _DummySER:
    def predict_arousal(self, audio_16k: np.ndarray, sample_rate: int = 16000) -> float:
        return 0.55


class MiscVosFxTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.profiles_path = self.root / "dub_work" / "voice_profiles.json"
        self.manifest_path = self.root / "dub_work" / "manifest.json"
        self.dry_dir = self.root / "dub_work" / "dry" / "MISC_VOS"
        self.pl_dir = self.root / "local" / "snd" / "MISC_VOS" / "Polish"
        self.en_dir = self.root / "dub_work" / "ref" / "MISC_VOS"

        self.profiles_path.parent.mkdir(parents=True, exist_ok=True)
        real_profiles = json.loads(REAL_PROFILES_PATH.read_text(encoding="utf-8"))
        self.profiles_path.write_text(
            json.dumps({"MISC_VOS": real_profiles["MISC_VOS"], "Hammer3": real_profiles["Hammer3"]}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        self.manifest_path.write_text(
            json.dumps(
                {
                    "items": {
                        "thief.kpf:MISC_VOS/Fac001.wav": {"duration_s": 1.6, "postprocess": {"duration_s": 1.6}},
                        "thief.kpf:MISC_VOS/Gh1gold.wav": {"duration_s": 1.6, "postprocess": {"duration_s": 1.6}},
                        "thief.kpf:MISC_VOS/Hh1m0401.wav": {"duration_s": 1.6, "postprocess": {"duration_s": 1.6}},
                        "thief.kpf:MISC_VOS/STATUEMA.WAV": {"duration_s": 1.6},
                        "thief.kpf:MISC_VOS/Renthank.wav": {"duration_s": 1.6},
                    }
                },
                indent=2,
            ),
            encoding="utf-8",
        )

        for name in ("Fac001.wav", "Gh1gold.wav", "Hh1m0401.wav"):
            _write_speech_like_wav(self.dry_dir / name, duration_s=1.6)
            _write_speech_like_wav(self.pl_dir / name, duration_s=1.6)
            _write_speech_like_wav(self.en_dir / name, duration_s=1.8, amp=0.40)

        for untouched in ("STATUEMA.WAV", "STATUEME.WAV", "STATUEMF.WAV", "STATUEMW.WAV", "Renthank.wav"):
            _write_speech_like_wav(self.pl_dir / untouched, duration_s=1.5)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_real_voice_profiles_schema_and_scope(self) -> None:
        data = json.loads(REAL_PROFILES_PATH.read_text(encoding="utf-8"))
        misc = data["MISC_VOS"]
        self.assertNotIn("sound_profile", misc)
        subs = misc["subprofiles"]
        self.assertIn("misc_renthank", subs)
        self.assertNotIn("sound_profile", subs["misc_renthank"])
        for sub_key in subs:
            self.assertNotIn("STATUE", sub_key.upper())
            files = [f.upper() for f in subs[sub_key].get("files", [])]
            self.assertFalse(any(f.startswith("STATUE") for f in files))

        expected_defaults = {
            "misc_fac001": "v1_cCc_crypt_clear",
            "misc_gh1gold": "v3_deep_stone_hall",
            "misc_hh1m0401": "v2_balanced",
        }
        for sub_key, default_vid in expected_defaults.items():
            sub = subs[sub_key]
            self.assertEqual(sub["fx_preset_default"], default_vid)
            variants = sub["fx_variants"]
            self.assertEqual(len(variants), 3)
            self.assertIn(default_vid, variants)
            for vid, prof in variants.items():
                rev = apply_sound_profile.validate_sound_profile(prof)
                self.assertEqual(prof["preset_name"], vid)
                self.assertIn(
                    prof["fx_chain"]["engine"],
                    {apply_sound_profile.MISC_VOS_ENGINE, apply_sound_profile.CINEMATIC_DARK_CHAMBER_ENGINE},
                )
                self.assertGreater(rev["tail_s"], 0.0)
            apply_sound_profile.validate_sound_profile(sub["sound_profile"])
            self.assertEqual(sub["sound_profile"]["preset_name"], default_vid)

    def test_lookup_sound_profile_subprofiles_and_unmatched_stems(self) -> None:
        self.assertIsNone(lookup_sound_profile(self.profiles_path, "MISC_VOS"))
        self.assertIsNone(lookup_sound_profile(self.profiles_path, "MISC_VOS", stem=None))

        fac_prof = lookup_sound_profile(self.profiles_path, "misc_vos", stem="fac001")
        self.assertIsNotNone(fac_prof)
        self.assertEqual(fac_prof["preset_name"], "v1_cCc_crypt_clear")

        gh_prof = lookup_sound_profile(self.profiles_path, "MISC_VOS", stem="Gh1gold")
        self.assertIsNotNone(gh_prof)
        self.assertEqual(gh_prof["preset_name"], "v3_deep_stone_hall")

        hh_prof = lookup_sound_profile(self.profiles_path, "MISC_VOS", stem="HH1M0401")
        self.assertIsNotNone(hh_prof)
        self.assertEqual(hh_prof["preset_name"], "v2_balanced")

        for blocked in ("Renthank", "STATUEMA", "STATUEME", "STATUEMF", "STATUEMW", "LEFT", "RIGHT", "FAC002"):
            self.assertIsNone(
                lookup_sound_profile(self.profiles_path, "MISC_VOS", stem=blocked),
                msg=f"Expected None for {blocked}",
            )

        # Standard voice remains compatible regardless of stem
        h3 = lookup_sound_profile(self.profiles_path, "Hammer3", stem="HM3ANY")
        self.assertIsNotNone(h3)
        self.assertEqual(h3["preset_name"], "cave_v2")

    def test_scope_guard_blocks_statuem_and_renthank_even_with_preset(self) -> None:
        statue_before = (self.pl_dir / "STATUEMA.WAV").read_bytes()
        renthank_before = (self.pl_dir / "Renthank.wav").read_bytes()
        fac_before = (self.pl_dir / "Fac001.wav").read_bytes()

        with mock.patch.object(apply_sound_profile, "REPO_DIR", self.root):
            # Missing --files
            self.assertNotEqual(apply_sound_profile.main(["--voice", "MISC_VOS"]), 0)
            self.assertNotEqual(apply_sound_profile.main(["--voice", "MISC_VOS", "--preset", "cave_v2"]), 0)

            # STATUEMA blocked with and without --preset
            self.assertNotEqual(
                apply_sound_profile.main(["--voice", "MISC_VOS", "--files", "STATUEMA"]),
                0,
            )
            self.assertNotEqual(
                apply_sound_profile.main(["--voice", "MISC_VOS", "--files", "STATUEMA", "--preset", "cave_v2"]),
                0,
            )

            # Mixed valid + blocked fails upfront BEFORE touching Fac001.wav
            self.assertNotEqual(
                apply_sound_profile.main(["--voice", "MISC_VOS", "--files", "Fac001,STATUEMA", "--preset", "cave_v2"]),
                0,
            )

            # Renthank (no active sound_profile) blocked with and without --preset
            self.assertNotEqual(
                apply_sound_profile.main(["--voice", "MISC_VOS", "--files", "Renthank"]),
                0,
            )
            self.assertNotEqual(
                apply_sound_profile.main(["--voice", "MISC_VOS", "--files", "Renthank", "--preset", "cave_v2"]),
                0,
            )

            # Unknown / out-of-scope stems blocked
            self.assertNotEqual(
                apply_sound_profile.main(["--voice", "MISC_VOS", "--files", "FAC002"]),
                0,
            )

        self.assertEqual((self.pl_dir / "STATUEMA.WAV").read_bytes(), statue_before)
        self.assertEqual((self.pl_dir / "Renthank.wav").read_bytes(), renthank_before)
        self.assertEqual((self.pl_dir / "Fac001.wav").read_bytes(), fac_before)

    def test_validate_sound_profile_bounds(self) -> None:
        real_profiles = json.loads(REAL_PROFILES_PATH.read_text(encoding="utf-8"))
        base = real_profiles["MISC_VOS"]["subprofiles"]["misc_fac001"]["sound_profile"]
        apply_sound_profile.validate_sound_profile(base)

        invalid_mutations = [
            ("pitch", "semitones", -13.0),
            ("pitch", "semitones", 12.5),
            ("pitch", "varispeed", 0.4),
            ("pitch", "varispeed", 1.6),
            ("pitch", "formant", "bogus"),
            ("mod", "wet_mix", -0.1),
            ("mod", "voice_blend", 1.2),
            ("mod", "reverb_blend", float("nan")),
            ("pre_echo", "len_s", 0.0),
            ("pre_echo", "len_s", 11.0),
            ("pre_echo", "decay_s", 0.0),
            ("pre_echo", "gain", -0.1),
            ("pre_echo", "onset_window_s", 0.0),
            ("pre_echo", "seed", True),
            ("post_echo", "taps_ms_gain", [[-10.0, 0.2]]),
            ("post_echo", "taps_ms_gain", [[100.0, -0.2]]),
            ("post_echo", "duck_strength", 1.5),
            ("reverb", "wet_scale", -0.2),
            ("reverb", "duck_strength", 1.1),
            ("loudness", "max_peak_db", 0.0),
            ("loudness", "max_peak_db", -35.0),
        ]
        for section, key, bad_val in invalid_mutations:
            broken = copy.deepcopy(base)
            broken["fx_chain"][section][key] = bad_val
            with self.assertRaises(ValueError, msg=f"Expected ValueError for {section}.{key}={bad_val!r}"):
                apply_sound_profile.validate_sound_profile(broken)

    def test_variant_flag_and_idempotency_from_dry_backup(self) -> None:
        profiles_before = self.profiles_path.read_text(encoding="utf-8")
        statue_before = (self.pl_dir / "STATUEMA.WAV").read_bytes()

        with mock.patch.object(apply_sound_profile, "REPO_DIR", self.root):
            # Render v1 variant without mutating voice_profiles.json
            rc1 = apply_sound_profile.main(
                ["--voice", "MISC_VOS", "--files", "Fac001", "--variant", "v1_cCc_crypt_clear"]
            )
            self.assertEqual(rc1, 0)
            v1_bytes = (self.pl_dir / "Fac001.wav").read_bytes()
            self.assertEqual(self.profiles_path.read_text(encoding="utf-8"), profiles_before)

            m1 = json.loads(self.manifest_path.read_text(encoding="utf-8"))
            self.assertEqual(
                m1["items"]["thief.kpf:MISC_VOS/Fac001.wav"]["sound_profile"]["preset_name"],
                "v1_cCc_crypt_clear",
            )

            # Switch to v2 variant (renders cleanly from dry_dir, not stacked onto v1!)
            rc2 = apply_sound_profile.main(
                ["--voice", "MISC_VOS", "--files", "Fac001", "--variant", "v2_ghost_hall_cCc"]
            )
            self.assertEqual(rc2, 0)
            v2_bytes_a = (self.pl_dir / "Fac001.wav").read_bytes()
            self.assertNotEqual(v1_bytes, v2_bytes_a)

            # Re-running with --force from dry_dir produces byte-for-byte identical output
            rc3 = apply_sound_profile.main(
                ["--voice", "MISC_VOS", "--files", "Fac001", "--variant", "v2_ghost_hall_cCc", "--force"]
            )
            self.assertEqual(rc3, 0)
            v2_bytes_b = (self.pl_dir / "Fac001.wav").read_bytes()
            self.assertEqual(v2_bytes_a, v2_bytes_b)

            # Invalid variant rejected cleanly
            self.assertNotEqual(
                apply_sound_profile.main(
                    ["--voice", "MISC_VOS", "--files", "Fac001", "--variant", "nonexistent"]
                ),
                0,
            )

        self.assertEqual((self.pl_dir / "STATUEMA.WAV").read_bytes(), statue_before)

    def test_render_profile_to_wav_all_variants_and_in_place(self) -> None:
        real_profiles = json.loads(REAL_PROFILES_PATH.read_text(encoding="utf-8"))
        subs = real_profiles["MISC_VOS"]["subprofiles"]
        for sub_key in ("misc_fac001", "misc_gh1gold", "misc_hh1m0401"):
            stem = Path(subs[sub_key]["files"][0]).stem
            dry_src = self.dry_dir / f"{stem}.wav"
            en_src = self.en_dir / f"{stem}.wav"
            for vid, prof in subs[sub_key]["fx_variants"].items():
                out_wav = self.root / "rendered" / f"{stem}_{vid}.wav"
                apply_sound_profile.render_profile_to_wav(dry_src, out_wav, prof, en_ref=en_src)
                dur, codec, sr, ch = apply_atempo.probe_wav(out_wav)
                self.assertTrue(apply_atempo.is_valid_kex_format(codec, sr, ch))
                self.assertGreater(dur, 1.5)
                self.assertLessEqual(_peak_db(out_wav), -0.49)

        # In-place render (src_dry == dst_wav) with non-22050 stereo en_ref works via ffmpeg fallback
        non_kex_en = self.root / "en_stereo.wav"
        _write_speech_like_wav(non_kex_en, duration_s=1.7, sr=44100, channels=2, amp=0.4)
        inplace_wav = self.root / "inplace.wav"
        inplace_wav.write_bytes((self.dry_dir / "Gh1gold.wav").read_bytes())
        apply_sound_profile.render_profile_to_wav(
            inplace_wav,
            inplace_wav,
            subs["misc_gh1gold"]["sound_profile"],
            en_ref=non_kex_en,
        )
        _, codec, sr, ch = apply_atempo.probe_wav(inplace_wav)
        self.assertTrue(apply_atempo.is_valid_kex_format(codec, sr, ch))
        self.assertLessEqual(_peak_db(inplace_wav), -0.49)

    def test_kex_postprocess_and_qa_engine_subprofile_integration(self) -> None:
        cfg = PipelineConfig.from_env(repo_dir=self.root)
        cfg.sync_policy_path.write_text(json.dumps({"must_sync": []}), encoding="utf-8")
        cfg.tts_lexicon_path.write_text(json.dumps({"schema_version": 1, "entries": []}), encoding="utf-8")

        # 2-arg compatibility of _apply_voice_sound_profile preserved
        bad_wav = self.root / "bad.wav"
        _write_speech_like_wav(bad_wav, duration_s=0.3)
        with self.assertRaises(KexVerifyError):
            _apply_voice_sound_profile(bad_wav, {})

        # kex_postprocess applies misc_vos_fx_v1 for Fac001 (with auto-found EN in dub_work/src)
        en_src_dir = cfg.dub_work_dir / "src" / "MISC_VOS"
        _write_speech_like_wav(en_src_dir / "Fac001.wav", duration_s=1.8, sr=44100, channels=2, amp=0.42)
        out_fac = self.root / "kex_out" / "Fac001.wav"
        res_fac = run_kex_postprocess(
            raw_wav=self.dry_dir / "Fac001.wav",
            output_wav=out_fac,
            voice="MISC_VOS",
            stem="Fac001",
            config=cfg,
        )
        self.assertTrue(res_fac.kex_verified)
        self.assertEqual(res_fac.applied_sound_profile, "v1_cCc_crypt_clear")
        _, codec, sr, ch = apply_atempo.probe_wav(out_fac)
        self.assertTrue(apply_atempo.is_valid_kex_format(codec, sr, ch))
        self.assertLessEqual(_peak_db(out_fac), -0.49)

        # STATUEMA and Renthank receive NO sound_profile in kex_postprocess
        for untreated in ("STATUEMA", "Renthank"):
            out_u = self.root / "kex_out" / f"{untreated}.wav"
            res_u = run_kex_postprocess(
                raw_wav=self.pl_dir / f"{untreated}.WAV" if untreated == "STATUEMA" else self.pl_dir / f"{untreated}.wav",
                output_wav=out_u,
                voice="MISC_VOS",
                stem=untreated,
                config=cfg,
            )
            self.assertTrue(res_u.kex_verified)
            self.assertIsNone(res_u.applied_sound_profile)

        # qa_engine stem-aware tail estimation
        self.assertAlmostEqual(
            estimate_sound_profile_tail_s(self.profiles_path, "MISC_VOS", stem="Fac001"),
            0.95,
            delta=1e-6,
        )
        self.assertAlmostEqual(
            estimate_sound_profile_tail_s(self.profiles_path, "MISC_VOS", stem="Gh1gold"),
            2.0,
            delta=1e-6,
        )
        self.assertAlmostEqual(
            estimate_sound_profile_tail_s(self.profiles_path, "MISC_VOS", stem="Hh1m0401"),
            0.80,
            delta=1e-6,
        )
        self.assertEqual(estimate_sound_profile_tail_s(self.profiles_path, "MISC_VOS", stem="STATUEMA"), 0.0)
        self.assertEqual(estimate_sound_profile_tail_s(self.profiles_path, "MISC_VOS", stem="Renthank"), 0.0)

        qa_res = evaluate_candidate(
            candidate_id="cand_01",
            wav_path=self.dry_dir / "Fac001.wav",
            expected_text="Zejdź mi z oczu, złodzieju, bo pożałujesz.",
            voice="MISC_VOS",
            stem="Fac001",
            config=cfg,
            en_wav_path=self.en_dir / "Fac001.wav",
            vad_backend=_DummyVAD(),
            whisper_backend=_DummyWhisper(),
            ser_backend=_DummySER(),
        )
        self.assertTrue(qa_res.passed)
        # predicted_dur = 1.6 + 0.95 = 2.55 vs en 1.8 -> ratio ~ 1.417
        self.assertAlmostEqual(qa_res.duration_ratio, (1.6 + 0.95) / 1.8, delta=0.05)

    def test_final_production_wavs_exist_and_meet_kex_and_peak_standards(self) -> None:
        data = json.loads(REAL_PROFILES_PATH.read_text(encoding="utf-8"))
        subs = data["MISC_VOS"]["subprofiles"]
        for sub_key in ("misc_fac001", "misc_gh1gold", "misc_hh1m0401"):
            fname = subs[sub_key]["files"][0]
            dry_p = REPO_DIR / "dub_work" / "dry" / "MISC_VOS" / fname
            prod_p = REPO_DIR / "local" / "snd" / "MISC_VOS" / "Polish" / fname
            self.assertTrue(dry_p.is_file(), msg=f"Missing dry WAV {dry_p}")
            self.assertTrue(prod_p.is_file(), msg=f"Missing production WAV {prod_p}")
            _, codec, sr, ch = apply_atempo.probe_wav(prod_p)
            self.assertTrue(apply_atempo.is_valid_kex_format(codec, sr, ch))
            self.assertLessEqual(_peak_db(prod_p), -0.49, msg=f"Peak too high in {prod_p}")

    def test_cli_subprocess_entrypoint_and_dry_run(self) -> None:
        help_proc = subprocess.run(
            [sys.executable, "./scripts/apply_sound_profile.py", "--help"],
            cwd=REPO_DIR,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(help_proc.returncode, 0, msg=help_proc.stderr)
        self.assertIn("--voice", help_proc.stdout)
        self.assertIn("--variant", help_proc.stdout)

        dry_proc = subprocess.run(
            [
                sys.executable,
                "./scripts/apply_sound_profile.py",
                "--voice",
                "MISC_VOS",
                "--files",
                "Fac001,Gh1gold,Hh1m0401",
                "--profiles",
                str(self.profiles_path),
                "--manifest",
                str(self.manifest_path),
                "--dry-dir",
                str(self.dry_dir),
                "--dry-run",
            ],
            cwd=REPO_DIR,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(dry_proc.returncode, 0, msg=dry_proc.stderr)
        self.assertIn("checked 3 WAV files", dry_proc.stdout)

        blocked_proc = subprocess.run(
            [
                sys.executable,
                "./scripts/apply_sound_profile.py",
                "--voice",
                "MISC_VOS",
                "--files",
                "STATUEMA",
                "--profiles",
                str(self.profiles_path),
                "--manifest",
                str(self.manifest_path),
                "--dry-run",
            ],
            cwd=REPO_DIR,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(blocked_proc.returncode, 0)
        self.assertIn("Scope guard", blocked_proc.stderr)

    def test_voice_layers_validation_and_render(self) -> None:
        real_profiles = json.loads(REAL_PROFILES_PATH.read_text(encoding="utf-8"))
        # Use a misc_vos_fx_v1 profile with synthetic voice_layers to keep the voice_layers contract tested
        layered_prof = copy.deepcopy(real_profiles["MISC_VOS"]["subprofiles"]["misc_fac001"]["sound_profile"])
        layered_prof["fx_chain"]["voice_layers"] = [
            {"delay_ms": 26.0, "semitones": -0.45, "formant": "preserved", "gain": 0.6}
        ]
        apply_sound_profile.validate_sound_profile(layered_prof)

        # Reject non-list voice_layers and non-dict items
        bad_list = copy.deepcopy(layered_prof)
        bad_list["fx_chain"]["voice_layers"] = "invalid"
        with self.assertRaises(ValueError):
            apply_sound_profile.validate_sound_profile(bad_list)

        bad_item = copy.deepcopy(layered_prof)
        bad_item["fx_chain"]["voice_layers"] = ["invalid"]
        with self.assertRaises(ValueError):
            apply_sound_profile.validate_sound_profile(bad_item)

        invalid_layer_cases = [
            ("delay_ms", -1.0),
            ("delay_ms", 1001.0),
            ("semitones", -13.0),
            ("semitones", 12.5),
            ("formant", "bogus"),
            ("gain", -0.1),
            ("hp_hz", -10.0),
            ("lp_hz", -10.0),
        ]
        for key, bad_val in invalid_layer_cases:
            broken = copy.deepcopy(layered_prof)
            broken["fx_chain"]["voice_layers"][0][key] = bad_val
            with self.assertRaises(ValueError, msg=f"Expected ValueError for voice_layers[0].{key}={bad_val!r}"):
                apply_sound_profile.validate_sound_profile(broken)

        out_wav = self.root / "rendered" / "gh_layered.wav"
        apply_sound_profile.render_profile_to_wav(
            self.dry_dir / "Gh1gold.wav",
            out_wav,
            layered_prof,
            en_ref=self.en_dir / "Gh1gold.wav",
        )
        dur, codec, sr, ch = apply_atempo.probe_wav(out_wav)
        self.assertTrue(apply_atempo.is_valid_kex_format(codec, sr, ch))
        self.assertGreater(dur, 1.6)
        self.assertLessEqual(_peak_db(out_wav), -0.49)

    def test_cinematic_dark_chamber_determinism_true_peak_and_mono_phase(self) -> None:
        real_profiles = json.loads(REAL_PROFILES_PATH.read_text(encoding="utf-8"))
        gh_prof = copy.deepcopy(real_profiles["MISC_VOS"]["subprofiles"]["misc_gh1gold"]["sound_profile"])
        self.assertEqual(gh_prof["fx_chain"]["engine"], apply_sound_profile.CINEMATIC_DARK_CHAMBER_ENGINE)
        apply_sound_profile.validate_sound_profile(gh_prof)

        out_a = self.root / "rendered" / "dc_a.wav"
        out_b = self.root / "rendered" / "dc_b.wav"
        apply_sound_profile.render_profile_to_wav(self.dry_dir / "Gh1gold.wav", out_a, gh_prof)
        apply_sound_profile.render_profile_to_wav(self.dry_dir / "Gh1gold.wav", out_b, gh_prof)

        # Deterministic byte-for-byte output
        self.assertEqual(out_a.read_bytes(), out_b.read_bytes())

        dur, codec, sr, ch = apply_atempo.probe_wav(out_a)
        self.assertTrue(apply_atempo.is_valid_kex_format(codec, sr, ch))
        self.assertGreater(dur, 1.6)

        samples, out_sr = apply_sound_profile.read_wav_mono_f64(out_a)
        tp_db = apply_sound_profile._measure_true_peak_db(samples, oversample=4)
        self.assertLessEqual(tp_db, -0.95)

        # Verify stereo-to-mono reverb summation has no severe phase cancellation
        dry_samples, dry_sr = apply_sound_profile.read_wav_mono_f64(self.dry_dir / "Gh1gold.wav")
        padded = np.pad(dry_samples, (0, int(round(1.8 * dry_sr))))
        _, mono_ratio = apply_sound_profile._build_dark_chamber_wet_mono(
            padded, gh_prof["fx_chain"]["reverb"], dry_sr, dry_active_len=len(dry_samples)
        )
        self.assertGreater(mono_ratio, 0.55)


if __name__ == "__main__":
    unittest.main()
