# Research: ElevenLabs Emotion Tags & Model Settings in `dub_voices.py`

Date: 2026-12-13  
Issue: [#41](https://github.com/memus/thief-remastered-PL/issues/41) (Map: [#40](https://github.com/memus/thief-remastered-PL/issues/40))

## 1. Models Configured in `dub_work/voice_profiles.json` & `dub_work/manifest.json`

### `dub_work/voice_profiles.json`
- **`eleven_v4_turbo`**:
  - Under `voice_settings.model_id`: `Cutty`, `GUARD1`, `GUARD2`, `GUARD3`, `Hammer1`, `Hammer2`, `Hammer3` (all with `stability: 0.0`; `Hammer2` and `Hammer3` also define `similarity_boost: 0.8` and top-level `tts_prefix`).
  - Under `sound_profile.tts.model_id`: `murus` (`language_code: "pl"`, `output_format: "mp3_44100_192"`).
- **`eleven_v4`**:
  - Under `sound_profile.tts.model_id`: `Garrett` (`language_code: "pl"`, `output_format: "mp3_44100_128"`, `tts_prefix: ""`, `voice_settings: {"stability": 0.5, "similarity_boost": 0.85, "style": 0.0}`).
- **Unspecified in `voice_profiles.json` (20 voices)**:
  - `EYE`, `MISC_VOS`, `ConTrick`, `Ramirez`, `KEEPER1`, `Keeper2`, `Hermit`, `Shrimp`, `ape1`, `ape2`, `Opera1`, `mage2`, `Opera2`, `Pris1`, `Pris2`, `mage1`, `sv2`, `sv1`, `thief2`, `THIEF1` only store `voice_id`, `cloned_from`, and `updated_at`.

### `dub_work/manifest.json` (synthesized items)
- `eleven_v4`: 1,252 items
- `eleven_v4_turbo`: 1,134 items
- `eleven_v3`: 294 items
- `eleven_multilingual_v2`: 7 items

## 2. How `scripts/dub_voices.py` Sends Text & Settings to ElevenLabs

1. **Profile settings are NOT auto-loaded (`scripts/dub_voices.py:1102, 1320`)**:
   - `dub_voices.py` only reads `voice_id` from `dub_work/voice_profiles.json`.
   - It ignores `model_id`, `voice_settings` (`stability`, `similarity_boost`, `style`), `tts_prefix`, and `sound_profile.tts` in `voice_profiles.json`.
   - Instead, synthesis uses CLI arguments: `--model-id` (default `eleven_v4_turbo`), `--stability` (default `0.5`), `--similarity-boost` (default `0.78`), `--speed` (default `None`), and `--tts-prefix` (default `""`).
2. **Override loading (`load_overrides`, lines 862–891)**:
   - Reads `entry["text_tts"]` (unless `entry["skip"]` is truthy) and optional per-item `entry["speed"]` (`0.7 <= speed <= 1.2`, overriding `--speed`).
3. **Text transformation (`apply_phonetic_rules`, lines 183–192, 1254–1260)**:
   - `use_v3_tags` is enabled when `args.model_id.startswith("eleven_v3") or args.model_id.startswith("eleven_v4")`.
   - When `use_v3_tags=True`: Polish parenthetical stage directions (e.g. `(Kaszel)`, `(Wzdycha)`, `(Śmieje się)`) are mapped via `STAGE_DIRECTION_V3_MAP` to bracketed tags (`[cough]`, `[sighs]`, `[laughs]`, etc.), and any other `(...)` are stripped.
   - When `use_v3_tags=False`: all `(...)` are replaced with `"..."`.
   - `PHONETIC_RULES` rewrites `Garrett` → `Garet`, `Garrettcie` → `Garecie`, `Cholera` → `Holera`, then whitespace is collapsed.
   - **No `[...]` sanitization**: Square-bracket tags already present in `text_tts` are passed verbatim to ElevenLabs regardless of `--model-id`. Running `--model-id eleven_multilingual_v2` against overrides containing `[...]` will send those tags raw to the API.
4. **API call (`elevenlabs_tts`, lines 894–934)**:
   - Sends `POST https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format=mp3_44100_128` with `text`, `model_id`, `language_code: "pl"`, and `voice_settings` (`stability`, `similarity_boost`, `style`, `use_speaker_boost: True`, and optional `speed`).

## 3. Existing Tag Patterns in `dub_work/overrides/`

Overrides already use inline square-bracket tags extensively (no SSML `<break>` tags are present):
- Top tags in `text_tts`: `[shouts]` (675), `[laughs]` (565), `[angry]` (437), `[groans]` (319), `[cough]` (284), `[clears throat]` (196), `[sighs]` (95), `[panicked]` (59), `[annoyed]` (53), `[gasps]` (49), `[screams]` (42), `[scoffs]` (34), `[whispers]` (32), `[chuckles]` (24), `[ominously]` (8), `[weakly]` (7).
- Stacked and compound tags are also used, e.g. `[weakly] [raspy] [cough]` (`Cutty.json`) and `[panicked, shouts]` (`ConTrick.json`).

## 4. Model Compatibility & Tag Rules (ElevenLabs Docs)

| Feature | `eleven_v4` / `eleven_v4_turbo` | `eleven_v3` | `eleven_multilingual_v2` |
| --- | --- | --- | --- |
| Square-bracket Audio Tags (`[sighs]`, `[whispers]`, `[angry]`, `[shouts]`, `[cough]`, etc.) | **Supported** (natural-language cues + sound effects) | **Supported** (natural-language cues) | **Not supported** (risk of reading `[...]` aloud) |
| Pause syntax | `[pause]`, `[long pause]`, punctuation (`.`, `,`, `—`, `...`) | `[pauses]`, `[hesitates]`, punctuation (`...`, `—`) | SSML `<break time="1.0s" />` (up to `3.0s`) |
| SSML `<break .../>` | **Not supported** (ignored or read aloud) | **Not supported** (ignored or read aloud) | **Supported** (overuse can destabilize speech) |

### Practical Safeguards Against Reading Tags Aloud
1. **Never use `eleven_multilingual_v2` on `text_tts` with `[...]` tags** — `dub_voices.py` does not strip `[...]` when `use_v3_tags=False`.
2. **Keep tags concise (1–2 words)** in `eleven_v3` / `eleven_v4*`; long multi-word descriptions inside `[...]` risk being spoken literally.
3. **Mind `stability`**: Audio tags respond best at lower `stability` (`0.0`–`0.5`, Natural/Creative); high stability can cause the model to ignore tags. Remember to pass `--stability` explicitly if needed, since `dub_voices.py` defaults to `0.5` rather than reading `voice_profiles.json`.
4. **Use `[pause]` / `[long pause]` and punctuation (`...`, `—`)** instead of SSML `<break>` tags on `eleven_v4` / `eleven_v4_turbo` / `eleven_v3`.

## Sources
- `dub_work/voice_profiles.json`
- `dub_work/manifest.json`
- `dub_work/overrides/*.json`
- `scripts/dub_voices.py`
- ElevenLabs Documentation: Audio Tags (`eleven_v3`, `eleven_v4`, `eleven_v4_turbo`) and SSML `<break>` (`eleven_multilingual_v2`) via `elevenlabs.io`
