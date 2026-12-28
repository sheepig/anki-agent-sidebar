"""Anki MCP tool schema definitions exposed to ACP agents."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class McpToolDef:
    name: str
    description: str
    mutates_collection: bool
    input_schema: dict[str, Any]
    category: str = "read"  # "read" | "control" | "write"

    def to_mcp_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
        }


ANKI_MCP_TOOLS: tuple[McpToolDef, ...] = (
    # --- Read & Study History Tools ---
    McpToolDef(
        name="get_current_card",
        description=(
            "Get live data for the currently active Anki card in the Reviewer. "
            "By default (scope='fields') returns only compact card identity, tags, and note fields "
            "(pass 'fields' to fetch only specific field names). Pass scope='compact' for plain "
            "question/answer text and review stats, scope='full' for rendered HTML/CSS/media paths "
            "and next intervals, or includeReviewHistory=true for revlog entries."
        ),
        mutates_collection=False,
        input_schema={
            "type": "object",
            "properties": {
                "fields": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "Optional list of specific field names to return (case-insensitive). "
                        "Omit to return all fields on the active note."
                    ),
                },
                "scope": {
                    "type": "string",
                    "enum": ["fields", "compact", "full", "auto"],
                    "default": "fields",
                    "description": (
                        "'fields' (default) returns card identity, tags, and note fields only; "
                        "'compact' adds plain question/answer text and reviewStats; "
                        "'full' adds rendered HTML, template CSS, media paths, and nextIntervals."
                    ),
                },
                "includeReviewHistory": {
                    "type": "boolean",
                    "default": False,
                    "description": "Include per-review revlog entries for this card.",
                },
                "reviewHistoryLimit": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 500,
                    "default": 50,
                    "description": "Maximum number of most recent revlog entries to return.",
                },
            },
        },
    ),
    McpToolDef(
        name="get_card_or_note",
        description=(
            "Fetch full data for any specific Anki card (by cardId) or note (by noteId), "
            "including all fields, rendered HTML/text, template info, tags, scheduling stats, "
            "media file paths, sibling cards, and review history."
        ),
        mutates_collection=False,
        input_schema={
            "type": "object",
            "properties": {
                "cardId": {"type": "integer", "description": "Anki card ID to inspect."},
                "noteId": {"type": "integer", "description": "Anki note ID to inspect (returns note + all its cards)."},
                "includeReviewHistory": {"type": "boolean", "default": True},
                "reviewHistoryLimit": {"type": "integer", "minimum": 0, "maximum": 500, "default": 50},
            },
        },
    ),
    McpToolDef(
        name="search_cards",
        description=(
            "Search Anki cards using full Anki search syntax (e.g. 'deck:current prop:lapses>=3', "
            "'is:due', 'flag:1', 'rated:7:1', 'tag:law') with card-level scheduling stats "
            "(reps, lapses, intervalDays, easeFactor, queue, due, flags), deck/template metadata, "
            "sorting, pagination, and optional fields."
        ),
        mutates_collection=False,
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Anki search query (empty string matches all cards)."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 20},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "sortBy": {
                    "type": "string",
                    "enum": ["default", "lapses", "interval", "reps", "due", "mod", "created"],
                    "default": "default",
                },
                "reverse": {"type": "boolean", "default": False},
                "includeFields": {
                    "type": "boolean",
                    "default": True,
                    "description": "Include raw fields and plainFields for each matching card.",
                },
            },
            "required": ["query"],
        },
    ),
    McpToolDef(
        name="search_notes",
        description="Search notes in the current Anki collection using Anki search syntax.",
        mutates_collection=False,
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Anki search query (e.g. deck:current tag:vocab)."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100, "default": 10},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
            },
            "required": ["query"],
        },
    ),
    McpToolDef(
        name="list_decks",
        description=(
            "List all Anki decks with hierarchy level, deckId, current active deck marker, "
            "and due queue counts (newCount, learnCount, reviewCount, totalCards)."
        ),
        mutates_collection=False,
        input_schema={
            "type": "object",
            "properties": {
                "includeCounts": {"type": "boolean", "default": True},
                "nameFilter": {
                    "type": "string",
                    "description": "Optional case-insensitive substring filter on deck names.",
                },
            },
        },
    ),
    McpToolDef(
        name="list_note_types",
        description=(
            "List Anki note types (models) with exact field names, Cloze indicator, "
            "card templates (qfmt/afmt), and CSS."
        ),
        mutates_collection=False,
        input_schema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Optional case-insensitive substring filter on note type name."},
                "includeTemplates": {"type": "boolean", "default": True},
            },
        },
    ),
    McpToolDef(
        name="get_study_history",
        description=(
            "Read Anki study/review history from the revlog database, returning both aggregated "
            "study analytics (total reviews, unique cards, study time, ease distribution, pass rate, "
            "daily breakdown, most missed cards) and individual review log records with card previews. "
            "Can be filtered by deckName, cardId, noteId, days window, timestamps, or ease ratings."
        ),
        mutates_collection=False,
        input_schema={
            "type": "object",
            "properties": {
                "deckName": {
                    "type": "string",
                    "description": "Filter reviews to this deck and its subdecks (empty = entire collection).",
                },
                "cardId": {"type": "integer", "description": "Filter reviews to a single card ID."},
                "noteId": {"type": "integer", "description": "Filter reviews to all cards of a note ID."},
                "days": {
                    "type": "integer",
                    "minimum": 0,
                    "default": 7,
                    "description": "Look back N days (0 = all time, ignored if sinceTimestampMs is provided).",
                },
                "sinceTimestampMs": {"type": "integer", "description": "Inclusive start epoch timestamp in ms."},
                "untilTimestampMs": {"type": "integer", "description": "Inclusive end epoch timestamp in ms."},
                "ease": {
                    "type": "array",
                    "items": {"type": "integer", "enum": [1, 2, 3, 4]},
                    "description": "Filter by ease rating(s): 1=Again, 2=Hard, 3=Good, 4=Easy.",
                },
                "limit": {"type": "integer", "minimum": 0, "maximum": 500, "default": 50},
                "offset": {"type": "integer", "minimum": 0, "default": 0},
                "includeCardPreview": {
                    "type": "boolean",
                    "default": True,
                    "description": "Attach deck name, first-field plain preview, and tags to each review record.",
                },
            },
        },
    ),
    # --- Reviewer & Card Control Tools ---
    McpToolDef(
        name="reviewer_action",
        description=(
            "Control the live Anki Reviewer: flip the current card to show the answer ('show_answer'), "
            "rate and advance the current card ('answer_card' with ease 1=Again/2=Hard/3=Good/4=Easy), "
            "replay card audio ('replay_audio'), bury or suspend the current card/note, start reviewing "
            "a deck ('start_deck_review'), or undo the last Anki action ('undo')."
        ),
        mutates_collection=True,
        category="control",
        input_schema={
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "show_answer",
                        "answer_card",
                        "replay_audio",
                        "bury_card",
                        "bury_note",
                        "suspend_card",
                        "suspend_note",
                        "start_deck_review",
                        "undo",
                    ],
                },
                "ease": {
                    "type": "integer",
                    "enum": [1, 2, 3, 4],
                    "description": "Rating for 'answer_card': 1=Again, 2=Hard, 3=Good, 4=Easy.",
                },
                "flipIfNeeded": {
                    "type": "boolean",
                    "default": True,
                    "description": "For 'answer_card', flip from question to answer first if not yet flipped.",
                },
                "deckName": {
                    "type": "string",
                    "description": "Target deck name for 'start_deck_review'.",
                },
            },
            "required": ["action"],
        },
    ),
    McpToolDef(
        name="update_card_state",
        description=(
            "Update scheduling or status on one or more Anki cards (defaults to the active card): "
            "set color flag (0=none, 1=red..7=purple), suspend/unsuspend, bury/unbury, move to "
            "another deck, reschedule due date (e.g. '0', '3', '1-5', '7!'), or reset as new. "
            "All changes support native Anki Undo."
        ),
        mutates_collection=True,
        category="control",
        input_schema={
            "type": "object",
            "properties": {
                "cardIds": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "description": "Card IDs to modify (defaults to active Reviewer card).",
                },
                "flag": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 7,
                    "description": "0=clear flag, 1=red, 2=orange, 3=green, 4=blue, 5=pink, 6=turquoise, 7=purple.",
                },
                "suspend": {"type": "boolean", "description": "true to suspend cards, false to unsuspend."},
                "bury": {"type": "boolean", "description": "true to bury cards, false to unbury."},
                "deckName": {"type": "string", "description": "Move cards to this deck (created if missing)."},
                "setDueDate": {
                    "type": "string",
                    "description": "Anki set-due-date spec (e.g. '0' for today, '5' for 5 days, '3!' also sets interval).",
                },
                "resetAsNew": {"type": "boolean", "description": "Reset cards back to New queue."},
            },
        },
    ),
    McpToolDef(
        name="play_audio",
        description=(
            "Speak text via Anki's built-in TTS or play an audio file from collection.media, "
            "and attach an interactive audio player card in the sidebar. Ideal for listening "
            "comprehension quizzes (set hideTranscript=true so the learner listens first), "
            "pronunciation practice, and shadowing."
        ),
        mutates_collection=False,
        category="control",
        input_schema={
            "type": "object",
            "properties": {
                "text": {
                    "type": "string",
                    "description": "Text to speak via Anki TTS (omit if using mediaFile).",
                },
                "lang": {
                    "type": "string",
                    "description": "BCP-47 language tag (e.g. 'en-US', 'en-GB', 'ja-JP', 'zh-CN'). Auto-detected if omitted.",
                },
                "speed": {
                    "type": "number",
                    "minimum": 0.5,
                    "maximum": 2.0,
                    "default": 1.0,
                    "description": "Speech rate multiplier (0.5 to 2.0).",
                },
                "label": {
                    "type": "string",
                    "description": "Short display title on the sidebar audio card (e.g. 'Listening Exercise · Clip 1').",
                },
                "hideTranscript": {
                    "type": "boolean",
                    "default": False,
                    "description": "Hide the spoken text behind a collapsible 'Show transcript' toggle for listening quizzes.",
                },
                "mediaFile": {
                    "type": "string",
                    "description": "Filename inside Anki collection.media to play instead of TTS.",
                },
                "autoPlay": {
                    "type": "boolean",
                    "default": True,
                    "description": "Start playing immediately through Anki's audio player.",
                },
            },
        },
    ),
    # --- Note Content & Creation Tools ---
    McpToolDef(
        name="propose_note_patch",
        description=(
            "Update one or more fields and/or add/remove tags on an Anki note. Defaults to the "
            "active card's noteId if omitted, and matches field names case-insensitively. Pass "
            "'fields' (map of fieldName -> new value) or 'fieldName' + 'content' + 'operation' "
            "('replace' or 'append'), and/or 'addTags' / 'removeTags'. Displays a Diff preview card "
            "when confirmation is enabled, or applies immediately with Undo support."
        ),
        mutates_collection=True,
        category="write",
        input_schema={
            "type": "object",
            "properties": {
                "noteId": {"type": "integer", "description": "Target Anki note ID (defaults to active card)."},
                "fields": {
                    "type": "object",
                    "additionalProperties": {"type": "string"},
                    "description": "Map of field names to new values (replace operation).",
                },
                "fieldName": {"type": "string", "description": "Single field name to modify."},
                "operation": {"type": "string", "enum": ["replace", "append"], "default": "replace"},
                "content": {"type": "string", "description": "New or appended content for fieldName."},
                "addTags": {"type": "array", "items": {"type": "string"}},
                "removeTags": {"type": "array", "items": {"type": "string"}},
                "reason": {"type": "string", "description": "Short summary of why the card is being updated."},
            },
        },
    ),
    McpToolDef(
        name="propose_new_card",
        description=(
            "Create a new note/card in an Anki deck with specified fields and tags. Shows a preview "
            "card for approval when note-write confirmation is enabled, or creates immediately with Undo."
        ),
        mutates_collection=True,
        category="write",
        input_schema={
            "type": "object",
            "properties": {
                "deckName": {"type": "string", "description": "Target deck name (defaults to active deck)."},
                "noteType": {"type": "string", "description": "Target note type (defaults to active note type)."},
                "fields": {"type": "object", "additionalProperties": {"type": "string"}},
                "tags": {"type": "array", "items": {"type": "string"}},
                "reason": {"type": "string"},
            },
            "required": ["fields"],
        },
    ),
    McpToolDef(
        name="add_tags",
        description="Add tags to the active or specified Anki note.",
        mutates_collection=True,
        category="write",
        input_schema={
            "type": "object",
            "properties": {
                "noteId": {"type": "integer", "description": "Target note ID (defaults to active card)."},
                "tags": {"type": "array", "items": {"type": "string"}},
                "reason": {"type": "string"},
            },
            "required": ["tags"],
        },
    ),
    McpToolDef(
        name="delete_notes",
        description=(
            "Delete one or more Anki notes (and their cards) by noteId with native Anki Undo support. "
            "Only call when the user asks to delete specific notes."
        ),
        mutates_collection=True,
        category="write",
        input_schema={
            "type": "object",
            "properties": {
                "noteIds": {
                    "type": "array",
                    "items": {"type": "integer"},
                    "minItems": 1,
                    "description": "Note IDs to delete.",
                },
                "reason": {"type": "string"},
            },
            "required": ["noteIds"],
        },
    ),
)

ANKI_MCP_TOOL_NAMES: frozenset[str] = frozenset(tool.name for tool in ANKI_MCP_TOOLS)
