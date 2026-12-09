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
   - Edit `dub_work/overrides/<Voice>.json` for phonetic, pacing, or translation fixes.

3. **Synthesize and convert to KEX WAV.**
   Run `python3 ./scripts/dub_voices.py --voice <Voice>` with appropriate scope flags (e.g. `--files STEM1,STEM2 --force` for targeted regeneration, `--kpf ttm` for *The Tarnished Mirror*, `--no-deploy` to skip copying to the game directory).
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
   Then verify format (`pcm_s16le`, `22050 Hz`, `mono`) and `must-sync` durations (`duration_pl <= duration_en` per `dub_work/sync_policy.json`; `free-duration` lines stay at natural tempo):
   ```bash
   python3 ./scripts/apply_atempo.py --voice <Voice> --verify
   ```

6. **Audit quality (on request or after batch runs).**
   - Automated Polish STT check: `python3 ./scripts/audit_whisper.py --voice <Voice>` (reports in `dub_work/whisper_audit/`).
   - Human listening TUI: `python3 ./scripts/review_wavs.py --voice <Voice>`.

## Completion Criteria

- Every target WAV passes `apply_atempo.py --voice <Voice> --verify` with zero format errors and zero `must-sync` overruns.
- Every voice with `sound_profile` in `dub_work/voice_profiles.json` has had `apply_sound_profile.py` applied *before* the final `apply_atempo.py` pass.
- Generated `.wav`/`.mp3` files and `dub_work/raw|src|ref/` remain untracked by Git.
