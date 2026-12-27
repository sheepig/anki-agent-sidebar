#!/usr/bin/env python3
"""Launch an isolated real Anki Desktop instance with our add-on for E2E testing."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path


def _copy_addon(addon_src: Path, addon_dst: Path, test_config: dict) -> None:
    if addon_dst.exists():
        shutil.rmtree(addon_dst)
    shutil.copytree(
        addon_src,
        addon_dst,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "meta.json", "user_files", ".DS_Store"),
    )
    meta = {
        "name": "Anki Agent Sidebar (ACP)",
        "mod": 1,
        "config": test_config,
    }
    (addon_dst / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")


def _seed_profile_and_collection(base_dir: Path, profile_name: str, deck_name: str) -> int:
    from anki.collection import Collection
    from aqt.profiles import ProfileManager

    pm = ProfileManager(base=str(base_dir))
    pm.setupMeta()
    pm.setLang("en")
    pm.create(profile_name)
    pm.load(profile_name)
    pm.set_last_loaded_profile_name(profile_name)
    pm.save()

    profile_dir = base_dir / profile_name
    profile_dir.mkdir(parents=True, exist_ok=True)
    col = Collection(str(profile_dir / "collection.anki2"))
    try:
        deck_id = int(col.decks.id(deck_name))
        model = col.models.by_name("Basic")
        assert model is not None
        note = col.new_note(model)
        note["Front"] = "What is HTTP idempotency? [sound:http.mp3]"
        note["Back"] = '<img src="diagram.png"><div>Repeating a request yields the same server state</div>'
        note.tags = ["web", "http"]
        col.add_note(note, deck_id)
        col.decks.select(deck_id)
        return deck_id
    finally:
        col.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Launch isolated Anki instance for E2E tests.")
    parser.add_argument("--base-dir", type=Path, required=True)
    parser.add_argument("--debug-port", type=int, required=True)
    parser.add_argument("--addon-src", type=Path, required=True)
    parser.add_argument("--mock-agent", type=Path, required=True)
    parser.add_argument("--custom-project-dir", type=Path, required=True)
    parser.add_argument("--global-agents-md", type=Path, required=True)
    parser.add_argument("--deck-name", default="E2E::CustomBound")
    parser.add_argument("--profile-name", default="User 1")
    args = parser.parse_args()

    # Must be set before aqt / PyQt6 / QtWebEngine initializes.
    os.environ["ANKI_SINGLE_INSTANCE_KEY"] = f"anki-e2e-{os.getpid()}-{args.debug_port}"
    os.environ["QTWEBENGINE_REMOTE_DEBUGGING"] = str(args.debug_port)
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--remote-allow-origins=* --no-sandbox"

    args.base_dir.mkdir(parents=True, exist_ok=True)
    addons_dir = args.base_dir / "addons21"
    addons_dir.mkdir(parents=True, exist_ok=True)

    test_config = {
        "default_agent_id": "mock-e2e",
        "default_mode_id": "tutor",
        "auto_open_on_review": True,
        "sync_card_context": True,
        "auto_sync_registry": False,
        "session_rollover": {
            "enabled": True,
            "default_context_window_tokens": 4096,
            "rollover_threshold_ratio": 0.8,
            "model_context_windows": {
                "mock-small-4k": 4096,
            },
        },
        "workspace_binding": {
            "binding_strategy": "per_deck",
            "inherit_parent_deck_binding": True,
            "auto_create_deck_dir": True,
            "deck_bindings": {
                args.deck_name: str(args.custom_project_dir),
            },
            "global_agents_md_path": str(args.global_agents_md),
            "load_project_agents_md": True,
        },
        "custom_agents": [
            {
                "id": "mock-e2e",
                "name": "Mock E2E ACP Agent",
                "command": sys.executable,
                "args": ["-u", str(args.mock_agent)],
            }
        ],
    }

    _copy_addon(args.addon_src, addons_dir / "anki_agent_sidebar", test_config)
    deck_id = _seed_profile_and_collection(args.base_dir, args.profile_name, args.deck_name)

    import aqt
    from aqt import gui_hooks
    from aqt.qt import QTimer

    def _enter_review() -> None:
        def _start() -> None:
            if aqt.mw is None or aqt.mw.col is None:
                return
            aqt.mw.col.decks.select(deck_id)
            aqt.mw.moveToState("review")

        QTimer.singleShot(300, _start)

    gui_hooks.profile_did_open.append(_enter_review)

    aqt._run(
        argv=["anki", "-b", str(args.base_dir), "-p", args.profile_name, "-l", "en"],
        exec=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
