#!/usr/bin/env python3
"""Universal bulk QA runner for Thief Remastered Polish AI dubbing.

Orchestrates the same modules exposed by `scripts/dub_mcp_server.py`:
  1. Optional unlock of `reviewed` lines (`--reopen-reviewed`).
  2. Synthesis (`tts_client.synthesize_candidate`) reusing existing candidates if present.
  3. 3-layer local QA (`qa_engine.evaluate_candidate`) with free 2nd Whisper pass.
  4. KEX deployment (`kex_postprocess.run_kex_postprocess`) including `sound_profile` FX.
  5. Full state sync: `pipeline_state.json`, `overrides/<Voice>.json`,
     `manifest.json`, and `batch_queue.json` (preserving unrelated voices).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any

_REPO_DIR = Path(__file__).resolve().parent.parent.parent
if str(_REPO_DIR) not in sys.path:
    sys.path.insert(0, str(_REPO_DIR))

from scripts import apply_sound_profile, batch_queue  # noqa: E402
from scripts.dub_pipeline import kex_postprocess, state, tts_client  # noqa: E402
from scripts.dub_pipeline.atomic_io import file_lock  # noqa: E402
from scripts.dub_pipeline.config import PipelineConfig, find_en_wav  # noqa: E402
from scripts.dub_pipeline.lexicon import load_lexicon  # noqa: E402
from scripts.dub_pipeline.qa_engine import (  # noqa: E402
    AudonnxSERBackend,
    FasterWhisperBackend,
    QAEvaluationResult,
    SileroVADBackend,
    evaluate_candidate,
    rank_candidates,
)


def _now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).astimezone().isoformat(timespec="seconds")


def _parse_csv_stems(raw: str | None) -> set[str]:
    if not raw:
        return set()
    return {s.strip().upper() for s in raw.split(",") if s.strip()}


def _unlock_voice_in_review_state(
    cfg: PipelineConfig,
    canonical_voice: str,
    target_stems: set[str] | None = None,
) -> int:
    """Move matching voice WAVs from reviewed -> flagged so pipeline can re-process them."""
    rs = batch_queue.load_review_state(cfg.review_state_path)
    flagged = set(rs["flagged"])
    reviewed = set(rs["reviewed"])
    voice_dir = cfg.local_snd_dir / canonical_voice / "Polish"
    if not voice_dir.is_dir():
        return 0

    moved = 0
    for wav in sorted(voice_dir.iterdir()):
        if not wav.is_file() or wav.suffix.lower() != ".wav":
            continue
        if target_stems is not None and wav.stem.upper() not in target_stems:
            continue
        rel = f"local/snd/{canonical_voice}/Polish/{wav.name}"
        if rel in reviewed:
            reviewed.remove(rel)
            moved += 1
        if rel not in flagged:
            flagged.add(rel)

    batch_queue.save_review_state(
        cfg.review_state_path,
        cfg.dub_work_dir / "review_flagged.txt",
        flagged=flagged,
        reviewed=reviewed,
        last_file=rs.get("last_file"),
    )
    return moved


def _load_voice_texts(
    cfg: PipelineConfig,
    canonical_voice: str,
    text_overrides_path: Path | None,
) -> dict[str, str]:
    ov_path = cfg.overrides_dir / f"{canonical_voice}.json"
    if not ov_path.is_file():
        raise FileNotFoundError(f"Brak pliku overrides dla głosu '{canonical_voice}': {ov_path}")
    data = json.loads(ov_path.read_text(encoding="utf-8"))
    items = data.get("items", {})
    if not isinstance(items, dict):
        raise ValueError(f"Nieprawidłowy format overrides/{canonical_voice}.json (oczekiwano obiektu 'items').")

    extra_overrides: dict[str, str] = {}
    if text_overrides_path is not None:
        raw_extra = json.loads(text_overrides_path.read_text(encoding="utf-8"))
        if not isinstance(raw_extra, dict):
            raise ValueError(f"Plik --text-overrides-json musi być obiektem STEM -> tekst: {text_overrides_path}")
        extra_overrides = {str(k).strip().upper(): str(v).strip() for k, v in raw_extra.items()}

    texts: dict[str, str] = {}
    for stem, entry in items.items():
        if not isinstance(entry, dict) or entry.get("skip"):
            continue
        stem_up = str(stem).strip().upper()
        if stem_up in extra_overrides:
            text = extra_overrides[stem_up]
        else:
            text = str(entry.get("text_tts") or entry.get("loc_pl") or "").strip()
        if text:
            texts[str(stem)] = text
    return texts


def _load_voice_sound_profile_meta(
    cfg: PipelineConfig,
    canonical_voice: str,
) -> tuple[str | None, str | None]:
    try:
        _, profile = apply_sound_profile.load_voice_sound_profile(cfg.voice_profiles_path, canonical_voice)
    except (FileNotFoundError, ValueError):
        return None, None
    preset_name = str(profile.get("preset_name") or profile.get("fx_chain", {}).get("reverb", {}).get("type") or "sound_profile")
    profile_hash = apply_sound_profile.compute_sound_profile_hash(profile)
    return preset_name, profile_hash


def _resolve_target_stems(
    cfg: PipelineConfig,
    canonical_voice: str,
    available_stems: list[str],
    *,
    include_stems: set[str],
    skip_stems: set[str],
    only_flagged: bool,
    reopen_reviewed: bool,
    limit: int | None,
) -> list[str]:
    rs = batch_queue.load_review_state(cfg.review_state_path)
    flagged_keys = {state.key_from_wav_path(p) for p in rs.get("flagged", [])}
    reviewed_keys = {state.key_from_wav_path(p) for p in rs.get("reviewed", [])}

    selected: list[str] = []
    for stem in sorted(available_stems):
        stem_up = stem.upper()
        if include_stems and stem_up not in include_stems:
            continue
        if stem_up in skip_stems:
            continue
        key = state.canonical_key(canonical_voice, stem)
        if only_flagged and key not in flagged_keys:
            continue
        if not reopen_reviewed and key in reviewed_keys and key not in flagged_keys:
            continue
        selected.append(stem)

    if limit is not None and limit > 0:
        selected = selected[:limit]
    return selected


def _save_candidate_qa(
    cfg: PipelineConfig,
    key: str,
    candidate_id: str,
    qa_result: QAEvaluationResult,
) -> None:
    with file_lock(cfg.pipeline_state_path):
        ps = state.load_pipeline_state(cfg.pipeline_state_path)
        line = ps.get("lines", {}).get(key)
        if not line:
            return
        for cand in line.get("candidates", []):
            if cand.get("id") == candidate_id:
                cand["qa"] = qa_result.to_candidate_qa_dict()
                break
        line["updated_at"] = _now_iso()
        state.save_pipeline_state(ps, cfg.pipeline_state_path, lock=False)


def _upsert_batch_queue_item(
    cfg: PipelineConfig,
    key: str,
    rel_path: str,
    final_status: str,
    ai_note: str,
    updated_at: str,
) -> None:
    with file_lock(cfg.batch_queue_path):
        q = batch_queue.load_batch_queue(cfg.batch_queue_path)
        if not isinstance(q, dict):
            q = {
                "batch_id": updated_at,
                "voice": batch_queue.extract_voice(rel_path),
                "updated_at": updated_at,
                "items": [],
            }
        items = q.setdefault("items", [])
        matched = False
        for item in items:
            if isinstance(item, dict) and item.get("path") and state.key_from_wav_path(item["path"]) == key:
                item["status"] = "ready_to_listen"
                item["ai_status"] = final_status
                item["ai_note"] = ai_note[:120]
                item["updated_at"] = updated_at
                matched = True
                break
        if not matched:
            items.append(
                {
                    "path": rel_path,
                    "status": "ready_to_listen",
                    "ai_status": final_status,
                    "ai_note": ai_note[:120],
                    "updated_at": updated_at,
                }
            )
        q["updated_at"] = updated_at
        state.atomic_write_json(cfg.batch_queue_path, q, lock=False)


def _sort_batch_queue_manual_first(cfg: PipelineConfig, canonical_voice: str) -> None:
    if not cfg.batch_queue_path.is_file():
        return
    with file_lock(cfg.batch_queue_path):
        q = batch_queue.load_batch_queue(cfg.batch_queue_path)
        if not isinstance(q, dict) or not isinstance(q.get("items"), list):
            return
        voice_low = canonical_voice.lower()
        others: list[dict[str, Any]] = []
        target: list[dict[str, Any]] = []
        for item in q["items"]:
            if not isinstance(item, dict) or not item.get("path"):
                continue
            if batch_queue.extract_voice(str(item["path"])).lower() == voice_low:
                target.append(item)
            else:
                others.append(item)
        target.sort(
            key=lambda it: (
                0 if it.get("ai_status") == "manual_review" else 1,
                str(it.get("path")).lower(),
            )
        )
        q["items"] = others + target
        q["updated_at"] = _now_iso()
        state.atomic_write_json(cfg.batch_queue_path, q, lock=False)


def _deploy_best(
    cfg: PipelineConfig,
    canonical_voice: str,
    stem: str,
    best_id: str,
    best_qa: QAEvaluationResult,
    text_tts: str,
    final_status: str,
    ai_note: str,
    preset_name: str | None,
    profile_hash: str | None,
) -> dict[str, Any]:
    key = state.canonical_key(canonical_voice, stem)
    with file_lock(cfg.pipeline_state_path):
        ps = state.load_pipeline_state(cfg.pipeline_state_path)
        line = ps["lines"][key]
        cand = next(c for c in line["candidates"] if c["id"] == best_id)
        raw_wav = state.resolve_repo_rel(str(cand["wav_path"]), cfg.repo_dir)
        output_wav = state.resolve_repo_rel(str(line["path"]), cfg.repo_dir)

        kex_res = kex_postprocess.run_kex_postprocess(
            raw_wav=raw_wav,
            output_wav=output_wav,
            voice=canonical_voice,
            stem=stem,
            config=cfg,
        )

        state._update_override_text_tts(cfg.overrides_dir, canonical_voice, stem, text_tts)

        now = _now_iso()
        line["active_candidate"] = best_id
        line["deployed_candidate"] = best_id
        line["status"] = final_status
        line["escalation_reason"] = ai_note if final_status == "manual_review" else None
        line["updated_at"] = now
        state.save_pipeline_state(ps, cfg.pipeline_state_path, lock=False)

    manifest_path = cfg.dub_work_dir / "manifest.json"
    if manifest_path.is_file() and profile_hash is not None:
        apply_sound_profile._update_manifest_sound_profile(
            manifest_path,
            canonical_voice,
            {output_wav.name.lower(): (kex_res.final_duration_s, preset_name, profile_hash)},
        )

    rel_path = f"local/snd/{canonical_voice}/Polish/{output_wav.name}"
    _upsert_batch_queue_item(cfg, key, rel_path, final_status, ai_note, now)

    return {
        "stem": stem,
        "ai_status": final_status,
        "deployed_candidate": best_id,
        "applied_sound_profile": kex_res.applied_sound_profile,
        "final_duration_s": round(kex_res.final_duration_s, 3),
        "cer": round(best_qa.layer2.whisper_cer, 4),
        "wer": round(best_qa.layer2.whisper_wer, 4),
        "whisper_text": best_qa.layer2.whisper_hyp,
        "reasons": list(best_qa.layer1.flags) + list(best_qa.warnings),
        "recommended_action": best_qa.recommended_action,
        "suspect_words": list(best_qa.layer2.suspect_words),
        "ai_note": ai_note,
    }


def _build_attempt_configs(
    *,
    primary_model: str,
    fallback_model: str,
    attempt_budget: int,
    base_stability: float,
    similarity_boost: float,
) -> list[dict[str, Any]]:
    configs: list[dict[str, Any]] = [
        {
            "escalation_step": "initial",
            "model_id": primary_model,
            "voice_settings": {"stability": base_stability, "similarity_boost": similarity_boost},
            "seed": None,
        }
    ]
    if attempt_budget >= 2:
        configs.append(
            {
                "escalation_step": "a_params",
                "model_id": primary_model,
                "voice_settings": {"stability": min(0.85, max(0.55, base_stability + 0.15)), "similarity_boost": similarity_boost},
                "seed": 1002,
            }
        )
    if attempt_budget >= 3:
        configs.append(
            {
                "escalation_step": "a_params",
                "model_id": fallback_model,
                "voice_settings": {"stability": 0.5, "similarity_boost": similarity_boost},
                "seed": 1003,
            }
        )
    for extra in range(3, attempt_budget):
        configs.append(
            {
                "escalation_step": "a_params",
                "model_id": fallback_model,
                "voice_settings": {"stability": 0.65, "similarity_boost": similarity_boost},
                "seed": 1001 + extra,
            }
        )
    return configs


def _reset_turn_budget(
    cfg: PipelineConfig,
    canonical_voice: str,
    stem: str,
    attempt_budget: int,
) -> None:
    key = state.canonical_key(canonical_voice, stem)
    with file_lock(cfg.pipeline_state_path):
        ps = state.load_pipeline_state(cfg.pipeline_state_path)
        line = ps.get("lines", {}).get(key)
        if not line:
            return
        line["attempt_budget"] = max(1, attempt_budget)
        line["attempts_used_in_turn"] = 0
        line["updated_at"] = _now_iso()
        state.save_pipeline_state(ps, cfg.pipeline_state_path, lock=False)


def _process_stem(
    cfg: PipelineConfig,
    canonical_voice: str,
    client: tts_client.TTSClient,
    vad: SileroVADBackend,
    whisper: FasterWhisperBackend,
    ser: AudonnxSERBackend,
    lexicon_entries: list[Any],
    *,
    stem: str,
    text_tts: str,
    attempt_configs: list[dict[str, Any]],
    reuse_existing: bool,
    reset_budget: bool,
    preset_name: str | None,
    profile_hash: str | None,
) -> dict[str, Any]:
    key = state.canonical_key(canonical_voice, stem)
    if reset_budget:
        _reset_turn_budget(cfg, canonical_voice, stem, len(attempt_configs))
    en_wav = find_en_wav(cfg, canonical_voice, stem)
    qa_results: dict[str, QAEvaluationResult] = {}
    attempts_used = 0
    passed_id: str | None = None

    if reuse_existing:
        ps_cur = state.load_pipeline_state(cfg.pipeline_state_path)
        existing_line = ps_cur.get("lines", {}).get(key)
        if existing_line and existing_line.get("candidates"):
            for cand in existing_line["candidates"]:
                cid = str(cand["id"])
                wav_path = state.resolve_repo_rel(str(cand["wav_path"]), cfg.repo_dir)
                if not wav_path.is_file():
                    continue
                qa = evaluate_candidate(
                    candidate_id=cid,
                    wav_path=wav_path,
                    expected_text=text_tts,
                    voice=canonical_voice,
                    stem=stem,
                    config=cfg,
                    en_wav_path=en_wav,
                    lexicon_entries=lexicon_entries,
                    vad_backend=vad,
                    whisper_backend=whisper,
                    ser_backend=ser,
                )
                if not qa.passed and qa.recommended_action == "confirm_local_error" and qa.layer2.suspect_words:
                    qa = evaluate_candidate(
                        candidate_id=cid,
                        wav_path=wav_path,
                        expected_text=text_tts,
                        voice=canonical_voice,
                        stem=stem,
                        config=cfg,
                        en_wav_path=en_wav,
                        confirm_words_with_prompt=list(qa.layer2.suspect_words),
                        lexicon_entries=lexicon_entries,
                        vad_backend=vad,
                        whisper_backend=whisper,
                        ser_backend=ser,
                    )
                _save_candidate_qa(cfg, key, cid, qa)
                qa_results[cid] = qa
                attempts_used += 1
                if qa.passed:
                    passed_id = cid
                    break

    for acfg in attempt_configs[attempts_used:]:
        if passed_id is not None:
            break
        attempts_used += 1
        synth = tts_client.synthesize_candidate(
            cfg,
            voice=canonical_voice,
            stem=stem,
            text_tts=text_tts,
            escalation_step=acfg["escalation_step"],
            model_id=acfg["model_id"],
            voice_settings=acfg["voice_settings"],
            seed=acfg["seed"],
            client=client,
        )
        cid = str(synth["candidate_id"])
        wav_path = state.resolve_repo_rel(str(synth["wav_path"]), cfg.repo_dir)

        qa = evaluate_candidate(
            candidate_id=cid,
            wav_path=wav_path,
            expected_text=text_tts,
            voice=canonical_voice,
            stem=stem,
            config=cfg,
            en_wav_path=en_wav,
            lexicon_entries=lexicon_entries,
            vad_backend=vad,
            whisper_backend=whisper,
            ser_backend=ser,
        )
        if not qa.passed and qa.recommended_action == "confirm_local_error" and qa.layer2.suspect_words:
            qa = evaluate_candidate(
                candidate_id=cid,
                wav_path=wav_path,
                expected_text=text_tts,
                voice=canonical_voice,
                stem=stem,
                config=cfg,
                en_wav_path=en_wav,
                confirm_words_with_prompt=list(qa.layer2.suspect_words),
                lexicon_entries=lexicon_entries,
                vad_backend=vad,
                whisper_backend=whisper,
                ser_backend=ser,
            )

        _save_candidate_qa(cfg, key, cid, qa)
        qa_results[cid] = qa
        if qa.passed:
            passed_id = cid
            break

    ranked = rank_candidates(qa_results.values())
    best_id = passed_id or (ranked[0] if ranked else list(qa_results.keys())[-1])
    best_qa = qa_results[best_id]
    final_status = "qa_passed" if best_qa.passed else "manual_review"
    fx_tag = f", FX {preset_name}" if preset_name else ""
    if final_status == "qa_passed":
        ai_note = f"{best_id} ({attempts_used} att, CER={best_qa.layer2.whisper_cer:.3f}){fx_tag}"
    else:
        reasons_list = list(best_qa.layer1.flags) + list(best_qa.warnings)
        reasons_str = ", ".join(reasons_list[:3]) or best_qa.recommended_action or "qa_failed"
        ai_note = f"manual_review: {best_id} ({attempts_used} att, CER={best_qa.layer2.whisper_cer:.3f}, {reasons_str}){fx_tag}"

    res = _deploy_best(
        cfg=cfg,
        canonical_voice=canonical_voice,
        stem=stem,
        best_id=best_id,
        best_qa=best_qa,
        text_tts=text_tts,
        final_status=final_status,
        ai_note=ai_note,
        preset_name=preset_name,
        profile_hash=profile_hash,
    )
    res["attempts"] = attempts_used
    return res


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Uniwersalny runner bulk QA dla dubbingu PL (synthesis + 3-layer QA + KEX FX + state sync)."
    )
    parser.add_argument("--voice", required=True, help="Nazwa głosu (np. murus, GUARD2, Hammer3)")
    parser.add_argument("--stems", default=None, help="Lista stemów rozdzielona przecinkami (opcjonalnie)")
    parser.add_argument("--skip", default=None, help="Lista stemów do pominięcia (rozdzielona przecinkami)")
    parser.add_argument("--only-flagged", action="store_true", help="Przetwarzaj wyłącznie linie z review_state.flagged")
    parser.add_argument("--reopen-reviewed", action="store_true", help="Odblokuj i przelicz również linie oznaczone jako reviewed")
    parser.add_argument("--limit", type=int, default=None, help="Maksymalna liczba linii do przetworzenia")
    parser.add_argument("--attempt-budget", type=int, default=3, help="Maksymalna liczba prób TTS na linię (domyślnie 3)")
    parser.add_argument("--model-id", default=None, help="Model główny (domyślnie z voice_profiles.json lub eleven_v4_turbo)")
    parser.add_argument("--fallback-model-id", default="eleven_v4", help="Model eskalacji dla 3+ próby (domyślnie eleven_v4)")
    parser.add_argument("--stability", type=float, default=0.5, help="Bazowe stability (domyślnie 0.5)")
    parser.add_argument("--similarity-boost", type=float, default=0.85, help="similarity_boost (domyślnie 0.85)")
    parser.add_argument("--text-overrides-json", type=Path, default=None, help="Opcjonalny JSON z mapą STEM -> text_tts")
    parser.add_argument("--no-reuse-candidates", action="store_true", help="Nie reużywaj istniejących kandydatów z pipeline_state.json")
    parser.add_argument("--reset-budget", action="store_true", help="Zresetuj attempts_used_in_turn dla przetwarzanych linii (tryb rework)")
    parser.add_argument("--report", type=Path, default=None, help="Opcjonalna ścieżka do zapisu raportu JSON")
    parser.add_argument("--dry-run", action="store_true", help="Pokaż planowane stemy bez syntezy i modyfikacji stanu")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_arg_parser().parse_args(argv)
    cfg = PipelineConfig.from_env()
    canonical_voice = state.resolve_canonical_voice(cfg, args.voice)

    texts = _load_voice_texts(cfg, canonical_voice, args.text_overrides_json)
    include_stems = _parse_csv_stems(args.stems)
    skip_stems = _parse_csv_stems(args.skip)

    target_stems = _resolve_target_stems(
        cfg,
        canonical_voice,
        list(texts.keys()),
        include_stems=include_stems,
        skip_stems=skip_stems,
        only_flagged=args.only_flagged,
        reopen_reviewed=args.reopen_reviewed,
        limit=args.limit,
    )

    preset_name, profile_hash = _load_voice_sound_profile_meta(cfg, canonical_voice)
    if args.dry_run:
        print(
            f"voice={canonical_voice} preset={preset_name or 'none'} "
            f"stems={len(target_stems)} reopen_reviewed={args.reopen_reviewed}"
        )
        for stem in target_stems:
            print(f"  - {stem}")
        return 0

    if not target_stems:
        print(f"Brak linii do przetworzenia dla głosu '{canonical_voice}'.")
        return 0

    if args.reopen_reviewed:
        moved = _unlock_voice_in_review_state(
            cfg,
            canonical_voice,
            target_stems={s.upper() for s in target_stems},
        )
        print(f"Unlocked {moved} {canonical_voice} lines in review_state.json", flush=True)

    _, vprof = tts_client._lookup_voice_profile(cfg, canonical_voice)
    profile_model = str((vprof.get("sound_profile") or {}).get("tts", {}).get("model_id") or "").strip()
    primary_model = args.model_id or (
        profile_model if profile_model in tts_client.SUPPORTED_MODELS else "eleven_v4_turbo"
    )
    attempt_configs = _build_attempt_configs(
        primary_model=primary_model,
        fallback_model=args.fallback_model_id,
        attempt_budget=max(1, args.attempt_budget),
        base_stability=args.stability,
        similarity_boost=args.similarity_boost,
    )

    print(
        f"Running voice={canonical_voice} count={len(target_stems)} model={primary_model}->{args.fallback_model_id} "
        f"preset={preset_name or 'none'} budget={args.attempt_budget}",
        flush=True,
    )

    client = tts_client.create_tts_client(cfg)
    lexicon_entries = load_lexicon(cfg.tts_lexicon_path)
    vad = SileroVADBackend()
    whisper = FasterWhisperBackend()
    ser = AudonnxSERBackend()

    results: list[dict[str, Any]] = []
    for idx, stem in enumerate(target_stems, 1):
        print(f"[{idx}/{len(target_stems)}] Processing {stem}...", flush=True)
        res = _process_stem(
            cfg,
            canonical_voice,
            client,
            vad,
            whisper,
            ser,
            lexicon_entries,
            stem=stem,
            text_tts=texts[stem],
            attempt_configs=attempt_configs,
            reuse_existing=not args.no_reuse_candidates,
            reset_budget=args.reset_budget,
            preset_name=preset_name,
            profile_hash=profile_hash,
        )
        results.append(res)
        print(
            f"  -> {stem}: {res['ai_status']} ({res['attempts']} att, CER={res['cer']}, "
            f"dur={res['final_duration_s']}s, reasons={res['reasons']})",
            flush=True,
        )

    _sort_batch_queue_manual_first(cfg, canonical_voice)

    if args.report is not None:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    passed_cnt = sum(1 for r in results if r["ai_status"] == "qa_passed")
    manual_cnt = len(results) - passed_cnt
    print(f"DONE: {passed_cnt}/{len(results)} qa_passed, {manual_cnt} manual_review", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
