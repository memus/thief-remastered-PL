#!/usr/bin/env python3
"""Apply voice_profiles.json sound_profile FX (convolution_dungeon_discrete / misc_vos_fx_v1) to Polish WAVs."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path
from typing import Any

import numpy as np

REPO_DIR = Path(__file__).resolve().parent.parent
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

try:
    from scripts.dub_pipeline.atomic_io import locked_read_modify_write_json
except ImportError:
    from dub_pipeline.atomic_io import locked_read_modify_write_json

DEFAULT_PROFILES_PATH = REPO_DIR / "dub_work" / "voice_profiles.json"
DEFAULT_MANIFEST_PATH = REPO_DIR / "dub_work" / "manifest.json"
EXPECTED_SAMPLE_RATE = 22050
MAX_PEAK_DB = -0.5
MISC_VOS_ENGINE = "misc_vos_fx_v1"
CINEMATIC_DARK_CHAMBER_ENGINE = "cinematic_dark_chamber_v1"

BUILTIN_PRESETS: dict[str, dict[str, Any]] = {
    "dungeon_cell_subtle_v2": {
        "preset_name": "dungeon_cell_subtle_v2",
        "fx_chain": {
            "engine": "numpy convolution IR",
            "reverb": {
                "type": "convolution_dungeon_discrete",
                "early_reflections_ms": [
                    [18.0, 1.0],
                    [31.0, 0.78],
                    [46.0, 0.65],
                    [67.0, 0.48],
                    [92.0, 0.35],
                    [125.0, 0.24],
                ],
                "late_start_s": 0.045,
                "late_density": 0.04,
                "late_gain": 0.35,
                "rt60_s": 0.45,
                "ir_length_s": 0.65,
                "hf_damp_hz": 2200.0,
                "hp_hz": 110.0,
                "ir_seed": 101,
                "ir_norm": "l2",
                "dry_gain": 0.94,
                "wet_gain": 0.2,
                "tail_s": 0.3,
            },
        },
    },
    "cave_v2": {
        "preset_name": "cave_v2",
        "fx_chain": {
            "engine": "numpy convolution IR",
            "reverb": {
                "type": "convolution_dungeon_discrete",
                "early_reflections_ms": [
                    [26.0, 1.0],
                    [44.0, 0.76],
                    [68.0, 0.58],
                    [98.0, 0.42],
                    [138.0, 0.28],
                ],
                "late_start_s": 0.065,
                "late_density": 0.05,
                "late_gain": 0.30,
                "rt60_s": 0.80,
                "ir_length_s": 1.0,
                "hf_damp_hz": 1900.0,
                "hp_hz": 105.0,
                "ir_seed": 303,
                "ir_norm": "l2",
                "dry_gain": 0.96,
                "wet_gain": 0.13,
                "tail_s": 0.40,
            },
        },
    },
    "mage_cCc_tight_shorter": {
        "preset_name": "mage_cCc_tight_shorter",
        "description": "Magowie (mage1, mage2): cave_v2 + zwarte c→C→c (reverse pre-echo 250 ms + echo po słowie 220/440 ms).",
        "fx_chain": {
            "engine": "numpy convolution IR + cCc pre/post echo",
            "reverb": {
                "type": "convolution_dungeon_discrete",
                "early_reflections_ms": [
                    [26.0, 1.0],
                    [44.0, 0.76],
                    [68.0, 0.58],
                    [98.0, 0.42],
                    [138.0, 0.28],
                ],
                "late_start_s": 0.065,
                "late_density": 0.05,
                "late_gain": 0.30,
                "rt60_s": 0.80,
                "ir_length_s": 1.0,
                "hf_damp_hz": 1900.0,
                "hp_hz": 105.0,
                "ir_seed": 303,
                "ir_norm": "l2",
                "dry_gain": 0.96,
                "wet_gain": 0.13,
                "tail_s": 0.40,
            },
            "pre_echo": {
                "len_s": 0.25,
                "gain": 0.36,
                "hp_hz": 200.0,
                "lp_hz": 2300.0,
                "seed": 404,
            },
            "post_echo": {
                "taps_ms_gain": [[220.0, 0.28], [440.0, 0.12]],
                "pad_s": 0.85,
                "hp_hz": 180.0,
                "lp_hz": 2800.0,
            },
            "loudness_target": "peak <= -0.5 dB",
            "output_format": "pcm_s16le, 16-bit, 22050 Hz, mono",
        },
    },
    "murus_cCc_crypt_light": {
        "preset_name": "murus_cCc_crypt_light",
        "description": (
            "Duch Brata Murusa (Młotowiec): lżejszy pogłos kamiennej krypty "
            "(RT60=1.45 s, predelay 26 ms, bez chorusa) + wyraźne widmowe c→C→c "
            "(reverse pre-echo 600 ms + echo po słowie 230/460 ms)."
        ),
        "fx_chain": {
            "engine": "numpy convolution IR + cCc pre/post echo",
            "reverb": {
                "type": "convolution_dungeon_discrete",
                "early_reflections_ms": [
                    [14.0, 0.90],
                    [26.0, 1.0],
                    [42.0, 0.78],
                    [66.0, 0.60],
                    [98.0, 0.44],
                    [142.0, 0.30],
                ],
                "late_start_s": 0.042,
                "late_density": 0.11,
                "late_gain": 0.50,
                "rt60_s": 1.45,
                "ir_length_s": 1.80,
                "predelay_ms": 26.0,
                "hf_damp_hz": 2100.0,
                "hp_hz": 140.0,
                "ir_seed": 961,
                "ir_norm": "l2",
                "dry_gain": 1.0,
                "wet_gain": 0.1764,
                "tail_s": 1.10,
            },
            "pre_echo": {
                "len_s": 0.60,
                "decay_s": 0.75,
                "gain": 0.30,
                "fade_in_s": 0.06,
                "hp_hz": 180.0,
                "lp_hz": 2800.0,
                "seed": 911,
            },
            "post_echo": {
                "taps_ms_gain": [[230.0, 0.20], [460.0, 0.09]],
                "pad_s": 0.25,
                "hp_hz": 180.0,
                "lp_hz": 2800.0,
            },
            "loudness_target": "peak <= -0.5 dB",
            "output_format": "pcm_s16le, 16-bit, 22050 Hz, mono",
        },
    },
    "cinematic_dark_chamber": {
        "preset_name": "cinematic_dark_chamber",
        "description": (
            "Ciemny, kinowy dubbing w kamiennej przestrzeni: gate/expander, HPF 65 Hz + cut 325 Hz, "
            "de-esser 5-8 kHz, kompresja 3.5:1 (4-6 dB GR), EQ barwowe + subtelna saturacja, "
            "równoległy pogłos Dark Chamber (RT60=1.1 s, pre-delay 30 ms, HPF 180 Hz / LPF 3.5 kHz, "
            "15% Wet), padding ogona >=1.5 s, trim -60 dBFS, limiter -1.0 dBTP."
        ),
        "fx_chain": {
            "engine": CINEMATIC_DARK_CHAMBER_ENGINE,
            "cleanup": {
                "gate_threshold_db": -42.0,
                "gate_ratio": 2.0,
                "gate_attack_ms": 8.0,
                "gate_release_ms": 160.0,
                "gate_range_db": -18.0,
                "gate_knee_db": 4.0,
                "edge_fade_ms": 10.0,
            },
            "subtractive_eq": {
                "hpf_hz": 65.0,
                "hpf_poles": 2,
                "low_mid_cut_hz": 325.0,
                "low_mid_cut_db": -2.0,
                "low_mid_cut_q": 1.3,
            },
            "deesser": {
                "low_hz": 5000.0,
                "high_hz": 8000.0,
                "threshold_db": -26.0,
                "ratio": 3.0,
                "max_reduction_db": 3.5,
                "attack_ms": 2.0,
                "release_ms": 40.0,
            },
            "compressor": {
                "threshold_db": -22.0,
                "ratio": 3.5,
                "attack_ms": 14.0,
                "release_ms": 100.0,
                "knee_db": 6.0,
                "makeup_db": 5.5,
            },
            "tonal_eq": {
                "low_boost_hz": 120.0,
                "low_boost_db": 1.5,
                "low_boost_q": 1.0,
                "presence_boost_hz": 3500.0,
                "presence_boost_db": 2.0,
                "presence_boost_q": 1.2,
            },
            "saturation": {
                "drive": 1.25,
                "asymmetry": 0.04,
                "mix": 0.25,
            },
            "reverb": {
                "type": "convolution_dungeon_discrete",
                "early_reflections_ms": [
                    [26.0, 0.75],
                    [39.0, 0.62],
                    [54.0, 0.48],
                    [73.0, 0.36],
                    [96.0, 0.24],
                ],
                "late_start_s": 0.045,
                "late_density": 0.45,
                "late_gain": 0.60,
                "rt60_s": 1.10,
                "ir_length_s": 1.80,
                "predelay_ms": 30.0,
                "hf_damp_hz": 3500.0,
                "hp_hz": 180.0,
                "ir_seed": 771,
                "ir_norm": "l2",
                "dry_gain": 1.0,
                "wet_gain": 0.15,
                "tail_s": 1.80,
            },
            "output": {
                "tail_pad_s": 1.80,
                "trim_threshold_db": -60.0,
                "trim_fade_out_ms": 30.0,
                "true_peak_db": -1.0,
            },
            "output_format": "pcm_s16le, 16-bit, 22050 Hz, mono",
        },
    },
}


def _require_number(cfg: dict[str, Any], key: str, section: str = "reverb") -> float:
    val = cfg.get(key)
    if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(float(val)):
        raise ValueError(f"sound_profile.fx_chain.{section}.{key} must be a finite number, got {val!r}")
    return float(val)


def _optional_number(cfg: dict[str, Any], key: str, section: str) -> float | None:
    if key not in cfg or cfg[key] is None:
        return None
    return _require_number(cfg, key, section=section)


def validate_sound_profile(profile: dict[str, Any]) -> dict[str, Any]:
    """Validate sound_profile schema and numeric bounds, returning reverb_cfg."""
    if not isinstance(profile, dict):
        raise ValueError("sound_profile must be a JSON object")
    fx_chain = profile.get("fx_chain")
    if not isinstance(fx_chain, dict):
        raise ValueError("sound_profile.fx_chain must be a JSON object")
    reverb_cfg = fx_chain.get("reverb")
    if not isinstance(reverb_cfg, dict):
        raise ValueError("sound_profile.fx_chain.reverb must be a JSON object")
    if reverb_cfg.get("type") != "convolution_dungeon_discrete":
        raise ValueError(
            f"Unsupported reverb type: {reverb_cfg.get('type')!r}"
        )

    ir_length_s = _require_number(reverb_cfg, "ir_length_s")
    if not (0.0 < ir_length_s <= 30.0):
        raise ValueError(f"ir_length_s out of bounds (0, 30]: {ir_length_s}")
    rt60_s = _require_number(reverb_cfg, "rt60_s")
    if not (0.0 < rt60_s <= 30.0):
        raise ValueError(f"rt60_s out of bounds (0, 30]: {rt60_s}")
    tail_s = _require_number(reverb_cfg, "tail_s")
    if not (0.0 <= tail_s <= 30.0):
        raise ValueError(f"tail_s out of bounds [0, 30]: {tail_s}")
    late_start_s = _require_number(reverb_cfg, "late_start_s")
    if late_start_s < 0.0:
        raise ValueError(f"late_start_s must be >= 0: {late_start_s}")
    late_density = _require_number(reverb_cfg, "late_density")
    if not (0.0 <= late_density <= 1.0):
        raise ValueError(f"late_density out of bounds [0, 1]: {late_density}")
    for non_neg_key in ("late_gain", "hp_hz", "hf_damp_hz", "dry_gain", "wet_gain"):
        if _require_number(reverb_cfg, non_neg_key) < 0.0:
            raise ValueError(f"{non_neg_key} must be >= 0")
    if "predelay_ms" in reverb_cfg and _require_number(reverb_cfg, "predelay_ms") < 0.0:
        raise ValueError("predelay_ms must be >= 0")
    wet_scale = _optional_number(reverb_cfg, "wet_scale", "reverb")
    if wet_scale is not None and wet_scale < 0.0:
        raise ValueError(f"wet_scale must be >= 0: {wet_scale}")
    duck_strength = _optional_number(reverb_cfg, "duck_strength", "reverb")
    if duck_strength is not None and not (0.0 <= duck_strength <= 1.0):
        raise ValueError(f"duck_strength out of bounds [0, 1]: {duck_strength}")

    ir_seed = reverb_cfg.get("ir_seed")
    if isinstance(ir_seed, bool) or not isinstance(ir_seed, int):
        raise ValueError(f"ir_seed must be an integer, got {ir_seed!r}")

    early = reverb_cfg.get("early_reflections_ms")
    if not isinstance(early, list):
        raise ValueError("early_reflections_ms must be a list of [delay_ms, amp] pairs")
    for idx, item in enumerate(early):
        if (
            not isinstance(item, (list, tuple))
            or len(item) != 2
            or isinstance(item[0], bool)
            or isinstance(item[1], bool)
            or not isinstance(item[0], (int, float))
            or not isinstance(item[1], (int, float))
            or not math.isfinite(float(item[0]))
            or not math.isfinite(float(item[1]))
            or float(item[0]) < 0.0
        ):
            raise ValueError(f"Invalid early_reflections_ms[{idx}]: {item!r}")

    pitch_cfg = fx_chain.get("pitch")
    if pitch_cfg is not None:
        if not isinstance(pitch_cfg, dict):
            raise ValueError("sound_profile.fx_chain.pitch must be a JSON object")
        semitones = _optional_number(pitch_cfg, "semitones", "pitch")
        if semitones is not None and not (-12.0 <= semitones <= 12.0):
            raise ValueError(f"pitch.semitones out of bounds [-12, 12]: {semitones}")
        varispeed = _optional_number(pitch_cfg, "varispeed", "pitch")
        if varispeed is not None and not (0.5 <= varispeed <= 1.5):
            raise ValueError(f"pitch.varispeed out of bounds [0.5, 1.5]: {varispeed}")
        if "formant" in pitch_cfg and pitch_cfg["formant"] is not None:
            if pitch_cfg["formant"] not in {"preserved", "shifted"}:
                raise ValueError(f"pitch.formant must be 'preserved' or 'shifted', got {pitch_cfg['formant']!r}")

    mod_cfg = fx_chain.get("mod")
    if mod_cfg is not None:
        if not isinstance(mod_cfg, dict):
            raise ValueError("sound_profile.fx_chain.mod must be a JSON object")
        for mod_key in ("wet_mix", "voice_blend", "reverb_blend"):
            val = _optional_number(mod_cfg, mod_key, "mod")
            if val is not None and not (0.0 <= val <= 1.0):
                raise ValueError(f"mod.{mod_key} out of bounds [0, 1]: {val}")

    pre_echo_cfg = fx_chain.get("pre_echo")
    if pre_echo_cfg is not None:
        if not isinstance(pre_echo_cfg, dict):
            raise ValueError("sound_profile.fx_chain.pre_echo must be a JSON object")
        len_s = _require_number(pre_echo_cfg, "len_s", "pre_echo")
        if not (0.0 < len_s <= 10.0):
            raise ValueError(f"pre_echo.len_s out of bounds (0, 10]: {len_s}")
        decay_s = _optional_number(pre_echo_cfg, "decay_s", "pre_echo")
        if decay_s is not None and not (0.0 < decay_s <= 10.0):
            raise ValueError(f"pre_echo.decay_s out of bounds (0, 10]: {decay_s}")
        gain = _require_number(pre_echo_cfg, "gain", "pre_echo")
        if gain < 0.0:
            raise ValueError(f"pre_echo.gain must be >= 0: {gain}")
        fade_in_s = _optional_number(pre_echo_cfg, "fade_in_s", "pre_echo")
        if fade_in_s is not None and fade_in_s < 0.0:
            raise ValueError(f"pre_echo.fade_in_s must be >= 0: {fade_in_s}")
        onset_window_s = _optional_number(pre_echo_cfg, "onset_window_s", "pre_echo")
        if onset_window_s is not None and onset_window_s <= 0.0:
            raise ValueError(f"pre_echo.onset_window_s must be > 0: {onset_window_s}")
        for freq_key in ("hp_hz", "lp_hz"):
            fv = _optional_number(pre_echo_cfg, freq_key, "pre_echo")
            if fv is not None and fv < 0.0:
                raise ValueError(f"pre_echo.{freq_key} must be >= 0: {fv}")
        if "seed" in pre_echo_cfg and pre_echo_cfg["seed"] is not None:
            pseed = pre_echo_cfg["seed"]
            if isinstance(pseed, bool) or not isinstance(pseed, int):
                raise ValueError(f"pre_echo.seed must be an integer, got {pseed!r}")
        if "onset_only" in pre_echo_cfg and pre_echo_cfg["onset_only"] is not None:
            if not isinstance(pre_echo_cfg["onset_only"], bool):
                raise ValueError(f"pre_echo.onset_only must be a boolean, got {pre_echo_cfg['onset_only']!r}")

    post_echo_cfg = fx_chain.get("post_echo")
    if post_echo_cfg is not None:
        if not isinstance(post_echo_cfg, dict):
            raise ValueError("sound_profile.fx_chain.post_echo must be a JSON object")
        taps = post_echo_cfg.get("taps_ms_gain")
        if taps is not None:
            if not isinstance(taps, list):
                raise ValueError("post_echo.taps_ms_gain must be a list of [delay_ms, gain] pairs")
            for idx, tap in enumerate(taps):
                if (
                    not isinstance(tap, (list, tuple))
                    or len(tap) != 2
                    or isinstance(tap[0], bool)
                    or isinstance(tap[1], bool)
                    or not isinstance(tap[0], (int, float))
                    or not isinstance(tap[1], (int, float))
                    or not math.isfinite(float(tap[0]))
                    or not math.isfinite(float(tap[1]))
                    or float(tap[0]) < 0.0
                    or float(tap[1]) < 0.0
                ):
                    raise ValueError(f"Invalid post_echo.taps_ms_gain[{idx}]: {tap!r}")
        post_duck = _optional_number(post_echo_cfg, "duck_strength", "post_echo")
        if post_duck is not None and not (0.0 <= post_duck <= 1.0):
            raise ValueError(f"post_echo.duck_strength out of bounds [0, 1]: {post_duck}")
        for nn_key in ("pad_s", "hp_hz", "lp_hz"):
            nv = _optional_number(post_echo_cfg, nn_key, "post_echo")
            if nv is not None and nv < 0.0:
                raise ValueError(f"post_echo.{nn_key} must be >= 0: {nv}")

    voice_layers = fx_chain.get("voice_layers")
    if voice_layers is not None:
        if not isinstance(voice_layers, list):
            raise ValueError("sound_profile.fx_chain.voice_layers must be a list")
        for idx, layer in enumerate(voice_layers):
            section = f"voice_layers[{idx}]"
            if not isinstance(layer, dict):
                raise ValueError(f"sound_profile.fx_chain.{section} must be a JSON object")
            delay_ms = _optional_number(layer, "delay_ms", section)
            if delay_ms is not None and not (0.0 <= delay_ms <= 1000.0):
                raise ValueError(f"{section}.delay_ms out of bounds [0, 1000]: {delay_ms}")
            layer_semi = _optional_number(layer, "semitones", section)
            if layer_semi is not None and not (-12.0 <= layer_semi <= 12.0):
                raise ValueError(f"{section}.semitones out of bounds [-12, 12]: {layer_semi}")
            if "formant" in layer and layer["formant"] is not None:
                if layer["formant"] not in {"preserved", "shifted"}:
                    raise ValueError(
                        f"{section}.formant must be 'preserved' or 'shifted', got {layer['formant']!r}"
                    )
            layer_gain = _optional_number(layer, "gain", section)
            if layer_gain is not None and layer_gain < 0.0:
                raise ValueError(f"{section}.gain must be >= 0: {layer_gain}")
            for freq_key in ("hp_hz", "lp_hz"):
                fv = _optional_number(layer, freq_key, section)
                if fv is not None and fv < 0.0:
                    raise ValueError(f"{section}.{freq_key} must be >= 0: {fv}")

    loudness_cfg = fx_chain.get("loudness")
    if loudness_cfg is not None:
        if not isinstance(loudness_cfg, dict):
            raise ValueError("sound_profile.fx_chain.loudness must be a JSON object")
        max_peak_db = _optional_number(loudness_cfg, "max_peak_db", "loudness")
        if max_peak_db is not None and not (-30.0 <= max_peak_db < 0.0):
            raise ValueError(f"loudness.max_peak_db out of bounds [-30, 0): {max_peak_db}")

    for opt_section in ("cleanup", "subtractive_eq", "deesser", "compressor", "tonal_eq", "saturation", "demonic", "output"):
        sec_cfg = fx_chain.get(opt_section)
        if sec_cfg is not None and not isinstance(sec_cfg, dict):
            raise ValueError(f"sound_profile.fx_chain.{opt_section} must be a JSON object")

    out_cfg = fx_chain.get("output")
    if isinstance(out_cfg, dict):
        tail_pad_s = _optional_number(out_cfg, "tail_pad_s", "output")
        if tail_pad_s is not None and not (0.0 <= tail_pad_s <= 30.0):
            raise ValueError(f"output.tail_pad_s out of bounds [0, 30]: {tail_pad_s}")
        tp_db = _optional_number(out_cfg, "true_peak_db", "output")
        if tp_db is not None and not (-20.0 <= tp_db < 0.0):
            raise ValueError(f"output.true_peak_db out of bounds [-20, 0): {tp_db}")

    return reverb_cfg


def compute_sound_profile_hash(profile: dict[str, Any]) -> str:
    """Compute a deterministic SHA-256 hex digest for a sound_profile dictionary."""
    canonical = json.dumps(profile, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def _manifest_keys_for_wav(voice_name: str, fname_lower: str) -> tuple[str, str]:
    v_lower = voice_name.strip().lower()
    return (f"thief.kpf:{v_lower}/{fname_lower}", f"thief-ttm.kpf:{v_lower}/{fname_lower}")


def _is_already_applied_in_manifest(
    manifest_items: dict[str, Any],
    voice_name: str,
    fname_lower: str,
    profile_hash: str,
) -> bool:
    prefixes = (f"thief.kpf:{voice_name.strip().lower()}/", f"thief-ttm.kpf:{voice_name.strip().lower()}/")
    for k, entry in manifest_items.items():
        if not isinstance(entry, dict):
            continue
        kl = k.lower()
        if any(kl == f"{p}{fname_lower}" for p in prefixes):
            sp = entry.get("sound_profile")
            if isinstance(sp, dict) and sp.get("preset_hash") == profile_hash:
                return True
    return False


def _update_manifest_sound_profile(
    manifest_path: Path,
    voice_name: str,
    updates: dict[str, tuple[float, str | None, str | None]],
) -> int:
    """Atomically update duration_s and sound_profile metadata in manifest.json."""
    if not manifest_path.is_file() or not updates:
        return 0
    count = 0
    prefixes = (f"thief.kpf:{voice_name.strip().lower()}/", f"thief-ttm.kpf:{voice_name.strip().lower()}/")
    now_iso = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")

    def _modify(manifest: dict[str, Any]) -> dict[str, Any]:
        nonlocal count
        count = 0
        items = manifest.get("items", {})
        lower_lookup = {k.lower(): k for k in items if k.lower().startswith(prefixes)}
        for fname_lower, (new_dur, preset_name, preset_hash) in updates.items():
            for prefix in prefixes:
                key = lower_lookup.get(f"{prefix}{fname_lower}")
                if not key:
                    continue
                entry = items[key]
                entry["duration_s"] = round(new_dur, 3)
                if isinstance(entry.get("postprocess"), dict):
                    entry["postprocess"]["duration_s"] = round(new_dur, 3)
                if preset_hash is None:
                    entry.pop("sound_profile", None)
                else:
                    entry["sound_profile"] = {
                        "preset_name": preset_name,
                        "preset_hash": preset_hash,
                        "applied_at": now_iso,
                    }
                count += 1
        return manifest

    locked_read_modify_write_json(manifest_path, _modify)
    return count


def load_voice_sound_profile(profiles_path: Path, voice: str) -> tuple[str, dict[str, Any]]:
    """Load (canonical_voice_name, sound_profile) from voice_profiles.json."""
    if not profiles_path.is_file():
        raise FileNotFoundError(f"Voice profiles not found: {profiles_path}")
    data = json.loads(profiles_path.read_text(encoding="utf-8"))
    for key, val in data.items():
        if key.lower() == voice.strip().lower():
            profile = val.get("sound_profile")
            if not isinstance(profile, dict):
                raise ValueError(f"Voice '{key}' has no sound_profile in {profiles_path}")
            return key, profile
    raise ValueError(f"Voice '{voice}' not found in {profiles_path}")


def read_wav_mono_f64(wav_path: Path) -> tuple[np.ndarray, int]:
    """Read a 16-bit mono PCM WAV file into a float64 array in [-1.0, 1.0]."""
    with wave.open(str(wav_path), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        sr = wf.getframerate()
        nframes = wf.getnframes()
        raw = wf.readframes(nframes)
    if channels != 1 or sampwidth != 2 or sr != EXPECTED_SAMPLE_RATE:
        raise ValueError(
            f"{wav_path}: expected mono 16-bit {EXPECTED_SAMPLE_RATE} Hz, "
            f"got ch={channels} sw={sampwidth * 8}-bit sr={sr}"
        )
    samples = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
    return samples, sr


def write_wav_mono_s16(wav_path: Path, samples: np.ndarray, sr: int) -> None:
    """Atomically write a float64 array in [-1.0, 1.0] as a 16-bit mono PCM WAV."""
    wav_path.parent.mkdir(parents=True, exist_ok=True)
    pcm = np.clip(np.round(samples * 32767.0), -32768, 32767).astype("<i2")
    tmp_path = wav_path.with_suffix(".fx.tmp.wav")
    try:
        with wave.open(str(tmp_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm.tobytes())
        tmp_path.replace(wav_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def build_dungeon_ir(reverb_cfg: dict[str, Any], sr: int) -> np.ndarray:
    """Build discrete early-reflection + sparse late-tail dungeon impulse response."""
    ir_len = int(round(float(reverb_cfg["ir_length_s"]) * sr))
    ir = np.zeros(ir_len, dtype=np.float64)

    for delay_ms, amp in reverb_cfg["early_reflections_ms"]:
        idx = int(round(float(delay_ms) * 0.001 * sr))
        if 0 <= idx < ir_len:
            ir[idx] += float(amp)

    late_start = int(round(float(reverb_cfg["late_start_s"]) * sr))
    if late_start < ir_len:
        n_late = ir_len - late_start
        rng = np.random.default_rng(int(reverb_cfg["ir_seed"]))
        mask = rng.random(n_late) < float(reverb_cfg["late_density"])
        noise = rng.standard_normal(n_late) * mask
        t = np.arange(n_late, dtype=np.float64) / sr
        decay = np.exp(-math.log(1000.0) * t / float(reverb_cfg["rt60_s"]))
        ir[late_start:] += float(reverb_cfg["late_gain"]) * noise * decay

    freqs = np.fft.rfftfreq(ir_len, 1.0 / sr)
    hp_hz = float(reverb_cfg["hp_hz"])
    hf_damp_hz = float(reverb_cfg["hf_damp_hz"])
    hp_resp = freqs / np.sqrt(freqs**2 + hp_hz**2) if hp_hz > 0 else 1.0
    lp_resp = 1.0 / np.sqrt(1.0 + (freqs / hf_damp_hz) ** 2) if hf_damp_hz > 0 else 1.0
    ir = np.fft.irfft(np.fft.rfft(ir) * hp_resp * lp_resp, n=ir_len)

    if reverb_cfg.get("ir_norm") == "l2":
        norm = float(np.linalg.norm(ir))
        if norm > 0.0:
            ir /= norm
    return ir


def apply_convolution_reverb(
    samples: np.ndarray, ir: np.ndarray, reverb_cfg: dict[str, Any], sr: int
) -> np.ndarray:
    """Convolve samples with IR, mix dry/wet, add tail, match RMS, and limit peak."""
    tail_samples = int(round(float(reverb_cfg["tail_s"]) * sr))
    out_len = len(samples) + tail_samples
    n_fft = 1 << (len(samples) + len(ir) - 2).bit_length()
    wet_full = np.fft.irfft(np.fft.rfft(samples, n=n_fft) * np.fft.rfft(ir, n=n_fft), n=n_fft)

    dry = np.pad(samples, (0, tail_samples))
    predelay_ms = float(reverb_cfg.get("predelay_ms", 0.0))
    pre_samples = int(round(predelay_ms * 0.001 * sr))
    if pre_samples > 0:
        wet = np.zeros(out_len, dtype=np.float64)
        if pre_samples < out_len:
            copy_len = min(len(wet_full), out_len - pre_samples)
            wet[pre_samples : pre_samples + copy_len] = wet_full[:copy_len]
    else:
        wet = wet_full[:out_len]
    mixed = float(reverb_cfg["dry_gain"]) * dry + float(reverb_cfg["wet_gain"]) * wet

    orig_rms = float(np.sqrt(np.mean(samples**2)))
    out_rms = float(np.sqrt(np.mean(mixed[: len(samples)] ** 2)))
    if orig_rms > 0.0 and out_rms > 0.0:
        mixed *= orig_rms / out_rms

    max_peak = 10.0 ** (MAX_PEAK_DB / 20.0)
    peak = float(np.max(np.abs(mixed)))
    if peak > max_peak:
        mixed *= max_peak / peak
    return mixed


def undo_convolution_reverb(
    samples: np.ndarray, ir: np.ndarray, reverb_cfg: dict[str, Any], sr: int
) -> np.ndarray:
    """Invert a previously applied LTI convolution reverb via Wiener deconvolution."""
    tail_samples = int(round(float(reverb_cfg["tail_s"]) * sr))
    kernel = np.zeros(len(ir), dtype=np.float64)
    kernel[0] = float(reverb_cfg["dry_gain"])
    kernel += float(reverb_cfg["wet_gain"]) * ir

    n_fft = 1 << (len(samples) + len(kernel) - 2).bit_length()
    h_spec = np.fft.rfft(kernel, n=n_fft)
    y_spec = np.fft.rfft(samples, n=n_fft)
    inv_spec = np.conj(h_spec) / (np.abs(h_spec) ** 2 + 1e-4)
    recovered = np.fft.irfft(y_spec * inv_spec, n=n_fft)

    orig_len = max(1, len(samples) - tail_samples)
    return recovered[:orig_len]


def _bandpass_fft(x: np.ndarray, sr: int, hp_hz: float, lp_hz: float) -> np.ndarray:
    n = len(x)
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    hp = freqs / np.sqrt(freqs**2 + hp_hz**2) if hp_hz > 0 else 1.0
    lp = 1.0 / np.sqrt(1.0 + (freqs / lp_hz) ** 2) if lp_hz > 0 else 1.0
    return np.fft.irfft(np.fft.rfft(x) * hp * lp, n=n)


def _build_pre_echo_ir(duration_s: float, decay_s: float, sr: int, seed: int = 404) -> np.ndarray:
    n = max(1, int(round(duration_s * sr)))
    rng = np.random.default_rng(seed)
    t = np.arange(n, dtype=np.float64) / sr
    ir = rng.standard_normal(n) * np.exp(-math.log(1000.0) * t / max(0.05, decay_s))
    fade_in = min(n, int(round(0.015 * sr)))
    if fade_in > 0:
        ir[:fade_in] *= np.linspace(0.0, 1.0, fade_in)
    norm = float(np.linalg.norm(ir))
    if norm > 0.0:
        ir /= norm
    return ir


def apply_c_C_c_echo(
    dry_base: np.ndarray,
    reverb_base: np.ndarray,
    sr: int,
    pre_echo_cfg: dict[str, Any],
    post_echo_cfg: dict[str, Any] | None = None,
) -> np.ndarray:
    """Apply ghostly c -> C -> c effect: reverse pre-echo swell + cave_v2 main voice + trailing echo."""
    pre_len_s = float(pre_echo_cfg["len_s"])
    pre_decay_s = float(pre_echo_cfg.get("decay_s", max(0.14, pre_len_s * 0.85)))
    pre_gain = float(pre_echo_cfg["gain"])
    pre_fade_in_s = float(pre_echo_cfg.get("fade_in_s", 0.0))
    pre_hp = float(pre_echo_cfg.get("hp_hz", 200.0))
    pre_lp = float(pre_echo_cfg.get("lp_hz", 2300.0))
    pre_seed = int(pre_echo_cfg.get("seed", 404))

    post_cfg = post_echo_cfg or {}
    post_taps = post_cfg.get("taps_ms_gain", [])
    post_pad_s = float(post_cfg.get("pad_s", 0.0))
    post_hp = float(post_cfg.get("hp_hz", 180.0))
    post_lp = float(post_cfg.get("lp_hz", 2800.0))

    lead = int(round(pre_len_s * sr))
    tail = int(round(post_pad_s * sr))
    out_len = lead + max(len(reverb_base), len(dry_base)) + tail

    main = np.zeros(out_len, dtype=np.float64)
    main[lead : lead + len(reverb_base)] = reverb_base

    dry_shifted = np.zeros(out_len, dtype=np.float64)
    dry_shifted[lead : lead + len(dry_base)] = dry_base

    pre_src = _bandpass_fft(dry_shifted, sr, hp_hz=pre_hp, lp_hz=pre_lp)
    pre_ir = _build_pre_echo_ir(pre_len_s, decay_s=pre_decay_s, sr=sr, seed=pre_seed)
    rev_src = pre_src[::-1]
    n_fft = 1 << (len(rev_src) + len(pre_ir) - 2).bit_length()
    rev_wet = np.fft.irfft(np.fft.rfft(rev_src, n=n_fft) * np.fft.rfft(pre_ir, n=n_fft), n=n_fft)
    pre_echo = rev_wet[:out_len][::-1]

    if pre_fade_in_s > 0.0:
        fade_in = min(lead, int(round(pre_fade_in_s * sr)))
        if fade_in > 0:
            pre_echo[:fade_in] *= np.linspace(0.0, 1.0, fade_in)

    dry_rms = float(np.sqrt(np.mean(dry_base**2))) if dry_base.size else 0.0
    pre_rms = float(np.sqrt(np.mean(pre_echo**2))) if pre_echo.size else 0.0
    if dry_rms > 0.0 and pre_rms > 0.0:
        pre_echo *= (dry_rms / pre_rms) * pre_gain

    post_echo = np.zeros(out_len, dtype=np.float64)
    if post_taps:
        post_src = _bandpass_fft(dry_shifted, sr, hp_hz=post_hp, lp_hz=post_lp)
        for delay_ms, gain in post_taps:
            d = int(round(float(delay_ms) * 0.001 * sr))
            if 0 < d < out_len:
                post_echo[d:] += float(gain) * post_src[:-d]

    mixed = main + pre_echo + post_echo
    max_peak = 10.0 ** (MAX_PEAK_DB / 20.0)
    peak = float(np.max(np.abs(mixed)))
    if peak > max_peak:
        mixed *= max_peak / peak
    return mixed


def active_rms(samples: np.ndarray, sr: int) -> float:
    """Compute RMS over active (non-silent) 20 ms frames so tails/pauses don't skew loudness."""
    if samples.size == 0:
        return 0.0
    frame = max(1, int(round(0.02 * sr)))
    n_frames = len(samples) // frame
    if n_frames == 0:
        return float(np.sqrt(np.mean(samples**2)))
    trimmed = samples[: n_frames * frame].reshape(n_frames, frame)
    frame_rms = np.sqrt(np.mean(trimmed**2, axis=1))
    peak_rms = float(np.max(frame_rms))
    if peak_rms <= 0.0:
        return 0.0
    mask = frame_rms >= (peak_rms * (10.0 ** (-22.0 / 20.0)))
    active = frame_rms[mask]
    return float(np.sqrt(np.mean(active**2))) if active.size else peak_rms


def soft_limit(samples: np.ndarray, max_peak: float) -> np.ndarray:
    """Soft-limit only samples above a knee (75% of max_peak) so voice body stays full."""
    knee = max_peak * 0.75
    abs_x = np.abs(samples)
    out = samples.copy()
    over = abs_x > knee
    if np.any(over):
        headroom = max_peak - knee
        if headroom > 0.0:
            out[over] = np.sign(samples[over]) * (
                knee + headroom * np.tanh((abs_x[over] - knee) / headroom)
            )
    return np.clip(out, -max_peak, max_peak)


def match_active_loudness(
    samples: np.ndarray,
    sr: int,
    target_active_rms: float,
    speech_slice: slice | None = None,
    max_peak_db: float = MAX_PEAK_DB,
) -> np.ndarray:
    """Scale samples so the active speech region matches target_active_rms and clamp peak."""
    region = samples[speech_slice] if speech_slice is not None else samples
    cur_rms = active_rms(region, sr)
    if target_active_rms > 0.0 and cur_rms > 0.0:
        samples = samples * (target_active_rms / cur_rms)
    max_peak = 10.0 ** (max_peak_db / 20.0)
    return soft_limit(samples, max_peak)


def build_wet_reverb(
    base: np.ndarray,
    rev_cfg: dict[str, Any],
    sr: int,
    predelay_ms: float = 40.0,
    wet_scale: float = 0.50,
    duck_strength: float = 0.55,
) -> np.ndarray:
    """Compute pre-delayed, speech-ducked convolution reverb wet signal."""
    ir = build_dungeon_ir(rev_cfg, sr)
    tail_samples = int(round(float(rev_cfg["tail_s"]) * sr))
    pre_samples = int(round(predelay_ms * 0.001 * sr))
    out_len = len(base) + tail_samples
    n_fft = 1 << (len(base) + len(ir) - 2).bit_length()
    wet_full = np.fft.irfft(np.fft.rfft(base, n=n_fft) * np.fft.rfft(ir, n=n_fft), n=n_fft)
    wet = np.zeros(out_len, dtype=np.float64)
    if pre_samples < out_len:
        copy_len = min(len(wet_full), out_len - pre_samples)
        wet[pre_samples : pre_samples + copy_len] = wet_full[:copy_len]

    if duck_strength > 0.0 and out_len > 0:
        env_win = max(1, int(round(0.06 * sr)))
        kernel = np.ones(env_win, dtype=np.float64) / env_win
        dry_env = np.convolve(np.abs(np.pad(base, (0, tail_samples))), kernel, mode="same")
        env_peak = float(np.max(dry_env))
        if env_peak > 0.0:
            norm_env = np.clip(dry_env / env_peak, 0.0, 1.0)
            wet *= 1.0 - duck_strength * norm_env

    return float(rev_cfg["wet_gain"]) * wet_scale * wet


def _run_ffmpeg_af(src: Path, dst: Path, af: str | None = None) -> None:
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", str(src)]
    if af:
        cmd.extend(["-af", af])
    cmd.extend(["-ar", str(EXPECTED_SAMPLE_RATE), "-ac", "1", "-c:a", "pcm_s16le", str(dst)])
    subprocess.run(cmd, check=True)


def _read_audio_mono_f64_any(audio_path: Path, tmp_dir: Path) -> tuple[np.ndarray, int]:
    """Read pcm_s16le 22050 Hz mono directly, or transcode ADPCM/other formats via ffmpeg."""
    try:
        return read_wav_mono_f64(audio_path)
    except (ValueError, wave.Error):
        tmp_wav = tmp_dir / f"{audio_path.stem}.ref_pcm.wav"
        _run_ffmpeg_af(audio_path, tmp_wav)
        return read_wav_mono_f64(tmp_wav)


def _apply_misc_vos_pre_echo(
    voice: np.ndarray,
    main_len: int,
    extra_tail: int,
    sr: int,
    pre_cfg: dict[str, Any],
) -> tuple[np.ndarray, int]:
    """Build reverse pre-echo (continuous full-sentence or onset-only) aligned to lead samples."""
    pre_len_s = float(pre_cfg["len_s"])
    pre_decay_s = float(pre_cfg.get("decay_s", max(0.14, pre_len_s * 0.85)))
    pre_gain = float(pre_cfg["gain"])
    pre_fade_in_s = float(pre_cfg.get("fade_in_s", 0.06))
    pre_hp = float(pre_cfg.get("hp_hz", 160.0))
    pre_lp = float(pre_cfg.get("lp_hz", 2400.0))
    pre_seed = int(pre_cfg.get("seed", 404))
    onset_only = bool(pre_cfg.get("onset_only", False))
    onset_window_s = float(pre_cfg.get("onset_window_s", 1.2))

    lead = int(round(pre_len_s * sr))
    out_len = lead + main_len + extra_tail

    pre_src = np.zeros(out_len, dtype=np.float64)
    pre_src[lead : lead + len(voice)] = _bandpass_fft(voice, sr, hp_hz=pre_hp, lp_hz=pre_lp)
    if onset_only:
        onset_end = min(out_len, lead + int(round(onset_window_s * sr)))
        pre_src[onset_end:] = 0.0
        fade_out_len = min(int(round(0.25 * sr)), max(0, onset_end - lead))
        if fade_out_len > 0:
            pre_src[onset_end - fade_out_len : onset_end] *= np.linspace(1.0, 0.0, fade_out_len)

    pre_ir = _build_pre_echo_ir(pre_len_s, pre_decay_s, sr, pre_seed)
    rev_src = pre_src[::-1]
    n_fft = 1 << (len(rev_src) + len(pre_ir) - 2).bit_length()
    rev_wet = np.fft.irfft(np.fft.rfft(rev_src, n=n_fft) * np.fft.rfft(pre_ir, n=n_fft), n=n_fft)
    pre_echo = rev_wet[:out_len][::-1]

    if onset_only:
        overlap = min(max(0, out_len - lead), int(round(0.14 * sr)))
        if overlap > 0:
            pre_echo[lead : lead + overlap] *= np.linspace(1.0, 0.0, overlap)
        if lead + overlap < out_len:
            pre_echo[lead + overlap :] = 0.0

    if pre_fade_in_s > 0.0:
        fade_in = min(lead, int(round(pre_fade_in_s * sr)))
        if fade_in > 0:
            pre_echo[:fade_in] *= np.linspace(0.0, 1.0, fade_in)

    voice_rms = active_rms(voice, sr)
    if onset_only:
        pre_rms = float(np.sqrt(np.mean(pre_echo[:lead] ** 2))) if lead > 0 else 0.0
    else:
        pre_rms = active_rms(pre_echo[: lead + len(voice)], sr)
    if voice_rms > 0.0 and pre_rms > 0.0:
        pre_echo *= (voice_rms / pre_rms) * pre_gain

    return pre_echo, lead


def _apply_misc_vos_post_echo(
    voice: np.ndarray,
    lead: int,
    out_len: int,
    sr: int,
    post_cfg: dict[str, Any],
) -> np.ndarray:
    """Build speech-ducked, bandpassed additive post-echo taps."""
    post_taps = post_cfg.get("taps_ms_gain") or []
    post_echo = np.zeros(out_len, dtype=np.float64)
    if not post_taps:
        return post_echo

    post_hp = float(post_cfg.get("hp_hz", 200.0))
    post_lp = float(post_cfg.get("lp_hz", 2600.0))
    duck_strength = float(post_cfg.get("duck_strength", 0.45))

    post_src = _bandpass_fft(voice, sr, hp_hz=post_hp, lp_hz=post_lp)
    for delay_ms, gain in post_taps:
        d = int(round(float(delay_ms) * 0.001 * sr))
        start = lead + d
        if 0 <= start < out_len:
            copy_len = min(len(post_src), out_len - start)
            post_echo[start : start + copy_len] += float(gain) * post_src[:copy_len]

    if duck_strength > 0.0 and out_len > 0:
        voice_padded = np.zeros(out_len, dtype=np.float64)
        voice_padded[lead : lead + len(voice)] = voice
        env_win = max(1, int(round(0.05 * sr)))
        kernel = np.ones(env_win, dtype=np.float64) / env_win
        dry_env = np.convolve(np.abs(voice_padded), kernel, mode="same")
        env_peak = float(np.max(dry_env))
        if env_peak > 0.0:
            post_echo *= 1.0 - duck_strength * np.clip(dry_env / env_peak, 0.0, 1.0)

    return post_echo


def _apply_edge_fades(samples: np.ndarray, sr: int, fade_in_ms: float, fade_out_ms: float) -> np.ndarray:
    """Apply smooth raised-cosine edge fades to avoid clicks."""
    out = samples.copy()
    n = len(out)
    if n == 0:
        return out
    fi = min(n, max(0, int(round(fade_in_ms * 0.001 * sr))))
    if fi > 1:
        t = np.linspace(0.0, math.pi, fi, dtype=np.float64)
        out[:fi] *= 0.5 * (1.0 - np.cos(t))
    fo = min(n, max(0, int(round(fade_out_ms * 0.001 * sr))))
    if fo > 1:
        t = np.linspace(0.0, math.pi, fo, dtype=np.float64)
        out[-fo:] *= 0.5 * (1.0 + np.cos(t))
    return out


def _apply_split_band_deesser(samples: np.ndarray, sr: int, cfg: dict[str, Any]) -> np.ndarray:
    """Deterministic split-band dynamic de-esser operating strictly in [low_hz, high_hz]."""
    if samples.size == 0:
        return samples
    low_hz = float(cfg.get("low_hz", 5000.0))
    high_hz = float(cfg.get("high_hz", 8000.0))
    threshold_db = float(cfg.get("threshold_db", -26.0))
    ratio = max(1.0, float(cfg.get("ratio", 3.0)))
    max_red_db = max(0.0, float(cfg.get("max_reduction_db", 3.5)))
    attack_ms = max(0.2, float(cfg.get("attack_ms", 2.0)))
    release_ms = max(2.0, float(cfg.get("release_ms", 40.0)))
    if max_red_db <= 0.0 or high_hz <= low_hz:
        return samples

    n = len(samples)
    freqs = np.fft.rfftfreq(n, 1.0 / float(sr))
    hp = (freqs**2) / (freqs**2 + low_hz**2) if low_hz > 0 else 1.0
    lp = (high_hz**2) / (freqs**2 + high_hz**2) if high_hz > 0 else 1.0
    band_mask = hp * lp
    spec = np.fft.rfft(samples)
    sibilant = np.fft.irfft(spec * band_mask, n=n)
    rest = samples - sibilant

    atk_coef = math.exp(-1.0 / max(1.0, attack_ms * 0.001 * sr))
    rel_coef = math.exp(-1.0 / max(1.0, release_ms * 0.001 * sr))
    abs_sib = np.abs(sibilant)
    env = np.empty(n, dtype=np.float64)
    cur = 0.0
    for i in range(n):
        v = abs_sib[i]
        if v > cur:
            cur = atk_coef * cur + (1.0 - atk_coef) * v
        else:
            cur = rel_coef * cur + (1.0 - rel_coef) * v
        env[i] = cur

    env_db = 20.0 * np.log10(np.maximum(env, 1e-9))
    over_db = np.maximum(0.0, env_db - threshold_db)
    gr_db = np.minimum(max_red_db, over_db * (1.0 - 1.0 / ratio))
    gain = 10.0 ** (-gr_db / 20.0)
    return rest + sibilant * gain


def _apply_subtle_saturation(samples: np.ndarray, cfg: dict[str, Any]) -> np.ndarray:
    """Subtle harmonic soft-clip/tube saturation with DC removal and dry/wet blend."""
    drive = float(cfg.get("drive", 1.25))
    asym = float(cfg.get("asymmetry", 0.04))
    mix = float(cfg.get("mix", 0.25))
    if mix <= 0.0 or drive <= 0.0:
        return samples
    norm = math.tanh(drive)
    if norm <= 1e-9:
        return samples
    shaped = np.tanh(drive * (samples + asym * (samples * samples))) / norm
    shaped = shaped - float(np.mean(shaped))
    return (1.0 - mix) * samples + mix * shaped


def _build_dark_chamber_ir(rev_cfg: dict[str, Any], sr: int, seed_offset: int = 0) -> np.ndarray:
    """Build a smooth, dense, matte Dark Chamber IR with steep wet-only HPF/LPF."""
    ir_len = max(1, int(round(float(rev_cfg["ir_length_s"]) * sr)))
    ir = np.zeros(ir_len, dtype=np.float64)
    rng = np.random.default_rng(int(rev_cfg["ir_seed"]) + seed_offset)

    # Smooth early reflections with subtle micro-jitter between L/R channels
    for delay_ms, amp in rev_cfg.get("early_reflections_ms") or []:
        jitter_ms = float(rng.uniform(-1.2, 1.2)) if seed_offset != 0 else 0.0
        idx = int(round(max(0.0, float(delay_ms) + jitter_ms) * 0.001 * sr))
        if 0 <= idx < ir_len:
            ir[idx] += float(amp) * (1.0 if seed_offset == 0 else float(rng.choice([-1.0, 1.0])))

    # Dense, smooth Gaussian diffuse tail (avoids metallic/bathroom comb ringing)
    late_start = max(0, int(round(float(rev_cfg["late_start_s"]) * sr)))
    rt60_s = max(0.05, float(rev_cfg["rt60_s"]))
    late_gain = float(rev_cfg.get("late_gain", 0.60))
    if late_start < ir_len:
        t = np.arange(ir_len - late_start, dtype=np.float64) / float(sr)
        decay = np.exp(-math.log(1000.0) * t / rt60_s)
        # Smooth attack ramp into diffuse tail (25 ms)
        ramp_n = min(len(t), max(1, int(round(0.025 * sr))))
        ramp = np.ones(len(t), dtype=np.float64)
        ramp[:ramp_n] = np.linspace(0.0, 1.0, ramp_n)
        noise = rng.standard_normal(len(t))
        ir[late_start:] += late_gain * noise * decay * ramp

    # Steep wet-only 2nd-order HPF (180 Hz) & LPF (3.5 kHz) for a dark, matte chamber tail
    freqs = np.fft.rfftfreq(ir_len, 1.0 / float(sr))
    hp_hz = float(rev_cfg.get("hp_hz", 180.0))
    lp_hz = float(rev_cfg.get("hf_damp_hz", 3500.0))
    hp_resp = (freqs**2) / (freqs**2 + hp_hz**2) if hp_hz > 0 else 1.0
    lp_resp = (lp_hz**2) / (freqs**2 + lp_hz**2) if lp_hz > 0 else 1.0
    ir = np.fft.irfft(np.fft.rfft(ir) * hp_resp * lp_resp, n=ir_len)

    norm = float(np.linalg.norm(ir))
    if norm > 0.0:
        ir /= norm
    return ir


def _build_dark_chamber_wet_mono(
    dry_padded: np.ndarray,
    rev_cfg: dict[str, Any],
    sr: int,
    dry_active_len: int,
) -> tuple[np.ndarray, float]:
    """Generate stereo Dark Chamber reverb, sum to mono cleanly, and return (wet_mono, mono_sum_ratio)."""
    ir_l = _build_dark_chamber_ir(rev_cfg, sr, seed_offset=0)
    ir_r = _build_dark_chamber_ir(rev_cfg, sr, seed_offset=1009)

    out_len = len(dry_padded)
    n_fft = 1 << (out_len + len(ir_l) - 2).bit_length()
    dry_fft = np.fft.rfft(dry_padded, n=n_fft)
    wet_l_full = np.fft.irfft(dry_fft * np.fft.rfft(ir_l, n=n_fft), n=n_fft)[:out_len]
    wet_r_full = np.fft.irfft(dry_fft * np.fft.rfft(ir_r, n=n_fft), n=n_fft)[:out_len]

    # Sum uncorrelated stereo L/R to mono and verify phase coherence (no comb cancellation)
    wet_mono_raw = 0.5 * (wet_l_full + wet_r_full)
    rms_l = float(np.sqrt(np.mean(wet_l_full**2))) if wet_l_full.size else 0.0
    rms_r = float(np.sqrt(np.mean(wet_r_full**2))) if wet_r_full.size else 0.0
    rms_m = float(np.sqrt(np.mean(wet_mono_raw**2))) if wet_mono_raw.size else 0.0
    avg_lr = 0.5 * (rms_l + rms_r)
    mono_sum_ratio = (rms_m / avg_lr) if avg_lr > 1e-12 else 1.0

    # Apply pre-delay (25-35 ms) for crisp Dry/Wet separation
    predelay_ms = float(rev_cfg.get("predelay_ms", 30.0))
    pre_samples = max(0, int(round(predelay_ms * 0.001 * sr)))
    wet = np.zeros(out_len, dtype=np.float64)
    if pre_samples < out_len:
        copy_len = out_len - pre_samples
        wet[pre_samples : pre_samples + copy_len] = wet_mono_raw[:copy_len]

    # Normalize wet speech-region RMS to match dry speech RMS so wet_gain (0.12-0.18) is an exact % send
    dry_rms = active_rms(dry_padded[:dry_active_len], sr)
    wet_rms = active_rms(wet[: min(out_len, dry_active_len + pre_samples)], sr)
    if dry_rms > 0.0 and wet_rms > 0.0:
        wet *= dry_rms / wet_rms

    return wet, mono_sum_ratio


def _measure_true_peak_db(samples: np.ndarray, oversample: int = 4) -> float:
    """Measure approximate inter-sample True Peak (dBTP) via FFT zero-padding oversampling."""
    if samples.size == 0:
        return -120.0
    n = len(samples)
    spec = np.fft.rfft(samples)
    up = np.fft.irfft(spec, n=n * oversample) * float(oversample)
    tp = float(np.max(np.abs(up)))
    return 20.0 * math.log10(max(tp, 1e-9))


def _trim_trailing_silence(
    samples: np.ndarray,
    sr: int,
    threshold_db: float = -60.0,
    fade_out_ms: float = 30.0,
    min_len_samples: int = 0,
) -> np.ndarray:
    """Trim trailing silence below threshold_db while preserving natural tail and applying smooth fade-out."""
    if samples.size == 0:
        return samples
    thresh_lin = 10.0 ** (threshold_db / 20.0)
    win = max(1, int(round(0.02 * sr)))
    above = np.where(np.abs(samples) >= thresh_lin)[0]
    if above.size == 0:
        return samples[: max(min_len_samples, 1)]
    last_active = int(above[-1])
    fade_samples = max(1, int(round(fade_out_ms * 0.001 * sr)))
    end_idx = min(len(samples), max(min_len_samples, last_active + win + fade_samples))
    trimmed = samples[:end_idx].copy()
    return _apply_edge_fades(trimmed, sr, fade_in_ms=0.0, fade_out_ms=fade_out_ms)


def _blend_demonic_sub_growl(
    signal: np.ndarray,
    sr: int,
    demonic_cfg: dict[str, Any],
    tmp_dir: Path,
) -> np.ndarray:
    """Blend a strictly low-passed demonic sub-growl shadow layer (zero metallic highs)."""
    sub_gain = float(demonic_cfg.get("sub_growl_gain", 0.0))
    if sub_gain <= 0.0 or signal.size == 0:
        return signal
    sub_semi = float(demonic_cfg.get("sub_growl_semitones", -5.5))
    sub_lp = float(demonic_cfg.get("sub_growl_lp_hz", 500.0))
    sub_hp = float(demonic_cfg.get("sub_growl_hp_hz", 55.0))
    sub_delay_ms = float(demonic_cfg.get("sub_growl_delay_ms", 14.0))
    tmp_sub_in = tmp_dir / "sub_in.wav"
    tmp_sub_out = tmp_dir / "sub_out.wav"
    write_wav_mono_s16(tmp_sub_in, np.clip(signal, -0.99, 0.99), sr)
    sub_pf = 2.0 ** (sub_semi / 12.0)
    sub_af = f"rubberband=pitch={sub_pf:.5f}:formant=shifted,highpass=f={sub_hp:.1f}:p=2,lowpass=f={sub_lp:.1f}:p=2"
    _run_ffmpeg_af(tmp_sub_in, tmp_sub_out, sub_af)
    sub_sig, _ = read_wav_mono_f64(tmp_sub_out)
    d_rms = active_rms(signal, sr)
    s_rms = active_rms(sub_sig, sr)
    if d_rms > 0.0 and s_rms > 0.0:
        sub_sig = sub_sig * (d_rms / s_rms)
    d_samp = max(0, int(round(sub_delay_ms * 0.001 * sr)))
    total_len = max(len(signal), d_samp + len(sub_sig))
    blended = np.zeros(total_len, dtype=np.float64)
    blended[: len(signal)] = signal
    blended[d_samp : d_samp + len(sub_sig)] += sub_gain * sub_sig
    return blended


def _render_cinematic_dark_chamber(
    src_dry: Path,
    dst_wav: Path,
    fx_chain: dict[str, Any],
    reverb_cfg: dict[str, Any],
) -> None:
    """Render deterministic 7-stage cinematic dark chamber post-processing chain."""
    cleanup_cfg = fx_chain.get("cleanup") or {}
    sub_eq_cfg = fx_chain.get("subtractive_eq") or {}
    deess_cfg = fx_chain.get("deesser") or {}
    comp_cfg = fx_chain.get("compressor") or {}
    tonal_cfg = fx_chain.get("tonal_eq") or {}
    sat_cfg = fx_chain.get("saturation") or {}
    demonic_cfg = fx_chain.get("demonic") or {}
    out_cfg = fx_chain.get("output") or {}

    with tempfile.TemporaryDirectory(prefix="cinematic_dc_") as td:
        tmp_dir = Path(td)

        # Stage 1 (Cleanup / Gate) + Stage 2 (Subtractive EQ) + optional organic varispeed
        gate_thresh_lin = 10.0 ** (float(cleanup_cfg.get("gate_threshold_db", -42.0)) / 20.0)
        gate_ratio = max(1.0, float(cleanup_cfg.get("gate_ratio", 2.0)))
        gate_atk = max(0.5, float(cleanup_cfg.get("gate_attack_ms", 8.0)))
        gate_rel = max(10.0, float(cleanup_cfg.get("gate_release_ms", 160.0)))
        gate_range_lin = 10.0 ** (float(cleanup_cfg.get("gate_range_db", -18.0)) / 20.0)
        gate_knee = max(1.0, min(8.0, float(cleanup_cfg.get("gate_knee_db", 4.0))))
        edge_fade_ms = max(0.0, float(cleanup_cfg.get("edge_fade_ms", 10.0)))

        hpf_hz = float(sub_eq_cfg.get("hpf_hz", 65.0))
        hpf_poles = int(sub_eq_cfg.get("hpf_poles", 2))
        cut_hz = float(sub_eq_cfg.get("low_mid_cut_hz", 325.0))
        cut_db = float(sub_eq_cfg.get("low_mid_cut_db", -2.0))
        cut_q = float(sub_eq_cfg.get("low_mid_cut_q", 1.3))

        stage12_filters = [
            f"agate=threshold={gate_thresh_lin:.6f}:ratio={gate_ratio:.3f}:attack={gate_atk:.2f}:release={gate_rel:.2f}:range={gate_range_lin:.6f}:knee={gate_knee:.2f}",
            f"highpass=f={hpf_hz:.2f}:p={hpf_poles}",
            f"equalizer=f={cut_hz:.2f}:t=q:w={cut_q:.3f}:g={cut_db:.2f}",
        ]
        varispeed = float(demonic_cfg.get("varispeed", 1.0))
        if abs(varispeed - 1.0) > 1e-4:
            vs_rate = max(4000, int(round(EXPECTED_SAMPLE_RATE * varispeed)))
            stage12_filters.append(f"asetrate={vs_rate}")
            stage12_filters.append(f"aresample={EXPECTED_SAMPLE_RATE}")
        tmp_s12 = tmp_dir / "s12.wav"
        _run_ffmpeg_af(src_dry, tmp_s12, ",".join(stage12_filters))
        s12, sr = read_wav_mono_f64(tmp_s12)
        s12 = _apply_edge_fades(s12, sr, fade_in_ms=edge_fade_ms, fade_out_ms=edge_fade_ms)

        # Stage 3: Split-band De-essing (5-8 kHz, 2-4 dB target reduction)
        s3 = _apply_split_band_deesser(s12, sr, deess_cfg)
        tmp_s3 = tmp_dir / "s3.wav"
        write_wav_mono_s16(tmp_s3, np.clip(s3, -0.99, 0.99), sr)

        # Stage 4 (Vocal Compression) + Stage 5a (Tonal EQ)
        comp_thresh_lin = max(0.001, min(1.0, 10.0 ** (float(comp_cfg.get("threshold_db", -22.0)) / 20.0)))
        comp_ratio = max(1.0, float(comp_cfg.get("ratio", 3.5)))
        comp_atk = max(0.5, float(comp_cfg.get("attack_ms", 14.0)))
        comp_rel = max(10.0, float(comp_cfg.get("release_ms", 100.0)))
        comp_knee = max(1.0, min(8.0, float(comp_cfg.get("knee_db", 6.0)) / 2.0))
        comp_makeup_lin = max(1.0, min(64.0, 10.0 ** (float(comp_cfg.get("makeup_db", 3.0)) / 20.0)))

        low_hz = float(tonal_cfg.get("low_boost_hz", 120.0))
        low_db = float(tonal_cfg.get("low_boost_db", 1.5))
        low_q = float(tonal_cfg.get("low_boost_q", 1.0))
        pres_hz = float(tonal_cfg.get("presence_boost_hz", 3500.0))
        pres_db = float(tonal_cfg.get("presence_boost_db", 2.0))
        pres_q = float(tonal_cfg.get("presence_boost_q", 1.2))

        stage45_filters = [
            f"acompressor=threshold={comp_thresh_lin:.6f}:ratio={comp_ratio:.3f}:attack={comp_atk:.2f}:release={comp_rel:.2f}:knee={comp_knee:.2f}:makeup={comp_makeup_lin:.4f}:detection=rms",
            f"equalizer=f={low_hz:.2f}:t=q:w={low_q:.3f}:g={low_db:.2f}",
            f"equalizer=f={pres_hz:.2f}:t=q:w={pres_q:.3f}:g={pres_db:.2f}",
        ]
        tmp_s45 = tmp_dir / "s45.wav"
        _run_ffmpeg_af(tmp_s3, tmp_s45, ",".join(stage45_filters))
        s45, _ = read_wav_mono_f64(tmp_s45)

        # Stage 5b: Subtle harmonic saturation
        dry_shaped = _apply_subtle_saturation(s45, sat_cfg)

        # Stage 5c: Optional low-passed demonic sub-growl layer (zero metallic highs)
        dry_shaped = _blend_demonic_sub_growl(dry_shaped, sr, demonic_cfg, tmp_dir)

        # Stage 6: Parallel / Send Dark Chamber Reverb (with tail padding >= 1.5 s)
        tail_pad_s = max(1.5, float(out_cfg.get("tail_pad_s", reverb_cfg.get("tail_s", 1.8))))
        pad_samples = int(round(tail_pad_s * sr))
        dry_padded = np.pad(dry_shaped, (0, pad_samples))

        wet_mono, _mono_sum_ratio = _build_dark_chamber_wet_mono(
            dry_padded, reverb_cfg, sr, dry_active_len=len(dry_shaped)
        )
        dry_gain = float(reverb_cfg.get("dry_gain", 1.0))
        wet_gain = float(reverb_cfg.get("wet_gain", 0.15))
        mixed = dry_gain * dry_padded + wet_gain * wet_mono

        # Optional subtle dark demonic reverse pre-echo swell
        pre_gain = float(demonic_cfg.get("pre_echo_gain", 0.0))
        if pre_gain > 0.0:
            pre_cfg = {
                "len_s": float(demonic_cfg.get("pre_echo_len_s", 0.40)),
                "decay_s": float(demonic_cfg.get("pre_echo_decay_s", 0.55)),
                "gain": pre_gain,
                "fade_in_s": 0.06,
                "hp_hz": 120.0,
                "lp_hz": float(demonic_cfg.get("pre_echo_lp_hz", 1350.0)),
                "seed": int(demonic_cfg.get("pre_echo_seed", 779)),
                "onset_only": False,
            }
            pre_echo, lead = _apply_misc_vos_pre_echo(dry_shaped, len(mixed), 0, sr, pre_cfg)
            combined = np.zeros(len(pre_echo), dtype=np.float64)
            combined[lead : lead + len(mixed)] = mixed
            combined += pre_echo
            mixed = combined
        else:
            lead = 0

        # Stage 7: True Peak Limiter (-1.0 dBTP) + trailing silence trim below -60 dBFS
        tp_db = float(out_cfg.get("true_peak_db", -1.0))
        tp_lin = 10.0 ** (tp_db / 20.0)
        tmp_mix = tmp_dir / "mix.wav"
        tmp_lim = tmp_dir / "lim.wav"
        # Prevent pre-limiter clipping in int16 handoff if mix exceeds 0 dBFS
        pre_peak = float(np.max(np.abs(mixed))) if mixed.size else 0.0
        pre_scale = (0.98 / pre_peak) if pre_peak > 0.98 else 1.0
        write_wav_mono_s16(tmp_mix, mixed * pre_scale, sr)
        lim_af = f"alimiter=limit={tp_lin:.6f}:level=false:asc=true:attack=5:release=50"
        _run_ffmpeg_af(tmp_mix, tmp_lim, lim_af)
        limited, _ = read_wav_mono_f64(tmp_lim)

        # Exact 4x oversampled True Peak safety clamp (guarantees <= true_peak_db)
        measured_tp_db = _measure_true_peak_db(limited, oversample=4)
        if measured_tp_db > tp_db:
            limited = limited * (10.0 ** ((tp_db - measured_tp_db - 0.05) / 20.0))

        trim_thresh_db = float(out_cfg.get("trim_threshold_db", -60.0))
        trim_fade_ms = float(out_cfg.get("trim_fade_out_ms", 30.0))
        final = _trim_trailing_silence(
            limited,
            sr,
            threshold_db=trim_thresh_db,
            fade_out_ms=trim_fade_ms,
            min_len_samples=lead + len(dry_shaped),
        )
        final = _apply_edge_fades(final, sr, fade_in_ms=edge_fade_ms, fade_out_ms=0.0)
        write_wav_mono_s16(dst_wav, final, sr)


def render_profile_to_wav(
    src_dry: Path,
    dst_wav: Path,
    profile: dict[str, Any],
    en_ref: Path | None = None,
) -> None:
    """Deterministically render sound_profile from src_dry into dst_wav (atomic pcm_s16le 22050 mono)."""
    reverb_cfg = validate_sound_profile(profile)
    fx_chain = profile.get("fx_chain") or {}
    dst_wav.parent.mkdir(parents=True, exist_ok=True)

    if fx_chain.get("engine") == CINEMATIC_DARK_CHAMBER_ENGINE:
        _render_cinematic_dark_chamber(src_dry, dst_wav, fx_chain, reverb_cfg)
        return

    if fx_chain.get("engine") != MISC_VOS_ENGINE:
        ir = build_dungeon_ir(reverb_cfg, EXPECTED_SAMPLE_RATE)
        samples, sr = read_wav_mono_f64(src_dry)
        processed = apply_convolution_reverb(samples, ir, reverb_cfg, sr)
        if fx_chain.get("pre_echo"):
            processed = apply_c_C_c_echo(
                dry_base=samples,
                reverb_base=processed,
                sr=sr,
                pre_echo_cfg=fx_chain["pre_echo"],
                post_echo_cfg=fx_chain.get("post_echo"),
            )
            write_wav_mono_s16(dst_wav, processed, sr)
        else:
            with tempfile.TemporaryDirectory(prefix="fx_legacy_") as td:
                tmp_out = Path(td) / "legacy.wav"
                write_wav_mono_s16(tmp_out, processed, sr)
                echo_filter = fx_chain.get("echo_filter")
                if echo_filter:
                    echo_pad_s = float(fx_chain.get("echo_pad_s") or 0.0)
                    apply_echo_filter(tmp_out, str(echo_filter), echo_pad_s)
                final_samples, final_sr = read_wav_mono_f64(tmp_out)
                write_wav_mono_s16(dst_wav, final_samples, final_sr)
        return

    with tempfile.TemporaryDirectory(prefix="misc_vos_fx_") as td:
        tmp_dir = Path(td)
        dry_orig, sr = read_wav_mono_f64(src_dry)
        dry_orig_rms = active_rms(dry_orig, sr)

        loudness_cfg = fx_chain.get("loudness") or {}
        loudness_mode = str(loudness_cfg.get("mode") or "active_rms_match_en")
        max_peak_db = float(loudness_cfg.get("max_peak_db", MAX_PEAK_DB))

        target_rms = dry_orig_rms
        if loudness_mode == "active_rms_match_en" and en_ref is not None and en_ref.is_file():
            en_samples, _ = _read_audio_mono_f64_any(en_ref, tmp_dir)
            en_rms = active_rms(en_samples, EXPECTED_SAMPLE_RATE)
            target_rms = max(dry_orig_rms, en_rms)

        # 1. Varispeed + rubberband pitch/formant
        pitch_cfg = fx_chain.get("pitch") or {}
        varispeed = float(pitch_cfg.get("varispeed", 1.0))
        semitones = float(pitch_cfg.get("semitones", 0.0))
        formant = str(pitch_cfg.get("formant") or "preserved")

        pitch_filters: list[str] = []
        if abs(varispeed - 1.0) > 1e-4:
            vs_rate = max(1000, int(round(EXPECTED_SAMPLE_RATE * varispeed)))
            pitch_filters.append(f"asetrate={vs_rate}")
            pitch_filters.append(f"aresample={EXPECTED_SAMPLE_RATE}")
        if abs(semitones) > 1e-4:
            pf = 2.0 ** (semitones / 12.0)
            pitch_filters.append(f"rubberband=pitch={pf:.5f}:formant={formant}")

        tmp_base = tmp_dir / "base.wav"
        if pitch_filters:
            _run_ffmpeg_af(src_dry, tmp_base, ",".join(pitch_filters))
        else:
            shutil.copy2(src_dry, tmp_base)

        base_samples, sr = read_wav_mono_f64(tmp_base)

        # 2. EQ and parallel modulation (flanger/chorus)
        eq_filter = str(fx_chain.get("eq_filter") or "").strip()
        if eq_filter:
            tmp_eq = tmp_dir / "eq.wav"
            _run_ffmpeg_af(tmp_base, tmp_eq, eq_filter)
            dry_eq, _ = read_wav_mono_f64(tmp_eq)
        else:
            dry_eq = base_samples

        mod_cfg = fx_chain.get("mod") or {}
        mod_filter = str(mod_cfg.get("filter") or "").strip()
        wet_mix = float(mod_cfg.get("wet_mix", 0.0))
        voice_blend = float(mod_cfg.get("voice_blend", 0.0))
        reverb_blend = float(mod_cfg.get("reverb_blend", 0.0))

        if mod_filter and wet_mix > 0.0 and (voice_blend > 0.0 or reverb_blend > 0.0):
            af_mod = ",".join(f for f in (mod_filter, eq_filter) if f)
            tmp_mod = tmp_dir / "mod.wav"
            _run_ffmpeg_af(tmp_base, tmp_mod, af_mod)
            mod_samples, _ = read_wav_mono_f64(tmp_mod)
            n = min(len(dry_eq), len(mod_samples))
            dry_eq = dry_eq[:n]
            mod_samples = mod_samples[:n]
            voice = dry_eq + (wet_mix * voice_blend) * mod_samples
            mod_for_reverb = dry_eq + (wet_mix * reverb_blend) * mod_samples
        else:
            voice = dry_eq
            mod_for_reverb = dry_eq

        # 2b. Optional delayed/pitch-shifted overlapping voice layers
        voice_layers = fx_chain.get("voice_layers")
        if isinstance(voice_layers, list) and voice_layers:
            max_delay_samples = max(
                int(round(float(layer.get("delay_ms", 0.0)) * sr / 1000.0))
                for layer in voice_layers
            )
            layered_voice = np.zeros(len(voice) + max_delay_samples, dtype=np.float64)
            layered_rev = np.zeros(len(mod_for_reverb) + max_delay_samples, dtype=np.float64)
            layered_voice[: len(voice)] = voice
            layered_rev[: len(mod_for_reverb)] = mod_for_reverb

            for idx, layer in enumerate(voice_layers):
                l_delay = int(round(float(layer.get("delay_ms", 0.0)) * sr / 1000.0))
                l_semi = float(layer.get("semitones", 0.0))
                l_formant = str(layer.get("formant") or "preserved")
                l_gain = float(layer.get("gain", 0.5))
                if abs(l_semi) > 1e-4:
                    l_pf = 2.0 ** (l_semi / 12.0)
                    l_af = f"rubberband=pitch={l_pf:.5f}:formant={l_formant}"
                    if eq_filter:
                        l_af = f"{l_af},{eq_filter}"
                    tmp_layer = tmp_dir / f"layer_{idx}.wav"
                    _run_ffmpeg_af(tmp_base, tmp_layer, l_af)
                    layer_samples, _ = read_wav_mono_f64(tmp_layer)
                else:
                    layer_samples = dry_eq.copy()

                l_hp = layer.get("hp_hz")
                l_lp = layer.get("lp_hz")
                if l_hp is not None or l_lp is not None:
                    layer_samples = _bandpass_fft(
                        layer_samples,
                        sr,
                        float(l_hp or 0.0),
                        float(l_lp or (sr * 0.49)),
                    )

                end = l_delay + len(layer_samples)
                if end > len(layered_voice):
                    layered_voice = np.pad(layered_voice, (0, end - len(layered_voice)))
                if end > len(layered_rev):
                    layered_rev = np.pad(layered_rev, (0, end - len(layered_rev)))
                layered_voice[l_delay:end] += l_gain * layer_samples
                layered_rev[l_delay:end] += l_gain * layer_samples

            voice = layered_voice
            mod_for_reverb = layered_rev

        # 2c. Optional low-passed demonic sub-growl layer (zero metallic highs)
        demonic_cfg = fx_chain.get("demonic")
        if isinstance(demonic_cfg, dict) and float(demonic_cfg.get("sub_growl_gain", 0.0)) > 0.0:
            voice = _blend_demonic_sub_growl(voice, sr, demonic_cfg, tmp_dir)
            mod_for_reverb = _blend_demonic_sub_growl(mod_for_reverb, sr, demonic_cfg, tmp_dir)

        # 3. Speech-ducked pre-delayed convolution reverb (with optional wet-send chorus)
        wet_chorus = str(reverb_cfg.get("wet_chorus") or "").strip()
        if wet_chorus:
            tmp_rin = tmp_dir / "rin.wav"
            tmp_rch = tmp_dir / "rch.wav"
            write_wav_mono_s16(tmp_rin, soft_limit(mod_for_reverb, 10.0 ** (max_peak_db / 20.0)), sr)
            _run_ffmpeg_af(tmp_rin, tmp_rch, wet_chorus)
            rev_in, _ = read_wav_mono_f64(tmp_rch)
            if len(rev_in) > len(mod_for_reverb):
                rev_in = rev_in[: len(mod_for_reverb)]
            elif len(rev_in) < len(mod_for_reverb):
                rev_in = np.pad(rev_in, (0, len(mod_for_reverb) - len(rev_in)))
        else:
            rev_in = mod_for_reverb

        tail_samples = int(round(float(reverb_cfg["tail_s"]) * sr))
        predelay_ms = float(reverb_cfg.get("predelay_ms", 32.0))
        wet_scale = float(reverb_cfg.get("wet_scale", 0.55))
        duck_strength = float(reverb_cfg.get("duck_strength", 0.50))
        wet_reverb = build_wet_reverb(
            rev_in,
            reverb_cfg,
            sr,
            predelay_ms=predelay_ms,
            wet_scale=wet_scale,
            duck_strength=duck_strength,
        )
        main_len = len(voice) + tail_samples
        if len(wet_reverb) > main_len:
            wet_reverb = wet_reverb[:main_len]
        elif len(wet_reverb) < main_len:
            wet_reverb = np.pad(wet_reverb, (0, main_len - len(wet_reverb)))
        reverb_main = float(reverb_cfg["dry_gain"]) * np.pad(voice, (0, tail_samples)) + wet_reverb

        # 4. Optional reverse pre-echo and speech-ducked post-echo
        post_cfg = fx_chain.get("post_echo")
        post_pad_s = float(post_cfg.get("pad_s", 0.0)) if isinstance(post_cfg, dict) else 0.0
        extra_tail = int(round(post_pad_s * sr))

        pre_cfg = fx_chain.get("pre_echo")
        if isinstance(pre_cfg, dict):
            pre_echo, lead = _apply_misc_vos_pre_echo(voice, main_len, extra_tail, sr, pre_cfg)
        else:
            lead = 0
            pre_echo = None

        out_len = lead + main_len + extra_tail
        mixed = np.zeros(out_len, dtype=np.float64)
        mixed[lead : lead + main_len] = reverb_main
        if pre_echo is not None:
            mixed += pre_echo

        if isinstance(post_cfg, dict) and post_cfg.get("taps_ms_gain"):
            mixed += _apply_misc_vos_post_echo(voice, lead, out_len, sr, post_cfg)

        # 5. Active-RMS loudness match + soft limiter -> atomic write
        mixed = match_active_loudness(
            mixed,
            sr,
            target_rms,
            speech_slice=slice(lead, lead + len(voice)),
            max_peak_db=max_peak_db,
        )
        write_wav_mono_s16(dst_wav, mixed, sr)


def apply_echo_filter(wav_path: Path, echo_filter: str, pad_s: float = 0.0) -> None:
    """Apply an ffmpeg echo/delay filter (e.g. aecho) to a mono 16-bit 22050 Hz WAV atomically."""
    if pad_s > 0.0:
        af = f"apad=pad_dur={pad_s:.2f},{echo_filter},alimiter=limit=0.94"
    else:
        af = f"{echo_filter},alimiter=limit=0.94"
    tmp_path = wav_path.with_suffix(".echo.tmp.wav")
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(wav_path),
                "-af",
                af,
                "-ar",
                str(EXPECTED_SAMPLE_RATE),
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                str(tmp_path),
            ],
            check=True,
        )
        tmp_path.replace(wav_path)
    except BaseException:
        tmp_path.unlink(missing_ok=True)
        raise


def _find_voice_entry(profiles_path: Path, voice: str) -> tuple[str, dict[str, Any]] | None:
    if not profiles_path.is_file():
        return None
    data = json.loads(profiles_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return None
    voice_lower = voice.strip().lower()
    for key, val in data.items():
        if str(key).strip().lower() == voice_lower and isinstance(val, dict):
            return str(key), val
    return None


def _uses_subprofiles(entry: dict[str, Any]) -> bool:
    return isinstance(entry.get("subprofiles"), dict) and not isinstance(entry.get("sound_profile"), dict)


def _resolve_subprofile_for_stem(
    entry: dict[str, Any],
    stem: str,
    variant_id: str | None = None,
) -> dict[str, Any] | None:
    subprofiles = entry.get("subprofiles")
    if not isinstance(subprofiles, dict):
        return None
    stem_upper = stem.strip().upper()
    for sub_name, sub in subprofiles.items():
        if not isinstance(sub, dict):
            continue
        files = sub.get("files")
        if not isinstance(files, list):
            continue
        stems = {Path(str(f)).stem.upper() for f in files if f}
        if stem_upper not in stems:
            continue
        active_profile = sub.get("sound_profile")
        if not isinstance(active_profile, dict):
            return None
        if variant_id is not None:
            variants = sub.get("fx_variants")
            if not isinstance(variants, dict) or variant_id not in variants:
                raise ValueError(
                    f"Variant '{variant_id}' not found in subprofile '{sub_name}' for stem '{stem}'"
                )
            chosen = variants[variant_id]
            if not isinstance(chosen, dict):
                raise ValueError(
                    f"Variant '{variant_id}' in subprofile '{sub_name}' must be an object"
                )
            return chosen
        return active_profile
    return None


def _find_case_insensitive_dir(base_dir: Path, name: str) -> Path | None:
    if not base_dir.is_dir():
        return None
    target = name.strip().lower()
    for entry in base_dir.iterdir():
        if entry.is_dir() and entry.name.lower() == target:
            return entry
    return None


def _find_case_insensitive_wav(directory: Path | None, stem: str) -> Path | None:
    if directory is None or not directory.is_dir():
        return None
    target = f"{stem.strip()}.wav".lower()
    for entry in directory.iterdir():
        if entry.is_file() and entry.name.lower() == target:
            return entry
    return None


def collect_wav_files(voice_dir: Path, files_arg: str | None) -> list[Path]:
    """Collect target WAV files in local/snd/<Voice>/Polish, optionally filtered by stems."""
    if not voice_dir.is_dir():
        raise FileNotFoundError(f"Voice Polish directory not found: {voice_dir}")
    wavs = sorted(p for p in voice_dir.iterdir() if p.is_file() and p.suffix.lower() == ".wav")
    if not files_arg:
        return wavs
    wanted = {s.strip().upper() for s in files_arg.split(",") if s.strip()}
    return [p for p in wavs if p.stem.upper() in wanted]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Apply sound_profile FX from voice_profiles.json to Polish WAV files."
    )
    parser.add_argument("--voice", required=True, help="Voice directory name (e.g. GUARD2, GUARD3)")
    parser.add_argument("--files", help="Comma-separated list of file stems to process")
    parser.add_argument(
        "--preset",
        choices=sorted(BUILTIN_PRESETS),
        help="Optional built-in FX preset overriding voice_profiles.json",
    )
    parser.add_argument(
        "--variant",
        help="Optional subprofile fx_variants ID (e.g. v2_ghost_hall_cCc) without modifying voice_profiles.json",
    )
    parser.add_argument(
        "--dry-dir",
        type=Path,
        default=None,
        help="Directory containing clean dry WAVs (default: <REPO_DIR>/dub_work/dry/<Voice> when present)",
    )
    parser.add_argument(
        "--undo-preset",
        action="append",
        choices=sorted(BUILTIN_PRESETS),
        default=[],
        help="Undo previously applied built-in preset(s) via deconvolution before applying target preset",
    )
    parser.add_argument(
        "--only-undo",
        action="store_true",
        help="Only undo --undo-preset without applying a new preset",
    )
    parser.add_argument(
        "--profiles",
        type=Path,
        default=None,
        help="Path to voice_profiles.json (default: <REPO_DIR>/dub_work/voice_profiles.json)",
    )
    parser.add_argument(
        "--manifest",
        type=Path,
        default=None,
        help="Path to manifest.json (default: <REPO_DIR>/dub_work/manifest.json)",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Re-apply sound_profile even if manifest already records the same preset_hash",
    )
    parser.add_argument("--dry-run", action="store_true", help="Report files without modifying")
    args = parser.parse_args(argv)

    profiles_path = (
        args.profiles
        if args.profiles is not None
        else (REPO_DIR / "dub_work" / "voice_profiles.json")
    )
    manifest_path = (
        args.manifest
        if args.manifest is not None
        else (REPO_DIR / "dub_work" / "manifest.json")
    )

    entry_pair = _find_voice_entry(profiles_path, args.voice)
    uses_subprofiles = entry_pair is not None and _uses_subprofiles(entry_pair[1])

    if uses_subprofiles:
        voice_name, voice_entry = entry_pair
        if args.undo_preset or args.only_undo:
            print(
                f"--undo-preset/--only-undo is not supported for subprofiles voice '{voice_name}'.",
                file=sys.stderr,
            )
            return 1
        if not args.files or not args.files.strip():
            print(
                f"--files is strictly required for subprofiles voice '{voice_name}'.",
                file=sys.stderr,
            )
            return 1
        requested_stems = [s.strip() for s in args.files.split(",") if s.strip()]
        if not requested_stems:
            print(f"No stems provided in --files for '{voice_name}'.", file=sys.stderr)
            return 1

        stem_profiles: dict[str, dict[str, Any]] = {}
        for req_stem in requested_stems:
            try:
                resolved = _resolve_subprofile_for_stem(
                    voice_entry, req_stem, variant_id=args.variant
                )
            except ValueError as exc:
                print(str(exc), file=sys.stderr)
                return 1
            if resolved is None:
                print(
                    f"Scope guard: stem '{req_stem}' is not registered under an active "
                    f"subprofile with sound_profile in '{voice_name}'.",
                    file=sys.stderr,
                )
                return 1
            active_prof = BUILTIN_PRESETS[args.preset] if args.preset else resolved
            try:
                validate_sound_profile(active_prof)
            except ValueError as exc:
                print(f"Invalid sound_profile for {voice_name}/{req_stem}: {exc}", file=sys.stderr)
                return 1
            stem_profiles[req_stem.upper()] = active_prof
    else:
        if args.variant:
            print(
                f"--variant is only supported for voices with subprofiles ('{args.voice}' does not use subprofiles).",
                file=sys.stderr,
            )
            return 1
        if args.preset:
            voice_name = args.voice.strip()
            profile = BUILTIN_PRESETS[args.preset]
        else:
            voice_name, profile = load_voice_sound_profile(profiles_path, args.voice)
        try:
            reverb_cfg = validate_sound_profile(profile)
        except ValueError as exc:
            print(f"Invalid sound_profile for {voice_name}: {exc}", file=sys.stderr)
            return 1
        stem_profiles = {}

    if args.dry_dir is not None:
        if not args.dry_dir.is_dir():
            print(f"--dry-dir does not exist: {args.dry_dir}", file=sys.stderr)
            return 1
        dry_dir: Path | None = args.dry_dir
    else:
        dry_dir = _find_case_insensitive_dir(REPO_DIR / "dub_work" / "dry", voice_name)

    en_ref_dir = _find_case_insensitive_dir(REPO_DIR / "dub_work" / "ref", voice_name)
    en_src_dir = _find_case_insensitive_dir(REPO_DIR / "dub_work" / "src", voice_name)

    manifest_items: dict[str, Any] = {}
    if manifest_path.is_file():
        manifest_items = json.loads(manifest_path.read_text(encoding="utf-8")).get("items", {})

    voice_dir = REPO_DIR / "local" / "snd" / voice_name / "Polish"
    wavs = collect_wav_files(voice_dir, args.files)
    if not wavs:
        print(f"No matching WAV files found in {voice_dir}", file=sys.stderr)
        return 1

    if uses_subprofiles:
        found_stems = {p.stem.upper() for p in wavs}
        missing_stems = [s for s in stem_profiles if s not in found_stems]
        if missing_stems:
            print(
                f"Requested stem(s) not found in {voice_dir}: {', '.join(missing_stems)}",
                file=sys.stderr,
            )
            return 1

    undo_steps = [
        (
            name,
            BUILTIN_PRESETS[name]["fx_chain"]["reverb"],
            build_dungeon_ir(BUILTIN_PRESETS[name]["fx_chain"]["reverb"], EXPECTED_SAMPLE_RATE),
        )
        for name in args.undo_preset
    ]

    if uses_subprofiles:
        print(
            f"voice={voice_name} subprofiles=True variant={args.variant or 'default'} "
            f"files={len(wavs)} force={args.force} dry_run={args.dry_run}"
        )
    else:
        profile_hash = compute_sound_profile_hash(profile)
        preset_name = str(profile.get("preset_name") or reverb_cfg.get("type"))
        print(
            f"voice={voice_name} preset={preset_name} hash={profile_hash} "
            f"undo={args.undo_preset} files={len(wavs)} force={args.force} dry_run={args.dry_run}"
        )

    manifest_updates: dict[str, tuple[float, str | None, str | None]] = {}
    skipped = 0
    processed_count = 0

    for wav_path in wavs:
        fname_lower = wav_path.name.lower()
        active_profile = (
            stem_profiles[wav_path.stem.upper()] if uses_subprofiles else profile
        )
        active_reverb = active_profile["fx_chain"]["reverb"]
        active_hash = compute_sound_profile_hash(active_profile)
        active_preset_name = str(active_profile.get("preset_name") or active_reverb.get("type"))

        if (
            not args.force
            and not args.only_undo
            and not args.undo_preset
            and _is_already_applied_in_manifest(manifest_items, voice_name, fname_lower, active_hash)
        ):
            skipped += 1
            continue

        dry_match = _find_case_insensitive_wav(dry_dir, wav_path.stem)
        src_wav = dry_match if dry_match is not None else wav_path

        if args.dry_run:
            processed_count += 1
            continue

        fx_chain = active_profile.get("fx_chain") or {}
        if not args.only_undo and fx_chain.get("engine") == MISC_VOS_ENGINE:
            en_ref = _find_case_insensitive_wav(en_ref_dir, wav_path.stem)
            if en_ref is None:
                en_ref = _find_case_insensitive_wav(en_src_dir, wav_path.stem)
            render_profile_to_wav(src_wav, wav_path, active_profile, en_ref=en_ref)
            with wave.open(str(wav_path), "rb") as wf:
                new_dur = wf.getnframes() / float(wf.getframerate())
            manifest_updates[fname_lower] = (new_dur, active_preset_name, active_hash)
            processed_count += 1
            continue

        samples, sr = read_wav_mono_f64(src_wav)
        cur = samples
        for _, u_cfg, u_ir in undo_steps:
            cur = undo_convolution_reverb(cur, u_ir, u_cfg, sr)
        ir = build_dungeon_ir(active_reverb, EXPECTED_SAMPLE_RATE)
        processed = cur if args.only_undo else apply_convolution_reverb(cur, ir, active_reverb, sr)
        if not args.only_undo and fx_chain.get("pre_echo"):
            processed = apply_c_C_c_echo(
                dry_base=cur,
                reverb_base=processed,
                sr=sr,
                pre_echo_cfg=fx_chain["pre_echo"],
                post_echo_cfg=fx_chain.get("post_echo"),
            )
            write_wav_mono_s16(wav_path, processed, sr)
            new_dur = len(processed) / float(sr)
        else:
            write_wav_mono_s16(wav_path, processed, sr)
            echo_filter = fx_chain.get("echo_filter")
            if not args.only_undo and echo_filter:
                echo_pad_s = float(fx_chain.get("echo_pad_s") or 0.0)
                apply_echo_filter(wav_path, str(echo_filter), echo_pad_s)
                with wave.open(str(wav_path), "rb") as wf:
                    new_dur = wf.getnframes() / float(wf.getframerate())
            else:
                new_dur = len(processed) / float(sr)
        if args.only_undo:
            manifest_updates[fname_lower] = (new_dur, None, None)
        else:
            manifest_updates[fname_lower] = (new_dur, active_preset_name, active_hash)
        processed_count += 1

    if not args.dry_run and manifest_updates:
        _update_manifest_sound_profile(manifest_path, voice_name, manifest_updates)

    print(
        f"Done: {'checked' if args.dry_run else 'processed'} {processed_count} WAV files "
        f"(skipped={skipped}) for {voice_name}."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
