#!/usr/bin/env python3
"""Unit tests for scripts/populate_sync_limits.py."""

from __future__ import annotations

import io
import json
import wave
import zipfile
from pathlib import Path

import numpy as np

from scripts.populate_sync_limits import populate_sync_limits


def _make_wav_bytes(duration_s: float, sr: int = 22050) -> bytes:
    n_samples = int(round(duration_s * sr))
    t = np.arange(n_samples, dtype=np.float64) / sr
    samples = 0.25 * np.sin(2.0 * np.pi * 220.0 * t)
    pcm = np.clip(np.round(samples * 32767.0), -32768, 32767).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def test_populate_sync_limits_case_insensitive_and_max_lang(tmp_path: Path) -> None:
    kpf_path = tmp_path / "thief.kpf"
    with zipfile.ZipFile(kpf_path, "w") as zf:
        # Mixed case directories and extensions
        zf.writestr("snd/THIEF1/English/TH106100.WAV", _make_wav_bytes(1.732))
        zf.writestr("snd/thief1/GERMAN/th106100.wav", _make_wav_bytes(2.208))
        zf.writestr("snd/Thief1/FRENCH/TH106100.wav", _make_wav_bytes(1.732))
        # Entry with missing DE and FR
        zf.writestr("snd/Cutty/ENGLISH/CUTC0102.WAV", _make_wav_bytes(1.500))
        # Entry where FR is longest
        zf.writestr("snd/GUARD1/English/sg106201.wav", _make_wav_bytes(1.200))
        zf.writestr("snd/GUARD1/German/SG106201.WAV", _make_wav_bytes(1.100))
        zf.writestr("snd/GUARD1/French/sg106201.WAV", _make_wav_bytes(1.650))

    policy_path = tmp_path / "sync_policy.json"
    policy_path.write_text(
        json.dumps(
            {
                "policy": "selective-must-sync",
                "must_sync_count": 3,
                "must_sync": [
                    {"voice": "THIEF1", "stem": "TH106100", "reason": "test1"},
                    {"voice": "Cutty", "stem": "CUTC0102", "reason": "test2"},
                    {"voice": "GUARD1", "stem": "sg106201", "reason": "test3"},
                ],
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    updated = populate_sync_limits(kpf_path=kpf_path, sync_policy_path=policy_path)
    entries = {e["stem"]: e for e in updated["must_sync"]}

    th = entries["TH106100"]
    assert th["duration_en_s"] == 1.732
    assert th["duration_de_s"] == 2.208
    assert th["duration_fr_s"] == 1.732
    assert th["sync_limit_s"] == 2.208
    assert th["sync_limit_lang"] == "DE"

    cut = entries["CUTC0102"]
    assert cut["duration_en_s"] == 1.5
    assert cut["duration_de_s"] is None
    assert cut["duration_fr_s"] is None
    assert cut["sync_limit_s"] == 1.5
    assert cut["sync_limit_lang"] == "EN"

    g1 = entries["sg106201"]
    assert g1["duration_en_s"] == 1.2
    assert g1["duration_de_s"] == 1.1
    assert g1["duration_fr_s"] == 1.65
    assert g1["sync_limit_s"] == 1.65
    assert g1["sync_limit_lang"] == "FR"

    # Verify persisted JSON on disk matches
    disk_data = json.loads(policy_path.read_text(encoding="utf-8"))
    assert disk_data == updated
