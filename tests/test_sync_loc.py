#!/usr/bin/env python3
"""Tests for scripts/sync_loc.py: atomic writes, BOM/CRLF preservation, corrupt KPF, and SRT invariants."""

from __future__ import annotations

import contextlib
import io
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

import sync_loc  # noqa: E402


class SyncLocTestCase(unittest.TestCase):
    """Test 3-way localization sync, atomic writes, corrupt KPF handling, and SRT checks."""

    def _setup_workspace(
        self,
        root: Path,
        *,
        polish_bytes: bytes = b'[subtitles]\r\nKEY1 = "Stary"\r\n',
        en_bytes: bytes = b'\xef\xbb\xbf[subtitles]\r\nKEY1 = "Old"\r\nKEY2 = "New"\r\n',
        baseline_bytes: bytes = b'\xef\xbb\xbf[subtitles]\r\nKEY1 = "Old"\r\n',
        corrupt_kpf: bool = False,
        omit_en_in_kpf: bool = False,
    ) -> tuple[Path, Path]:
        repo_dir = root / "repo"
        game_dir = root / "game"
        (repo_dir / "reference").mkdir(parents=True)
        (repo_dir / "local" / "localization").mkdir(parents=True)
        (repo_dir / "movies").mkdir(parents=True)
        (game_dir / "movies").mkdir(parents=True)

        (repo_dir / "reference" / "loc_english.txt").write_bytes(baseline_bytes)
        (repo_dir / "local" / "localization" / "loc_polish.txt").write_bytes(polish_bytes)

        base_kpf = game_dir / "base.kpf"
        if corrupt_kpf:
            base_kpf.write_bytes(b"NOT_A_ZIP_ARCHIVE")
        else:
            with zipfile.ZipFile(base_kpf, "w") as zf:
                if not omit_en_in_kpf:
                    zf.writestr("localization/loc_english.txt", en_bytes)

        return repo_dir, game_dir

    def test_apply_and_prune_preserve_bom_and_crlf_and_write_atomically(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            polish_bytes = b'\xef\xbb\xbf[subtitles]\r\nKEY1 = "Stary"\r\nDEAD = "Martwy"\r\n'
            repo_dir, game_dir = self._setup_workspace(root, polish_bytes=polish_bytes)

            with (
                patch.object(sync_loc, "atomic_write_bytes", wraps=sync_loc.atomic_write_bytes) as awb_spy,
                patch.object(sync_loc, "atomic_write_text", wraps=sync_loc.atomic_write_text) as awt_spy,
            ):
                rc = sync_loc.main(
                    [
                        "--game-dir",
                        str(game_dir),
                        "--repo-dir",
                        str(repo_dir),
                        "--apply",
                        "--prune",
                        "--update-baseline",
                    ]
                )

            self.assertEqual(rc, 0)
            self.assertGreaterEqual(awb_spy.call_count, 3)  # apply, prune, baseline
            self.assertGreaterEqual(awt_spy.call_count, 2)  # report, checksum

            updated_bytes = (repo_dir / "local" / "localization" / "loc_polish.txt").read_bytes()
            self.assertTrue(updated_bytes.startswith(b"\xef\xbb\xbf"))
            self.assertIn(b"\r\n", updated_bytes)
            self.assertNotIn(b"\n", updated_bytes.replace(b"\r\n", b""))
            self.assertIn(b'KEY2 = "New"', updated_bytes)
            self.assertNotIn(b"DEAD", updated_bytes)

    def test_corrupt_base_kpf_returns_nonzero_with_diagnostic(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo_dir, game_dir = self._setup_workspace(root, corrupt_kpf=True)

            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = sync_loc.main(
                    [
                        "--game-dir",
                        str(game_dir),
                        "--repo-dir",
                        str(repo_dir),
                    ]
                )
            self.assertEqual(rc, 2)
            self.assertIn("base.kpf", err.getvalue())

    def test_missing_loc_english_in_kpf_returns_nonzero_with_diagnostic(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo_dir, game_dir = self._setup_workspace(root, omit_en_in_kpf=True)

            err = io.StringIO()
            with contextlib.redirect_stderr(err):
                rc = sync_loc.main(
                    [
                        "--game-dir",
                        str(game_dir),
                        "--repo-dir",
                        str(repo_dir),
                    ]
                )
            self.assertEqual(rc, 2)
            self.assertIn("loc_english.txt", err.getvalue())

    def test_check_movies_sanity_reports_bom_and_crlf_violations(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            repo_dir, game_dir = self._setup_workspace(root)

            # Valid SRT (UTF-8 BOM + CRLF)
            valid_srt = b"\xef\xbb\xbf1\r\n00:00:01,000 --> 00:00:02,000\r\nOk\r\n"
            (repo_dir / "movies" / "intro_pl.srt").write_bytes(valid_srt)
            (game_dir / "movies" / "intro_pl.srt").write_bytes(valid_srt)

            # Invalid SRTs: missing BOM and LF line endings in movies/ and movies/thief-ttm/
            (repo_dir / "movies" / "no_bom_pl.srt").write_bytes(b"1\r\n00:00:01,000 --> 00:00:02,000\r\nTest\r\n")
            (repo_dir / "movies" / "thief-ttm").mkdir(parents=True)
            (repo_dir / "movies" / "thief-ttm" / "ttm_lf_pl.srt").write_bytes(
                b"\xef\xbb\xbf1\n00:00:01,000 --> 00:00:02,000\nTest\n"
            )

            sanity = sync_loc.check_movies_sanity(game_dir, repo_dir)
            violations = sanity.get("encoding_violations", [])
            joined = "\n".join(violations)
            self.assertIn("no_bom_pl.srt", joined)
            self.assertIn("thief-ttm/ttm_lf_pl.srt", joined)
            self.assertNotIn("intro_pl.srt", joined)

            report = sync_loc.render_report(
                base_kpf_sha="abc",
                baseline_sha="abc",
                added=[],
                changed_en=[],
                removed=[],
                baseline_loc=sync_loc.parse_loc_text(""),
                current_en=sync_loc.parse_loc_text(""),
                polish_loc=sync_loc.parse_loc_text(""),
                books_sanity={
                    "found_styles": [],
                    "new_styles": [],
                    "missing_repo_overrides": [],
                    "missing_game_overrides": [],
                },
                movies_sanity=sanity,
            )
            self.assertIn("no_bom_pl.srt", report)
            self.assertIn("thief-ttm/ttm_lf_pl.srt", report)


if __name__ == "__main__":
    unittest.main()
