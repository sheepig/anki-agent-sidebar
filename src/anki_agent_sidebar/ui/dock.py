"""QDockWidget + AnkiWebView sidebar host for Anki Desktop."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

BRIDGE_PREFIX = "sidebar:"
WEB_DIR = Path(__file__).resolve().parent.parent / "web"


def _asset_version(filename: str) -> str:
    try:
        return str(int((WEB_DIR / filename).stat().st_mtime_ns))
    except OSError:
        return "1"


class AgentSidebarDock:
    """Dockable right/left sidebar rendering the ACP Agent WebView UI."""

    def __init__(
        self,
        mw: Any,
        addon_pkg: str,
        *,
        dock_area: str = "right",
        on_frontend_command: Callable[[dict[str, Any]], None],
    ) -> None:
        from aqt.qt import QDockWidget, Qt
        from aqt.webview import AnkiWebView

        self._mw = mw
        self._addon_pkg = addon_pkg
        self._on_frontend_command = on_frontend_command

        self.dock = QDockWidget("Agent Sidebar (ACP)", mw)
        self.dock.setObjectName("anki_agent_sidebar_dock")
        self.dock.setAllowedAreas(
            Qt.DockWidgetArea.LeftDockWidgetArea | Qt.DockWidgetArea.RightDockWidgetArea
        )

        self.web = AnkiWebView(parent=self.dock, title="Agent Sidebar")
        self.web.set_bridge_command(self._on_bridge_cmd, self)
        self.web.loadFinished.connect(self._on_load_finished)
        self._configure_media_permissions()
        self.dock.setWidget(self.web)

        area = (
            Qt.DockWidgetArea.LeftDockWidgetArea
            if dock_area == "left"
            else Qt.DockWidgetArea.RightDockWidgetArea
        )
        mw.addDockWidget(area, self.dock)
        self.dock.setMinimumWidth(340)
        self.load_ui()

    def load_ui(self) -> None:
        base = f"/_addons/{self._addon_pkg}/web"
        css_ver = _asset_version("sidebar.css")
        js_ver = _asset_version("sidebar.js")
        self.web.stdHtml(
            '<div id="sidebar-app"></div>',
            css=[f"{base}/sidebar.css?v={css_ver}"],
            js=[f"{base}/sidebar.js?v={js_ver}"],
            context=self,
            default_css=False,
        )

    def push_event(self, event_type: str, payload: dict[str, Any]) -> None:
        encoded = (
            json.dumps({"type": event_type, "payload": payload}, ensure_ascii=False)
            .replace("\u2028", "\\u2028")
            .replace("\u2029", "\\u2029")
        )
        self.web.eval(f"window.AnkiSidebar && window.AnkiSidebar.onEvent({encoded});")

    def toggle(self) -> None:
        if self.dock.isVisible():
            self.dock.hide()
        else:
            self.dock.show()
            self.dock.raise_()

    def show(self) -> None:
        self.dock.show()
        self.dock.raise_()

    def close(self) -> None:
        self._mw.removeDockWidget(self.dock)
        self.dock.deleteLater()

    def _configure_media_permissions(self) -> None:
        """Allow microphone capture for the local Anki sidebar origin (ACP voice input)."""
        try:
            from aqt.qt import QWebEnginePage

            page = self.web.page()
            if page is None or not hasattr(page, "featurePermissionRequested"):
                return

            def _on_permission(origin: Any, feature: Any) -> None:
                if feature == QWebEnginePage.Feature.MediaAudioCapture:
                    host = origin.host().lower() if hasattr(origin, "host") else ""
                    if host in {"127.0.0.1", "localhost", "::1", ""}:
                        page.setFeaturePermission(
                            origin,
                            feature,
                            QWebEnginePage.PermissionPolicy.PermissionGrantedByUser,
                        )
                        return
                page.setFeaturePermission(
                    origin,
                    feature,
                    QWebEnginePage.PermissionPolicy.PermissionDeniedByUser,
                )

            page.featurePermissionRequested.connect(_on_permission)
        except Exception:
            pass

    def _on_load_finished(self, ok: bool) -> None:
        if ok:
            self._on_frontend_command({"action": "ready"})

    def _on_bridge_cmd(self, cmd: str) -> Any:
        if not cmd.startswith(BRIDGE_PREFIX):
            return False
        raw = cmd[len(BRIDGE_PREFIX) :]
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError:
            return False
        if isinstance(payload, dict):
            self._on_frontend_command(payload)
        return True
