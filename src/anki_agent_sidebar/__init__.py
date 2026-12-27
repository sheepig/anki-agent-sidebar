"""Anki Desktop entry point for Anki Agent Sidebar (ACP)."""

from __future__ import annotations

__version__ = "0.1.0"


def _bootstrap_in_anki() -> None:
    try:
        from aqt import mw
    except ImportError:
        return

    if mw is None:
        return

    from .addon import AddonController

    controller = AddonController(mw, __name__)
    # Hold a strong reference on mw to prevent garbage collection.
    mw._anki_agent_sidebar = controller  # type: ignore[attr-defined]
    controller.install()


_bootstrap_in_anki()
