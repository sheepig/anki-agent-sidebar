"""Two-phase note patch proposal, diff generation, and Anki CollectionOp application."""

from __future__ import annotations

import difflib
import json
import re
import uuid
from dataclasses import dataclass, field
from typing import Any

_ANKI_PATCH_BLOCK_RE = re.compile(
    r"(?:^|\n)[ \t]*(`{3,}|~{3,})[ \t]*anki-patch[ \t]*\r?\n(.*?)\r?\n[ \t]*\1[ \t]*(?=\r?\n|$)",
    re.IGNORECASE | re.DOTALL,
)
_PATCH_ACTION_KEYS = frozenset({"fields", "fieldName", "addTags", "removeTags", "tags"})


def extract_anki_patch_blocks(text: str) -> tuple[str, list[dict[str, Any]]]:
    """Extract valid fenced ```anki-patch JSON blocks and return (cleaned_text, patch_dicts)."""
    if not text or "anki-patch" not in text.lower():
        return (text, [])

    patches: list[dict[str, Any]] = []
    spans_to_remove: list[tuple[int, int]] = []

    for match in _ANKI_PATCH_BLOCK_RE.finditer(text):
        body = match.group(2).strip()
        if not body:
            continue
        try:
            parsed = json.loads(body)
        except Exception:
            continue

        candidates: list[dict[str, Any]] = []
        if isinstance(parsed, dict):
            candidates = [parsed]
        elif isinstance(parsed, list):
            candidates = [item for item in parsed if isinstance(item, dict)]

        valid = [item for item in candidates if any(k in item for k in _PATCH_ACTION_KEYS)]
        if valid:
            patches.extend(valid)
            spans_to_remove.append(match.span())

    if not spans_to_remove:
        return (text, [])

    parts: list[str] = []
    cursor = 0
    for start, end in spans_to_remove:
        parts.append(text[cursor:start])
        cursor = end
    parts.append(text[cursor:])
    cleaned = re.sub(r"\n{3,}", "\n\n", "".join(parts)).strip()
    return (cleaned, patches)


@dataclass(slots=True)
class NoteFieldPatch:
    field_name: str
    operation: str  # "append" | "replace"
    before: str
    after: str


@dataclass(slots=True)
class NotePatchProposal:
    note_id: int
    reason: str
    field_patches: list[NoteFieldPatch] = field(default_factory=list)
    add_tags: list[str] = field(default_factory=list)
    remove_tags: list[str] = field(default_factory=list)
    proposal_id: str = field(default_factory=lambda: f"patch_{uuid.uuid4().hex[:10]}")
    status: str = "pending"  # "pending" | "applied" | "rejected"

    def to_ui_dict(self) -> dict[str, Any]:
        return {
            "proposalId": self.proposal_id,
            "noteId": self.note_id,
            "reason": self.reason,
            "status": self.status,
            "addTags": list(self.add_tags),
            "removeTags": list(self.remove_tags),
            "fieldPatches": [
                {
                    "fieldName": patch.field_name,
                    "operation": patch.operation,
                    "before": patch.before,
                    "after": patch.after,
                    "diff": build_patch_diff(patch),
                }
                for patch in self.field_patches
            ],
        }


def build_patch_diff(patch: NoteFieldPatch) -> str:
    """Return a readable unified diff for a single note field change."""
    before_lines = patch.before.splitlines(keepends=True)
    after_lines = patch.after.splitlines(keepends=True)
    diff = difflib.unified_diff(
        before_lines,
        after_lines,
        fromfile=f"{patch.field_name} (current)",
        tofile=f"{patch.field_name} (proposed)",
        lineterm="",
    )
    return "\n".join(line.rstrip("\n") for line in diff)


def compute_patched_field_value(current: str, content: str, operation: str) -> str:
    if operation == "replace":
        return content
    if operation == "append":
        if not current.strip():
            return content
        return f"{current}<br><br>{content}"
    raise ValueError(f"Unsupported field patch operation: {operation}")


@dataclass(slots=True)
class NewCardProposal:
    deck_name: str
    note_type: str
    fields: dict[str, str] = field(default_factory=dict)
    tags: list[str] = field(default_factory=list)
    reason: str = ""
    proposal_id: str = field(default_factory=lambda: f"card_{uuid.uuid4().hex[:10]}")
    status: str = "pending"  # "pending" | "applied" | "rejected"
    created_note_id: int | None = None

    def to_ui_dict(self) -> dict[str, Any]:
        return {
            "proposalId": self.proposal_id,
            "kind": "new_card",
            "deckName": self.deck_name,
            "noteType": self.note_type,
            "fields": dict(self.fields),
            "tags": list(self.tags),
            "reason": self.reason,
            "status": self.status,
            "createdNoteId": self.created_note_id,
        }


def apply_proposal_with_collection_op(
    mw: Any,
    proposal: NotePatchProposal,
    on_done: Any = None,
    on_error: Any = None,
) -> None:
    """Apply an approved NotePatchProposal via Anki CollectionOp with Undo support."""
    from aqt.operations import CollectionOp

    def _mutate(col: Any) -> Any:
        note = col.get_note(proposal.note_id)
        for patch in proposal.field_patches:
            if patch.field_name in note:
                note[patch.field_name] = patch.after
        for tag in proposal.add_tags:
            if tag and tag not in note.tags:
                note.tags.append(tag)
        if proposal.remove_tags:
            remove_set = set(proposal.remove_tags)
            note.tags = [t for t in note.tags if t not in remove_set]
        return col.update_note(note)

    def _on_success(changes: Any) -> None:
        proposal.status = "applied"

        def _refresh() -> None:
            if getattr(mw, "reviewer", None) is not None and getattr(mw, "state", "") == "review":
                mw.reviewer.refresh_if_needed()
                if hasattr(mw, "fade_in_webview"):
                    mw.fade_in_webview()

        _refresh()
        try:
            from aqt.qt import QTimer

            QTimer.singleShot(0, _refresh)
        except Exception:
            pass
        if on_done is not None:
            on_done(proposal)

    op = CollectionOp(parent=mw, op=_mutate).success(_on_success)
    if on_error is not None and hasattr(op, "failure"):
        op = op.failure(on_error)
    op.run_in_background()


def apply_new_card_with_collection_op(
    mw: Any,
    proposal: NewCardProposal,
    on_done: Any = None,
    on_error: Any = None,
) -> None:
    """Add an approved NewCardProposal via Anki CollectionOp with Undo support."""
    from aqt.operations import CollectionOp

    def _mutate(col: Any) -> Any:
        model = col.models.by_name(proposal.note_type)
        if model is None:
            raise ValueError(f"Unknown Anki note type: {proposal.note_type}")
        did = col.decks.id_for_name(proposal.deck_name)
        if did is None:
            did = col.decks.add_normal_deck_with_name(proposal.deck_name).id
        note = col.new_note(model)
        key_map = {name.lower(): name for name in note.keys()}
        for raw_key, value in proposal.fields.items():
            target_key = raw_key if raw_key in note else key_map.get(raw_key.lower())
            if target_key:
                note[target_key] = value
        for tag in proposal.tags:
            if tag and tag not in note.tags:
                note.tags.append(tag)
        changes = col.add_note(note, did)
        proposal.created_note_id = int(note.id)
        return changes

    def _on_success(changes: Any) -> None:
        proposal.status = "applied"
        if on_done is not None:
            on_done(proposal)

    op = CollectionOp(parent=mw, op=_mutate).success(_on_success)
    if on_error is not None and hasattr(op, "failure"):
        op = op.failure(on_error)
    op.run_in_background()
