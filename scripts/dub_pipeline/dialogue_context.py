#!/usr/bin/env python3
"""Wykrywanie i odczyt pełnego kontekstu rozmowy / sekwencji dla kwestii dubbingowych.

Rozpoznaje wieloosobowe konwersacje i wieloczęściowe monologi/rytuały w Thief 1 / Thief Gold
na podstawie konwencji nazw stemów:
- Thief 1 `C<id><seq>`: np. `SG1C0601` + `SG3C0602`, `HM1C0601` + `HM3C0602`,
  `SV1C0602` + `SV2C0601`, `GARC0101` + `CUTC0102` (grupowane wg frakcji / pary).
- Thief Gold 5-cyfrowe `<prefix><3-cyfr-id><2-cyfr-seq>`: np. `TH106800` + `TH206801`,
  `SG107100` + `TH107101` + `TH207105`, `HMT12201`–`HMT12205` (z wyłączeniem
  samodzielnych komentarzy Garretta `GAR<5 cyfr>`).
- Znane sekwencje wieloczęściowe: `CONPOM1`–`CONPOM6`, `HM1M1305`–`HM1M1309`,
  `MURRIT1`–`MURRIT5`.

Może być używany zarówno programowo (przez `state.next_batch`), jak i z CLI:
    python3 -m scripts.dub_pipeline.dialogue_context --stem TH206801
"""

from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scripts.dub_pipeline.config import PipelineConfig

_T1_CONV_RE = re.compile(r"^(?P<prefix>[A-Z0-9]+?)C(?P<conv_id>\d{2})(?P<seq>\d{2})$")
_TG_CONV_RE = re.compile(r"^(?P<prefix>[A-Z][A-Z0-9]{1,3})(?P<conv_id>\d{3})(?P<seq>\d{2})$")
_CONPOM_RE = re.compile(r"^CONPOM(?P<seq>\d+)$")
_HM1M13_BRIEFING_RE = re.compile(r"^HM1M13(?P<seq>0[5-9])$")
_MURRIT_RE = re.compile(r"^MURRIT(?P<seq>\d+)$")
_LOC_LINE_RE = re.compile(r'^\$(?P<stem>[A-Za-z0-9_]+)\s*=\s*"(?P<text>.*)"\s*$')
_SYNC_SUFFIX_RE = re.compile(r"\s*\[[^\]]+\]\s*$")

# Prefiksy solo (komentarze misyjne Garretta), które współdzielą 3-cyfrowe ID misji
# z rozmowami NPC (np. GAR06100 vs TH106100), ale NIE są częścią tych rozmów.
_TG_SOLO_PREFIXES = frozenset({"GAR"})

# 3-cyfrowe ID z wariantami tego samego śpiewu/monologu (np. HMT121xx / HMA121xx / HMTA121xx),
# gdzie warianty należy grupować osobno wg prefiksu, aby uniknąć duplikatów.
_TG_PREFIX_SCOPED_IDS = frozenset({"121"})


def classify_conversation_key(stem: str) -> tuple[str, int] | None:
    """Zwraca `(conversation_id, seq)` jeśli stem należy do rozmowy/sekwencji, albo `None`."""
    stem_up = stem.strip().upper()
    if not stem_up:
        return None

    m = _CONPOM_RE.match(stem_up)
    if m:
        return ("SEQ_CONPOM", int(m.group("seq")))

    m = _HM1M13_BRIEFING_RE.match(stem_up)
    if m:
        return ("SEQ_HM1M13_BRIEFING", int(m.group("seq")))

    m = _MURRIT_RE.match(stem_up)
    if m:
        return ("SEQ_MURRIT", int(m.group("seq")))

    m = _T1_CONV_RE.match(stem_up)
    if m:
        prefix = m.group("prefix")
        conv_id = m.group("conv_id")
        seq = int(m.group("seq"))
        if prefix in {"GAR", "CUT"}:
            speaker_group = "GAR_CUT"
        else:
            speaker_group = prefix.rstrip("0123456789") or prefix
        return (f"{speaker_group}_C{conv_id}", seq)

    m = _TG_CONV_RE.match(stem_up)
    if m:
        prefix = m.group("prefix")
        conv_id = m.group("conv_id")
        seq = int(m.group("seq"))
        if prefix in _TG_SOLO_PREFIXES:
            return None
        if conv_id in _TG_PREFIX_SCOPED_IDS:
            return (f"TG_{conv_id}_{prefix}", seq)
        return (f"TG_{conv_id}", seq)

    return None


def _unescape_loc_text(raw: str) -> str:
    return raw.replace('\\"', '"').replace("\\\\", "\\")


def _load_loc_map(path: Path) -> dict[str, str]:
    if not path.is_file():
        return {}
    out: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        m = _LOC_LINE_RE.match(line.strip())
        if m:
            out[m.group("stem").upper()] = _unescape_loc_text(m.group("text"))
    return out


def _load_sync_reasons(sync_policy_path: Path) -> dict[str, str]:
    if not sync_policy_path.is_file():
        return {}
    try:
        data = json.loads(sync_policy_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    reasons: dict[str, str] = {}
    for entry in data.get("must_sync", []) if isinstance(data, dict) else []:
        if not isinstance(entry, dict):
            continue
        stem = str(entry.get("stem") or "").strip().upper()
        reason = str(entry.get("reason") or "").strip()
        if stem and reason:
            reasons[stem] = _SYNC_SUFFIX_RE.sub("", reason).strip()
    return reasons


@dataclass
class _TurnRecord:
    seq: int
    voice: str
    stem: str
    en: str = ""
    pl: str = ""


class DialogueContextIndex:
    """Indeks wieloliniowych rozmów i sekwencji zbudowany z overrides, STT, loc i sync_policy."""

    def __init__(
        self,
        conversations: dict[str, list[_TurnRecord]],
        descriptions: dict[str, str],
    ) -> None:
        self._conversations = conversations
        self._descriptions = descriptions

    @classmethod
    def from_config(cls, config: PipelineConfig) -> "DialogueContextIndex":
        return cls.build(
            overrides_dir=config.overrides_dir,
            stt_dir=config.stt_dir,
            sync_policy_path=config.sync_policy_path,
            loc_en_path=config.repo_dir / "reference" / "loc_english.txt",
            loc_pl_path=config.repo_dir / "local" / "localization" / "loc_polish.txt",
        )

    @classmethod
    def build(
        cls,
        *,
        overrides_dir: Path,
        stt_dir: Path,
        sync_policy_path: Path | None = None,
        loc_en_path: Path | None = None,
        loc_pl_path: Path | None = None,
    ) -> "DialogueContextIndex":
        turns_by_conv: dict[str, dict[str, _TurnRecord]] = {}
        descriptions: dict[str, str] = {}
        sync_reasons = _load_sync_reasons(sync_policy_path) if sync_policy_path else {}

        def _upsert(
            stem_raw: str,
            *,
            voice: str = "",
            en: str = "",
            pl: str = "",
        ) -> None:
            classified = classify_conversation_key(stem_raw)
            if classified is None:
                return
            conv_id, seq = classified
            stem_up = stem_raw.strip().upper()
            conv_map = turns_by_conv.setdefault(conv_id, {})
            existing = conv_map.get(stem_up)
            if existing is None:
                existing = _TurnRecord(seq=seq, voice=voice, stem=stem_up, en=en, pl=pl)
                conv_map[stem_up] = existing
            else:
                if voice and not existing.voice:
                    existing.voice = voice
                if en and not existing.en:
                    existing.en = en
                if pl and not existing.pl:
                    existing.pl = pl
            if conv_id not in descriptions and stem_up in sync_reasons:
                descriptions[conv_id] = sync_reasons[stem_up]

        # 1. Overrides (najwyższy priorytet: ma voice, text_tts, loc_pl, loc_en, stt_en)
        if overrides_dir.is_dir():
            for ov_file in sorted(overrides_dir.iterdir(), key=lambda p: p.name.lower()):
                if not ov_file.is_file() or ov_file.suffix.lower() != ".json":
                    continue
                try:
                    data = json.loads(ov_file.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                voice_name = str(data.get("voice") or ov_file.stem)
                items = data.get("items", {})
                if not isinstance(items, dict):
                    continue
                for stem_key, entry in items.items():
                    if not isinstance(entry, dict):
                        continue
                    en_text = str(entry.get("loc_en") or entry.get("stt_en") or "").strip()
                    pl_text = str(entry.get("text_tts") or entry.get("loc_pl") or "").strip()
                    _upsert(stem_key, voice=voice_name, en=en_text, pl=pl_text)

        # 2. STT cache (uzupełnia brakujący głos/EN dla głosów bez overrides)
        if stt_dir.is_dir():
            for stt_file in sorted(stt_dir.iterdir(), key=lambda p: p.name.lower()):
                if not stt_file.is_file() or stt_file.suffix.lower() != ".json":
                    continue
                try:
                    data = json.loads(stt_file.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    continue
                voice_name = str(data.get("voice") or stt_file.stem)
                items = data.get("items", data) if isinstance(data, dict) else {}
                if not isinstance(items, dict):
                    continue
                for stem_key, entry in items.items():
                    stem_name = Path(stem_key).stem
                    if isinstance(entry, dict):
                        en_text = str(entry.get("text") or "").strip()
                    elif isinstance(entry, str):
                        en_text = entry.strip()
                    else:
                        continue
                    _upsert(stem_name, voice=voice_name, en=en_text)

        # 3. Fallback do loc_english.txt / loc_polish.txt (dla linii rozmówców bez overrides/STT)
        loc_en = _load_loc_map(loc_en_path) if loc_en_path else {}
        loc_pl = _load_loc_map(loc_pl_path) if loc_pl_path else {}
        for stem_up in sorted(set(loc_en.keys()) | set(loc_pl.keys())):
            _upsert(
                stem_up,
                en=loc_en.get(stem_up, ""),
                pl=loc_pl.get(stem_up, ""),
            )

        conversations: dict[str, list[_TurnRecord]] = {}
        for conv_id, conv_map in turns_by_conv.items():
            ordered = sorted(conv_map.values(), key=lambda r: (r.seq, r.stem))
            if len(ordered) >= 2:
                conversations[conv_id] = ordered

        return cls(conversations=conversations, descriptions=descriptions)

    def get_context(self, stem: str, voice: str | None = None) -> dict[str, Any] | None:
        """Zwraca kontekst rozmowy dla danego stema lub `None`, jeśli to pojedyncza kwestia."""
        classified = classify_conversation_key(stem)
        if classified is None:
            return None
        conv_id, _ = classified
        turns = self._conversations.get(conv_id)
        if not turns or len(turns) < 2:
            return None

        stem_up = stem.strip().upper()
        turn_index: int | None = None
        rendered_turns: list[dict[str, Any]] = []
        for idx, rec in enumerate(turns, start=1):
            is_current = rec.stem == stem_up
            if is_current:
                turn_index = idx
            rendered_turns.append(
                {
                    "seq": rec.seq,
                    "voice": rec.voice or (voice if is_current and voice else ""),
                    "stem": rec.stem,
                    "en": rec.en,
                    "pl": rec.pl,
                    "is_current": is_current,
                }
            )

        if turn_index is None:
            return None

        return {
            "conversation_id": conv_id,
            "description": self._descriptions.get(conv_id),
            "turn_index": turn_index,
            "total_turns": len(rendered_turns),
            "turns": rendered_turns,
        }


def format_context_text(context: dict[str, Any]) -> str:
    """Formatuje kontekst rozmowy w czytelnej postaci tekstowej dla człowieka/agenta."""
    lines = [
        f"Conversation: {context['conversation_id']} "
        f"(turn {context['turn_index']}/{context['total_turns']})"
    ]
    if context.get("description"):
        lines.append(f"Scene: {context['description']}")
    for turn in context["turns"]:
        marker = ">>>" if turn["is_current"] else "   "
        speaker = turn["voice"] or "?"
        lines.append(f"{marker} [{turn['seq']:02d}] {speaker} ({turn['stem']})")
        if turn["en"]:
            lines.append(f"       EN: {turn['en']}")
        if turn["pl"]:
            lines.append(f"       PL: {turn['pl']}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Wyświetla pełny kontekst rozmowy / sekwencji dla wskazanego stema."
    )
    parser.add_argument("--stem", required=True, help="Nazwa stema (np. TH206801, SG1C0603)")
    parser.add_argument("--voice", default=None, help="Opcjonalna nazwa głosu")
    parser.add_argument("--json", action="store_true", help="Wypisz wynik jako JSON")
    args = parser.parse_args(argv)

    cfg = PipelineConfig.from_env()
    index = DialogueContextIndex.from_config(cfg)
    ctx = index.get_context(args.stem, voice=args.voice)

    if args.json:
        print(json.dumps(ctx, ensure_ascii=False, indent=2))
        return 0

    if ctx is None:
        print(f"No multi-line conversation context found for stem '{args.stem}'.")
        return 0

    print(format_context_text(ctx))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
