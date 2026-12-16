#!/usr/bin/env python3
"""Cienki serwer MCP (transport stdio) dla zautomatyzowanego pipeline'u QA dubbingu AI.

Udostępnia 8 narzędzi z §5.2 specyfikacji:
- dub_reconcile
- dub_next_batch
- dub_synthesize_candidate
- dub_evaluate_candidate
- dub_deploy_candidate
- dub_lexicon_propose
- dub_glossary_propose
- dub_voice_status
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

_REPO_DIR = Path(__file__).resolve().parent.parent
if str(_REPO_DIR) not in sys.path:
    sys.path.insert(0, str(_REPO_DIR))

from scripts.dub_pipeline import runtime  # noqa: E402

from scripts import batch_queue
from scripts.dub_pipeline import kex_postprocess, qa_engine, state, tts_client
from scripts.dub_pipeline.atomic_io import atomic_write_text, file_lock
from scripts.dub_pipeline.config import PipelineConfig, build_arg_parser, find_en_wav
from scripts.dub_pipeline.lexicon import (
    LexiconEntry,
    load_lexicon,
    make_entry_id,
    save_lexicon,
)

VALID_ESCALATION_STEPS = frozenset({"initial", "a_params", "b_phonetic", "c_synonym"})
VALID_FINAL_AI_STATUSES = frozenset({"qa_passed", "manual_review"})
FACTION_REGISTER_PROTECTED = frozenset({"zaprawdę", "ino", "dyć"})

_GLOSSARY_BOLD_RE = re.compile(r"^\*\*([^*]+)\*\*")


def _ok(data: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "data": data}


def _err(
    code: str,
    message: str,
    *,
    details: dict[str, Any] | None = None,
    retryable: bool = False,
) -> dict[str, Any]:
    return {
        "ok": False,
        "error": {
            "code": code,
            "message": message,
            "details": details or {},
            "retryable": retryable,
        },
    }


def _now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _today_iso() -> str:
    return dt.date.today().isoformat()


_MD_CONTROL_RE = re.compile(r"([\\`*_\[\]<>|#])")


def _sanitize_markdown_inline(text: str) -> str:
    """Usuwa znaki nowej linii i eskejpuje sekwencje sterujące Markdown."""
    collapsed = re.sub(r"[\r\n\t]+", " ", text).strip()
    return _MD_CONTROL_RE.sub(r"\\\1", collapsed)


def _map_tool_exception(
    exc: Exception,
    *,
    default_code: str = "INTERNAL_ERROR",
    default_retryable: bool = False,
) -> dict[str, Any]:
    if isinstance(exc, ValueError):
        return _err("INVALID_ARGUMENT", str(exc))
    if isinstance(exc, tts_client.HumanAcceptedLockedError):
        return _err("HUMAN_ACCEPTED_LOCKED", str(exc))
    if isinstance(exc, tts_client.BudgetExhaustedError):
        return _err("BUDGET_EXHAUSTED", str(exc))
    if isinstance(exc, tts_client.TTSRateLimitedError):
        return _err("TTS_RATE_LIMITED", str(exc), retryable=True)
    if isinstance(exc, tts_client.TTSAPIError):
        return _err("TTS_API_ERROR", str(exc), retryable=True)
    if isinstance(exc, tts_client.TTSConfigError):
        return _err("ENV_NOT_CONFIGURED", str(exc))
    if isinstance(exc, kex_postprocess.KexVerifyError):
        return _err("KEX_VERIFY_FAILED", str(exc))
    if isinstance(exc, FileNotFoundError):
        return _err("LINE_NOT_FOUND", str(exc))
    if isinstance(exc, subprocess.SubprocessError):
        return _err("SUBPROCESS_ERROR", str(exc), retryable=True)
    if isinstance(exc, (OSError, json.JSONDecodeError)):
        return _err("IO_ERROR", str(exc), retryable=True)
    return _err(default_code, str(exc), retryable=default_retryable)


def _to_repo_rel_str(path: Path, repo_dir: Path) -> str:
    try:
        return path.resolve().relative_to(repo_dir.resolve()).as_posix()
    except ValueError:
        return str(path)


def _resolve_repo_rel(path_str: str, repo_dir: Path) -> Path:
    return state.resolve_repo_rel(path_str, repo_dir)


def _voice_exists(config: PipelineConfig, voice: str) -> bool:
    voice_lower = voice.strip().lower()
    if not voice_lower:
        return False
    if config.voice_profiles_path.is_file():
        profiles = json.loads(config.voice_profiles_path.read_text(encoding="utf-8"))
        if isinstance(profiles, dict) and any(k.lower() == voice_lower for k in profiles):
            return True
    if config.local_snd_dir.is_dir():
        if any(d.is_dir() and d.name.lower() == voice_lower for d in config.local_snd_dir.iterdir()):
            return True
    if config.overrides_dir.is_dir():
        if any(
            f.is_file() and f.stem.lower() == voice_lower and f.suffix.lower() == ".json"
            for f in config.overrides_dir.iterdir()
        ):
            return True
    pipeline_state = state.load_pipeline_state(config.pipeline_state_path)
    for key in pipeline_state.get("lines", {}):
        if key.split("/", 1)[0] == voice_lower:
            return True
    return False


def _load_protected_terms(glossary_path: Path) -> set[str]:
    terms: set[str] = set(FACTION_REGISTER_PROTECTED)
    if not glossary_path.is_file():
        return terms
    for raw_line in glossary_path.read_text(encoding="utf-8").splitlines():
        m = _GLOSSARY_BOLD_RE.match(raw_line.strip())
        if not m:
            continue
        heading = m.group(1)
        # Pomijamy opisowe nagłówki sekcji typu "Nazwy własne postaci — ..."
        if "—" in heading and "nazwy własne" in heading.lower():
            continue
        for part in heading.split("/"):
            cleaned = re.sub(r"\([^)]*\)", "", part).strip().lower()
            if cleaned and len(cleaned) >= 2:
                terms.add(cleaned)
    return terms


def _find_protected_term_violation(
    glossary_path: Path,
    synonym_substitution: dict[str, Any] | None,
) -> str | None:
    if not synonym_substitution:
        return None
    protected = _load_protected_terms(glossary_path)
    candidates: list[str] = []
    for field_name in ("original", "from", "canonical", "source", "word", "replaced"):
        val = synonym_substitution.get(field_name)
        if isinstance(val, str) and val.strip():
            candidates.append(val.strip().lower())
    for word in candidates:
        word_norm = re.sub(r"[^\w\s]", "", word, flags=re.UNICODE).strip()
        if not word_norm:
            continue
        for term in protected:
            if word_norm == term or (len(term) >= 4 and word_norm.startswith(term[: max(4, len(term) - 2)])):
                return term
    return None


def _ranking_for_line(line: dict[str, Any]) -> list[str]:
    """Deterministyczny ranking kandydatów na podstawie zapisanych danych QA w pipeline_state."""
    candidates = line.get("candidates") or []
    evaluated: list[tuple[tuple[Any, ...], str]] = []
    for cand in candidates:
        qa = cand.get("qa")
        if not isinstance(qa, dict):
            continue
        hard_fail_rank = 1 if qa.get("layer1_hard_fail") else 0
        sev_rank = qa_engine.SEVERITY_ORDER.get(str(qa.get("whisper_severity", "high")), 2)
        cer_rank = round(float(qa.get("whisper_cer", 1.0)), 6)
        pred_atempo = float(qa.get("predicted_atempo", 1.0))
        if qa.get("sync_mode") == "must_sync":
            atempo_over = 1 if pred_atempo > qa_engine.ATEMPO_MAX_AUTO else 0
            dur_penalty = round(abs(pred_atempo - 1.0), 6)
        else:
            atempo_over = 0
            dur_en = qa.get("duration_en_s")
            dur_raw = qa.get("duration_raw_s")
            if dur_en and dur_raw:
                dur_penalty = round(abs(float(dur_raw) / float(dur_en) - 1.0), 6)
            else:
                dur_penalty = 0.0
        reg_en = qa.get("register_en")
        reg_pl = qa.get("register_pl")
        reg_penalty = 1 if (reg_en is not None and reg_pl != reg_en) else 0
        ar_delta = qa.get("arousal_z_delta")
        arousal_penalty = round(float(ar_delta), 6) if ar_delta is not None else 0.0
        cid = str(cand.get("id") or "")
        sort_key = (
            hard_fail_rank,
            sev_rank,
            cer_rank,
            atempo_over,
            dur_penalty,
            reg_penalty,
            arousal_penalty,
            cid,
        )
        evaluated.append((sort_key, cid))
    evaluated.sort(key=lambda item: item[0])
    return [cid for _, cid in evaluated]


def create_mcp_server(
    *,
    config: PipelineConfig | None = None,
    tts_client_override: tts_client.TTSClient | None = None,
    vad_backend: qa_engine.VADBackend | None = None,
    whisper_backend: qa_engine.WhisperBackend | None = None,
    ser_backend: qa_engine.SERBackend | None = None,
) -> Any:
    """Tworzy instancję serwera MCP z 8 narzędziami QA dubbingu."""
    from mcp.server.mcpserver import MCPServer

    cfg = config if config is not None else PipelineConfig.from_env()

    server = MCPServer(
        name="thief-dub-qa",
        title="Thief PL Dubbing QA Pipeline",
        instructions=(
            "Narzędzia MCP do zautomatyzowanej pętli QA dubbingu AI "
            "(reconcile, next_batch, synthesize, evaluate, deploy, lexicon, glossary, status)."
        ),
    )

    @server.tool()
    def dub_reconcile(
        voice: str | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        """Uzgadnia stan człowieka (review_state, batch_queue) ze stanem AI (pipeline_state, tts_lexicon, candidates)."""
        try:
            if voice is not None:
                voice = state.validate_safe_name(voice, "voice")
            res = state.reconcile(cfg, voice=voice, dry_run=dry_run)
            return _ok(res)
        except Exception as exc:
            return _map_tool_exception(exc, default_code="STATE_CONFLICT", default_retryable=True)

    @server.tool()
    def dub_next_batch(
        voice: str,
        limit: int = 5,
        mode: str = "priority",
        run_reconcile: bool = True,
        attempt_budget: int = 3,
    ) -> dict[str, Any]:
        """Dobiera i dopełnia paczkę linii dla głosu wg priorytetu rework -> flagged -> unreviewed."""
        try:
            voice = state.validate_safe_name(voice, "voice")
            if limit <= 0:
                return _err("INVALID_ARGUMENT", "Parametr 'limit' musi być > 0.")
            if attempt_budget <= 0:
                return _err("INVALID_ARGUMENT", "Parametr 'attempt_budget' musi być > 0.")
            if mode not in state.VALID_BATCH_MODES:
                return _err(
                    "INVALID_ARGUMENT",
                    f"Nieprawidłowy tryb '{mode}'. Dozwolone: {sorted(state.VALID_BATCH_MODES)}",
                )
            if not _voice_exists(cfg, voice):
                return _err("VOICE_NOT_FOUND", f"Głos '{voice}' nie istnieje w voice_profiles.json ani na dysku.")

            res = state.next_batch(
                cfg,
                voice=voice,
                limit=limit,
                mode=mode,
                run_reconcile=run_reconcile,
                attempt_budget=attempt_budget,
            )
            return _ok(res)
        except Exception as exc:
            return _map_tool_exception(exc)

    @server.tool()
    def dub_synthesize_candidate(
        voice: str,
        stem: str,
        text_tts: str,
        escalation_step: str = "initial",
        model_id: str | None = None,
        voice_settings: dict[str, Any] | None = None,
        seed: int | None = None,
        previous_text: str | None = None,
        next_text: str | None = None,
        applied_lexicon_rule_ids: list[str] | None = None,
        synonym_substitution: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Syntetyzuje surowy WAV kandydata w dub_work/candidates/ z zachowaniem blokady human_accepted i budżetu."""
        try:
            voice = state.validate_safe_name(voice, "voice")
            stem = state.validate_safe_name(stem, "stem")
            if not text_tts or not text_tts.strip():
                return _err("INVALID_ARGUMENT", "Parametr 'text_tts' nie może być pusty.")
            if escalation_step not in VALID_ESCALATION_STEPS:
                return _err(
                    "INVALID_ARGUMENT",
                    f"Nieprawidłowy escalation_step '{escalation_step}'. Dozwolone: {sorted(VALID_ESCALATION_STEPS)}",
                )
            if model_id is not None and model_id not in tts_client.SUPPORTED_MODELS:
                return _err(
                    "INVALID_ARGUMENT",
                    f"Nieobsługiwany model_id '{model_id}'. Dozwolone: {sorted(tts_client.SUPPORTED_MODELS)}",
                )
            if not _voice_exists(cfg, voice):
                return _err("VOICE_NOT_FOUND", f"Głos '{voice}' nie istnieje w voice_profiles.json ani na dysku.")

            if escalation_step == "c_synonym":
                protected_term = _find_protected_term_violation(cfg.glossary_path, synonym_substitution)
                if protected_term is not None:
                    return _err(
                        "GLOSSARY_TERM_PROTECTED",
                        f"Próba podmiany synonimu (c) na chronionym terminie '{protected_term}' z GLOSSARY.md / rejestru frakcji.",
                        details={"term": protected_term, "synonym_substitution": synonym_substitution},
                    )

            res = tts_client.synthesize_candidate(
                cfg,
                voice=voice,
                stem=stem,
                text_tts=text_tts,
                escalation_step=escalation_step,
                model_id=model_id,
                voice_settings=voice_settings,
                seed=seed,
                previous_text=previous_text,
                next_text=next_text,
                applied_lexicon_rule_ids=applied_lexicon_rule_ids,
                synonym_substitution=synonym_substitution,
                client=tts_client_override,
            )
            return _ok(res)
        except Exception as exc:
            return _map_tool_exception(exc)

    @server.tool()
    def dub_evaluate_candidate(
        voice: str,
        stem: str,
        candidate_id: str | None = None,
        confirm_words_with_prompt: list[str] | None = None,
    ) -> dict[str, Any]:
        """Uruchamia lokalne Warstwy 1-3 QA na surowym pliku kandydata i aktualizuje ranking leksykograficzny."""
        try:
            voice = state.validate_safe_name(voice, "voice")
            stem = state.validate_safe_name(stem, "stem")

            canonical_voice = state.resolve_canonical_voice(cfg, voice)
            key = state.canonical_key(canonical_voice, stem)
            with file_lock(cfg.pipeline_state_path):
                pipeline_state = state.load_pipeline_state(cfg.pipeline_state_path)
                line = pipeline_state.get("lines", {}).get(key)
                if line is None:
                    return _err("LINE_NOT_FOUND", f"Nie znaleziono linii '{key}' w pipeline_state.json.")
                if state.is_human_accepted(cfg, key, line):
                    return _err(
                        "HUMAN_ACCEPTED_LOCKED",
                        f"Linia {key} ma status human_accepted i jest zablokowana przed ewaluacją.",
                    )

                candidates = line.get("candidates") or []
                target_id = candidate_id or line.get("active_candidate") or (candidates[-1]["id"] if candidates else None)
                cand = next((c for c in candidates if c.get("id") == target_id), None)
                if cand is None or not cand.get("wav_path"):
                    return _err("LINE_NOT_FOUND", f"Nie znaleziono kandydata '{target_id}' dla linii '{key}'.")

                wav_path = state.resolve_repo_rel(str(cand["wav_path"]), cfg.repo_dir)
                if not wav_path.is_file():
                    return _err("LINE_NOT_FOUND", f"Brak pliku WAV kandydata: {wav_path}")

                line_voice = str(line.get("voice") or canonical_voice)
                line_stem = str(line.get("stem") or stem)
                overrides = state._load_overrides_for_voice(cfg.overrides_dir, line_voice)
                ov = overrides.get(line_stem.upper(), {})
                expected_text = str(cand.get("text_tts") or ov.get("loc_pl") or ov.get("text_tts") or "")
                en_wav_path = find_en_wav(cfg, line_voice, line_stem)
                include_ids = {str(rid) for rid in (cand.get("lexicon_rule_ids") or [])}

                qa_res = qa_engine.evaluate_candidate(
                    candidate_id=str(cand["id"]),
                    wav_path=wav_path,
                    expected_text=expected_text,
                    voice=line_voice,
                    stem=line_stem,
                    config=cfg,
                    en_wav_path=en_wav_path,
                    confirm_words_with_prompt=confirm_words_with_prompt,
                    include_entry_ids=include_ids or None,
                    vad_backend=vad_backend,
                    whisper_backend=whisper_backend,
                    ser_backend=ser_backend,
                )

                cand["qa"] = qa_res.to_candidate_qa_dict()
                ranking = _ranking_for_line(line)
                if ranking:
                    line["active_candidate"] = ranking[0]
                if line.get("status") != "human_accepted":
                    if qa_res.passed:
                        line["status"] = "qa_passed"
                    elif int(line.get("attempts_used_in_turn") or 0) >= int(line.get("attempt_budget") or 3):
                        line["status"] = "manual_review"
                line["updated_at"] = _now_iso()
                state.save_pipeline_state(pipeline_state, cfg.pipeline_state_path, lock=False)

                return _ok(qa_res.to_dict(ranking=ranking))
        except Exception as exc:
            return _map_tool_exception(exc)

    @server.tool()
    def dub_deploy_candidate(
        voice: str,
        stem: str,
        candidate_id: str | None = None,
        final_ai_status: str = "qa_passed",
        ai_note: str | None = None,
        mark_ready_to_listen: bool = True,
    ) -> dict[str, Any]:
        """Przepuszcza wybranego (lub najlepszego) kandydata przez łańcuch KEX do local/snd/ i aktualizuje batch_queue.json."""
        try:
            voice = state.validate_safe_name(voice, "voice")
            stem = state.validate_safe_name(stem, "stem")
            if final_ai_status not in VALID_FINAL_AI_STATUSES:
                return _err(
                    "INVALID_ARGUMENT",
                    f"Nieprawidłowy final_ai_status '{final_ai_status}'. Dozwolone: {sorted(VALID_FINAL_AI_STATUSES)}",
                )

            canonical_voice = state.resolve_canonical_voice(cfg, voice)
            key = state.canonical_key(canonical_voice, stem)
            with file_lock(cfg.pipeline_state_path):
                pipeline_state = state.load_pipeline_state(cfg.pipeline_state_path)
                line = pipeline_state.get("lines", {}).get(key)
                if line is None:
                    return _err("LINE_NOT_FOUND", f"Nie znaleziono linii '{key}' w pipeline_state.json.")
                if state.is_human_accepted(cfg, key, line):
                    return _err(
                        "HUMAN_ACCEPTED_LOCKED",
                        f"Linia {key} ma status human_accepted i jest zablokowana przed nadpisaniem.",
                    )

                candidates = line.get("candidates") or []
                if not candidates:
                    return _err("LINE_NOT_FOUND", f"Brak kandydatów dla linii '{key}'.")

                chosen_id = candidate_id
                if chosen_id is None:
                    ranking = _ranking_for_line(line)
                    chosen_id = ranking[0] if ranking else (line.get("active_candidate") or candidates[-1]["id"])

                cand = next((c for c in candidates if c.get("id") == chosen_id), None)
                if cand is None or not cand.get("wav_path"):
                    return _err("LINE_NOT_FOUND", f"Nie znaleziono kandydata '{chosen_id}' dla linii '{key}'.")

                line_voice = str(line.get("voice") or canonical_voice)
                line_stem = str(line.get("stem") or stem)
                raw_wav = state.resolve_repo_rel(str(cand["wav_path"]), cfg.repo_dir)
                output_wav = state.resolve_repo_rel(str(line["path"]), cfg.repo_dir)

                kex_res = kex_postprocess.run_kex_postprocess(
                    raw_wav=raw_wav,
                    output_wav=output_wav,
                    voice=line_voice,
                    stem=line_stem,
                    config=cfg,
                )

                if cand.get("text_tts"):
                    state._update_override_text_tts(
                        cfg.overrides_dir,
                        line_voice,
                        line_stem,
                        str(cand["text_tts"]),
                    )

                now = _now_iso()
                line["active_candidate"] = chosen_id
                line["deployed_candidate"] = chosen_id
                line["status"] = final_ai_status
                if final_ai_status == "manual_review" and ai_note:
                    line["escalation_reason"] = ai_note
                elif final_ai_status == "qa_passed":
                    line["escalation_reason"] = None
                line["updated_at"] = now
                state.save_pipeline_state(pipeline_state, cfg.pipeline_state_path, lock=False)

            bq_status: str | None = None
            if cfg.batch_queue_path.is_file():
                with file_lock(cfg.batch_queue_path):
                    queue = batch_queue.load_batch_queue(cfg.batch_queue_path)
                    if isinstance(queue, dict) and isinstance(queue.get("items"), list):
                        matched = False
                        for item in queue["items"]:
                            if isinstance(item, dict) and item.get("path") and state.key_from_wav_path(item["path"]) == key:
                                if mark_ready_to_listen:
                                    item["status"] = "ready_to_listen"
                                item["ai_status"] = final_ai_status
                                if ai_note is not None:
                                    item["ai_note"] = ai_note[:120]
                                bq_status = item.get("status")
                                matched = True
                                break
                        if matched:
                            queue["updated_at"] = now
                            state.atomic_write_json(cfg.batch_queue_path, queue, lock=False)

            return _ok(
                {
                    "key": key,
                    "deployed_candidate": chosen_id,
                    "output_wav": _to_repo_rel_str(kex_res.output_wav, cfg.repo_dir),
                    "kex_verified": kex_res.kex_verified,
                    "applied_sound_profile": kex_res.applied_sound_profile,
                    "applied_atempo": round(kex_res.applied_atempo, 4),
                    "final_duration_s": round(kex_res.final_duration_s, 3),
                    "batch_queue_status": bq_status,
                    "ai_status": final_ai_status,
                }
            )
        except Exception as exc:
            return _map_tool_exception(exc)

    @server.tool()
    def dub_lexicon_propose(
        canonical: str,
        target: str,
        kind: str = "respelling",
        scope: str | list[str] = "global",
        voice: str = "",
        stem: str = "",
        candidate_id: str | None = None,
        note: str = "",
    ) -> dict[str, Any]:
        """Dodaje propozycję wpisu do tts_lexicon.json ze statusem 'proposed' (nigdy 'approved')."""
        try:
            if voice != "":
                voice = state.validate_safe_name(voice, "voice")
            if stem != "":
                stem = state.validate_safe_name(stem, "stem")
            if not canonical or not canonical.strip() or not target or not target.strip():
                return _err("INVALID_ARGUMENT", "Parametry 'canonical' i 'target' są wymagane.")
            if kind not in {"respelling", "stt_equivalent"}:
                return _err("INVALID_ARGUMENT", f"Nieprawidłowy rodzaj '{kind}'. Dozwolone: respelling, stt_equivalent.")

            norm_scope: str | list[str] = scope if isinstance(scope, list) else str(scope or "global")
            entry_id = make_entry_id(canonical.strip(), target.strip(), norm_scope)
            with file_lock(cfg.tts_lexicon_path):
                entries = load_lexicon(cfg.tts_lexicon_path)
                existing = next((e for e in entries if e.id == entry_id), None)
                duplicate = existing is not None

                if not duplicate:
                    new_entry = LexiconEntry(
                        id=entry_id,
                        canonical=canonical.strip(),
                        target=target.strip(),
                        kind=kind,
                        scope=norm_scope,
                        status="proposed",
                        source={
                            "voice": voice or "GLOBAL",
                            "stem": stem or "manual",
                            "date": _today_iso(),
                        },
                        candidate_ref=candidate_id,
                        note=note,
                    )
                    entries.append(new_entry)
                    save_lexicon(entries, cfg.tts_lexicon_path, lock=False)

            if voice and stem and candidate_id:
                canonical_voice = state.resolve_canonical_voice(cfg, voice)
                key = state.canonical_key(canonical_voice, stem)
                with file_lock(cfg.pipeline_state_path):
                    pipeline_state = state.load_pipeline_state(cfg.pipeline_state_path)
                    line = pipeline_state.get("lines", {}).get(key)
                    if line is not None:
                        cand = next((c for c in (line.get("candidates") or []) if c.get("id") == candidate_id), None)
                        if cand is not None:
                            rule_ids = cand.setdefault("lexicon_rule_ids", [])
                            if entry_id not in rule_ids:
                                rule_ids.append(entry_id)
                                line["updated_at"] = _now_iso()
                                state.save_pipeline_state(pipeline_state, cfg.pipeline_state_path, lock=False)

            return _ok({"entry_id": entry_id, "status": "proposed", "duplicate": duplicate})
        except Exception as exc:
            return _map_tool_exception(exc)

    @server.tool()
    def dub_glossary_propose(
        term_en: str,
        proposed_pl: str,
        context_voice: str = "",
        context_stem: str = "",
        rationale: str = "",
    ) -> dict[str, Any]:
        """Dopisuje propozycję nowego terminu do dub_work/glossary_proposals.md (nigdy nie edytuje GLOSSARY.md)."""
        try:
            if context_voice != "":
                context_voice = state.validate_safe_name(context_voice, "context_voice")
            if context_stem != "":
                context_stem = state.validate_safe_name(context_stem, "context_stem")
            if not term_en or not term_en.strip() or not proposed_pl or not proposed_pl.strip():
                return _err("INVALID_ARGUMENT", "Parametry 'term_en' i 'proposed_pl' są wymagane.")

            safe_term_en = _sanitize_markdown_inline(term_en)
            safe_proposed_pl = _sanitize_markdown_inline(proposed_pl)
            safe_rationale = _sanitize_markdown_inline(rationale) if rationale else ""

            proposals_path = cfg.glossary_proposals_path
            header = "# Propozycje nowych terminów do GLOSSARY.md\n\n"
            ctx = f"{context_voice}/{context_stem}".strip("/") or "brak"
            block = (
                f"## {safe_term_en} → {safe_proposed_pl}\n"
                f"- Data: {_today_iso()}\n"
                f"- Kontekst: `{ctx}`\n"
                f"- Uzasadnienie: {safe_rationale or 'brak'}\n\n"
            )
            with file_lock(proposals_path):
                existing = proposals_path.read_text(encoding="utf-8") if proposals_path.is_file() else header
                if not existing.strip():
                    existing = header
                atomic_write_text(proposals_path, existing + block, encoding="utf-8", lock=False)

            return _ok(
                {
                    "proposals_file": _to_repo_rel_str(proposals_path, cfg.repo_dir),
                    "appended": True,
                }
            )
        except Exception as exc:
            return _map_tool_exception(exc)

    @server.tool()
    def dub_voice_status(voice: str) -> dict[str, Any]:
        """Zwraca zagregowany stan głosu bez modyfikacji plików."""
        try:
            voice = state.validate_safe_name(voice, "voice")
            if not _voice_exists(cfg, voice):
                return _err("VOICE_NOT_FOUND", f"Głos '{voice}' nie istnieje w voice_profiles.json ani na dysku.")

            canonical_voice = state.resolve_canonical_voice(cfg, voice)
            voice_lower = canonical_voice.lower()

            review_state = batch_queue.load_review_state(cfg.review_state_path)
            queue = batch_queue.load_batch_queue(cfg.batch_queue_path)
            pipeline_state = state.load_pipeline_state(cfg.pipeline_state_path)
            lines = pipeline_state.get("lines", {})

            reviewed_keys = {
                state.key_from_wav_path(p)
                for p in review_state.get("reviewed", [])
                if batch_queue.extract_voice(p).lower() == voice_lower
            }
            flagged_keys = {
                state.key_from_wav_path(p)
                for p in review_state.get("flagged", [])
                if batch_queue.extract_voice(p).lower() == voice_lower
            }
            disk_keys = {
                state.key_from_wav_path(p)
                for p in state.discover_unreviewed_wavs(cfg, canonical_voice)
            }
            ps_keys = {
                k for k in lines if k.split("/", 1)[0] == voice_lower
            }

            rework_keys: set[str] = set()
            active_batch_size = 0
            if isinstance(queue, dict) and str(queue.get("voice") or "").lower() == voice_lower:
                q_items = queue.get("items") or []
                active_batch_size = len(q_items)
                for item in q_items:
                    if isinstance(item, dict) and item.get("status") == "rework" and item.get("path"):
                        rework_keys.add(state.key_from_wav_path(item["path"]))

            all_voice_keys = disk_keys | ps_keys | reviewed_keys | flagged_keys | rework_keys

            human_accepted_count = 0
            qa_passed_count = 0
            manual_review_count = 0
            for k in all_voice_keys:
                line = lines.get(k)
                status = line.get("status") if isinstance(line, dict) else None
                if status == "human_accepted" or (k in reviewed_keys and k not in flagged_keys and k not in rework_keys):
                    human_accepted_count += 1
                elif status == "qa_passed":
                    qa_passed_count += 1
                elif status == "manual_review":
                    manual_review_count += 1

            unreviewed_count = len(disk_keys - reviewed_keys - flagged_keys)

            has_calibrated_baseline = False
            if cfg.qa_baselines_path.is_file():
                baselines = json.loads(cfg.qa_baselines_path.read_text(encoding="utf-8"))
                voices_map = baselines.get("voices", baselines) if isinstance(baselines, dict) else {}
                has_calibrated_baseline = any(k.lower() == voice_lower for k in voices_map)

            return _ok(
                {
                    "voice": canonical_voice,
                    "total": len(all_voice_keys),
                    "human_accepted": human_accepted_count,
                    "rework": len(rework_keys),
                    "flagged": len(flagged_keys),
                    "unreviewed": unreviewed_count,
                    "qa_passed": qa_passed_count,
                    "manual_review": manual_review_count,
                    "active_batch_size": active_batch_size,
                    "has_calibrated_baseline": has_calibrated_baseline,
                }
            )
        except Exception as exc:
            return _map_tool_exception(exc)

    return server


def main(argv: list[str] | None = None) -> int:
    runtime.ensure_qa_venv(("mcp", "faster_whisper", "ctranslate2", "onnxruntime", "audonnx"))
    parent = build_arg_parser(add_help=False)
    parser = argparse.ArgumentParser(
        parents=[parent],
        description="Serwer MCP (stdio) dla zautomatyzowanego pipeline'u QA dubbingu AI.",
    )
    args = parser.parse_args(argv)
    overrides = {
        k: v
        for k, v in vars(args).items()
        if k in {"repo_dir", "game_dir", "dub_work_dir", "local_snd_dir", "tts_lexicon_path", "tts_mock"}
        and v is not None
    }
    cfg = PipelineConfig.from_env(overrides=overrides)
    server = create_mcp_server(config=cfg)
    server.run(transport="stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
