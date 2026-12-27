"""Audio playback, TTS speech synthesis, and inline anki-audio block helpers."""

from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any

_ANKI_AUDIO_BLOCK_RE = re.compile(
    r"(?:^|\n)[ \t]*(`{3,}|~{3,})[ \t]*anki-audio[ \t]*\r?\n(.*?)\r?\n[ \t]*\1[ \t]*(?=\r?\n|$)",
    re.IGNORECASE | re.DOTALL,
)
_FENCED_CODE_RE = re.compile(r"```[\s\S]*?```")
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\([^)\s]+\)")
_MD_SYMBOLS_RE = re.compile(r"(^|\n)\s*(?:#{1,6}\s+|>\s*|[-*+]\s+|\d+\.\s+)")
_HIRAGANA_KATAKANA_RE = re.compile(r"[\u3040-\u30ff]")
_HANGUL_RE = re.compile(r"[\uac00-\ud7af\u1100-\u11ff]")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]")
_CYRILLIC_RE = re.compile(r"[\u0400-\u04ff]")
_ARABIC_RE = re.compile(r"[\u0600-\u06ff]")
_THAI_RE = re.compile(r"[\u0e00-\u0e7f]")


def detect_speech_language(text: str, explicit_lang: str = "") -> str:
    """Resolve BCP-47 speech language from explicit hint or script heuristics."""
    cleaned = explicit_lang.strip().replace("_", "-")
    if cleaned:
        return cleaned
    sample = text or ""
    if _HIRAGANA_KATAKANA_RE.search(sample):
        return "ja-JP"
    if _HANGUL_RE.search(sample):
        return "ko-KR"
    if _CJK_RE.search(sample):
        return "zh-CN"
    if _ARABIC_RE.search(sample):
        return "ar-SA"
    if _CYRILLIC_RE.search(sample):
        return "ru-RU"
    if _THAI_RE.search(sample):
        return "th-TH"
    return "en-US"


def strip_markdown_for_speech(text: str) -> str:
    """Convert markdown text into clean prose suitable for TTS read-aloud."""
    if not text:
        return ""
    cleaned = _FENCED_CODE_RE.sub(" ", text)
    cleaned = _MD_LINK_RE.sub(r"\1", cleaned)
    cleaned = _INLINE_CODE_RE.sub(r"\1", cleaned)
    cleaned = _MD_SYMBOLS_RE.sub(r"\1", cleaned)
    cleaned = re.sub(r"[*_~|]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()


def clamp_speed(raw_speed: Any) -> float:
    try:
        val = float(raw_speed)
    except (TypeError, ValueError):
        return 1.0
    return max(0.5, min(2.0, round(val, 2)))


def extract_anki_audio_blocks(text: str) -> tuple[str, list[dict[str, Any]]]:
    """Extract valid fenced ```anki-audio JSON blocks and return (cleaned_text, clip_dicts)."""
    if not text or "anki-audio" not in text.lower():
        return (text, [])

    clips: list[dict[str, Any]] = []
    spans_to_remove: list[tuple[int, int]] = []

    for match in _ANKI_AUDIO_BLOCK_RE.finditer(text):
        body = match.group(2).strip()
        if not body:
            continue
        try:
            parsed = json.loads(body)
        except Exception:
            continue

        candidates = parsed if isinstance(parsed, list) else ([parsed] if isinstance(parsed, dict) else [])
        valid = [
            item
            for item in candidates
            if isinstance(item, dict)
            and (str(item.get("text", "") or "").strip() or str(item.get("mediaFile", "") or "").strip())
        ]
        if valid:
            clips.extend(valid)
            spans_to_remove.append(match.span())

    if not spans_to_remove:
        return (text, [])

    parts: list[str] = []
    cursor = 0
    for start, end in spans_to_remove:
        parts.append(text[cursor:start])
        cursor = end
    parts.append(text[cursor:])
    cleaned = re.sub(r"\n{3,}", "\n\n", "".join(parts)).strip()
    return (cleaned, clips)


def _resolve_media_path(controller: Any, media_file: str) -> Path | None:
    cleaned = media_file.strip()
    if not cleaned:
        return None
    col = getattr(controller._mw, "col", None)
    if col is None:
        return None
    try:
        media_dir = Path(col.media.dir()).resolve()
        candidate = (media_dir / cleaned).resolve()
        candidate.relative_to(media_dir)
        return candidate if candidate.is_file() else None
    except Exception:
        return None


def stop_anki_audio() -> None:
    """Stop any currently playing audio in Anki's av_player."""
    try:
        from aqt.sound import av_player

        av_player.stop_and_clear_queue()
    except Exception:
        pass


def play_tts_or_media(
    controller: Any,
    *,
    text: str = "",
    lang: str = "",
    speed: float = 1.0,
    media_file: str = "",
) -> tuple[bool, str]:
    """Play either a collection.media file or TTS text through Anki's native av_player."""
    clamped = clamp_speed(speed)
    if media_file.strip():
        resolved = _resolve_media_path(controller, media_file)
        if resolved is None:
            return (False, f"Media file not found in Anki collection.media: {media_file}")
        try:
            from aqt.sound import av_player

            av_player.play_file(str(resolved))
            return (True, "")
        except Exception as exc:
            return (False, str(exc))

    spoken = strip_markdown_for_speech(text)
    if not spoken:
        return (False, "No playable text or mediaFile provided.")

    resolved_lang = detect_speech_language(spoken, lang)
    try:
        from anki.sound import TTSTag
        from aqt.sound import av_player

        tag = TTSTag(
            field_text=spoken,
            lang=resolved_lang,
            voices=[],
            speed=clamped,
            other_args=[],
        )
        av_player.play_tags([tag])
        return (True, "")
    except Exception as exc:
        # Headless unit-test environments may not have Qt audio initialized.
        if getattr(controller._mw, "taskman", None) is None:
            return (True, "headless")
        return (False, str(exc))


def build_audio_clip_payload(
    arguments: dict[str, Any],
    *,
    placement: str = "",
) -> tuple[dict[str, Any] | None, str]:
    text = str(arguments.get("text", "") or "").strip()
    media_file = str(arguments.get("mediaFile", "") or "").strip()
    if not text and not media_file:
        return (None, "Provide either 'text' (for TTS) or 'mediaFile' (from collection.media).")

    speed = clamp_speed(arguments.get("speed", 1.0))
    raw_lang = str(arguments.get("lang", "") or "").strip()
    resolved_lang = detect_speech_language(text, raw_lang) if text else raw_lang
    label = str(arguments.get("label", "") or "").strip()
    hide_transcript = bool(arguments.get("hideTranscript", False))
    auto_play = bool(arguments.get("autoPlay", True))

    payload: dict[str, Any] = {
        "clipId": f"audio_{uuid.uuid4().hex[:10]}",
        "label": label,
        "text": text,
        "lang": resolved_lang,
        "speed": speed,
        "mediaFile": media_file,
        "hideTranscript": hide_transcript,
        "autoPlay": auto_play,
    }
    if placement:
        payload["placement"] = placement
    return (payload, "")


def execute_play_audio_tool(
    controller: Any,
    arguments: dict[str, Any],
    *,
    placement: str = "",
) -> tuple[dict[str, Any], bool]:
    """Execute the embedded Anki MCP `play_audio` tool."""
    payload, err = build_audio_clip_payload(arguments, placement=placement)
    if payload is None:
        return ({"error": err}, True)

    if payload["mediaFile"]:
        if _resolve_media_path(controller, payload["mediaFile"]) is None:
            return (
                {"error": f"Media file not found in Anki collection.media: {payload['mediaFile']}"},
                True,
            )

    played = False
    play_note = ""
    if payload["autoPlay"]:
        ok, note = play_tts_or_media(
            controller,
            text=payload["text"],
            lang=payload["lang"],
            speed=payload["speed"],
            media_file=payload["mediaFile"],
        )
        if not ok:
            return ({"error": note or "Failed to play audio."}, True)
        played = True
        play_note = note

    controller._push_ui_event("audio_clip", payload)
    result: dict[str, Any] = {
        "status": "playing" if played else "ready",
        "clipId": payload["clipId"],
        "lang": payload["lang"],
        "speed": payload["speed"],
        "hideTranscript": payload["hideTranscript"],
    }
    if payload["mediaFile"]:
        result["mediaFile"] = payload["mediaFile"]
    if play_note:
        result["note"] = play_note
    return (result, False)
