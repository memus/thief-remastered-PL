#!/usr/bin/env python3
"""Testy jednostkowe dla scripts/dub_pipeline/config.py, lexicon.py i audit_whisper.py."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import audit_whisper
from scripts.dub_pipeline import config as cfg_mod
from scripts.dub_pipeline import lexicon as lex_mod


class PipelineConfigTestCase(unittest.TestCase):
    """Testy rozstrzygania ścieżek i zmiennych środowiskowych (§2.2)."""

    def setUp(self) -> None:
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp_dir.name).resolve()

    def tearDown(self) -> None:
        self.tmp_dir.cleanup()

    def test_defaults_resolve_relative_to_repo_dir(self) -> None:
        clean_env = {k: v for k, v in os.environ.items() if not k.startswith("THIEF_") and k != "ELEVENLABS_API_KEY"}
        with patch.dict(os.environ, clean_env, clear=True):
            cfg = cfg_mod.PipelineConfig.from_env(repo_dir=self.root)

        self.assertEqual(cfg.repo_dir, self.root)
        self.assertEqual(cfg.dub_work_dir, self.root / "dub_work")
        self.assertEqual(cfg.local_snd_dir, self.root / "local" / "snd")
        self.assertEqual(cfg.overrides_dir, self.root / "dub_work" / "overrides")
        self.assertEqual(cfg.stt_dir, self.root / "dub_work" / "stt")
        self.assertEqual(cfg.candidates_dir, self.root / "dub_work" / "candidates")
        self.assertEqual(cfg.tts_lexicon_path, self.root / "dub_work" / "tts_lexicon.json")
        self.assertEqual(cfg.pipeline_state_path, self.root / "dub_work" / "pipeline_state.json")
        self.assertEqual(cfg.qa_baselines_path, self.root / "dub_work" / "qa_baselines.json")
        self.assertEqual(cfg.glossary_path, self.root / "GLOSSARY.md")
        self.assertEqual(cfg.glossary_proposals_path, self.root / "dub_work" / "glossary_proposals.md")
        self.assertFalse(cfg.tts_mock)
        self.assertIsNone(cfg.elevenlabs_api_key)

    def test_env_vars_and_dotenv_override_defaults(self) -> None:
        (self.root / ".env").write_text(
            'ELEVENLABS_API_KEY="test-key-from-dotenv"\n'
            "THIEF_TTS_MOCK=1\n"
            "THIEF_TTS_LEXICON=custom/lex.json\n",
            encoding="utf-8",
        )
        custom_work = self.root / "alt_work"
        env_updates = {
            "THIEF_DUB_WORK_DIR": str(custom_work),
            "THIEF_GAME_DIR": str(self.root / "game"),
        }
        clean_env = {k: v for k, v in os.environ.items() if not k.startswith("THIEF_") and k != "ELEVENLABS_API_KEY"}
        clean_env.update(env_updates)
        with patch.dict(os.environ, clean_env, clear=True):
            cfg = cfg_mod.PipelineConfig.from_env(
                repo_dir=self.root,
                overrides={"local_snd_dir": self.root / "cli_snd"},
            )

        self.assertEqual(cfg.dub_work_dir, custom_work)
        self.assertEqual(cfg.overrides_dir, custom_work / "overrides")
        self.assertEqual(cfg.tts_lexicon_path, self.root / "custom" / "lex.json")
        self.assertEqual(cfg.local_snd_dir, self.root / "cli_snd")
        self.assertEqual(cfg.game_dir, self.root / "game")
        self.assertEqual(cfg.elevenlabs_api_key, "test-key-from-dotenv")
        self.assertTrue(cfg.tts_mock)


class LexiconAndNormalizationTestCase(unittest.TestCase):
    """Testy leksykonu TTS, normalizacji Whispera oraz zgodności z audit_whisper."""

    def setUp(self) -> None:
        self.repo_lexicon_path = Path(__file__).resolve().parent.parent / "dub_work" / "tts_lexicon.json"
        self.entries = lex_mod.load_lexicon(self.repo_lexicon_path)

    def test_migrated_lexicon_preserves_audit_whisper_normalization(self) -> None:
        cases = [
            ("[sternly] Stój, Garecie!", "stój garrettcie"),
            ("Garetcie, co ty robisz?", "garrettcie co ty robisz"),
            ("Widziałem Gareta i Garreta.", "widziałem garretta i garretta"),
            ("Kati mówił o Katim i Katim.", "cutty mówił o cuttym i cuttym"),
            ("Cutty'ego tu nie ma.", "cuttyego tu nie ma"),
            ("Holera, to holerny Baforda!", "cholera to cholerny bafforda"),
            ("Zamek Kragskleft i Dejport.", "zamek cragscleft i dayport"),
            ("Księga Quintus (Mamrocze).", "księga kwintus"),
        ]
        for raw, expected in cases:
            with self.subTest(raw=raw):
                self.assertEqual(
                    lex_mod.normalize_text(raw, strip_tts_tags=True, entries=self.entries),
                    expected,
                )
                self.assertEqual(
                    audit_whisper.normalize_text(raw, strip_tts_tags=True, entries=self.entries),
                    expected,
                )

    def test_respelling_vs_stt_equivalent_and_scope(self) -> None:
        text = "[sternly] Garrettcie, tu jest krew, Dejport i Cutty!"

        out_h2, ids_h2 = lex_mod.apply_respelling(text, self.entries, voice="Hammer2")
        self.assertEqual(out_h2, "[sternly] Garecie, tu jest kref, Dejport i Kati!")
        self.assertIn("lex_garrettcie_garecie", ids_h2)
        self.assertIn("lex_krew_kref_hammer2", ids_h2)
        self.assertIn("lex_cutty_kati", ids_h2)
        self.assertNotIn("lex_dayport_dejport", ids_h2)

        out_h3, ids_h3 = lex_mod.apply_respelling(text, self.entries, voice="Hammer3")
        self.assertEqual(out_h3, "[sternly] Garecie, tu jest krew, Dejport i Kati!")
        self.assertNotIn("lex_krew_kref_hammer2", ids_h3)

        # Wpis Hammer2 normalize_text działa dla Hammer2, nie dla Hammer3
        self.assertEqual(
            lex_mod.normalize_text("Widzę kref", entries=self.entries, voice="Hammer2"),
            "widzę krew",
        )
        self.assertEqual(
            lex_mod.normalize_text("Widzę kref", entries=self.entries, voice="Hammer3"),
            "widzę kref",
        )

    def test_proposed_and_rejected_entries_never_modify_text_tts(self) -> None:
        custom_entries = [
            lex_mod.LexiconEntry(
                id="lex_prop",
                canonical="Ramirez",
                target="Ramires",
                kind="respelling",
                scope="global",
                status="proposed",
            ),
            lex_mod.LexiconEntry(
                id="lex_rej",
                canonical="Bafford",
                target="Baford",
                kind="respelling",
                scope="global",
                status="rejected",
            ),
            lex_mod.LexiconEntry(
                id="lex_ok",
                canonical="Garrett",
                target="Garet",
                kind="respelling",
                scope="global",
                status="approved",
            ),
        ]
        out, ids = lex_mod.apply_respelling(
            "[whispering] Garrett, Ramirez i Bafford.",
            custom_entries,
            voice="Hammer3",
        )
        self.assertEqual(out, "[whispering] Garet, Ramirez i Bafford.")
        self.assertEqual(ids, ["lex_ok"])

        self.assertEqual(
            lex_mod.normalize_text("Ramires i Baford", entries=custom_entries),
            "ramires i baford",
        )

    def test_audio_tags_are_not_modified_by_respelling(self) -> None:
        entries = [
            lex_mod.LexiconEntry(
                id="lex_tag_guard",
                canonical="whispering",
                target="szept",
                kind="respelling",
                scope="global",
                status="approved",
            )
        ]
        out, ids = lex_mod.apply_respelling("[whispering] Cicho, whispering.", entries)
        self.assertEqual(out, "[whispering] Cicho, szept.")
        self.assertEqual(ids, ["lex_tag_guard"])

    def test_atomic_save_and_load_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tts_lexicon.json"
            lex_mod.save_lexicon(self.entries[:3], path=path)
            loaded = lex_mod.load_lexicon(path)
            self.assertEqual([e.id for e in loaded], [e.id for e in self.entries[:3]])
            self.assertFalse(path.with_suffix(".json.tmp").exists())

    def test_metrics_and_issue_classification(self) -> None:
        m_ok = lex_mod.compute_metrics("stój garrettcie", "stój garrettcie")
        self.assertEqual(m_ok["wer"], 0.0)
        self.assertEqual(lex_mod.classify_issue(m_ok, "stój garrettcie", "stój garrettcie"), ("ok", []))

        m_empty = lex_mod.compute_metrics("stój", "")
        self.assertEqual(lex_mod.classify_issue(m_empty, "stój", ""), ("high", ["empty_stt"]))

        m_taffer = lex_mod.compute_metrics("stój łotrze", "stój taffer")
        sev, flags = lex_mod.classify_issue(m_taffer, "stój łotrze", "stój taffer")
        self.assertEqual(sev, "high")
        self.assertIn("outdated_taffer_audio", flags)

        # Niski CER (0.025), ale ucięte/podmienione pierwsze słowo -> minor + boundary_word_mismatch
        ref_b = "co ty tu robisz chwila ach szpieg podnieść alarm"
        hyp_b = "to ty tu robisz chwila ach szpieg podnieść alarm"
        m_boundary = lex_mod.compute_metrics(ref_b, hyp_b)
        sev_b, flags_b = lex_mod.classify_issue(m_boundary, ref_b, hyp_b)
        self.assertEqual(sev_b, "minor")
        self.assertIn("boundary_word_mismatch", flags_b)

        # Obniżony próg minor_mismatch (cer >= 0.05 i wer >= 0.12)
        ref_m = "to jest bardzo długie zdanie testowe bez błędu na brzegu"
        hyp_m = "to jest bardzo dugie zdan testowe bez błędu na brzegu"
        m_minor = lex_mod.compute_metrics(ref_m, hyp_m)
        sev_m, flags_m = lex_mod.classify_issue(m_minor, ref_m, hyp_m)
        self.assertEqual(sev_m, "minor")
        self.assertIn("minor_mismatch", flags_m)

        # Wysokie WER z dużym seq_ratio (>= 0.72) i niskim CER (< 0.05) nie może dawać "ok"
        ref_hi_wer = "strażnik w a i o u z stoi"
        hyp_hi_wer = "strażnik w e y i o z stoi"
        m_hi_wer = {
            "wer": 0.625,
            "cer": 0.04,
            "seq_ratio": 0.88,
            "ref_words": 8,
            "hyp_words": 8,
        }
        sev_hw, flags_hw = lex_mod.classify_issue(m_hi_wer, ref_hi_wer, hyp_hi_wer)
        self.assertNotEqual(sev_hw, "ok")
        self.assertTrue(flags_hw)

    def test_non_word_boundaries_and_single_pass_alternation(self) -> None:
        entries = [
            lex_mod.LexiconEntry(
                id="lex_cpp",
                canonical="C++",
                target="ce plus plus",
                kind="respelling",
                scope="global",
                status="approved",
            ),
            lex_mod.LexiconEntry(
                id="lex_tis",
                canonical="'tis",
                target="to jest",
                kind="respelling",
                scope="global",
                status="approved",
            ),
            lex_mod.LexiconEntry(
                id="lex_a_to_b",
                canonical="alfa",
                target="beta",
                kind="respelling",
                scope="global",
                status="approved",
            ),
            lex_mod.LexiconEntry(
                id="lex_b_to_c",
                canonical="beta",
                target="gamma",
                kind="respelling",
                scope="global",
                status="approved",
            ),
        ]
        out, ids = lex_mod.apply_respelling("'tis C++ i alfa!", entries)
        self.assertEqual(out, "to jest CE PLUS PLUS i beta!")
        self.assertEqual(set(ids), {"lex_tis", "lex_cpp", "lex_a_to_b"})

        # normalize_text single-pass alternation (no cascading replacement)
        norm_entries = [
            lex_mod.LexiconEntry(
                id="lex_stt_1",
                canonical="beta",
                target="gamma",
                kind="stt_equivalent",
                scope="global",
                status="approved",
            ),
            lex_mod.LexiconEntry(
                id="lex_stt_2",
                canonical="alfa",
                target="beta",
                kind="stt_equivalent",
                scope="global",
                status="approved",
            ),
        ]
        self.assertEqual(lex_mod.normalize_text("Mam gamma w tekście", entries=norm_entries), "mam beta w tekście")

    def test_lexicon_caching_and_invalidation(self) -> None:
        from unittest import mock

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "tts_lexicon.json"
            e1 = lex_mod.LexiconEntry(
                id="lex_1",
                canonical="Garrett",
                target="Garet",
                kind="respelling",
                scope="global",
                status="approved",
            )
            lex_mod.save_lexicon([e1], path=path)

            with mock.patch("scripts.dub_pipeline.lexicon.json.loads", wraps=lex_mod.json.loads) as spy_loads:
                self.assertEqual(lex_mod.normalize_text("Garet", lexicon_path=path), "garrett")
                self.assertEqual(lex_mod.normalize_text("Garet", lexicon_path=path), "garrett")
                self.assertEqual(spy_loads.call_count, 1)

            # Updating lexicon invalidates cache immediately
            e2 = lex_mod.LexiconEntry(
                id="lex_2",
                canonical="Bafford",
                target="Baford",
                kind="respelling",
                scope="global",
                status="approved",
            )
            lex_mod.save_lexicon([e1, e2], path=path)
            self.assertEqual(lex_mod.normalize_text("Baford", lexicon_path=path), "bafford")


if __name__ == "__main__":
    unittest.main()
