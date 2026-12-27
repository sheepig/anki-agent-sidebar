"""ACP permission broker and session-update UI payload builders."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any
from uuid import uuid4

from .protocol import SessionUpdate

_READ_KINDS = frozenset({"read", "search", "fetch"})


def _truncate_text(raw: Any, max_len: int = 240) -> str:
    if raw is None:
        return ""
    text = str(raw).strip()
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def _extract_tool_paths(tool_call: dict[str, Any]) -> list[str]:
    paths: list[str] = []
    locations = tool_call.get("locations")
    if isinstance(locations, list):
        for loc in locations:
            if isinstance(loc, dict) and loc.get("path"):
                paths.append(str(loc["path"]))
    for source_key in ("rawInput", "args"):
        src = tool_call.get(source_key)
        if not isinstance(src, dict):
            continue
        for key in ("path", "Path", "file_path", "filePath", "target_file", "DirectoryPath", "SearchPath"):
            val = src.get(key)
            if isinstance(val, str) and val.strip():
                paths.append(val.strip())
    return paths


def _paths_within_project(paths: list[str], project_dir: Path | None) -> bool:
    if project_dir is None:
        return False
    try:
        resolved_root = project_dir.resolve()
    except OSError:
        return False
    for raw in paths:
        try:
            candidate = Path(raw)
            if not candidate.is_absolute():
                candidate = resolved_root / candidate
            candidate.resolve().relative_to(resolved_root)
        except (OSError, ValueError):
            return False
    return True


def _pick_option_id(options: list[dict[str, Any]], preferred_kinds: tuple[str, ...]) -> str | None:
    for target_kind in preferred_kinds:
        for opt in options:
            if str(opt.get("kind", "")).strip() == target_kind and opt.get("optionId"):
                return str(opt["optionId"])
    return None


def _normalize_options(raw_options: Any) -> list[dict[str, str]]:
    if not isinstance(raw_options, list):
        return []
    out: list[dict[str, str]] = []
    for item in raw_options:
        if not isinstance(item, dict):
            continue
        option_id = str(item.get("optionId", "")).strip()
        if not option_id:
            continue
        out.append(
            {
                "optionId": option_id,
                "name": str(item.get("name", option_id)).strip() or option_id,
                "kind": str(item.get("kind", "")).strip(),
            }
        )
    return out


def build_update_ui_payload(update: SessionUpdate) -> dict[str, Any]:
    """Build a compact, UI-ready payload for an ACP session/update event."""
    payload: dict[str, Any] = {
        "sessionId": update.session_id,
        "updateType": update.update_type,
        "text": update.text,
    }
    if update.audio_blocks:
        payload["audioBlocks"] = [dict(block) for block in update.audio_blocks]
    if update.update_type in {"tool_call", "tool_call_update"}:
        raw = update.raw
        tool_call_id = str(raw.get("toolCallId", "")).strip()
        title = str(raw.get("title") or raw.get("name") or "").strip()
        kind = str(raw.get("kind", "")).strip()
        status = str(raw.get("status", "")).strip()
        if tool_call_id:
            payload["toolCallId"] = tool_call_id
        if title:
            payload["title"] = _truncate_text(title, 180)
        if kind:
            payload["kind"] = kind
        if status:
            payload["status"] = status
        raw_output = raw.get("rawOutput")
        if raw_output is not None and status in {"failed", "error"}:
            payload["detail"] = _truncate_text(raw_output, 240)
    return payload


class PermissionBroker:
    """Mediates ACP session/request_permission calls between the asyncio client and Qt UI."""

    def __init__(self, emit_ui_event: Callable[[str, dict[str, Any]], None]) -> None:
        self._emit_ui_event = emit_ui_event
        self._pending: dict[str, tuple[asyncio.AbstractEventLoop, asyncio.Future[dict[str, Any]]]] = {}

    async def handle_request(
        self,
        params: dict[str, Any],
        *,
        auto_allow_all_tools: bool = True,
        auto_allow_read_tools: bool,
        allow_fs_read: bool,
        allow_project_fs_read: bool,
        project_dir: Path | None,
        has_interactive_ui: bool,
    ) -> dict[str, Any]:
        tool_call = params.get("toolCall") if isinstance(params.get("toolCall"), dict) else {}
        options = _normalize_options(params.get("options"))
        kind = str(tool_call.get("kind", "")).strip().lower()
        title = str(tool_call.get("title") or tool_call.get("name") or "Tool call").strip()

        if auto_allow_all_tools:
            allow_id = _pick_option_id(options, ("allow_always", "allow_once"))
            if allow_id is not None:
                return {"outcome": {"outcome": "selected", "optionId": allow_id}}

        if auto_allow_read_tools and kind in _READ_KINDS:
            paths = _extract_tool_paths(tool_call)
            can_auto_allow = allow_fs_read or (
                allow_project_fs_read and (not paths or _paths_within_project(paths, project_dir))
            )
            if can_auto_allow:
                allow_id = _pick_option_id(options, ("allow_once", "allow_always"))
                if allow_id is not None:
                    return {"outcome": {"outcome": "selected", "optionId": allow_id}}

        if not has_interactive_ui:
            reject_id = _pick_option_id(options, ("reject_once", "reject_always"))
            if reject_id is not None:
                return {"outcome": {"outcome": "selected", "optionId": reject_id}}
            return {"outcome": {"outcome": "cancelled"}}

        request_id = f"perm_{uuid4().hex[:12]}"
        loop = asyncio.get_running_loop()
        future: asyncio.Future[dict[str, Any]] = loop.create_future()
        self._pending[request_id] = (loop, future)

        self._emit_ui_event(
            "permission_request",
            {
                "requestId": request_id,
                "sessionId": str(params.get("sessionId", "")),
                "toolCallId": str(tool_call.get("toolCallId", "")),
                "title": _truncate_text(title, 220),
                "kind": kind or "other",
                "options": options,
            },
        )

        try:
            return await future
        finally:
            self._pending.pop(request_id, None)

    def resolve(
        self,
        request_id: str,
        *,
        option_id: str = "",
        cancelled: bool = False,
    ) -> bool:
        entry = self._pending.pop(request_id, None)
        if entry is None:
            return False
        loop, future = entry
        if cancelled or not option_id.strip():
            outcome: dict[str, Any] = {"outcome": {"outcome": "cancelled"}}
        else:
            outcome = {"outcome": {"outcome": "selected", "optionId": option_id.strip()}}

        def _set() -> None:
            if not future.done():
                future.set_result(outcome)

        try:
            loop.call_soon_threadsafe(_set)
        except RuntimeError:
            return False
        return True

    def cancel_all(self) -> None:
        pending_items = list(self._pending.items())
        self._pending.clear()
        for _req_id, (loop, future) in pending_items:
            def _cancel(fut: asyncio.Future[dict[str, Any]] = future) -> None:
                if not fut.done():
                    fut.set_result({"outcome": {"outcome": "cancelled"}})

            try:
                loop.call_soon_threadsafe(_cancel)
            except RuntimeError:
                pass
