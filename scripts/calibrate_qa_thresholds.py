#!/usr/bin/env python3
"""Narzędzie CLI do offline'owej kalibracji progów QA (`dub_work/qa_baselines.json`)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent.parent
if str(REPO_DIR) not in sys.path:
    sys.path.insert(0, str(REPO_DIR))

from scripts.dub_pipeline.calibration import MIN_VOICE_SAMPLES, calibrate_from_review_state
from scripts.dub_pipeline.config import PipelineConfig, build_arg_parser


def main(argv: list[str] | None = None) -> int:
    parent = build_arg_parser(add_help=False)
    parser = argparse.ArgumentParser(
        parents=[parent],
        description="Kalibruje progi Warstw 2–3 QA na zaakceptowanych parach z review_state.json.",
    )
    parser.add_argument(
        "--min-samples",
        type=int,
        default=MIN_VOICE_SAMPLES,
        help=f"Minimalna liczba par per głos przed fallbackiem GLOBAL_DEFAULT (domyślnie {MIN_VOICE_SAMPLES})",
    )
    parser.add_argument(
        "--no-flagged-sanity",
        action="store_true",
        help="Pomiń obliczanie recallu na parach flagged",
    )
    parser.add_argument(
        "--max-pairs",
        type=int,
        default=None,
        help="Opcjonalny limit par do przetworzenia (do szybkich testów)",
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=None,
        help="Liczba równoległych procesów roboczych (domyślnie auto)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Nie zapisuj qa_baselines.json, wypisz jedynie raport",
    )
    args = parser.parse_args(argv)

    if args.min_samples < 1:
        parser.error("--min-samples must be a positive integer (>= 1)")
    if args.max_pairs is not None and args.max_pairs < 1:
        parser.error("--max-pairs must be a positive integer (>= 1)")
    if args.workers is not None and args.workers < 1:
        parser.error("--workers must be a positive integer (>= 1)")

    overrides = {
        k: v
        for k, v in vars(args).items()
        if k in {"repo_dir", "game_dir", "dub_work_dir", "local_snd_dir", "tts_lexicon_path", "tts_mock"}
        and v is not None
    }
    cfg = PipelineConfig.from_env(overrides=overrides)
    result = calibrate_from_review_state(
        cfg,
        min_samples=args.min_samples,
        include_flagged_sanity=not args.no_flagged_sanity,
        max_pairs=args.max_pairs,
        workers=args.workers,
        save=not args.dry_run,
    )
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
