---
name: dub-qa-pipeline
description: >-
  Automated Polish AI dubbing QA loop for Thief Remastered via MCP tools
  (reconcile, next_batch, eleven_v4/v4_turbo synthesis, 3-layer local QA,
  escalation rungs a/b/c, KEX deployment, and TUI batch handoff).
---

# Automated Polish Dubbing QA Pipeline

Orchestrates 5-line dubbing QA batches using the `thief-dub-qa` MCP server (`./scripts/dub_mcp_server.py`, running in `.venv-qa`), with standalone CLI fallback in `scripts/dub_pipeline/`.

> For manual single-voice CLI operations (`--stt-only`, `--prepare-merge`, manual `apply_sound_profile.py` / `apply_atempo.py`), continue using `.agents/skills/dub-voice/SKILL.md`.

## Commands

- **`kolejna piątka <Voice>`**: Start or top up a 5-line batch for `<Voice>` (`priority`: `rework` → `flagged` → `unreviewed`).
- **`popraw <Voice>`**: Reconcile human feedback from `review_wavs.py --batch`, process `rework` items with human notes, and top up the batch to 5 lines.

## Batch Loop Workflow

### 1. Start Turn (`kolejna piątka <Voice>` / `popraw <Voice>`)

1. Call MCP tool `dub_next_batch(voice=<Voice>, limit=5, mode="priority", run_reconcile=true, attempt_budget=3)`.
   - This automatically runs `dub_reconcile` (promotes/rejects `proposed` lexicon entries, finalizes KEX if the user switched candidates with `C`, cleans `candidates/` for `human_accepted` lines, reopens `rework`/`flagged` lines, removes `fixed` items from `batch_queue.json`).
2. Read `GLOSSARY.md` (once per session or when updated) for canonical terminology, *Avoid* forms, and faction style, and check recent `human_note` feedback in `pipeline_state.json` / `batch_queue.json` so past phrasing corrections are not repeated.
3. If `items` is empty, call `dub_voice_status(voice=<Voice>)` and report completion.

### 2. Per-Line QA Loop (3–4 attempts max per line)

For each line in `items`:

1. **Draft base Polish `text_tts`**:
   - Derive from `stt_en` + `loc_en` + in-game context (stem prefix such as `SEC`, `BAK`, `AMB`, `ALR`) + `GLOSSARY.md`.
   - When `dialogue_context` is present (non-null) in the `dub_next_batch` item, read the full surrounding exchange (`turns[].en` and `turns[].pl`) before drafting `text_tts` so register (*ty*/*pan*), pronouns, callbacks, interrupted phrases (`--`), and emotional tone fit the whole conversation (for ad-hoc lookups outside a batch, run `python3 -m scripts.dub_pipeline.dialogue_context --stem <STEM>`).
   - Treat `loc_pl` and `current_text_tts` as hints only — **actively audit and rewrite** EN calques, literal word-for-word phrasing, opaque metaphors (e.g., *„woda wobec naszego kamienia”*), and forced/awkward archaisms (e.g., *„jeno”*, *„wiatr na pochodniach”*, *„wyobraźnia nazbyt się rozbiegała”*) into natural, idiomatic Polish that makes immediate sense to a Polish listener without knowing the English original and fits the faction register (translate from scratch when `overrides` has no entry).
   - Never patch only a single word/phonetic detail when the whole Polish sentence is a literal calque or unclear; fix the phrasing of the whole line against `loc_en`/`stt_en`.
   - Match Polish Audio Tags to the actual context of the line (e.g., `BAK` / calm-down lines use `[z ulgą]`, `[z namysłem]`, `[wzdycha]` rather than `[ze złością]`).
   - Use concise Polish `eleven_v4` / `eleven_v4_turbo` Audio Tags (e.g., `[szeptem]`, `[surowo]`, `[krótka pauza]`) — English tags can degrade Polish pronunciation on short utterances. Never use SSML `<break>` tags.
2. **Attempt loop (up to `attempt_budget`, default `3`, optionally `4`)**:
   1. Call `dub_synthesize_candidate(...)` → writes raw WAV to `dub_work/candidates/<Voice>/<STEM>/cand_XX.wav` (automatically applies `approved` `respelling` rules from `tts_lexicon.json`).
   2. Call `dub_evaluate_candidate(voice=..., stem=..., candidate_id=...)` → runs Layers 1–3 QA locally and updates lexicographic `ranking`.
   3. If `passed == true` → stop loop (`qa_passed`).
   4. **Free 2nd Whisper pass before `(b)`**: If `recommended_action == "confirm_local_error"` (1–2 suspect words), call `dub_evaluate_candidate(..., confirm_words_with_prompt=suspect_words)` (0 ElevenLabs credits).
      - If `passed` becomes `true`, stop loop (`qa_passed`).
   5. **Select escalation rung by error type**:
      - **`(a)` Global error** (Layer 1 hard fail: clipping/empty/tail_clipped, hallucination, wrong register/prosody, or `predicted_atempo > 1.30`, where `must-sync` `predicted_atempo` is computed against `sync_limit_s = max(EN, DE, FR)` from `dub_work/sync_policy.json`, fallback `duration_en_s`):
        Call `dub_synthesize_candidate(..., escalation_step="a_params", ...)` adjusting `stability`, `similarity_boost`, `seed`, punctuation, Audio Tags, or shortening phrasing for `must_sync`.
      - **`(b)` Confirmed local 1–2 word error**:
        Apply phonetic respelling *only* in `text_tts` + call `dub_lexicon_propose(canonical=..., target=..., kind="respelling", scope=..., voice=..., stem=..., candidate_id=...)`, then `dub_synthesize_candidate(..., escalation_step="b_phonetic", applied_lexicon_rule_ids=[entry_id], ...)`.
      - **`(c)` Failure of `(b)` on the same word**:
        Check `GLOSSARY.md` and faction register words (*„Zaprawdę”*, *„ino”*, *„dyć”*).
        - If protected → **stop immediately** and deploy best candidate with `final_ai_status="manual_review"` (never substitute a protected term; `GLOSSARY_TERM_PROTECTED` also enforces this).
        - Otherwise → substitute a single synonym *only* in `text_tts` (`loc_pl` stays untouched; pass `synonym_substitution={"original": ..., "replacement": ...}`; do **not** call `dub_lexicon_propose`) via `dub_synthesize_candidate(..., escalation_step="c_synonym", ...)`. Verify that the **entire** resulting Polish sentence remains natural, idiomatic, and faithful to `loc_en`/`stt_en` — if the surrounding phrasing is a literal EN calque, rewrite the whole phrase rather than swapping one word in isolation.
3. **Deploy best candidate to KEX**:
   - Call `dub_deploy_candidate(voice=..., stem=..., candidate_id=null, final_ai_status="qa_passed" | "manual_review", ai_note=..., mark_ready_to_listen=true)`.
   - Runs `pcm_s16le 22050 Hz mono` → `sound_profile` (if configured) → `apply_atempo` → `apply_atempo --verify`, updates `dub_work/overrides/<Voice>.json`, and marks `batch_queue.json` as `ready_to_listen`.

### 3. Human Handoff

Present a concise summary table (`stem`, `ai_status`, `attempts`, `lexicon_rules / synonyms`, `manual_review reason` if any) and instruct the user to run:

```bash
python3 ./scripts/review_wavs.py --batch
```

Remind the user of TUI controls:
- `C` — cycle through raw candidates (`1 → 2 → … → N`) and audition them directly from `dub_work/candidates/`
- `Spacja` — mark `fixed` (promotes winning candidate & `proposed` lexicon rules on next `reconcile`)
- `X` — mark `rework`, `N` — attach/edit rework note

## Hard Guardrails

- **Never** edit `GLOSSARY.md` or `local/localization/loc_polish.txt`. Use `dub_glossary_propose` to suggest new glossary terms in `dub_work/glossary_proposals.md`.
- **Never** set `status` to `"approved"` in `dub_work/tts_lexicon.json` manually; only `dub_reconcile` promotes `proposed` → `approved` after human acceptance.
- **Never** synthesize or overwrite lines with `status == "human_accepted"`.
- **Never** pass `style`, `speed`, `use_speaker_boost`, or SSML `<break>` tags to `eleven_v4` / `eleven_v4_turbo`.

## CLI Fallback & MCP Launch

Run the MCP server over `stdio`:

```bash
./.venv-qa/bin/python ./scripts/dub_mcp_server.py
```

If MCP is unavailable, equivalent standalone CLI commands exist in `scripts/dub_pipeline/`:
- `./.venv-qa/bin/python -m scripts.dub_pipeline.state reconcile --voice <Voice>`
- `./.venv-qa/bin/python -m scripts.dub_pipeline.state next-batch --voice <Voice> --limit 5`
- `./.venv-qa/bin/python -m scripts.dub_pipeline.tts_client --voice <Voice> --stem <STEM> --text "..."`
- `./.venv-qa/bin/python -m scripts.dub_pipeline.qa_engine --wav <CAND_WAV> --text "..." --voice <Voice> --stem <STEM>`
- `./.venv-qa/bin/python -m scripts.dub_pipeline.kex_postprocess --raw-wav <CAND_WAV> --output-wav <OUT_WAV> --voice <Voice> --stem <STEM>`
  - Note: `kex_postprocess` only converts/processes the WAV. When using the CLI fallback instead of `dub_deploy_candidate`, also sync `pipeline_state.json` (`deployed_candidate`, `status`), `overrides/<Voice>.json`, and `batch_queue.json` (`status: "ready_to_listen"`, `ai_status`, `ai_note`) so `review_wavs.py --batch` shows `● [AI✓]` instead of `…`. **Important schema detail:** entries in `batch_queue.json` (`items[]`) are keyed by `path` (e.g. `local/snd/<Voice>/Polish/<STEM>.wav`) and do **not** contain `voice`/`stem` fields — always match by `path` (or `Path(item["path"]).stem`). Similarly, entries in `dub_work/overrides/<Voice>.json` are nested under `items` (not top-level).
  - **Bulk / full-voice runs (> 5 lines) — use the universal runner:**
    Never create one-off scratch wrapper scripts (`run_<voice>_qa.py`). Use the built-in universal runner that orchestrates the same modules as `scripts/dub_mcp_server.py` (`tts_client`, `qa_engine`, `kex_postprocess` incl. `sound_profile` FX, `state`, `manifest.json`, and `batch_queue.json` sorted with `manual_review` first while preserving unrelated voices):
    ```bash
    ./.venv-qa/bin/python -m scripts.dub_pipeline.run_voice_qa --voice <Voice> [--only-flagged] [--stems STEM1,STEM2] [--skip STEM1,STEM2] [--reopen-reviewed] [--text-overrides-json overrides.json] [--report report.json] [--dry-run]
    ```
    Always run `--dry-run` first when uncertain about which stems are included. Only pass `--reopen-reviewed` when the user explicitly asks to re-synthesize already-accepted (`reviewed`) lines.
