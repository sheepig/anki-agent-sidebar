"""Thread-safe coalescing buffer for high-frequency ACP streaming text chunks."""

from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

_COALESCABLE_UPDATE_TYPES = frozenset({"agent_message_chunk", "agent_thought_chunk"})
DEFAULT_FLUSH_INTERVAL_MS = 40


class StreamUpdateCoalescer:
    """Coalesces consecutive message/thought chunks to reduce Qt/WebView eval overhead."""

    def __init__(
        self,
        emit: Callable[[dict[str, Any]], None],
        *,
        flush_interval_ms: int = DEFAULT_FLUSH_INTERVAL_MS,
    ) -> None:
        self._emit = emit
        self._interval_s = max(0.0, flush_interval_ms / 1000.0)
        self._lock = threading.Lock()
        self._buf_session_id = ""
        self._buf_update_type = ""
        self._buf_chunks: list[str] = []
        self._timer: threading.Timer | None = None

    def _cancel_timer_locked(self) -> None:
        timer = self._timer
        self._timer = None
        if timer is not None:
            timer.cancel()

    def _pop_buffered_locked(self) -> dict[str, Any] | None:
        self._cancel_timer_locked()
        if not self._buf_chunks:
            return None
        merged = {
            "sessionId": self._buf_session_id,
            "updateType": self._buf_update_type,
            "text": "".join(self._buf_chunks),
        }
        self._buf_session_id = ""
        self._buf_update_type = ""
        self._buf_chunks = []
        return merged

    def _schedule_timer_locked(self) -> None:
        if self._timer is not None:
            return
        timer = threading.Timer(self._interval_s, self.flush)
        timer.daemon = True
        self._timer = timer
        timer.start()

    def push(self, payload: dict[str, Any]) -> None:
        if self._interval_s <= 0.0:
            self._emit(payload)
            return

        update_type = str(payload.get("updateType", ""))
        text = payload.get("text")
        is_coalescable = (
            update_type in _COALESCABLE_UPDATE_TYPES
            and isinstance(text, str)
            and bool(text)
            and not payload.get("audioBlocks")
        )

        to_emit: list[dict[str, Any]] = []
        with self._lock:
            if is_coalescable:
                session_id = str(payload.get("sessionId", ""))
                if (
                    self._buf_chunks
                    and self._buf_session_id == session_id
                    and self._buf_update_type == update_type
                ):
                    self._buf_chunks.append(text)
                else:
                    flushed = self._pop_buffered_locked()
                    if flushed is not None:
                        to_emit.append(flushed)
                    self._buf_session_id = session_id
                    self._buf_update_type = update_type
                    self._buf_chunks = [text]
                    self._schedule_timer_locked()
            else:
                flushed = self._pop_buffered_locked()
                if flushed is not None:
                    to_emit.append(flushed)
                to_emit.append(payload)

        for item in to_emit:
            self._emit(item)

    def flush(self) -> None:
        with self._lock:
            flushed = self._pop_buffered_locked()
        if flushed is not None:
            self._emit(flushed)

    def clear(self) -> None:
        with self._lock:
            self._cancel_timer_locked()
            self._buf_session_id = ""
            self._buf_update_type = ""
            self._buf_chunks = []
