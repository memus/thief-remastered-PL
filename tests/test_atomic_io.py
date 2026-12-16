#!/usr/bin/env python3
"""Testy współdzielonego modułu atomic_io (NamedTemporaryFile + os.replace + fcntl.flock)."""

from __future__ import annotations

import json
import os
import threading
import time
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

from scripts.dub_pipeline.atomic_io import (
    atomic_write_bytes,
    atomic_write_json,
    atomic_write_text,
    file_lock,
    locked_read_modify_write_json,
)


class AtomicIOTestCase(unittest.TestCase):
    def test_atomic_write_json_creates_file_in_target_dir_and_leaves_no_tmp(self) -> None:
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "nested" / "state.json"
            payload = {"voice": "Garrett", "count": 3}

            atomic_write_json(target, payload)

            self.assertTrue(target.is_file())
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), payload)
            leftovers = [p.name for p in target.parent.iterdir() if p.name.endswith(".tmp")]
            self.assertEqual(leftovers, [])

    def test_atomic_write_bytes_cleans_temp_file_on_replace_failure(self) -> None:
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "data.bin"
            with mock.patch("scripts.dub_pipeline.atomic_io.os.replace", side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    atomic_write_bytes(target, b"hello")

            self.assertFalse(target.exists())
            leftovers = [p.name for p in target.parent.iterdir() if ".tmp" in p.name]
            self.assertEqual(leftovers, [])

    def test_atomic_write_text_preserves_utf8(self) -> None:
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "flagged.txt"
            atomic_write_text(target, "zażółć\ngęślą\n")
            self.assertEqual(target.read_text(encoding="utf-8"), "zażółć\ngęślą\n")

    def test_file_lock_serializes_concurrent_writers(self) -> None:
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "counter.json"
            atomic_write_json(target, {"count": 0})
            errors: list[BaseException] = []

            def worker() -> None:
                try:
                    for _ in range(15):
                        def bump(data: dict) -> dict:
                            cur = int(data.get("count", 0))
                            time.sleep(0.001)
                            data["count"] = cur + 1
                            return data

                        locked_read_modify_write_json(target, bump)
                except BaseException as exc:  # pragma: no cover
                    errors.append(exc)

            threads = [threading.Thread(target=worker) for _ in range(4)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()

            self.assertEqual(errors, [])
            result = json.loads(target.read_text(encoding="utf-8"))
            self.assertEqual(result["count"], 60)

    def test_file_lock_uses_flock(self) -> None:
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "item.json"
            with mock.patch("scripts.dub_pipeline.atomic_io.fcntl.flock") as mock_flock:
                with file_lock(target):
                    pass
                self.assertEqual(mock_flock.call_count, 2)


if __name__ == "__main__":
    unittest.main()
