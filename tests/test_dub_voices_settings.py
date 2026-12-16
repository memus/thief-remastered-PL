"""Unit tests for voice_settings resolution priority in scripts/dub_voices.py."""

import contextlib
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

import dub_voices  # noqa: E402


class TestResolveVoiceSettings(unittest.TestCase):
    """Test priority: CLI flags > voice_profiles.json > script defaults."""

    def test_script_defaults_when_voice_missing(self) -> None:
        model_id, stability, similarity = dub_voices.resolve_voice_settings({}, "UnknownVoice")
        self.assertEqual(model_id, dub_voices.DEFAULT_TTS_MODEL_ID)
        self.assertEqual(stability, dub_voices.DEFAULT_STABILITY)
        self.assertEqual(similarity, dub_voices.DEFAULT_SIMILARITY_BOOST)

    def test_script_defaults_when_profile_has_no_voice_settings(self) -> None:
        profiles = {"EYE": {"voice_id": "abc123"}}
        model_id, stability, similarity = dub_voices.resolve_voice_settings(profiles, "EYE")
        self.assertEqual(model_id, dub_voices.DEFAULT_TTS_MODEL_ID)
        self.assertEqual(stability, dub_voices.DEFAULT_STABILITY)
        self.assertEqual(similarity, dub_voices.DEFAULT_SIMILARITY_BOOST)

    def test_profile_top_level_voice_settings_including_zero_stability(self) -> None:
        profiles = {
            "Hammer2": {
                "voice_id": "v1",
                "voice_settings": {
                    "model_id": "eleven_v3",
                    "stability": 0.0,
                    "similarity_boost": 0.8,
                },
            }
        }
        model_id, stability, similarity = dub_voices.resolve_voice_settings(profiles, "Hammer2")
        self.assertEqual(model_id, "eleven_v3")
        self.assertEqual(stability, 0.0)
        self.assertEqual(similarity, 0.8)

    def test_profile_partial_voice_settings_falls_back_to_script_defaults(self) -> None:
        profiles = {
            "Cutty": {
                "voice_id": "v2",
                "voice_settings": {
                    "model_id": "eleven_v4",
                    "stability": 0.0,
                },
            }
        }
        model_id, stability, similarity = dub_voices.resolve_voice_settings(profiles, "Cutty")
        self.assertEqual(model_id, "eleven_v4")
        self.assertEqual(stability, 0.0)
        self.assertEqual(similarity, dub_voices.DEFAULT_SIMILARITY_BOOST)

    def test_profile_sound_profile_tts_fallback(self) -> None:
        profiles = {
            "Garrett": {
                "voice_id": "v3",
                "sound_profile": {
                    "tts": {
                        "model_id": "eleven_v4",
                        "voice_settings": {
                            "stability": 0.5,
                            "similarity_boost": 0.85,
                        },
                    }
                },
            }
        }
        model_id, stability, similarity = dub_voices.resolve_voice_settings(profiles, "Garrett")
        self.assertEqual(model_id, "eleven_v4")
        self.assertEqual(stability, 0.5)
        self.assertEqual(similarity, 0.85)

    def test_cli_overrides_profile_and_defaults(self) -> None:
        profiles = {
            "Hammer2": {
                "voice_id": "v1",
                "voice_settings": {
                    "model_id": "eleven_v4_turbo",
                    "stability": 0.0,
                    "similarity_boost": 0.8,
                },
            }
        }
        model_id, stability, similarity = dub_voices.resolve_voice_settings(
            profiles,
            "Hammer2",
            cli_model_id="eleven_v3",
            cli_stability=0.65,
            cli_similarity_boost=0.9,
        )
        self.assertEqual(model_id, "eleven_v3")
        self.assertEqual(stability, 0.65)
        self.assertEqual(similarity, 0.9)

    def test_partial_cli_override_preserves_other_profile_values(self) -> None:
        profiles = {
            "Hammer2": {
                "voice_id": "v1",
                "voice_settings": {
                    "model_id": "eleven_v4",
                    "stability": 0.0,
                    "similarity_boost": 0.8,
                },
            }
        }
        model_id, stability, similarity = dub_voices.resolve_voice_settings(
            profiles,
            "Hammer2",
            cli_stability=0.35,
        )
        self.assertEqual(model_id, "eleven_v4")
        self.assertEqual(stability, 0.35)
        self.assertEqual(similarity, 0.8)


class TestTagPreservation(unittest.TestCase):
    """Ensure expression tags [...] are preserved for v3/v4 models."""

    def test_bracket_tags_are_not_stripped(self) -> None:
        text = "[szeptem] Cicho bądź, Garrett! (Wzdycha)"
        result = dub_voices.apply_phonetic_rules(text, use_v3_tags=True)
        self.assertIn("[szeptem]", result)
        self.assertIn("[wzdycha]", result)
        self.assertIn("Garet", result)


class TestDryRunCliIntegration(unittest.TestCase):
    """Test dub_voices.main --dry-run uses voice_profiles.json unless overridden by CLI."""

    def _setup_workspace(self, root: Path) -> Path:
        kpf_path = root / "thief.kpf"
        with zipfile.ZipFile(kpf_path, "w") as zf:
            zf.writestr("snd/Cutty/English/CUTC0104.WAV", b"RIFF0000WAVEfmt ")

        loc_dir = root / "local" / "localization"
        loc_dir.mkdir(parents=True)
        (loc_dir / "loc_polish.txt").write_text(
            '[subtitles]\nCUTC0104 = "[wzdycha] Co za noc..."\n',
            encoding="utf-8",
        )
        (root / "reference").mkdir(parents=True)
        (root / "reference" / "loc_english.txt").write_text(
            '[subtitles]\nCUTC0104 = "What a night..."\n',
            encoding="utf-8",
        )
        dub_work = root / "dub_work"
        dub_work.mkdir(parents=True)
        (dub_work / "voice_profiles.json").write_text(
            json.dumps(
                {
                    "Cutty": {
                        "voice_id": "R4tQDJzlF2CvLjXtPg9q",
                        "voice_settings": {
                            "model_id": "eleven_v4",
                            "stability": 0.0,
                            "similarity_boost": 0.82,
                        },
                    }
                }
            ),
            encoding="utf-8",
        )
        return kpf_path

    def test_dry_run_uses_voice_profiles_settings_by_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            kpf_path = self._setup_workspace(root)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = dub_voices.main(
                    [
                        "--voice",
                        "Cutty",
                        "--repo-dir",
                        str(root),
                        "--kpf",
                        str(kpf_path),
                        "--no-deploy",
                        "--dry-run",
                    ]
                )
            out = buf.getvalue()
            self.assertEqual(rc, 0)
            self.assertIn("Model=eleven_v4", out)
            self.assertIn("Stability=0.0", out)
            self.assertIn("SimilarityBoost=0.82", out)
            self.assertIn("[wzdycha]", out)

    def test_dry_run_cli_overrides_voice_profiles_settings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            kpf_path = self._setup_workspace(root)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = dub_voices.main(
                    [
                        "--voice",
                        "Cutty",
                        "--repo-dir",
                        str(root),
                        "--kpf",
                        str(kpf_path),
                        "--no-deploy",
                        "--model-id",
                        "eleven_v3",
                        "--stability",
                        "0.4",
                        "--similarity-boost",
                        "0.91",
                        "--dry-run",
                    ]
                )
            out = buf.getvalue()
            self.assertEqual(rc, 0)
            self.assertIn("Model=eleven_v3", out)
            self.assertIn("Stability=0.4", out)
            self.assertIn("SimilarityBoost=0.91", out)


class TestMediaSubprocessTimeouts(unittest.TestCase):
    def test_dub_voices_ffmpeg_ffprobe_calls_enforce_timeout_and_stderr(self) -> None:
        import subprocess
        from unittest import mock

        recorded: list[dict] = []

        def fake_run(cmd, **kwargs):
            recorded.append({"cmd": cmd, **kwargs})
            raise subprocess.CalledProcessError(1, cmd, output="", stderr="ffprobe boom")

        with mock.patch.object(subprocess, "run", side_effect=fake_run):
            with self.assertRaises(subprocess.CalledProcessError) as ctx:
                dub_voices.probe_audio(Path("/tmp/nonexistent.wav"))
            self.assertIsNotNone(recorded[0].get("timeout"))
            self.assertIn("ffprobe boom", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
