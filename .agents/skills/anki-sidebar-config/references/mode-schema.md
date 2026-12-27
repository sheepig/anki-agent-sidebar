# Anki Agent Sidebar Mode & Prompt Schema Reference

Derived from `src/anki_agent_sidebar/modes/schema.py`, `src/anki_agent_sidebar/anki_bridge/context.py`, `src/anki_agent_sidebar/workspace.py`, and `src/anki_agent_sidebar/mcp/tools.py`.

---

## 1. Mode JSON File (`user_files/modes/<id>.json`)

```json
{
  "id": "vocab_deep_dive",
  "name": "词源与语境精讲",
  "description": "结合例句拆解词汇用法与近义辨析。",
  "output_format": "markdown",
  "allowed_tools": ["get_current_card", "search_notes", "propose_note_patch"],
  "quick_actions": [
    {
      "label": "语境造句",
      "prompt": "用 {{Expression}} 造两个不同语域的例句，并附中文翻译。"
    },
    {
      "label": "近义辨析",
      "prompt": "对比 {{Expression}} 与最易混淆的 2 个近义词。"
    }
  ]
}
```

### Field Reference

| Field | Required | Allowed Values / Type | Behavior |
| :--- | :---: | :--- | :--- |
| `id` | Yes | `[a-zA-Z0-9_-]+` (non-empty) | Unique mode ID. Matches filename `<id>.json`. Using a built-in ID overrides that built-in mode. |
| `name` | Yes | `string` | Display name in the sidebar mode selector. |
| `description` | No | `string` | Short description of the mode. |
| `output_format` | No | `"markdown"` \| `"quiz_card"` \| `"note_patch"` \| `"freeform"` | UI / mode output hint (default `"markdown"`). |
| `allowed_tools` | No | `list[string]` | Subset of built-in Anki MCP tools (see Section 4). |
| `quick_actions` | No | `list[{"label": str, "prompt": str}]` | Quick-action buttons displayed in the sidebar for this mode. Clicking a button renders `{{...}}` variables against the active card and sends the resulting message. |

---

## 2. Template Variables (`{{...}}`)

Supported in `quick_actions[].prompt`:

- **Card note fields**: `{{<FieldName>}}` — matches the note's field name (exact match first, then case-insensitive; HTML is stripped to plain text; missing fields render as empty string).
- **Built-in variables** (case-insensitive):
  - `{{FrontSide}}` — plain-text rendered question side
  - `{{BackSide}}` — plain-text rendered answer side
  - `{{Deck}}` — active deck name (e.g. `Japanese::Core 2k`)
  - `{{Tags}}` — comma-separated note tags
  - `{{NoteType}}` — Anki note type (model) name

---

## 3. Built-in Mode IDs

Writing a JSON file with any of these IDs in `user_files/modes/` overrides the built-in preset (deleting the file restores the built-in default):

- `tutor` — Socratic tutoring & concept breakdown
- `quiz_mcq` — Transfer multiple-choice quiz
- `quiz_cloze_rewrite` — Contextual cloze / rewrite quiz
- `quiz_feynman` — Feynman self-explanation & rating suggestion
- `note_enrich` — Note enrichment & diff proposals
- `custom_free` — Freeform mode

---

## 4. Valid `allowed_tools` Names

- `get_current_card` (read-only; returns full fields, stats, tags, media refs, and optional review history)
- `search_notes` (read-only)
- `propose_note_patch` (diff proposal for editing fields / adding tags)
- `propose_new_card` (proposal for creating a new note)
- `add_tags` (proposal for adding tags)

---

## 5. Prompt Assembly Order at Runtime

1. `AGENTS.md` (Global + Project): sent once per ACP session via `session/new.systemPrompt` (or prepended on turn 1 if the agent lacks `systemPrompt` capability).
2. `[Learner Message]\n<user message or rendered quick_action prompt>`
