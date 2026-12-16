#!/usr/bin/env python3
"""Zarządzanie stanem pipeline'u (pipeline_state.json), reconcile oraz next_batch."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
from contextlib import nullcontext
from pathlib import Path
from typing import Any, Mapping

from scripts import apply_atempo, batch_queue
from scripts.dub_pipeline.atomic_io import (
    atomic_write_json,
    file_lock,
    locked_read_modify_write_json,
)
from scripts.dub_pipeline.config import PipelineConfig, find_en_wav
from scripts.dub_pipeline.dialogue_context import DialogueContextIndex
from scripts.dub_pipeline.kex_postprocess import run_kex_postprocess
from scripts.dub_pipeline.lexicon import LexiconEntry, load_lexicon, save_lexicon

SCHEMA_VERSION = 1
VALID_LINE_STATUSES = frozenset({"pending", "qa_passed", "manual_review", "human_accepted"})
VALID_BATCH_MODES = frozenset({"priority", "flagged_only", "unreviewed_only"})


def _now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def canonical_key(voice: str, stem: str) -> str:
    """Zwraca kanoniczny klucz linii `<voice_lower>/<stem_lower>`."""
    return f"{voice.strip().lower()}/{stem.strip().lower()}"


def validate_safe_name(value: str, field_name: str) -> str:
    """Waliduje nazwę (`voice` lub `stem`) przeciwko pustym wartościom i path traversal."""
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Parametr '{field_name}' nie może być pusty.")
    cleaned = value.strip()
    if (
        cleaned in {".", ".."}
        or ".." in cleaned
        or "/" in cleaned
        or "\\" in cleaned
        or "\x00" in cleaned
        or (os.sep and os.sep in cleaned)
        or (os.altsep and os.altsep in cleaned)
    ):
        raise ValueError(
            f"Parametr '{field_name}' zawiera niedozwolone znaki ścieżki: {value!r}"
        )
    return cleaned


def is_human_accepted(
    config: PipelineConfig,
    key: str,
    line: Mapping[str, Any] | None = None,
) -> bool:
    """Sprawdza blokadę `human_accepted` z priorytetem dla żywego review_state/batch_queue."""
    review_state = batch_queue.load_review_state(config.review_state_path)
    queue = batch_queue.load_batch_queue(config.batch_queue_path)

    reviewed_keys = {key_from_wav_path(p) for p in review_state.get("reviewed", [])}
    flagged_keys = {key_from_wav_path(p) for p in review_state.get("flagged", [])}

    q_status: str | None = None
    if isinstance(queue, dict):
        for item in queue.get("items", []):
            if isinstance(item, dict) and item.get("path") and key_from_wav_path(item["path"]) == key:
                q_status = item.get("status")
                break

    in_reviewed = key in reviewed_keys
    in_flagged = key in flagged_keys
    if in_flagged or q_status == "rework":
        return False

    if line is not None and line.get("status") == "human_accepted":
        return True

    return in_reviewed or q_status == "fixed"


def key_from_wav_path(path: str | Path) -> str:
    """Wyciąga kanoniczny klucz `<voice_lower>/<stem_lower>` ze ścieżki WAV."""
    raw = str(path)
    voice = batch_queue.extract_voice(raw)
    stem = Path(raw).stem
    return canonical_key(voice, stem)


def load_pipeline_state(path: Path | None = None) -> dict[str, Any]:
    """Wczytuje `pipeline_state.json` lub zwraca pustą strukturę v1."""
    target = path if path is not None else PipelineConfig.from_env().pipeline_state_path
    if not target.is_file():
        return {"schema_version": SCHEMA_VERSION, "updated_at": _now_iso(), "lines": {}}
    data = json.loads(target.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"Nieprawidłowy format pipeline_state.json: {target}")
    data.setdefault("schema_version", SCHEMA_VERSION)
    data.setdefault("lines", {})
    return data


def save_pipeline_state(
    state: dict[str, Any],
    path: Path | None = None,
    *,
    lock: bool = True,
) -> Path:
    """Atomowo zapisuje `pipeline_state.json` (.tmp + os.replace)."""
    target = path if path is not None else PipelineConfig.from_env().pipeline_state_path
    state["schema_version"] = SCHEMA_VERSION
    state["updated_at"] = _now_iso()
    return atomic_write_json(target, state, lock=lock)


def resolve_repo_rel(path_str: str, repo_dir: Path) -> Path:
    """Rozwiązuje ścieżkę względną względem katalogu repozytorium i odrzuca path traversal."""
    if not path_str or not str(path_str).strip():
        raise ValueError("Ścieżka względna nie może być pusta.")
    base = repo_dir.resolve()
    p = Path(path_str)
    resolved = p.resolve() if p.is_absolute() else (base / p).resolve()
    if not resolved.is_relative_to(base):
        raise ValueError(f"Ścieżka poza katalogiem repozytorium: {path_str!r}")
    return resolved


_resolve_repo_rel = resolve_repo_rel


def _to_repo_rel_str(path: Path, repo_dir: Path) -> str:
    try:
        return path.resolve().relative_to(repo_dir.resolve()).as_posix()
    except ValueError:
        return str(path)


def _find_override_file(overrides_dir: Path, voice: str) -> Path:
    if overrides_dir.is_dir():
        target_lower = f"{voice}.json".lower()
        for entry in overrides_dir.iterdir():
            if entry.is_file() and entry.name.lower() == target_lower:
                return entry
    return overrides_dir / f"{voice}.json"


def _update_override_text_tts(
    overrides_dir: Path,
    voice: str,
    stem: str,
    text_tts: str,
) -> None:
    ov_path = _find_override_file(overrides_dir, voice)

    def _modify(data: Any) -> dict[str, Any]:
        if not isinstance(data, dict):
            data = {"voice": voice, "items": {}}
        items = data.setdefault("items", {})
        matched_key = next((k for k in items if k.upper() == stem.upper()), stem.upper())
        entry = items.setdefault(matched_key, {})
        if isinstance(entry, dict):
            entry.setdefault("filename", f"{stem}.WAV")
            entry["text_tts"] = text_tts
        return data

    locked_read_modify_write_json(
        ov_path,
        _modify,
        default_factory=lambda: {"voice": voice, "items": {}},
    )


def _find_candidates_dir(candidates_dir: Path, voice: str, stem: str) -> Path | None:
    if not candidates_dir.is_dir():
        return None
    voice_dir = next(
        (d for d in candidates_dir.iterdir() if d.is_dir() and d.name.lower() == voice.lower()),
        None,
    )
    if voice_dir is None:
        return None
    return next(
        (d for d in voice_dir.iterdir() if d.is_dir() and d.name.lower() == stem.lower()),
        None,
    )


def _load_overrides_for_voice(overrides_dir: Path, voice: str) -> dict[str, dict[str, Any]]:
    ov_path = _find_override_file(overrides_dir, voice)
    if not ov_path.is_file():
        return {}
    data = json.loads(ov_path.read_text(encoding="utf-8"))
    items = data.get("items", {})
    return {
        k.upper(): v
        for k, v in items.items()
        if isinstance(v, dict)
    }


def _default_line_record(
    *,
    path: str,
    voice: str,
    stem: str,
    status: str = "pending",
    attempt_budget: int = 3,
) -> dict[str, Any]:
    return {
        "path": path,
        "voice": voice,
        "stem": stem,
        "status": status,
        "attempt_budget": attempt_budget,
        "attempts_used_in_turn": 0,
        "active_candidate": None,
        "deployed_candidate": None,
        "escalation_reason": None,
        "human_note": None,
        "synonym_substitutions": [],
        "candidates": [],
        "updated_at": _now_iso(),
    }


def reconcile(
    config: PipelineConfig | None = None,
    voice: str | None = None,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Uzgadnia stan człowieka (`review_state.json`, `batch_queue.json`) ze stanem AI."""
    cfg = config if config is not None else PipelineConfig.from_env()
    voice_filter = voice.strip().lower() if voice else None

    state_guard = nullcontext() if dry_run else file_lock(cfg.pipeline_state_path)
    queue_guard = nullcontext() if dry_run else file_lock(cfg.batch_queue_path)
    with state_guard, queue_guard:
        return _reconcile_locked(cfg, voice_filter=voice_filter, dry_run=dry_run)


def _reconcile_locked(
    cfg: PipelineConfig,
    *,
    voice_filter: str | None,
    dry_run: bool,
) -> dict[str, Any]:
    review_state = batch_queue.load_review_state(cfg.review_state_path)
    queue = batch_queue.load_batch_queue(cfg.batch_queue_path)
    pipeline_state = load_pipeline_state(cfg.pipeline_state_path)
    lexicon_entries = load_lexicon(cfg.tts_lexicon_path)

    lines: dict[str, dict[str, Any]] = (
        pipeline_state.get("lines")
        if dry_run and isinstance(pipeline_state.get("lines"), dict)
        else pipeline_state.setdefault("lines", {})
    )

    reviewed_by_key: dict[str, str] = {}
    for p in review_state.get("reviewed", []):
        k = key_from_wav_path(p)
        reviewed_by_key[k] = p

    flagged_by_key: dict[str, str] = {}
    for p in review_state.get("flagged", []):
        k = key_from_wav_path(p)
        flagged_by_key[k] = p

    queue_by_key: dict[str, dict[str, Any]] = {}
    if isinstance(queue, dict):
        for item in queue.get("items", []):
            if isinstance(item, dict) and item.get("path"):
                queue_by_key[key_from_wav_path(item["path"])] = item

    all_keys = set(lines.keys()) | set(reviewed_by_key.keys()) | set(flagged_by_key.keys()) | set(queue_by_key.keys())

    newly_accepted: list[str] = []
    reopened_for_rework: list[str] = []
    kex_finalized_from_candidate_switch: list[str] = []
    lexicon_promoted: list[str] = []
    lexicon_rejected: list[str] = []
    candidates_cleaned: list[str] = []
    lexicon_dirty = False
    state_dirty = False

    lex_by_id: dict[str, LexiconEntry] = {e.id: e for e in lexicon_entries}

    for key in sorted(all_keys):
        key_voice = key.split("/", 1)[0]
        if voice_filter and key_voice != voice_filter:
            continue

        q_item = queue_by_key.get(key)
        q_status = q_item.get("status") if q_item else None
        in_reviewed = key in reviewed_by_key
        in_flagged = key in flagged_by_key

        is_human_accepted = (
            (in_reviewed or q_status == "fixed")
            and (not in_flagged)
            and (q_status not in {"rework", "in_batch", "ready_to_listen"})
        )
        line = lines.get(key)

        if is_human_accepted:
            was_accepted = line is not None and line.get("status") == "human_accepted"
            if line is None:
                if not dry_run:
                    raw_path = (
                        (q_item.get("path") if q_item else None)
                        or reviewed_by_key.get(key)
                        or ""
                    )
                    line_voice = batch_queue.extract_voice(raw_path) or key_voice
                    line_stem = Path(raw_path).stem or key.split("/", 1)[1]
                    lines[key] = _default_line_record(
                        path=raw_path,
                        voice=line_voice,
                        stem=line_stem,
                        status="human_accepted",
                    )
                state_dirty = True
                newly_accepted.append(key)
                continue

            if not was_accepted:
                line_voice = str(line.get("voice") or batch_queue.extract_voice(line.get("path", "")) or key_voice)
                line_stem = str(line.get("stem") or Path(line.get("path", "")).stem)
                active_id = line.get("active_candidate")
                deployed_id = line.get("deployed_candidate")
                candidates = line.get("candidates") or []

                # 1. Finalizacja KEX po przełączeniu kandydata klawiszem C w TUI
                if active_id and active_id != deployed_id:
                    cand = next((c for c in candidates if c.get("id") == active_id), None)
                    if cand is not None and cand.get("wav_path"):
                        raw_wav = resolve_repo_rel(str(cand["wav_path"]), cfg.repo_dir)
                        output_wav = resolve_repo_rel(str(line["path"]), cfg.repo_dir)
                        if not dry_run:
                            run_kex_postprocess(
                                raw_wav=raw_wav,
                                output_wav=output_wav,
                                voice=line_voice,
                                stem=line_stem,
                                config=cfg,
                            )
                            if cand.get("text_tts"):
                                _update_override_text_tts(
                                    cfg.overrides_dir,
                                    line_voice,
                                    line_stem,
                                    str(cand["text_tts"]),
                                )
                            line["deployed_candidate"] = active_id
                        kex_finalized_from_candidate_switch.append(key)

                # 2. Promocja/odrzucanie wpisów proposed w tts_lexicon.json
                winning_id = line.get("active_candidate") or line.get("deployed_candidate")
                winning_rule_ids: set[str] = set()
                rejected_rule_ids: set[str] = set()
                for cand in candidates:
                    rule_ids = [str(r) for r in (cand.get("lexicon_rule_ids") or [])]
                    if cand.get("id") == winning_id:
                        winning_rule_ids.update(rule_ids)
                    else:
                        rejected_rule_ids.update(rule_ids)

                for rid in sorted(winning_rule_ids):
                    entry = lex_by_id.get(rid)
                    if entry is not None and entry.status == "proposed":
                        if not dry_run:
                            entry.status = "approved"
                        lexicon_dirty = True
                        lexicon_promoted.append(rid)

                for rid in sorted(rejected_rule_ids - winning_rule_ids):
                    entry = lex_by_id.get(rid)
                    if entry is not None and entry.status == "proposed":
                        if not dry_run:
                            entry.status = "rejected"
                        lexicon_dirty = True
                        lexicon_rejected.append(rid)

                # 3. Czyszczenie dub_work/candidates/<Voice>/<STEM>/
                cand_dir = _find_candidates_dir(cfg.candidates_dir, line_voice, line_stem)
                if cand_dir is not None and cand_dir.is_dir():
                    candidates_cleaned.append(_to_repo_rel_str(cand_dir, cfg.repo_dir))
                    if not dry_run:
                        shutil.rmtree(cand_dir)

                if not dry_run:
                    line["status"] = "human_accepted"
                    line["updated_at"] = _now_iso()
                state_dirty = True
                newly_accepted.append(key)

        elif line is not None and line.get("status") == "human_accepted" and (in_flagged or q_status == "rework"):
            # Ponowne oflagowanie / rework zdejmuje twardą blokadę human_accepted
            if not dry_run:
                line["status"] = "pending"
                line["attempts_used_in_turn"] = 0
                if q_item and q_item.get("note"):
                    line["human_note"] = q_item["note"]
                line["updated_at"] = _now_iso()
            state_dirty = True
            reopened_for_rework.append(key)

    # 4. Usunięcie pozycji fixed z batch_queue.json
    fixed_removed = 0
    if isinstance(queue, dict) and isinstance(queue.get("items"), list):
        kept_items: list[dict[str, Any]] = []
        for item in queue["items"]:
            is_fixed = isinstance(item, dict) and item.get("status") == "fixed"
            matches_voice = (
                voice_filter is None
                or (isinstance(item, dict) and item.get("path") and key_from_wav_path(item["path"]).split("/", 1)[0] == voice_filter)
            )
            if is_fixed and matches_voice:
                fixed_removed += 1
            else:
                kept_items.append(item)
        if fixed_removed > 0 and not dry_run:
            queue["items"] = kept_items
            queue["updated_at"] = _now_iso()
            atomic_write_json(cfg.batch_queue_path, queue, lock=False)

    if not dry_run:
        if state_dirty or not cfg.pipeline_state_path.is_file():
            save_pipeline_state(pipeline_state, cfg.pipeline_state_path, lock=False)
        if lexicon_dirty:
            save_lexicon(lexicon_entries, cfg.tts_lexicon_path)

    return {
        "newly_accepted": newly_accepted,
        "reopened_for_rework": reopened_for_rework,
        "kex_finalized_from_candidate_switch": kex_finalized_from_candidate_switch,
        "lexicon_promoted": lexicon_promoted,
        "lexicon_rejected": lexicon_rejected,
        "candidates_cleaned": candidates_cleaned,
        "fixed_removed_from_queue": fixed_removed,
    }


def resolve_canonical_voice(cfg: PipelineConfig, voice: str) -> str:
    """Zwraca kanoniczną nazwę głosu na podstawie voice_profiles.json lub local/snd/."""
    voice_lower = voice.strip().lower()
    if cfg.voice_profiles_path.is_file():
        profiles = json.loads(cfg.voice_profiles_path.read_text(encoding="utf-8"))
        for k in profiles:
            if k.lower() == voice_lower:
                return k
    if cfg.local_snd_dir.is_dir():
        for d in cfg.local_snd_dir.iterdir():
            if d.is_dir() and d.name.lower() == voice_lower:
                return d.name
    return voice.strip()


def _load_voice_profile_summary(cfg: PipelineConfig, voice: str) -> dict[str, Any]:
    if not cfg.voice_profiles_path.is_file():
        return {}
    profiles = json.loads(cfg.voice_profiles_path.read_text(encoding="utf-8"))
    voice_lower = voice.strip().lower()
    for k, val in profiles.items():
        if k.lower() == voice_lower and isinstance(val, dict):
            sp = val.get("sound_profile")
            preset = sp.get("preset_name") if isinstance(sp, dict) else None
            return {
                "model_id": (val.get("voice_settings") or {}).get("model_id", "eleven_v4_turbo"),
                "sound_profile": preset,
                "default_voice_settings": {
                    sk: sv
                    for sk, sv in (val.get("voice_settings") or {}).items()
                    if sk in {"stability", "similarity_boost", "clone_strength"}
                },
            }
    return {}


def _load_stt_en_cache(cfg: PipelineConfig, voice: str) -> dict[str, str]:
    stt_file = cfg.stt_dir / f"{voice}.json"
    if not stt_file.is_file() and cfg.stt_dir.is_dir():
        for candidate in cfg.stt_dir.iterdir():
            if candidate.is_file() and candidate.name.lower() == f"{voice}.json".lower():
                stt_file = candidate
                break
    if not stt_file.is_file():
        return {}
    data = json.loads(stt_file.read_text(encoding="utf-8"))
    items = data.get("items", data) if isinstance(data, dict) else {}
    out: dict[str, str] = {}
    if isinstance(items, dict):
        for k, v in items.items():
            if isinstance(v, dict):
                out[Path(k).stem.upper()] = str(v.get("text") or "")
            elif isinstance(v, str):
                out[Path(k).stem.upper()] = v
    return out


def discover_unreviewed_wavs(cfg: PipelineConfig, voice: str) -> list[str]:
    """Zwraca posortowaną listę ścieżek WAV w local/snd/<Voice>/Polish/."""
    results: list[str] = []
    if cfg.local_snd_dir.is_dir():
        voice_dir = next(
            (d for d in cfg.local_snd_dir.iterdir() if d.is_dir() and d.name.lower() == voice.lower()),
            None,
        )
        if voice_dir is not None:
            polish_dir = voice_dir / "Polish"
            if polish_dir.is_dir():
                wavs = sorted(
                    (p for p in polish_dir.iterdir() if p.is_file() and p.suffix.lower() == ".wav"),
                    key=lambda p: p.name.lower(),
                )
                for p in wavs:
                    results.append(_to_repo_rel_str(p, cfg.repo_dir))
    return results


def next_batch(
    config: PipelineConfig | None = None,
    *,
    voice: str,
    limit: int = 5,
    mode: str = "priority",
    run_reconcile: bool = True,
    attempt_budget: int = 3,
) -> dict[str, Any]:
    """Dobiera i dopełnia paczkę do `limit` linii wg priorytetu rework → flagged → unreviewed."""
    if not voice.strip():
        raise ValueError("Nazwa głosu nie może być pusta.")
    if limit <= 0:
        raise ValueError("Limit musi być liczbą dodatnią.")
    if mode not in VALID_BATCH_MODES:
        raise ValueError(f"Nieprawidłowy tryb {mode!r}. Dozwolone: {sorted(VALID_BATCH_MODES)}")

    cfg = config if config is not None else PipelineConfig.from_env()
    canonical_voice = resolve_canonical_voice(cfg, voice)

    reconcile_summary = (
        reconcile(cfg, voice=canonical_voice, dry_run=False) if run_reconcile else None
    )

    with file_lock(cfg.pipeline_state_path), file_lock(cfg.batch_queue_path):
        return _next_batch_locked(
            cfg,
            canonical_voice=canonical_voice,
            limit=limit,
            mode=mode,
            attempt_budget=attempt_budget,
            reconcile_summary=reconcile_summary,
        )


def _next_batch_locked(
    cfg: PipelineConfig,
    *,
    canonical_voice: str,
    limit: int,
    mode: str,
    attempt_budget: int,
    reconcile_summary: dict[str, Any] | None,
) -> dict[str, Any]:
    review_state = batch_queue.load_review_state(cfg.review_state_path)
    queue = batch_queue.load_batch_queue(cfg.batch_queue_path)
    pipeline_state = load_pipeline_state(cfg.pipeline_state_path)
    lines: dict[str, dict[str, Any]] = pipeline_state.setdefault("lines", {})

    reviewed_keys = {key_from_wav_path(p) for p in review_state.get("reviewed", [])}
    flagged_paths = list(review_state.get("flagged", []))
    flagged_keys = {key_from_wav_path(p) for p in flagged_paths}

    must_sync_set: set[tuple[str, str]] = (
        apply_atempo.load_must_sync_set(cfg.sync_policy_path)
        if cfg.sync_policy_path.is_file()
        else set()
    )
    lexicon_entries = load_lexicon(cfg.tts_lexicon_path)
    overrides = _load_overrides_for_voice(cfg.overrides_dir, canonical_voice)
    stt_en_cache = _load_stt_en_cache(cfg, canonical_voice)
    dialogue_index = DialogueContextIndex.from_config(cfg)

    has_calibrated_baseline = False
    if cfg.qa_baselines_path.is_file():
        baselines = json.loads(cfg.qa_baselines_path.read_text(encoding="utf-8"))
        voices_map = baselines.get("voices", baselines) if isinstance(baselines, dict) else {}
        has_calibrated_baseline = any(
            k.lower() == canonical_voice.lower() for k in voices_map
        )

    selected: list[tuple[str, str, str, str | None]] = []  # (key, path, source_bucket, note)
    seen_keys: set[str] = set()
    preserved_ready: list[dict[str, Any]] = []

    def is_locked(k: str) -> bool:
        line = lines.get(k)
        return line is not None and line.get("status") == "human_accepted"

    same_voice_queue_items: list[dict[str, Any]] = []
    other_voice_queue_items: list[dict[str, Any]] = []
    if isinstance(queue, dict):
        for item in queue.get("items", []):
            if not isinstance(item, dict) or not item.get("path"):
                continue
            item_voice = batch_queue.extract_voice(str(item["path"]))
            if item_voice.lower() == canonical_voice.lower():
                same_voice_queue_items.append(item)
            elif item.get("status") in {"in_batch", "ready_to_listen", "rework"}:
                other_voice_queue_items.append(dict(item))

    # 0. Zachowaj gotowe do odsłuchu (ready_to_listen) z aktywnego batch_queue.json,
    #    o ile nie zostały ponownie oflagowane ani zaakceptowane.
    for item in same_voice_queue_items:
        if item.get("status") != "ready_to_listen":
            continue
        p = str(item.get("path") or "")
        k = key_from_wav_path(p)
        if k in seen_keys or k in flagged_keys or is_locked(k):
            continue
        preserved_ready.append(dict(item))
        seen_keys.add(k)

    # 1. rework z aktywnego batch_queue.json
    if mode in {"priority", "flagged_only"} and len(preserved_ready) + len(selected) < limit:
        for item in same_voice_queue_items:
            if item.get("status") != "rework":
                continue
            p = str(item.get("path") or "")
            k = key_from_wav_path(p)
            if k in seen_keys or is_locked(k):
                continue
            selected.append((k, p, "rework", item.get("note")))
            seen_keys.add(k)
            if len(preserved_ready) + len(selected) >= limit:
                break

    # 1b. niedokończone in_batch z aktywnego batch_queue.json
    if mode in {"priority", "flagged_only"} and len(preserved_ready) + len(selected) < limit:
        for item in same_voice_queue_items:
            if item.get("status") != "in_batch":
                continue
            p = str(item.get("path") or "")
            k = key_from_wav_path(p)
            if k in seen_keys or is_locked(k):
                continue
            bucket = "flagged" if k in flagged_keys else "in_batch"
            selected.append((k, p, bucket, item.get("note")))
            seen_keys.add(k)
            if len(preserved_ready) + len(selected) >= limit:
                break

    # 2. flagged z review_state.json
    if mode in {"priority", "flagged_only"} and len(preserved_ready) + len(selected) < limit:
        for p in flagged_paths:
            if batch_queue.extract_voice(p).lower() != canonical_voice.lower():
                continue
            k = key_from_wav_path(p)
            if k in seen_keys or is_locked(k):
                continue
            selected.append((k, p, "flagged", None))
            seen_keys.add(k)
            if len(preserved_ready) + len(selected) >= limit:
                break

    # 3. unreviewed
    active_queue_keys: set[str] = {
        key_from_wav_path(item["path"])
        for item in same_voice_queue_items
        if item.get("status") in {"rework", "in_batch", "ready_to_listen"}
    }

    if mode in {"priority", "unreviewed_only"} and len(preserved_ready) + len(selected) < limit:
        for p in discover_unreviewed_wavs(cfg, canonical_voice):
            k = key_from_wav_path(p)
            if (
                k in seen_keys
                or k in reviewed_keys
                or k in flagged_keys
                or k in active_queue_keys
                or is_locked(k)
            ):
                continue
            selected.append((k, p, "unreviewed", None))
            seen_keys.add(k)
            if len(preserved_ready) + len(selected) >= limit:
                break

    now = _now_iso()
    queue_items: list[dict[str, Any]] = []
    batch_items_out: list[dict[str, Any]] = []

    for key, wav_path_str, source_bucket, human_note in selected:
        stem = Path(wav_path_str).stem
        line = lines.get(key)
        if line is None:
            line = _default_line_record(
                path=wav_path_str,
                voice=canonical_voice,
                stem=stem,
                status="pending",
                attempt_budget=attempt_budget,
            )
            lines[key] = line
        else:
            line["attempt_budget"] = attempt_budget
            line["attempts_used_in_turn"] = 0
            line["updated_at"] = now

        if human_note is not None:
            line["human_note"] = human_note

        ov = overrides.get(stem.upper(), {})
        en_wav = find_en_wav(cfg, canonical_voice, stem)
        en_dur: float | None = None
        if en_wav is not None and en_wav.is_file():
            try:
                en_dur, _, _, _ = apply_atempo.probe_wav(en_wav)
            except (OSError, subprocess.SubprocessError, ValueError, RuntimeError):
                en_dur = None

        sync_mode = (
            "must_sync"
            if (canonical_voice.lower(), stem.upper()) in must_sync_set
            else "free_duration"
        )
        applicable_rules = [
            {"id": e.id, "canonical": e.canonical, "target": e.target}
            for e in lexicon_entries
            if e.status == "approved" and e.kind == "respelling" and e.matches_voice(canonical_voice)
        ]

        q_entry: dict[str, Any] = {
            "path": wav_path_str,
            "status": "in_batch",
        }
        if line.get("human_note"):
            q_entry["note"] = line["human_note"]
        queue_items.append(q_entry)

        batch_items_out.append(
            {
                "key": key,
                "stem": stem,
                "path": wav_path_str,
                "source_bucket": source_bucket,
                "human_note": line.get("human_note"),
                "stt_en": stt_en_cache.get(stem.upper()) or ov.get("stt_en") or "",
                "loc_en": ov.get("loc_en") or "",
                "loc_pl": ov.get("loc_pl") or "",
                "current_text_tts": ov.get("text_tts") or "",
                "en_wav_path": _to_repo_rel_str(en_wav, cfg.repo_dir) if en_wav else None,
                "en_duration_s": round(en_dur, 3) if en_dur is not None else None,
                "sync_mode": sync_mode,
                "attempt_budget": attempt_budget,
                "attempts_used": line.get("attempts_used_in_turn", 0),
                "applicable_lexicon_rules": applicable_rules,
                "dialogue_context": dialogue_index.get_context(stem, voice=canonical_voice),
            }
        )

    overflow_rework: list[dict[str, Any]] = [
        dict(item)
        for item in same_voice_queue_items
        if item.get("status") == "rework"
        and key_from_wav_path(str(item["path"])) not in seen_keys
        and not is_locked(key_from_wav_path(str(item["path"])))
    ]

    save_pipeline_state(pipeline_state, cfg.pipeline_state_path, lock=False)
    atomic_write_json(
        cfg.batch_queue_path,
        {
            "batch_id": now,
            "voice": canonical_voice,
            "updated_at": now,
            "items": other_voice_queue_items + preserved_ready + queue_items + overflow_rework,
        },
        lock=False,
    )

    return {
        "batch_id": now,
        "voice": canonical_voice,
        "voice_profile": _load_voice_profile_summary(cfg, canonical_voice),
        "has_calibrated_baseline": has_calibrated_baseline,
        "reconcile_summary": reconcile_summary,
        "items": batch_items_out,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="CLI stanu pipeline'u dubbingu AI (reconcile / next-batch)."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_rec = sub.add_parser("reconcile", help="Uzgadnia review_state/batch_queue z pipeline_state")
    p_rec.add_argument("--voice", default=None, help="Opcjonalny filtr głosu")
    p_rec.add_argument("--dry-run", action="store_true", help="Symulacja bez zapisu")

    p_nb = sub.add_parser("next-batch", help="Dobiera i dopełnia paczkę dla głosu")
    p_nb.add_argument("--voice", required=True, help="Nazwa głosu (np. Hammer3)")
    p_nb.add_argument("--limit", type=int, default=5, help="Maksymalny rozmiar paczki")
    p_nb.add_argument(
        "--mode",
        default="priority",
        choices=sorted(VALID_BATCH_MODES),
        help="Tryb filtrowania linii",
    )
    p_nb.add_argument("--no-reconcile", action="store_true", help="Pomiń automatyczny reconcile")
    p_nb.add_argument("--attempt-budget", type=int, default=3, help="Budżet prób na linię")

    args = parser.parse_args(argv)
    cfg = PipelineConfig.from_env()

    if args.command == "reconcile":
        res = reconcile(cfg, voice=args.voice, dry_run=args.dry_run)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.command == "next-batch":
        res = next_batch(
            cfg,
            voice=args.voice,
            limit=args.limit,
            mode=args.mode,
            run_reconcile=not args.no_reconcile,
            attempt_budget=args.attempt_budget,
        )
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
