"""Settings, prompts, and mode-editor command handlers for AddonController."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .anki_bridge.context import render_card_template
from .i18n import get_ui_strings
from .workspace import resolve_workspace_for_deck

SETTINGS_ACTIONS = frozenset(
    {
        "open_settings",
        "select_settings_deck",
        "set_language",
        "set_permissions",
        "set_mcp_tools",
        "set_session_rollover",
        "set_card_context_injection",
        "browse_project_dir",
        "save_project_settings",
        "save_prompts",
        "save_mode",
        "reset_builtin_mode",
        "delete_mode",
    }
)


def handle_settings_command(controller: Any, message: dict[str, Any]) -> bool:
    """Handle settings/mode-editor/preview UI commands; return True if handled."""
    action = str(message.get("action", ""))
    if action not in SETTINGS_ACTIONS:
        return False

    if action == "open_settings":
        if sync_modes_from_disk(controller):
            controller._push_bootstrap_state()
        push_settings_state(controller, str(message.get("deckName", "")))
    elif action == "select_settings_deck":
        push_settings_state(controller, str(message.get("deckName", "")))
    elif action == "set_language":
        controller._config = controller._settings.set_language(str(message.get("language", "auto")))
        controller._push_bootstrap_state()
        push_settings_state(controller)
        push_notice(controller, "savedNotice")
    elif action == "set_permissions":
        auto_allow = message.get("autoAllowAllTools")
        confirm_write = message.get("requireConfirmNoteWrite")
        controller._config = controller._settings.set_permissions(
            auto_allow_all_tools=bool(auto_allow) if auto_allow is not None else None,
            require_confirm_note_write=bool(confirm_write) if confirm_write is not None else None,
        )
        push_settings_state(controller)
        push_notice(controller, "savedNotice")
    elif action == "set_mcp_tools":
        raw_tools = message.get("tools")
        if isinstance(raw_tools, dict):
            controller._config = controller._settings.set_mcp_tools(raw_tools)
            push_settings_state(controller)
            push_notice(controller, "savedNotice")
    elif action == "set_session_rollover":
        controller._config = controller._settings.set_session_rollover(
            enabled=bool(message.get("enabled", True))
        )
        controller._push_bootstrap_state()
        push_settings_state(controller)
        push_notice(controller, "savedNotice")
    elif action == "set_card_context_injection":
        raw_enabled = message.get("enabled")
        raw_fields = message.get("fields")
        fields_list = list(raw_fields) if isinstance(raw_fields, list) else None
        controller._config = controller._settings.set_card_context_injection(
            enabled=bool(raw_enabled) if raw_enabled is not None else None,
            fields=fields_list,
        )
        controller._last_injected_card_key = None
        if (
            controller._last_prompt_card_id is None
            and controller._client is not None
            and controller._client.supports_system_prompt
        ):
            controller._session_id = None
            controller._session_agents_md_injected = False
        push_settings_state(controller)
        push_notice(controller, "savedNotice")
    elif action == "browse_project_dir":
        _browse_project_dir(controller, str(message.get("deckName", "")))
    elif action == "save_project_settings":
        _save_project_settings(controller, message)
    elif action == "save_prompts":
        _save_prompts(controller, message)
    elif action == "save_mode":
        _save_mode(controller, message)
    elif action == "reset_builtin_mode":
        _reset_builtin_mode(controller, str(message.get("modeId", "")))
    elif action == "delete_mode":
        _delete_mode(controller, str(message.get("modeId", "")))
    return True


def push_settings_state(controller: Any, deck_name: str | None = None) -> None:
    if controller._dock is None:
        return
    controller._refresh_current_snapshot_from_reviewer()
    target_deck = (deck_name or "").strip() or controller._active_deck_name()
    payload = controller._settings.build_settings_payload(
        controller._config,
        resolved_language=controller._resolved_language(),
        target_deck=target_deck,
        decks=controller._list_deck_names(),
        current_snapshot=controller._current_snapshot,
    )
    controller._dock.push_event("settings_state", payload)


def push_notice(controller: Any, key: str, *, is_error: bool = False) -> None:
    if controller._dock is None:
        return
    strings = get_ui_strings(controller._resolved_language())
    controller._dock.push_event(
        "settings_notice",
        {"message": strings.get(key, key), "isError": is_error},
    )


def _browse_project_dir(controller: Any, deck_name: str) -> None:
    try:
        from aqt.qt import QFileDialog
    except ImportError:
        return
    ws = resolve_workspace_for_deck(
        deck_name or controller._active_deck_name(),
        controller._config.workspace_binding,
        user_files_dir=controller._user_files_dir,
        ensure_dir=False,
    )
    start_dir = str(ws.project_dir) if ws.project_dir.exists() else str(Path.home())
    strings = get_ui_strings(controller._resolved_language())
    chosen = QFileDialog.getExistingDirectory(
        controller._mw,
        strings.get("projectDirLabel", "Bound Project Directory"),
        start_dir,
    )
    if chosen and controller._dock is not None:
        controller._dock.push_event("picked_project_dir", {"path": chosen})


def _save_project_settings(controller: Any, message: dict[str, Any]) -> None:
    deck_name = str(message.get("deckName", "")).strip() or controller._active_deck_name()
    controller._config = controller._settings.save_project_settings(
        deck_name=deck_name,
        project_dir=str(message.get("projectDir", "")).strip(),
    )
    controller._sync_workspace_for_current_card()
    controller._push_bootstrap_state()
    push_settings_state(controller, deck_name)
    push_notice(controller, "savedNotice")


def _save_prompts(controller: Any, message: dict[str, Any]) -> None:
    deck_name = str(message.get("deckName", "")).strip() or controller._active_deck_name()
    controller._config = controller._settings.save_prompts(
        deck_name=deck_name,
        global_path_override=str(message.get("globalAgentsPath", "")).strip(),
        global_content=str(message.get("globalAgentsMd", "")),
        project_content=str(message.get("projectAgentsMd", "")),
    )
    controller._sync_workspace_for_current_card()
    controller._reset_session_async()
    push_settings_state(controller, deck_name)
    push_notice(controller, "savedNotice")


def sync_modes_from_disk(controller: Any, *, force: bool = False) -> bool:
    """Reload controller._modes when user_files/modes/*.json changed on disk (or forced)."""
    sig = controller._settings.modes_dir_signature()
    if not force and sig == getattr(controller, "_modes_signature", None):
        return False
    controller._modes = controller._settings.load_all_modes(controller._config)
    controller._modes_signature = sig
    return True


def resolve_prompt_text(controller: Any, message: dict[str, Any]) -> str:
    """Resolve quick-action templates from latest modes and render {{field}} on live card."""
    text = str(message.get("text", "")).strip()
    mode_id = str(message.get("modeId", "")).strip()
    qa_index = message.get("quickActionIndex")
    if mode_id and qa_index is not None:
        if sync_modes_from_disk(controller):
            controller._push_bootstrap_state()
        resolved_tpl = controller._settings.resolve_quick_action_prompt(
            controller._modes,
            mode_id=mode_id,
            index=qa_index,
            lang=controller._resolved_language(),
        )
        if resolved_tpl:
            text = resolved_tpl
    if (message.get("isTemplate") or (mode_id and qa_index is not None)) and text:
        if controller._current_snapshot is not None:
            text = render_card_template(text, controller._current_snapshot) or text
    return text


def _save_mode(controller: Any, message: dict[str, Any]) -> None:
    safe_id, _ = controller._settings.save_mode(message, controller._modes)
    if safe_id is None:
        push_notice(controller, "modeNameRequired", is_error=True)
        return
    sync_modes_from_disk(controller, force=True)
    controller._active_mode_id = safe_id
    controller._preferences.set_last_mode_id(safe_id)
    controller._push_bootstrap_state()
    push_notice(controller, "savedNotice")


def _reset_builtin_mode(controller: Any, mode_id: str) -> None:
    updated = controller._settings.reset_builtin_mode(mode_id)
    if updated is not None:
        controller._config = updated
    sync_modes_from_disk(controller, force=True)
    controller._push_bootstrap_state()
    push_notice(controller, "modeResetNotice")


def _delete_mode(controller: Any, mode_id: str) -> None:
    updated = controller._settings.delete_custom_mode(mode_id)
    if updated is not None:
        controller._config = updated
    sync_modes_from_disk(controller, force=True)
    if controller._active_mode_id == mode_id:
        controller._active_mode_id = controller._modes[0].id if controller._modes else "tutor"
        controller._preferences.set_last_mode_id(controller._active_mode_id)
    elif controller._preferences.get_last_mode_id() == mode_id:
        controller._preferences.set_last_mode_id(controller._active_mode_id)
    controller._push_bootstrap_state()
    push_notice(controller, "modeDeletedNotice")
