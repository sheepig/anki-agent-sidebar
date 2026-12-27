"""Pure-Python JSON-RPC 2.0 wire helpers for Agent Client Protocol (ACP)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

ACP_PROTOCOL_VERSION = 1


@dataclass(slots=True)
class JsonRpcError(Exception):
    code: int
    message: str
    data: Any = None

    def __str__(self) -> str:
        return f"JSON-RPC error {self.code}: {self.message}"


@dataclass(slots=True)
class SessionUpdate:
    session_id: str
    update_type: str
    text: str = ""
    audio_blocks: list[dict[str, str]] = field(default_factory=list)
    raw: dict[str, Any] = field(default_factory=dict)


def build_request(request_id: int | str, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    msg: dict[str, Any] = {
        "jsonrpc": "2.0",
        "id": request_id,
        "method": method,
    }
    if params is not None:
        msg["params"] = params
    return msg


def build_notification(method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    msg: dict[str, Any] = {
        "jsonrpc": "2.0",
        "method": method,
    }
    if params is not None:
        msg["params"] = params
    return msg


def build_response(request_id: int | str, result: Any) -> dict[str, Any]:
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "result": result,
    }


def build_error_response(request_id: int | str, code: int, message: str, data: Any = None) -> dict[str, Any]:
    err: dict[str, Any] = {"code": code, "message": message}
    if data is not None:
        err["data"] = data
    return {
        "jsonrpc": "2.0",
        "id": request_id,
        "error": err,
    }


def encode_message(payload: dict[str, Any]) -> bytes:
    """Serialize a JSON-RPC payload as a single newline-delimited UTF-8 line."""
    return (json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")


def decode_message(line: bytes | str) -> dict[str, Any]:
    text = line.decode("utf-8") if isinstance(line, bytes) else line
    parsed = json.loads(text)
    if not isinstance(parsed, dict):
        raise ValueError("ACP JSON-RPC message must be a JSON object")
    return parsed


def _extract_text_from_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, dict):
        if content.get("type") == "text" or "text" in content:
            return str(content.get("text", ""))
        return ""
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict) and (item.get("type") == "text" or "text" in item):
                parts.append(str(item.get("text", "")))
        return "".join(parts)
    return ""


def _extract_audio_from_content(content: Any) -> list[dict[str, str]]:
    """Extract ACP ContentBlock audio payloads ({mimeType, data}) from content."""
    items = content if isinstance(content, list) else ([content] if isinstance(content, dict) else [])
    audio: list[dict[str, str]] = []
    for item in items:
        if not isinstance(item, dict) or item.get("type") != "audio":
            continue
        data = str(item.get("data", "") or "").strip()
        if not data:
            continue
        mime = str(item.get("mimeType") or item.get("mime_type") or "audio/wav").strip()
        audio.append({"mimeType": mime or "audio/wav", "data": data})
    return audio


def extract_prompt_result_audio(result: Any) -> list[dict[str, str]]:
    """Extract fallback audio content blocks if returned inside session/prompt result."""
    if not isinstance(result, dict):
        return []
    for key in ("content", "message", "output"):
        if key not in result:
            continue
        val = result[key]
        blocks = _extract_audio_from_content(val["content"] if isinstance(val, dict) and "content" in val else val)
        if blocks:
            return blocks
    return []


def extract_prompt_result_text(result: Any) -> str:
    """Extract fallback reply text if an ACP adapter returns text inside session/prompt result."""
    if not isinstance(result, dict):
        return ""
    for key in ("content", "message", "output"):
        if key in result:
            val = result[key]
            if isinstance(val, dict) and "content" in val:
                text = _extract_text_from_content(val["content"])
            else:
                text = _extract_text_from_content(val)
            if text.strip():
                return text
    for key in ("text", "reply"):
        val = result.get(key)
        if isinstance(val, str) and val.strip():
            return val
    return ""


def parse_session_update(params: dict[str, Any]) -> SessionUpdate:
    session_id = str(params.get("sessionId", ""))
    update = params.get("update")
    if not isinstance(update, dict):
        return SessionUpdate(session_id=session_id, update_type="unknown", raw=params)

    update_type = str(update.get("sessionUpdate", "unknown"))
    content = update.get("content")
    text = _extract_text_from_content(content)
    audio_blocks = _extract_audio_from_content(content)
    if not text:
        for key in ("text", "delta"):
            val = update.get(key)
            if isinstance(val, str) and val:
                text = val
                break

    return SessionUpdate(
        session_id=session_id,
        update_type=update_type,
        text=text,
        audio_blocks=audio_blocks,
        raw=update,
    )
