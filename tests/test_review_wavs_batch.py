#!/usr/bin/env python3
"""Testy jednostkowe dla trybu paczki i auto-reload w scripts/review_wavs.py."""

from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from scripts import batch_queue, review_wavs


class FakeWindow:
    """Minimalny mock okna curses.window do testów TUI bez terminala."""

    def __init__(self, height: int = 24, width: int = 100) -> None:
        self.height = height
        self.width = width
        self.lines: dict[int, list[tuple[int, str, int]]] = {}
        self.wch_queue: list[object] = []

    def getmaxyx(self) -> tuple[int, int]:
        return self.height, self.width

    def erase(self) -> None:
        self.lines.clear()

    def refresh(self) -> None:
        return None

    def addnstr(self, y: int, x: int, text: str, n: int, attr: int = 0) -> None:
        self.lines.setdefault(y, []).append((x, text[:n], attr))

    def attron(self, _attr: int) -> None:
        return None

    def attroff(self, _attr: int) -> None:
        return None

    def move(self, _y: int, _x: int) -> None:
        return None

    def clrtoeol(self) -> None:
        return None

    def timeout(self, _ms: int) -> None:
        return None

    def get_wch(self) -> object:
        if not self.wch_queue:
            raise AssertionError("Brak zasymulowanych znaków w FakeWindow.wch_queue")
        return self.wch_queue.pop(0)

    def row_text(self, y: int) -> str:
        return "".join(chunk for _x, chunk, _attr in self.lines.get(y, []))

    def all_text(self) -> str:
        return "\n".join(self.row_text(y) for y in sorted(self.lines))


class ReviewWavsBatchTestCase(unittest.TestCase):
    """Testy filtrowania paczki, akcji Spacja/X/N, auto-reloadu oraz rysowania."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name)
        self.state_path = self.root / "review_state.json"
        self.export_path = self.root / "review_flagged.txt"
        self.queue_path = self.root / "batch_queue.json"
        self.manifest_path = self.root / "manifest.json"
        self.overrides_dir = self.root / "overrides"
        self.overrides_dir.mkdir(parents=True, exist_ok=True)

        self.all_paths = [
            Path("local/snd/Hammer3/Polish/HM3AMB01.WAV"),
            Path("local/snd/Hammer3/Polish/HM3AMB02.WAV"),
            Path("local/snd/Hammer3/Polish/HM3AMB03.WAV"),
            Path("local/snd/GUARD1/Polish/GD1AMB01.WAV"),
        ]
        self.batch_paths = [
            "local/snd/Hammer3/Polish/HM3AMB01.WAV",
            "local/snd/Hammer3/Polish/HM3AMB02.WAV",
            "local/snd/Hammer3/Polish/HM3AMB03.WAV",
        ]

        state_payload = {
            "flagged": list(self.batch_paths),
            "reviewed": ["local/snd/GUARD1/Polish/GD1AMB01.WAV"],
            "last_file": self.all_paths[0].as_posix(),
            "updated_at": "2026-12-13T18:00:00+0100",
        }
        self.state_path.write_text(
            json.dumps(state_payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        self.export_path.write_text("\n".join(self.batch_paths) + "\n", encoding="utf-8")

        manifest_payload = {
            "items": {
                "hm1": {
                    "target_rel_path": "snd/Hammer3/Polish/HM3AMB01.WAV",
                    "text_pl": "Tekst pierwszy z manifestu",
                },
                "hm2": {
                    "target_rel_path": "snd/Hammer3/Polish/HM3AMB02.WAV",
                    "text_pl": "Tekst drugi z manifestu",
                },
            }
        }
        self.manifest_path.write_text(
            json.dumps(manifest_payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )

        self._write_batch_queue(
            [
                {"path": self.batch_paths[0], "status": "in_batch"},
                {"path": self.batch_paths[1], "status": "ready_to_listen"},
                {"path": self.batch_paths[2], "status": "rework", "note": "Za szybko"},
            ]
        )

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def _write_batch_queue(self, items: list[dict], bump_mtime_ns: int | None = None) -> None:
        payload = {
            "batch_id": "2026-12-13T19:00:00+0100",
            "voice": "Hammer3",
            "updated_at": "2026-12-13T19:00:00+0100",
            "items": items,
        }
        self.queue_path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        if bump_mtime_ns is not None:
            os.utime(self.queue_path, ns=(bump_mtime_ns, bump_mtime_ns))

    def _make_tui(self, batch_mode: bool = False) -> tuple[review_wavs.WavReviewTUI, FakeWindow]:
        stdscr = FakeWindow()
        texts_pl = review_wavs.load_pl_texts(self.manifest_path, self.overrides_dir)
        resolver = review_wavs.EnglishWavResolver(
            src_dir=self.root / "src",
            ref_dir=self.root / "ref",
            game_dir=None,
        )
        tui = review_wavs.WavReviewTUI(
            stdscr=stdscr,  # type: ignore[arg-type]
            files=self.all_paths,
            state_path=self.state_path,
            export_path=self.export_path,
            texts_pl=texts_pl,
            texts_en={},
            en_resolver=resolver,
            batch_queue_path=self.queue_path,
            batch_mode=batch_mode,
            manifest_path=self.manifest_path,
            overrides_dir=self.overrides_dir,
        )
        return tui, stdscr

    def test_parse_args_batch_flag(self) -> None:
        default_args = review_wavs.parse_args([])
        self.assertFalse(default_args.batch)
        self.assertEqual(default_args.batch_queue, batch_queue.DEFAULT_BATCH_QUEUE)

        batch_args = review_wavs.parse_args(["--batch", "--batch-queue", str(self.queue_path)])
        self.assertTrue(batch_args.batch)
        self.assertEqual(batch_args.batch_queue, self.queue_path)

    def test_batch_mode_filters_files_and_toggles_with_b_key(self) -> None:
        tui, _ = self._make_tui(batch_mode=True)
        self.assertTrue(tui.batch_mode)
        self.assertEqual(tui.files, self.batch_paths)
        self.assertEqual(tui.cursor, 1)  # pierwsza linia ready_to_listen

        tui._handle_key(ord("b"))
        self.assertFalse(tui.batch_mode)
        self.assertEqual(tui.files, [p.as_posix() for p in self.all_paths])
        self.assertEqual(tui.cursor, 1)

        tui._handle_key(ord("B"))
        self.assertTrue(tui.batch_mode)
        self.assertEqual(tui.files, self.batch_paths)
        self.assertEqual(tui.cursor, 1)

    def test_toggle_batch_mode_when_queue_missing(self) -> None:
        self.queue_path.unlink()
        tui, _ = self._make_tui(batch_mode=False)
        tui.toggle_batch_mode()
        self.assertFalse(tui.batch_mode)
        self.assertIn("Brak aktywnej paczki", tui.status_msg)

    def test_space_and_x_in_batch_mode_vs_normal_mode(self) -> None:
        tui, _ = self._make_tui(batch_mode=True)
        target_fixed = tui.files[1]
        tui._handle_key(ord(" "))

        queue_after = batch_queue.load_batch_queue(self.queue_path)
        assert queue_after is not None
        self.assertEqual(queue_after["items"][1]["status"], "fixed")
        self.assertIn(target_fixed, tui.reviewed)
        self.assertNotIn(target_fixed, tui.flagged)

        state_after = batch_queue.load_review_state(self.state_path)
        self.assertIn(target_fixed, state_after["reviewed"])
        self.assertNotIn(target_fixed, state_after["flagged"])
        export_lines = self.export_path.read_text(encoding="utf-8").splitlines()
        self.assertNotIn(target_fixed, export_lines)

        tui.cursor = 0
        target_rework = tui.files[0]
        tui._handle_key(ord("x"))
        queue_after = batch_queue.load_batch_queue(self.queue_path)
        assert queue_after is not None
        self.assertEqual(queue_after["items"][0]["status"], "rework")
        state_after_rework = batch_queue.load_review_state(self.state_path)
        self.assertIn(target_rework, state_after_rework["flagged"])

        # Poza trybem paczki Spacja zachowuje dotychczasowe _toggle_reviewed
        tui.toggle_batch_mode()
        self.assertFalse(tui.batch_mode)
        tui.cursor = 0
        tui._handle_key(ord(" "))
        self.assertIn(target_rework, tui.reviewed)
        queue_untouched = batch_queue.load_batch_queue(self.queue_path)
        assert queue_untouched is not None
        self.assertEqual(queue_untouched["items"][0]["status"], "rework")

    def test_note_prompt_saves_and_cancels(self) -> None:
        tui, stdscr = self._make_tui(batch_mode=True)
        tui.cursor = 0
        stdscr.wch_queue = ["Z", "a", " ", "c", "i", "c", "h", "o", "\n"]
        with patch("curses.curs_set"):
            tui._handle_key(ord("n"))

        queue_after = batch_queue.load_batch_queue(self.queue_path)
        assert queue_after is not None
        self.assertEqual(queue_after["items"][0]["status"], "in_batch")
        self.assertEqual(queue_after["items"][0]["note"], "Za cicho")

        # Anulowanie przez Esc nie zmienia notatki
        stdscr.wch_queue = ["X", "Y", "\x1b"]
        with patch("curses.curs_set"):
            tui._handle_key(ord("N"))
        queue_after_esc = batch_queue.load_batch_queue(self.queue_path)
        assert queue_after_esc is not None
        self.assertEqual(queue_after_esc["items"][0]["note"], "Za cicho")

    def test_auto_reload_preserves_playback_and_jumps_when_idle(self) -> None:
        tui, _ = self._make_tui(batch_mode=True)
        override_file = self.overrides_dir / "Hammer3.json"
        override_file.write_text(
            json.dumps(
                {
                    "voice": "Hammer3",
                    "items": {
                        "1": {
                            "filename": "HM3AMB01.WAV",
                            "text_tts": "Nowy tekst z overrides",
                        }
                    },
                },
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        # Gdy mpv gra: nie przerywa odtwarzania i zachowuje kursor
        mock_proc = MagicMock()
        mock_proc.poll.return_value = None
        tui.proc = mock_proc
        tui.playing_idx = 1
        tui.cursor = 1

        new_mtime = self.queue_path.stat().st_mtime_ns + 1_000_000_000
        self._write_batch_queue(
            [
                {"path": self.batch_paths[0], "status": "ready_to_listen"},
                {"path": self.batch_paths[1], "status": "ready_to_listen"},
                {"path": self.batch_paths[2], "status": "rework", "note": "Za szybko"},
            ],
            bump_mtime_ns=new_mtime,
        )

        reloaded = tui.check_batch_reload()
        self.assertTrue(reloaded)
        mock_proc.terminate.assert_not_called()
        self.assertEqual(tui.cursor, 1)
        self.assertEqual(tui.playing_idx, 1)
        self.assertEqual(
            tui.texts_pl["local/snd/hammer3/polish/hm3amb01.wav"],
            "Nowy tekst z overrides",
        )

        # Gdy nic nie gra: przeskakuje do nowej linii ready_to_listen
        tui.proc = None
        tui.playing_idx = None
        tui.cursor = 0
        newer_mtime = new_mtime + 1_000_000_000
        self._write_batch_queue(
            [
                {"path": self.batch_paths[0], "status": "fixed"},
                {"path": self.batch_paths[1], "status": "fixed"},
                {"path": self.batch_paths[2], "status": "ready_to_listen", "note": "Poprawione"},
            ],
            bump_mtime_ns=newer_mtime,
        )

        self.assertTrue(tui.check_batch_reload())
        self.assertEqual(tui.cursor, 2)
        self.assertIn("nowa linia gotowa", tui.status_msg)

    def test_draw_batch_icons_header_play_marker_and_note(self) -> None:
        tui, stdscr = self._make_tui(batch_mode=True)
        self._write_batch_queue(
            [
                {"path": self.batch_paths[0], "status": "in_batch"},
                {"path": self.batch_paths[1], "status": "ready_to_listen"},
                {"path": self.batch_paths[2], "status": "rework", "note": "Zbyt cicho"},
            ]
        )
        tui.batch_queue = batch_queue.load_batch_queue(self.queue_path)
        tui.cursor = 2
        mock_proc = MagicMock()
        mock_proc.poll.return_value = None
        tui.proc = mock_proc
        tui.playing_idx = 2

        with patch("curses.has_colors", return_value=False):
            tui._draw()

        header = stdscr.row_text(0)
        self.assertIn("Paczka [Hammer3]", header)
        self.assertIn("3/3", header)
        self.assertEqual(stdscr.row_text(4), "Notatka: Zbyt cicho")

        rendered = stdscr.all_text()
        self.assertIn("…", rendered)
        self.assertIn("●", rendered)
        self.assertIn("▶ !", rendered)

    def test_ai_badges_render_outside_mouse_zones_in_full_list_and_batch(self) -> None:
        pipeline_path = self.root / "pipeline_state.json"
        pipeline_path.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "lines": {
                        "hammer3/hm3amb01": {
                            "path": self.batch_paths[0],
                            "status": "qa_passed",
                            "active_candidate": "cand_01",
                            "candidates": [
                                {"id": "cand_01", "wav_path": "cand_01.wav", "text_tts": "Kandydat 1"}
                            ],
                        },
                        "hammer3/hm3amb02": {
                            "path": self.batch_paths[1],
                            "status": "manual_review",
                            "escalation_reason": "atempo > 1.30",
                            "active_candidate": "cand_01",
                            "candidates": [
                                {"id": "cand_01", "wav_path": "cand_01.wav", "text_tts": "Kandydat 2"}
                            ],
                        },
                    },
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        self._write_batch_queue(
            [
                {
                    "path": self.batch_paths[0],
                    "status": "ready_to_listen",
                    "ai_status": "qa_passed",
                    "ai_note": "OK po 2 próbach",
                },
                {
                    "path": self.batch_paths[1],
                    "status": "ready_to_listen",
                    "ai_status": "manual_review",
                    "ai_note": "atempo > 1.30",
                },
            ]
        )

        # Tryb pełnej listy: badge musi zaczynać się po kolumnach myszy mx <= 6 i mx <= 9
        tui_full, stdscr_full = self._make_tui(batch_mode=False)
        tui_full.pipeline_state_path = pipeline_path
        tui_full.pipeline_state = tui_full._safe_load_pipeline_state()
        with patch("curses.has_colors", return_value=False):
            tui_full._draw()

        row0 = stdscr_full.row_text(tui_full._list_top())
        row1 = stdscr_full.row_text(tui_full._list_top() + 1)
        self.assertIn("[AI✓]", row0)
        self.assertGreaterEqual(row0.index("[AI✓]"), 10)
        self.assertIn("[AI!]", row1)
        self.assertGreaterEqual(row1.index("[AI!]"), 10)

        # Tryb paczki
        tui_batch, stdscr_batch = self._make_tui(batch_mode=True)
        tui_batch.pipeline_state_path = pipeline_path
        tui_batch.pipeline_state = tui_batch._safe_load_pipeline_state()
        with patch("curses.has_colors", return_value=False):
            tui_batch._draw()

        self.assertIn("Kandydat: 1/1 [AI✓]", stdscr_batch.row_text(1))
        self.assertIn("QA: OK po 2 próbach", stdscr_batch.row_text(4))
        self.assertIn("[AI✓]", stdscr_batch.row_text(tui_batch._list_top()))

    def test_cycle_candidate_key_c_switches_active_and_noop_when_single(self) -> None:
        pipeline_path = self.root / "pipeline_state.json"
        cand1 = self.root / "candidates" / "Hammer3" / "HM3AMB01" / "cand_01.wav"
        cand2 = self.root / "candidates" / "Hammer3" / "HM3AMB01" / "cand_02.wav"
        cand1.parent.mkdir(parents=True, exist_ok=True)
        cand1.write_bytes(b"RIFF1")
        cand2.write_bytes(b"RIFF2")

        pipeline_path.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "lines": {
                        "hammer3/hm3amb01": {
                            "path": self.batch_paths[0],
                            "status": "qa_passed",
                            "active_candidate": "cand_01",
                            "deployed_candidate": "cand_01",
                            "candidates": [
                                {"id": "cand_01", "wav_path": str(cand1), "text_tts": "Pierwszy wariant"},
                                {"id": "cand_02", "wav_path": str(cand2), "text_tts": "Drugi wariant"},
                            ],
                        },
                        "hammer3/hm3amb02": {
                            "path": self.batch_paths[1],
                            "status": "qa_passed",
                            "active_candidate": "cand_01",
                            "candidates": [
                                {"id": "cand_01", "wav_path": str(cand1), "text_tts": "Jedyny wariant"}
                            ],
                        },
                    },
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        tui, stdscr = self._make_tui(batch_mode=True)
        tui.pipeline_state_path = pipeline_path
        tui.pipeline_state = tui._safe_load_pipeline_state()
        tui.cursor = 0

        with patch("scripts.review_wavs.subprocess.Popen") as popen_mock:
            keep = tui._handle_key(ord("c"))
            self.assertTrue(keep)
            popen_mock.assert_called_once()
            self.assertEqual(popen_mock.call_args[0][0][-1], str(cand2))

        saved_ps = json.loads(pipeline_path.read_text(encoding="utf-8"))
        self.assertEqual(saved_ps["lines"]["hammer3/hm3amb01"]["active_candidate"], "cand_02")

        with patch("curses.has_colors", return_value=False):
            tui._draw()
        self.assertIn("Kandydat: 2/2 [AI✓]", stdscr.row_text(1))
        self.assertIn("Drugi wariant", stdscr.row_text(2))

        # No-op na linii z jednym kandydatem
        tui.cursor = 1
        with patch("scripts.review_wavs.subprocess.Popen") as popen_mock:
            self.assertFalse(tui.cycle_candidate(1))
            popen_mock.assert_not_called()

    def test_pipeline_state_env_config_auto_reload_and_save_state_schema(self) -> None:
        pipeline_path = self.root / "env_pipeline_state.json"
        pipeline_path.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "lines": {
                        "hammer3/hm3amb01": {
                            "path": self.batch_paths[0],
                            "status": "qa_passed",
                            "active_candidate": "cand_01",
                            "candidates": [
                                {"id": "cand_01", "wav_path": "c1.wav", "text_tts": "Pierwszy"}
                            ],
                        }
                    },
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        with patch.dict(os.environ, {"THIEF_PIPELINE_STATE": str(pipeline_path)}):
            tui, _ = self._make_tui(batch_mode=False)

        self.assertEqual(tui.pipeline_state_path, pipeline_path)
        self.assertEqual(tui._ai_badge_for_path(self.batch_paths[0]), "[AI✓]")

        # Auto-reload wykrywa zmianę mtime pipeline_state.json bez zmiany batch_queue.json
        new_mtime = pipeline_path.stat().st_mtime_ns + 1_000_000_000
        pipeline_path.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "lines": {
                        "hammer3/hm3amb01": {
                            "path": self.batch_paths[0],
                            "status": "manual_review",
                            "escalation_reason": "whisper high",
                            "active_candidate": "cand_01",
                            "candidates": [
                                {"id": "cand_01", "wav_path": "c1.wav", "text_tts": "Pierwszy"}
                            ],
                        }
                    },
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        os.utime(pipeline_path, ns=(new_mtime, new_mtime))
        self.assertTrue(tui.check_batch_reload())
        self.assertEqual(tui._ai_badge_for_path(self.batch_paths[0]), "[AI!]")

        # save_state zapisuje wyłącznie 4 pola review_state.json
        review_wavs.save_state(
            self.state_path,
            self.export_path,
            tui.flagged,
            tui.reviewed,
            self.batch_paths[0],
        )
        saved_review = json.loads(self.state_path.read_text(encoding="utf-8"))
        self.assertEqual(set(saved_review.keys()), {"flagged", "reviewed", "last_file", "updated_at"})

    def test_load_state_fails_fast_on_malformed_json(self) -> None:
        self.state_path.write_text("{broken json", encoding="utf-8")
        with self.assertRaises(ValueError):
            review_wavs.load_state(self.state_path)

    def test_check_batch_reload_tracks_review_state_mtime_and_merges(self) -> None:
        tui, _ = self._make_tui(batch_mode=False)
        # Lokalnie odznaczamy batch_paths[1] z flagged
        idx_p1 = tui.files.index(self.batch_paths[1])
        tui._toggle_flag(idx_p1)
        self.assertEqual(tui.flagged, {self.batch_paths[0], self.batch_paths[2]})

        # Zewnętrzny proces przenosi batch_paths[0] z flagged do reviewed
        new_mtime = self.state_path.stat().st_mtime_ns + 1_000_000_000
        self.state_path.write_text(
            json.dumps(
                {
                    "flagged": [self.batch_paths[1], self.batch_paths[2]],
                    "reviewed": [self.batch_paths[0], self.all_paths[3].as_posix()],
                    "last_file": None,
                }
            ),
            encoding="utf-8",
        )
        os.utime(self.state_path, ns=(new_mtime, new_mtime))

        self.assertTrue(tui.check_batch_reload())
        self.assertEqual(tui.flagged, {self.batch_paths[2]})
        self.assertEqual(tui.reviewed, {self.batch_paths[0], self.all_paths[3].as_posix()})

    def test_run_merges_external_review_state_before_saving_on_exit(self) -> None:
        tui, win = self._make_tui(batch_mode=False)
        idx_p1 = tui.files.index(self.batch_paths[1])
        tui._toggle_flag(idx_p1)

        # Zewnętrzny proces aktualizuje review_state.json tuż przed wyjściem z TUI
        new_mtime = self.state_path.stat().st_mtime_ns + 1_000_000_000
        self.state_path.write_text(
            json.dumps(
                {
                    "flagged": [self.batch_paths[1], self.batch_paths[2]],
                    "reviewed": [self.batch_paths[0], self.all_paths[3].as_posix()],
                    "last_file": None,
                }
            ),
            encoding="utf-8",
        )
        os.utime(self.state_path, ns=(new_mtime, new_mtime))

        win.getch = lambda: ord("q")
        with patch("curses.curs_set"), patch("curses.mousemask"), patch("curses.has_colors", return_value=False):
            tui.run()

        saved = json.loads(self.state_path.read_text(encoding="utf-8"))
        self.assertEqual(saved["flagged"], [self.batch_paths[2]])
        self.assertEqual(saved["reviewed"], sorted([self.batch_paths[0], self.all_paths[3].as_posix()]))

    def test_main_checks_mpv_availability_at_startup(self) -> None:
        import io
        from contextlib import redirect_stderr

        err = io.StringIO()
        with (
            patch("shutil.which", return_value=None),
            patch("sys.argv", ["review_wavs.py", "--batch", "--batch-queue", str(self.queue_path)]),
            redirect_stderr(err),
        ):
            rc = review_wavs.main()
        self.assertEqual(rc, 1)
        self.assertIn("mpv", err.getvalue().lower())

    def test_start_play_raw_verifies_target_wav_exists_before_spawning_mpv(self) -> None:
        tui, _win = self._make_tui(batch_mode=False)
        missing_path = str(self.root / "nonexistent.wav")
        with patch("subprocess.Popen") as popen_mock:
            tui._start_play_raw(0, missing_path, "Odtwarzanie [PL]")
        popen_mock.assert_not_called()
        self.assertIsNone(tui.playing_idx)
        self.assertIn("Brak", tui.status_msg)

    def test_curses_errors_during_draw_prompt_and_setup_are_caught(self) -> None:
        import curses

        tui, win = self._make_tui(batch_mode=True)
        win.addnstr = MagicMock(side_effect=curses.error("addnstr failed"))
        win.refresh = MagicMock(side_effect=curses.error("refresh failed"))
        win.move = MagicMock(side_effect=curses.error("move failed"))
        win.clrtoeol = MagicMock(side_effect=curses.error("clrtoeol failed"))
        win.getch = MagicMock(side_effect=[curses.error("resize"), ord("q")])
        win.wch_queue = ["\x1b"]

        with (
            patch("curses.curs_set", side_effect=curses.error("curs_set failed")),
            patch("curses.mousemask", side_effect=curses.error("mousemask failed")),
            patch("curses.has_colors", return_value=False),
        ):
            tui._draw()
            tui._prompt_note()
            tui.run()

    def test_english_wav_resolver_extracts_from_kpf_atomically(self) -> None:
        import zipfile

        game_dir = self.root / "game"
        game_dir.mkdir()
        kpf_path = game_dir / "thief.kpf"
        with zipfile.ZipFile(kpf_path, "w") as zf:
            zf.writestr("snd/Hammer3/English/HM3AMB01.WAV", b"RIFF_EN_DATA")

        resolver = review_wavs.EnglishWavResolver(
            src_dir=self.root / "src",
            ref_dir=self.root / "ref",
            game_dir=game_dir,
        )
        with patch.object(
            review_wavs,
            "atomic_write_bytes",
            wraps=review_wavs.atomic_write_bytes if hasattr(review_wavs, "atomic_write_bytes") else None,
        ) as atomic_mock:
            resolved = resolver.resolve("local/snd/Hammer3/Polish/HM3AMB01.WAV")

        self.assertIsNotNone(resolved)
        self.assertEqual(Path(resolved).read_bytes(), b"RIFF_EN_DATA")
        self.assertTrue(atomic_mock.called)


if __name__ == "__main__":
    unittest.main()
