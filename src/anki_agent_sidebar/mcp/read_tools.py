"""Read-only Anki MCP tool executors: full card/note data, search, decks, note types, and study history."""

from __future__ import annotations

import datetime
import time
from pathlib import Path
from typing import Any

from ..anki_bridge.context import (
    CardContextSnapshot,
    extract_snapshot_from_anki_card,
    strip_html,
)

_EASE_LABELS: dict[int, str] = {
    1: "again",
    2: "hard",
    3: "good",
    4: "easy",
}

_REVLOG_TYPE_LABELS: dict[int, str] = {
    0: "learn",
    1: "review",
    2: "relearn",
    3: "filtered",
    4: "manual",
}


def card_state_label(card_type: int, queue: int) -> str:
    if queue == -1:
        return "suspended"
    if queue in (-2, -3):
        return "buried"
    if queue == 0:
        return "new"
    if queue in (1, 3):
        return "relearning" if card_type == 3 else "learning"
    if queue == 2:
        return "review"
    return "unknown"


def _clamp_int(raw: Any, default: int, minimum: int, maximum: int) -> int:
    try:
        val = int(raw)
    except (TypeError, ValueError):
        return default
    return max(minimum, min(maximum, val))


def _media_dir_for_col(col: Any) -> str:
    if col is None:
        return ""
    media = getattr(col, "media", None)
    if media is None or not hasattr(media, "dir"):
        return ""
    try:
        return str(media.dir() or "")
    except Exception:
        return ""


def _resolve_media_paths(media_refs: list[str], media_dir: str) -> list[dict[str, Any]]:
    if not media_refs:
        return []
    base = Path(media_dir) if media_dir else None
    out: list[dict[str, Any]] = []
    for name in media_refs:
        entry: dict[str, Any] = {"name": name}
        if base is not None:
            full = base / name
            entry["path"] = str(full)
            try:
                entry["exists"] = full.is_file()
            except OSError:
                entry["exists"] = False
        out.append(entry)
    return out


def _query_card_revlog(col: Any, card_id: int, limit: int) -> list[dict[str, Any]]:
    if col is None or getattr(col, "db", None) is None or limit <= 0:
        return []
    try:
        rows = col.db.all(
            "select id, ease, ivl, lastIvl, factor, time, type "
            "from revlog where cid = ? order by id desc limit ?",
            int(card_id),
            int(limit),
        )
    except Exception:
        return []
    out: list[dict[str, Any]] = []
    for r in reversed(rows):
        ts_ms = int(r[0])
        ease_val = int(r[1])
        rtype = int(r[6])
        out.append(
            {
                "timestampMs": ts_ms,
                "isoTime": _ts_ms_to_iso(ts_ms),
                "ease": ease_val,
                "easeLabel": _EASE_LABELS.get(ease_val, "unknown"),
                "interval": int(r[2]),
                "lastInterval": int(r[3]),
                "factor": int(r[4]),
                "timeMs": int(r[5]),
                "type": rtype,
                "typeLabel": _REVLOG_TYPE_LABELS.get(rtype, "unknown"),
            }
        )
    return out


def _ts_ms_to_iso(ts_ms: int) -> str:
    try:
        dt = datetime.datetime.fromtimestamp(ts_ms / 1000.0, tz=datetime.timezone.utc).astimezone()
        return dt.isoformat(timespec="seconds")
    except Exception:
        return ""


def _next_intervals_preview(mw: Any, col: Any) -> dict[str, str] | None:
    reviewer = getattr(mw, "reviewer", None)
    v3 = getattr(reviewer, "_v3", None) if reviewer is not None else None
    states = getattr(v3, "states", None) if v3 is not None else None
    sched = getattr(col, "sched", None) if col is not None else None
    if states is None or sched is None or not hasattr(sched, "describe_next_states"):
        return None
    try:
        labels = list(sched.describe_next_states(states))
        names = ("again", "hard", "good", "easy")
        return {names[i]: str(labels[i]) for i in range(min(len(names), len(labels)))}
    except Exception:
        return None


def _filter_requested_fields(
    raw_fields: dict[str, str],
    requested_fields: list[str] | None,
) -> tuple[dict[str, str], list[str]]:
    """Filter fields case-insensitively when specific field names are requested."""
    if not requested_fields:
        return (dict(raw_fields), [])
    lower_map = {k.lower(): k for k in raw_fields}
    selected: dict[str, str] = {}
    missing: list[str] = []
    for raw_name in requested_fields:
        name = str(raw_name).strip()
        if not name:
            continue
        matched = name if name in raw_fields else lower_map.get(name.lower())
        if matched is None:
            missing.append(name)
        elif matched not in selected:
            selected[matched] = raw_fields[matched]
    return (selected, missing)


def _build_snapshot_payload(
    snap: CardContextSnapshot,
    *,
    col: Any,
    scope: str = "full",
    include_revlog: bool = True,
    revlog_limit: int = 50,
    extra_card: Any = None,
    requested_fields: list[str] | None = None,
) -> dict[str, Any]:
    selected_fields, missing_fields = _filter_requested_fields(snap.fields, requested_fields)

    if scope in {"fields", "auto"}:
        payload: dict[str, Any] = {
            "cardId": snap.card_id,
            "noteId": snap.note_id,
            "deckId": snap.deck_id,
            "deckName": snap.deck_name,
            "noteType": snap.note_type,
            "phase": snap.phase,
            "fields": selected_fields,
            "tags": list(snap.tags),
        }
        if missing_fields:
            payload["missingFields"] = missing_fields
            payload["availableFields"] = list(snap.fields.keys())
        if include_revlog:
            if col is not None and getattr(col, "db", None) is not None:
                payload["reviewHistory"] = _query_card_revlog(col, snap.card_id, revlog_limit)
            else:
                payload["reviewHistory"] = list(snap.review_history[-revlog_limit:]) if revlog_limit > 0 else []
        return payload

    media_dir = _media_dir_for_col(col)
    left_val = int(getattr(extra_card, "left", 0)) if extra_card is not None else 0
    odid_val = int(getattr(extra_card, "odid", 0)) if extra_card is not None else 0
    odue_val = int(getattr(extra_card, "odue", 0)) if extra_card is not None else 0

    payload = {
        "cardId": snap.card_id,
        "noteId": snap.note_id,
        "deckId": snap.deck_id,
        "deckName": snap.deck_name,
        "noteType": snap.note_type,
        "modelId": snap.model_id,
        "phase": snap.phase,
        "templateOrd": snap.template_ord,
        "templateName": snap.template_name,
        "fields": selected_fields,
        "plainFields": {k: strip_html(v) for k, v in selected_fields.items()},
        "questionText": strip_html(snap.question_html),
        "answerText": strip_html(snap.answer_html),
        "tags": list(snap.tags),
        "reviewStats": {
            "stateLabel": card_state_label(snap.card_type, snap.queue),
            "reps": snap.reps,
            "lapses": snap.lapses,
            "intervalDays": snap.interval,
            "easeFactor": snap.ease_factor,
            "cardType": snap.card_type,
            "queue": snap.queue,
            "due": snap.due,
            "flags": snap.flags,
            "left": left_val,
            "originalDeckId": odid_val,
            "originalDue": odue_val,
        },
        "mediaRefs": list(snap.media_refs),
    }
    if missing_fields:
        payload["missingFields"] = missing_fields
        payload["availableFields"] = list(snap.fields.keys())

    if scope != "compact":
        payload["questionHtml"] = snap.question_html
        payload["answerHtml"] = snap.answer_html
        payload["templateCss"] = snap.template_css
        payload["customData"] = snap.custom_data
        payload["noteGuid"] = snap.note_guid
        payload["noteMod"] = snap.note_mod
        if media_dir:
            payload["mediaDir"] = media_dir
        if snap.media_refs:
            payload["mediaPaths"] = _resolve_media_paths(snap.media_refs, media_dir)

    if include_revlog:
        if col is not None and getattr(col, "db", None) is not None:
            payload["reviewHistory"] = _query_card_revlog(col, snap.card_id, revlog_limit)
        else:
            payload["reviewHistory"] = list(snap.review_history[-revlog_limit:]) if revlog_limit > 0 else []

    return payload


def execute_get_current_card(controller: Any, arguments: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    controller._refresh_current_snapshot_from_reviewer()
    snap = controller._current_snapshot
    mw_state = str(getattr(controller._mw, "state", "") or "")
    if snap is None:
        return (
            {
                "hasActiveCard": False,
                "reviewerState": mw_state,
                "error": "No Anki card is currently open in the Reviewer.",
            },
            True,
        )

    col = getattr(controller._mw, "col", None)
    reviewer = getattr(controller._mw, "reviewer", None)
    live_card = getattr(reviewer, "card", None) if reviewer is not None else None
    scope = str(arguments.get("scope", "fields") or "fields").strip().lower()
    if scope not in {"fields", "compact", "full", "auto"}:
        scope = "fields"
    include_revlog = bool(arguments.get("includeReviewHistory", False))
    revlog_limit = _clamp_int(arguments.get("reviewHistoryLimit", 50), 50, 0, 500)
    raw_fields = arguments.get("fields")
    requested_fields = [str(f) for f in raw_fields] if isinstance(raw_fields, list) else None

    result = _build_snapshot_payload(
        snap,
        col=col,
        scope=scope,
        include_revlog=include_revlog,
        revlog_limit=revlog_limit,
        extra_card=live_card,
        requested_fields=requested_fields,
    )
    result["hasActiveCard"] = True
    result["reviewerState"] = mw_state
    if scope == "full":
        next_intervals = _next_intervals_preview(controller._mw, col)
        if next_intervals:
            result["nextIntervals"] = next_intervals
    return (result, False)


def execute_get_card_or_note(
    controller: Any,
    arguments: dict[str, Any],
    *,
    col: Any = None,
) -> tuple[dict[str, Any], bool]:
    col = col if col is not None else getattr(controller._mw, "col", None)
    if col is None:
        return ({"error": "Anki collection is not open."}, True)

    raw_cid = arguments.get("cardId")
    raw_nid = arguments.get("noteId")
    if raw_cid is None and raw_nid is None:
        return ({"error": "Provide either 'cardId' or 'noteId'."}, True)

    include_revlog = bool(arguments.get("includeReviewHistory", True))
    revlog_limit = _clamp_int(arguments.get("reviewHistoryLimit", 50), 50, 0, 500)

    if raw_cid is not None:
        try:
            card_id = int(raw_cid)
        except (TypeError, ValueError):
            return ({"error": f"Invalid cardId: {raw_cid!r}"}, True)
        try:
            card = col.get_card(card_id)
        except Exception as exc:
            return ({"error": f"Card {card_id} not found: {exc}"}, True)

        snap = extract_snapshot_from_anki_card(card, phase="answer", review_history_limit=revlog_limit)
        data = _build_snapshot_payload(
            snap,
            col=col,
            scope="full",
            include_revlog=include_revlog,
            revlog_limit=revlog_limit,
            extra_card=card,
        )
        try:
            data["siblingCardIds"] = [int(c.id) for c in card.note().cards()]
        except Exception:
            data["siblingCardIds"] = [int(card.id)]
        return (data, False)

    try:
        note_id = int(raw_nid)
    except (TypeError, ValueError):
        return ({"error": f"Invalid noteId: {raw_nid!r}"}, True)
    try:
        note = col.get_note(note_id)
    except Exception as exc:
        return ({"error": f"Note {note_id} not found: {exc}"}, True)

    nt = note.note_type() or {}
    raw_fields = {name: str(note[name]) for name in note.keys()}
    cards_out: list[dict[str, Any]] = []
    for c in note.cards():
        snap = extract_snapshot_from_anki_card(c, phase="answer", review_history_limit=revlog_limit)
        cards_out.append(
            _build_snapshot_payload(
                snap,
                col=col,
                scope="full",
                include_revlog=include_revlog,
                revlog_limit=revlog_limit,
                extra_card=c,
            )
        )
    return (
        {
            "noteId": int(note.id),
            "noteGuid": str(getattr(note, "guid", "")),
            "noteMod": int(getattr(note, "mod", 0)),
            "noteType": str(nt.get("name", "")),
            "modelId": int(nt.get("id", getattr(note, "mid", 0))),
            "tags": list(note.tags),
            "fields": raw_fields,
            "plainFields": {k: strip_html(v) for k, v in raw_fields.items()},
            "cards": cards_out,
        },
        False,
    )


def execute_search_cards(
    controller: Any,
    arguments: dict[str, Any],
    *,
    col: Any = None,
) -> tuple[dict[str, Any], bool]:
    col = col if col is not None else getattr(controller._mw, "col", None)
    if col is None:
        return ({"error": "Anki collection is not open."}, True)

    query = str(arguments.get("query", "")).strip()
    limit = _clamp_int(arguments.get("limit", 20), 20, 1, 100)
    offset = _clamp_int(arguments.get("offset", 0), 0, 0, 100_000)
    sort_by = str(arguments.get("sortBy", "default") or "default").strip().lower()
    reverse = bool(arguments.get("reverse", False))
    include_fields = bool(arguments.get("includeFields", True))

    try:
        all_cids = [int(cid) for cid in col.find_cards(query)]
    except Exception as exc:
        return ({"error": f"Card search failed: {exc}"}, True)

    total_count = len(all_cids)
    if sort_by != "default" and all_cids and getattr(col, "db", None) is not None:
        col_map = {
            "lapses": "lapses",
            "interval": "ivl",
            "reps": "reps",
            "due": "due",
            "mod": "mod",
            "created": "id",
        }
        sql_col = col_map.get(sort_by)
        if sql_col:
            direction = "DESC" if reverse else "ASC"
            id_list = ",".join(str(cid) for cid in all_cids)
            try:
                all_cids = [
                    int(r[0])
                    for r in col.db.all(
                        f"SELECT id FROM cards WHERE id IN ({id_list}) ORDER BY {sql_col} {direction}, id ASC"
                    )
                ]
            except Exception:
                pass
    elif reverse:
        all_cids.reverse()

    page_cids = all_cids[offset : offset + limit]
    cards_out: list[dict[str, Any]] = []
    for cid in page_cids:
        try:
            card = col.get_card(cid)
            note = card.note()
            nt = note.note_type() or {}
            deck = col.decks.get(card.did)
            deck_name = str(deck.get("name", "")) if isinstance(deck, dict) else ""
            ord_idx = int(getattr(card, "ord", 0))
            tmpls = nt.get("tmpls") or []
            tmpl_name = (
                str(tmpls[ord_idx].get("name", ""))
                if isinstance(tmpls, list) and 0 <= ord_idx < len(tmpls) and isinstance(tmpls[ord_idx], dict)
                else ""
            )
            card_type = int(getattr(card, "type", 0))
            queue = int(getattr(card, "queue", 0))
            item: dict[str, Any] = {
                "cardId": int(card.id),
                "noteId": int(note.id),
                "deckId": int(getattr(card, "did", 0)),
                "deckName": deck_name,
                "noteType": str(nt.get("name", "")),
                "templateOrd": ord_idx,
                "templateName": tmpl_name,
                "tags": list(note.tags),
                "reviewStats": {
                    "stateLabel": card_state_label(card_type, queue),
                    "reps": int(getattr(card, "reps", 0)),
                    "lapses": int(getattr(card, "lapses", 0)),
                    "intervalDays": int(getattr(card, "ivl", 0)),
                    "easeFactor": int(getattr(card, "factor", 0)),
                    "cardType": card_type,
                    "queue": queue,
                    "due": int(getattr(card, "due", 0)),
                    "flags": int(getattr(card, "flags", 0)),
                },
            }
            if include_fields:
                raw_fields = {name: str(note[name]) for name in note.keys()}
                item["fields"] = raw_fields
                item["plainFields"] = {k: strip_html(v) for k, v in raw_fields.items()}
            cards_out.append(item)
        except Exception:
            continue

    return (
        {
            "query": query,
            "totalCount": total_count,
            "offset": offset,
            "count": len(cards_out),
            "cards": cards_out,
        },
        False,
    )


def execute_search_notes(
    controller: Any,
    arguments: dict[str, Any],
    *,
    col: Any = None,
) -> tuple[dict[str, Any], bool]:
    query = str(arguments.get("query", "")).strip()
    if not query:
        return ({"error": "Missing required 'query' parameter."}, True)
    limit = _clamp_int(arguments.get("limit", 10), 10, 1, 100)
    offset = _clamp_int(arguments.get("offset", 0), 0, 0, 100_000)
    col = col if col is not None else getattr(controller._mw, "col", None)
    if col is None:
        return ({"error": "Anki collection is not open."}, True)

    all_nids = list(col.find_notes(query))
    page_nids = all_nids[offset : offset + limit]
    notes: list[dict[str, Any]] = []
    for nid in page_nids:
        try:
            note = col.get_note(nid)
            nt = note.note_type() or {}
            raw_fields = {name: str(note[name]) for name in note.keys()}
            notes.append(
                {
                    "noteId": int(note.id),
                    "noteType": str(nt.get("name", "")),
                    "tags": list(note.tags),
                    "cardIds": [int(c.id) for c in note.cards()],
                    "fields": raw_fields,
                    "plainFields": {k: strip_html(v) for k, v in raw_fields.items()},
                }
            )
        except Exception:
            continue
    return (
        {
            "query": query,
            "totalCount": len(all_nids),
            "offset": offset,
            "count": len(notes),
            "notes": notes,
        },
        False,
    )


def _flatten_deck_tree(node: Any, prefix: str, out: list[dict[str, Any]], current_did: int) -> None:
    children = getattr(node, "children", None) or []
    for child in children:
        short_name = str(getattr(child, "name", "") or "")
        full_name = f"{prefix}::{short_name}" if prefix else short_name
        did = int(getattr(child, "deck_id", 0))
        out.append(
            {
                "deckId": did,
                "name": full_name,
                "level": int(getattr(child, "level", 1)),
                "isCurrent": did == current_did,
                "isFiltered": bool(getattr(child, "filtered", False)),
                "newCount": int(getattr(child, "new_count", 0)),
                "learnCount": int(getattr(child, "learn_count", 0)),
                "reviewCount": int(getattr(child, "review_count", 0)),
                "totalInDeck": int(getattr(child, "total_in_deck", 0)),
                "totalIncludingChildren": int(getattr(child, "total_including_children", 0)),
            }
        )
        _flatten_deck_tree(child, full_name, out, current_did)


def execute_list_decks(
    controller: Any,
    arguments: dict[str, Any],
    *,
    col: Any = None,
) -> tuple[dict[str, Any], bool]:
    col = col if col is not None else getattr(controller._mw, "col", None)
    if col is None:
        return ({"error": "Anki collection is not open."}, True)

    include_counts = bool(arguments.get("includeCounts", True))
    name_filter = str(arguments.get("nameFilter", "") or "").strip().lower()

    current_did = 0
    try:
        cur = col.decks.current()
        if isinstance(cur, dict):
            current_did = int(cur.get("id", 0))
    except Exception:
        pass

    decks: list[dict[str, Any]] = []
    if include_counts and hasattr(getattr(col, "sched", None), "deck_due_tree"):
        try:
            tree = col.sched.deck_due_tree()
            _flatten_deck_tree(tree, "", decks, current_did)
        except Exception:
            decks = []

    if not decks:
        try:
            for entry in col.decks.all_names_and_ids():
                did = int(getattr(entry, "id", 0))
                name = str(getattr(entry, "name", ""))
                decks.append(
                    {
                        "deckId": did,
                        "name": name,
                        "level": name.count("::") + 1 if name else 1,
                        "isCurrent": did == current_did,
                    }
                )
        except Exception as exc:
            return ({"error": f"Failed to list decks: {exc}"}, True)

    if name_filter:
        decks = [d for d in decks if name_filter in str(d.get("name", "")).lower()]

    return (
        {
            "count": len(decks),
            "currentDeckId": current_did,
            "decks": decks,
        },
        False,
    )


def execute_list_note_types(
    controller: Any,
    arguments: dict[str, Any],
    *,
    col: Any = None,
) -> tuple[dict[str, Any], bool]:
    col = col if col is not None else getattr(controller._mw, "col", None)
    if col is None:
        return ({"error": "Anki collection is not open."}, True)

    name_filter = str(arguments.get("name", "") or "").strip().lower()
    include_templates = bool(arguments.get("includeTemplates", True))

    out: list[dict[str, Any]] = []
    try:
        models = col.models.all()
    except Exception as exc:
        return ({"error": f"Failed to list note types: {exc}"}, True)

    for model in models:
        if not isinstance(model, dict):
            continue
        name = str(model.get("name", ""))
        if name_filter and name_filter not in name.lower():
            continue
        entry: dict[str, Any] = {
            "modelId": int(model.get("id", 0)),
            "name": name,
            "isCloze": int(model.get("type", 0)) == 1,
            "fields": [
                str(f.get("name", ""))
                for f in (model.get("flds") or [])
                if isinstance(f, dict) and str(f.get("name", ""))
            ],
        }
        if include_templates:
            entry["templates"] = [
                {
                    "ord": int(t.get("ord", idx)),
                    "name": str(t.get("name", "")),
                    "qfmt": str(t.get("qfmt", "")),
                    "afmt": str(t.get("afmt", "")),
                }
                for idx, t in enumerate(model.get("tmpls") or [])
                if isinstance(t, dict)
            ]
            entry["css"] = str(model.get("css", ""))
        out.append(entry)

    return ({"count": len(out), "noteTypes": out}, False)


def _deck_and_child_ids(col: Any, deck_name: str) -> list[int]:
    did = col.decks.id_for_name(deck_name)
    if did is None:
        return []
    if hasattr(col.decks, "deck_and_child_ids"):
        return [int(d) for d in col.decks.deck_and_child_ids(did)]
    return [int(did)]


def _card_preview_meta(col: Any, card_id: int, cache: dict[int, dict[str, Any]]) -> dict[str, Any]:
    cached = cache.get(card_id)
    if cached is not None:
        return cached
    meta: dict[str, Any] = {"noteId": None, "deckName": "", "preview": "", "tags": [], "lapses": 0}
    try:
        card = col.get_card(card_id)
        note = card.note()
        deck = col.decks.get(card.did)
        first_val = ""
        for fname in note.keys():
            plain = strip_html(str(note[fname]))
            if plain:
                first_val = " ".join(plain.split())
                if len(first_val) > 100:
                    first_val = first_val[:99].rstrip() + "…"
                break
        meta = {
            "noteId": int(note.id),
            "deckName": str(deck.get("name", "")) if isinstance(deck, dict) else "",
            "preview": first_val,
            "tags": list(note.tags),
            "lapses": int(getattr(card, "lapses", 0)),
        }
    except Exception:
        pass
    cache[card_id] = meta
    return meta


def execute_get_study_history(
    controller: Any,
    arguments: dict[str, Any],
    *,
    col: Any = None,
) -> tuple[dict[str, Any], bool]:
    col = col if col is not None else getattr(controller._mw, "col", None)
    if col is None or getattr(col, "db", None) is None:
        return ({"error": "Anki collection database is not open."}, True)

    where_clauses: list[str] = []
    params: list[Any] = []
    needs_card_join = False

    deck_name = str(arguments.get("deckName", "") or "").strip()
    if deck_name:
        dids = _deck_and_child_ids(col, deck_name)
        if not dids:
            return ({"error": f"Deck not found: {deck_name}"}, True)
        needs_card_join = True
        placeholders = ",".join("?" for _ in dids)
        where_clauses.append(f"c.did IN ({placeholders})")
        params.extend(dids)

    raw_cid = arguments.get("cardId")
    if raw_cid is not None:
        try:
            where_clauses.append("r.cid = ?")
            params.append(int(raw_cid))
        except (TypeError, ValueError):
            return ({"error": f"Invalid cardId: {raw_cid!r}"}, True)

    raw_nid = arguments.get("noteId")
    if raw_nid is not None:
        try:
            needs_card_join = True
            where_clauses.append("c.nid = ?")
            params.append(int(raw_nid))
        except (TypeError, ValueError):
            return ({"error": f"Invalid noteId: {raw_nid!r}"}, True)

    since_raw = arguments.get("sinceTimestampMs")
    until_raw = arguments.get("untilTimestampMs")
    days = _clamp_int(arguments.get("days", 7), 7, 0, 36500)
    if since_raw is not None:
        try:
            since_ms = int(since_raw)
            where_clauses.append("r.id >= ?")
            params.append(since_ms)
        except (TypeError, ValueError):
            return ({"error": f"Invalid sinceTimestampMs: {since_raw!r}"}, True)
    elif days > 0:
        since_ms = int((time.time() - days * 86400) * 1000)
        where_clauses.append("r.id >= ?")
        params.append(since_ms)

    if until_raw is not None:
        try:
            until_ms = int(until_raw)
            where_clauses.append("r.id <= ?")
            params.append(until_ms)
        except (TypeError, ValueError):
            return ({"error": f"Invalid untilTimestampMs: {until_raw!r}"}, True)

    raw_ease = arguments.get("ease")
    if isinstance(raw_ease, list) and raw_ease:
        valid_eases = [int(e) for e in raw_ease if isinstance(e, int) and not isinstance(e, bool) and e in (1, 2, 3, 4)]
        if valid_eases:
            placeholders = ",".join("?" for _ in valid_eases)
            where_clauses.append(f"r.ease IN ({placeholders})")
            params.extend(valid_eases)

    limit = _clamp_int(arguments.get("limit", 50), 50, 0, 500)
    offset = _clamp_int(arguments.get("offset", 0), 0, 0, 1_000_000)
    include_preview = bool(arguments.get("includeCardPreview", True))

    from_sql = "FROM revlog r JOIN cards c ON r.cid = c.id" if needs_card_join else "FROM revlog r"
    where_sql = f" WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    try:
        rows = col.db.all(
            f"SELECT r.id, r.cid, r.ease, r.ivl, r.lastIvl, r.factor, r.time, r.type "
            f"{from_sql}{where_sql} ORDER BY r.id DESC",
            *params,
        )
    except Exception as exc:
        return ({"error": f"Failed to query revlog: {exc}"}, True)

    total_reviews = len(rows)
    unique_cids: set[int] = set()
    total_time_ms = 0
    ease_counts = {"again": 0, "hard": 0, "good": 0, "easy": 0}
    type_counts: dict[str, int] = {}
    daily: dict[str, dict[str, Any]] = {}
    again_by_cid: dict[int, int] = {}

    for r in rows:
        ts_ms = int(r[0])
        cid = int(r[1])
        ease_val = int(r[2])
        time_ms = int(r[6])
        rtype = int(r[7])

        unique_cids.add(cid)
        total_time_ms += max(0, time_ms)
        ease_label = _EASE_LABELS.get(ease_val, "unknown")
        if ease_label in ease_counts:
            ease_counts[ease_label] += 1
        if ease_val == 1:
            again_by_cid[cid] = again_by_cid.get(cid, 0) + 1

        rtype_label = _REVLOG_TYPE_LABELS.get(rtype, "unknown")
        type_counts[rtype_label] = type_counts.get(rtype_label, 0) + 1

        iso = _ts_ms_to_iso(ts_ms)
        day_key = iso[:10] if len(iso) >= 10 else "unknown"
        bucket = daily.get(day_key)
        if bucket is None:
            bucket = {"date": day_key, "reviews": 0, "againCount": 0, "totalTimeMs": 0}
            daily[day_key] = bucket
        bucket["reviews"] += 1
        if ease_val == 1:
            bucket["againCount"] += 1
        bucket["totalTimeMs"] += max(0, time_ms)

    daily_breakdown = []
    for day_key in sorted(daily.keys(), reverse=True):
        b = daily[day_key]
        revs = b["reviews"]
        b["passRate"] = round((revs - b["againCount"]) / revs, 4) if revs > 0 else 0.0
        daily_breakdown.append(b)

    preview_cache: dict[int, dict[str, Any]] = {}
    most_missed_cards: list[dict[str, Any]] = []
    for cid, again_cnt in sorted(again_by_cid.items(), key=lambda kv: (-kv[1], kv[0]))[:10]:
        meta = _card_preview_meta(col, cid, preview_cache)
        most_missed_cards.append(
            {
                "cardId": cid,
                "noteId": meta["noteId"],
                "deckName": meta["deckName"],
                "preview": meta["preview"],
                "againCount": again_cnt,
                "totalLapses": meta["lapses"],
            }
        )

    page_rows = rows[offset : offset + limit] if limit > 0 else []
    records: list[dict[str, Any]] = []
    for r in page_rows:
        ts_ms = int(r[0])
        cid = int(r[1])
        ease_val = int(r[2])
        rtype = int(r[7])
        rec: dict[str, Any] = {
            "timestampMs": ts_ms,
            "isoTime": _ts_ms_to_iso(ts_ms),
            "cardId": cid,
            "ease": ease_val,
            "easeLabel": _EASE_LABELS.get(ease_val, "unknown"),
            "interval": int(r[3]),
            "lastInterval": int(r[4]),
            "factor": int(r[5]),
            "timeMs": int(r[6]),
            "reviewType": rtype,
            "reviewTypeLabel": _REVLOG_TYPE_LABELS.get(rtype, "unknown"),
        }
        if include_preview:
            meta = _card_preview_meta(col, cid, preview_cache)
            rec["noteId"] = meta["noteId"]
            rec["deckName"] = meta["deckName"]
            rec["cardPreview"] = meta["preview"]
            rec["tags"] = meta["tags"]
        records.append(rec)

    again_total = ease_counts["again"]
    pass_rate = round((total_reviews - again_total) / total_reviews, 4) if total_reviews > 0 else 0.0
    avg_time_ms = int(total_time_ms / total_reviews) if total_reviews > 0 else 0

    return (
        {
            "filters": {
                "deckName": deck_name or None,
                "cardId": int(raw_cid) if raw_cid is not None else None,
                "noteId": int(raw_nid) if raw_nid is not None else None,
                "days": days if since_raw is None else None,
            },
            "summary": {
                "totalReviews": total_reviews,
                "uniqueCards": len(unique_cids),
                "totalTimeMs": total_time_ms,
                "avgTimeMs": avg_time_ms,
                "easeCounts": ease_counts,
                "passRate": pass_rate,
                "reviewTypeCounts": type_counts,
                "dailyBreakdown": daily_breakdown,
                "mostMissedCards": most_missed_cards,
            },
            "offset": offset,
            "count": len(records),
            "records": records,
        },
        False,
    )
