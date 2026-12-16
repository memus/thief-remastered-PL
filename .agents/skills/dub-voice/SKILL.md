---
name: dub-voice
description: >-
  Generate, regenerate, or post-process Polish AI dubbing WAVs for Thief
  Remastered voices (STT/merge, ElevenLabs TTS, sound_profile FX, must-sync
  atempo, Whisper audit).
---

# Polish Voice Dubbing Pipeline

End-to-end procedure for synthesizing, regenerating, and verifying Polish WAV files under `local/snd/<Voice>/Polish/`. Run `python3 ./scripts/<script>.py --help` for full CLI flags instead of guessing options.

## Steps

1. **Load domain and voice config.**
   Read `GLOSSARY.md` (canonical names, *Avoid* forms, TTS phonetic spellings like *„Garecie”*) and check the target voice entry in `dub_work/voice_profiles.json` (`voice_id`, `model_id`, and whether `sound_profile` is defined).

2. **Prepare or update the line script.**
   - For a new voice or refreshed STT: run `python3 ./scripts/dub_voices.py --voice <Voice> --stt-only` (or `--prepare-merge` if `dub_work/stt/<Voice>.json` already exists).
   - Edit `dub_work/overrides/<Voice>.json` for phonetic, pacing, or translation fixes. Before translating or rewriting a line, check whether it belongs to a larger conversation or sequential monologue via `python3 -m scripts.dub_pipeline.dialogue_context --stem <STEM>` so pronouns, register (*ty*/*pan*), callbacks, and tone match the surrounding turns.

3. **Synthesize and convert to KEX WAV.**
   Run `python3 ./scripts/dub_voices.py --voice <Voice> --overrides dub_work/overrides/<Voice>.json` with appropriate scope flags (e.g. `--files STEM1,STEM2 --force` for targeted regeneration, `--kpf ttm` for *The Tarnished Mirror*, `--no-deploy` to skip copying to the game directory).
   - Game directory resolves automatically via `--game-dir`, `THIEF_GAME_DIR` (env or `.env`), or Steam library discovery.
   - `dub_voices.py` skips `NON_HUMAN_VOICES`; keep non-verbal lines and opera singing in original EN.

4. **Apply `sound_profile` FX when configured.**
   `dub_voices.py` overwrites WAVs without `sound_profile` effects. If the voice has a `sound_profile` in `dub_work/voice_profiles.json`, run:
   ```bash
   python3 ./scripts/apply_sound_profile.py --voice <Voice>
   ```
   Pass `--files STEM1,STEM2` when regenerating a subset. Skip this step if the voice has no `sound_profile`.

5. **Enforce `must-sync` timing and verify KEX format.**
   Always run *after* step 4 because reverb tails lengthen audio:
   ```bash
   python3 ./scripts/apply_atempo.py --voice <Voice>
   ```
   Then verify format (`pcm_s16le`, `22050 Hz`, `mono`) and `must-sync` durations (`duration_pl <= sync_limit_s`, where `sync_limit_s = max(EN, DE, FR)` cached in `dub_work/sync_policy.json` with fallback to `duration_en`; `free-duration` lines stay at natural tempo):
   ```bash
   python3 ./scripts/apply_atempo.py --voice <Voice> --verify
   ```

6. **Audit quality (on request or after batch runs).**
   - Automated Polish STT check: `python3 ./scripts/audit_whisper.py --voice <Voice>` (reports in `dub_work/whisper_audit/`).
   - Human listening TUI: `python3 ./scripts/review_wavs.py --voice <Voice>`.

## Batch Review Workflow (5-Line Batches)

Hybrid workflow for fixing flagged lines in 5-line batches without manually copying WAV paths. State is shared via `dub_work/batch_queue.json`.

### `kolejna piątka` (New 5-Line Batch)

1. **Initialize batch.**
   Run `python3 ./scripts/batch_queue.py init --voice <Voice> --limit 5` to pull up to 5 `flagged` paths from `dub_work/review_state.json` into `dub_work/batch_queue.json` with status `in_batch` (does not modify `review_state.json`).
2. **Review and accept lines 1-by-1 (1/5…5/5).**
   For each line, present:
   - Stem and WAV path from `dub_work/batch_queue.json`
   - EN STT (`dub_work/stt/<Voice>.json`)
   - Conversation context from `python3 -m scripts.dub_pipeline.dialogue_context --stem <STEM>` (whenever the line belongs to a larger dialogue or sequential monologue)
   - Current PL (`dub_work/overrides/<Voice>.json`)
   - Proposed PL compliant with `GLOSSARY.md` and short Polish `[...]` expression tags (e.g. `[szeptem]`, `[krzyczy]`, `[wzdycha]`, `[ze złością]`, supported by `eleven_v4` / `eleven_v4_turbo` / `eleven_v3`; tags are preserved without stripping, and TTS settings default to `dub_work/voice_profiles.json`). Always translate from `loc_en`/`stt_en` + in-game context (stem prefix and `dialogue_context` when present) into natural, idiomatic Polish that makes immediate sense without knowing the English original — actively rewrite literal EN calques and opaque metaphors rather than only patching single words, and keep register, pronouns, callbacks, and interrupted phrases (`--`) consistent with surrounding turns.

   Update `dub_work/overrides/<Voice>.json` as each line is accepted.
3. **Regenerate the 5 stems together.**
   Run the full chain for `STEM1,...,STEM5`:
   - `python3 ./scripts/dub_voices.py --voice <Voice> --overrides dub_work/overrides/<Voice>.json --files STEM1,...,STEM5 --force`
   - `python3 ./scripts/apply_sound_profile.py --voice <Voice> --files STEM1,...,STEM5` (only if the voice has `sound_profile` in `dub_work/voice_profiles.json`)
   - `python3 ./scripts/apply_atempo.py --voice <Voice>`
   - `python3 ./scripts/apply_atempo.py --voice <Voice> --verify`
4. **Mark ready for listening.**
   For each of the 5 paths, run:
   ```bash
   python3 ./scripts/batch_queue.py set-status --path <WAV_PATH> --status ready_to_listen
   ```
5. **User listening in TUI.**
   Instruct the user to run (or switch to) `python3 ./scripts/review_wavs.py --batch` (auto-reloads `dub_work/batch_queue.json` every 100 ms):
   - `Spacja` = `fixed` (also moves the path from `flagged` to `reviewed` in `dub_work/review_state.json`)
   - `X` = `rework`
   - `N` = `note` (attach/edit rework note)
   - `B` = toggle between batch view and full file list

### `popraw` (Rework Loop)

1. **Inspect rework items.**
   Run `python3 ./scripts/batch_queue.py status` (or `--json`) and collect every item with status `rework` along with its `note`.
2. **Fix 1-by-1 and regenerate.**
   Iterate through `rework` lines 1-by-1 with the user, checking `python3 -m scripts.dub_pipeline.dialogue_context --stem <STEM>` for multi-line conversation context and evaluating the full sentence against `loc_en`/`stt_en` and in-game context (rewrite literal EN calques or unclear phrasing as a whole rather than only swapping one word/phonetic spelling), update `dub_work/overrides/<Voice>.json`, and run the full regeneration chain (`dub_voices.py --voice <Voice> --overrides dub_work/overrides/<Voice>.json --files ... --force` → `apply_sound_profile.py` if configured → `apply_atempo.py` → `apply_atempo.py --verify`) *only* for the `rework` stems.
3. **Drop `fixed` items and top up to 5.**
   Remove any `fixed` items from `dub_work/batch_queue.json` so they are no longer displayed in `--batch` view. If fewer than 5 items remain and more `flagged` lines exist for `<Voice>` in `dub_work/review_state.json`, add the next `flagged` paths to bring the batch back to 5, then review and regenerate those newly added lines 1-by-1 (`kolejna piątka` steps 2–3).
4. **Return to listening.**
   Set each regenerated path (`rework` and newly added) to `ready_to_listen` and clear its `note` via `python3 ./scripts/batch_queue.py set-status --path <WAV_PATH> --status ready_to_listen --note ""`, then repeat until no `flagged` items remain.

## Completion Criteria

- Every target WAV passes `apply_atempo.py --voice <Voice> --verify` with zero format errors and zero `must-sync` overruns.
- Every voice with `sound_profile` in `dub_work/voice_profiles.json` has had `apply_sound_profile.py` applied *before* the final `apply_atempo.py` pass.
- Generated `.wav`/`.mp3` files and `dub_work/raw|src|ref/` remain untracked by Git.
