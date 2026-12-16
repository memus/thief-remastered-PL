#!/usr/bin/env python3
"""Testy jednostkowe dla modułu scripts/batch_queue.py."""

from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from scripts import batch_queue


class BatchQueueTestCase(unittest.TestCase):
    """Zestaw testów cyklu życia paczki, walidacji i atomowości zapisu."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name)
        self.queue_path = self.root / "batch_queue.json"
        self.state_path = self.root / "review_state.json"
        self.export_path = self.root / "review_flagged.txt"

        self.hammer_paths = [
            f"local/snd/Hammer3/Polish/HM3AMB0{i}.WAV" for i in range(1, 8)
        ]
        self.guard_paths = [
            "local/snd/GUARD1/Polish/GD1AMB01.WAV",
            "local/snd/GUARD1/Polish/GD1AMB02.WAV",
        ]
        self.initial_state = {
            "flagged": self.guard_paths + self.hammer_paths,
            "reviewed": ["local/snd/Hammer3/Polish/HM3OK01.WAV"],
            "last_file": "local/snd/Hammer3/Polish/HM3AMB01.WAV",
            "updated_at": "2026-12-13T18:00:00+0100",
        }
        self.state_path.write_text(
            json.dumps(self.initial_state, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        self.export_path.write_text(
            "\n".join(sorted(self.initial_state["flagged"])) + "\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_init_batch_selects_up_to_limit_and_does_not_touch_review_state(self) -> None:
        state_before = self.state_path.read_bytes()
        export_before = self.export_path.read_bytes()

        batch = batch_queue.init_batch(
            voice="hammer3",
            limit=5,
            queue_path=self.queue_path,
            state_path=self.state_path,
        )

        self.assertEqual(batch["voice"], "hammer3")
        self.assertTrue(batch["batch_id"])
        self.assertEqual(batch["batch_id"], batch["updated_at"])
        self.assertEqual(len(batch["items"]), 5)
        self.assertEqual(
            batch["items"],
            [{"path": p, "status": "in_batch"} for p in self.hammer_paths[:5]],
        )
        self.assertTrue(self.queue_path.exists())
        self.assertEqual(self.state_path.read_bytes(), state_before)
        self.assertEqual(self.export_path.read_bytes(), export_before)

    def test_init_batch_validation(self) -> None:
        with self.assertRaises(ValueError):
            batch_queue.init_batch("", queue_path=self.queue_path, state_path=self.state_path)
        with self.assertRaises(ValueError):
            batch_queue.init_batch(
                "Hammer3", limit=0, queue_path=self.queue_path, state_path=self.state_path
            )

    def test_extract_voice_handles_backslashes_and_nested_snd_parent_dir(self) -> None:
        self.assertEqual(
            batch_queue.extract_voice(r"local\snd\Hammer3\Polish\HM3AMB01.WAV"),
            "Hammer3",
        )
        self.assertEqual(
            batch_queue.extract_voice("/tmp/snd/workspace/local/snd/Hammer3/Polish/HM3AMB01.WAV"),
            "Hammer3",
        )
        self.assertEqual(
            batch_queue.extract_voice("snd/Garrett/English/GAR01.WAV"),
            "Garrett",
        )

    def test_ready_to_listen_and_rework_do_not_modify_review_state(self) -> None:
        batch_queue.init_batch(
            voice="Hammer3",
            limit=5,
            queue_path=self.queue_path,
            state_path=self.state_path,
        )
        state_before = self.state_path.read_bytes()
        export_before = self.export_path.read_bytes()

        target = self.hammer_paths[0]
        updated = batch_queue.set_item_status(
            path=target,
            status="ready_to_listen",
            queue_path=self.queue_path,
            state_path=self.state_path,
            export_path=self.export_path,
        )
        self.assertEqual(updated["items"][0]["status"], "ready_to_listen")
        self.assertEqual(self.state_path.read_bytes(), state_before)
        self.assertEqual(self.export_path.read_bytes(), export_before)

        reworked = batch_queue.set_item_status(
            path=target,
            status="rework",
            note="za szybkie tempo",
            queue_path=self.queue_path,
            state_path=self.state_path,
            export_path=self.export_path,
        )
        self.assertEqual(reworked["items"][0]["status"], "rework")
        self.assertEqual(reworked["items"][0]["note"], "za szybkie tempo")
        self.assertEqual(self.state_path.read_bytes(), state_before)
        self.assertEqual(self.export_path.read_bytes(), export_before)

        cleared = batch_queue.set_item_status(
            path=target,
            status="ready_to_listen",
            note="",
            queue_path=self.queue_path,
            state_path=self.state_path,
            export_path=self.export_path,
        )
        self.assertNotIn("note", cleared["items"][0])

    def test_fixed_updates_queue_review_state_and_export(self) -> None:
        batch_queue.init_batch(
            voice="Hammer3",
            limit=5,
            queue_path=self.queue_path,
            state_path=self.state_path,
        )
        target = self.hammer_paths[1]

        updated = batch_queue.set_item_status(
            path=target,
            status="fixed",
            queue_path=self.queue_path,
            state_path=self.state_path,
            export_path=self.export_path,
        )

        self.assertEqual(updated["items"][1]["status"], "fixed")

        new_state = json.loads(self.state_path.read_text(encoding="utf-8"))
        self.assertNotIn(target, new_state["flagged"])
        self.assertIn(target, new_state["reviewed"])
        self.assertEqual(new_state["flagged"], sorted(new_state["flagged"]))
        self.assertEqual(new_state["reviewed"], sorted(new_state["reviewed"]))
        self.assertEqual(new_state["last_file"], self.initial_state["last_file"])
        self.assertIn("updated_at", new_state)

        export_lines = self.export_path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(export_lines, new_state["flagged"])

    def test_status_validation_and_missing_files(self) -> None:
        with self.assertRaises(FileNotFoundError):
            batch_queue.set_item_status(
                path=self.hammer_paths[0],
                status="fixed",
                queue_path=self.queue_path,
                state_path=self.state_path,
                export_path=self.export_path,
            )

        batch_queue.init_batch(
            voice="Hammer3",
            limit=2,
            queue_path=self.queue_path,
            state_path=self.state_path,
        )

        with self.assertRaises(ValueError):
            batch_queue.set_item_status(
                path=self.hammer_paths[0],
                status="unknown_status",
                queue_path=self.queue_path,
                state_path=self.state_path,
                export_path=self.export_path,
            )

        with self.assertRaises(ValueError):
            batch_queue.set_item_status(
                path="local/snd/Hammer3/Polish/NOT_IN_BATCH.WAV",
                status="ready_to_listen",
                queue_path=self.queue_path,
                state_path=self.state_path,
                export_path=self.export_path,
            )

    def test_atomic_writes_use_tmp_and_os_replace(self) -> None:
        batch_queue.init_batch(
            voice="Hammer3",
            limit=2,
            queue_path=self.queue_path,
            state_path=self.state_path,
        )
        target = self.hammer_paths[0]

        with patch("scripts.batch_queue.os.replace", wraps=os.replace) as mock_replace:
            batch_queue.set_item_status(
                path=target,
                status="fixed",
                queue_path=self.queue_path,
                state_path=self.state_path,
                export_path=self.export_path,
            )

        replaced_targets = [call.args[1] for call in mock_replace.call_args_list]
        self.assertEqual(
            replaced_targets,
            [self.queue_path, self.state_path, self.export_path],
        )
        tmp_files = list(self.root.glob("*.tmp"))
        self.assertEqual(tmp_files, [])

    def test_cli_workflow(self) -> None:
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = batch_queue.main(
                [
                    "status",
                    "--queue",
                    str(self.queue_path),
                ]
            )
        self.assertEqual(rc, 0)
        self.assertIn("Brak aktywnej paczki", buf.getvalue())

        with redirect_stdout(io.StringIO()):
            rc = batch_queue.main(
                [
                    "init",
                    "--voice",
                    "Hammer3",
                    "--limit",
                    "2",
                    "--queue",
                    str(self.queue_path),
                    "--state",
                    str(self.state_path),
                ]
            )
        self.assertEqual(rc, 0)

        with redirect_stdout(io.StringIO()):
            rc = batch_queue.main(
                [
                    "set-status",
                    "--path",
                    self.hammer_paths[0],
                    "--status",
                    "fixed",
                    "--queue",
                    str(self.queue_path),
                    "--state",
                    str(self.state_path),
                    "--export",
                    str(self.export_path),
                ]
            )
        self.assertEqual(rc, 0)

        json_buf = io.StringIO()
        with redirect_stdout(json_buf):
            rc = batch_queue.main(
                [
                    "status",
                    "--queue",
                    str(self.queue_path),
                    "--json",
                ]
            )
        self.assertEqual(rc, 0)
        parsed = json.loads(json_buf.getvalue())
        self.assertEqual(parsed["items"][0]["status"], "fixed")

    def test_load_review_state_rejects_non_dict_json_root(self) -> None:
        self.state_path.write_text('["not", "a", "dict"]', encoding="utf-8")
        with self.assertRaises(ValueError):
            batch_queue.load_review_state(self.state_path)

    def test_load_batch_queue_rejects_non_dict_json_root(self) -> None:
        self.queue_path.write_text('["not", "a", "dict"]', encoding="utf-8")
        with self.assertRaises(ValueError):
            batch_queue.load_batch_queue(self.queue_path)

    def test_init_batch_strips_whitespace_from_voice(self) -> None:
        batch = batch_queue.init_batch(
            voice="  Hammer3  ",
            limit=2,
            queue_path=self.queue_path,
            state_path=self.state_path,
        )
        self.assertEqual(batch["voice"], "Hammer3")
        self.assertEqual(len(batch["items"]), 2)
        persisted = batch_queue.load_batch_queue(self.queue_path)
        self.assertEqual(persisted["voice"], "Hammer3")


if __name__ == "__main__":
    unittest.main()
