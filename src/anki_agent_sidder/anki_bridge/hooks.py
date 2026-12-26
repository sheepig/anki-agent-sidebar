"""Anki gui_hooks registration and lifecycle cleanup."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


class AnkiHookRegistry:
    """Tracks registered aqt.gui_hooks callbacks so they can be cleanly unregistered."""

    def __init__(self) -> None:
        self._registered: list[tuple[Any, Callable[..., Any]]] = []

    def register(self, hook: Any, callback: Callable[..., Any]) -> None:
        hook.append(callback)
        self._registered.append((hook, callback))

    def unregister_all(self) -> None:
        for hook, callback in reversed(self._registered):
            try:
                hook.remove(callback)
            except ValueError:
                pass
        self._registered.clear()
