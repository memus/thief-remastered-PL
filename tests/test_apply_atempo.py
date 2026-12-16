#!/usr/bin/env python3
"""Unit tests for scripts/apply_atempo.py (sync_limit_s and EN fallback)."""

from __future__ import annotations

import json
import wave
from pathlib import Path

import numpy as np
import pytest

from scripts import apply_atempo


def _write_kex_wav(path: Path, duration_s: float, sr: int = 22050) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    n_samples = int(round(duration_s * sr))
    t = np.arange(n_samples, dtype=np.float64) / sr
    samples = 0.25 * np.sin(2.0 * np.pi * 220.0 * t)
    pcm = np.clip(np.round(samples * 32767.0), -32768, 32767).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def test_load_must_sync_limits_and_backward_compat_set(tmp_path: Path) -> None:
    policy_path = tmp_path / "sync_policy.json"
    policy_path.write_text(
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
                    },
                    {
                        "voice": "Hammer3",
                        "stem": "hm3sync",
                    },
                ]
            }
        ),
        encoding="utf-8",
    )

    limits = apply_atempo.load_must_sync_limits(policy_path)
    assert limits == {
        ("thief1", "TH106100"): 2.208,
        ("hammer3", "HM3SYNC"): None,
    }
    assert apply_atempo.load_must_sync_set(policy_path) == {
        ("thief1", "TH106100"),
        ("hammer3", "HM3SYNC"),
    }


def test_pl_between_en_and_de_limit_skips_atempo_and_passes_verify(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(apply_atempo, "REPO_DIR", tmp_path)
    en_wav = tmp_path / "dub_work" / "src" / "THIEF1" / "TH106100.WAV"
    pl_wav = tmp_path / "local" / "snd" / "THIEF1" / "Polish" / "TH106100.WAV"
    _write_kex_wav(en_wav, 1.732)
    _write_kex_wav(pl_wav, 2.000)

    limits = {("thief1", "TH106100"): 2.208}
    langs = {("thief1", "TH106100"): "DE"}

    stats_verify = apply_atempo.process_voice(
        voice="THIEF1",
        must_sync_set=set(limits),
        must_sync_limits=limits,
        must_sync_langs=langs,
        wanted_stems=None,
        dry_run=False,
        verify_only=True,
    )
    assert stats_verify is not None
    assert stats_verify.ok == 1
    assert stats_verify.must_sync_over == 0
    assert stats_verify.fixed == 0

    stats_run = apply_atempo.process_voice(
        voice="THIEF1",
        must_sync_set=set(limits),
        must_sync_limits=limits,
        must_sync_langs=langs,
        wanted_stems=None,
        dry_run=False,
        verify_only=False,
    )
    assert stats_run is not None
    assert stats_run.ok == 1
    assert stats_run.fixed == 0
    dur_after, _, _, _ = apply_atempo.probe_wav(pl_wav)
    assert dur_after == pytest.approx(2.000, abs=0.01)


def test_pl_over_sync_limit_reports_limit_and_speeds_up_to_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(apply_atempo, "REPO_DIR", tmp_path)
    en_wav = tmp_path / "dub_work" / "src" / "THIEF1" / "TH106100.WAV"
    pl_wav = tmp_path / "local" / "snd" / "THIEF1" / "Polish" / "TH106100.WAV"
    _write_kex_wav(en_wav, 1.732)
    _write_kex_wav(pl_wav, 2.600)

    limits = {("thief1", "TH106100"): 2.208}
    langs = {("thief1", "TH106100"): "DE"}

    stats_verify = apply_atempo.process_voice(
        voice="THIEF1",
        must_sync_set=set(limits),
        must_sync_limits=limits,
        must_sync_langs=langs,
        wanted_stems=None,
        dry_run=False,
        verify_only=True,
    )
    captured = capsys.readouterr()
    assert stats_verify is not None
    assert stats_verify.must_sync_over == 1
    assert "LIMIT=2.208s (DE)" in captured.err

    stats_dry = apply_atempo.process_voice(
        voice="THIEF1",
        must_sync_set=set(limits),
        must_sync_limits=limits,
        must_sync_langs=langs,
        wanted_stems=None,
        dry_run=True,
        verify_only=False,
    )
    captured_dry = capsys.readouterr()
    assert stats_dry is not None
    assert stats_dry.fixed == 1
    assert "LIMIT=2.208s (DE)" in captured_dry.out

    stats_run = apply_atempo.process_voice(
        voice="THIEF1",
        must_sync_set=set(limits),
        must_sync_limits=limits,
        must_sync_langs=langs,
        wanted_stems=None,
        dry_run=False,
        verify_only=False,
    )
    assert stats_run is not None
    assert stats_run.fixed == 1
    assert stats_run.must_sync_over == 0
    dur_after, _, _, _ = apply_atempo.probe_wav(pl_wav)
    assert dur_after <= 2.208
    # Sped up toward 2.208s (DE), not down to 1.732s (EN)
    assert dur_after > 1.90


def test_must_sync_without_sync_limit_falls_back_to_en_duration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(apply_atempo, "REPO_DIR", tmp_path)
    en_wav = tmp_path / "dub_work" / "src" / "Hammer3" / "HM3SYNC.WAV"
    pl_wav = tmp_path / "local" / "snd" / "Hammer3" / "Polish" / "HM3SYNC.WAV"
    _write_kex_wav(en_wav, 1.500)
    _write_kex_wav(pl_wav, 2.000)

    limits = {("hammer3", "HM3SYNC"): None}

    stats_run = apply_atempo.process_voice(
        voice="Hammer3",
        must_sync_set=set(limits),
        must_sync_limits=limits,
        wanted_stems=None,
        dry_run=False,
        verify_only=False,
    )
    assert stats_run is not None
    assert stats_run.fixed == 1
    assert stats_run.must_sync_over == 0
    dur_after, _, _, _ = apply_atempo.probe_wav(pl_wav)
    assert dur_after <= 1.500


def test_compute_atempo_target_and_factor_under_50ms() -> None:
    target_dur, factor = apply_atempo.compute_atempo_target_and_factor(0.100, 0.040)
    assert 0.0 < target_dur < 0.040
    assert factor > 2.5


def test_update_manifest_matches_thief_and_thief_ttm_kpf(tmp_path: Path) -> None:
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "items": {
                    "thief.kpf:guard1/g1_01.wav": {
                        "duration_s": 2.0,
                        "postprocess": {"duration_s": 2.0},
                    },
                    "thief-ttm.kpf:guard1/g1_02.wav": {
                        "duration_s": 2.5,
                        "postprocess": {"duration_s": 2.5},
                    },
                }
            }
        ),
        encoding="utf-8",
    )
    updated = apply_atempo.update_manifest(
        manifest_path,
        "Guard1",
        {"g1_01.wav": (1.5, 1.3333), "g1_02.wav": (1.8, 1.3889)},
    )
    assert updated == 2
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert data["items"]["thief.kpf:guard1/g1_01.wav"]["duration_s"] == 1.5
    assert data["items"]["thief-ttm.kpf:guard1/g1_02.wav"]["duration_s"] == 1.8
    assert data["items"]["thief-ttm.kpf:guard1/g1_02.wav"]["atempo_factor"] == 1.3889
    assert data["items"]["thief-ttm.kpf:guard1/g1_02.wav"]["postprocess"]["duration_s"] == 1.8


def test_process_voice_handles_malformed_ffprobe_stream_per_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(apply_atempo, "REPO_DIR", tmp_path)
    pl_dir = tmp_path / "local" / "snd" / "Guard1" / "Polish"
    bad_wav = pl_dir / "AA_BAD.WAV"
    good_wav = pl_dir / "BB_GOOD.WAV"
    _write_kex_wav(good_wav, 0.5)
    bad_wav.parent.mkdir(parents=True, exist_ok=True)
    bad_wav.write_bytes(b"not-a-valid-wav")

    stats = apply_atempo.process_voice(
        voice="Guard1",
        must_sync_set=set(),
        wanted_stems=None,
        dry_run=True,
        verify_only=False,
    )
    assert stats is not None
    assert stats.total == 2
    assert stats.bad_format == 1
    assert stats.ok == 1
