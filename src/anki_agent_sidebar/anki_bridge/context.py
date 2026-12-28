"""Anki card context extraction, {{field}} template rendering, and prompt composition."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any

from ..workspace import ResolvedWorkspace

DEFAULT_REVIEW_HISTORY_LIMIT = 20

_SOUND_RE = re.compile(r"\[sound:([^\]]+)\]")
_IMG_RE = re.compile(r"""<img[^>]+src=["']([^"']+)["']""", re.IGNORECASE)
_TEMPLATE_VAR_RE = re.compile(r"\{\{\s*([^{}]+?)\s*\}\}")


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._parts: list[str] = []
        self._skip_depth = 0

    def handle_data(self, data: str) -> None:
        if self._skip_depth == 0:
            self._parts.append(data)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        lower = tag.lower()
        if lower in {"style", "script"}:
            self._skip_depth += 1
            return
        if self._skip_depth == 0 and lower in {"br", "p", "div", "li"}:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in {"style", "script"} and self._skip_depth > 0:
            self._skip_depth -= 1

    def get_text(self) -> str:
        lines = [line.strip() for line in "".join(self._parts).splitlines()]
        return "\n".join(line for line in lines if line)


def strip_html(raw_html: str) -> str:
    parser = _TextExtractor()
    parser.feed(raw_html)
    parser.close()
    return parser.get_text()


def extract_media_refs(raw_texts: list[str]) -> list[str]:
    refs: list[str] = []
    seen: set[str] = set()
    for text in raw_texts:
        for match in _SOUND_RE.findall(text) + _IMG_RE.findall(text):
            if match.lower().startswith("data:"):
                continue
            if match not in seen:
                seen.add(match)
                refs.append(match)
    return refs


@dataclass(slots=True)
class CardContextSnapshot:
    card_id: int
    note_id: int
    deck_name: str
    note_type: str
    phase: str  # "question" | "answer"
    question_html: str
    answer_html: str
    fields: dict[str, str] = field(default_factory=dict)
    tags: list[str] = field(default_factory=list)
    reps: int = 0
    lapses: int = 0
    interval: int = 0
    # Extended Anki card & note data for full-access / freeform custom modes
    deck_id: int = 0
    model_id: int = 0
    template_ord: int = 0
    template_name: str = ""
    card_type: int = 0
    queue: int = 0
    due: int = 0
    ease_factor: int = 0
    flags: int = 0
    custom_data: str = ""
    note_guid: str = ""
    note_mod: int = 0
    template_css: str = ""
    review_history: list[dict[str, Any]] = field(default_factory=list)
    media_refs: list[str] = field(default_factory=list)

    def to_ui_dict(self) -> dict[str, Any]:
        return {
            "cardId": self.card_id,
            "noteId": self.note_id,
            "deckId": self.deck_id,
            "deckName": self.deck_name,
            "noteType": self.note_type,
            "phase": self.phase,
            "tags": list(self.tags),
        }


@dataclass(slots=True)
class InjectedCardContext:
    """Compact selected-field card context injected on card switch."""

    card_id: int
    note_id: int
    deck_name: str
    note_type: str
    phase: str
    fields: list[tuple[str, str]]
    prompt_text: str

    @property
    def dedupe_key(self) -> tuple[int, str]:
        return (self.card_id, self.prompt_text)

    def to_ui_dict(self) -> dict[str, Any]:
        return {
            "cardId": self.card_id,
            "noteId": self.note_id,
            "deckName": self.deck_name,
            "noteType": self.note_type,
            "phase": self.phase,
            "fields": [{"name": name, "value": value} for name, value in self.fields],
        }


def build_injected_card_context(
    snapshot: CardContextSnapshot | None,
    selected_fields: list[str],
) -> InjectedCardContext | None:
    """Build a compact plain-text card context payload for the user-selected fields."""
    if snapshot is None or not selected_fields:
        return None

    plain_fields = {k: strip_html(v) for k, v in snapshot.fields.items()}
    field_case_map = {k.lower(): (k, v) for k, v in plain_fields.items()}
    builtins: dict[str, tuple[str, str]] = {
        "frontside": ("FrontSide", strip_html(snapshot.question_html)),
        "backside": ("BackSide", strip_html(snapshot.answer_html)),
        "deck": ("Deck", snapshot.deck_name),
        "tags": ("Tags", ", ".join(snapshot.tags)),
        "notetype": ("NoteType", snapshot.note_type),
    }

    extracted: list[tuple[str, str]] = []
    seen: set[str] = set()
    for raw_name in selected_fields:
        cleaned = str(raw_name).strip()
        if not cleaned:
            continue
        lower = cleaned.lower()
        if cleaned in plain_fields:
            canon_name, val = cleaned, plain_fields[cleaned]
        elif lower in field_case_map:
            canon_name, val = field_case_map[lower]
        elif lower in builtins:
            canon_name, val = builtins[lower]
        else:
            continue
        canon_key = canon_name.lower()
        if canon_key in seen:
            continue
        seen.add(canon_key)
        extracted.append((canon_name, val))

    if not extracted:
        return None

    header = (
        f"noteId: {snapshot.note_id} | cardId: {snapshot.card_id} | "
        f"deck: {snapshot.deck_name} | noteType: {snapshot.note_type} | phase: {snapshot.phase}"
    )
    lines = ["[Current Card Context]", header]
    for name, val in extracted:
        if not val:
            lines.append(f"- {name}: (empty)")
        elif "\n" in val:
            indented = "\n  ".join(val.splitlines())
            lines.append(f"- {name}:\n  {indented}")
        else:
            lines.append(f"- {name}: {val}")

    return InjectedCardContext(
        card_id=snapshot.card_id,
        note_id=snapshot.note_id,
        deck_name=snapshot.deck_name,
        note_type=snapshot.note_type,
        phase=snapshot.phase,
        fields=extracted,
        prompt_text="\n".join(lines),
    )


def build_card_switch_hint(
    snapshot: CardContextSnapshot | None,
    previous_card_id: int | None,
) -> str:
    """Build a compact card identity/switch hint when full field context is not injected."""
    if snapshot is None or previous_card_id == snapshot.card_id:
        return ""
    meta = (
        f"cardId: {snapshot.card_id} | noteId: {snapshot.note_id} | "
        f"deck: {snapshot.deck_name} | noteType: {snapshot.note_type} | phase: {snapshot.phase}"
    )
    if previous_card_id is None:
        return (
            "[Active Card]\n"
            f"{meta}\n"
            "Call `get_current_card` if you need this card's fields or content."
        )
    return (
        "[Active Card Changed]\n"
        f"{meta} (previous cardId: {previous_card_id})\n"
        "The learner switched to a different card. Do not assume this message refers to the "
        "previous card; call `get_current_card` first if you need the new card's content."
    )


def render_card_template(template: str, snapshot: CardContextSnapshot) -> str:
    """Render an Anki-style {{Field}} template using HTML-stripped plain-text values."""
    plain_fields = {k: strip_html(v) for k, v in snapshot.fields.items()}
    case_map = {k.lower(): v for k, v in plain_fields.items()}
    builtins = {
        "frontside": strip_html(snapshot.question_html),
        "backside": strip_html(snapshot.answer_html),
        "deck": snapshot.deck_name,
        "tags": ", ".join(snapshot.tags),
        "notetype": snapshot.note_type,
    }

    def _replace(match: re.Match[str]) -> str:
        raw_key = match.group(1).strip()
        if raw_key in plain_fields:
            return plain_fields[raw_key]
        lower_key = raw_key.lower()
        if lower_key in case_map:
            return case_map[lower_key]
        if lower_key in builtins:
            return builtins[lower_key]
        return ""

    return _TEMPLATE_VAR_RE.sub(_replace, template).strip()


def extract_active_reviewer_snapshot(
    mw: Any,
    fallback_snapshot: CardContextSnapshot | None,
    *,
    review_history_limit: int = 20,
) -> CardContextSnapshot | None:
    """Re-extract the currently displayed Reviewer card so edits are never stale."""
    reviewer = getattr(mw, "reviewer", None)
    card = getattr(reviewer, "card", None) if reviewer is not None else None
    if card is None:
        return fallback_snapshot
    state = str(getattr(reviewer, "state", "") or "")
    phase = "answer" if state == "answer" else (
        fallback_snapshot.phase if fallback_snapshot is not None else "question"
    )
    try:
        return extract_snapshot_from_anki_card(
            card,
            phase=phase,
            review_history_limit=review_history_limit,
        )
    except Exception:
        return fallback_snapshot


def extract_snapshot_from_anki_card(
    card: Any,
    phase: str,
    *,
    review_history_limit: int = 20,
) -> CardContextSnapshot:
    """Extract a complete CardContextSnapshot from a live Anki Card object."""
    note = card.note()
    note_type = note.note_type() or {}
    col = getattr(card, "col", None)

    deck_name = ""
    if col is not None:
        deck = col.decks.get(card.did)
        if isinstance(deck, dict):
            deck_name = str(deck.get("name", ""))

    fields = {name: note[name] for name in note.keys()}
    question_html = str(card.question())
    answer_html = str(card.answer())

    template_ord = int(getattr(card, "ord", 0))
    template_name = ""
    tmpls = note_type.get("tmpls")
    if isinstance(tmpls, list) and 0 <= template_ord < len(tmpls):
        tmpl = tmpls[template_ord]
        if isinstance(tmpl, dict):
            template_name = str(tmpl.get("name", ""))

    review_history: list[dict[str, Any]] = []
    if col is not None and getattr(col, "db", None) is not None and review_history_limit > 0:
        try:
            rows = col.db.all(
                "select id, ease, ivl, lastIvl, factor, time, type "
                "from revlog where cid = ? order by id desc limit ?",
                int(card.id),
                int(review_history_limit),
            )
            review_history = [
                {
                    "timestampMs": int(r[0]),
                    "ease": int(r[1]),
                    "interval": int(r[2]),
                    "lastInterval": int(r[3]),
                    "factor": int(r[4]),
                    "timeMs": int(r[5]),
                    "type": int(r[6]),
                }
                for r in reversed(rows)
            ]
        except Exception:
            review_history = []

    media_refs = extract_media_refs([question_html, answer_html, *fields.values()])

    return CardContextSnapshot(
        card_id=int(card.id),
        note_id=int(note.id),
        deck_id=int(getattr(card, "did", 0)),
        deck_name=deck_name,
        note_type=str(note_type.get("name", "")),
        model_id=int(note_type.get("id", getattr(note, "mid", 0))),
        phase=phase,
        question_html=question_html,
        answer_html=answer_html,
        fields=fields,
        tags=list(note.tags),
        reps=int(getattr(card, "reps", 0)),
        lapses=int(getattr(card, "lapses", 0)),
        interval=int(getattr(card, "ivl", 0)),
        template_ord=template_ord,
        template_name=template_name,
        card_type=int(getattr(card, "type", 0)),
        queue=int(getattr(card, "queue", 0)),
        due=int(getattr(card, "due", 0)),
        ease_factor=int(getattr(card, "factor", 0)),
        flags=int(getattr(card, "flags", 0)),
        custom_data=str(getattr(card, "custom_data", "")),
        note_guid=str(getattr(note, "guid", "")),
        note_mod=int(getattr(note, "mod", 0)),
        template_css=str(note_type.get("css", "")),
        review_history=review_history,
        media_refs=media_refs,
    )


def list_relevant_note_type_fields(
    mw: Any,
    snapshot: CardContextSnapshot | None = None,
    *,
    deck_name: str = "",
) -> tuple[dict[str, list[str]], str]:
    """Return {note_type: [field_names]} scoped to the active card or active deck's used note types."""
    by_note_type: dict[str, list[str]] = {}
    active_note_type = ""

    if snapshot is not None:
        nt_name = (snapshot.note_type or "Basic").strip()
        by_note_type[nt_name] = [str(k).strip() for k in snapshot.fields.keys() if str(k).strip()]
        active_note_type = nt_name

    col = getattr(mw, "col", None)
    if col is not None:
        mids: list[int] = []
        try:
            deck_ids: list[int] = []
            if deck_name:
                did = col.decks.id_for_name(deck_name)
                if did is not None:
                    if hasattr(col.decks, "deck_and_child_ids"):
                        deck_ids = [int(d) for d in col.decks.deck_and_child_ids(did)]
                    else:
                        deck_ids = [int(did)]
            if deck_ids and getattr(col, "db", None) is not None:
                placeholders = ",".join(str(int(d)) for d in deck_ids)
                mids = [
                    int(row[0])
                    for row in col.db.all(
                        f"SELECT DISTINCT n.mid FROM cards c JOIN notes n ON c.nid = n.id WHERE c.did IN ({placeholders})"
                    )
                ]
            if not mids and getattr(col, "db", None) is not None:
                mids = [int(row[0]) for row in col.db.all("SELECT DISTINCT mid FROM notes")]

            for mid in mids:
                model = col.models.get(mid)
                if not isinstance(model, dict):
                    continue
                name = str(model.get("name", "")).strip()
                flds = [
                    str(f.get("name", "")).strip()
                    for f in (model.get("flds") or [])
                    if isinstance(f, dict) and str(f.get("name", "")).strip()
                ]
                if name and flds and name not in by_note_type:
                    by_note_type[name] = flds
        except Exception:
            pass

    if not by_note_type:
        by_note_type = {"Basic": ["Front", "Back"]}

    if not active_note_type or active_note_type not in by_note_type:
        active_note_type = next(iter(by_note_type.keys()))

    return (by_note_type, active_note_type)


def _compact_preview(text: str, max_len: int = 64) -> str:
    single = " ".join(text.split())
    if len(single) <= max_len:
        return single
    return single[: max_len - 1].rstrip() + "…"


def build_card_variable_entries(
    mw: Any,
    snapshot: CardContextSnapshot | None,
    *,
    deck_name: str = "",
    note_type: str = "",
) -> tuple[list[dict[str, Any]], bool]:
    """Build UI-friendly {{var}} entries with live plain-text values from the active card."""
    by_note_type, active_nt = list_relevant_note_type_fields(mw, snapshot, deck_name=deck_name)
    target_nt = note_type if note_type in by_note_type else active_nt
    field_names = list(by_note_type.get(target_nt) or ["Front", "Back"])

    has_active_card = snapshot is not None
    snapshot_matches = snapshot is not None and (not target_nt or snapshot.note_type == target_nt)
    plain_fields: dict[str, str] = (
        {k: strip_html(v) for k, v in snapshot.fields.items()}
        if snapshot_matches and snapshot is not None
        else {}
    )

    entries: list[dict[str, Any]] = []
    for name in field_names:
        val = plain_fields.get(name, "")
        entries.append(
            {
                "name": name,
                "token": f"{{{{{name}}}}}",
                "kind": "field",
                "value": val,
                "preview": _compact_preview(val) if val else "",
                "hasValue": bool(val),
            }
        )

    builtin_values = {
        "FrontSide": strip_html(snapshot.question_html) if snapshot is not None else "",
        "BackSide": strip_html(snapshot.answer_html) if snapshot is not None else "",
        "Deck": snapshot.deck_name if snapshot is not None else "",
        "Tags": ", ".join(snapshot.tags) if snapshot is not None else "",
        "NoteType": snapshot.note_type if snapshot is not None else "",
    }
    for name, val in builtin_values.items():
        entries.append(
            {
                "name": name,
                "token": f"{{{{{name}}}}}",
                "kind": "builtin",
                "value": val,
                "preview": _compact_preview(val) if val else "",
                "hasValue": bool(val),
            }
        )
    return (entries, has_active_card)


def build_card_ui_metadata(
    mw: Any,
    snapshot: CardContextSnapshot | None,
    *,
    deck_name: str = "",
) -> dict[str, Any]:
    """Return noteTypeFields, activeNoteType, cardVariables, and hasActiveCard for UI sync."""
    note_type_fields, active_nt = list_relevant_note_type_fields(mw, snapshot, deck_name=deck_name)
    card_variables, has_active_card = build_card_variable_entries(
        mw,
        snapshot,
        deck_name=deck_name,
        note_type=active_nt,
    )
    return {
        "noteTypeFields": note_type_fields,
        "activeNoteType": active_nt,
        "cardVariables": card_variables,
        "hasActiveCard": has_active_card,
    }


def list_available_card_fields(
    mw: Any,
    snapshot: CardContextSnapshot | None = None,
    *,
    deck_name: str = "",
) -> list[str]:
    """List distinct field names from the active note type (or relevant deck note types)."""
    by_note_type, active_nt = list_relevant_note_type_fields(mw, snapshot, deck_name=deck_name)
    return list(by_note_type.get(active_nt) or ["Front", "Back"])


ANKI_PATCH_PROTOCOL_INSTRUCTION = (
    "[Anki MCP & Card Editing Protocol]\n"
    "You have direct access to the user's live Anki Desktop via the `anki` MCP server: "
    "read card/note/media/deck/note-type data (`get_current_card`, `get_card_or_note`, "
    "`search_cards`, `search_notes`, `list_decks`, `list_note_types`), inspect study history "
    "and review logs (`get_study_history`), control the Reviewer (`reviewer_action`: flip/show "
    "answer, answer card, replay audio, bury, suspend, start deck review, undo), and manage card "
    "state or notes (`update_card_state`, `propose_note_patch`, `propose_new_card`, `add_tags`, "
    "`delete_notes`).\n"
    "If a `[Current Card Context]` block is already included in the conversation for the active "
    "card, use those injected fields directly and do NOT call `get_current_card` to re-read them "
    "or to inspect already-known field names. Call `get_current_card` only when you genuinely need "
    "an uninjected field's current value (pass `fields: [\"FieldName\"]` to fetch only what is "
    "missing), or pass `scope: \"full\"` / `includeReviewHistory: true` only when you need raw "
    "HTML, template CSS, media paths, or revlog.\n"
    "For quick single-turn field/tag edits on the active card when field names are already known, "
    "you may also output a fenced `anki-patch` JSON block directly:\n"
    "```anki-patch\n"
    '{"fields": {"FieldName": "new value"}, "addTags": ["tag1"], "removeTags": ["old_tag"], "reason": "short summary"}\n'
    "```\n"
    "To append to a single field instead of replacing, use:\n"
    "```anki-patch\n"
    '{"fieldName": "FieldName", "operation": "append", "content": "text", "reason": "short summary"}\n'
    "```\n"
    "Field names match case-insensitively and `noteId` defaults to the active card."
)


def build_deck_fields_context_text(
    *,
    deck_name: str = "",
    note_type_fields: dict[str, list[str]] | None = None,
    injected_fields: list[str] | None = None,
) -> str:
    """Build once-per-session deck note-type field schema and auto-injected field declaration."""
    cleaned_injected = [str(f).strip() for f in (injected_fields or []) if str(f).strip()]
    cleaned_types: dict[str, list[str]] = {}
    for nt, flds in (note_type_fields or {}).items():
        nt_name = str(nt).strip()
        vals = [str(f).strip() for f in flds if str(f).strip()]
        if nt_name and vals:
            cleaned_types[nt_name] = vals
    if not cleaned_types and not cleaned_injected:
        return ""

    lines = ["[Deck Card Fields & Context Injection]"]
    if deck_name.strip():
        lines.append(f"Deck: {deck_name.strip()}")
    if cleaned_types:
        lines.append("Known note type fields (exact field names):")
        for nt_name, vals in cleaned_types.items():
            lines.append(f"- {nt_name}: {', '.join(vals)}")
    if cleaned_injected:
        lines.append(
            "Auto-injected into `[Current Card Context]` on each card switch: "
            + ", ".join(cleaned_injected)
        )
        lines.append(
            "Do not call `get_current_card` to verify field names or re-read these injected "
            "fields. Only call `get_current_card` (with `fields: [\"...\"]`) when you need an "
            "uninjected field's current content."
        )
    else:
        lines.append(
            "These field names are already known; when you need card values, call "
            "`get_current_card` (pass `fields: [...]` if you only need specific fields)."
        )
    return "\n".join(lines)


def build_agents_md_text(workspace: ResolvedWorkspace) -> str:
    """Format global and project AGENTS.md content for ACP session systemPrompt or first-turn fallback."""
    parts: list[str] = []
    if workspace.global_agents_md:
        parts.append(f"[Global AGENTS.md]\n{workspace.global_agents_md}")
    if workspace.project_agents_md:
        parts.append(
            f"[Project AGENTS.md ({workspace.project_dir.name})]\n{workspace.project_agents_md}"
        )
    return "\n\n".join(parts)


def build_session_system_text(
    workspace: ResolvedWorkspace,
    *,
    deck_fields_context: str = "",
) -> str:
    """Build session-level system instructions (AGENTS.md + deck fields + built-in Anki patch protocol)."""
    parts: list[str] = []
    agents_text = build_agents_md_text(workspace)
    if agents_text:
        parts.append(agents_text)
    cleaned_deck_fields = deck_fields_context.strip()
    if cleaned_deck_fields:
        parts.append(cleaned_deck_fields)
    parts.append(ANKI_PATCH_PROTOCOL_INSTRUCTION)
    return "\n\n".join(parts)


def build_acp_system_prompt(
    workspace: ResolvedWorkspace,
    *,
    deck_fields_context: str = "",
) -> dict[str, Any] | None:
    """Build an ACP session/new systemPrompt payload for session-level instructions."""
    text = build_session_system_text(workspace, deck_fields_context=deck_fields_context)
    if not text:
        return None
    return {
        "mode": "append",
        "content": [{"type": "text", "text": text}],
    }


def compose_agent_prompt(
    user_text: str,
    *,
    workspace: ResolvedWorkspace,
    include_agents_md: bool,
    injected_card_context: str = "",
    deck_fields_context: str = "",
) -> str:
    """Compose the exact prompt text delivered to the ACP agent."""
    sections: list[str] = []
    if include_agents_md:
        session_text = build_session_system_text(
            workspace,
            deck_fields_context=deck_fields_context,
        )
        if session_text:
            sections.append(session_text)

    cleaned_injected = injected_card_context.strip()
    if cleaned_injected:
        sections.append(cleaned_injected)

    cleaned_user = user_text.strip()
    if cleaned_user:
        sections.append(f"[Learner Message]\n{cleaned_user}")
    return "\n\n".join(sections)
