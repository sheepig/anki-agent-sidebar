"""Tests for context rollover, full card data access, deck workspace binding, and global AGENTS.md."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from anki_agent_sidebar.acp.rollover import SessionContextTracker, estimate_tokens
from anki_agent_sidebar.anki_bridge.context import (
    CardContextSnapshot,
    build_card_variable_entries,
    compose_agent_prompt,
    extract_media_refs,
    render_card_template,
)
from anki_agent_sidebar.config import WorkspaceBindingConfig, merge_config
from anki_agent_sidebar.workspace import (
    ResolvedWorkspace,
    resolve_workspace_for_deck,
    sanitize_deck_slug,
)


class TestSessionRollover(unittest.TestCase):
    def test_rollover_triggers_by_active_model_context_window(self) -> None:
        cfg = merge_config(
            {
                "session_rollover": {
                    "default_context_window_tokens": 64000,
                    "rollover_threshold_ratio": 0.8,
                    "model_context_windows": {
                        "claude-": 200000,
                        "claude-opus-4-6-1m": 1000000,
                        "gemini-": 1000000,
                    },
                }
            }
        ).session_rollover

        self.assertEqual(cfg.context_window_for_model("claude-sonnet-4-5"), 200000)
        self.assertEqual(cfg.context_window_for_model("anthropic/claude-opus-4-6-1m"), 1000000)
        self.assertEqual(cfg.context_window_for_model("gemini-2.5-pro"), 1000000)
        self.assertEqual(cfg.context_window_for_model("unknown-local-model"), 64000)

        tracker = SessionContextTracker(context_window_tokens=1000, threshold_ratio=0.8)
        self.assertFalse(tracker.should_rollover("short prompt"))

        tracker.record_turn("a" * 1600, "b" * 1200)
        self.assertGreater(tracker.estimated_used_tokens, 600)
        self.assertTrue(tracker.should_rollover("c" * 600))

        tracker.update_model("gemini-2.5-pro", cfg.context_window_for_model("gemini-2.5-pro"))
        self.assertFalse(tracker.should_rollover("c" * 600))

        tracker.reset(model_id="small-model", context_window_tokens=1000)
        self.assertEqual(tracker.effective_used_tokens, 0)
        tracker.record_reported_usage(850)
        self.assertTrue(tracker.should_rollover())

    def test_estimate_tokens_handles_cjk_and_ascii(self) -> None:
        self.assertGreater(estimate_tokens("这是一个用于测试中文上下文估算的句子"), 10)
        self.assertEqual(estimate_tokens(""), 0)


class TestFullCardDataAccess(unittest.TestCase):
    def _rich_snapshot(self, phase: str) -> CardContextSnapshot:
        return CardContextSnapshot(
            card_id=501,
            note_id=601,
            deck_id=7,
            deck_name="Japanese::Core2k",
            note_type="CoreVocab",
            model_id=999,
            phase=phase,
            question_html='<div>食べる [sound:taberu.mp3]</div>',
            answer_html='<div>食べる<hr id=answer><img src="eat.png">to eat</div>',
            fields={"Expression": "食べる", "Meaning": "to eat", "Notes": "<b>ichidan</b>"},
            tags=["verb", "jlpt_n5"],
            reps=8,
            lapses=2,
            interval=21,
            template_ord=0,
            template_name="Recognition",
            card_type=2,
            queue=2,
            due=1234,
            ease_factor=2300,
            flags=1,
            custom_data='{"difficulty": 0.4}',
            note_guid="abc123",
            note_mod=1700000000,
            template_css=".card { font-size: 20px; }",
            review_history=[
                {"timestampMs": 1, "ease": 1, "interval": 0, "lastInterval": 1, "factor": 2500, "timeMs": 4200, "type": 1},
                {"timestampMs": 2, "ease": 3, "interval": 21, "lastInterval": 10, "factor": 2300, "timeMs": 2100, "type": 1},
            ],
        )

    def test_extract_media_refs(self) -> None:
        refs = extract_media_refs(
            [
                '[sound:a.mp3] <img src="b.png"> <img src="data:image/png;base64,AAA="> [sound:a.mp3]'
            ]
        )
        self.assertEqual(refs, ["a.mp3", "b.png"])

    def test_render_card_template_and_compose_prompt_only_include_mode_and_user_message(self) -> None:
        snap = self._rich_snapshot("answer")

        rendered = render_card_template(
            "Word: {{Expression}}\nMeaning: {{meaning}}\nNotes: {{Notes}}\nDeck: {{Deck}}\nTags: {{Tags}}\nMissing: {{Unknown}}",
            snap,
        )
        self.assertEqual(
            rendered,
            "Word: 食べる\nMeaning: to eat\nNotes: ichidan\nDeck: Japanese::Core2k\nTags: verb, jlpt_n5\nMissing:",
        )

        dummy_ws = ResolvedWorkspace(
            deck_name="Japanese::Core2k",
            project_dir=Path("/tmp"),
            source="default",
            is_managed=True,
            global_agents_md_path=Path("/tmp/AGENTS.md"),
            global_agents_md="",
            project_agents_md="",
        )
        composed = compose_agent_prompt(
            "Help me",
            workspace=dummy_ws,
            include_agents_md=False,
        )
        self.assertEqual(composed, "[Learner Message]\nHelp me")
        self.assertNotIn("[Study Mode:", composed)
        self.assertNotIn("[Card Content]", composed)
        self.assertNotIn("[Active Anki Card Context]", composed)

        # Variable picker entries expose live plain-text values for open cards and clean empty entries when closed
        live_vars, has_active = build_card_variable_entries(None, snap, deck_name=snap.deck_name)
        self.assertTrue(has_active)
        by_name = {v["name"]: v for v in live_vars}
        self.assertEqual(by_name["Expression"]["token"], "{{Expression}}")
        self.assertEqual(by_name["Expression"]["kind"], "field")
        self.assertEqual(by_name["Expression"]["preview"], "食べる")
        self.assertEqual(by_name["Notes"]["preview"], "ichidan")
        self.assertEqual(by_name["Deck"]["kind"], "builtin")
        self.assertEqual(by_name["Deck"]["preview"], "Japanese::Core2k")

        no_card_vars, has_active_empty = build_card_variable_entries(None, None)
        self.assertFalse(has_active_empty)
        self.assertTrue(any(v["name"] == "Front" and not v["hasValue"] for v in no_card_vars))


class TestWorkspaceBindingAndGlobalAgentsMd(unittest.TestCase):
    def test_default_per_deck_binding_and_global_agents_md(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            user_files = Path(tmp) / "user_files"
            user_files.mkdir()
            global_md = user_files / "AGENTS.md"
            global_md.write_text("# Global Rules", encoding="utf-8")

            cfg = WorkspaceBindingConfig(binding_strategy="per_deck", auto_create_deck_dir=True)
            ws = resolve_workspace_for_deck(
                "Japanese::Core 2k",
                cfg,
                user_files_dir=user_files,
                ensure_dir=True,
            )
            self.assertEqual(ws.source, "deck_default")
            self.assertTrue(ws.project_dir.is_dir())
            self.assertEqual(ws.project_dir.name, sanitize_deck_slug("Japanese::Core 2k"))
            self.assertEqual(ws.global_agents_md, "# Global Rules")

    def test_custom_deck_binding_inheritance_and_project_agents_md(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            user_files = tmp_path / "user_files"
            user_files.mkdir()
            custom_global = tmp_path / "my_global_agents.md"
            custom_global.write_text("# Custom Global", encoding="utf-8")

            bound_repo = tmp_path / "algo-repo"
            bound_repo.mkdir()
            (bound_repo / "AGENTS.md").write_text("# Algo Project", encoding="utf-8")

            cfg = WorkspaceBindingConfig(
                binding_strategy="per_deck",
                inherit_parent_deck_binding=True,
                deck_bindings={"CS::Algorithms": str(bound_repo)},
                global_agents_md_path=str(custom_global),
                load_project_agents_md=True,
            )
            ws = resolve_workspace_for_deck(
                "CS::Algorithms::Graphs",
                cfg,
                user_files_dir=user_files,
                ensure_dir=False,
            )
            self.assertEqual(ws.source, "inherited_binding")
            self.assertEqual(ws.project_dir, bound_repo)
            self.assertFalse(ws.is_managed)
            self.assertEqual(ws.global_agents_md, "# Custom Global")
            self.assertEqual(ws.project_agents_md, "# Algo Project")

    def test_nested_config_merge_preserves_defaults(self) -> None:
        merged = merge_config(
            {
                "session_rollover": {"rollover_threshold_ratio": 0.75},
                "workspace_binding": {"deck_bindings": {"Math": "/tmp/math-notes"}},
            }
        )
        self.assertEqual(merged.session_rollover.rollover_threshold_ratio, 0.75)
        self.assertEqual(merged.session_rollover.context_window_for_model("claude-sonnet-4-5"), 200000)
        self.assertEqual(merged.workspace_binding.deck_bindings["Math"], "/tmp/math-notes")


if __name__ == "__main__":
    unittest.main()
