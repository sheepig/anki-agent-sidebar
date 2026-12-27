"""Tests for template-driven card context extraction, note patch diffs, and mode loading."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from anki_agent_sidebar.anki_bridge.context import (
    CardContextSnapshot,
    build_card_switch_hint,
    build_injected_card_context,
    render_card_template,
    strip_html,
)
from anki_agent_sidebar.config import merge_config
from anki_agent_sidebar.anki_bridge.mutations import (
    NoteFieldPatch,
    NotePatchProposal,
    build_patch_diff,
    compute_patched_field_value,
)
from anki_agent_sidebar.modes.schema import QuickAction, load_modes


class TestContextAndModes(unittest.TestCase):
    def _sample_snapshot(self, phase: str) -> CardContextSnapshot:
        return CardContextSnapshot(
            card_id=101,
            note_id=202,
            deck_name="Japanese::Core2k",
            note_type="Basic",
            phase=phase,
            question_html="<div>食べる</div>",
            answer_html="<div>食べる<hr id=answer>to eat</div>",
            fields={"Front": "食べる", "Back": "to eat"},
            tags=["verb", "jlpt_n5"],
            reps=5,
            lapses=1,
            interval=12,
        )

    def test_strip_html(self) -> None:
        self.assertEqual(strip_html("<div>Hello<br><b>World</b></div>"), "Hello\nWorld")

    def test_snapshot_to_ui_dict_and_quick_action_template_render(self) -> None:
        snap = self._sample_snapshot("question")
        ui_ctx = snap.to_ui_dict()
        self.assertEqual(ui_ctx["cardId"], 101)
        self.assertEqual(ui_ctx["deckName"], "Japanese::Core2k")
        self.assertEqual(ui_ctx["phase"], "question")
        self.assertEqual(render_card_template("Explain {{Front}} ({{Tags}})", snap), "Explain 食べる (verb, jlpt_n5)")

    def test_note_patch_append_and_diff(self) -> None:
        after = compute_patched_field_value("to eat", "Mnemonic: ta-be-ru", "append")
        self.assertEqual(after, "to eat<br><br>Mnemonic: ta-be-ru")
        patch = NoteFieldPatch(field_name="Back", operation="append", before="to eat", after=after)
        diff = build_patch_diff(patch)
        self.assertIn("-to eat", diff)
        self.assertIn("+to eat<br><br>Mnemonic: ta-be-ru", diff)
        proposal = NotePatchProposal(note_id=202, reason="Add mnemonic", field_patches=[patch])
        self.assertEqual(proposal.to_ui_dict()["status"], "pending")

    def test_load_custom_mode_from_user_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            mode_dir = Path(tmp)
            (mode_dir / "custom_drill.json").write_text(
                json.dumps(
                    {
                        "id": "custom_drill",
                        "name": "Custom Drill",
                        "output_format": "quiz_card",
                        "allowed_tools": ["get_current_card"],
                        "quick_actions": [{"label": "Drill", "prompt": "Quiz me on {{Front}}"}],
                    }
                ),
                encoding="utf-8",
            )
            modes = load_modes(custom_modes_dir=mode_dir)
            by_id = {m.id: m for m in modes}
            self.assertIn("custom_drill", by_id)
            self.assertEqual(by_id["custom_drill"].output_format, "quiz_card")
            self.assertEqual(
                by_id["custom_drill"].quick_actions,
                [QuickAction(label="Drill", prompt="Quiz me on {{Front}}")],
            )

    def test_card_context_injection_config_and_field_selection(self) -> None:
        cfg = merge_config(
            {
                "card_context_injection": {
                    "enabled": True,
                    "fields": ["front", "Front", "MissingField", "Back", "tags"],
                }
            }
        )
        self.assertTrue(cfg.card_context_injection.enabled)
        self.assertEqual(cfg.card_context_injection.fields, ["front", "MissingField", "Back", "tags"])

        snap = CardContextSnapshot(
            card_id=101,
            note_id=202,
            deck_name="Japanese::Core2k",
            note_type="Basic",
            phase="answer",
            question_html="<div>食べる</div>",
            answer_html="<div>食べる<hr id=answer>to eat</div>",
            fields={"Front": "<b>食べる</b>", "Back": ""},
            tags=["verb", "jlpt_n5"],
        )
        injected = build_injected_card_context(snap, cfg.card_context_injection.fields)
        self.assertIsNotNone(injected)
        assert injected is not None
        self.assertEqual(
            injected.fields,
            [("Front", "食べる"), ("Back", ""), ("Tags", "verb, jlpt_n5")],
        )
        ui = injected.to_ui_dict()
        self.assertEqual(ui["cardId"], 101)
        self.assertEqual(ui["noteId"], 202)
        self.assertEqual(
            ui["fields"],
            [
                {"name": "Front", "value": "食べる"},
                {"name": "Back", "value": ""},
                {"name": "Tags", "value": "verb, jlpt_n5"},
            ],
        )
        self.assertIsNone(build_injected_card_context(snap, []))
        self.assertIsNone(build_injected_card_context(snap, ["NonExistent"]))
        self.assertIsNone(build_injected_card_context(None, ["Front"]))

    def test_card_context_injection_defaults_and_card_switch_hint(self) -> None:
        default_cfg = merge_config(None)
        self.assertTrue(default_cfg.card_context_injection.enabled)
        self.assertEqual(default_cfg.card_context_injection.fields, [])

        disabled_cfg = merge_config({"card_context_injection": {"enabled": False}})
        self.assertFalse(disabled_cfg.card_context_injection.enabled)

        snap = self._sample_snapshot("question")
        self.assertEqual(build_card_switch_hint(None, None), "")
        self.assertEqual(build_card_switch_hint(snap, 101), "")

        first_hint = build_card_switch_hint(snap, None)
        self.assertIn("cardId: 101", first_hint)
        self.assertIn("noteId: 202", first_hint)

        switch_hint = build_card_switch_hint(snap, 99)
        self.assertIn("cardId: 101", switch_hint)
        self.assertIn("99", switch_hint)


if __name__ == "__main__":
    unittest.main()
