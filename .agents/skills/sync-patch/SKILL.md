---
name: sync-patch
description: >-
  Sync Polish localization after a Thief Remastered game patch or audit
  loc_polish.txt, book fonts, and .srt subtitles against base.kpf.
---

# Game Patch Localization Sync

Procedure for detecting upstream English changes in `base.kpf`, updating `local/localization/loc_polish.txt`, and verifying book fonts and cutscene subtitles. Run `python3 ./scripts/sync_loc.py --help` for full CLI flags.

## Steps

1. **Generate the read-only diff report.**
   ```bash
   python3 ./scripts/sync_loc.py
   ```
   Game directory resolves automatically via `--game-dir`, `THIEF_GAME_DIR` (env or `.env`), or Steam library discovery. Inspect `patch_report.md` for `ADDED`, `REMOVED`, `CHANGED_EN`, book font checks, and movie `_pl.srt` checks.

2. **Apply structural key updates.**
   - Insert `ADDED` sections/keys as clean EN fallback: `python3 ./scripts/sync_loc.py --apply`
   - Remove obsolete `REMOVED` keys when confirmed: `python3 ./scripts/sync_loc.py --prune`

3. **Translate and check formatting.**
   Read `GLOSSARY.md` before editing text.
   - Translate all `ADDED` and updated `CHANGED_EN` entries in `local/localization/loc_polish.txt`, preserving faction voice and avoiding *Avoid* terms.
   - Add or update any missing/changed cutscene subtitles in `movies/*_pl.srt` and `movies/thief-ttm/*_pl.srt`, saved as **UTF-8 with BOM** and **CRLF** line endings.
   - Keep all mod assets inside `local/` and `movies/`; original `.kpf` archives stay untouched.

4. **Update the English baseline (only when adopting a new game patch).**
   ```bash
   python3 ./scripts/sync_loc.py --update-baseline
   ```
   Updates `reference/loc_english.txt` and `reference/base.kpf.sha256`.

5. **Re-verify.**
   Re-run `python3 ./scripts/sync_loc.py` (read-only) and inspect `patch_report.md`.

## Completion Criteria

- `patch_report.md` reports zero unhandled `ADDED`/`REMOVED` keys, zero missing book font overrides, and zero missing `_pl.srt` files.
- All edited `.srt` files use UTF-8 with BOM and CRLF line endings.
- `reference/loc_english.txt` and `reference/base.kpf.sha256` match the target game patch when syncing an update.
