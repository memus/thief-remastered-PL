#!/usr/bin/env python3
"""Testy regresji dla scripts/dub_pipeline/state.py (reconcile, next_batch) i batch_queue.py."""

from __future__ import annotations

import json
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

import numpy as np

from scripts import apply_atempo, batch_queue
from scripts.dub_pipeline import lexicon as lex_mod
from scripts.dub_pipeline import state as state_mod
from scripts.dub_pipeline.config import PipelineConfig


def _write_wav(path: Path, duration_s: float = 0.5) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sr = 22050
    n = int(sr * duration_s)
    pcm = (np.sin(2.0 * np.pi * 220.0 * np.arange(n) / sr) * 8000.0).astype("<i2")
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


class ReconcileAndBatchTestCase(unittest.TestCase):
    """Testy kontraktu reconcile, next_batch oraz kompatybilności z batch_queue.py."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name).resolve()
        self.cfg = PipelineConfig.from_env(repo_dir=self.root)
        self.cfg.dub_work_dir.mkdir(parents=True, exist_ok=True)
        self.cfg.overrides_dir.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def _write_review_state(
        self,
        flagged: list[str],
        reviewed: list[str],
        last_file: str | None = None,
    ) -> None:
        self.cfg.review_state_path.write_text(
            json.dumps(
                {
                    "flagged": flagged,
                    "reviewed": reviewed,
                    "last_file": last_file,
                    "updated_at": "2026-12-14T16:00:00+0100",
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    def test_human_accepted_lock_and_reopen_on_reflag(self) -> None:
        p_rev = "local/snd/Hammer3/Polish/HM3OK.WAV"
        p_fix = "local/snd/Hammer3/Polish/HM3FIX.WAV"
        self._write_review_state(flagged=[], reviewed=[p_rev])
        self.cfg.batch_queue_path.write_text(
            json.dumps(
                {
                    "batch_id": "b1",
                    "voice": "Hammer3",
                    "updated_at": "2026-12-14T16:00:00+0100",
                    "items": [{"path": p_fix, "status": "fixed"}],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        rec1 = state_mod.reconcile(self.cfg, voice="Hammer3")
        self.assertEqual(sorted(rec1["newly_accepted"]), ["hammer3/hm3fix", "hammer3/hm3ok"])
        self.assertEqual(rec1["fixed_removed_from_queue"], 1)

        ps = state_mod.load_pipeline_state(self.cfg.pipeline_state_path)
        self.assertEqual(ps["lines"]["hammer3/hm3ok"]["status"], "human_accepted")
        self.assertEqual(ps["lines"]["hammer3/hm3fix"]["status"], "human_accepted")

        # next_batch nigdy nie zwraca linii human_accepted
        batch = state_mod.next_batch(self.cfg, voice="Hammer3", limit=5, run_reconcile=False)
        self.assertEqual(batch["items"], [])

        # Ponowne oflagowanie (z inną wielkością liter .wav) zdejmuje blokadę
        self._write_review_state(flagged=["local/snd/Hammer3/Polish/HM3OK.wav"], reviewed=[])
        rec2 = state_mod.reconcile(self.cfg, voice="Hammer3")
        self.assertEqual(rec2["reopened_for_rework"], ["hammer3/hm3ok"])

        ps2 = state_mod.load_pipeline_state(self.cfg.pipeline_state_path)
        self.assertEqual(ps2["lines"]["hammer3/hm3ok"]["status"], "pending")
        self.assertEqual(ps2["lines"]["hammer3/hm3ok"]["attempts_used_in_turn"], 0)

    def test_candidate_switch_finalizes_kex_updates_override_and_promotes_lexicon(self) -> None:
        wav_rel = "local/snd/Hammer3/Polish/HM3M1.WAV"
        cand1_rel = "dub_work/candidates/Hammer3/HM3M1/cand_01.wav"
        cand2_rel = "dub_work/candidates/Hammer3/HM3M1/cand_02.wav"
        _write_wav(self.root / cand1_rel, duration_s=0.4)
        _write_wav(self.root / cand2_rel, duration_s=0.6)

        self.cfg.overrides_dir.joinpath("Hammer3.json").write_text(
            json.dumps(
                {
                    "voice": "Hammer3",
                    "items": {"HM3M1": {"loc_pl": "Stój!", "text_tts": "Stary tekst"}},
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        lex_mod.save_lexicon(
            [
                lex_mod.LexiconEntry(
                    id="lex_win",
                    canonical="Cragscleft",
                    target="Kragskleft",
                    kind="respelling",
                    scope="global",
                    status="proposed",
                ),
                lex_mod.LexiconEntry(
                    id="lex_lose",
                    canonical="Cragscleft",
                    target="Krakskleft",
                    kind="respelling",
                    scope="global",
                    status="proposed",
                ),
            ],
            path=self.cfg.tts_lexicon_path,
        )
        state_mod.save_pipeline_state(
            {
                "schema_version": 1,
                "lines": {
                    "hammer3/hm3m1": {
                        "path": wav_rel,
                        "voice": "Hammer3",
                        "stem": "HM3M1",
                        "status": "qa_passed",
                        "attempt_budget": 3,
                        "attempts_used_in_turn": 2,
                        "active_candidate": "cand_02",
                        "deployed_candidate": "cand_01",
                        "candidates": [
                            {
                                "id": "cand_01",
                                "wav_path": cand1_rel,
                                "text_tts": "Stary tekst",
                                "lexicon_rule_ids": ["lex_lose"],
                            },
                            {
                                "id": "cand_02",
                                "wav_path": cand2_rel,
                                "text_tts": "[sternly] Kragskleft!",
                                "lexicon_rule_ids": ["lex_win"],
                            },
                        ],
                    }
                },
            },
            path=self.cfg.pipeline_state_path,
        )
        self._write_review_state(flagged=[], reviewed=[wav_rel])

        rec = state_mod.reconcile(self.cfg, voice="Hammer3")
        self.assertEqual(rec["kex_finalized_from_candidate_switch"], ["hammer3/hm3m1"])
        self.assertEqual(rec["lexicon_promoted"], ["lex_win"])
        self.assertEqual(rec["lexicon_rejected"], ["lex_lose"])
        self.assertFalse((self.cfg.candidates_dir / "Hammer3" / "HM3M1").exists())

        # KEX WAV w local/snd ma format pcm_s16le 22050 mono i czas cand_02 (~0.6s)
        dur, codec, sr, ch = apply_atempo.probe_wav(self.root / wav_rel)
        self.assertTrue(apply_atempo.is_valid_kex_format(codec, sr, ch))
        self.assertAlmostEqual(dur, 0.6, delta=0.05)

        ov = json.loads((self.cfg.overrides_dir / "Hammer3.json").read_text(encoding="utf-8"))
        self.assertEqual(ov["items"]["HM3M1"]["text_tts"], "[sternly] Kragskleft!")

        lex_after = {e.id: e.status for e in lex_mod.load_lexicon(self.cfg.tts_lexicon_path)}
        self.assertEqual(lex_after["lex_win"], "approved")
        self.assertEqual(lex_after["lex_lose"], "rejected")

    def test_next_batch_priority_and_filter_modes(self) -> None:
        p_rew = "local/snd/Hammer3/Polish/HM3REW.WAV"
        p_flg = "local/snd/Hammer3/Polish/HM3FLG.WAV"
        p_unr = "local/snd/Hammer3/Polish/HM3UNR.WAV"
        _write_wav(self.root / p_rew)
        _write_wav(self.root / p_flg)
        _write_wav(self.root / p_unr)

        self._write_review_state(flagged=[p_flg], reviewed=[])
        self.cfg.batch_queue_path.write_text(
            json.dumps(
                {
                    "batch_id": "b0",
                    "voice": "Hammer3",
                    "updated_at": "2026-12-14T16:00:00+0100",
                    "items": [{"path": p_rew, "status": "rework", "note": "Za cicho"}],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        res_prio = state_mod.next_batch(self.cfg, voice="Hammer3", limit=5, mode="priority")
        self.assertEqual(
            [(i["stem"], i["source_bucket"]) for i in res_prio["items"]],
            [("HM3REW", "rework"), ("HM3FLG", "flagged"), ("HM3UNR", "unreviewed")],
        )
        self.assertEqual(res_prio["items"][0]["human_note"], "Za cicho")

        # Przywracamy rework w batch_queue dla testu trybów filtrowania
        self.cfg.batch_queue_path.write_text(
            json.dumps(
                {
                    "batch_id": "b1",
                    "voice": "Hammer3",
                    "updated_at": "2026-12-14T16:00:00+0100",
                    "items": [{"path": p_rew, "status": "rework", "note": "Za cicho"}],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )
        res_flagged = state_mod.next_batch(self.cfg, voice="Hammer3", limit=5, mode="flagged_only")
        self.assertEqual(
            [i["stem"] for i in res_flagged["items"]],
            ["HM3REW", "HM3FLG"],
        )

        res_unrev = state_mod.next_batch(self.cfg, voice="Hammer3", limit=5, mode="unreviewed_only")
        self.assertEqual([i["stem"] for i in res_unrev["items"]], ["HM3UNR"])

    def test_batch_queue_set_item_status_preserves_ai_fields_and_4_field_review_state(self) -> None:
        p = "local/snd/Hammer3/Polish/HM3A1.WAV"
        self._write_review_state(flagged=[p], reviewed=[])
        self.cfg.batch_queue_path.write_text(
            json.dumps(
                {
                    "batch_id": "b1",
                    "voice": "Hammer3",
                    "updated_at": "2026-12-14T16:00:00+0100",
                    "items": [
                        {
                            "path": p,
                            "status": "ready_to_listen",
                            "ai_status": "qa_passed",
                            "ai_note": "OK po 1 próbie",
                        }
                    ],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        updated_q = batch_queue.set_item_status(
            path=p,
            status="fixed",
            queue_path=self.cfg.batch_queue_path,
            state_path=self.cfg.review_state_path,
            export_path=self.cfg.review_export_path,
        )
        item = updated_q["items"][0]
        self.assertEqual(item["status"], "fixed")
        self.assertEqual(item["ai_status"], "qa_passed")
        self.assertEqual(item["ai_note"], "OK po 1 próbie")

        rs_raw = json.loads(self.cfg.review_state_path.read_text(encoding="utf-8"))
        self.assertEqual(set(rs_raw.keys()), {"flagged", "reviewed", "last_file", "updated_at"})
        self.assertEqual(rs_raw["reviewed"], [p])
        self.assertEqual(rs_raw["flagged"], [])

    def test_update_override_text_tts_sets_filename_for_new_entry(self) -> None:
        from scripts import review_wavs

        state_mod._update_override_text_tts(
            self.cfg.overrides_dir,
            "Hammer3",
            "HM3NEW",
            "Nowy tekst TTS",
        )
        ov_path = self.cfg.overrides_dir / "Hammer3.json"
        ov_data = json.loads(ov_path.read_text(encoding="utf-8"))
        entry = ov_data["items"]["HM3NEW"]
        self.assertEqual(entry["filename"], "HM3NEW.WAV")
        self.assertEqual(entry["text_tts"], "Nowy tekst TTS")

        loaded = review_wavs.load_override_texts(self.cfg.overrides_dir)
        self.assertEqual(loaded.get("snd/hammer3/polish/hm3new.wav"), "Nowy tekst TTS")

        # Istniejące pole filename nie powinno zostać nadpisane
        ov_data["items"]["HM3EXISTING"] = {"filename": "CUSTOM.WAV", "text_tts": "Stary"}
        ov_path.write_text(json.dumps(ov_data, ensure_ascii=False, indent=2), encoding="utf-8")
        state_mod._update_override_text_tts(
            self.cfg.overrides_dir,
            "Hammer3",
            "HM3EXISTING",
            "Zaktualizowany",
        )
        ov_after = json.loads(ov_path.read_text(encoding="utf-8"))
        self.assertEqual(ov_after["items"]["HM3EXISTING"]["filename"], "CUSTOM.WAV")
        self.assertEqual(ov_after["items"]["HM3EXISTING"]["text_tts"], "Zaktualizowany")

    def test_rework_clears_reviewed_adds_flagged_and_survives_next_batch(self) -> None:
        p = "local/snd/Hammer3/Polish/HM3REW2.WAV"
        _write_wav(self.root / p)
        self._write_review_state(flagged=[], reviewed=[p])
        self.cfg.batch_queue_path.write_text(
            json.dumps(
                {
                    "batch_id": "b1",
                    "voice": "Hammer3",
                    "updated_at": "2026-12-15T18:00:00+0100",
                    "items": [{"path": p, "status": "ready_to_listen"}],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        batch_queue.set_item_status(
            path=p,
            status="rework",
            note="Popraw akcent",
            queue_path=self.cfg.batch_queue_path,
            state_path=self.cfg.review_state_path,
            export_path=self.cfg.review_export_path,
        )
        rs = batch_queue.load_review_state(self.cfg.review_state_path)
        self.assertEqual(rs["reviewed"], [])
        self.assertEqual(rs["flagged"], [p])

        res1 = state_mod.next_batch(self.cfg, voice="Hammer3", limit=5)
        self.assertEqual([i["stem"] for i in res1["items"]], ["HM3REW2"])

        # Drugie wywołanie next_batch (gdy w batch_queue jest już status in_batch)
        # nie może przedwcześnie zamknąć linii jako human_accepted.
        res2 = state_mod.next_batch(self.cfg, voice="Hammer3", limit=5)
        self.assertEqual([i["stem"] for i in res2["items"]], ["HM3REW2"])
        ps = state_mod.load_pipeline_state(self.cfg.pipeline_state_path)
        self.assertNotEqual(ps["lines"]["hammer3/hm3rew2"]["status"], "human_accepted")

    def test_next_batch_preserves_ready_to_listen_and_in_batch_items(self) -> None:
        p_ready = "local/snd/Hammer3/Polish/HM3RDY.WAV"
        p_inb = "local/snd/Hammer3/Polish/HM3INB.WAV"
        p_unr = "local/snd/Hammer3/Polish/HM3NEW2.WAV"
        _write_wav(self.root / p_ready)
        _write_wav(self.root / p_inb)
        _write_wav(self.root / p_unr)

        # Nawet jeśli p_ready było kiedyś w reviewed, aktywny status ready_to_listen chroni przed lockiem
        self._write_review_state(flagged=[], reviewed=[p_ready])
        self.cfg.batch_queue_path.write_text(
            json.dumps(
                {
                    "batch_id": "b1",
                    "voice": "Hammer3",
                    "updated_at": "2026-12-15T18:00:00+0100",
                    "items": [
                        {
                            "path": p_ready,
                            "status": "ready_to_listen",
                            "ai_status": "qa_passed",
                        },
                        {
                            "path": p_inb,
                            "status": "in_batch",
                            "note": "Dokończ",
                        },
                    ],
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        res = state_mod.next_batch(self.cfg, voice="Hammer3", limit=5)
        self.assertEqual([i["stem"] for i in res["items"]], ["HM3INB", "HM3NEW2"])

        q_after = batch_queue.load_batch_queue(self.cfg.batch_queue_path)
        self.assertEqual(
            [(it["path"], it["status"]) for it in q_after["items"]],
            [(p_ready, "ready_to_listen"), (p_inb, "in_batch"), (p_unr, "in_batch")],
        )
        self.assertEqual(q_after["items"][0]["ai_status"], "qa_passed")

    def test_is_human_accepted_unlocks_immediately_when_reflagged_in_review_state(self) -> None:
        p = "local/snd/Hammer3/Polish/HM3LOCK1.WAV"
        key = "hammer3/hm3lock1"
        cached_line = {"status": "human_accepted"}
        self._write_review_state(flagged=[p], reviewed=[])

        self.assertFalse(state_mod.is_human_accepted(self.cfg, key, line=cached_line))

    def test_is_human_accepted_unlocks_immediately_when_marked_rework_in_batch_queue(self) -> None:
        p = "local/snd/Hammer3/Polish/HM3LOCK2.WAV"
        key = "hammer3/hm3lock2"
        cached_line = {"status": "human_accepted"}
        self._write_review_state(flagged=[], reviewed=[p])
        self.cfg.batch_queue_path.write_text(
            json.dumps(
                {
                    "batch_id": "b1",
                    "voice": "Hammer3",
                    "updated_at": "2026-12-15T18:00:00+0100",
                    "items": [{"path": p, "status": "rework", "note": "Popraw"}],
                }
            ),
            encoding="utf-8",
        )

        self.assertFalse(state_mod.is_human_accepted(self.cfg, key, line=cached_line))

    def test_reconcile_dry_run_does_not_mutate_in_memory_records_for_new_accepted_line(self) -> None:
        p = "local/snd/Hammer3/Polish/HM3NEWACC.WAV"
        self._write_review_state(flagged=[], reviewed=[p])
        ps = {"schema_version": 1, "updated_at": "2026-12-15T00:00:00+0000", "lines": {}}
        state_mod.save_pipeline_state(ps, self.cfg.pipeline_state_path)
        ps_snapshot = json.loads(json.dumps(ps))

        with mock.patch("scripts.dub_pipeline.state.load_pipeline_state", return_value=ps):
            summary = state_mod.reconcile(self.cfg, voice="Hammer3", dry_run=True)

        self.assertEqual(summary["newly_accepted"], ["hammer3/hm3newacc"])
        self.assertEqual(ps, ps_snapshot)

    def test_next_batch_preserves_overflow_rework_items(self) -> None:
        p1 = "local/snd/Hammer3/Polish/HM3R1.WAV"
        p2 = "local/snd/Hammer3/Polish/HM3R2.WAV"
        p3 = "local/snd/Hammer3/Polish/HM3R3.WAV"
        for p in (p1, p2, p3):
            _write_wav(self.root / p)

        self.cfg.batch_queue_path.write_text(
            json.dumps(
                {
                    "batch_id": "b1",
                    "voice": "Hammer3",
                    "updated_at": "2026-12-15T18:00:00+0100",
                    "items": [
                        {"path": p1, "status": "rework", "note": "n1"},
                        {"path": p2, "status": "rework", "note": "n2"},
                        {"path": p3, "status": "rework", "note": "n3"},
                    ],
                }
            ),
            encoding="utf-8",
        )

        res = state_mod.next_batch(self.cfg, voice="Hammer3", limit=1, run_reconcile=False)
        self.assertEqual([i["stem"] for i in res["items"]], ["HM3R1"])

        q_after = batch_queue.load_batch_queue(self.cfg.batch_queue_path)
        self.assertEqual(
            [(it["path"], it["status"]) for it in q_after["items"]],
            [(p1, "in_batch"), (p2, "rework"), (p3, "rework")],
        )

    def test_next_batch_preserves_active_items_from_other_voices(self) -> None:
        p_garrett = "local/snd/Garrett/Polish/GAR1.WAV"
        p_hammer = "local/snd/Hammer3/Polish/HM3A.WAV"
        _write_wav(self.root / p_garrett)
        _write_wav(self.root / p_hammer)

        self.cfg.batch_queue_path.write_text(
            json.dumps(
                {
                    "batch_id": "b1",
                    "voice": "Garrett",
                    "updated_at": "2026-12-15T18:00:00+0100",
                    "items": [
                        {"path": p_garrett, "status": "ready_to_listen", "ai_status": "qa_passed"},
                    ],
                }
            ),
            encoding="utf-8",
        )

        res = state_mod.next_batch(self.cfg, voice="Hammer3", limit=2, run_reconcile=False)
        self.assertEqual([i["stem"] for i in res["items"]], ["HM3A"])

        q_after = batch_queue.load_batch_queue(self.cfg.batch_queue_path)
        self.assertEqual(
            [(it["path"], it["status"]) for it in q_after["items"]],
            [(p_garrett, "ready_to_listen"), (p_hammer, "in_batch")],
        )

    def test_next_batch_handles_probe_wav_failure_per_item(self) -> None:
        p1 = "local/snd/Hammer3/Polish/HM3P1.WAV"
        p2 = "local/snd/Hammer3/Polish/HM3P2.WAV"
        _write_wav(self.root / p1)
        _write_wav(self.root / p2)
        en1 = self.root / "dub_work/src/Hammer3/HM3P1.WAV"
        en2 = self.root / "dub_work/src/Hammer3/HM3P2.WAV"
        _write_wav(en1, duration_s=1.0)
        _write_wav(en2, duration_s=1.5)

        def fake_probe(path: Path) -> tuple[float, str, int, int]:
            if path.stem == "HM3P1":
                raise RuntimeError("corrupt wav")
            return (1.5, "pcm_s16le", 22050, 1)

        with mock.patch("scripts.apply_atempo.probe_wav", side_effect=fake_probe):
            res = state_mod.next_batch(self.cfg, voice="Hammer3", limit=2, run_reconcile=False)

        by_stem = {item["stem"]: item for item in res["items"]}
        self.assertIsNone(by_stem["HM3P1"]["en_duration_s"])
        self.assertEqual(by_stem["HM3P2"]["en_duration_s"], 1.5)


if __name__ == "__main__":
    unittest.main()
