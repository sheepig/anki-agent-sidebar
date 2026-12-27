---
name: anki-sidebar-config
description: >-
  Guide external agents to inspect an Anki Agent Sidebar installation, read
  existing conversation logs from the agent's native on-disk session directory
  for bound deck projects, and generate or refine study mode templates,
  quick-action buttons (user_files/modes/*.json), and global/project AGENTS.md
  instructions.
---

# Anki Agent Sidebar Configuration Guide

Use this skill when the user wants to create, refine, or troubleshoot **Anki Agent Sidebar** study mode templates (`user_files/modes/<mode_id>.json`), quick-action buttons (`quick_actions`), or global/project `AGENTS.md` rules.

Changes to mode files take effect after the user **restarts Anki**.

---

## 0. Recorded Local Paths (Optional)

If this repository or user machine uses fixed paths, record them here so future runs skip auto-discovery:

- **Addon directory**: `<auto-detect>` (e.g. `~/Library/Application Support/Anki2/addons21/anki_agent_sidebar` or local linked repo `src/anki_agent_sidebar`)
- **Custom deck project directories**: `<read from meta.json>`

---

## 1. Locate Addon Files and Bound Project Directories

1. **Find `<addon_dir>`**:
   - Check any recorded path above first.
   - Otherwise resolve the OS default Anki add-on path (follow symlinks if linked to a dev checkout):
     - macOS: `~/Library/Application Support/Anki2/addons21/anki_agent_sidebar`
     - Linux: `~/.local/share/Anki2/addons21/anki_agent_sidebar`
     - Windows: `%APPDATA%/Anki2/addons21/anki_agent_sidebar`
   - Confirm `manifest.json` and `config.json` exist inside `<addon_dir>`.

2. **Inspect current configuration (read-only on `meta.json`)**:
   - Read `<addon_dir>/meta.json` (if present; fall back to `<addon_dir>/config.json`). **Never edit `meta.json` directly**, because Anki manages and overwrites it at runtime.
   - Extract:
     - `default_agent_id`, `default_mode_id`
     - `workspace_binding.binding_strategy` (`per_deck` | `single_project` | `manual`)
     - `workspace_binding.default_projects_root` (empty defaults to `<addon_dir>/user_files/projects`)
     - `workspace_binding.deck_bindings` (explicit `deck_name -> project_dir` map; child decks inherit parent bindings when `inherit_parent_deck_binding` is `true`)
     - `workspace_binding.global_agents_md_path` (empty defaults to `<addon_dir>/user_files/AGENTS.md`)

3. **List existing customizations**:
   - Mode files: `<addon_dir>/user_files/modes/*.json`
   - Global instructions: resolved `global_agents_md_path`
   - Deck project directories: subdirectories under resolved `projects_root` plus every target directory in `workspace_binding.deck_bindings`, and each directory's `AGENTS.md` (if present).

---

## 2. Read Native Agent Conversation History to Understand User Intent

Anki Agent Sidebar launches each ACP agent with `cwd` set to the active deck's bound project directory (`<project_dir>`). The add-on itself does not maintain a separate conversation archive; transcripts live in whichever CLI/ACP agent's native on-disk session store the user runs.

1. Identify the target deck's `<project_dir>` from Step 1 (resolve symlinks to get the canonical path).
2. Identify which agent(s) the user actually uses in Anki (check `default_agent_id` in `meta.json` or ask the user if unclear).
3. Locate that agent's native local session/conversation directory and match sessions whose working directory (`cwd` / project path) corresponds to `<project_dir>`.
4. Scan recent conversations (read-only) to extract concrete signals before proposing config changes:
   - **Recurring prompts & follow-ups**: questions the user types repeatedly -> turn into `quick_actions` buttons (`label` + `prompt`).
   - **Observed card structure**: look inside `[Active Anki Card Context]` payloads in past turns to discover exact `noteType` and `fields` names (e.g. `Expression`, `Reading`, `Sentence`, `Meaning`) -> use accurate `{{FieldName}}` placeholders instead of guessing.
   - **Preference & workflow patterns**: desired language, explanation depth, quiz style, or note-editing conventions -> encode into `quick_actions` and global or deck `AGENTS.md`.
   - **Friction points**: repeated corrections the user gave the agent (e.g. "don't reveal the answer yet", "keep it under 3 bullets", "always show etymology") -> bake directly into rules.

If no relevant conversation logs exist yet, ask the user for their deck type, sample card fields, and common study actions.

---

## 3. Author or Update Modes, Quick Actions, and `AGENTS.md`

Read [references/mode-schema.md](./references/mode-schema.md) before writing any mode JSON.

### Writing Modes & Quick Actions (`user_files/modes/<mode_id>.json`)

- Save each mode as `<addon_dir>/user_files/modes/<mode_id>.json`.
- Filename stem should match `id` (ASCII letters, digits, `_`, `-` only).
- **Precedence**: `user_files/modes/*.json` overrides both `meta.json` (`custom_modes`) and built-in presets. Using a built-in `id` (`tutor`, `quiz_mcq`, `quiz_cloze_rewrite`, `quiz_feynman`, `note_enrich`, `custom_free`) customizes that built-in mode; using a new `id` adds a new mode.
- **`quick_actions` rule**: Each button is `{"label": "Short UI label", "prompt": "Message sent when clicked"}`. Clicking a quick-action button renders `{{FieldName}}` and built-in variables (`{{FrontSide}}`, `{{BackSide}}`, `{{Deck}}`, `{{Tags}}`, `{{NoteType}}`) against the active card before sending.
- Keep `label` concise (fits a sidebar chip) and put detailed instructions or `{{Field}}` templates in `prompt`.
- Do not add a separate template-level `prompt_template` or `card_data` block; put card-specific message templates directly in `quick_actions`, and let the agent inspect extra card fields or review history on demand via the `get_current_card` MCP tool.

### Writing `AGENTS.md`

- Put cross-deck rules (persona, output language, formatting defaults) in global `AGENTS.md` (`<addon_dir>/user_files/AGENTS.md` or configured `global_agents_md_path`).
- Put deck-specific rules (subject conventions, field semantics, grading rubric) in `<project_dir>/AGENTS.md`.
- Keep both concise: `AGENTS.md` is injected once per ACP session (`session/new.systemPrompt` or turn-1 fallback).

---

## 4. Validate and Finish

1. Run the validator script on every created or modified mode JSON:
   ```bash
   python3 .agents/skills/anki-sidebar-config/scripts/validate_mode.py "<addon_dir>/user_files/modes/<mode_id>.json"
   ```
2. Fix any errors and review warnings (such as unbalanced `{{...}}` braces or unknown tool names).
3. Summarize the files written/updated (mode IDs, quick buttons, and `AGENTS.md` changes) and remind the user to **restart Anki** for the updated mode templates and quick-action buttons to take effect.
