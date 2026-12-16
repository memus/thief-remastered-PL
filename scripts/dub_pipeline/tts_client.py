#!/usr/bin/env python3
"""Klient TTS ElevenLabs (eleven_v4 / eleven_v4_turbo), FakeTTSClient i synteza kandydatów."""

from __future__ import annotations

import argparse
import datetime as dt
import json
import logging
import math
import os
import re
import shutil
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import wave
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol

import numpy as np

from scripts.dub_pipeline.atomic_io import file_lock
from scripts.dub_pipeline.config import PipelineConfig
from scripts.dub_pipeline.lexicon import apply_respelling, load_lexicon
from scripts.dub_pipeline.state import (
    _default_line_record,
    canonical_key,
    is_human_accepted,
    load_pipeline_state,
    save_pipeline_state,
    validate_safe_name,
)

logger = logging.getLogger(__name__)

SUPPORTED_VOICE_SETTINGS = frozenset({"stability", "similarity_boost", "clone_strength"})
IGNORED_VOICE_SETTINGS = frozenset({"style", "speed", "use_speaker_boost"})
SUPPORTED_MODELS = frozenset({"eleven_v4", "eleven_v4_turbo"})


class TTSClientError(RuntimeError):
    """Bazowy błąd klienta TTS z kodem MCP."""

    code: str = "TTS_API_ERROR"
    retryable: bool = False


class TTSRateLimitedError(TTSClientError):
    code = "TTS_RATE_LIMITED"
    retryable = True


class TTSAPIError(TTSClientError):
    code = "TTS_API_ERROR"
    retryable = True


class TTSConfigError(TTSClientError):
    code = "ENV_NOT_CONFIGURED"
    retryable = False


class HumanAcceptedLockedError(TTSClientError):
    code = "HUMAN_ACCEPTED_LOCKED"
    retryable = False


class BudgetExhaustedError(TTSClientError):
    code = "BUDGET_EXHAUSTED"
    retryable = False


@dataclass(frozen=True)
class TTSRequest:
    """Żądanie syntezy pojedynczego kandydata."""

    voice: str
    voice_id: str
    stem: str
    text_tts: str
    output_wav: Path
    model_id: str = "eleven_v4_turbo"
    voice_settings: dict[str, Any] = field(default_factory=dict)
    seed: int | None = None
    previous_text: str | None = None
    next_text: str | None = None
    language_code: str = "pl"


@dataclass(frozen=True)
class TTSResult:
    """Wynik syntezy surowego WAV kandydata."""

    wav_path: Path
    model_id: str
    chars_billed: int
    filtered_voice_settings: dict[str, Any]
    ignored_settings_warnings: list[str]
    seed: int | None


class TTSClient(Protocol):
    """Protokół klienta TTS."""

    def synthesize(self, request: TTSRequest) -> TTSResult: ...


def sanitize_voice_settings(
    raw_settings: Mapping[str, Any] | None,
) -> tuple[dict[str, Any], list[str]]:
    """Odfiltrowuje niewspierane pola (style, speed, use_speaker_boost) i zwraca ostrzeżenia."""
    if not raw_settings:
        return {}, []

    filtered: dict[str, Any] = {}
    warnings: list[str] = []
    for key, value in raw_settings.items():
        if key in SUPPORTED_VOICE_SETTINGS:
            if value is not None:
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise ValueError(
                        f"Nieprawidłowa wartość voice_settings[{key!r}]={value!r}; "
                        "wymagana liczba z zakresu [0.0, 1.0]."
                    )
                num = float(value)
                if not math.isfinite(num) or not (0.0 <= num <= 1.0):
                    raise ValueError(
                        f"Wartość voice_settings[{key!r}]={value!r} poza zakresem [0.0, 1.0]."
                    )
                filtered[key] = num
        elif key in IGNORED_VOICE_SETTINGS:
            msg = f"Ignorowane pole voice_settings dla eleven_v4/v4_turbo: {key}"
            warnings.append(msg)
            logger.warning(msg)
        else:
            msg = f"Nieznane pole voice_settings odfiltrowane: {key}"
            warnings.append(msg)
            logger.warning(msg)
    return filtered, warnings


def _now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _decode_mp3_bytes_to_raw_wav(
    mp3_bytes: bytes,
    output_wav: Path,
    *,
    timeout_s: float = 60.0,
) -> None:
    """Dekoduje strumień MP3 do surowego WAV (bez silenceremove i alimiter)."""
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    tmp_wav = output_wav.with_suffix(".raw.tmp.wav")
    try:
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-f",
                "mp3",
                "-i",
                "pipe:0",
                "-c:a",
                "pcm_s16le",
                str(tmp_wav),
            ],
            input=mp3_bytes,
            timeout=timeout_s,
            check=True,
        )
        os.replace(tmp_wav, output_wav)
    except BaseException:
        tmp_wav.unlink(missing_ok=True)
        raise


class ElevenLabsTTSClient:
    """Produkcyjny klient ElevenLabs dla eleven_v4 / eleven_v4_turbo."""

    _RETRYABLE_HTTP_CODES = frozenset({429, 500, 502, 503, 504})
    _MAX_ERROR_BODY_CHARS = 500

    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = "https://api.elevenlabs.io",
        timeout_s: float = 120.0,
        transport: Callable[[urllib.request.Request, float], bytes] | None = None,
        max_retries: int = 3,
        backoff_base_s: float = 1.0,
        backoff_max_s: float = 30.0,
        sleep_fn: Callable[[float], None] | None = None,
    ) -> None:
        if not api_key or not api_key.strip():
            raise TTSConfigError("Brak klucza ELEVENLABS_API_KEY.")
        self._api_key = api_key.strip()
        self._base_url = base_url.rstrip("/")
        self._timeout_s = timeout_s
        self._transport = transport
        self._max_retries = max(0, int(max_retries))
        self._backoff_base_s = max(0.0, float(backoff_base_s))
        self._backoff_max_s = max(0.0, float(backoff_max_s))
        self._sleep_fn = sleep_fn

    def _sleep(self, delay_s: float) -> None:
        if self._sleep_fn is not None:
            self._sleep_fn(delay_s)
        else:
            time.sleep(delay_s)

    def _retry_delay(self, headers: Any, attempt: int) -> float:
        if headers is not None:
            raw_retry_after = headers.get("Retry-After")
            if raw_retry_after is not None:
                try:
                    parsed = float(str(raw_retry_after).strip())
                    if math.isfinite(parsed) and parsed >= 0.0:
                        return min(self._backoff_max_s, parsed)
                except ValueError:
                    pass
        return min(self._backoff_max_s, self._backoff_base_s * (2**attempt))

    def _read_truncated_error_body(self, exc: urllib.error.HTTPError) -> str:
        try:
            raw = exc.read(4096)
        except Exception:
            return ""
        text = raw.decode("utf-8", errors="replace")
        if len(text) > self._MAX_ERROR_BODY_CHARS:
            return text[: self._MAX_ERROR_BODY_CHARS] + "..."
        return text

    def _post(self, url: str, body: bytes) -> bytes:
        for attempt in range(self._max_retries + 1):
            req = urllib.request.Request(
                url,
                data=body,
                method="POST",
                headers={
                    "xi-api-key": self._api_key,
                    "Content-Type": "application/json",
                    "Accept": "audio/mpeg",
                },
            )
            try:
                if self._transport is not None:
                    return self._transport(req, self._timeout_s)
                with urllib.request.urlopen(req, timeout=self._timeout_s) as resp:
                    return resp.read()
            except urllib.error.HTTPError as exc:
                err_body = self._read_truncated_error_body(exc)
                if exc.code in self._RETRYABLE_HTTP_CODES and attempt < self._max_retries:
                    self._sleep(self._retry_delay(exc.headers, attempt))
                    continue
                if exc.code == 429:
                    raise TTSRateLimitedError(
                        f"ElevenLabs HTTP 429 rate limit: {err_body or exc.reason}"
                    ) from exc
                raise TTSAPIError(
                    f"ElevenLabs HTTP {exc.code}: {err_body or exc.reason}"
                ) from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                if attempt < self._max_retries:
                    self._sleep(self._retry_delay(None, attempt))
                    continue
                raise TTSAPIError(f"Błąd połączenia z ElevenLabs: {exc}") from exc
        raise TTSAPIError("Przekroczono limit ponowień żądania ElevenLabs.")

    def synthesize(self, request: TTSRequest) -> TTSResult:
        filtered_settings, warnings = sanitize_voice_settings(request.voice_settings)

        payload: dict[str, Any] = {
            "text": request.text_tts,
            "model_id": request.model_id,
            "language_code": request.language_code,
        }
        if filtered_settings:
            payload["voice_settings"] = filtered_settings
        if request.seed is not None:
            payload["seed"] = int(request.seed)
        if request.previous_text is not None:
            payload["previous_text"] = request.previous_text
        if request.next_text is not None:
            payload["next_text"] = request.next_text

        encoded_voice_id = urllib.parse.quote(request.voice_id, safe="")
        url = f"{self._base_url}/v1/text-to-speech/{encoded_voice_id}?output_format=mp3_44100_128"
        audio_bytes = self._post(url, json.dumps(payload, ensure_ascii=False).encode("utf-8"))
        _decode_mp3_bytes_to_raw_wav(audio_bytes, request.output_wav)

        return TTSResult(
            wav_path=request.output_wav,
            model_id=request.model_id,
            chars_billed=len(request.text_tts),
            filtered_voice_settings=filtered_settings,
            ignored_settings_warnings=warnings,
            seed=request.seed,
        )


def _write_default_fake_wav(path: Path, duration_s: float = 1.0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sr = 22050
    n = int(round(sr * duration_s))
    t = np.arange(n, dtype=np.float64) / sr
    samples = 0.35 * np.sin(2.0 * np.pi * 220.0 * t)
    fade = min(n // 10, int(0.05 * sr))
    if fade > 0:
        samples[-fade:] *= np.linspace(1.0, 0.0, fade)
    pcm = np.clip(np.round(samples * 32767.0), -32768, 32767).astype("<i2")
    tmp = path.with_suffix(".fake.tmp.wav")
    try:
        with wave.open(str(tmp), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(sr)
            wf.writeframes(pcm.tobytes())
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise


class FakeTTSClient:
    """Deterministyczny mock TTS do testów offline i trybu THIEF_TTS_MOCK=1."""

    def __init__(
        self,
        *,
        scenarios: Mapping[tuple[str, int], Path | Exception] | None = None,
        pattern_scenarios: Mapping[str, Path | Exception] | None = None,
        default_wav: Path | None = None,
    ) -> None:
        self._scenarios: dict[tuple[str, int], Path | Exception] = {
            (stem.upper(), idx): val for (stem, idx), val in (scenarios or {}).items()
        }
        self._pattern_scenarios: dict[str, Path | Exception] = dict(pattern_scenarios or {})
        self._default_wav = default_wav
        self._attempt_counts: dict[str, int] = {}
        self.recorded_calls: list[dict[str, Any]] = []

    def synthesize(self, request: TTSRequest) -> TTSResult:
        stem_upper = request.stem.upper()
        attempt_idx = self._attempt_counts.get(stem_upper, 0) + 1
        self._attempt_counts[stem_upper] = attempt_idx

        filtered_settings, warnings = sanitize_voice_settings(request.voice_settings)
        self.recorded_calls.append(
            {
                "voice": request.voice,
                "voice_id": request.voice_id,
                "stem": request.stem,
                "attempt_index": attempt_idx,
                "text_tts": request.text_tts,
                "model_id": request.model_id,
                "voice_settings": filtered_settings,
                "ignored_settings_warnings": list(warnings),
                "seed": request.seed,
                "previous_text": request.previous_text,
                "next_text": request.next_text,
                "output_wav": str(request.output_wav),
            }
        )

        outcome: Path | Exception | None = self._scenarios.get((stem_upper, attempt_idx))
        if outcome is None:
            for pattern, val in self._pattern_scenarios.items():
                if pattern in request.text_tts:
                    outcome = val
                    break

        if isinstance(outcome, Exception):
            raise outcome

        src_wav = outcome if isinstance(outcome, Path) else self._default_wav
        request.output_wav.parent.mkdir(parents=True, exist_ok=True)
        if src_wav is not None and src_wav.is_file():
            tmp = request.output_wav.with_suffix(".fake.tmp.wav")
            shutil.copy2(src_wav, tmp)
            os.replace(tmp, request.output_wav)
        else:
            _write_default_fake_wav(request.output_wav)

        return TTSResult(
            wav_path=request.output_wav,
            model_id=request.model_id,
            chars_billed=len(request.text_tts),
            filtered_voice_settings=filtered_settings,
            ignored_settings_warnings=warnings,
            seed=request.seed,
        )


def create_tts_client(config: PipelineConfig) -> TTSClient:
    """Tworzy FakeTTSClient gdy THIEF_TTS_MOCK=1, w przeciwnym razie ElevenLabsTTSClient."""
    if config.tts_mock:
        return FakeTTSClient()
    if not config.elevenlabs_api_key:
        raise TTSConfigError(
            "Brak ELEVENLABS_API_KEY w środowisku/.env (lub ustaw THIEF_TTS_MOCK=1)."
        )
    return ElevenLabsTTSClient(api_key=config.elevenlabs_api_key)


def _lookup_voice_profile(config: PipelineConfig, voice: str) -> tuple[str, dict[str, Any]]:
    if not config.voice_profiles_path.is_file():
        return voice, {}
    data = json.loads(config.voice_profiles_path.read_text(encoding="utf-8"))
    voice_lower = voice.strip().lower()
    for k, val in data.items():
        if k.lower() == voice_lower and isinstance(val, dict):
            return k, val
    return voice, {}


def _to_repo_rel_str(path: Path, repo_dir: Path) -> str:
    try:
        return path.resolve().relative_to(repo_dir.resolve()).as_posix()
    except ValueError:
        return str(path)


def synthesize_candidate(
    config: PipelineConfig,
    *,
    voice: str,
    stem: str,
    text_tts: str,
    escalation_step: str = "initial",
    model_id: str | None = None,
    voice_settings: Mapping[str, Any] | None = None,
    seed: int | None = None,
    previous_text: str | None = None,
    next_text: str | None = None,
    applied_lexicon_rule_ids: list[str] | None = None,
    synonym_substitution: dict[str, Any] | None = None,
    client: TTSClient | None = None,
) -> dict[str, Any]:
    """Syntetyzuje surowy plik kandydata WAV i rejestruje go w pipeline_state.json."""
    voice = validate_safe_name(voice, "voice")
    stem = validate_safe_name(stem, "stem")

    canonical_voice, profile = _lookup_voice_profile(config, voice)
    voice_id = str(profile.get("voice_id") or ("mock_voice_id" if config.tts_mock or client is not None else ""))
    if not voice_id:
        raise TTSConfigError(f"Brak voice_id dla głosu '{canonical_voice}' w {config.voice_profiles_path}")

    with file_lock(config.pipeline_state_path):
        return _synthesize_candidate_locked(
            config=config,
            canonical_voice=canonical_voice,
            voice_id=voice_id,
            profile=profile,
            stem=stem,
            text_tts=text_tts,
            model_id=model_id,
            voice_settings=voice_settings,
            seed=seed,
            previous_text=previous_text,
            next_text=next_text,
            escalation_step=escalation_step,
            applied_lexicon_rule_ids=applied_lexicon_rule_ids,
            synonym_substitution=synonym_substitution,
            client=client,
        )


def _synthesize_candidate_locked(
    *,
    config: PipelineConfig,
    canonical_voice: str,
    voice_id: str,
    profile: Mapping[str, Any],
    stem: str,
    text_tts: str,
    model_id: str | None,
    voice_settings: Mapping[str, Any] | None,
    seed: int | None,
    previous_text: str | None,
    next_text: str | None,
    escalation_step: str,
    applied_lexicon_rule_ids: list[str] | None,
    synonym_substitution: Mapping[str, Any] | None,
    client: TTSClient | None,
) -> dict[str, Any]:
    pipeline_state = load_pipeline_state(config.pipeline_state_path)
    lines = pipeline_state.setdefault("lines", {})
    key = canonical_key(canonical_voice, stem)

    line = lines.get(key)
    if is_human_accepted(config, key, line):
        raise HumanAcceptedLockedError(
            f"Linia {key} ma status human_accepted i jest zablokowana przed syntezą."
        )

    if line is None:
        default_wav_rel = f"local/snd/{canonical_voice}/Polish/{stem}.WAV"
        line = _default_line_record(path=default_wav_rel, voice=canonical_voice, stem=stem)
        lines[key] = line

    attempt_budget = int(line.get("attempt_budget") or 3)
    attempts_used = int(line.get("attempts_used_in_turn") or 0)
    if attempts_used >= attempt_budget:
        raise BudgetExhaustedError(
            f"Wyczerpano budżet prób ({attempts_used}/{attempt_budget}) dla linii {key}."
        )

    # Aplikacja zatwierdzonych reguł respelling z tts_lexicon.json
    lex_entries = load_lexicon(config.tts_lexicon_path)
    effective_text_tts, auto_rule_ids = apply_respelling(
        text_tts,
        lex_entries,
        voice=canonical_voice,
    )
    all_rule_ids = list(dict.fromkeys(list(applied_lexicon_rule_ids or []) + auto_rule_ids))

    # Wyznaczenie kolejnego numeru kandydata cand_01, cand_02, ...
    existing_cands = line.get("candidates") or []
    existing_nums: list[int] = []
    for cand in existing_cands:
        m = re.match(r"^cand_(\d+)$", str(cand.get("id") or ""))
        if m:
            existing_nums.append(int(m.group(1)))
    cand_num = max(existing_nums, default=0) + 1
    cand_dir = config.candidates_dir / canonical_voice / stem
    while (cand_dir / f"cand_{cand_num:02d}.wav").exists():
        cand_num += 1
    cand_id = f"cand_{cand_num:02d}"
    cand_wav_path = cand_dir / f"{cand_id}.wav"

    profile_settings = dict(profile.get("voice_settings") or {})
    resolved_model_id = model_id or str(profile_settings.pop("model_id", "eleven_v4_turbo"))
    merged_settings = {**profile_settings, **(dict(voice_settings) if voice_settings else {})}

    tts_client = client if client is not None else create_tts_client(config)
    result = tts_client.synthesize(
        TTSRequest(
            voice=canonical_voice,
            voice_id=voice_id,
            stem=stem,
            text_tts=effective_text_tts,
            output_wav=cand_wav_path,
            model_id=resolved_model_id,
            voice_settings=merged_settings,
            seed=seed,
            previous_text=previous_text,
            next_text=next_text,
        )
    )

    now = _now_iso()
    cand_record = {
        "id": cand_id,
        "wav_path": _to_repo_rel_str(result.wav_path, config.repo_dir),
        "text_tts": effective_text_tts,
        "model_id": result.model_id,
        "voice_settings": result.filtered_voice_settings,
        "seed": result.seed,
        "escalation_step": escalation_step,
        "lexicon_rule_ids": all_rule_ids,
        "qa": None,
        "created_at": now,
    }
    existing_cands.append(cand_record)
    line["candidates"] = existing_cands
    line["attempts_used_in_turn"] = attempts_used + 1
    line["active_candidate"] = cand_id
    if synonym_substitution:
        subs = line.setdefault("synonym_substitutions", [])
        subs.append(synonym_substitution)
    line["updated_at"] = now

    save_pipeline_state(pipeline_state, config.pipeline_state_path, lock=False)

    return {
        "candidate_id": cand_id,
        "wav_path": cand_record["wav_path"],
        "effective_text_tts": effective_text_tts,
        "model_id": result.model_id,
        "chars_billed": result.chars_billed,
        "attempts_used": line["attempts_used_in_turn"],
        "attempts_remaining": max(0, attempt_budget - line["attempts_used_in_turn"]),
        "warnings": result.ignored_settings_warnings,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CLI syntezy kandydata TTS.")
    parser.add_argument("--voice", required=True, help="Nazwa głosu (np. Hammer3)")
    parser.add_argument("--stem", required=True, help="Stem kwestii")
    parser.add_argument("--text", required=True, help="Tekst TTS")
    parser.add_argument("--model-id", default=None, help="Model ElevenLabs")
    parser.add_argument("--seed", type=int, default=None, help="Opcjonalny seed")
    parser.add_argument("--mock", action="store_true", help="Wymuś FakeTTSClient")
    args = parser.parse_args(argv)

    overrides = {"tts_mock": True} if args.mock else None
    cfg = PipelineConfig.from_env(overrides=overrides)
    res = synthesize_candidate(
        cfg,
        voice=args.voice,
        stem=args.stem,
        text_tts=args.text,
        model_id=args.model_id,
        seed=args.seed,
    )
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
