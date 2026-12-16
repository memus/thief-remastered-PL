#!/usr/bin/env python3
"""Batch Polish voice dubbing & KEX WAV conversion pipeline for Thief Remastered.

Implements the architecture decided in tickets d02 / d03:
  1. Extract source .WAV files for a given voice directory from thief.kpf
     (or fms/thief-ttm.kpf), preserving exact archive casing, plus clean
     pcm_s16le reference samples from mods/t1rsfx.kpf.
  2. Analyze original EN audio via ElevenLabs Speech-to-Text (POST /v1/speech-to-text,
     model scribe_v3, tag_audio_events=true, timestamps_granularity="word") into an
     idempotent cache dub_work/stt/<Voice>.json, extracting audio events (cough,
     laughs, sighs, etc.) and inter-word pauses (>= 0.4s / >= 0.8s).
  3. Compare and merge STT EN + reference/loc_english.txt + local/localization/loc_polish.txt
     into a reviewable TTS script template dub_work/overrides/<Voice>.json, flagging
     discrepancies (missing subtitles, shortened captions, unmapped events/pauses).
  4. Clone original actor voice via ElevenLabs POST /v1/voices/add and synthesize
     Polish speech via eleven_v3 (language_code="pl", fallback eleven_multilingual_v2),
     applying GLOSSARY.md phonetic rules and --overrides.
  5. Post-process audio with ffmpeg: trim silence, normalize volume to match
     the original voice's mean_volume without clipping, and encode as
     pcm_s16le, 16-bit, 22050 Hz, mono.
  6. Track progress idempotently in dub_work/manifest.json and deploy final
     WAV files to local/snd/<Voice>/Polish/ (and <game-dir>/local/snd/...).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import mimetypes
import os
import re
import shutil
import statistics
import subprocess
import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

try:
    from scripts.dub_pipeline.atomic_io import atomic_write_json
    from scripts.dub_pipeline.runtime import run_media_subprocess
except ImportError:
    from dub_pipeline.atomic_io import atomic_write_json
    from dub_pipeline.runtime import run_media_subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
import zipfile
from pathlib import Path
from typing import Any

try:
    from scripts.game_paths import missing_game_dir_message, read_env_var, resolve_game_dir
except ImportError:
    from game_paths import missing_game_dir_message, read_env_var, resolve_game_dir

REPO_DIR = Path(__file__).resolve().parent.parent

PAUSE_MEDIUM_SECONDS = 0.4
PAUSE_LONG_SECONDS = 0.8

NON_HUMAN_VOICES = {
    "sfx",
    "zombie",
    "haunts",
    "appar",
    "bugbeast",
    "burrick",
    "crayman",
    "spider",
    "frog",
    "elemfire",
}

NON_VERBAL_RE = re.compile(
    r"^(?:"
    r"\[[^\]]*\]|\([^\)]*\)|\*[^\*]*\*|"
    r"(?:u+r*g+h+|h+m+p*h*|a+a*r+g+h+|u+h+|a+h+|o+h+|o+o+f+|h+u+h+|"
    r"g+r+r+|m+m+m+|s+h+h+|p+s+s+t+|o+w+|o+u+c+h+|e+h+|h+e+h+|h+a+|"
    r"w+h+o+a+|a+l+a+s+|e+r+m+|t+s+k+)[!?.,…\s]*"
    r")+$",
    re.IGNORECASE,
)

SUBTITLE_KV_RE = re.compile(
    r'^\$?(?P<key>[^=\r\n]+?)\s*=\s*"(?P<value>(?:\\.|[^"\\])*)"'
)
SECTION_RE = re.compile(r"^\[([^\]]+)\]\s*$")
GLOSSARY_TERM_RE = re.compile(r"^\*\*([^*]+)\*\*")
WORD_TOKEN_RE = re.compile(r"[A-Za-z0-9']+")

PHONETIC_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\bGarrettcie\b"), "Garecie"),
    (re.compile(r"\bgarrettcie\b"), "garecie"),
    (re.compile(r"\bGarrett\b"), "Garet"),
    (re.compile(r"\bgarrett\b"), "garet"),
    (re.compile(r"\bCholera\b"), "Holera"),
    (re.compile(r"\bcholera\b"), "holera"),
]

STAGE_DIRECTION_V3_MAP: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"\((?:Kaszel|Kaszle|Kaszle w oddali|Coughs|Krztusi się)\)", re.IGNORECASE), " [kaszle] "),
    (re.compile(r"\((?:Odchrząkuje,\s*kaszle)\)", re.IGNORECASE), " [odchrząkuje] [kaszle] "),
    (re.compile(r"\((?:Odchrząkuje|Odchrząkuje w oddali)\)", re.IGNORECASE), " [odchrząkuje] "),
    (re.compile(r"\((?:Wzdycha|Wzdycha z irytacją|Sigh)\)", re.IGNORECASE), " [wzdycha] "),
    (re.compile(r"\((?:Chichocze|Śmieje się pod nosem)\)", re.IGNORECASE), " [chichocze] "),
    (re.compile(r"\((?:Śmieje się|Szaleńczy śmiech)\)", re.IGNORECASE), " [śmieje się] "),
    (re.compile(r"\((?:Ziewa)\)", re.IGNORECASE), " [ziewa] "),
    (re.compile(r"\((?:Prycha)\)", re.IGNORECASE), " [prycha] "),
    (re.compile(r"\((?:Jęczy|Stęka z wysiłkiem|Stęknięcie)\)", re.IGNORECASE), " [jęczy] "),
    (re.compile(r"\([^)]*\)"), ""),
]

STAGE_DIRECTION_STRIP_RE = re.compile(r"\([^)]*\)")

STT_AUDIO_EVENT_V3_MAP: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"clear\w*\s+throat|throat\s+clear", re.IGNORECASE), "[odchrząkuje]"),
    (re.compile(r"cough|hack(?:s|ing)?|wheez", re.IGNORECASE), "[kaszle]"),
    (re.compile(r"chuckl|snicker|snigger", re.IGNORECASE), "[chichocze]"),
    (re.compile(r"laugh|giggl|cackl", re.IGNORECASE), "[śmieje się]"),
    (re.compile(r"sigh|exhal", re.IGNORECASE), "[wzdycha]"),
    (re.compile(r"groan|moan|grunt", re.IGNORECASE), "[jęczy]"),
    (re.compile(r"yawn", re.IGNORECASE), "[ziewa]"),
    (re.compile(r"scoff|snort", re.IGNORECASE), "[prycha]"),
    (re.compile(r"gasp|pant", re.IGNORECASE), "[łapie oddech]"),
    (re.compile(r"whisper", re.IGNORECASE), "[szeptem]"),
]

KNOWN_V3_EVENT_TAGS = {
    "[odchrząkuje]",
    "[kaszle]",
    "[chichocze]",
    "[śmieje się]",
    "[wzdycha]",
    "[jęczy]",
    "[ziewa]",
    "[prycha]",
    "[łapie oddech]",
    "[szeptem]",
}


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def load_api_key(repo_dir: Path) -> str | None:
    return read_env_var("ELEVENLABS_API_KEY", repo_dir=repo_dir)


def parse_subtitles(loc_path: Path) -> dict[str, str]:
    """Parse [subtitles] section into {UPPER_STEM: text}."""
    if not loc_path.exists():
        return {}
    text = loc_path.read_text(encoding="utf-8-sig")
    in_subtitles = False
    subs: dict[str, str] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("//"):
            continue
        sec_m = SECTION_RE.match(stripped)
        if sec_m:
            in_subtitles = sec_m.group(1).strip().lower() == "subtitles"
            continue
        if not in_subtitles:
            continue
        kv_m = SUBTITLE_KV_RE.match(stripped)
        if kv_m:
            key = kv_m.group("key").strip().upper()
            val = kv_m.group("value").replace('\\"', '"').replace("\\n", " ").strip()
            subs[key] = val
    return subs


def extract_glossary_keyterms(glossary_path: Path) -> list[str]:
    """Extract canonical terms from GLOSSARY.md for dubbing keyterms."""
    if not glossary_path.exists():
        return []
    terms: list[str] = []
    for line in glossary_path.read_text(encoding="utf-8").splitlines():
        m = GLOSSARY_TERM_RE.match(line.strip())
        if m:
            term = m.group(1).strip()
            if term and term not in terms:
                terms.append(term)
    return terms


def apply_phonetic_rules(text: str, use_v3_tags: bool = False) -> str:
    result = text
    if use_v3_tags:
        for pattern, replacement in STAGE_DIRECTION_V3_MAP:
            result = pattern.sub(replacement, result)
    else:
        result = STAGE_DIRECTION_STRIP_RE.sub("...", result)
    for pattern, replacement in PHONETIC_RULES:
        result = pattern.sub(replacement, result)
    return " ".join(result.split())


def is_non_verbal(text: str | None) -> tuple[bool, str]:
    if text is None:
        return True, "no_subtitle"
    cleaned = text.strip()
    if not cleaned:
        return True, "empty_subtitle"
    if NON_VERBAL_RE.match(cleaned):
        return True, "non_verbal_cue"
    return False, ""


def list_voice_entries(
    kpf_path: Path, voice_query: str, is_ttm: bool = False
) -> list[tuple[str, str, str]]:
    """Return [(archive_path, exact_voice_dir, exact_filename)] matching voice_query."""
    results: list[tuple[str, str, str]] = []
    target_lower = voice_query.lower()
    with zipfile.ZipFile(kpf_path, "r") as zf:
        for name in zf.namelist():
            parts = name.split("/")
            if not parts[-1].lower().endswith(".wav"):
                continue
            if is_ttm:
                if len(parts) == 3 and parts[0].lower() == "snd":
                    if parts[1].lower() == target_lower:
                        results.append((name, parts[1], parts[2]))
            else:
                if (
                    len(parts) == 4
                    and parts[0].lower() == "snd"
                    and parts[2].lower() == "english"
                ):
                    if parts[1].lower() == target_lower:
                        results.append((name, parts[1], parts[3]))
    results.sort(key=lambda item: item[2].lower())
    return results


def build_case_insensitive_index(kpf_path: Path | None) -> dict[str, str]:
    if kpf_path is None or not kpf_path.exists():
        return {}
    with zipfile.ZipFile(kpf_path, "r") as zf:
        return {name.lower(): name for name in zf.namelist()}


def extract_file_from_kpf(kpf_path: Path, inner_path: str, dest_path: Path) -> None:
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(kpf_path, "r") as zf:
        with zf.open(inner_path) as src, dest_path.open("wb") as dst:
            shutil.copyfileobj(src, dst)


def probe_audio(path: Path) -> dict[str, Any]:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration:stream=codec_name,sample_rate,channels,bits_per_sample",
        "-of",
        "json",
        str(path),
    ]
    res = run_media_subprocess(cmd, text=True)
    data = json.loads(res.stdout)
    stream = (data.get("streams") or [{}])[0]
    fmt = data.get("format") or {}
    return {
        "codec": stream.get("codec_name"),
        "sample_rate": int(stream.get("sample_rate") or 0),
        "channels": int(stream.get("channels") or 0),
        "bits_per_sample": int(stream.get("bits_per_sample") or 0),
        "duration": float(fmt.get("duration") or 0.0),
    }


def detect_volume(path: Path) -> tuple[float, float]:
    """Return (mean_volume_db, max_volume_db) via ffmpeg volumedetect."""
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-nostats",
        "-i",
        str(path),
        "-af",
        "volumedetect",
        "-f",
        "null",
        "-",
    ]
    res = run_media_subprocess(cmd, text=True)
    mean_m = re.search(r"mean_volume:\s*([-+]?\d+(?:\.\d+)?)\s*dB", res.stderr)
    max_m = re.search(r"max_volume:\s*([-+]?\d+(?:\.\d+)?)\s*dB", res.stderr)
    if mean_m is None or max_m is None:
        raise ValueError(f"Failed to parse ffmpeg volumedetect output for {path}")
    return float(mean_m.group(1)), float(max_m.group(1))


def postprocess_audio(
    raw_path: Path, out_wav: Path, target_mean_db: float
) -> dict[str, Any]:
    """Trim silence, normalize volume to target_mean_db, encode pcm_s16le 22050Hz mono."""
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    tmp_trimmed = out_wav.with_name(f".{out_wav.name}.trimmed.wav")
    tmp_out = out_wav.with_name(f".{out_wav.name}.tmp.wav")

    trim_filter = (
        "silenceremove=start_periods=1:start_silence=0.04:start_threshold=-50dB,"
        "areverse,"
        "silenceremove=start_periods=1:start_silence=0.08:start_threshold=-50dB,"
        "areverse"
    )
    try:
        run_media_subprocess(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(raw_path),
                "-af",
                trim_filter,
                "-ar",
                "22050",
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                str(tmp_trimmed),
            ],
            text=True,
        )

        cur_mean_db, cur_max_db = detect_volume(tmp_trimmed)
        gain_db = max(-12.0, min(12.0, target_mean_db - cur_mean_db))
        if cur_max_db + gain_db > -1.0:
            gain_db = max(-12.0, -1.0 - cur_max_db)

        af_chain = f"volume={gain_db:.2f}dB,alimiter=limit=0.95"
        run_media_subprocess(
            [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-loglevel",
                "error",
                "-i",
                str(tmp_trimmed),
                "-af",
                af_chain,
                "-ar",
                "22050",
                "-ac",
                "1",
                "-c:a",
                "pcm_s16le",
                str(tmp_out),
            ],
            text=True,
        )
        os.replace(tmp_out, out_wav)
    finally:
        tmp_trimmed.unlink(missing_ok=True)
        tmp_out.unlink(missing_ok=True)

    final_mean_db, final_max_db = detect_volume(out_wav)
    info = probe_audio(out_wav)
    return {
        "gain_db": round(gain_db, 2),
        "out_mean_volume_db": round(final_mean_db, 2),
        "out_max_volume_db": round(final_max_db, 2),
        "duration_s": round(info["duration"], 3),
        "codec": info["codec"],
        "sample_rate": info["sample_rate"],
        "channels": info["channels"],
    }


def build_multipart_form_data(
    fields: list[tuple[str, str]], files: list[tuple[str, Path]]
) -> tuple[bytes, str]:
    """Encode multipart/form-data payload and return (bytes, boundary)."""
    boundary = f"----ThiefPLBoundary{uuid.uuid4().hex}"
    body_parts: list[bytes] = []

    for name, value in fields:
        body_parts.append(f"--{boundary}\r\n".encode("utf-8"))
        body_parts.append(
            f'Content-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode(
                "utf-8"
            )
        )

    for field_name, file_path in files:
        mime = mimetypes.guess_type(file_path.name)[0] or "audio/wav"
        data = file_path.read_bytes()
        body_parts.append(f"--{boundary}\r\n".encode("utf-8"))
        body_parts.append(
            (
                f'Content-Disposition: form-data; name="{field_name}"; '
                f'filename="{file_path.name}"\r\n'
                f"Content-Type: {mime}\r\n\r\n"
            ).encode("utf-8")
        )
        body_parts.append(data)
        body_parts.append(b"\r\n")

    body_parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    return b"".join(body_parts), boundary


def elevenlabs_clone_voice(
    api_key: str, voice_name: str, sample_paths: list[Path], description: str
) -> str:
    """Clone voice via ElevenLabs POST /v1/voices/add using multipart/form-data."""
    payload, boundary = build_multipart_form_data(
        fields=[("name", voice_name), ("description", description)],
        files=[("files", sample) for sample in sample_paths],
    )
    raw = urlopen_with_retry(
        url="https://api.elevenlabs.io/v1/voices/add",
        data=payload,
        headers={
            "xi-api-key": api_key,
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        method="POST",
        timeout=120,
    )
    res_data = json.loads(raw.decode("utf-8"))
    return res_data["voice_id"]


def _parse_retry_after(headers: Any) -> float | None:
    if not headers:
        return None
    raw = headers.get("Retry-After")
    if raw is None:
        return None
    raw_str = str(raw).strip()
    if not raw_str:
        return None
    try:
        return max(0.0, float(raw_str))
    except ValueError:
        pass
    try:
        from email.utils import parsedate_to_datetime

        dt = parsedate_to_datetime(raw_str)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.0, (dt - datetime.now(timezone.utc)).total_seconds())
    except (TypeError, ValueError, OverflowError):
        return None


def urlopen_with_retry(
    url: str,
    data: bytes,
    headers: dict[str, str],
    method: str = "POST",
    timeout: int = 120,
    max_retries: int = 4,
) -> bytes:
    """Execute urllib request with exponential backoff on 408/429/5xx/network errors."""
    delays = (2.0, 5.0, 10.0, 20.0)
    for attempt in range(max_retries + 1):
        req = urllib.request.Request(url, data=data, method=method, headers=dict(headers))
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except urllib.error.HTTPError as exc:
            if exc.code in (408, 429, 500, 502, 503, 504) and attempt < max_retries:
                retry_after = _parse_retry_after(exc.headers)
                delay = (
                    retry_after
                    if retry_after is not None
                    else delays[min(attempt, len(delays) - 1)]
                )
                print(
                    f"  [RETRY] HTTP {exc.code}, sleeping {delay:.1f}s (attempt {attempt + 1}/{max_retries})...",
                    file=sys.stderr,
                )
                time.sleep(delay)
                continue
            raise
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            if attempt < max_retries:
                delay = delays[min(attempt, len(delays) - 1)]
                print(
                    f"  [RETRY] {exc}, sleeping {delay:.1f}s (attempt {attempt + 1}/{max_retries})...",
                    file=sys.stderr,
                )
                time.sleep(delay)
                continue
            raise
    raise RuntimeError("Unreachable retry loop end")


def elevenlabs_stt(
    api_key: str,
    audio_path: Path,
    model_id: str = "scribe_v3",
    language_code: str = "en",
) -> dict[str, Any]:
    """Transcribe source audio via ElevenLabs POST /v1/speech-to-text."""
    fields = [
        ("model_id", model_id),
        ("tag_audio_events", "true"),
        ("timestamps_granularity", "word"),
    ]
    if language_code:
        fields.append(("language_code", language_code))
    payload, boundary = build_multipart_form_data(
        fields=fields,
        files=[("file", audio_path)],
    )
    return json.loads(
        urlopen_with_retry(
            url="https://api.elevenlabs.io/v1/speech-to-text",
            data=payload,
            headers={
                "xi-api-key": api_key,
                "Content-Type": f"multipart/form-data; boundary={boundary}",
            },
            timeout=120,
        ).decode("utf-8")
    )


def map_audio_event_to_v3(raw_event: str) -> str:
    """Map an ElevenLabs STT audio_event token to a canonical eleven_v3 tag."""
    cleaned = raw_event.strip().strip("()[]").strip()
    for pattern, tag in STT_AUDIO_EVENT_V3_MAP:
        if pattern.search(cleaned):
            return tag
    return f"[event: {cleaned}]" if cleaned else "[event]"


def analyze_stt_response(
    raw_stt: dict[str, Any],
    pause_medium_s: float = PAUSE_MEDIUM_SECONDS,
    pause_long_s: float = PAUSE_LONG_SECONDS,
) -> dict[str, Any]:
    """Extract words, audio events, pauses from timestamps, and annotated text."""
    raw_words = raw_stt.get("words") or []
    tokens: list[dict[str, Any]] = []
    audio_events: list[dict[str, Any]] = []
    pauses: list[dict[str, Any]] = []
    annotated_parts: list[str] = []
    word_count = 0

    prev_token: dict[str, Any] | None = None
    for entry in raw_words:
        tok_type = entry.get("type", "word")
        tok_text = str(entry.get("text", "")).strip()
        if tok_type == "spacing" or not tok_text:
            continue

        start = entry.get("start")
        end = entry.get("end")
        start_f = round(float(start), 3) if start is not None else None
        end_f = round(float(end), 3) if end is not None else None

        if (
            prev_token is not None
            and prev_token["end"] is not None
            and start_f is not None
        ):
            gap = round(start_f - prev_token["end"], 3)
            if gap >= pause_medium_s:
                severity = "long" if gap >= pause_long_s else "medium"
                pauses.append(
                    {
                        "after_word": prev_token["text"],
                        "before_word": tok_text,
                        "start": prev_token["end"],
                        "end": start_f,
                        "duration_s": gap,
                        "severity": severity,
                    }
                )
                annotated_parts.append(f"[pause {gap:.2f}s]")

        if tok_type == "audio_event":
            v3_tag = map_audio_event_to_v3(tok_text)
            audio_events.append(
                {
                    "raw": tok_text,
                    "v3_tag": v3_tag,
                    "start": start_f,
                    "end": end_f,
                }
            )
            annotated_parts.append(v3_tag)
            tok_record = {
                "text": v3_tag,
                "raw": tok_text,
                "type": "audio_event",
                "start": start_f,
                "end": end_f,
            }
        else:
            word_count += 1
            annotated_parts.append(tok_text)
            tok_record = {
                "text": tok_text,
                "type": "word",
                "start": start_f,
                "end": end_f,
            }

        tokens.append(tok_record)
        prev_token = tok_record

    return {
        "language_code": raw_stt.get("language_code"),
        "text": str(raw_stt.get("text", "")).strip(),
        "annotated_text": " ".join(annotated_parts).strip(),
        "word_count": word_count,
        "audio_events": audio_events,
        "pauses": pauses,
        "words": tokens,
    }


def run_stt_step(
    entries: list[tuple[str, str, str]],
    exact_voice_dir: str,
    src_dir: Path,
    ref_dir: Path,
    work_dir: Path,
    api_key: str | None,
    stt_model_id: str,
    min_duration: float,
    force: bool,
) -> tuple[dict[str, Any], Path]:
    """Run idempotent STT analysis with cache in dub_work/stt/<Voice>.json."""
    stt_path = work_dir / "stt" / f"{exact_voice_dir}.json"
    stt_cache: dict[str, Any] = load_json(
        stt_path,
        {
            "voice": exact_voice_dir,
            "model_id": stt_model_id,
            "updated_at": now_iso(),
            "items": {},
        },
    )
    stt_cache["voice"] = exact_voice_dir
    stt_cache["model_id"] = stt_model_id
    stt_cache.setdefault("items", {})

    cached_count = 0
    fetched_count = 0
    skipped_short = 0
    error_count = 0

    for _, _, fname in entries:
        stem = Path(fname).stem.upper()
        existing = stt_cache["items"].get(stem)
        if existing and existing.get("status") == "ok" and not force:
            cached_count += 1
            continue

        ref_candidate = ref_dir / fname
        audio_path = ref_candidate if ref_candidate.exists() else (src_dir / fname)
        if not audio_path.exists():
            error_count += 1
            print(f"ERROR STT [{fname}]: source audio not found: {audio_path}", file=sys.stderr)
            continue

        duration_s = round(probe_audio(audio_path)["duration"], 3)
        if min_duration > 0.0 and duration_s < min_duration:
            skipped_short += 1
            stt_cache["items"][stem] = {
                "filename": fname,
                "source_audio": audio_path.relative_to(work_dir).as_posix(),
                "duration_s": duration_s,
                "status": "skipped_short",
                "updated_at": now_iso(),
            }
            continue

        if not api_key:
            raise RuntimeError(
                "ELEVENLABS_API_KEY not found in environment or .env (required for uncached STT)."
            )

        try:
            raw_stt = elevenlabs_stt(
                api_key=api_key,
                audio_path=audio_path,
                model_id=stt_model_id,
                language_code="en",
            )
            analyzed = analyze_stt_response(raw_stt)
            stt_cache["items"][stem] = {
                "filename": fname,
                "source_audio": audio_path.relative_to(work_dir).as_posix(),
                "duration_s": duration_s,
                "status": "ok",
                **analyzed,
                "updated_at": now_iso(),
            }
            stt_cache["updated_at"] = now_iso()
            save_json(stt_path, stt_cache)
            fetched_count += 1
            ev_tags = [e["v3_tag"] for e in analyzed["audio_events"]]
            pause_count = len(analyzed["pauses"])
            print(
                f"  [STT] {fname} ({duration_s}s): {analyzed['word_count']} words, "
                f"events={ev_tags}, pauses={pause_count}"
            )
        except urllib.error.HTTPError as exc:
            err_body = exc.read().decode("utf-8", errors="replace")
            error_count += 1
            stt_cache["items"][stem] = {
                "filename": fname,
                "source_audio": audio_path.relative_to(work_dir).as_posix(),
                "duration_s": duration_s,
                "status": "error",
                "error": f"HTTP {exc.code}: {err_body}",
                "updated_at": now_iso(),
            }
            save_json(stt_path, stt_cache)
            print(f"ERROR STT [{fname}]: HTTP {exc.code}: {err_body}", file=sys.stderr)

    stt_cache["updated_at"] = now_iso()
    save_json(stt_path, stt_cache)
    print(
        f"STT summary: Voice={exact_voice_dir} | Total={len(entries)} | "
        f"Cached={cached_count} | Fetched={fetched_count} | "
        f"SkippedShort={skipped_short} | Errors={error_count} | Cache={stt_path}"
    )
    return stt_cache, stt_path


def count_spoken_words(text: str | None) -> int:
    if not text:
        return 0
    no_parens = STAGE_DIRECTION_STRIP_RE.sub(" ", text)
    return len(WORD_TOKEN_RE.findall(no_parens))


def detect_discrepancies(
    stt_item: dict[str, Any] | None,
    loc_en: str | None,
    loc_pl: str | None,
    text_tts: str,
) -> list[str]:
    """Compare STT EN against loc_english.txt and loc_polish.txt and return flags."""
    flags: list[str] = []
    stt_ok = stt_item is not None and stt_item.get("status") == "ok"
    stt_words = int(stt_item.get("word_count", 0)) if stt_ok else 0

    en_nv, _ = is_non_verbal(loc_en)
    pl_nv, _ = is_non_verbal(loc_pl)

    if stt_ok and stt_words > 0 and (loc_en is None or loc_pl is None or pl_nv):
        flags.append("spoken_missing_in_subtitles")

    if stt_ok and loc_en and not en_nv:
        en_words = count_spoken_words(loc_en)
        if en_words > 0:
            if stt_words >= en_words + 3 and stt_words > en_words * 1.25:
                flags.append(f"stt_longer_than_loc_en(stt={stt_words},en={en_words})")
            elif en_words >= stt_words + 3 and en_words > stt_words * 1.25:
                flags.append(f"stt_shorter_than_loc_en(stt={stt_words},en={en_words})")

    if loc_en and loc_pl and loc_en.strip() == loc_pl.strip() and not pl_nv:
        flags.append("untranslated_pl")

    if stt_ok:
        detected_v3 = {
            e["v3_tag"]
            for e in (stt_item.get("audio_events") or [])
            if e.get("v3_tag") in KNOWN_V3_EVENT_TAGS
        }
        missing_tags = sorted(tag for tag in detected_v3 if tag not in text_tts)
        if missing_tags:
            flags.append(f"audio_events_missing_in_pl({','.join(missing_tags)})")

        pauses = stt_item.get("pauses") or []
        if pauses:
            max_pause = max(p["duration_s"] for p in pauses)
            flags.append(f"pauses_detected(count={len(pauses)},max={max_pause:.2f}s)")

    return flags


def build_merge_overrides(
    entries: list[tuple[str, str, str]],
    exact_voice_dir: str,
    stt_cache: dict[str, Any],
    stt_path: Path,
    en_subs: dict[str, str],
    pl_subs: dict[str, str],
    out_path: Path,
    work_dir: Path,
    force: bool,
) -> dict[str, Any]:
    """Generate comparison table and editable TTS override template."""
    existing_doc: dict[str, Any] = load_json(out_path, {})
    existing_items: dict[str, Any] = existing_doc.get("items", {}) if isinstance(existing_doc.get("items"), dict) else {}

    stt_items: dict[str, Any] = stt_cache.get("items", {})
    merged_items: dict[str, Any] = {}
    with_events = 0
    with_pauses = 0
    with_discrepancies = 0

    for _, _, fname in entries:
        stem = Path(fname).stem.upper()
        stt_item = stt_items.get(stem)
        loc_en = en_subs.get(stem)
        loc_pl = pl_subs.get(stem)

        prev_entry = existing_items.get(stem)
        default_tts = apply_phonetic_rules(loc_pl, use_v3_tags=True) if loc_pl else ""

        if isinstance(prev_entry, dict) and not force and prev_entry.get("text_tts") is not None:
            text_tts = str(prev_entry["text_tts"])
            skip_flag = bool(prev_entry.get("skip", False))
        else:
            text_tts = default_tts
            stt_has_words = bool(stt_item and stt_item.get("status") == "ok" and stt_item.get("word_count", 0) > 0)
            nv, _ = is_non_verbal(loc_pl if loc_pl is not None else loc_en)
            skip_flag = nv and not stt_has_words

        events = [e["v3_tag"] for e in (stt_item.get("audio_events") or [])] if stt_item else []
        pauses = (stt_item.get("pauses") or []) if stt_item else []
        discrepancies = detect_discrepancies(stt_item, loc_en, loc_pl, text_tts)

        if events:
            with_events += 1
        if pauses:
            with_pauses += 1
        if discrepancies:
            with_discrepancies += 1

        merged_item: dict[str, Any] = {
            "filename": fname,
            "duration_s": stt_item.get("duration_s") if stt_item else None,
            "stt_en": stt_item.get("text") if stt_item else None,
            "stt_en_annotated": stt_item.get("annotated_text") if stt_item else None,
            "loc_en": loc_en,
            "loc_pl": loc_pl,
            "detected_audio_events": events,
            "detected_pauses": pauses,
            "discrepancies": discrepancies,
            "needs_review": bool(discrepancies),
            "skip": skip_flag,
            "text_tts": text_tts,
        }
        if isinstance(prev_entry, dict) and not force and prev_entry.get("speed") is not None:
            merged_item["speed"] = prev_entry["speed"]
        merged_items[stem] = merged_item

    doc = {
        "voice": exact_voice_dir,
        "generated_at": now_iso(),
        "stt_cache": stt_path.relative_to(work_dir).as_posix() if stt_path.is_relative_to(work_dir) else str(stt_path),
        "summary": {
            "total_files": len(entries),
            "with_audio_events": with_events,
            "with_pauses": with_pauses,
            "with_discrepancies": with_discrepancies,
        },
        "items": merged_items,
    }
    save_json(out_path, doc)

    print(f"\n=== Merge Comparison ({exact_voice_dir}) -> {out_path} ===")
    for stem, item in merged_items.items():
        status_tag = "SKIP" if item["skip"] else ("REVIEW" if item["needs_review"] else "OK")
        print(f"[{status_tag}] {item['filename']} ({item['duration_s']}s)")
        print(f"  STT EN : {item['stt_en_annotated'] or '(brak STT)'}")
        print(f"  LOC EN : {item['loc_en'] or '(brak w loc_english.txt)'}")
        print(f"  LOC PL : {item['loc_pl'] or '(brak w loc_polish.txt)'}")
        print(f"  TTS PL : {item['text_tts'] or '(pusty)'}")
        if item["discrepancies"]:
            print(f"  FLAGS  : {', '.join(item['discrepancies'])}")
    print(
        f"Merge summary: files={len(entries)}, events={with_events}, "
        f"pauses={with_pauses}, discrepancies={with_discrepancies}"
    )
    return doc


def validate_speed(speed: float, context: str) -> float:
    """Validate ElevenLabs speed parameter is within API-supported range [0.7, 1.2]."""
    if not (0.7 <= speed <= 1.2):
        raise ValueError(
            f"Invalid speed {speed} ({context}): ElevenLabs requires 0.7 <= speed <= 1.2"
        )
    return speed


def load_overrides(path: Path) -> tuple[dict[str, str], set[str], dict[str, float]]:
    """Load either flat {STEM: text} or structured dub_work/overrides/<Voice>.json."""
    raw = load_json(path, {})
    if not isinstance(raw, dict):
        return {}, set(), {}

    text_map: dict[str, str] = {}
    skipped: set[str] = set()
    speed_map: dict[str, float] = {}

    if isinstance(raw.get("items"), dict):
        for stem, entry in raw["items"].items():
            key = stem.upper()
            if isinstance(entry, dict):
                if entry.get("skip"):
                    skipped.add(key)
                elif "text_tts" in entry and entry["text_tts"] is not None:
                    tts_val = str(entry["text_tts"])
                    if tts_val.strip() == "":
                        skipped.add(key)
                    else:
                        text_map[key] = tts_val
                if entry.get("speed") is not None:
                    speed_map[key] = validate_speed(
                        float(entry["speed"]), f"{path.name}:{key}"
                    )
            elif isinstance(entry, str):
                if entry.strip() == "":
                    skipped.add(key)
                else:
                    text_map[key] = entry
    else:
        for stem, val in raw.items():
            if isinstance(val, str):
                key = stem.upper()
                if val.strip() == "":
                    skipped.add(key)
                else:
                    text_map[key] = val

    return text_map, skipped, speed_map


DEFAULT_TTS_MODEL_ID = "eleven_v4_turbo"
DEFAULT_STABILITY = 0.5
DEFAULT_SIMILARITY_BOOST = 0.78


def _first_not_none(*values: Any) -> Any:
    for value in values:
        if value is not None:
            return value
    return None


def _find_voice_profile_key(profiles: dict[str, Any], voice_name: str) -> str | None:
    if voice_name in profiles:
        return voice_name
    target = voice_name.lower()
    for key in profiles:
        if key.lower() == target:
            return key
    return None


def _get_voice_profile(profiles: dict[str, Any], voice_name: str) -> dict[str, Any]:
    key = _find_voice_profile_key(profiles, voice_name)
    if key is None:
        return {}
    profile = profiles.get(key)
    return profile if isinstance(profile, dict) else {}


def _merge_cloned_profile(
    profiles: dict[str, Any],
    voice_name: str,
    voice_id: str,
    cloned_from: list[str],
    updated_at: str,
) -> None:
    """Merge cloned voice fields into an existing profile entry without wiping settings."""
    key = _find_voice_profile_key(profiles, voice_name) or voice_name
    existing = profiles.get(key)
    entry = dict(existing) if isinstance(existing, dict) else {}
    entry["voice_id"] = voice_id
    entry["cloned_from"] = cloned_from
    entry["updated_at"] = updated_at
    profiles[key] = entry


def resolve_voice_settings(
    profiles: dict[str, Any],
    voice_name: str,
    cli_model_id: str | None = None,
    cli_stability: float | None = None,
    cli_similarity_boost: float | None = None,
) -> tuple[str, float, float]:
    """Resolve (model_id, stability, similarity_boost): CLI > voice_profiles.json > defaults."""
    profile = _get_voice_profile(profiles, voice_name)
    top_settings = profile.get("voice_settings")
    if not isinstance(top_settings, dict):
        top_settings = {}
    sound_profile = profile.get("sound_profile")
    sound_tts = sound_profile.get("tts") if isinstance(sound_profile, dict) else {}
    if not isinstance(sound_tts, dict):
        sound_tts = {}
    nested_settings = sound_tts.get("voice_settings")
    if not isinstance(nested_settings, dict):
        nested_settings = {}

    model_id = str(
        _first_not_none(
            cli_model_id,
            top_settings.get("model_id"),
            sound_tts.get("model_id"),
            DEFAULT_TTS_MODEL_ID,
        )
    )
    stability = float(
        _first_not_none(
            cli_stability,
            top_settings.get("stability"),
            nested_settings.get("stability"),
            DEFAULT_STABILITY,
        )
    )
    similarity_boost = float(
        _first_not_none(
            cli_similarity_boost,
            top_settings.get("similarity_boost"),
            nested_settings.get("similarity_boost"),
            DEFAULT_SIMILARITY_BOOST,
        )
    )
    return model_id, stability, similarity_boost


def elevenlabs_tts(
    api_key: str,
    voice_id: str,
    text: str,
    out_mp3: Path,
    model_id: str = DEFAULT_TTS_MODEL_ID,
    stability: float = DEFAULT_STABILITY,
    similarity_boost: float = DEFAULT_SIMILARITY_BOOST,
    style: float = 0.0,
    speed: float | None = None,
) -> None:
    """Synthesize Polish speech via ElevenLabs POST /v1/text-to-speech/{voice_id}."""
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    voice_settings: dict[str, Any] = {
        "stability": stability,
        "similarity_boost": similarity_boost,
        "style": style,
        "use_speaker_boost": True,
    }
    if speed is not None:
        voice_settings["speed"] = speed
    body = json.dumps(
        {
            "text": text,
            "model_id": model_id,
            "language_code": "pl",
            "voice_settings": voice_settings,
        }
    ).encode("utf-8")
    out_mp3.write_bytes(
        urlopen_with_retry(
            url=f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format=mp3_44100_128",
            data=body,
            headers={
                "xi-api-key": api_key,
                "Content-Type": "application/json",
                "Accept": "audio/mpeg",
            },
            timeout=120,
        )
    )


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data: Any) -> None:
    atomic_write_json(path, data)


def build_raw_audio_index(raw_dir: Path) -> dict[str, Path]:
    """Index raw_dir once (O(N)), mapping uppercase stem -> first matching mp3/wav path."""
    if not raw_dir.exists():
        return {}
    index: dict[str, Path] = {}
    for p in sorted(raw_dir.iterdir()):
        if p.is_file() and p.suffix.lower() in (".mp3", ".wav"):
            index.setdefault(p.stem.upper(), p)
    return index


def find_raw_audio(
    raw_dir: Path, stem: str, index: dict[str, Path] | None = None
) -> Path | None:
    """Find a raw audio file (mp3/wav) matching stem case-insensitively."""
    if index is not None:
        return index.get(stem.upper())
    return build_raw_audio_index(raw_dir).get(stem.upper())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Batch Polish dubbing and KEX WAV conversion pipeline for Thief Remastered."
    )
    parser.add_argument("--voice", required=True, help="Voice folder name (e.g. Cutty, Keeper2, KEEPER1, Garrett)")
    parser.add_argument("--kpf", default=None, help="Source KPF path or 'ttm' for fms/thief-ttm.kpf (default: thief.kpf)")
    parser.add_argument("--ref-kpf", default=None, help="Reference KPF for clean cloning samples (default: mods/t1rsfx.kpf)")
    parser.add_argument(
        "--game-dir",
        type=Path,
        default=None,
        help="Game directory (default: auto-detect via THIEF_GAME_DIR / .env / Steam).",
    )
    parser.add_argument("--repo-dir", type=Path, default=REPO_DIR)
    parser.add_argument("--lang-dir", default="Polish", help="Target language subfolder under snd/<Voice>/ (default: Polish)")
    parser.add_argument("--voice-id", default=None, help="Explicit ElevenLabs voice_id (overrides voice_profiles.json)")
    parser.add_argument("--clone", action="store_true", help="Clone voice from reference samples if no voice_id is saved")
    parser.add_argument("--clone-only", action="store_true", help="Extract ref samples, clone voice into voice_profiles.json if missing, and exit")
    parser.add_argument("--clone-samples", type=int, default=5, help="Number of longest clean reference samples for cloning")
    parser.add_argument("--manifest-path", type=Path, default=None, help="Custom manifest JSON path (for safe parallel runs)")
    parser.add_argument(
        "--model-id",
        default=None,
        help=f"ElevenLabs TTS model (overrides voice_profiles.json; default: {DEFAULT_TTS_MODEL_ID})",
    )
    parser.add_argument(
        "--stability",
        type=float,
        default=None,
        help=f"ElevenLabs voice stability (overrides voice_profiles.json; default: {DEFAULT_STABILITY})",
    )
    parser.add_argument(
        "--similarity-boost",
        type=float,
        default=None,
        help=f"ElevenLabs similarity boost (overrides voice_profiles.json; default: {DEFAULT_SIMILARITY_BOOST})",
    )
    parser.add_argument("--speed", type=float, default=None, help="Optional ElevenLabs speech speed (0.7-1.2); per-item 'speed' in overrides takes precedence")
    parser.add_argument("--tts-prefix", default="", help="Optional prefix (e.g. '[szeptem]') prepended to text_tts")
    parser.add_argument("--files", default=None, help="Comma-separated list of file stems to process")
    parser.add_argument("--limit", type=int, default=None, help="Max number of files to process")
    parser.add_argument("--overrides", type=Path, default=None, help="JSON map {STEM: text} or structured dub_work/overrides/<Voice>.json")
    parser.add_argument("--stt", action="store_true", help="Run ElevenLabs STT (scribe_v3) with cache dub_work/stt/<Voice>.json")
    parser.add_argument("--stt-only", action="store_true", help="Extract WAVs, run STT, generate dub_work/overrides/<Voice>.json and exit")
    parser.add_argument("--prepare-merge", action="store_true", help="Generate/refresh dub_work/overrides/<Voice>.json from STT cache + loc files and exit")
    parser.add_argument("--stt-model-id", default="scribe_v3", help="ElevenLabs STT model (default: scribe_v3)")
    parser.add_argument("--stt-min-duration", type=float, default=0.0, help="Skip STT for WAVs shorter than N seconds (default: 0.0)")
    parser.add_argument("--allow-untranslated", action="store_true", help="Allow lines identical to loc_english.txt")
    parser.add_argument("--dry-run", action="store_true", help="Inspect and report plan without writing or calling API")
    parser.add_argument("--extract-only", action="store_true", help="Extract source/ref WAVs and write batch.json only")
    parser.add_argument("--postprocess-only", action="store_true", help="Post-process existing raw audio in dub_work/raw/<Voice>/")
    parser.add_argument("--no-deploy", action="store_true", help="Do not copy final WAVs into <game-dir>/local/snd/")
    parser.add_argument("--force", action="store_true", help="Re-process items already marked done in manifest / STT cache")
    args = parser.parse_args(argv)

    if args.speed is not None:
        try:
            validate_speed(args.speed, "--speed")
        except ValueError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

    if args.voice.lower() in NON_HUMAN_VOICES:
        print(f"SKIP: '{args.voice}' is in NON_HUMAN_VOICES (remains original EN/SFX).")
        return 0

    repo_dir: Path = args.repo_dir
    game_dir = resolve_game_dir(args.game_dir, repo_dir=repo_dir)
    work_dir = repo_dir / "dub_work"
    manifest_path = args.manifest_path if args.manifest_path else (work_dir / "manifest.json")
    profiles_path = work_dir / "voice_profiles.json"

    needs_game_kpf = args.kpf is None or args.kpf.lower() == "ttm"
    if game_dir is None and (needs_game_kpf or not args.no_deploy):
        print(missing_game_dir_message(), file=sys.stderr)
        return 2

    is_ttm = False
    if args.kpf is None:
        assert game_dir is not None
        kpf_path = game_dir / "thief.kpf"
    elif args.kpf.lower() == "ttm":
        assert game_dir is not None
        kpf_path = game_dir / "fms" / "thief-ttm.kpf"
        is_ttm = True
    else:
        kpf_path = Path(args.kpf)
        is_ttm = "ttm" in kpf_path.name.lower()

    ref_kpf_path = (
        Path(args.ref_kpf)
        if args.ref_kpf
        else (game_dir / "mods" / "t1rsfx.kpf" if game_dir is not None else None)
    )

    if not kpf_path.exists():
        print(f"ERROR: Source KPF not found: {kpf_path}", file=sys.stderr)
        return 2

    entries = list_voice_entries(kpf_path, args.voice, is_ttm=is_ttm)
    if not entries:
        print(f"ERROR: No WAV entries found for voice '{args.voice}' in {kpf_path}", file=sys.stderr)
        return 2

    exact_voice_dir = entries[0][1]
    if args.files:
        wanted = {s.strip().upper() for s in args.files.split(",") if s.strip()}
        entries = [e for e in entries if Path(e[2]).stem.upper() in wanted]

    pl_subs = parse_subtitles(repo_dir / "local" / "localization" / "loc_polish.txt")
    en_subs = parse_subtitles(repo_dir / "reference" / "loc_english.txt")
    overrides: dict[str, str] = {}
    override_skips: set[str] = set()
    override_speeds: dict[str, float] = {}
    if args.overrides:
        try:
            overrides, override_skips, override_speeds = load_overrides(args.overrides)
        except ValueError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

    glossary_keyterms = extract_glossary_keyterms(repo_dir / "GLOSSARY.md")
    ref_index = build_case_insensitive_index(ref_kpf_path)

    manifest: dict[str, Any] = load_json(
        manifest_path, {"total_chars_used": 0, "items": {}, "errors": []}
    )
    manifest.setdefault("items", {})
    manifest.setdefault("errors", [])
    manifest.setdefault("total_chars_used", 0)
    profiles: dict[str, Any] = load_json(profiles_path, {})
    model_id, stability, similarity_boost = resolve_voice_settings(
        profiles,
        exact_voice_dir,
        cli_model_id=args.model_id,
        cli_stability=args.stability,
        cli_similarity_boost=args.similarity_boost,
    )

    src_dir = work_dir / "src" / exact_voice_dir
    ref_dir = work_dir / "ref" / exact_voice_dir
    raw_dir = work_dir / "raw" / exact_voice_dir

    # Extract source & reference files (unless dry-run)
    ref_files: list[Path] = []
    if not args.dry_run:
        for archive_path, _, fname in entries:
            src_out = src_dir / fname
            if not src_out.exists():
                extract_file_from_kpf(kpf_path, archive_path, src_out)
            ref_match = ref_index.get(archive_path.lower())
            if ref_match:
                ref_out = ref_dir / fname
                if not ref_out.exists():
                    extract_file_from_kpf(ref_kpf_path, ref_match, ref_out)
                ref_files.append(ref_out)
            else:
                ref_files.append(src_out)

    api_key = load_api_key(repo_dir)

    if args.clone_only:
        voice_id = args.voice_id or _get_voice_profile(profiles, exact_voice_dir).get("voice_id")
        if voice_id:
            print(f"Voice '{exact_voice_dir}' already has voice_id={voice_id} in {profiles_path}")
            return 0
        if not api_key:
            print("ERROR: ELEVENLABS_API_KEY not found in environment or .env.", file=sys.stderr)
            return 2
        scored = []
        for rf in ref_files:
            try:
                dur = probe_audio(rf)["duration"]
                scored.append((dur, rf))
            except subprocess.CalledProcessError:
                pass
        scored.sort(key=lambda x: x[0], reverse=True)
        chosen = [rf for _, rf in scored[: args.clone_samples]]
        if not chosen:
            print("ERROR: No valid reference samples found for cloning.", file=sys.stderr)
            return 2
        print(f"Cloning '{exact_voice_dir}' from {len(chosen)} samples...")
        voice_id = elevenlabs_clone_voice(
            api_key,
            f"ThiefPL_{exact_voice_dir}",
            chosen,
            f"Cloned voice for Thief Remastered PL ({exact_voice_dir})",
        )
        _merge_cloned_profile(
            profiles,
            exact_voice_dir,
            voice_id,
            [c.name for c in chosen],
            now_iso(),
        )
        save_json(profiles_path, profiles)
        print(f"Cloned voice_id={voice_id} saved to {profiles_path}")
        return 0

    # Optional STT & Merge step
    stt_path = work_dir / "stt" / f"{exact_voice_dir}.json"
    merge_out_path = work_dir / "overrides" / f"{exact_voice_dir}.json"
    if (args.stt or args.stt_only) and not args.dry_run:
        try:
            stt_cache, stt_path = run_stt_step(
                entries=entries,
                exact_voice_dir=exact_voice_dir,
                src_dir=src_dir,
                ref_dir=ref_dir,
                work_dir=work_dir,
                api_key=api_key,
                stt_model_id=args.stt_model_id,
                min_duration=args.stt_min_duration,
                force=args.force,
            )
        except RuntimeError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 2

        build_merge_overrides(
            entries=entries,
            exact_voice_dir=exact_voice_dir,
            stt_cache=stt_cache,
            stt_path=stt_path,
            en_subs=en_subs,
            pl_subs=pl_subs,
            out_path=merge_out_path,
            work_dir=work_dir,
            force=args.force,
        )
        if args.stt_only:
            return 0
    elif args.prepare_merge and not args.dry_run:
        stt_cache = load_json(stt_path, {"voice": exact_voice_dir, "items": {}})
        build_merge_overrides(
            entries=entries,
            exact_voice_dir=exact_voice_dir,
            stt_cache=stt_cache,
            stt_path=stt_path,
            en_subs=en_subs,
            pl_subs=pl_subs,
            out_path=merge_out_path,
            work_dir=work_dir,
            force=args.force,
        )
        return 0

    # Compute target mean_volume from reference samples (or default -20.0 dB in dry-run)
    target_mean_db = -20.0
    if not args.dry_run and ref_files:
        sample_vols: list[float] = []
        for rf in ref_files[:10]:
            try:
                mean_db, _ = detect_volume(rf)
                sample_vols.append(mean_db)
            except (subprocess.CalledProcessError, ValueError) as exc:
                print(f"  [WARN] Skipping volume sample {rf.name}: {exc}", file=sys.stderr)
        if sample_vols:
            target_mean_db = round(statistics.median(sample_vols), 2)

    # Plan items
    planned: list[dict[str, Any]] = []
    total_chars = 0
    skipped_nv = 0
    skipped_untr = 0
    skipped_missing = 0
    already_done = 0

    for archive_path, vdir, fname in entries:
        stem = Path(fname).stem.upper()
        item_key = f"{kpf_path.name}:{vdir}/{fname}"
        existing = manifest["items"].get(item_key)
        if existing and existing.get("status") == "done" and not args.force:
            already_done += 1
            continue

        if stem in override_skips:
            skipped_nv += 1
            if not args.dry_run:
                manifest["items"][item_key] = {
                    "status": "skipped_override",
                    "source_path": archive_path,
                    "updated_at": now_iso(),
                }
            continue

        pl_text = overrides.get(stem, pl_subs.get(stem))
        en_text = en_subs.get(stem)

        nv, nv_reason = is_non_verbal(pl_text if pl_text is not None else en_text)
        if nv and stem not in overrides:
            skipped_nv += 1
            if not args.dry_run:
                manifest["items"][item_key] = {
                    "status": "skipped_non_verbal",
                    "reason": nv_reason,
                    "source_path": archive_path,
                    "updated_at": now_iso(),
                }
            continue

        if pl_text is None:
            skipped_missing += 1
            if not args.dry_run:
                manifest["items"][item_key] = {
                    "status": "skipped_missing_pl",
                    "source_path": archive_path,
                    "updated_at": now_iso(),
                }
            continue
        if (
            not args.allow_untranslated
            and stem not in overrides
            and en_text is not None
            and pl_text.strip() == en_text.strip()
        ):
            skipped_untr += 1
            if not args.dry_run:
                manifest["items"][item_key] = {
                    "status": "skipped_untranslated",
                    "source_path": archive_path,
                    "updated_at": now_iso(),
                }
            continue

        tts_text = apply_phonetic_rules(
            pl_text,
            use_v3_tags=(
                model_id.startswith("eleven_v3")
                or model_id.startswith("eleven_v4")
            ),
        )
        if args.tts_prefix:
            tts_text = f"{args.tts_prefix.strip()} {tts_text}".strip()
        total_chars += len(tts_text)

        if args.lang_dir and not is_ttm:
            target_rel = Path("snd") / vdir / args.lang_dir / fname
        else:
            target_rel = Path("snd") / vdir / fname

        planned.append(
            {
                "item_key": item_key,
                "archive_path": archive_path,
                "voice_dir": vdir,
                "filename": fname,
                "stem": stem,
                "target_rel": target_rel.as_posix(),
                "text_pl": pl_text,
                "text_tts": tts_text,
                "chars": len(tts_text),
                "speed": override_speeds.get(stem, args.speed),
            }
        )

    if args.limit is not None:
        planned = planned[: args.limit]
        total_chars = sum(p["chars"] for p in planned)

    print(
        f"Voice={exact_voice_dir} | Total={len(entries)} | AlreadyDone={already_done} | "
        f"NonVerbalSkip={skipped_nv} | UntranslatedSkip={skipped_untr} | "
        f"MissingPLSkip={skipped_missing} | "
        f"ToProcess={len(planned)} | EstChars={total_chars} | TargetMeanDB={target_mean_db} | "
        f"Model={model_id} | Stability={stability} | SimilarityBoost={similarity_boost}"
    )

    if args.dry_run:
        for p in planned[:10]:
            speed_info = f", speed={p['speed']}" if p.get("speed") is not None else ""
            print(f"  [PLAN] {p['filename']} ({p['chars']} chars{speed_info}): {p['text_tts']}")
        if len(planned) > 10:
            print(f"  ... and {len(planned) - 10} more")
        return 0

    if args.extract_only:
        batch_path = work_dir / f"batch_{exact_voice_dir}.json"
        save_json(
            batch_path,
            {
                "voice": exact_voice_dir,
                "generated_at": now_iso(),
                "target_mean_volume_db": target_mean_db,
                "glossary_keyterms": glossary_keyterms,
                "items": planned,
            },
        )
        save_json(manifest_path, manifest)
        print(f"Extracted {len(entries)} files and wrote batch plan to {batch_path}")
        return 0

    # Resolve voice_id if we will call ElevenLabs API
    voice_id = args.voice_id or _get_voice_profile(profiles, exact_voice_dir).get("voice_id")

    if not args.postprocess_only and planned:
        if not api_key:
            print(
                "ERROR: ELEVENLABS_API_KEY not found in environment or .env. "
                "Use --extract-only / --postprocess-only or set ELEVENLABS_API_KEY.",
                file=sys.stderr,
            )
            return 2

        if not voice_id:
            if not args.clone:
                print(
                    f"ERROR: No voice_id for '{exact_voice_dir}'. Pass --voice-id or --clone.",
                    file=sys.stderr,
                )
                return 2
            scored = []
            for rf in ref_files:
                try:
                    dur = probe_audio(rf)["duration"]
                    scored.append((dur, rf))
                except subprocess.CalledProcessError:
                    pass
            scored.sort(key=lambda x: x[0], reverse=True)
            chosen = [rf for _, rf in scored[: args.clone_samples]]
            if not chosen:
                print("ERROR: No valid reference samples found for cloning.", file=sys.stderr)
                return 2
            print(f"Cloning '{exact_voice_dir}' from {len(chosen)} samples...")
            voice_id = elevenlabs_clone_voice(
                api_key,
                f"ThiefPL_{exact_voice_dir}",
                chosen,
                f"Cloned voice for Thief Remastered PL ({exact_voice_dir})",
            )
            _merge_cloned_profile(
                profiles,
                exact_voice_dir,
                voice_id,
                [c.name for c in chosen],
                now_iso(),
            )
            save_json(profiles_path, profiles)
            print(f"Cloned voice_id={voice_id} saved to {profiles_path}")

    # Process planned items
    raw_index = build_raw_audio_index(raw_dir)
    processed_count = 0
    for item in planned:
        raw_path = find_raw_audio(raw_dir, item["stem"], index=raw_index)
        should_synthesize = not args.postprocess_only and (raw_path is None or args.force)
        if should_synthesize:
            assert api_key and voice_id
            raw_mp3 = raw_dir / f"{item['stem']}.mp3"
            try:
                elevenlabs_tts(
                    api_key=api_key,
                    voice_id=voice_id,
                    text=item["text_tts"],
                    out_mp3=raw_mp3,
                    model_id=model_id,
                    stability=stability,
                    similarity_boost=similarity_boost,
                    speed=item.get("speed"),
                )
                raw_path = raw_mp3
                raw_index[item["stem"].upper()] = raw_mp3
                manifest["total_chars_used"] = (
                    manifest.get("total_chars_used", 0) + item["chars"]
                )
            except urllib.error.HTTPError as exc:
                err_body = exc.read().decode("utf-8", errors="replace")
                msg = f"HTTP {exc.code}: {err_body}"
                manifest["items"][item["item_key"]] = {
                    "status": "error",
                    "error": msg,
                    "updated_at": now_iso(),
                }
                manifest.setdefault("errors", []).append(
                    {"item": item["item_key"], "error": msg, "at": now_iso()}
                )
                save_json(manifest_path, manifest)
                print(f"ERROR [{item['filename']}]: {msg}", file=sys.stderr)
                continue

        if raw_path is None:
            print(f"SKIP (no raw audio): {item['filename']}")
            continue

        repo_out = repo_dir / "local" / item["target_rel"]
        try:
            metrics = postprocess_audio(raw_path, repo_out, target_mean_db)
            if not args.no_deploy and game_dir is not None:
                game_out = game_dir / "local" / item["target_rel"]
                game_out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(repo_out, game_out)

            item_record: dict[str, Any] = {
                "status": "done",
                "source_path": item["archive_path"],
                "target_rel_path": item["target_rel"],
                "voice_id": voice_id or "external_mcp",
                "model_id": model_id,
                "text_pl": item["text_pl"],
                "text_tts": item["text_tts"],
                "chars_used": item["chars"],
                "ref_mean_volume_db": target_mean_db,
                **metrics,
                "updated_at": now_iso(),
            }
            if item.get("speed") is not None:
                item_record["speed"] = item["speed"]
            manifest["items"][item["item_key"]] = item_record
            save_json(manifest_path, manifest)
            processed_count += 1
            print(
                f"  [OK] {item['filename']} -> {item['target_rel']} "
                f"({metrics['duration_s']}s, mean={metrics['out_mean_volume_db']}dB, gain={metrics['gain_db']}dB)"
            )
        except Exception as exc:
            msg = str(exc)
            manifest["items"][item["item_key"]] = {
                "status": "error",
                "error": msg,
                "updated_at": now_iso(),
            }
            manifest.setdefault("errors", []).append(
                {"item": item["item_key"], "error": msg, "at": now_iso()}
            )
            save_json(manifest_path, manifest)
            print(f"ERROR postprocessing [{item['filename']}]: {msg}", file=sys.stderr)

    save_json(manifest_path, manifest)
    print(f"Finished: processed {processed_count}/{len(planned)} items. Manifest: {manifest_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
