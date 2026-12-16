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

    def test_case_insensitive_voice_profile_lookup(self) -> None:
        profiles = {
            "cutty": {
                "voice_id": "v_ci",
                "voice_settings": {
                    "model_id": "eleven_v4",
                    "stability": 0.25,
                    "similarity_boost": 0.77,
                },
            }
        }
        model_id, stability, similarity = dub_voices.resolve_voice_settings(profiles, "CUTTY")
        self.assertEqual(model_id, "eleven_v4")
        self.assertEqual(stability, 0.25)
        self.assertEqual(similarity, 0.77)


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

    def test_missing_polish_line_for_verbal_english_stem_is_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            kpf_path = root / "thief.kpf"
            with zipfile.ZipFile(kpf_path, "w") as zf:
                zf.writestr("snd/Cutty/English/CUTC0104.WAV", b"RIFF0000WAVEfmt ")
                zf.writestr("snd/Cutty/English/CUTC0105.WAV", b"RIFF0000WAVEfmt ")

            loc_dir = root / "local" / "localization"
            loc_dir.mkdir(parents=True)
            (loc_dir / "loc_polish.txt").write_text(
                '[subtitles]\nCUTC0104 = "Co za noc..."\n',
                encoding="utf-8",
            )
            (root / "reference").mkdir(parents=True)
            (root / "reference" / "loc_english.txt").write_text(
                '[subtitles]\nCUTC0104 = "What a night..."\nCUTC0105 = "Who goes there?"\n',
                encoding="utf-8",
            )
            dub_work = root / "dub_work"
            dub_work.mkdir(parents=True)
            (dub_work / "voice_profiles.json").write_text("{}", encoding="utf-8")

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
                        "--extract-only",
                    ]
                )
            self.assertEqual(rc, 0)
            manifest = json.loads((dub_work / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(
                manifest["items"]["thief.kpf:Cutty/CUTC0105.WAV"]["status"],
                "skipped_missing_pl",
            )

    def test_empty_text_tts_and_flat_empty_override_are_skipped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            kpf_path = root / "thief.kpf"
            with zipfile.ZipFile(kpf_path, "w") as zf:
                zf.writestr("snd/Cutty/English/CUTC0104.WAV", b"RIFF0000WAVEfmt ")
                zf.writestr("snd/Cutty/English/CUTC0105.WAV", b"RIFF0000WAVEfmt ")

            loc_dir = root / "local" / "localization"
            loc_dir.mkdir(parents=True)
            (loc_dir / "loc_polish.txt").write_text(
                '[subtitles]\nCUTC0104 = "Linia 1"\nCUTC0105 = "Linia 2"\n',
                encoding="utf-8",
            )
            (root / "reference").mkdir(parents=True)
            (root / "reference" / "loc_english.txt").write_text(
                '[subtitles]\nCUTC0104 = "Line 1"\nCUTC0105 = "Line 2"\n',
                encoding="utf-8",
            )
            dub_work = root / "dub_work"
            dub_work.mkdir(parents=True)
            (dub_work / "voice_profiles.json").write_text("{}", encoding="utf-8")

            structured_ov = dub_work / "overrides_structured.json"
            structured_ov.write_text(
                json.dumps({"items": {"CUTC0104": {"text_tts": ""}, "CUTC0105": {"text_tts": "Nowa"}}}),
                encoding="utf-8",
            )
            text_map, skipped, _ = dub_voices.load_overrides(structured_ov)
            self.assertIn("CUTC0104", skipped)
            self.assertNotIn("CUTC0104", text_map)
            self.assertEqual(text_map["CUTC0105"], "Nowa")

            flat_ov = dub_work / "overrides_flat.json"
            flat_ov.write_text(json.dumps({"CUTC0104": "", "CUTC0105": "Nowa"}), encoding="utf-8")
            text_map_f, skipped_f, _ = dub_voices.load_overrides(flat_ov)
            self.assertIn("CUTC0104", skipped_f)
            self.assertNotIn("CUTC0104", text_map_f)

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
                        "--overrides",
                        str(structured_ov),
                        "--no-deploy",
                        "--dry-run",
                    ]
                )
            out = buf.getvalue()
            self.assertEqual(rc, 0)
            self.assertIn("ToProcess=1", out)
            self.assertNotIn("CUTC0104.WAV", out)

    def test_clone_only_merges_into_existing_profile_case_insensitively(self) -> None:
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            kpf_path = root / "thief.kpf"
            with zipfile.ZipFile(kpf_path, "w") as zf:
                zf.writestr("snd/Cutty/English/CUTC0104.WAV", b"RIFF0000WAVEfmt ")

            (root / "local" / "localization").mkdir(parents=True)
            (root / "local" / "localization" / "loc_polish.txt").write_text("", encoding="utf-8")
            (root / "reference").mkdir(parents=True)
            (root / "reference" / "loc_english.txt").write_text("", encoding="utf-8")
            dub_work = root / "dub_work"
            dub_work.mkdir(parents=True)
            profiles_path = dub_work / "voice_profiles.json"
            profiles_path.write_text(
                json.dumps(
                    {
                        "cutty": {
                            "voice_settings": {"model_id": "eleven_v4", "stability": 0.3},
                            "sound_profile": {"preset": "cave_v2"},
                        }
                    }
                ),
                encoding="utf-8",
            )

            with (
                mock.patch.object(dub_voices, "load_api_key", return_value="test-key"),
                mock.patch.object(dub_voices, "probe_audio", return_value={"duration": 2.5}),
                mock.patch.object(dub_voices, "elevenlabs_clone_voice", return_value="cloned_v1"),
            ):
                rc = dub_voices.main(
                    [
                        "--voice",
                        "Cutty",
                        "--repo-dir",
                        str(root),
                        "--kpf",
                        str(kpf_path),
                        "--no-deploy",
                        "--clone-only",
                    ]
                )
            self.assertEqual(rc, 0)
            saved = json.loads(profiles_path.read_text(encoding="utf-8"))
            self.assertIn("cutty", saved)
            self.assertNotIn("Cutty", saved)
            self.assertEqual(saved["cutty"]["voice_id"], "cloned_v1")
            self.assertEqual(saved["cutty"]["voice_settings"]["model_id"], "eleven_v4")
            self.assertEqual(saved["cutty"]["sound_profile"]["preset"], "cave_v2")
            self.assertEqual(saved["cutty"]["cloned_from"], ["CUTC0104.WAV"])


class TestPostprocessAudioSafety(unittest.TestCase):
    """Test atomic output and try/finally cleanup in dub_voices.postprocess_audio."""

    def test_postprocess_cleans_trimmed_wav_on_failure_and_preserves_existing_out(self) -> None:
        import subprocess
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw_wav = root / "raw.wav"
            raw_wav.write_bytes(b"RIFF0000WAVEfmt ")
            out_wav = root / "out" / "LINE01.WAV"
            out_wav.parent.mkdir(parents=True)
            out_wav.write_bytes(b"ORIGINAL_WAV")

            call_count = 0

            def fake_run(cmd, **kwargs):
                nonlocal call_count
                call_count += 1
                if call_count == 1:
                    # First ffmpeg call creates tmp_trimmed
                    Path(cmd[-1]).write_bytes(b"TRIMMED")
                    return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
                raise subprocess.CalledProcessError(1, cmd)

            with (
                mock.patch.object(dub_voices.subprocess, "run", side_effect=fake_run),
                mock.patch.object(dub_voices, "detect_volume", return_value=(-20.0, -2.0)),
            ):
                with self.assertRaises(subprocess.CalledProcessError):
                    dub_voices.postprocess_audio(raw_wav, out_wav, -20.0)

            self.assertEqual(out_wav.read_bytes(), b"ORIGINAL_WAV")
            leftover = [p.name for p in out_wav.parent.iterdir() if p.name != "LINE01.WAV"]
            self.assertEqual(leftover, [])

    def test_postprocess_writes_output_atomically_via_os_replace(self) -> None:
        import subprocess
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            raw_wav = root / "raw.wav"
            raw_wav.write_bytes(b"RIFF0000WAVEfmt ")
            out_wav = root / "out" / "LINE01.WAV"

            def fake_run(cmd, **kwargs):
                Path(cmd[-1]).write_bytes(b"WAVDATA")
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

            with (
                mock.patch.object(dub_voices.subprocess, "run", side_effect=fake_run),
                mock.patch.object(dub_voices, "detect_volume", return_value=(-20.0, -2.0)),
                mock.patch.object(
                    dub_voices,
                    "probe_audio",
                    return_value={"duration": 1.0, "codec": "pcm_s16le", "sample_rate": 22050, "channels": 1},
                ),
                mock.patch.object(dub_voices.os, "replace", wraps=dub_voices.os.replace) as replace_spy,
            ):
                dub_voices.postprocess_audio(raw_wav, out_wav, -20.0)

            self.assertTrue(replace_spy.called)
            self.assertTrue(out_wav.exists())
            leftover = [p.name for p in out_wav.parent.iterdir() if p.name != "LINE01.WAV"]
            self.assertEqual(leftover, [])


class TestHttpRetryAndClone(unittest.TestCase):
    """Test urlopen_with_retry (408, Retry-After) and elevenlabs_clone_voice."""

    def test_urlopen_with_retry_retries_408_and_respects_retry_after(self) -> None:
        import urllib.error
        from email.message import Message
        from unittest import mock

        headers_429 = Message()
        headers_429["Retry-After"] = "3.5"

        err_408 = urllib.error.HTTPError("https://api.example/x", 408, "Timeout", Message(), None)
        err_429 = urllib.error.HTTPError("https://api.example/x", 429, "Too Many", headers_429, None)

        class FakeResp:
            def __init__(self, body: bytes) -> None:
                self._body = body

            def read(self) -> bytes:
                return self._body

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

        sleep_calls: list[float] = []
        with (
            mock.patch.object(
                dub_voices.urllib.request,
                "urlopen",
                side_effect=[err_408, err_429, FakeResp(b'{"ok": true}')],
            ),
            mock.patch.object(dub_voices.time, "sleep", side_effect=sleep_calls.append),
        ):
            res = dub_voices.urlopen_with_retry("https://api.example/x", b"{}", {})

        self.assertEqual(res, b'{"ok": true}')
        self.assertEqual(sleep_calls, [2.0, 3.5])

    def test_elevenlabs_clone_voice_routes_through_urlopen_with_retry(self) -> None:
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "sample.wav"
            sample.write_bytes(b"RIFF0000WAVEfmt ")

            with mock.patch.object(
                dub_voices,
                "urlopen_with_retry",
                return_value=b'{"voice_id": "voice_abc"}',
            ) as retry_mock:
                vid = dub_voices.elevenlabs_clone_voice("api-k", "ThiefPL_Cutty", [sample], "desc")

            self.assertEqual(vid, "voice_abc")
            self.assertEqual(retry_mock.call_count, 1)


class TestDetectVolumeAndRawIndex(unittest.TestCase):
    """Test detect_volume explicit error on regex miss and O(N) raw_dir indexing."""

    def test_detect_volume_raises_on_missing_volumedetect_output(self) -> None:
        import subprocess
        from unittest import mock

        with mock.patch.object(
            dub_voices.subprocess,
            "run",
            return_value=subprocess.CompletedProcess(["ffmpeg"], 0, stdout="", stderr="no volume info here"),
        ):
            with self.assertRaises(ValueError):
                dub_voices.detect_volume(Path("dummy.wav"))

    def test_build_raw_audio_index_and_find_raw_audio(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            raw_dir = Path(tmp)
            (raw_dir / "cutc0104.mp3").write_bytes(b"mp3")
            (raw_dir / "CUTC0105.WAV").write_bytes(b"wav")
            (raw_dir / "notes.txt").write_text("ignore", encoding="utf-8")

            index = dub_voices.build_raw_audio_index(raw_dir)
            self.assertEqual(set(index.keys()), {"CUTC0104", "CUTC0105"})
            self.assertEqual(
                dub_voices.find_raw_audio(raw_dir, "CUTC0104", index=index),
                raw_dir / "cutc0104.mp3",
            )
            self.assertIsNone(dub_voices.find_raw_audio(raw_dir, "MISSING", index=index))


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
