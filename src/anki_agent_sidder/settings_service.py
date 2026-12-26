"""Configuration, project binding, AGENTS.md, and mode template persistence helpers."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .anki_bridge.context import (
    CardContextSnapshot,
    build_card_ui_metadata,
)
from .config import AddonConfig, load_default_config_dict, merge_config
from .i18n import LANGUAGE_OPTIONS, normalize_language_code
from .mcp.tool_l10n import get_mcp_tool_description
from .mcp.tools import ANKI_MCP_TOOL_NAMES, ANKI_MCP_TOOLS
from .modes.schema import (
    BUILTIN_MODE_IDS,
    StudyMode,
    delete_mode_file,
    generate_unique_mode_id,
    load_modes,
    parse_quick_actions,
    sanitize_mode_id,
    save_mode_to_dir,
)
from .workspace import resolve_global_agents_md_path, resolve_workspace_for_deck


class SettingsService:
    """Handles config read/write, workspace bindings, prompt files, and mode CRUD."""

    def __init__(self, mw: Any, module_name: str, user_files_dir: Path) -> None:
        self._mw = mw
        self._module_name = module_name
        self._user_files_dir = user_files_dir

    @property
    def modes_dir(self) -> Path:
        return self._user_files_dir / "modes"

    def load_config(self) -> AddonConfig:
        return merge_config(self._mw.addonManager.getConfig(self._module_name))

    def read_raw_config(self) -> dict[str, Any]:
        raw = self._mw.addonManager.getConfig(self._module_name)
        if isinstance(raw, dict):
            return json.loads(json.dumps(raw))
        return load_default_config_dict()

    def write_raw_config(self, raw: dict[str, Any]) -> AddonConfig:
        writer = getattr(self._mw.addonManager, "writeConfig", None)
        if callable(writer):
            writer(self._module_name, raw)
        return merge_config(raw)

    def list_deck_names(self, active_deck: str) -> list[str]:
        col = getattr(self._mw, "col", None)
        names: list[str] = []
        if col is not None:
            try:
                for entry in col.decks.all_names_and_ids():
                    name = getattr(entry, "name", None)
                    if name:
                        names.append(str(name))
            except Exception:
                pass
        if active_deck and active_deck not in names:
            names.insert(0, active_deck)
        return names

    def active_deck_name(self, snapshot: CardContextSnapshot | None) -> str:
        if snapshot is not None and snapshot.deck_name:
            return snapshot.deck_name
        col = getattr(self._mw, "col", None)
        if col is not None:
            try:
                current = col.decks.current()
                if isinstance(current, dict) and current.get("name"):
                    return str(current["name"])
            except Exception:
                pass
        return "Default"

    def load_all_modes(self, config: AddonConfig) -> list[StudyMode]:
        return load_modes(
            custom_modes_dir=self.modes_dir,
            config_custom_modes=config.custom_modes,
        )

    def modes_dir_signature(self) -> tuple[tuple[str, int, int], ...]:
        """Return a lightweight signature of user_files/modes/*.json for hot-reload detection."""
        if not self.modes_dir.is_dir():
            return ()
        entries: list[tuple[str, int, int]] = []
        for path in sorted(self.modes_dir.glob("*.json")):
            try:
                st = path.stat()
            except OSError:
                continue
            entries.append((path.name, st.st_mtime_ns, st.st_size))
        return tuple(entries)

    def resolve_quick_action_prompt(
        self,
        modes: list[StudyMode],
        *,
        mode_id: str,
        index: Any,
        lang: str,
    ) -> str | None:
        """Resolve the authoritative prompt template for a saved/localized quick action."""
        if isinstance(index, bool) or not isinstance(index, int) or index < 0:
            return None
        target = next((m for m in modes if m.id == mode_id), None)
        if target is None:
            return None
        ui_actions = target.to_ui_dict(lang=lang).get("quickActions") or []
        if index >= len(ui_actions):
            return None
        entry = ui_actions[index]
        if isinstance(entry, dict):
            prompt = str(entry.get("prompt") or entry.get("label") or "").strip()
            return prompt or None
        return None

    def set_language(self, language: str) -> AddonConfig:
        raw_lang = language.strip().lower()
        cleaned = "auto" if raw_lang == "auto" else (normalize_language_code(raw_lang) or "auto")
        raw = self.read_raw_config()
        raw["language"] = cleaned
        return self.write_raw_config(raw)

    def set_permissions(
        self,
        *,
        auto_allow_all_tools: bool | None = None,
        require_confirm_note_write: bool | None = None,
    ) -> AddonConfig:
        raw = self.read_raw_config()
        perms = dict(raw.get("permissions") or {})
        if auto_allow_all_tools is not None:
            perms["auto_allow_all_tools"] = bool(auto_allow_all_tools)
            if auto_allow_all_tools:
                perms["allow_terminal"] = True
        if require_confirm_note_write is not None:
            perms["require_confirm_note_write"] = bool(require_confirm_note_write)
        raw["permissions"] = perms
        return self.write_raw_config(raw)

    def set_mcp_tools(self, updates: dict[str, Any]) -> AddonConfig:
        raw = self.read_raw_config()
        perms = dict(raw.get("permissions") or {})
        existing = dict(perms.get("mcp_tools") or {})
        for tool in ANKI_MCP_TOOLS:
            existing.setdefault(tool.name, True)
        for name, enabled in updates.items():
            key = str(name).strip()
            if key in ANKI_MCP_TOOL_NAMES:
                existing[key] = bool(enabled)
        perms["mcp_tools"] = existing
        raw["permissions"] = perms
        return self.write_raw_config(raw)

    def set_session_rollover(self, *, enabled: bool) -> AddonConfig:
        raw = self.read_raw_config()
        rollover = dict(raw.get("session_rollover") or {})
        rollover["enabled"] = bool(enabled)
        raw["session_rollover"] = rollover
        return self.write_raw_config(raw)

    def set_card_context_injection(
        self,
        *,
        enabled: bool | None = None,
        fields: list[str] | None = None,
    ) -> AddonConfig:
        raw = self.read_raw_config()
        injection = dict(raw.get("card_context_injection") or {})
        if enabled is not None:
            injection["enabled"] = bool(enabled)
        if fields is not None:
            cleaned: list[str] = []
            seen: set[str] = set()
            for item in fields:
                name = str(item).strip()
                key = name.lower()
                if name and key not in seen:
                    seen.add(key)
                    cleaned.append(name)
            injection["fields"] = cleaned
        raw["card_context_injection"] = injection
        return self.write_raw_config(raw)

    def build_settings_payload(
        self,
        config: AddonConfig,
        *,
        resolved_language: str,
        target_deck: str,
        decks: list[str],
        current_snapshot: CardContextSnapshot | None = None,
    ) -> dict[str, Any]:
        ws = resolve_workspace_for_deck(
            target_deck,
            config.workspace_binding,
            user_files_dir=self._user_files_dir,
            ensure_dir=False,
        )
        global_path = resolve_global_agents_md_path(
            config.workspace_binding,
            user_files_dir=self._user_files_dir,
        )
        card_meta = build_card_ui_metadata(self._mw, current_snapshot, deck_name=target_deck)
        return {
            "language": config.language,
            "resolvedLanguage": resolved_language,
            "languages": list(LANGUAGE_OPTIONS),
            "deckName": target_deck,
            "decks": decks,
            **card_meta,
            "explicitProjectDir": config.workspace_binding.deck_bindings.get(target_deck, ""),
            "resolvedProjectDir": str(ws.project_dir),
            "projectBindingSource": ws.source,
            "globalAgentsMdPath": config.workspace_binding.global_agents_md_path,
            "resolvedGlobalAgentsMdPath": str(global_path),
            "globalAgentsMd": ws.global_agents_md,
            "projectAgentsMdPath": str(ws.project_dir / "AGENTS.md"),
            "projectAgentsMd": ws.project_agents_md,
            "autoAllowAllTools": config.permissions.auto_allow_all_tools,
            "requireConfirmNoteWrite": config.permissions.require_confirm_note_write,
            "rolloverEnabled": config.session_rollover.enabled,
            "cardContextInjectionEnabled": config.card_context_injection.enabled,
            "cardContextInjectionFields": list(config.card_context_injection.fields),
            "mcpTools": [
                {
                    "name": tool.name,
                    "category": tool.category,
                    "mutatesCollection": tool.mutates_collection,
                    "enabled": config.permissions.is_mcp_tool_enabled(tool.name),
                    "description": get_mcp_tool_description(
                        tool.name,
                        resolved_language,
                        fallback=tool.description,
                    ),
                }
                for tool in ANKI_MCP_TOOLS
            ],
        }

    def save_project_settings(
        self,
        *,
        deck_name: str,
        project_dir: str,
    ) -> AddonConfig:
        raw = self.read_raw_config()
        ws_cfg = dict(raw.get("workspace_binding") or {})
        bindings = dict(ws_cfg.get("deck_bindings") or {})
        if project_dir:
            bindings[deck_name] = project_dir
        else:
            bindings.pop(deck_name, None)
        ws_cfg["deck_bindings"] = bindings
        raw["workspace_binding"] = ws_cfg

        return self.write_raw_config(raw)

    def save_prompts(
        self,
        *,
        deck_name: str,
        global_path_override: str,
        global_content: str,
        project_content: str,
    ) -> AddonConfig:
        raw = self.read_raw_config()
        ws_cfg = dict(raw.get("workspace_binding") or {})
        ws_cfg["global_agents_md_path"] = global_path_override
        raw["workspace_binding"] = ws_cfg
        config = self.write_raw_config(raw)

        global_path = resolve_global_agents_md_path(
            config.workspace_binding,
            user_files_dir=self._user_files_dir,
        )
        global_path.parent.mkdir(parents=True, exist_ok=True)
        global_path.write_text(global_content, encoding="utf-8")

        ws = resolve_workspace_for_deck(
            deck_name,
            config.workspace_binding,
            user_files_dir=self._user_files_dir,
            ensure_dir=True,
        )
        ws.project_dir.mkdir(parents=True, exist_ok=True)
        (ws.project_dir / "AGENTS.md").write_text(project_content, encoding="utf-8")
        return config

    def save_mode(
        self,
        message: dict[str, Any],
        existing_modes: list[StudyMode],
    ) -> tuple[str | None, StudyMode | None]:
        name = str(message.get("name", "")).strip()
        raw_id = str(message.get("id", "")).strip()
        if not name and not raw_id:
            return (None, None)

        if raw_id:
            safe_id = sanitize_mode_id(raw_id)
            if not safe_id:
                safe_id = generate_unique_mode_id(m.id for m in existing_modes)
        else:
            safe_id = generate_unique_mode_id(m.id for m in existing_modes)

        existing = next((m for m in existing_modes if m.id == safe_id), None)
        allowed_tools = (
            list(existing.allowed_tools)
            if existing is not None
            else ["get_current_card", "search_notes", "propose_note_patch"]
        )
        description = (
            str(message["description"]).strip()
            if "description" in message
            else (existing.description if existing is not None else "")
        )
        quick_actions = [
            qa.to_storage_dict() for qa in parse_quick_actions(message.get("quickActions"))
        ]

        mode = StudyMode.from_dict(
            {
                "id": safe_id,
                "name": name or safe_id,
                "description": description,
                "output_format": str(message.get("outputFormat", "markdown")),
                "allowed_tools": allowed_tools,
                "quick_actions": quick_actions,
            },
            source=f"file:{safe_id}.json",
        )
        save_mode_to_dir(mode, self.modes_dir)
        return (safe_id, mode)

    def remove_mode_from_config(self, mode_id: str) -> AddonConfig | None:
        raw = self.read_raw_config()
        existing = raw.get("custom_modes")
        if not isinstance(existing, list):
            return None
        filtered = [
            item
            for item in existing
            if not (isinstance(item, dict) and str(item.get("id", "")).strip() == mode_id)
        ]
        if len(filtered) == len(existing):
            return None
        raw["custom_modes"] = filtered
        return self.write_raw_config(raw)

    def reset_builtin_mode(self, mode_id: str) -> AddonConfig | None:
        if mode_id not in BUILTIN_MODE_IDS:
            return None
        delete_mode_file(mode_id, self.modes_dir)
        return self.remove_mode_from_config(mode_id)

    def delete_custom_mode(self, mode_id: str) -> AddonConfig | None:
        if not mode_id or mode_id in BUILTIN_MODE_IDS:
            return None
        delete_mode_file(mode_id, self.modes_dir)
        return self.remove_mode_from_config(mode_id)
