#!/usr/bin/env python3
"""Konfiguracja ścieżek i zmiennych środowiskowych pipeline'u dubbingu AI.

Wszystkie ścieżki robocze i pliki stanu są rozstrzygane z argumentów CLI,
zmiennych środowiskowych lub pliku `.env` (z reużyciem `scripts/game_paths.py`),
bez hardcodowanych ścieżek.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping

from scripts import game_paths

DEFAULT_REPO_DIR = Path(__file__).resolve().parent.parent.parent

_TRUTHY_VALUES = frozenset({"1", "true", "yes", "on"})


def _resolve_path_var(
    var_name: str,
    default_path: Path,
    repo_dir: Path,
    overrides: Mapping[str, Any] | None = None,
    override_key: str | None = None,
) -> Path:
    if overrides and override_key and overrides.get(override_key) is not None:
        raw = Path(str(overrides[override_key])).expanduser()
        return raw if raw.is_absolute() else (repo_dir / raw)

    env_val = game_paths.read_env_var(var_name, repo_dir=repo_dir)
    if env_val:
        raw = Path(env_val).expanduser()
        return raw if raw.is_absolute() else (repo_dir / raw)
    return default_path


def _parse_bool_var(
    var_name: str,
    default: bool,
    repo_dir: Path,
    overrides: Mapping[str, Any] | None = None,
    override_key: str | None = None,
) -> bool:
    if overrides and override_key and overrides.get(override_key) is not None:
        val = overrides[override_key]
        if isinstance(val, bool):
            return val
        return str(val).strip().lower() in _TRUTHY_VALUES

    env_val = game_paths.read_env_var(var_name, repo_dir=repo_dir)
    if env_val is None:
        return default
    return env_val.strip().lower() in _TRUTHY_VALUES


@dataclass(frozen=True)
class PipelineConfig:
    """Rozstrzygnięta konfiguracja ścieżek i flag pipeline'u QA dubbingu."""

    repo_dir: Path
    game_dir: Path | None
    dub_work_dir: Path
    local_snd_dir: Path
    overrides_dir: Path
    stt_dir: Path
    candidates_dir: Path
    voice_profiles_path: Path
    sync_policy_path: Path
    review_state_path: Path
    review_export_path: Path
    batch_queue_path: Path
    pipeline_state_path: Path
    tts_lexicon_path: Path
    qa_baselines_path: Path
    glossary_path: Path
    glossary_proposals_path: Path
    elevenlabs_api_key: str | None
    tts_mock: bool

    @classmethod
    def from_env(
        cls,
        repo_dir: Path | str | None = None,
        overrides: Mapping[str, Any] | None = None,
    ) -> "PipelineConfig":
        """Buduje konfigurację na podstawie CLI overrides, env, .env i domyślnych relacji."""
        explicit_repo = overrides.get("repo_dir") if overrides else None
        if repo_dir is not None:
            resolved_repo = Path(repo_dir).expanduser().resolve()
        elif explicit_repo is not None:
            resolved_repo = Path(str(explicit_repo)).expanduser().resolve()
        else:
            env_repo = game_paths.read_env_var("THIEF_REPO_DIR", repo_dir=DEFAULT_REPO_DIR)
            resolved_repo = (
                Path(env_repo).expanduser().resolve() if env_repo else DEFAULT_REPO_DIR
            )

        explicit_game_dir_raw = overrides.get("game_dir") if overrides else None
        explicit_game_dir = (
            Path(str(explicit_game_dir_raw)).expanduser()
            if explicit_game_dir_raw is not None
            else None
        )
        resolved_game_dir = game_paths.resolve_game_dir(
            explicit_game_dir, repo_dir=resolved_repo
        )

        dub_work_dir = _resolve_path_var(
            "THIEF_DUB_WORK_DIR",
            resolved_repo / "dub_work",
            resolved_repo,
            overrides=overrides,
            override_key="dub_work_dir",
        )
        local_snd_dir = _resolve_path_var(
            "THIEF_LOCAL_SND_DIR",
            resolved_repo / "local" / "snd",
            resolved_repo,
            overrides=overrides,
            override_key="local_snd_dir",
        )
        overrides_dir = _resolve_path_var(
            "THIEF_OVERRIDES_DIR",
            dub_work_dir / "overrides",
            resolved_repo,
            overrides=overrides,
            override_key="overrides_dir",
        )
        stt_dir = _resolve_path_var(
            "THIEF_STT_DIR",
            dub_work_dir / "stt",
            resolved_repo,
            overrides=overrides,
            override_key="stt_dir",
        )
        candidates_dir = _resolve_path_var(
            "THIEF_CANDIDATES_DIR",
            dub_work_dir / "candidates",
            resolved_repo,
            overrides=overrides,
            override_key="candidates_dir",
        )
        voice_profiles_path = _resolve_path_var(
            "THIEF_VOICE_PROFILES",
            dub_work_dir / "voice_profiles.json",
            resolved_repo,
            overrides=overrides,
            override_key="voice_profiles_path",
        )
        sync_policy_path = _resolve_path_var(
            "THIEF_SYNC_POLICY",
            dub_work_dir / "sync_policy.json",
            resolved_repo,
            overrides=overrides,
            override_key="sync_policy_path",
        )
        review_state_path = _resolve_path_var(
            "THIEF_REVIEW_STATE",
            dub_work_dir / "review_state.json",
            resolved_repo,
            overrides=overrides,
            override_key="review_state_path",
        )
        review_export_path = _resolve_path_var(
            "THIEF_REVIEW_EXPORT",
            dub_work_dir / "review_flagged.txt",
            resolved_repo,
            overrides=overrides,
            override_key="review_export_path",
        )
        batch_queue_path = _resolve_path_var(
            "THIEF_BATCH_QUEUE",
            dub_work_dir / "batch_queue.json",
            resolved_repo,
            overrides=overrides,
            override_key="batch_queue_path",
        )
        pipeline_state_path = _resolve_path_var(
            "THIEF_PIPELINE_STATE",
            dub_work_dir / "pipeline_state.json",
            resolved_repo,
            overrides=overrides,
            override_key="pipeline_state_path",
        )
        tts_lexicon_path = _resolve_path_var(
            "THIEF_TTS_LEXICON",
            dub_work_dir / "tts_lexicon.json",
            resolved_repo,
            overrides=overrides,
            override_key="tts_lexicon_path",
        )
        qa_baselines_path = _resolve_path_var(
            "THIEF_QA_BASELINES",
            dub_work_dir / "qa_baselines.json",
            resolved_repo,
            overrides=overrides,
            override_key="qa_baselines_path",
        )
        glossary_path = _resolve_path_var(
            "THIEF_GLOSSARY_PATH",
            resolved_repo / "GLOSSARY.md",
            resolved_repo,
            overrides=overrides,
            override_key="glossary_path",
        )
        glossary_proposals_path = _resolve_path_var(
            "THIEF_GLOSSARY_PROPOSALS",
            dub_work_dir / "glossary_proposals.md",
            resolved_repo,
            overrides=overrides,
            override_key="glossary_proposals_path",
        )

        api_key_override = overrides.get("elevenlabs_api_key") if overrides else None
        elevenlabs_api_key = (
            str(api_key_override).strip()
            if api_key_override is not None
            else game_paths.read_env_var("ELEVENLABS_API_KEY", repo_dir=resolved_repo)
        )

        tts_mock = _parse_bool_var(
            "THIEF_TTS_MOCK",
            default=False,
            repo_dir=resolved_repo,
            overrides=overrides,
            override_key="tts_mock",
        )

        return cls(
            repo_dir=resolved_repo,
            game_dir=resolved_game_dir,
            dub_work_dir=dub_work_dir,
            local_snd_dir=local_snd_dir,
            overrides_dir=overrides_dir,
            stt_dir=stt_dir,
            candidates_dir=candidates_dir,
            voice_profiles_path=voice_profiles_path,
            sync_policy_path=sync_policy_path,
            review_state_path=review_state_path,
            review_export_path=review_export_path,
            batch_queue_path=batch_queue_path,
            pipeline_state_path=pipeline_state_path,
            tts_lexicon_path=tts_lexicon_path,
            qa_baselines_path=qa_baselines_path,
            glossary_path=glossary_path,
            glossary_proposals_path=glossary_proposals_path,
            elevenlabs_api_key=elevenlabs_api_key or None,
            tts_mock=tts_mock,
        )

    def to_dict(self, include_secrets: bool = False) -> dict[str, Any]:
        """Serializuje konfigurację do słownika JSON-safe."""
        api_key_repr: str | None
        if include_secrets:
            api_key_repr = self.elevenlabs_api_key
        elif self.elevenlabs_api_key:
            api_key_repr = "<configured>"
        else:
            api_key_repr = None

        return {
            "repo_dir": str(self.repo_dir),
            "game_dir": str(self.game_dir) if self.game_dir is not None else None,
            "dub_work_dir": str(self.dub_work_dir),
            "local_snd_dir": str(self.local_snd_dir),
            "overrides_dir": str(self.overrides_dir),
            "stt_dir": str(self.stt_dir),
            "candidates_dir": str(self.candidates_dir),
            "voice_profiles_path": str(self.voice_profiles_path),
            "sync_policy_path": str(self.sync_policy_path),
            "review_state_path": str(self.review_state_path),
            "review_export_path": str(self.review_export_path),
            "batch_queue_path": str(self.batch_queue_path),
            "pipeline_state_path": str(self.pipeline_state_path),
            "tts_lexicon_path": str(self.tts_lexicon_path),
            "qa_baselines_path": str(self.qa_baselines_path),
            "glossary_path": str(self.glossary_path),
            "glossary_proposals_path": str(self.glossary_proposals_path),
            "elevenlabs_api_key": api_key_repr,
            "tts_mock": self.tts_mock,
        }


def lookup_voice_profile(voice_profiles_path: Path, voice: str) -> dict[str, Any] | None:
    """Wyszukuje wpis głosu (case-insensitive) w `voice_profiles.json`."""
    if not voice_profiles_path.is_file():
        return None
    data = json.loads(voice_profiles_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        return None
    voice_lower = voice.strip().lower()
    for key, val in data.items():
        if str(key).strip().lower() == voice_lower and isinstance(val, dict):
            return val
    return None


def lookup_sound_profile(
    voice_profiles_path: Path,
    voice: str,
    stem: str | None = None,
) -> dict[str, Any] | None:
    """Wyszukuje sekcję `sound_profile` dla głosu (lub subprofile po `stem`) w `voice_profiles.json`."""
    entry = lookup_voice_profile(voice_profiles_path, voice)
    if entry is None:
        return None
    profile = entry.get("sound_profile")
    if isinstance(profile, dict):
        return profile
    if stem is not None:
        subprofiles = entry.get("subprofiles")
        if isinstance(subprofiles, dict):
            stem_upper = stem.strip().upper()
            for sub in subprofiles.values():
                if not isinstance(sub, dict):
                    continue
                files = sub.get("files")
                if not isinstance(files, list):
                    continue
                stems = {Path(str(f)).stem.upper() for f in files if f}
                if stem_upper in stems:
                    sub_profile = sub.get("sound_profile")
                    return sub_profile if isinstance(sub_profile, dict) else None
    return None


def find_case_insensitive_dir(base_dir: Path, name: str) -> Path | None:
    """Wyszukuje podkatalog w `base_dir` niezależnie od wielkości liter."""
    if not base_dir.is_dir():
        return None
    target_lower = name.strip().lower()
    for entry in base_dir.iterdir():
        if entry.is_dir() and entry.name.lower() == target_lower:
            return entry
    return None


def find_case_insensitive_wav(directory: Path, stem: str) -> Path | None:
    """Wyszukuje plik `<stem>.wav` w `directory` niezależnie od wielkości liter."""
    if not directory.is_dir():
        return None
    target_lower = f"{stem.strip()}.wav".lower()
    for entry in directory.iterdir():
        if entry.is_file() and entry.name.lower() == target_lower:
            return entry
    return None


def find_en_wav(config: PipelineConfig, voice: str, stem: str) -> Path | None:
    """Wyszukuje źródłowy plik EN WAV w `dub_work/src/<Voice>/<STEM>.wav` (case-insensitive)."""
    en_voice_dir = find_case_insensitive_dir(config.dub_work_dir / "src", voice)
    if en_voice_dir is None:
        return None
    return find_case_insensitive_wav(en_voice_dir, stem)


def build_arg_parser(add_help: bool = True) -> argparse.ArgumentParser:
    """Tworzy parser wspólnych argumentów konfiguracyjnych CLI."""
    parser = argparse.ArgumentParser(
        description="Rozstrzyganie konfiguracji pipeline'u dubbingu AI.",
        add_help=add_help,
    )
    parser.add_argument("--repo-dir", type=Path, default=None, help="Katalog główny repozytorium")
    parser.add_argument("--game-dir", type=Path, default=None, help="Katalog instalacji gry (KEX)")
    parser.add_argument("--dub-work-dir", type=Path, default=None, help="Katalog dub_work")
    parser.add_argument("--local-snd-dir", type=Path, default=None, help="Katalog local/snd")
    parser.add_argument("--tts-lexicon", dest="tts_lexicon_path", type=Path, default=None, help="Ścieżka do tts_lexicon.json")
    parser.add_argument("--tts-mock", action="store_true", default=None, help="Wymuś tryb mock TTS")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    parser.add_argument("--json", action="store_true", help="Wypisz konfigurację jako JSON")
    args = parser.parse_args(argv)
    overrides = {
        k: v
        for k, v in vars(args).items()
        if k not in {"json"} and v is not None
    }
    cfg = PipelineConfig.from_env(overrides=overrides)
    if args.json:
        print(json.dumps(cfg.to_dict(), ensure_ascii=False, indent=2))
    else:
        for key, val in cfg.to_dict().items():
            print(f"{key}={val}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
