"""Tests verifying sidebar toggle lives in Anki's top toolbar rather than the Tools menu."""

from __future__ import annotations

import sys
import types
from typing import Any

from anki_agent_sidebar.addon import (
    TOOLBAR_TOGGLE_CMD,
    TOOLBAR_TOGGLE_ID,
    TOOLBAR_TOGGLE_LABEL,
    AddonController,
)


class _FakeHook:
    def __init__(self) -> None:
        self.callbacks: list[Any] = []

    def append(self, fn: Any) -> None:
        self.callbacks.append(fn)

    def remove(self, fn: Any) -> None:
        self.callbacks.remove(fn)


class _FakeMenuTools:
    def __init__(self) -> None:
        self.actions: list[Any] = []

    def addAction(self, action: Any) -> None:
        self.actions.append(action)


class _FakeAddonManager:
    def __init__(self) -> None:
        self.web_exports: list[tuple[str, str]] = []

    def addonFromModule(self, module_name: str) -> str:
        return module_name

    def getConfig(self, module_name: str) -> dict[str, Any]:
        return {}

    def setWebExports(self, module_name: str, pattern: str) -> None:
        self.web_exports.append((module_name, pattern))


class _FakeToolbar:
    def __init__(self) -> None:
        self.link_handlers: dict[str, Any] = {}
        self.created: list[dict[str, Any]] = []

    def create_link(
        self,
        cmd: str,
        label: str,
        func: Any,
        tip: str | None = None,
        id: str | None = None,
    ) -> str:
        self.link_handlers[cmd] = func
        self.created.append({"cmd": cmd, "label": label, "tip": tip, "id": id})
        return f'<a class="hitem" id="{id}" onclick="pycmd(\'{cmd}\')">{label}</a>'


class _FakeDock:
    def __init__(self) -> None:
        self.visible = True
        self.show_calls = 0
        self.toggle_calls = 0

    def show(self) -> None:
        self.visible = True
        self.show_calls += 1

    def toggle(self) -> None:
        self.visible = not self.visible
        self.toggle_calls += 1


def test_install_adds_top_toolbar_toggle_and_does_not_touch_tools_menu(monkeypatch: Any) -> None:
    fake_gui_hooks = types.SimpleNamespace(
        top_toolbar_did_init_links=_FakeHook(),
        profile_did_open=_FakeHook(),
        profile_will_close=_FakeHook(),
        state_did_change=_FakeHook(),
        reviewer_did_show_question=_FakeHook(),
        reviewer_did_show_answer=_FakeHook(),
    )
    fake_aqt = types.ModuleType("aqt")
    fake_aqt.gui_hooks = fake_gui_hooks  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "aqt", fake_aqt)

    menu_tools = _FakeMenuTools()
    mw = types.SimpleNamespace(
        addonManager=_FakeAddonManager(),
        form=types.SimpleNamespace(menuTools=menu_tools),
    )

    controller = AddonController(mw, "anki_agent_sidebar")
    controller.install()

    assert menu_tools.actions == []
    assert len(fake_gui_hooks.top_toolbar_did_init_links.callbacks) == 1

    toolbar = _FakeToolbar()
    links: list[str] = ["<a id='sync'>Sync</a>"]
    for cb in fake_gui_hooks.top_toolbar_did_init_links.callbacks:
        cb(links, toolbar)

    assert len(links) == 2
    assert toolbar.created == [
        {
            "cmd": TOOLBAR_TOGGLE_CMD,
            "label": TOOLBAR_TOGGLE_LABEL,
            "tip": "Toggle Agent Sidebar (ACP)",
            "id": TOOLBAR_TOGGLE_ID,
        }
    ]
    assert TOOLBAR_TOGGLE_CMD in toolbar.link_handlers

    fake_dock = _FakeDock()

    def _fake_ensure_dock() -> None:
        controller._dock = fake_dock  # type: ignore[assignment]

    monkeypatch.setattr(controller, "_ensure_dock", _fake_ensure_dock)

    # First click when dock hasn't been created yet: creates and shows it
    toolbar.link_handlers[TOOLBAR_TOGGLE_CMD]()
    assert fake_dock.visible is True
    assert fake_dock.show_calls == 1
    assert fake_dock.toggle_calls == 0

    # Subsequent clicks toggle visibility
    toolbar.link_handlers[TOOLBAR_TOGGLE_CMD]()
    assert fake_dock.visible is False
    assert fake_dock.toggle_calls == 1

    toolbar.link_handlers[TOOLBAR_TOGGLE_CMD]()
    assert fake_dock.visible is True
    assert fake_dock.toggle_calls == 2
