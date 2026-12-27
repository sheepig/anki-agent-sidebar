"""Reviewer control, card scheduling/state mutation, and note deletion MCP tool executors."""

from __future__ import annotations

from typing import Any

from ..anki_bridge.context import strip_html

_EASE_NAMES: dict[int, str] = {
    1: "again",
    2: "hard",
    3: "good",
    4: "easy",
}


def _has_collection_op(mw: Any) -> bool:
    if getattr(mw, "taskman", None) is None:
        return False
    try:
        from aqt.operations import CollectionOp  # noqa: F401
    except Exception:
        return False
    return True


def _refresh_reviewer_and_sidebar(controller: Any) -> None:
    mw = controller._mw
    reviewer = getattr(mw, "reviewer", None)
    if reviewer is not None and getattr(mw, "state", "") == "review":
        refresh = getattr(reviewer, "refresh_if_needed", None)
        if callable(refresh):
            try:
                refresh()
                if hasattr(mw, "fade_in_webview"):
                    mw.fade_in_webview()
            except Exception:
                pass
    controller._refresh_current_snapshot_from_reviewer()
    controller._push_context()


def _run_collection_mutation(
    controller: Any,
    mutate_fn: Any,
    *,
    undo_label: str,
) -> tuple[bool, str]:
    mw = controller._mw
    col = getattr(mw, "col", None)
    if col is None:
        return (False, "Anki collection is not open.")

    def _wrapped(c: Any) -> Any:
        undo_entry = c.add_custom_undo_entry(undo_label)
        mutate_fn(c)
        return c.merge_undo_entries(undo_entry)

    if _has_collection_op(mw):
        from aqt.operations import CollectionOp

        def _on_success(_changes: Any) -> None:
            _refresh_reviewer_and_sidebar(controller)

        op = CollectionOp(parent=mw, op=_wrapped).success(_on_success)
        op.run_in_background()
        return (True, "")

    try:
        _wrapped(col)
        _refresh_reviewer_and_sidebar(controller)
        return (True, "")
    except Exception as exc:
        return (False, str(exc))


def _active_card_summary(controller: Any) -> dict[str, Any]:
    controller._refresh_current_snapshot_from_reviewer()
    snap = controller._current_snapshot
    if snap is None:
        return {"hasActiveCard": False}
    return {
        "hasActiveCard": True,
        "cardId": snap.card_id,
        "noteId": snap.note_id,
        "deckName": snap.deck_name,
        "phase": snap.phase,
        "questionText": strip_html(snap.question_html),
        "answerText": strip_html(snap.answer_html),
        "plainFields": {k: strip_html(v) for k, v in snap.fields.items()},
    }


def _flip_reviewer_to_answer(reviewer: Any) -> tuple[bool, str]:
    show_answer = getattr(reviewer, "_showAnswer", None)
    if callable(show_answer):
        show_answer()
        return (True, "")
    on_enter = getattr(reviewer, "onEnterKey", None)
    if callable(on_enter):
        on_enter()
        return (True, "")
    return (False, "Active Reviewer does not expose a flip/show-answer handler.")


def _answer_card_headless_fallback(col: Any, card: Any, ease: int) -> tuple[bool, str]:
    sched = getattr(col, "sched", None)
    if sched is None or not hasattr(sched, "get_queued_cards"):
        return (False, "Reviewer does not expose '_answerCard' and scheduler fallback is unavailable.")
    try:
        from anki.scheduler.v3 import CardAnswer

        rating_map = {
            1: CardAnswer.AGAIN,
            2: CardAnswer.HARD,
            3: CardAnswer.GOOD,
            4: CardAnswer.EASY,
        }
        col.decks.select(card.did)
        queued = sched.get_queued_cards(fetch_limit=20)
        matched = next((q for q in queued.cards if int(q.card.id) == int(card.id)), None)
        if matched is None:
            return (False, f"Card {card.id} is not currently queued in the scheduler.")
        card.start_timer()
        ans = sched.build_answer(card=card, states=matched.states, rating=rating_map[ease])
        sched.answer_card(ans)
        return (True, "")
    except Exception as exc:
        return (False, f"Failed to answer card: {exc}")


def execute_reviewer_action(controller: Any, arguments: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    action = str(arguments.get("action", "") or "").strip().lower()
    mw = controller._mw
    col = getattr(mw, "col", None)
    reviewer = getattr(mw, "reviewer", None)
    mw_state = str(getattr(mw, "state", "") or "")

    if action == "undo":
        on_undo = getattr(mw, "onUndo", None)
        if callable(on_undo):
            on_undo()
        elif col is not None and hasattr(col, "undo"):
            col.undo()
        else:
            return ({"error": "Undo is unavailable (no Anki collection open)."}, True)
        _refresh_reviewer_and_sidebar(controller)
        return ({"status": "ok", "action": "undo", "reviewerState": str(getattr(mw, "state", "") or "")}, False)

    if action == "start_deck_review":
        if col is None:
            return ({"error": "Anki collection is not open."}, True)
        deck_name = str(arguments.get("deckName", "") or "").strip()
        if not deck_name:
            return ({"error": "Missing required 'deckName' for start_deck_review."}, True)
        did = col.decks.id_for_name(deck_name)
        if did is None:
            return ({"error": f"Deck not found: {deck_name}"}, True)
        col.decks.select(did)
        move_to_state = getattr(mw, "moveToState", None)
        if callable(move_to_state):
            move_to_state("review")
        _refresh_reviewer_and_sidebar(controller)
        return (
            {
                "status": "ok",
                "action": "start_deck_review",
                "deckId": int(did),
                "deckName": deck_name,
                "reviewerState": str(getattr(mw, "state", "") or ""),
                "card": _active_card_summary(controller),
            },
            False,
        )

    if reviewer is None or getattr(reviewer, "card", None) is None or (mw_state and mw_state != "review"):
        return (
            {
                "error": "No active card in Reviewer (open a deck in Review mode first).",
                "reviewerState": mw_state,
            },
            True,
        )

    card = reviewer.card
    rev_state = str(getattr(reviewer, "state", "") or "")

    if action == "show_answer":
        if rev_state == "answer":
            return (
                {
                    "status": "already_showing_answer",
                    "action": "show_answer",
                    "card": _active_card_summary(controller),
                },
                False,
            )
        ok, err = _flip_reviewer_to_answer(reviewer)
        if not ok:
            return ({"error": err}, True)
        controller._refresh_current_snapshot_from_reviewer()
        controller._push_context()
        return (
            {
                "status": "ok",
                "action": "show_answer",
                "card": _active_card_summary(controller),
            },
            False,
        )

    if action == "answer_card":
        raw_ease = arguments.get("ease")
        if isinstance(raw_ease, bool) or raw_ease not in (1, 2, 3, 4):
            return ({"error": "Parameter 'ease' must be 1 (Again), 2 (Hard), 3 (Good), or 4 (Easy)."}, True)
        ease = int(raw_ease)
        flip_if_needed = bool(arguments.get("flipIfNeeded", True))
        answered_cid = int(card.id)

        if rev_state != "answer":
            if not flip_if_needed:
                return (
                    {
                        "error": "Card is still on the question side. Call show_answer first or pass flipIfNeeded=true.",
                        "phase": rev_state or "question",
                    },
                    True,
                )
            ok, err = _flip_reviewer_to_answer(reviewer)
            if not ok and hasattr(reviewer, "_answerCard"):
                return ({"error": err}, True)

        answer_fn = getattr(reviewer, "_answerCard", None)
        if callable(answer_fn):
            answer_fn(ease)
            controller._refresh_current_snapshot_from_reviewer()
            controller._push_context()
            return (
                {
                    "status": "ok",
                    "action": "answer_card",
                    "answeredCardId": answered_cid,
                    "ease": ease,
                    "easeLabel": _EASE_NAMES[ease],
                },
                False,
            )

        if col is not None:
            ok, err = _answer_card_headless_fallback(col, card, ease)
            if not ok:
                return ({"error": err}, True)
            controller._refresh_current_snapshot_from_reviewer()
            controller._push_context()
            return (
                {
                    "status": "ok",
                    "action": "answer_card",
                    "answeredCardId": answered_cid,
                    "ease": ease,
                    "easeLabel": _EASE_NAMES[ease],
                },
                False,
            )
        return ({"error": "Unable to submit card answer in current environment."}, True)

    if action == "replay_audio":
        replay = getattr(reviewer, "replayAudio", None)
        if not callable(replay):
            return ({"error": "Reviewer does not expose replayAudio."}, True)
        replay()
        return ({"status": "ok", "action": "replay_audio", "cardId": int(card.id)}, False)

    if action in {"bury_card", "bury_note", "suspend_card", "suspend_note"}:
        cid = int(card.id)
        nid = int(card.nid)
        method_map = {
            "bury_card": "onBuryCard",
            "bury_note": "onBuryNote",
            "suspend_card": "onSuspendCard",
            "suspend_note": "onSuspend",
        }
        fn = getattr(reviewer, method_map[action], None)
        if callable(fn):
            fn()
            controller._refresh_current_snapshot_from_reviewer()
            controller._push_context()
            return ({"status": "ok", "action": action, "cardId": cid, "noteId": nid}, False)

        # Fallback via collection scheduler for headless environments
        def _fallback(c: Any) -> None:
            if action == "bury_card":
                c.sched.bury_cards([cid])
            elif action == "bury_note":
                c.sched.bury_notes([nid])
            elif action == "suspend_card":
                c.sched.suspend_cards([cid])
            else:
                c.sched.suspend_notes([nid])

        ok, err = _run_collection_mutation(controller, _fallback, undo_label=f"AI {action}")
        if not ok:
            return ({"error": err}, True)
        return ({"status": "ok", "action": action, "cardId": cid, "noteId": nid}, False)

    return ({"error": f"Unsupported reviewer_action: {action!r}"}, True)


def execute_update_card_state(controller: Any, arguments: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    col = getattr(controller._mw, "col", None)
    if col is None:
        return ({"error": "Anki collection is not open."}, True)

    controller._refresh_current_snapshot_from_reviewer()
    raw_cids = arguments.get("cardIds")
    card_ids: list[int] = []
    if raw_cids is None:
        if controller._current_snapshot is None:
            return ({"error": "No active card and no 'cardIds' provided."}, True)
        card_ids = [int(controller._current_snapshot.card_id)]
    elif isinstance(raw_cids, list) and raw_cids:
        for item in raw_cids:
            if isinstance(item, bool):
                return ({"error": f"Invalid cardId: {item!r}"}, True)
            try:
                card_ids.append(int(item))
            except (TypeError, ValueError):
                return ({"error": f"Invalid cardId: {item!r}"}, True)
    else:
        return ({"error": "'cardIds' must be a non-empty list of card IDs."}, True)

    flag_val = arguments.get("flag")
    if flag_val is not None:
        if isinstance(flag_val, bool) or not isinstance(flag_val, int) or not (0 <= flag_val <= 7):
            return ({"error": "'flag' must be an integer between 0 and 7."}, True)

    suspend_val = arguments.get("suspend")
    if suspend_val is not None and not isinstance(suspend_val, bool):
        return ({"error": "'suspend' must be a boolean."}, True)

    bury_val = arguments.get("bury")
    if bury_val is not None and not isinstance(bury_val, bool):
        return ({"error": "'bury' must be a boolean."}, True)

    deck_name = str(arguments.get("deckName", "") or "").strip()
    set_due_date = str(arguments.get("setDueDate", "") or "").strip()
    reset_as_new = bool(arguments.get("resetAsNew", False))

    if (
        flag_val is None
        and suspend_val is None
        and bury_val is None
        and not deck_name
        and not set_due_date
        and not reset_as_new
    ):
        return (
            {
                "error": (
                    "No state changes specified. Provide at least one of: "
                    "flag, suspend, bury, deckName, setDueDate, resetAsNew."
                )
            },
            True,
        )

    # Verify cards exist before mutating
    for cid in card_ids:
        try:
            col.get_card(cid)
        except Exception:
            return ({"error": f"Card {cid} not found."}, True)

    applied_ops: list[str] = []

    def _mutate(c: Any) -> None:
        if deck_name:
            did = c.decks.id_for_name(deck_name)
            if did is None:
                did = c.decks.add_normal_deck_with_name(deck_name).id
            c.set_deck(card_ids, did)
            applied_ops.append(f"deck={deck_name}")
        if reset_as_new:
            c.sched.reset_cards(card_ids)
            applied_ops.append("resetAsNew=true")
        if set_due_date:
            c.sched.set_due_date(card_ids, set_due_date)
            applied_ops.append(f"setDueDate={set_due_date}")
        if suspend_val is True:
            c.sched.suspend_cards(card_ids)
            applied_ops.append("suspend=true")
        elif suspend_val is False:
            c.sched.unsuspend_cards(card_ids)
            applied_ops.append("suspend=false")
        if bury_val is True:
            c.sched.bury_cards(card_ids)
            applied_ops.append("bury=true")
        elif bury_val is False:
            c.sched.unbury_cards(card_ids)
            applied_ops.append("bury=false")
        if flag_val is not None:
            c.set_user_flag_for_cards(flag_val, card_ids)
            applied_ops.append(f"flag={flag_val}")

    ok, err = _run_collection_mutation(controller, _mutate, undo_label="AI Update Card State")
    if not ok:
        return ({"error": err}, True)

    return (
        {
            "status": "applied",
            "cardIds": card_ids,
            "operations": applied_ops,
        },
        False,
    )


def execute_delete_notes(controller: Any, arguments: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    col = getattr(controller._mw, "col", None)
    if col is None:
        return ({"error": "Anki collection is not open."}, True)

    raw_nids = arguments.get("noteIds")
    if not isinstance(raw_nids, list) or not raw_nids:
        return ({"error": "'noteIds' must be a non-empty list of note IDs."}, True)

    note_ids: list[int] = []
    for item in raw_nids:
        if isinstance(item, bool):
            return ({"error": f"Invalid noteId: {item!r}"}, True)
        try:
            note_ids.append(int(item))
        except (TypeError, ValueError):
            return ({"error": f"Invalid noteId: {item!r}"}, True)

    existing_nids: list[int] = []
    for nid in note_ids:
        try:
            col.get_note(nid)
            existing_nids.append(nid)
        except Exception:
            continue

    if not existing_nids:
        return ({"error": f"None of the specified noteIds exist: {note_ids}"}, True)

    reason = str(arguments.get("reason", "") or "").strip() or "AI Delete Notes"

    def _mutate(c: Any) -> None:
        c.remove_notes(existing_nids)

    ok, err = _run_collection_mutation(controller, _mutate, undo_label=reason)
    if not ok:
        return ({"error": err}, True)

    return (
        {
            "status": "deleted",
            "deletedNoteIds": existing_nids,
            "count": len(existing_nids),
            "reason": reason,
        },
        False,
    )
