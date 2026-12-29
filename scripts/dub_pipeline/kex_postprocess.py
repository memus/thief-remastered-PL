#!/usr/bin/env python3
"""Deterministyczny łańcuch post-processingu KEX dla wybranego kandydata WAV.

Kolejność:
1. Konwersja surowego WAV kandydata do `pcm_s16le`, `22050 Hz`, `mono` (ffmpeg).
2. Aplikacja `sound_profile` z `voice_profiles.json` (jeśli skonfigurowany dla głosu).
3. Dla kwestii `must-sync` (z `sync_policy.json`): przyspieszenie `atempo` tak, aby `dur_pl <= sync_limit_s` (max EN/DE/FR, fallback `dur_en`).
4. Weryfikacja końcowa `probe_wav` + `is_valid_kex_format` oraz czasu `must-sync`.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts import apply_atempo, apply_sound_profile
from scripts.dub_pipeline.config import (
    PipelineConfig,
    find_en_wav,
    lookup_sound_profile,
)
from scripts.dub_pipeline.runtime import run_media_subprocess


class KexVerifyError(RuntimeError):
    """Błąd weryfikacji KEX (format lub przekroczony czas must-sync)."""


@dataclass(frozen=True)
class KexPostprocessResult:
    """Wynik przejścia pojedynczego pliku przez łańcuch KEX."""

    output_wav: Path
    kex_verified: bool
    applied_sound_profile: str | None
    applied_atempo: float
    final_duration_s: float
    en_duration_s: float | None
    sync_mode: str
    sync_limit_s: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "output_wav": str(self.output_wav),
            "kex_verified": self.kex_verified,
            "applied_sound_profile": self.applied_sound_profile,
            "applied_atempo": round(self.applied_atempo, 4),
            "final_duration_s": round(self.final_duration_s, 3),
            "en_duration_s": round(self.en_duration_s, 3) if self.en_duration_s is not None else None,
            "sync_limit_s": round(self.sync_limit_s, 3) if self.sync_limit_s is not None else None,
            "sync_mode": self.sync_mode,
        }


def convert_to_kex_pcm(src_wav: Path, dst_wav: Path) -> None:
    """Konwertuje dowolny plik audio do docelowego formatu KEX: pcm_s16le 22050 Hz mono."""
    if not src_wav.is_file():
        raise FileNotFoundError(f"Brak źródłowego pliku WAV: {src_wav}")

    dst_wav.parent.mkdir(parents=True, exist_ok=True)
    tmp_wav = dst_wav.with_suffix(".kex.tmp.wav")
    try:
        run_media_subprocess(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(src_wav),
                "-ar",
                str(apply_sound_profile.EXPECTED_SAMPLE_RATE),
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                str(tmp_wav),
            ],
            text=True,
        )
        os.replace(tmp_wav, dst_wav)
    except BaseException:
        tmp_wav.unlink(missing_ok=True)
        raise


def _apply_voice_sound_profile(
    wav_path: Path,
    profile: dict[str, Any],
    en_ref: Path | None = None,
) -> str:
    try:
        reverb_cfg = apply_sound_profile.validate_sound_profile(profile)
    except ValueError as exc:
        raise KexVerifyError(f"Nieprawidłowy sound_profile: {exc}") from exc
    fx_chain = profile.get("fx_chain") or {}
    if fx_chain.get("engine") == "misc_vos_fx_v1":
        apply_sound_profile.render_profile_to_wav(
            wav_path, wav_path, profile, en_ref=en_ref
        )
        return str(profile.get("preset_name") or "misc_vos_fx_v1")
    ir = apply_sound_profile.build_dungeon_ir(
        reverb_cfg, apply_sound_profile.EXPECTED_SAMPLE_RATE
    )
    samples, sr = apply_sound_profile.read_wav_mono_f64(wav_path)
    processed = apply_sound_profile.apply_convolution_reverb(samples, ir, reverb_cfg, sr)
    if fx_chain.get("pre_echo"):
        processed = apply_sound_profile.apply_c_C_c_echo(
            dry_base=samples,
            reverb_base=processed,
            sr=sr,
            pre_echo_cfg=fx_chain["pre_echo"],
            post_echo_cfg=fx_chain.get("post_echo"),
        )
        apply_sound_profile.write_wav_mono_s16(wav_path, processed, sr)
    else:
        apply_sound_profile.write_wav_mono_s16(wav_path, processed, sr)
        echo_filter = fx_chain.get("echo_filter")
        if echo_filter:
            echo_pad_s = float(fx_chain.get("echo_pad_s") or 0.0)
            apply_sound_profile.apply_echo_filter(wav_path, str(echo_filter), echo_pad_s)
    return str(profile.get("preset_name") or "convolution_dungeon_discrete")


def _lookup_must_sync_limit(
    sync_policy_path: Path, voice: str, stem: str
) -> tuple[bool, float | None]:
    if not sync_policy_path.is_file():
        return False, None
    limits = apply_atempo.load_must_sync_limits(sync_policy_path)
    key = (voice.strip().lower(), stem.strip().upper())
    if key not in limits:
        return False, None
    return True, limits[key]


def run_kex_postprocess(
    raw_wav: Path,
    output_wav: Path,
    voice: str,
    stem: str,
    config: PipelineConfig | None = None,
    en_wav: Path | None = None,
) -> KexPostprocessResult:
    """Przepuszcza surowy WAV przez pełny łańcuch KEX i weryfikuje wynik."""
    cfg = config if config is not None else PipelineConfig.from_env()

    # 1. Konwersja do pcm_s16le 22050 Hz mono
    convert_to_kex_pcm(raw_wav, output_wav)

    resolved_en_wav = en_wav if en_wav is not None else find_en_wav(cfg, voice, stem)

    # 2. sound_profile (jeśli zdefiniowany dla głosu/stemu w voice_profiles.json)
    applied_profile: str | None = None
    profile = lookup_sound_profile(cfg.voice_profiles_path, voice, stem=stem)
    if profile is not None:
        applied_profile = _apply_voice_sound_profile(
            output_wav, profile, en_ref=resolved_en_wav
        )

    # 3. Selective must-sync atempo
    must_sync, configured_limit = _lookup_must_sync_limit(cfg.sync_policy_path, voice, stem)
    sync_mode = "must_sync" if must_sync else "free_duration"

    en_dur: float | None = None
    if resolved_en_wav is not None and resolved_en_wav.is_file():
        en_dur, _, _, _ = apply_atempo.probe_wav(resolved_en_wav)

    effective_limit: float | None = (
        apply_atempo.resolve_effective_sync_limit(configured_limit, en_dur)
        if must_sync
        else None
    )

    pl_dur, codec, sr, ch = apply_atempo.probe_wav(output_wav)
    applied_atempo_factor = 1.0

    if must_sync and effective_limit is not None and effective_limit > 0.0 and pl_dur > effective_limit:
        target_dur, factor = apply_atempo.compute_atempo_target_and_factor(
            pl_dur, effective_limit
        )
        apply_atempo.apply_atempo(output_wav, factor)
        applied_atempo_factor = factor

        pl_dur, codec, sr, ch = apply_atempo.probe_wav(output_wav)
        if pl_dur > effective_limit:
            factor2 = pl_dur / target_dur
            apply_atempo.apply_atempo(output_wav, factor2)
            applied_atempo_factor *= factor2
            pl_dur, codec, sr, ch = apply_atempo.probe_wav(output_wav)
        if pl_dur > effective_limit and effective_limit < 0.06:
            apply_atempo.trim_wav_duration(output_wav, target_dur)
            pl_dur, codec, sr, ch = apply_atempo.probe_wav(output_wav)

    # 4. Weryfikacja końcowa KEX
    if not apply_atempo.is_valid_kex_format(codec, sr, ch):
        raise KexVerifyError(
            f"Nieprawidłowy format KEX dla {output_wav}: {codec} {sr}Hz ch={ch}"
        )
    if must_sync and effective_limit is not None and pl_dur > effective_limit:
        raise KexVerifyError(
            f"Przekroczony czas must-sync po atempo dla {output_wav}: "
            f"PL={pl_dur:.3f}s > LIMIT={effective_limit:.3f}s"
        )

    return KexPostprocessResult(
        output_wav=output_wav,
        kex_verified=True,
        applied_sound_profile=applied_profile,
        applied_atempo=applied_atempo_factor,
        final_duration_s=pl_dur,
        en_duration_s=en_dur,
        sync_mode=sync_mode,
        sync_limit_s=effective_limit,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Uruchamia deterministyczny łańcuch KEX na pojedynczym pliku WAV."
    )
    parser.add_argument("--raw-wav", type=Path, required=True, help="Surowy WAV kandydata")
    parser.add_argument("--output-wav", type=Path, required=True, help="Docelowy WAV w local/snd")
    parser.add_argument("--voice", required=True, help="Nazwa głosu (np. Hammer3)")
    parser.add_argument("--stem", required=True, help="Stem kwestii (np. HM3BAK_1)")
    parser.add_argument("--en-wav", type=Path, default=None, help="Opcjonalna ścieżka do WAV EN")
    args = parser.parse_args(argv)

    result = run_kex_postprocess(
        raw_wav=args.raw_wav,
        output_wav=args.output_wav,
        voice=args.voice,
        stem=args.stem,
        en_wav=args.en_wav,
    )
    print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
