"""Embedded Anki MCP tool execution and note-proposal UI command handlers."""

from __future__ import annotations

import concurrent.futures
from typing import Any

from .anki_bridge.mutations import (
    NewCardProposal,
    NoteFieldPatch,
    NotePatchProposal,
    apply_new_card_with_collection_op,
    apply_proposal_with_collection_op,
    compute_patched_field_value,
)
from .mcp.audio_tools import execute_play_audio_tool
from .mcp.control_tools import (
    execute_delete_notes,
    execute_reviewer_action,
    execute_update_card_state,
)
from .mcp.read_tools import (
    execute_get_card_or_note,
    execute_get_current_card,
    execute_get_study_history,
    execute_list_decks,
    execute_list_note_types,
    execute_search_cards,
    execute_search_notes,
)

PROPOSAL_ACTIONS = frozenset(
    {
        "apply_note_patch",
        "dismiss_note_patch",
        "apply_new_card",
        "dismiss_new_card",
    }
)


def _resolve_field_name(requested: str, available_fields: dict[str, str]) -> str | None:
    if requested in available_fields:
        return requested
    lower_map = {k.lower(): k for k in available_fields.keys()}
    return lower_map.get(requested.strip().lower())


def _read_note_fields_and_tags(controller: Any, note_id: int) -> tuple[dict[str, str], list[str]] | None:
    col = getattr(controller._mw, "col", None)
    if col is not None:
        try:
            note = col.get_note(note_id)
            return ({name: str(note[name]) for name in note.keys()}, list(note.tags))
        except Exception:
            pass
    snap = controller._current_snapshot
    if snap is not None and snap.note_id == note_id:
        return (dict(snap.fields), list(snap.tags))
    return None


def _execute_propose_note_patch(
    controller: Any,
    arguments: dict[str, Any],
    *,
    placement: str = "",
) -> tuple[dict[str, Any], bool]:
    controller._refresh_current_snapshot_from_reviewer()
    raw_nid = arguments.get("noteId")
    if raw_nid is None:
        if controller._current_snapshot is None:
            return ({"error": "No active card and no noteId provided."}, True)
        note_id = int(controller._current_snapshot.note_id)
    else:
        try:
            note_id = int(raw_nid)
        except (TypeError, ValueError):
            return ({"error": f"Invalid noteId: {raw_nid!r}"}, True)

    loaded = _read_note_fields_and_tags(controller, note_id)
    if loaded is None:
        return ({"error": f"Note {note_id} not found."}, True)
    current_fields, existing_tags = loaded

    patches: list[NoteFieldPatch] = []
    raw_fields = arguments.get("fields")
    if isinstance(raw_fields, dict):
        for req_name, new_val in raw_fields.items():
            matched = _resolve_field_name(str(req_name), current_fields)
            if matched is None:
                return (
                    {
                        "error": f"Field '{req_name}' not found on note {note_id}.",
                        "availableFields": list(current_fields.keys()),
                    },
                    True,
                )
            before = current_fields[matched]
            after = str(new_val)
            patches.append(NoteFieldPatch(field_name=matched, operation="replace", before=before, after=after))

    single_field = str(arguments.get("fieldName", "")).strip()
    if single_field:
        matched = _resolve_field_name(single_field, current_fields)
        if matched is None:
            return (
                {
                    "error": f"Field '{single_field}' not found on note {note_id}.",
                    "availableFields": list(current_fields.keys()),
                },
                True,
            )
        operation = str(arguments.get("operation", "replace")).strip().lower()
        if operation not in {"replace", "append"}:
            operation = "replace"
        content = str(arguments.get("content", ""))
        before = current_fields[matched]
        after = compute_patched_field_value(before, content, operation)
        patches.append(NoteFieldPatch(field_name=matched, operation=operation, before=before, after=after))

    raw_tags = arguments.get("addTags") or arguments.get("tags") or []
    add_tags = [
        str(tag).strip()
        for tag in raw_tags
        if isinstance(tag, str) and tag.strip() and tag.strip() not in existing_tags
    ]
    raw_remove_tags = arguments.get("removeTags") or []
    remove_tags = [
        str(tag).strip()
        for tag in raw_remove_tags
        if isinstance(tag, str) and tag.strip() and tag.strip() in existing_tags
    ]

    if not patches and not add_tags and not remove_tags:
        return (
            {
                "error": (
                    "No field updates or tag changes specified. "
                    "Provide 'fields', 'fieldName' + 'content', 'addTags', or 'removeTags'."
                ),
                "availableFields": list(current_fields.keys()),
            },
            True,
        )

    reason = str(arguments.get("reason", "")).strip() or "Update note fields"
    proposal = NotePatchProposal(
        note_id=note_id,
        reason=reason,
        field_patches=patches,
        add_tags=add_tags,
        remove_tags=remove_tags,
    )
    controller._note_proposals[proposal.proposal_id] = proposal

    if not controller._config.permissions.require_confirm_note_write:
        applied_ok, err = _apply_note_patch_sync_or_op(controller, proposal)
        if not applied_ok:
            return ({"error": err or "Failed to update note."}, True)
        ui_payload = proposal.to_ui_dict()
        if placement:
            ui_payload["placement"] = placement
        controller._push_ui_event("note_patch_proposal", ui_payload)
        return (
            {
                "status": "applied",
                "proposalId": proposal.proposal_id,
                "noteId": note_id,
                "updatedFields": [p.field_name for p in patches],
                "addedTags": add_tags,
                "removedTags": remove_tags,
            },
            False,
        )

    ui_payload = proposal.to_ui_dict()
    if placement:
        ui_payload["placement"] = placement
    controller._push_ui_event("note_patch_proposal", ui_payload)
    return (
        {
            "status": "pending_user_approval",
            "proposalId": proposal.proposal_id,
            "noteId": note_id,
            "updatedFields": [p.field_name for p in patches],
            "addedTags": add_tags,
            "removedTags": remove_tags,
            "message": "Diff preview card shown in the Anki sidebar. Ask the user to click Apply to save changes.",
        },
        False,
    )


def _execute_propose_new_card(controller: Any, arguments: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    controller._refresh_current_snapshot_from_reviewer()
    raw_fields = arguments.get("fields")
    if not isinstance(raw_fields, dict) or not raw_fields:
        return ({"error": "Missing non-empty 'fields' object."}, True)

    deck_name = str(arguments.get("deckName", "")).strip() or controller._active_deck_name()
    snap = controller._current_snapshot
    note_type = str(arguments.get("noteType", "")).strip() or (snap.note_type if snap else "Basic")
    fields = {str(k): str(v) for k, v in raw_fields.items() if str(k).strip()}
    tags = [str(t).strip() for t in (arguments.get("tags") or []) if isinstance(t, str) and t.strip()]
    reason = str(arguments.get("reason", "")).strip() or "Add new Anki card"

    proposal = NewCardProposal(
        deck_name=deck_name,
        note_type=note_type,
        fields=fields,
        tags=tags,
        reason=reason,
    )
    controller._new_card_proposals[proposal.proposal_id] = proposal

    if not controller._config.permissions.require_confirm_note_write:
        applied_ok, err = _apply_new_card_sync_or_op(controller, proposal)
        if not applied_ok:
            return ({"error": err or "Failed to create new card."}, True)
        controller._push_ui_event("new_card_proposal", proposal.to_ui_dict())
        return (
            {
                "status": "applied",
                "proposalId": proposal.proposal_id,
                "createdNoteId": proposal.created_note_id,
                "deckName": deck_name,
                "noteType": note_type,
            },
            False,
        )

    controller._push_ui_event("new_card_proposal", proposal.to_ui_dict())
    return (
        {
            "status": "pending_user_approval",
            "proposalId": proposal.proposal_id,
            "deckName": deck_name,
            "noteType": note_type,
            "message": "New card preview shown in the Anki sidebar for user approval.",
        },
        False,
    )


_BACKGROUND_READ_TOOLS: dict[str, Any] = {
    "get_card_or_note": execute_get_card_or_note,
    "search_cards": execute_search_cards,
    "search_notes": execute_search_notes,
    "list_decks": execute_list_decks,
    "list_note_types": execute_list_note_types,
    "get_study_history": execute_get_study_history,
}

BACKGROUND_QUERY_OP_TIMEOUT = 30.0


def _resolve_query_op_class(mw: Any) -> Any | None:
    """Return aqt.operations.QueryOp when running inside live Anki Desktop."""
    if getattr(mw, "taskman", None) is None:
        return None
    try:
        import aqt
        from aqt.operations import QueryOp
    except Exception:
        return None
    if getattr(aqt, "mw", None) is not mw:
        return None
    return QueryOp


def _execute_read_tool_in_background(
    controller: Any,
    query_op_cls: Any,
    tool_fn: Any,
    arguments: dict[str, Any],
    *,
    timeout: float = BACKGROUND_QUERY_OP_TIMEOUT,
) -> tuple[dict[str, Any], bool]:
    """Run a pure collection read tool via Anki QueryOp so the Qt main thread never blocks."""
    fut: concurrent.futures.Future[tuple[dict[str, Any], bool]] = concurrent.futures.Future()

    def _start() -> None:
        try:
            def _op(col: Any) -> tuple[dict[str, Any], bool]:
                return tool_fn(controller, arguments, col=col)

            def _on_success(result: tuple[dict[str, Any], bool]) -> None:
                if not fut.done():
                    fut.set_result(result)

            def _on_failure(exc: Exception) -> None:
                if not fut.done():
                    fut.set_result(({"error": str(exc)}, True))

            op = query_op_cls(parent=controller._mw, op=_op, success=_on_success)
            if hasattr(op, "failure"):
                op = op.failure(_on_failure)
            op.run_in_background()
        except Exception as exc:
            if not fut.done():
                fut.set_result(({"error": str(exc)}, True))

    controller._run_on_main(_start)
    return fut.result(timeout=timeout)


def execute_anki_mcp_tool(
    controller: Any,
    tool_name: str,
    arguments: dict[str, Any],
) -> tuple[dict[str, Any], bool]:
    """Execute an Anki MCP tool safely (background QueryOp for pure reads, main thread otherwise)."""
    if not controller._config.permissions.is_mcp_tool_enabled(tool_name):
        return (
            {
                "error": f"MCP tool '{tool_name}' is disabled in Anki Agent Sidebar settings.",
                "tool": tool_name,
                "disabled": True,
            },
            True,
        )

    bg_tool = _BACKGROUND_READ_TOOLS.get(tool_name)
    if bg_tool is not None:
        query_op_cls = _resolve_query_op_class(controller._mw)
        if query_op_cls is not None:
            return _execute_read_tool_in_background(controller, query_op_cls, bg_tool, arguments)

    def _run_on_main() -> tuple[dict[str, Any], bool]:
        if bg_tool is not None:
            return bg_tool(controller, arguments)
        if tool_name == "get_current_card":
            return execute_get_current_card(controller, arguments)
        if tool_name == "reviewer_action":
            return execute_reviewer_action(controller, arguments)
        if tool_name == "play_audio":
            return execute_play_audio_tool(controller, arguments)
        if tool_name == "update_card_state":
            return execute_update_card_state(controller, arguments)
        if tool_name == "delete_notes":
            return execute_delete_notes(controller, arguments)
        if tool_name == "propose_note_patch":
            return _execute_propose_note_patch(controller, arguments)
        if tool_name == "add_tags":
            return _execute_propose_note_patch(
                controller,
                {
                    "noteId": arguments.get("noteId"),
                    "addTags": arguments.get("tags") or [],
                    "reason": arguments.get("reason") or "Add tags",
                },
            )
        if tool_name == "propose_new_card":
            return _execute_propose_new_card(controller, arguments)
        return ({"error": f"Unknown Anki MCP tool: {tool_name}"}, True)

    return controller._call_on_main_sync(_run_on_main)


def apply_inline_note_patches(
    controller: Any,
    patches: list[dict[str, Any]],
) -> list[tuple[dict[str, Any], bool]]:
    """Process single-turn inline ```anki-patch blocks on the Qt main thread."""

    def _run_on_main() -> list[tuple[dict[str, Any], bool]]:
        return [
            _execute_propose_note_patch(controller, patch, placement="after")
            for patch in patches
        ]

    return controller._call_on_main_sync(_run_on_main)


def _refresh_after_note_write(controller: Any) -> None:
    controller._refresh_current_snapshot_from_reviewer()
    controller._push_context()


def _apply_note_patch_sync_or_op(controller: Any, proposal: NotePatchProposal) -> tuple[bool, str]:
    col = getattr(controller._mw, "col", None)
    if col is None:
        return (False, "Anki collection is not open.")
    try:
        from aqt.operations import CollectionOp  # noqa: F401
        has_collection_op = getattr(controller._mw, "taskman", None) is not None
    except Exception:
        has_collection_op = False

    if has_collection_op:
        def _done(done_prop: NotePatchProposal) -> None:
            _refresh_after_note_write(controller)
            controller._push_ui_event(
                "proposal_status",
                {"proposalId": done_prop.proposal_id, "status": "applied"},
            )

        def _err(exc: Exception) -> None:
            controller._push_ui_event(
                "proposal_status",
                {"proposalId": proposal.proposal_id, "status": "error", "error": str(exc)},
            )

        apply_proposal_with_collection_op(controller._mw, proposal, on_done=_done, on_error=_err)
        proposal.status = "applied"
        return (True, "")

    # Direct fallback for headless collection integration tests without Qt taskman.
    try:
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
        col.update_note(note)
        proposal.status = "applied"
        _refresh_after_note_write(controller)
        return (True, "")
    except Exception as exc:
        return (False, str(exc))


def _apply_new_card_sync_or_op(controller: Any, proposal: NewCardProposal) -> tuple[bool, str]:
    col = getattr(controller._mw, "col", None)
    if col is None:
        return (False, "Anki collection is not open.")
    try:
        from aqt.operations import CollectionOp  # noqa: F401
        has_collection_op = getattr(controller._mw, "taskman", None) is not None
    except Exception:
        has_collection_op = False

    if has_collection_op:
        def _done(done_prop: NewCardProposal) -> None:
            controller._push_ui_event(
                "proposal_status",
                {
                    "proposalId": done_prop.proposal_id,
                    "status": "applied",
                    "createdNoteId": done_prop.created_note_id,
                },
            )

        def _err(exc: Exception) -> None:
            controller._push_ui_event(
                "proposal_status",
                {"proposalId": proposal.proposal_id, "status": "error", "error": str(exc)},
            )

        apply_new_card_with_collection_op(controller._mw, proposal, on_done=_done, on_error=_err)
        proposal.status = "applied"
        return (True, "")

    try:
        model = col.models.by_name(proposal.note_type)
        if model is None:
            return (False, f"Unknown Anki note type: {proposal.note_type}")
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
        col.add_note(note, did)
        proposal.created_note_id = int(note.id)
        proposal.status = "applied"
        return (True, "")
    except Exception as exc:
        return (False, str(exc))


def handle_proposal_command(controller: Any, message: dict[str, Any]) -> bool:
    """Handle sidebar Apply/Dismiss commands for note patch and new card proposals."""
    action = str(message.get("action", ""))
    if action not in PROPOSAL_ACTIONS:
        return False

    proposal_id = str(message.get("proposalId", "")).strip()
    if not proposal_id:
        return True

    if action == "apply_note_patch":
        proposal = controller._note_proposals.get(proposal_id)
        if proposal is None or proposal.status == "applied":
            return True
        ok, err = _apply_note_patch_sync_or_op(controller, proposal)
        if not ok:
            controller._push_ui_event(
                "proposal_status",
                {"proposalId": proposal_id, "status": "error", "error": err},
            )
        elif getattr(controller._mw, "taskman", None) is None:
            controller._push_ui_event(
                "proposal_status",
                {"proposalId": proposal_id, "status": "applied"},
            )
        return True

    if action == "dismiss_note_patch":
        proposal = controller._note_proposals.get(proposal_id)
        if proposal is not None and proposal.status == "pending":
            proposal.status = "rejected"
        controller._push_ui_event("proposal_status", {"proposalId": proposal_id, "status": "rejected"})
        return True

    if action == "apply_new_card":
        proposal = controller._new_card_proposals.get(proposal_id)
        if proposal is None or proposal.status == "applied":
            return True
        ok, err = _apply_new_card_sync_or_op(controller, proposal)
        if not ok:
            controller._push_ui_event(
                "proposal_status",
                {"proposalId": proposal_id, "status": "error", "error": err},
            )
        elif getattr(controller._mw, "taskman", None) is None:
            controller._push_ui_event(
                "proposal_status",
                {
                    "proposalId": proposal_id,
                    "status": "applied",
                    "createdNoteId": proposal.created_note_id,
                },
            )
        return True

    if action == "dismiss_new_card":
        proposal = controller._new_card_proposals.get(proposal_id)
        if proposal is not None and proposal.status == "pending":
            proposal.status = "rejected"
        controller._push_ui_event("proposal_status", {"proposalId": proposal_id, "status": "rejected"})
        return True

    return False
