#!/usr/bin/env python3
"""3-way localization sync & patch checker for Thief: The Dark Project Remastered (PL).

Compares:
  - baseline EN: reference/loc_english.txt
  - current EN:  <game-dir>/base.kpf -> localization/loc_english.txt
  - Polish:      local/localization/loc_polish.txt

Modes:
  (default)          Read-only report -> patch_report.md
  --apply            Insert ADDED sections/keys as clean EN fallback (no removals)
  --prune            Remove REMOVED keys from loc_polish.txt
  --update-baseline  Update reference/loc_english.txt and reference/base.kpf.sha256
"""

from __future__ import annotations

import argparse
import dataclasses
import datetime as dt
import hashlib
import re
import sys
import zipfile
from collections import OrderedDict
from pathlib import Path

try:
    from scripts.dub_pipeline.atomic_io import atomic_write_bytes, atomic_write_text
    from scripts.game_paths import missing_game_dir_message, resolve_game_dir
except ImportError:
    from dub_pipeline.atomic_io import atomic_write_bytes, atomic_write_text
    from game_paths import missing_game_dir_message, resolve_game_dir

REPO_DIR = Path(__file__).resolve().parent.parent

SECTION_RE = re.compile(r"^\[([^\]]+)\]\s*$")
# Matches: key = "value" [optional // comment]
KEY_VALUE_RE = re.compile(
    r'^(?P<key>[^=\r\n]+?)\s*=\s*"(?P<value>(?:\\.|[^"\\])*)"(?P<tail>\s*(?://.*)?)?$'
)

# Book styles in thiefee.kpf that are already audited in Ticket
# podmiana-czcionek-bez-polskich-znakow.md:
#   - 7 overridden styles (Delphin-Two.otf / j.d.ttf)
#   - 3 native styles using EBGaramond-Bold.ttf (full Polish support)
KNOWN_BOOK_STYLES = {
    "graveD10",
    "ledger",
    "ledger2",
    "parch",
    "parch2",
    "parch3",
    "PBOOK",
    "pbook2",
    "plaque",
    "STONED4",
}

OVERRIDDEN_BOOK_STYLES = {
    "ledger",
    "ledger2",
    "parch",
    "parch2",
    "parch3",
    "PBOOK",
    "pbook2",
}

LANG_SRT_RE = re.compile(
    r"^(?P<stem>.+?)(?:_(?P<lang>de|es|fr|it|ja|pl|pt|zh-Hans|zh-Hant))?\.srt$"
)


@dataclasses.dataclass(frozen=True)
class Entry:
    section: str
    key: str
    value: str
    raw_line: str
    line_no: int


@dataclasses.dataclass
class ParsedLoc:
    entries: OrderedDict[tuple[str, str], Entry]
    sections_order: list[str]
    raw_lines: list[str]


def parse_loc_text(text: str) -> ParsedLoc:
    """Parse KEX localization file into ordered (section, key) entries."""
    lines = text.splitlines()
    entries: OrderedDict[tuple[str, str], Entry] = OrderedDict()
    sections_order: list[str] = []
    seen_sections: set[str] = set()
    current_section = ""

    for idx, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped or stripped.startswith("//"):
            continue

        sec_match = SECTION_RE.match(stripped)
        if sec_match:
            current_section = sec_match.group(1)
            if current_section not in seen_sections:
                seen_sections.add(current_section)
                sections_order.append(current_section)
            continue

        kv_match = KEY_VALUE_RE.match(line)
        if kv_match:
            key = kv_match.group("key").strip()
            value = kv_match.group("value")
            entries[(current_section, key)] = Entry(
                section=current_section,
                key=key,
                value=value,
                raw_line=line,
                line_no=idx,
            )

    return ParsedLoc(entries=entries, sections_order=sections_order, raw_lines=lines)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def read_kpf_text(kpf_path: Path, inner_path: str) -> bytes:
    with zipfile.ZipFile(kpf_path, "r") as zf:
        return zf.read(inner_path)


def check_books_sanity(game_dir: Path, repo_dir: Path) -> dict[str, list[str]]:
    """Inspect books/*/TEXTFONT.FON in thiefee.kpf & base.kpf vs local/books/."""
    found_styles: set[str] = set()
    corrupt_kpfs: list[str] = []
    for kpf_name in ("thiefee.kpf", "base.kpf"):
        kpf_path = game_dir / kpf_name
        if not kpf_path.exists():
            continue
        try:
            with zipfile.ZipFile(kpf_path, "r") as zf:
                for name in zf.namelist():
                    parts = name.split("/")
                    if len(parts) >= 3 and parts[0] == "books" and parts[-1] == "TEXTFONT.FON":
                        found_styles.add(parts[1])
        except (zipfile.BadZipFile, OSError) as exc:
            corrupt_kpfs.append(f"{kpf_name}: {exc}")

    new_styles = sorted(found_styles - KNOWN_BOOK_STYLES)
    missing_local_pl: list[str] = []
    missing_game_pl: list[str] = []

    for style in sorted(OVERRIDDEN_BOOK_STYLES):
        repo_pl = repo_dir / "local" / "books" / style / "pl" / "TEXTFONT.FON"
        repo_fb = repo_dir / "local" / "books" / style / "TEXTFONT.FON"
        if not repo_pl.exists() and not repo_fb.exists():
            missing_local_pl.append(style)

        game_pl = game_dir / "local" / "books" / style / "pl" / "TEXTFONT.FON"
        game_fb = game_dir / "local" / "books" / style / "TEXTFONT.FON"
        if not game_pl.exists() and not game_fb.exists():
            missing_game_pl.append(style)

    return {
        "found_styles": sorted(found_styles),
        "new_styles": new_styles,
        "missing_repo_overrides": missing_local_pl,
        "missing_game_overrides": missing_game_pl,
        "corrupt_kpfs": corrupt_kpfs,
    }


def _check_srt_encoding_and_eol(srt_path: Path) -> list[str]:
    """Return AGENTS.md encoding/EOL violation reasons for a *_pl.srt file."""
    raw = srt_path.read_bytes()
    reasons: list[str] = []
    if not raw.startswith(b"\xef\xbb\xbf"):
        reasons.append("missing UTF-8 BOM")
    try:
        raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        reasons.append("invalid UTF-8")
        return reasons
    without_crlf = raw.replace(b"\r\n", b"")
    if b"\n" in without_crlf or b"\r" in without_crlf:
        reasons.append("non-CRLF line endings")
    return reasons


def check_movies_sanity(game_dir: Path, repo_dir: Path) -> dict[str, list[str]]:
    """Verify every subtitled movie in game_dir/movies has a _pl.srt in game and repo, and check UTF-8 BOM + CRLF."""
    game_movies = game_dir / "movies"
    repo_movies = repo_dir / "movies"
    subtitled_stems: set[Path] = set()

    if game_movies.exists():
        for srt in game_movies.rglob("*.srt"):
            rel = srt.relative_to(game_movies)
            match = LANG_SRT_RE.match(rel.name)
            if not match:
                continue
            stem_rel = rel.parent / match.group("stem")
            subtitled_stems.add(stem_rel)

    missing_in_game: list[str] = []
    missing_in_repo: list[str] = []

    for stem_rel in sorted(subtitled_stems):
        pl_rel = stem_rel.parent / f"{stem_rel.name}_pl.srt"
        if not (game_movies / pl_rel).exists():
            missing_in_game.append(pl_rel.as_posix())
        if not (repo_movies / pl_rel).exists():
            missing_in_repo.append(pl_rel.as_posix())

    encoding_violations: list[str] = []
    if repo_movies.exists():
        for srt in sorted(repo_movies.rglob("*_pl.srt")):
            reasons = _check_srt_encoding_and_eol(srt)
            if reasons:
                rel = srt.relative_to(repo_movies).as_posix()
                encoding_violations.append(f"{rel} ({', '.join(reasons)})")

    return {
        "total_subtitled": [str(len(subtitled_stems))],
        "missing_in_game": missing_in_game,
        "missing_in_repo": missing_in_repo,
        "encoding_violations": encoding_violations,
    }


def apply_added_keys(
    polish_loc: ParsedLoc,
    current_en: ParsedLoc,
    added_keys: list[tuple[str, str]],
) -> str:
    """Insert ADDED keys into polish_loc in their matching sections (clean EN fallback)."""
    if not added_keys:
        return "\n".join(polish_loc.raw_lines) + "\n"

    by_section: OrderedDict[str, list[Entry]] = OrderedDict()
    for sec_key in added_keys:
        entry = current_en.entries[sec_key]
        by_section.setdefault(entry.section, []).append(entry)

    lines = list(polish_loc.raw_lines)

    # Locate the last line index of each section's body (last occurrence if repeated)
    def find_section_insert_index(target_section: str) -> int | None:
        current_sec = ""
        last_sec_start: int | None = None
        last_sec_end: int | None = None

        for i, line in enumerate(lines):
            stripped = line.strip()
            m = SECTION_RE.match(stripped)
            if m:
                if current_sec == target_section:
                    last_sec_end = i
                current_sec = m.group(1)
                if current_sec == target_section:
                    last_sec_start = i
                    last_sec_end = len(lines)

        if last_sec_start is None or last_sec_end is None:
            return None

        # Walk back over trailing blank lines before the next section
        insert_at = last_sec_end
        while insert_at > last_sec_start + 1 and not lines[insert_at - 1].strip():
            insert_at -= 1
        return insert_at

    new_sections: list[tuple[str, list[Entry]]] = []
    for section, entries in by_section.items():
        insert_at = find_section_insert_index(section)
        if insert_at is None:
            new_sections.append((section, entries))
        else:
            to_insert = [e.raw_line for e in entries]
            lines[insert_at:insert_at] = to_insert

    for section, entries in new_sections:
        if lines and lines[-1].strip():
            lines.append("")
        lines.append(f"[{section}]")
        lines.extend(e.raw_line for e in entries)

    return "\n".join(lines) + "\n"


def prune_removed_keys(
    polish_loc: ParsedLoc,
    removed_keys: set[tuple[str, str]],
) -> str:
    """Remove specified dead (section, key) lines from polish_loc."""
    if not removed_keys:
        return "\n".join(polish_loc.raw_lines) + "\n"

    out_lines: list[str] = []
    current_section = ""

    for line in polish_loc.raw_lines:
        stripped = line.strip()
        sec_match = SECTION_RE.match(stripped)
        if sec_match:
            current_section = sec_match.group(1)
            out_lines.append(line)
            continue

        kv_match = KEY_VALUE_RE.match(line)
        if kv_match:
            key = kv_match.group("key").strip()
            if (current_section, key) in removed_keys:
                continue

        out_lines.append(line)

    return "\n".join(out_lines) + "\n"


def escape_md_inline(text: str) -> str:
    return text.replace("`", "\\`").replace("\n", "\\n")


def render_report(
    *,
    base_kpf_sha: str,
    baseline_sha: str | None,
    added: list[tuple[str, str]],
    changed_en: list[tuple[str, str]],
    removed: list[tuple[str, str]],
    baseline_loc: ParsedLoc,
    current_en: ParsedLoc,
    polish_loc: ParsedLoc,
    books_sanity: dict[str, list[str]],
    movies_sanity: dict[str, list[str]],
) -> str:
    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    sha_status = (
        "MATCH"
        if baseline_sha and baseline_sha == base_kpf_sha
        else ("CHANGED" if baseline_sha else "NO BASELINE CHECKSUM")
    )

    out: list[str] = [
        "# Raport synchronizacji `loc_polish.txt` (`patch_report.md`)",
        "",
        f"- **Wygenerowano**: {now}",
        f"- **`base.kpf` SHA-256**: `{base_kpf_sha}` ({sha_status})",
        f"- **ADDED** (nowe w EN, brak w PL): **{len(added)}**",
        f"- **CHANGED_EN** (zmienione w EN względem baseline): **{len(changed_en)}**",
        f"- **REMOVED** (obecne w PL, usunięte z EN): **{len(removed)}**",
        "",
    ]

    out.append("## 1. `ADDED` — nowe klucze w `loc_english.txt`")
    out.append("")
    if not added:
        out.append("_Brak nowych kluczy._")
    else:
        for sec, key in added:
            val = escape_md_inline(current_en.entries[(sec, key)].value)
            out.append(f"- `[{sec}]` `{key}` = `{val}`")
    out.append("")

    out.append("## 2. `CHANGED_EN` — zmieniona treść EN względem `reference/loc_english.txt`")
    out.append("")
    if not changed_en:
        out.append("_Brak zmian treści EN._")
    else:
        for sec, key in changed_en:
            old_val = escape_md_inline(baseline_loc.entries[(sec, key)].value)
            new_val = escape_md_inline(current_en.entries[(sec, key)].value)
            pl_entry = polish_loc.entries.get((sec, key))
            pl_val = escape_md_inline(pl_entry.value) if pl_entry else "(brak w PL)"
            out.append(f"- `[{sec}]` `{key}`")
            out.append(f"  - **Stary EN**: `{old_val}`")
            out.append(f"  - **Nowy EN**: `{new_val}`")
            out.append(f"  - **Bieżący PL**: `{pl_val}`")
    out.append("")

    out.append("## 3. `REMOVED` — klucze usunięte z `loc_english.txt`")
    out.append("")
    if not removed:
        out.append("_Brak usuniętych kluczy._")
    else:
        for sec, key in removed:
            pl_val = escape_md_inline(polish_loc.entries[(sec, key)].value)
            out.append(f"- `[{sec}]` `{key}` = `{pl_val}`")
    out.append("")

    out.append("## 4. Sanity check zasobów zależnych (`books/` i `movies/`)")
    out.append("")
    out.append(
        f"- **Style ksiąg (`books/*/TEXTFONT.FON`)**: znaleziono {len(books_sanity['found_styles'])} stylów."
    )
    if books_sanity["new_styles"]:
        out.append(
            f"  - **UWAGA — nowe nieznane style**: {', '.join(f'`{s}`' for s in books_sanity['new_styles'])}"
        )
    else:
        out.append("  - Brak nowych stylów ksiąg.")
    if books_sanity["missing_repo_overrides"]:
        out.append(
            f"  - **Brak VFONT PL w repo (`local/books/`)**: {', '.join(f'`{s}`' for s in books_sanity['missing_repo_overrides'])}"
        )
    if books_sanity["missing_game_overrides"]:
        out.append(
            f"  - **Brak VFONT PL w grze (`<game>/local/books/`)**: {', '.join(f'`{s}`' for s in books_sanity['missing_game_overrides'])}"
        )

    if books_sanity.get("corrupt_kpfs"):
        out.append(
            f"  - **Uszkodzone archiwa KPF**: {', '.join(f'`{c}`' for c in books_sanity['corrupt_kpfs'])}"
        )

    total_movies = movies_sanity["total_subtitled"][0]
    out.append(f"- **Napisy filmowe (`movies/*_pl.srt`)**: sprawdzono {total_movies} filmów z napisami.")
    if movies_sanity["missing_in_game"]:
        out.append(
            f"  - **Brak `_pl.srt` w grze**: {', '.join(f'`{m}`' for m in movies_sanity['missing_in_game'])}"
        )
    if movies_sanity["missing_in_repo"]:
        out.append(
            f"  - **Brak `_pl.srt` w repo**: {', '.join(f'`{m}`' for m in movies_sanity['missing_in_repo'])}"
        )
    if movies_sanity.get("encoding_violations"):
        out.append(
            f"  - **Naruszenia UTF-8 BOM + CRLF w `*_pl.srt`**: {', '.join(f'`{v}`' for v in movies_sanity['encoding_violations'])}"
        )
    if (
        not movies_sanity["missing_in_game"]
        and not movies_sanity["missing_in_repo"]
        and not movies_sanity.get("encoding_violations")
    ):
        out.append("  - Komplet plików `*_pl.srt` obecny w grze i w repo (UTF-8 BOM + CRLF OK).")
    out.append("")

    return "\n".join(out)


def _encode_preserving_format(text: str, *, has_bom: bool, newline: str) -> bytes:
    normalized = text.replace("\r\n", "\n")
    if newline == "\r\n":
        normalized = normalized.replace("\n", "\r\n")
    return normalized.encode("utf-8-sig" if has_bom else "utf-8")


def read_baseline_sha(path: Path) -> str | None:
    if not path.exists():
        return None
    first = path.read_text(encoding="utf-8").strip().split()
    return first[0] if first else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="3-way sync and patch checker for Thief Remastered PL localization."
    )
    parser.add_argument(
        "--game-dir",
        type=Path,
        default=None,
        help="Game directory (default: auto-detect via THIEF_GAME_DIR / .env / Steam).",
    )
    parser.add_argument("--repo-dir", type=Path, default=REPO_DIR)
    parser.add_argument("--baseline", type=Path, default=None)
    parser.add_argument("--checksum-file", type=Path, default=None)
    parser.add_argument("--polish", type=Path, default=None)
    parser.add_argument("--report", type=Path, default=None)
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Insert ADDED sections/keys into loc_polish.txt as clean EN fallback.",
    )
    parser.add_argument(
        "--prune",
        action="store_true",
        help="Remove REMOVED keys from loc_polish.txt.",
    )
    parser.add_argument(
        "--update-baseline",
        action="store_true",
        help="Explicitly update reference/loc_english.txt and base.kpf.sha256.",
    )
    args = parser.parse_args(argv)

    repo_dir: Path = args.repo_dir
    game_dir = resolve_game_dir(args.game_dir, repo_dir=repo_dir)
    if game_dir is None:
        print(missing_game_dir_message(), file=sys.stderr)
        return 2
    baseline_path: Path = args.baseline or (repo_dir / "reference" / "loc_english.txt")
    checksum_path: Path = args.checksum_file or (repo_dir / "reference" / "base.kpf.sha256")
    polish_path: Path = args.polish or (repo_dir / "local" / "localization" / "loc_polish.txt")
    report_path: Path = args.report or (repo_dir / "patch_report.md")
    base_kpf = game_dir / "base.kpf"

    for required in (base_kpf, baseline_path, polish_path):
        if not required.exists():
            print(f"ERROR: required path not found: {required}", file=sys.stderr)
            return 2

    try:
        current_en_bytes = read_kpf_text(base_kpf, "localization/loc_english.txt")
    except (zipfile.BadZipFile, KeyError, OSError) as exc:
        print(
            f"ERROR: failed to read 'localization/loc_english.txt' from {base_kpf}: {exc}",
            file=sys.stderr,
        )
        return 2
    current_en_text = current_en_bytes.decode("utf-8-sig")
    baseline_text = baseline_path.read_text(encoding="utf-8-sig")
    polish_raw_bytes = polish_path.read_bytes()
    polish_has_bom = polish_raw_bytes.startswith(b"\xef\xbb\xbf")
    polish_newline = "\r\n" if b"\r\n" in polish_raw_bytes else "\n"
    polish_text = polish_raw_bytes.decode("utf-8-sig")

    baseline_loc = parse_loc_text(baseline_text)
    current_en_loc = parse_loc_text(current_en_text)
    polish_loc = parse_loc_text(polish_text)

    added = [k for k in current_en_loc.entries if k not in polish_loc.entries]
    removed = [k for k in polish_loc.entries if k not in current_en_loc.entries]
    changed_en = [
        k
        for k in current_en_loc.entries
        if k in baseline_loc.entries
        and baseline_loc.entries[k].value != current_en_loc.entries[k].value
    ]

    base_kpf_sha = sha256_file(base_kpf)
    baseline_sha = read_baseline_sha(checksum_path)
    books_sanity = check_books_sanity(game_dir, repo_dir)
    movies_sanity = check_movies_sanity(game_dir, repo_dir)

    report_md = render_report(
        base_kpf_sha=base_kpf_sha,
        baseline_sha=baseline_sha,
        added=added,
        changed_en=changed_en,
        removed=removed,
        baseline_loc=baseline_loc,
        current_en=current_en_loc,
        polish_loc=polish_loc,
        books_sanity=books_sanity,
        movies_sanity=movies_sanity,
    )
    atomic_write_text(report_path, report_md, encoding="utf-8")

    print(
        f"Report written to {report_path} | "
        f"ADDED={len(added)} CHANGED_EN={len(changed_en)} REMOVED={len(removed)}"
    )
    for violation in movies_sanity.get("encoding_violations", []):
        print(f"WARN [SRT encoding/EOL]: {violation}", file=sys.stderr)

    if args.apply:
        if added:
            updated = apply_added_keys(polish_loc, current_en_loc, added)
            atomic_write_bytes(
                polish_path,
                _encode_preserving_format(
                    updated, has_bom=polish_has_bom, newline=polish_newline
                ),
            )
            polish_loc = parse_loc_text(updated)
            print(f"Applied {len(added)} ADDED key(s) to {polish_path}")
        else:
            print("No ADDED keys to apply.")

    if args.prune:
        if removed:
            updated = prune_removed_keys(polish_loc, set(removed))
            atomic_write_bytes(
                polish_path,
                _encode_preserving_format(
                    updated, has_bom=polish_has_bom, newline=polish_newline
                ),
            )
            print(f"Pruned {len(removed)} REMOVED key(s) from {polish_path}")
        else:
            print("No REMOVED keys to prune.")

    if args.update_baseline:
        atomic_write_bytes(baseline_path, current_en_bytes)
        atomic_write_text(
            checksum_path, f"{base_kpf_sha}  base.kpf\n", encoding="utf-8"
        )
        print(f"Updated baseline {baseline_path} and checksum {checksum_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
