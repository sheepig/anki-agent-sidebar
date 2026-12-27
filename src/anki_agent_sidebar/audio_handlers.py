"""Voice input (ACP audio prompt blocks + Anki recorder fallback) and audio playback handlers."""

from __future__ import annotations

import base64
import tempfile
import time
from pathlib import Path
from typing import Any

from .mcp.audio_tools import (
    clamp_speed,
    execute_play_audio_tool,
    play_tts_or_media,
    stop_anki_audio,
)

AUDIO_ACTIONS = frozenset(
    {
        "play_audio",
        "stop_audio",
        "start_audio_record",
        "stop_audio_record",
        "cancel_audio_record",
    }
)

MAX_AUDIO_BYTES = 10 * 1024 * 1024  # 10 MiB raw audio cap


def validate_audio_attachment(raw: Any) -> tuple[dict[str, Any] | None, str]:
    """Validate an incoming base64 audio attachment from the sidebar UI."""
    if raw is None:
        return (None, "")
    if not isinstance(raw, dict):
        return (None, "Invalid audio payload.")
    data = str(raw.get("data", "") or "").strip()
    if not data:
        return (None, "Audio data is empty.")
    mime_type = str(raw.get("mimeType") or "audio/wav").strip().lower()
    if not mime_type.startswith("audio/"):
        return (None, f"Unsupported audio MIME type: {mime_type}")
    try:
        decoded = base64.b64decode(data, validate=True)
    except Exception:
        return (None, "Invalid base64 audio payload.")
    if not decoded:
        return (None, "Audio recording is empty.")
    if len(decoded) > MAX_AUDIO_BYTES:
        return (None, "Audio recording exceeds the 10 MB limit.")
    duration_ms = raw.get("durationMs")
    clean_duration = int(duration_ms) if isinstance(duration_ms, (int, float)) and duration_ms >= 0 else 0
    return (
        {
            "data": data,
            "mimeType": mime_type,
            "durationMs": clean_duration,
            "byteLength": len(decoded),
        },
        "",
    )


def build_prompt_blocks(
    prompt_text: str,
    audio_attachment: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """Build ACP session/prompt content blocks from text and optional audio attachment."""
    blocks: list[dict[str, Any]] = []
    if prompt_text.strip():
        blocks.append({"type": "text", "text": prompt_text})
    if audio_attachment is not None:
        blocks.append(
            {
                "type": "audio",
                "mimeType": str(audio_attachment["mimeType"]),
                "data": str(audio_attachment["data"]),
            }
        )
    return blocks


def get_agent_capabilities_ui(controller: Any, agent_id: str) -> dict[str, Any]:
    """Return ACP prompt capability flags for the active client (if initialized)."""
    client = getattr(controller, "_client", None)
    active_client_agent = getattr(controller, "_active_client_agent_id", None)
    if (
        client is not None
        and client.is_running
        and active_client_agent == agent_id
    ):
        return {
            "checked": True,
            "audioInput": bool(client.supports_audio_input),
            "imageInput": bool(client.supports_image_input),
        }
    return {
        "checked": False,
        "audioInput": False,
        "imageInput": False,
    }


def apply_inline_audio_clips(
    controller: Any,
    clips: list[dict[str, Any]],
) -> list[tuple[dict[str, Any], bool]]:
    """Process single-turn inline ```anki-audio blocks on the Qt main thread."""

    def _run_on_main() -> list[tuple[dict[str, Any], bool]]:
        return [
            execute_play_audio_tool(controller, clip, placement="after")
            for clip in clips
        ]

    return controller._call_on_main_sync(_run_on_main)


def _cleanup_native_recorder(controller: Any) -> None:
    rec = getattr(controller, "_native_recorder", None)
    controller._native_recorder = None
    rec_path = getattr(controller, "_native_record_path", None)
    controller._native_record_path = None
    controller._native_record_started_at = 0.0
    if rec is not None:
        try:
            rec.stop()
        except Exception:
            pass
    if isinstance(rec_path, Path):
        try:
            rec_path.unlink(missing_ok=True)
        except OSError:
            pass


def shutdown_audio(controller: Any) -> None:
    """Stop active playback and native voice recorder cleanly on profile close."""
    stop_anki_audio()
    _cleanup_native_recorder(controller)


def _start_native_record(controller: Any) -> None:
    _cleanup_native_recorder(controller)
    try:
        from aqt.sound import NativeMacRecorder, QtAudioInputRecorder, is_mac

        tmp = Path(tempfile.gettempdir()) / f"anki_sidebar_rec_{int(time.time() * 1000)}.wav"
        recorder = NativeMacRecorder() if is_mac else QtAudioInputRecorder()
        recorder.file = str(tmp)
        recorder.start()
        controller._native_recorder = recorder
        controller._native_record_path = tmp
        controller._native_record_started_at = time.monotonic()
        controller._push_ui_event("audio_record_state", {"recording": True})
    except Exception as exc:
        _cleanup_native_recorder(controller)
        controller._push_ui_event("audio_record_state", {"recording": False, "error": str(exc)})


def _stop_native_record(controller: Any, *, send_result: bool) -> None:
    rec = getattr(controller, "_native_recorder", None)
    rec_path = getattr(controller, "_native_record_path", None)
    started_at = float(getattr(controller, "_native_record_started_at", 0.0) or 0.0)
    controller._native_recorder = None
    controller._native_record_path = None
    controller._native_record_started_at = 0.0

    if rec is None:
        controller._push_ui_event("audio_record_state", {"recording": False})
        return

    try:
        rec.stop()
    except Exception as exc:
        if isinstance(rec_path, Path):
            rec_path.unlink(missing_ok=True)
        controller._push_ui_event("audio_record_state", {"recording": False, "error": str(exc)})
        return

    duration_ms = int(max(0.0, (time.monotonic() - started_at) * 1000)) if started_at else 0
    try:
        if send_result and isinstance(rec_path, Path) and rec_path.is_file():
            raw = rec_path.read_bytes()
            if raw and len(raw) <= MAX_AUDIO_BYTES:
                b64 = base64.b64encode(raw).decode("ascii")
                controller._push_ui_event(
                    "audio_recorded",
                    {
                        "data": b64,
                        "mimeType": "audio/wav",
                        "durationMs": duration_ms,
                    },
                )
    finally:
        if isinstance(rec_path, Path):
            rec_path.unlink(missing_ok=True)
        controller._push_ui_event("audio_record_state", {"recording": False})


def handle_audio_command(controller: Any, message: dict[str, Any]) -> bool:
    """Handle sidebar audio playback and native voice recorder commands."""
    action = str(message.get("action", "") or "")
    if action not in AUDIO_ACTIONS:
        return False

    if action == "play_audio":
        clip_id = str(message.get("clipId", "") or "").strip()
        text = str(message.get("text", "") or "")
        lang = str(message.get("lang", "") or "")
        speed = clamp_speed(message.get("speed", 1.0))
        media_file = str(message.get("mediaFile", "") or "")
        ok, err = play_tts_or_media(
            controller,
            text=text,
            lang=lang,
            speed=speed,
            media_file=media_file,
        )
        controller._push_ui_event(
            "audio_playback_state",
            {
                "clipId": clip_id,
                "playing": ok,
                "error": "" if ok else err,
            },
        )
        return True

    if action == "stop_audio":
        stop_anki_audio()
        controller._push_ui_event("audio_playback_state", {"clipId": "", "playing": False})
        return True

    if action == "start_audio_record":
        _start_native_record(controller)
        return True

    if action == "stop_audio_record":
        _stop_native_record(controller, send_result=True)
        return True

    if action == "cancel_audio_record":
        _stop_native_record(controller, send_result=False)
        return True

    return False
