"""Headless integration tests against a real Anki Collection backend."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

try:
    from anki.collection import Collection

    HAS_ANKI = True
except ImportError:
    HAS_ANKI = False

from anki_agent_sidebar.anki_bridge.context import (
    extract_snapshot_from_anki_card,
    list_relevant_note_type_fields,
    render_card_template,
)
from anki_agent_sidebar.anki_bridge.mutations import (
    NoteFieldPatch,
    NotePatchProposal,
    compute_patched_field_value,
)


@unittest.skipUnless(HAS_ANKI, "anki Python package is not installed")
class TestAnkiBackendIntegration(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.col_path = Path(self._tmp.name) / "collection.anki2"
        self.col = Collection(str(self.col_path))

    def tearDown(self) -> None:
        self.col.close()
        self._tmp.cleanup()

    def _create_sample_card(self) -> int:
        deck_id = self.col.decks.id("Japanese::Core2k")
        model = self.col.models.by_name("Basic")
        assert model is not None
        note = self.col.new_note(model)
        note["Front"] = "食べる [sound:taberu.mp3]"
        note["Back"] = '<img src="eat.png"><div>to eat</div>'
        note.tags = ["verb", "jlpt_n5"]
        self.col.add_note(note, deck_id)
        cards = note.cards()
        self.assertEqual(len(cards), 1)
        return int(cards[0].id)

    def test_extract_full_card_data_and_revlog_from_real_collection(self) -> None:
        card_id = self._create_sample_card()
        card = self.col.get_card(card_id)

        # Answer the card once through Anki's real scheduler to populate revlog.
        from anki.scheduler.v3 import CardAnswer

        self.col.decks.select(card.did)
        queued = self.col.sched.get_queued_cards(fetch_limit=1)
        self.assertGreaterEqual(len(queued.cards), 1)
        card.start_timer()
        self.col.sched.answer_card(
            self.col.sched.build_answer(
                card=card,
                states=queued.cards[0].states,
                rating=CardAnswer.GOOD,
            )
        )

        refreshed = self.col.get_card(card_id)
        q_snap = extract_snapshot_from_anki_card(refreshed, phase="question")
        self.assertEqual(q_snap.deck_name, "Japanese::Core2k")
        self.assertEqual(q_snap.note_type, "Basic")
        self.assertGreaterEqual(len(q_snap.review_history), 1)
        self.assertEqual(q_snap.review_history[-1]["ease"], 3)
        self.assertIn("taberu.mp3", q_snap.media_refs)
        self.assertIn("eat.png", q_snap.media_refs)
        self.assertEqual(
            render_card_template("{{Front}} => {{Back}}", q_snap),
            "食べる [sound:taberu.mp3] => to eat",
        )

        # Adding an unused orphan Note Type should NOT pollute deck-scoped field listing
        orphan = self.col.models.new("UnusedOrphanModel")
        self.col.models.add_field(orphan, self.col.models.new_field("OrphanFieldA"))
        self.col.models.add_field(orphan, self.col.models.new_field("OrphanFieldB"))
        tmpl = self.col.models.new_template("Card 1")
        tmpl["qfmt"] = "{{OrphanFieldA}}"
        tmpl["afmt"] = "{{OrphanFieldB}}"
        self.col.models.add_template(orphan, tmpl)
        self.col.models.add(orphan)

        fake_mw = type("FakeMW", (), {"col": self.col})()
        by_nt, active_nt = list_relevant_note_type_fields(fake_mw, None, deck_name="Japanese::Core2k")
        self.assertEqual(active_nt, "Basic")
        self.assertIn("Basic", by_nt)
        self.assertNotIn("UnusedOrphanModel", by_nt)

    def test_note_patch_write_and_native_undo_on_real_collection(self) -> None:
        card_id = self._create_sample_card()
        card = self.col.get_card(card_id)
        note = card.note()
        original_back = note["Back"]

        new_back = compute_patched_field_value(original_back, "Mnemonic: ta-be-ru", "append")
        proposal = NotePatchProposal(
            note_id=int(note.id),
            reason="Add mnemonic",
            field_patches=[
                NoteFieldPatch(
                    field_name="Back",
                    operation="append",
                    before=original_back,
                    after=new_back,
                )
            ],
            add_tags=["ai_enriched"],
        )

        # Apply mutation with Anki native undo entry.
        undo_entry = self.col.add_custom_undo_entry("Apply AI Note Patch")
        target = self.col.get_note(proposal.note_id)
        for patch in proposal.field_patches:
            target[patch.field_name] = patch.after
        for tag in proposal.add_tags:
            if tag not in target.tags:
                target.tags.append(tag)
        self.col.update_note(target)
        self.col.merge_undo_entries(undo_entry)

        updated = self.col.get_note(proposal.note_id)
        self.assertEqual(updated["Back"], new_back)
        self.assertIn("ai_enriched", updated.tags)

        # Verify native Anki undo restores original field & tags.
        self.col.undo()
        reverted = self.col.get_note(proposal.note_id)
        self.assertEqual(reverted["Back"], original_back)
        self.assertNotIn("ai_enriched", reverted.tags)


if __name__ == "__main__":
    unittest.main()
