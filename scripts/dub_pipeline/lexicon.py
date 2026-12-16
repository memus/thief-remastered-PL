#!/usr/bin/env python3
"""Leksykon TTS (`tts_lexicon.json`), normalizacja tekstu i metryki Whispera.

Wspólny moduł używany przez pipeline QA (`scripts/dub_pipeline/`),
`scripts/audit_whisper.py` oraz `scripts/dub_voices.py`.
"""

from __future__ import annotations

import argparse
import datetime as dt
import difflib
import functools
import json
import os
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable

from scripts.dub_pipeline.config import PipelineConfig

SCHEMA_VERSION = 1

VALID_KINDS = frozenset({"respelling", "stt_equivalent"})
VALID_STATUSES = frozenset({"proposed", "approved", "rejected"})
VALID_MATCH_MODES = frozenset({"exact", "prefix"})

V3_TAG_RE = re.compile(r"\[[^\]]+\]")
STAGE_DIR_RE = re.compile(r"\([^)]*\)")
PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)
WHITESPACE_RE = re.compile(r"\s+")
FORBIDDEN_AUDIO_RE = re.compile(r"\b(?:taff?er\w*|łacher\w*|lacher\w*)\b", re.IGNORECASE)


def _now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _slugify(text: str) -> str:
    normalized = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-z0-9]+", "_", normalized.lower()).strip("_")
    return slug or "entry"


def make_entry_id(canonical: str, target: str, scope: str | list[str]) -> str:
    """Generuje deterministyczne ID wpisu leksykonu."""
    base = f"lex_{_slugify(canonical)}_{_slugify(target)}"
    if isinstance(scope, list) and scope:
        scope_suffix = "_".join(_slugify(v) for v in scope)
        return f"{base}_{scope_suffix}"
    return base


@dataclass
class LexiconEntry:
    """Pojedynczy wpis w `dub_work/tts_lexicon.json`."""

    id: str
    canonical: str
    target: str
    kind: str  # "respelling" | "stt_equivalent"
    scope: str | list[str]  # "global" | list of voice names
    status: str  # "proposed" | "approved" | "rejected"
    source: dict[str, Any] = field(default_factory=dict)
    candidate_ref: str | None = None
    note: str = ""
    match_mode: str = "exact"  # "exact" | "prefix"

    def __post_init__(self) -> None:
        if self.kind not in VALID_KINDS:
            raise ValueError(f"Unsupported lexicon kind: {self.kind!r}")
        if self.status not in VALID_STATUSES:
            raise ValueError(f"Unsupported lexicon status: {self.status!r}")
        if self.match_mode not in VALID_MATCH_MODES:
            raise ValueError(f"Unsupported match_mode: {self.match_mode!r}")

    def matches_voice(self, voice: str | None) -> bool:
        """Sprawdza, czy wpis obejmuje podany głos (lub jest globalny)."""
        if self.scope == "global":
            return True
        if voice is None:
            return False
        voice_lower = voice.strip().lower()
        return any(str(v).strip().lower() == voice_lower for v in self.scope)

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "id": self.id,
            "canonical": self.canonical,
            "target": self.target,
            "kind": self.kind,
            "scope": self.scope,
            "status": self.status,
            "source": self.source,
            "candidate_ref": self.candidate_ref,
            "note": self.note,
        }
        if self.match_mode != "exact":
            data["match_mode"] = self.match_mode
        return data

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> "LexiconEntry":
        scope_raw = raw.get("scope", "global")
        if isinstance(scope_raw, list):
            scope: str | list[str] = [str(v) for v in scope_raw]
        else:
            scope = str(scope_raw)
        return cls(
            id=str(raw["id"]),
            canonical=str(raw["canonical"]),
            target=str(raw["target"]),
            kind=str(raw["kind"]),
            scope=scope,
            status=str(raw["status"]),
            source=dict(raw.get("source") or {}),
            candidate_ref=raw.get("candidate_ref"),
            note=str(raw.get("note") or ""),
            match_mode=str(raw.get("match_mode") or "exact"),
        )


_LEXICON_FILE_CACHE: dict[Path, tuple[tuple[int, int], tuple[LexiconEntry, ...]]] = {}


def load_lexicon(path: Path | None = None) -> list[LexiconEntry]:
    """Wczytuje wpisy z `tts_lexicon.json` (z cache'owaniem po mtime/rozmiarze). Zwraca pustą listę jeśli plik nie istnieje."""
    target_path = (path if path is not None else PipelineConfig.from_env().tts_lexicon_path).resolve()
    if not target_path.is_file():
        _LEXICON_FILE_CACHE.pop(target_path, None)
        return []
    st = target_path.stat()
    sig = (st.st_mtime_ns, st.st_size)
    cached = _LEXICON_FILE_CACHE.get(target_path)
    if cached is not None and cached[0] == sig:
        return list(cached[1])
    raw = json.loads(target_path.read_text(encoding="utf-8"))
    entries_raw = raw.get("entries", [])
    entries = tuple(LexiconEntry.from_dict(item) for item in entries_raw if isinstance(item, dict))
    _LEXICON_FILE_CACHE[target_path] = (sig, entries)
    return list(entries)


def save_lexicon(entries: Iterable[LexiconEntry], path: Path | None = None) -> Path:
    """Atomowo zapisuje `tts_lexicon.json` (.tmp + os.replace)."""
    target_path = path if path is not None else PipelineConfig.from_env().tts_lexicon_path
    target_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schema_version": SCHEMA_VERSION,
        "updated_at": _now_iso(),
        "entries": [entry.to_dict() for entry in entries],
    }
    tmp_path = target_path.with_suffix(target_path.suffix + ".tmp")
    tmp_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(tmp_path, target_path)
    _LEXICON_FILE_CACHE.pop(target_path.resolve(), None)
    return target_path


def _preserve_case(matched: str, replacement: str) -> str:
    if not matched or not replacement:
        return replacement
    if matched.isupper() and len(matched) > 1:
        return replacement.upper()
    if matched[0].isupper():
        return replacement[0].upper() + replacement[1:]
    if matched.islower():
        return replacement.lower()
    return replacement


@functools.lru_cache(maxsize=256)
def _compile_respelling_matcher(
    rule_specs: tuple[tuple[str, str, str], ...],
) -> tuple[re.Pattern[str] | None, dict[str, tuple[str, str]]]:
    by_canonical_lower: dict[str, tuple[str, str]] = {}
    alternatives: list[str] = []
    for entry_id, canonical, target in rule_specs:
        if not canonical:
            continue
        canon_lower = canonical.lower()
        if canon_lower not in by_canonical_lower:
            by_canonical_lower[canon_lower] = (entry_id, target)
            alternatives.append(re.escape(canonical))
    if not alternatives:
        return None, {}
    pattern = re.compile(
        rf"(?<!\w)(?:{'|'.join(alternatives)})(?!\w)",
        re.IGNORECASE | re.UNICODE,
    )
    return pattern, by_canonical_lower


def apply_respelling(
    text_tts: str,
    entries: Iterable[LexiconEntry],
    voice: str | None = None,
) -> tuple[str, list[str]]:
    """Aplikuje zatwierdzone reguły `respelling` na `text_tts`, pomijając tagi `[...]`.

    Zwraca `(zmodyfikowany_tekst, lista_id_użytych_reguł)`.
    Wpisy `proposed`, `rejected` oraz `stt_equivalent` nigdy nie zmieniają `text_tts`.
    """
    applicable = [
        e
        for e in entries
        if e.status == "approved" and e.kind == "respelling" and e.matches_voice(voice)
    ]
    if not applicable or not text_tts:
        return text_tts, []

    # Najdłuższe frazy jako pierwsze, aby uniknąć częściowych nadpisań.
    applicable.sort(key=lambda e: len(e.canonical), reverse=True)
    rule_specs = tuple((e.id, e.canonical, e.target) for e in applicable)
    pattern, by_canonical_lower = _compile_respelling_matcher(rule_specs)
    if pattern is None:
        return text_tts, []

    segments = re.split(r"(\[[^\]]+\])", text_tts)
    applied_ids: list[str] = []

    def _replace(match: re.Match[str]) -> str:
        matched = match.group(0)
        entry_id, target = by_canonical_lower[matched.lower()]
        if entry_id not in applied_ids:
            applied_ids.append(entry_id)
        return _preserve_case(matched, target)

    for idx, seg in enumerate(segments):
        if not seg or (seg.startswith("[") and seg.endswith("]")):
            continue
        segments[idx] = pattern.sub(_replace, seg)

    return "".join(segments), applied_ids


@functools.lru_cache(maxsize=256)
def _compile_stt_normalizer(
    rule_specs: tuple[tuple[str, str, str], ...],
) -> tuple[re.Pattern[str] | None, dict[str, str], tuple[tuple[str, str], ...]]:
    exact_map: dict[str, str] = {}
    prefix_list: list[tuple[str, str]] = []
    alternatives: list[str] = []
    seen_targets: set[tuple[str, str]] = set()
    for target_lower, canonical_lower, match_mode in rule_specs:
        key = (target_lower, match_mode)
        if key in seen_targets:
            continue
        seen_targets.add(key)
        if match_mode == "prefix":
            alternatives.append(rf"{re.escape(target_lower)}\w*")
            prefix_list.append((target_lower, canonical_lower))
        else:
            alternatives.append(re.escape(target_lower))
            exact_map.setdefault(target_lower, canonical_lower)
    if not alternatives:
        return None, {}, ()
    pattern = re.compile(rf"(?<!\w)(?:{'|'.join(alternatives)})(?!\w)", re.UNICODE)
    return pattern, exact_map, tuple(prefix_list)


def normalize_text(
    text: str,
    strip_tts_tags: bool = True,
    *,
    entries: Iterable[LexiconEntry] | None = None,
    lexicon_path: Path | None = None,
    voice: str | None = None,
    include_entry_ids: set[str] | None = None,
) -> str:
    """Normalizuje polski tekst do porównań Whispera, używając wpisów z leksykonu."""
    cleaned = text
    if strip_tts_tags:
        cleaned = V3_TAG_RE.sub(" ", cleaned)
        cleaned = STAGE_DIR_RE.sub(" ", cleaned)
    cleaned = cleaned.lower().replace("-", " ").replace("—", " ").replace("–", " ")
    cleaned = PUNCT_RE.sub(" ", cleaned)
    cleaned = WHITESPACE_RE.sub(" ", cleaned).strip()

    loaded_entries = list(entries) if entries is not None else load_lexicon(lexicon_path)
    raw_rules: list[tuple[str, str, str]] = []
    for entry in loaded_entries:
        is_allowed = entry.status == "approved" or (
            include_entry_ids is not None and entry.id in include_entry_ids
        )
        if not is_allowed or not entry.matches_voice(voice):
            continue
        target_lower = entry.target.lower().strip()
        canonical_lower = entry.canonical.lower().strip()
        if not target_lower or not canonical_lower or target_lower == canonical_lower:
            continue
        raw_rules.append((target_lower, canonical_lower, entry.match_mode))

    if raw_rules:
        raw_rules.sort(key=lambda item: len(item[0]), reverse=True)
        pattern, exact_map, prefix_rules = _compile_stt_normalizer(tuple(raw_rules))
        if pattern is not None:
            def _replace(match: re.Match[str]) -> str:
                matched = match.group(0)
                if matched in exact_map:
                    return exact_map[matched]
                for src, dst in prefix_rules:
                    if matched.startswith(src):
                        return matched.replace(src, dst, 1)
                return matched

            cleaned = pattern.sub(_replace, cleaned)

    return WHITESPACE_RE.sub(" ", cleaned).strip()


def levenshtein_distance(seq_a: list[str] | str, seq_b: list[str] | str) -> int:
    """Oblicza odległość edycyjną Levenshteina między dwiema sekwencjami."""
    len_a, len_b = len(seq_a), len(seq_b)
    if len_a == 0:
        return len_b
    if len_b == 0:
        return len_a
    prev = list(range(len_b + 1))
    for i, item_a in enumerate(seq_a, start=1):
        curr = [i]
        for j, item_b in enumerate(seq_b, start=1):
            cost = 0 if item_a == item_b else 1
            curr.append(min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


def compute_metrics(ref_norm: str, hyp_norm: str) -> dict[str, Any]:
    """Oblicza WER, CER, seq_ratio oraz liczbę słów referencji i hipotezy."""
    ref_words = ref_norm.split() if ref_norm else []
    hyp_words = hyp_norm.split() if hyp_norm else []
    ref_chars = ref_norm.replace(" ", "")
    hyp_chars = hyp_norm.replace(" ", "")

    word_edits = levenshtein_distance(ref_words, hyp_words)
    char_edits = levenshtein_distance(ref_chars, hyp_chars)

    wer = word_edits / max(1, len(ref_words))
    cer = char_edits / max(1, len(ref_chars))
    seq_ratio = (
        difflib.SequenceMatcher(None, ref_norm, hyp_norm).ratio()
        if (ref_norm or hyp_norm)
        else 1.0
    )

    return {
        "wer": round(wer, 4),
        "cer": round(cer, 4),
        "seq_ratio": round(seq_ratio, 4),
        "ref_words": len(ref_words),
        "hyp_words": len(hyp_words),
    }


def classify_issue(metrics: dict[str, Any], ref_norm: str, hyp_norm: str) -> tuple[str, list[str]]:
    """Klasyfikuje rozbieżność ('ok', 'minor', 'high') i zwraca listę flag."""
    flags: list[str] = []
    wer = metrics["wer"]
    cer = metrics["cer"]
    seq_ratio = metrics["seq_ratio"]
    ref_w = metrics["ref_words"]
    hyp_w = metrics["hyp_words"]

    if ref_w > 0 and hyp_w == 0:
        flags.append("empty_stt")
        return "high", flags

    if ref_w == 0 and hyp_w > 0:
        flags.append("unexpected_speech")
        return "high", flags

    if FORBIDDEN_AUDIO_RE.search(hyp_norm) and not FORBIDDEN_AUDIO_RE.search(ref_norm):
        flags.append("outdated_taffer_audio")

    if ref_w >= 3 and hyp_w < ref_w * 0.6:
        flags.append("possible_truncation")

    if hyp_w > max(ref_w * 1.6 + 2, ref_w + 4) or (len(hyp_norm) > len(ref_norm) * 1.8 + 15):
        flags.append("possible_hallucination")

    if cer >= 0.35 or (wer >= 0.55 and seq_ratio < 0.72):
        flags.append("high_mismatch")
    elif wer >= 0.30 and cer >= 0.18:
        flags.append("moderate_mismatch")
    elif (wer >= 0.12 and cer >= 0.05) or cer >= 0.08:
        flags.append("minor_mismatch")
    elif wer >= 0.30:
        flags.append("minor_mismatch")

    ref_tokens = ref_norm.split()
    hyp_tokens = hyp_norm.split()
    if (
        cer > 0.0
        and ref_tokens
        and hyp_tokens
        and (ref_tokens[0] != hyp_tokens[0] or ref_tokens[-1] != hyp_tokens[-1])
        and "high_mismatch" not in flags
        and "moderate_mismatch" not in flags
        and "minor_mismatch" not in flags
    ):
        flags.append("boundary_word_mismatch")

    if any(
        f in flags
        for f in (
            "empty_stt",
            "unexpected_speech",
            "outdated_taffer_audio",
            "possible_truncation",
            "possible_hallucination",
            "high_mismatch",
        )
    ):
        return "high", flags
    if flags:
        return "minor", flags
    return "ok", flags


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Narzędzie CLI leksykonu TTS i normalizacji.")
    parser.add_argument("--lexicon", type=Path, default=None, help="Ścieżka do tts_lexicon.json")
    sub = parser.add_subparsers(dest="command", required=True)

    p_norm = sub.add_parser("normalize", help="Znormalizuj tekst przy użyciu leksykonu")
    p_norm.add_argument("text", help="Tekst wejściowy")
    p_norm.add_argument("--voice", default=None, help="Opcjonalny głos dla reguł scoped")
    p_norm.add_argument("--keep-tags", action="store_true", help="Nie usuwaj tagów [...] i (...)")

    p_resp = sub.add_parser("apply-respelling", help="Zastosuj zatwierdzone reguły respelling na text_tts")
    p_resp.add_argument("text", help="Tekst TTS")
    p_resp.add_argument("--voice", default=None, help="Głos docelowy")

    args = parser.parse_args(argv)
    entries = load_lexicon(args.lexicon)

    if args.command == "normalize":
        print(
            normalize_text(
                args.text,
                strip_tts_tags=not args.keep_tags,
                entries=entries,
                voice=args.voice,
            )
        )
        return 0

    if args.command == "apply-respelling":
        out_text, rule_ids = apply_respelling(args.text, entries, voice=args.voice)
        print(json.dumps({"text_tts": out_text, "applied_rule_ids": rule_ids}, ensure_ascii=False))
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
