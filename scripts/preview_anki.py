#!/usr/bin/env python3
"""Launch an isolated Anki Desktop preview window for manual interactive testing.

Runs side-by-side with your personal Anki without touching your real profiles or addons21.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
ADDON_SRC = REPO_ROOT / "src" / "anki_agent_sidebar"
MOCK_AGENT = REPO_ROOT / "tests" / "e2e" / "mock_acp_agent.py"
DEFAULT_PREVIEW_DIR = REPO_ROOT / ".anki_preview"


def _ensure_preview_environment(
    preview_dir: Path,
    *,
    profile_name: str,
    use_mock_default: bool,
    reset: bool,
) -> Any:
    from anki.collection import Collection
    from aqt.profiles import ProfileManager

    if reset and preview_dir.exists():
        shutil.rmtree(preview_dir)

    preview_dir.mkdir(parents=True, exist_ok=True)
    addons_dir = preview_dir / "addons21"
    addons_dir.mkdir(parents=True, exist_ok=True)

    # Symlink addon source directly so local edits apply immediately on restart.
    addon_dst = addons_dir / "anki_agent_sidebar"
    if addon_dst.is_symlink() or addon_dst.exists():
        if addon_dst.is_symlink():
            addon_dst.unlink()
        else:
            shutil.rmtree(addon_dst)
    # Copy lightweight wrapper or copy source so preview meta.json never pollutes src/.
    shutil.copytree(
        ADDON_SRC,
        addon_dst,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "meta.json", "user_files", ".DS_Store"),
    )

    bound_project = preview_dir / "bound_project_demo"
    bound_project.mkdir(parents=True, exist_ok=True)
    project_md = bound_project / "AGENTS.md"
    if not project_md.exists():
        project_md.write_text(
            "# Demo Project AGENTS.md\n\nAnswer concisely in Chinese with concrete examples.\n",
            encoding="utf-8",
        )

    global_md = preview_dir / "global_AGENTS.md"
    if not global_md.exists():
        global_md.write_text(
            "# Global AGENTS.md\n\nYou are an Anki study companion inside Anki Agent Sidebar.\n",
            encoding="utf-8",
        )

    preview_config = {
        "default_agent_id": "mock-demo" if use_mock_default else "claude-code",
        "default_mode_id": "tutor",
        "auto_open_on_review": True,
        "sync_card_context": True,
        "spoiler_guard": True,
        "workspace_binding": {
            "binding_strategy": "per_deck",
            "inherit_parent_deck_binding": True,
            "auto_create_deck_dir": True,
            "deck_bindings": {
                "Demo::Web_HTTP": str(bound_project),
            },
            "global_agents_md_path": str(global_md),
            "load_project_agents_md": True,
        },
        "custom_agents": [
            {
                "id": "mock-demo",
                "name": "Mock Demo Agent (Local Test)",
                "description": "Deterministic local stdio ACP agent for previewing streaming & rollover.",
                "command": sys.executable,
                "args": ["-u", str(MOCK_AGENT)],
            }
        ],
    }
    meta_path = addon_dst / "meta.json"
    meta_path.write_text(
        json.dumps({"name": "Anki Agent Sidebar (ACP)", "mod": 1, "config": preview_config}, indent=2),
        encoding="utf-8",
    )

    pm = ProfileManager(base=preview_dir)
    pm.setupMeta()
    pm.setLang("en")
    pm.create(profile_name)
    pm.load(profile_name)
    pm.set_last_loaded_profile_name(profile_name)
    pm.save()

    profile_dir = preview_dir / profile_name
    profile_dir.mkdir(parents=True, exist_ok=True)
    col_path = profile_dir / "collection.anki2"
    col = Collection(str(col_path))
    try:
        deck_id = col.decks.id("Demo::Web_HTTP")
        jp_deck_id = col.decks.id("Demo::Japanese")
        assert deck_id is not None and jp_deck_id is not None

        if col.card_count() == 0:
            model = col.models.by_name("Basic")
            assert model is not None
            samples = [
                (
                    deck_id,
                    "What is HTTP idempotency?",
                    "Repeating the same request multiple times leaves the server resource in the same state as a single request (e.g. GET, PUT, DELETE).",
                    ["web", "http"],
                ),
                (
                    deck_id,
                    "TCP vs UDP: when do you choose UDP?",
                    "Choose UDP when low latency and minimal overhead matter more than guaranteed ordered delivery (e.g. DNS, QUIC/HTTP3, live media).",
                    ["network", "transport"],
                ),
                (
                    jp_deck_id,
                    "食べる (たべる)",
                    "to eat (ichidan / ru-verb)",
                    ["japanese", "jlpt_n5"],
                ),
            ]
            for target_did, front, back, tags in samples:
                note = col.new_note(model)
                note["Front"] = front
                note["Back"] = back
                note.tags = tags
                col.add_note(note, target_did)

        col.decks.select(deck_id)
        return deck_id
    finally:
        col.close()


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Launch an isolated Anki Desktop window to preview Anki Agent Sidebar."
    )
    parser.add_argument(
        "--preview-dir",
        type=Path,
        default=DEFAULT_PREVIEW_DIR,
        help="Isolated Anki base directory (default: .anki_preview).",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8080,
        help="QtWebEngine remote debugging port (default: 8080).",
    )
    parser.add_argument(
        "--mock",
        action="store_true",
        help="Default to the built-in Mock ACP Agent for instant streaming preview.",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Wipe and recreate the isolated preview profile & sample decks.",
    )
    parser.add_argument(
        "--no-auto-review",
        action="store_true",
        help="Start on the Deck Browser instead of entering Demo::Web_HTTP review automatically.",
    )
    parser.add_argument(
        "--init-only",
        action="store_true",
        help="Prepare the isolated preview directory and exit without launching GUI.",
    )
    args = parser.parse_args()

    os.environ["ANKI_SINGLE_INSTANCE_KEY"] = f"anki-sidebar-preview-{os.getpid()}"
    os.environ["QTWEBENGINE_REMOTE_DEBUGGING"] = str(args.port)
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = f"--remote-allow-origins=http://localhost:{args.port}"

    deck_id = _ensure_preview_environment(
        args.preview_dir,
        profile_name="PreviewUser",
        use_mock_default=args.mock,
        reset=args.reset,
    )

    print(f"Preview base dir : {args.preview_dir}")
    print(f"Chrome DevTools  : http://localhost:{args.port}")
    print(f"Default Agent    : {'mock-demo' if args.mock else 'claude-code (switchable in dropdown)'}")

    if args.init_only:
        return 0

    import aqt
    from aqt import gui_hooks
    from aqt.qt import QTimer

    if not args.no_auto_review:
        def _enter_review() -> None:
            def _start() -> None:
                if aqt.mw is None or aqt.mw.col is None:
                    return
                aqt.mw.col.decks.select(deck_id)
                aqt.mw.moveToState("review")

            QTimer.singleShot(350, _start)

        gui_hooks.profile_did_open.append(_enter_review)

    aqt._run(
        argv=["anki", "-b", str(args.preview_dir), "-p", "PreviewUser", "-l", "en"],
        exec=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
