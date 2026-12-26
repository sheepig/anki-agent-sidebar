"""Main Anki add-on controller coordinating hooks, sidebar UI, workspace binding, and ACP runtime."""

from __future__ import annotations

import asyncio
import concurrent.futures
from pathlib import Path
from typing import Any

from .acp.auth import (
    AgentCredentialsStore,
    AuthMethodInfo,
    build_auth_panel_payload,
    detect_agent_auth_status,
    is_auth_required_error,
    launch_terminal_login,
    parse_auth_methods,
)
from .acp.client import AcpClient
from .acp.permissions import PermissionBroker, build_update_ui_payload
from .acp.protocol import JsonRpcError, SessionUpdate, extract_prompt_result_text
from .acp.registry import (
    AgentSpec,
    clear_effective_path_cache,
    merge_agent_catalog,
    resolve_launch_command,
)
from .acp.rollover import SessionContextTracker
from .acp.runtime import (
    AsyncRuntime,
    build_agents_ui_catalog,
    extract_session_model_id,
    install_agent_workflow,
    open_external_url,
)
from .acp.session_options import (
    AgentPreferencesStore,
    AgentSessionOptions,
    fetch_magpie_models,
    merge_session_options_update,
    parse_session_options,
    restore_saved_preferences,
)
from .acp.stream_coalescer import StreamUpdateCoalescer
from .anki_bridge.context import (
    CardContextSnapshot,
    InjectedCardContext,
    build_acp_system_prompt,
    build_card_ui_metadata,
    build_injected_card_context,
    compose_agent_prompt,
    extract_active_reviewer_snapshot,
    extract_snapshot_from_anki_card,
)
from .anki_bridge.hooks import AnkiHookRegistry
from .anki_bridge.mutations import NewCardProposal, NotePatchProposal, extract_anki_patch_blocks
from .auth_handlers import (
    handle_authenticate_agent,
    handle_install_agent,
    handle_open_auth,
    handle_refresh_auth,
    handle_retry_after_auth,
    handle_save_agent_api_key,
)
from .config import USER_FILES_DIR, AddonConfig
from .i18n import LANGUAGE_OPTIONS, get_ui_strings, is_rtl_language, resolve_language
from .mcp.server import AnkiMcpServer
from .mcp_handlers import apply_inline_note_patches, execute_anki_mcp_tool, handle_proposal_command
from .modes.schema import StudyMode
from .session_handlers import (
    handle_prepare_active_agent_session,
    handle_reset_session_async,
    handle_set_session_option,
    handle_start_new_chat,
)
from .settings_handlers import handle_settings_command, resolve_prompt_text
from .settings_service import SettingsService
from .ui.dock import AgentSidebarDock
from .workspace import ResolvedWorkspace, resolve_workspace_for_deck

# Re-exported symbols kept on module for test monkeypatching compatibility.
_COMPAT_EXPORTS = (launch_terminal_login, install_agent_workflow)

TOOLBAR_TOGGLE_CMD = "anki_agent_sidder_toggle"
TOOLBAR_TOGGLE_ID = "anki_agent_sidder_toggle"
TOOLBAR_TOGGLE_LABEL = "Agent"


def _parse_host_port(account: str) -> tuple[str, int] | None:
    cleaned = account.strip()
    if not cleaned or ":" not in cleaned:
        return None
    host, raw_port = cleaned.rsplit(":", 1)
    host = host.strip("[]").strip()
    try:
        port = int(raw_port.strip())
    except ValueError:
        return None
    if not host or port <= 0 or port > 65535:
        return None
    return (host, port)


class AddonController:
    """Top-level controller attached to Anki's main window (mw)."""

    def __init__(
        self,
        mw: Any,
        module_name: str,
        *,
        user_files_dir: Path | None = None,
    ) -> None:
        self._mw = mw
        self._module_name = module_name
        self._user_files_dir = user_files_dir or USER_FILES_DIR
        self._settings = SettingsService(mw, module_name, self._user_files_dir)
        self._credentials = AgentCredentialsStore(self._user_files_dir / "agent_credentials.json")
        self._preferences = AgentPreferencesStore(self._user_files_dir / "agent_preferences.json")
        self._addon_pkg = mw.addonManager.addonFromModule(module_name)
        self._hooks = AnkiHookRegistry()
        self._runtime: AsyncRuntime | None = None
        self._session_lock: asyncio.Lock | None = None
        self._dock: AgentSidebarDock | None = None
        self._client: AcpClient | None = None
        self._active_client_agent_id: str | None = None
        self._session_id: str | None = None
        self._active_project_dir: Path | None = None
        self._session_agents_md_injected = False
        self._last_injected_card_key: tuple[int, str] | None = None
        self._session_generation = 0

        self._config: AddonConfig = self._settings.load_config()
        self._agents: list[AgentSpec] = merge_agent_catalog(custom_agents=self._config.custom_agents)
        self._modes: list[StudyMode] = self._settings.load_all_modes(self._config)
        self._modes_signature = self._settings.modes_dir_signature()
        saved_agent_id = self._preferences.get_last_agent_id()
        if saved_agent_id and any(a.id == saved_agent_id for a in self._agents):
            self._active_agent_id = saved_agent_id
        else:
            self._active_agent_id = self._config.default_agent_id
        saved_mode_id = self._preferences.get_last_mode_id()
        mode_ids = {m.id for m in self._modes}
        if saved_mode_id and saved_mode_id in mode_ids:
            self._active_mode_id = saved_mode_id
        elif self._config.default_mode_id in mode_ids:
            self._active_mode_id = self._config.default_mode_id
        elif self._modes:
            self._active_mode_id = self._modes[0].id
        else:
            self._active_mode_id = self._config.default_mode_id
        self._active_model_id = ""
        self._current_snapshot: CardContextSnapshot | None = None
        self._current_workspace: ResolvedWorkspace | None = None
        self._context_tracker = SessionContextTracker(
            context_window_tokens=self._config.session_rollover.default_context_window_tokens,
            threshold_ratio=self._config.session_rollover.rollover_threshold_ratio,
        )
        self._turn_assistant_chunks: list[str] = []
        self._installing_agents: set[str] = set()
        self._agent_auth_methods: dict[str, list[AuthMethodInfo]] = {}
        self._runtime_auth_status: dict[str, str] = {}
        self._last_agents_ui_by_id: dict[str, dict[str, Any]] = {}
        self._session_options_by_agent: dict[str, AgentSessionOptions] = {}
        self._session_options_loading = False
        self._session_options_updating = False
        self._pending_prompt_text: str | None = None
        self._authenticating_method_id: str | None = None
        self._permissions = PermissionBroker(self._push_ui_event)
        self._stream_coalescer = StreamUpdateCoalescer(
            lambda payload: self._push_ui_event("acp_update", payload)
        )
        self._mcp_server: AnkiMcpServer | None = None
        self._note_proposals: dict[str, NotePatchProposal] = {}
        self._new_card_proposals: dict[str, NewCardProposal] = {}

    def _resolved_language(self) -> str:
        return resolve_language(self._config.language)

    def _ensure_runtime(self) -> AsyncRuntime:
        if self._runtime is None:
            self._runtime = AsyncRuntime()
        return self._runtime

    def _get_session_lock(self) -> asyncio.Lock:
        if self._session_lock is None:
            self._session_lock = asyncio.Lock()
        return self._session_lock

    def install(self) -> None:
        from aqt import gui_hooks

        self._mw.addonManager.setWebExports(self._module_name, r"web/.*")

        self._hooks.register(
            gui_hooks.top_toolbar_did_init_links,
            self._on_top_toolbar_did_init_links,
        )
        self._hooks.register(gui_hooks.profile_did_open, self._on_profile_did_open)
        self._hooks.register(gui_hooks.profile_will_close, self._on_profile_will_close)
        self._hooks.register(gui_hooks.state_did_change, self._on_state_did_change)
        self._hooks.register(gui_hooks.reviewer_did_show_question, self._on_show_question)
        self._hooks.register(gui_hooks.reviewer_did_show_answer, self._on_show_answer)

    def _on_top_toolbar_did_init_links(self, links: list[str], toolbar: Any) -> None:
        strings = get_ui_strings(self._resolved_language())
        links.append(
            toolbar.create_link(
                TOOLBAR_TOGGLE_CMD,
                strings.get("toolbarToggleLabel", TOOLBAR_TOGGLE_LABEL),
                self.toggle_sidebar,
                tip=strings.get("toolbarToggleTip", "Toggle Agent Sidder (ACP)"),
                id=TOOLBAR_TOGGLE_ID,
            )
        )

    def toggle_sidebar(self) -> None:
        if self._dock is None:
            self._ensure_dock()
            if self._dock is not None:
                self._dock.show()
            return
        self._dock.toggle()

    def _ensure_dock(self) -> None:
        if self._dock is not None:
            return
        self._dock = AgentSidebarDock(
            self._mw,
            self._addon_pkg,
            dock_area=self._config.dock_area,
            on_frontend_command=self._handle_frontend_command,
        )

    def _on_profile_did_open(self) -> None:
        self._user_files_dir.mkdir(parents=True, exist_ok=True)
        self._settings.modes_dir.mkdir(parents=True, exist_ok=True)
        (self._user_files_dir / "projects").mkdir(parents=True, exist_ok=True)
        self._ensure_dock()
        if not self._config.auto_open_on_review and self._dock is not None:
            self._dock.dock.hide()

    def _on_profile_will_close(self) -> None:
        self._session_generation += 1
        self._stream_coalescer.clear()
        self._permissions.cancel_all()
        if self._mcp_server is not None:
            self._mcp_server.stop()
            self._mcp_server = None
        if self._runtime is not None and self._client is not None:
            fut = self._runtime.submit(self._client.close())
            try:
                fut.result(timeout=3.0)
            except Exception:
                pass
            self._client = None
            self._active_client_agent_id = None
            self._session_id = None
            self._active_project_dir = None
            self._session_agents_md_injected = False
            self._last_injected_card_key = None
        if self._runtime is not None:
            self._runtime.stop()
            self._runtime = None
        self._session_lock = None
        if self._dock is not None:
            self._dock.close()
            self._dock = None

    def _on_state_did_change(self, new_state: str, old_state: str) -> None:
        if new_state == "review" and self._config.auto_open_on_review:
            self._ensure_dock()
            if self._dock is not None:
                self._dock.show()

    def _on_show_question(self, card: Any) -> None:
        if not self._config.sync_card_context:
            return
        self._current_snapshot = extract_snapshot_from_anki_card(
            card,
            phase="question",
        )
        self._sync_workspace_for_current_card()
        self._push_context()

    def _on_show_answer(self, card: Any) -> None:
        if not self._config.sync_card_context:
            return
        self._current_snapshot = extract_snapshot_from_anki_card(
            card,
            phase="answer",
        )
        self._sync_workspace_for_current_card()
        self._push_context()

    def _active_agent_spec(self) -> AgentSpec | None:
        return next((a for a in self._agents if a.id == self._active_agent_id), None)

    def _active_deck_name(self) -> str:
        return self._settings.active_deck_name(self._current_snapshot)

    def _list_deck_names(self) -> list[str]:
        return self._settings.list_deck_names(self._active_deck_name())

    def _sync_workspace_for_current_card(self) -> ResolvedWorkspace:
        ws = resolve_workspace_for_deck(
            self._active_deck_name(),
            self._config.workspace_binding,
            user_files_dir=self._user_files_dir,
            ensure_dir=True,
        )
        self._current_workspace = ws
        return ws

    def _merged_env_for_agent(self, spec: AgentSpec) -> dict[str, str]:
        merged = dict(spec.env)
        merged.update(self._credentials.get_env_for_agent(spec.id))
        return merged

    def _agent_auth_meta(self, spec: AgentSpec) -> dict[str, Any]:
        cached = self._last_agents_ui_by_id.get(spec.id)
        if cached is not None:
            return dict(cached)
        _, available = resolve_launch_command(spec, user_files_dir=self._user_files_dir)
        status = detect_agent_auth_status(
            spec,
            saved_env=self._credentials.get_env_for_agent(spec.id),
            runtime_status=self._runtime_auth_status.get(spec.id),
        )
        return {"available": available, **status.to_ui_dict()}

    def _build_auth_payload(
        self,
        spec: AgentSpec,
        *,
        required: bool = False,
        reason: str = "",
    ) -> dict[str, Any]:
        return build_auth_panel_payload(
            spec,
            methods=self._agent_auth_methods.get(spec.id),
            saved_env=self._credentials.get_env_for_agent(spec.id),
            runtime_status=self._runtime_auth_status.get(spec.id),
            required=required,
            reason=reason,
            authenticating_method_id=self._authenticating_method_id or "",
            has_pending_prompt=bool(self._pending_prompt_text),
        )

    def _push_auth_state(
        self,
        spec: AgentSpec,
        *,
        required: bool = False,
        reason: str = "",
    ) -> None:
        event_type = "auth_required" if required else "auth_state"
        self._push_ui_event(
            event_type,
            self._build_auth_payload(spec, required=required, reason=reason),
        )

    def _push_session_options_state(
        self,
        *,
        agent_id: str | None = None,
        clear_when_unauthenticated: bool = False,
    ) -> None:
        aid = self._active_agent_id if agent_id is None else agent_id
        opts = (
            AgentSessionOptions()
            if clear_when_unauthenticated
            else (self._session_options_by_agent.get(aid) or AgentSessionOptions())
        )
        self._push_ui_event(
            "session_options",
            opts.to_ui_dict(
                agent_id=aid,
                loading=self._session_options_loading,
                updating=self._session_options_updating,
            ),
        )

    def _push_context(self) -> None:
        if self._dock is None or self._current_snapshot is None:
            return
        payload = self._current_snapshot.to_ui_dict()
        payload.update(
            build_card_ui_metadata(self._mw, self._current_snapshot, deck_name=self._active_deck_name())
        )
        if self._current_workspace is not None:
            payload["projectDir"] = str(self._current_workspace.project_dir)
            payload["projectBindingSource"] = self._current_workspace.source
        self._dock.push_event("card_context", payload)

    def _push_bootstrap_state(self) -> None:
        if self._dock is None:
            return
        self._refresh_current_snapshot_from_reviewer()
        lang = self._resolved_language()
        agents_ui, available_ids = build_agents_ui_catalog(
            self._agents,
            credentials=self._credentials,
            runtime_auth_status=self._runtime_auth_status,
            installing_agents=self._installing_agents,
            user_files_dir=self._user_files_dir,
        )
        self._last_agents_ui_by_id = {entry["id"]: entry for entry in agents_ui}
        if self._active_agent_id not in available_ids:
            if self._config.default_agent_id in available_ids:
                self._active_agent_id = self._config.default_agent_id
            else:
                self._active_agent_id = available_ids[0] if available_ids else ""
        card_meta = build_card_ui_metadata(
            self._mw, self._current_snapshot, deck_name=self._active_deck_name()
        )
        active_opts = self._session_options_by_agent.get(self._active_agent_id) or AgentSessionOptions()
        self._dock.push_event(
            "bootstrap",
            {
                "language": self._config.language,
                "resolvedLanguage": lang,
                "isRtl": is_rtl_language(lang),
                "languages": list(LANGUAGE_OPTIONS),
                "i18n": get_ui_strings(lang),
                "agents": agents_ui,
                "activeAgentId": self._active_agent_id,
                "sessionOptions": active_opts.to_ui_dict(
                    agent_id=self._active_agent_id,
                    loading=self._session_options_loading,
                    updating=self._session_options_updating,
                ),
                "modes": [m.to_ui_dict(lang=lang) for m in self._modes],
                "activeModeId": self._active_mode_id,
                **card_meta,
                "rolloverEnabled": self._config.session_rollover.enabled,
            },
        )
        self._push_context()

    def _handle_frontend_command(self, message: dict[str, Any]) -> None:
        if handle_settings_command(self, message):
            return
        if handle_proposal_command(self, message):
            return

        action = message.get("action")
        if action == "ready":
            self._push_bootstrap_state()
            self._maybe_prepare_active_agent_session()
        elif action == "select_agent":
            target_id = str(message.get("agentId", "")).strip()
            spec = next((a for a in self._agents if a.id == target_id), None)
            if spec is None:
                return
            _, available = resolve_launch_command(spec, user_files_dir=self._user_files_dir)
            if not available:
                return
            self._preferences.set_last_agent_id(spec.id)
            if (
                spec.id == self._active_agent_id
                and self._client is not None
                and self._client.is_running
                and self._active_client_agent_id == spec.id
            ):
                self._push_session_options_state(agent_id=spec.id)
                return
            self._active_agent_id = spec.id
            self._active_model_id = ""
            self._pending_prompt_text = None
            self._session_options_loading = False
            self._session_options_updating = False
            self._context_tracker.reset(
                model_id="",
                context_window_tokens=self._config.session_rollover.default_context_window_tokens,
            )
            self._reset_session_async()
            self._maybe_prepare_active_agent_session()
        elif action == "refresh_agents":
            clear_effective_path_cache()
            self._runtime_auth_status.clear()
            self._push_bootstrap_state()
            self._maybe_prepare_active_agent_session()
        elif action == "install_agent":
            handle_install_agent(self, str(message.get("agentId", "")).strip())
        elif action == "open_auth":
            handle_open_auth(self)
        elif action == "refresh_auth":
            handle_refresh_auth(self)
        elif action == "authenticate_agent":
            handle_authenticate_agent(
                self,
                str(message.get("agentId", "")).strip() or self._active_agent_id,
                str(message.get("methodId", "")).strip(),
            )
        elif action == "save_agent_api_key":
            handle_save_agent_api_key(self, message)
        elif action == "retry_after_auth":
            handle_retry_after_auth(self)
        elif action == "set_session_model":
            self._handle_set_session_option("model", str(message.get("value", "")).strip())
        elif action == "set_session_thought_level":
            self._handle_set_session_option("thought_level", str(message.get("value", "")).strip())
        elif action == "select_mode":
            target_mode_id = str(message.get("modeId", "")).strip()
            if target_mode_id and any(m.id == target_mode_id for m in self._modes):
                self._active_mode_id = target_mode_id
                self._preferences.set_last_mode_id(target_mode_id)
            self._push_context()
        elif action == "reset_session":
            handle_start_new_chat(self)
        elif action == "send_prompt":
            self._refresh_current_snapshot_from_reviewer()
            text = resolve_prompt_text(self, message)
            if text:
                self._send_prompt_async(text)
        elif action == "cancel_prompt":
            self._cancel_prompt_async()
        elif action == "respond_permission":
            self._permissions.resolve(
                str(message.get("requestId", "")).strip(),
                option_id=str(message.get("optionId", "")).strip(),
                cancelled=bool(message.get("cancelled", False)),
            )

    def _open_external_url(self, url: str) -> None:
        open_external_url(url)

    def _push_system_message(self, text: str) -> None:
        self._push_ui_event("system_message", {"message": text})

    def _refresh_current_snapshot_from_reviewer(self) -> None:
        self._current_snapshot = extract_active_reviewer_snapshot(
            self._mw,
            self._current_snapshot,
        )

    def _maybe_prepare_active_agent_session(self) -> None:
        handle_prepare_active_agent_session(self)

    async def _ensure_live_session(
        self,
        spec: AgentSpec,
        workspace: ResolvedWorkspace,
        *,
        auth_meta: dict[str, Any],
        generation: int,
        force_new_session: bool = False,
    ) -> str | None:
        """Start/initialize the ACP client and ensure an active session with restored options."""
        if self._session_generation != generation:
            return None

        cwd = str(workspace.project_dir)
        project_changed = (
            self._active_project_dir is not None and self._active_project_dir != workspace.project_dir
        )
        need_new_client = (
            self._client is None
            or not self._client.is_running
            or self._active_client_agent_id != spec.id
            or project_changed
        )

        if need_new_client:
            if self._client is not None:
                await self._client.close()
                self._client = None
                self._active_client_agent_id = None
                self._session_id = None
                self._session_agents_md_injected = False
                self._last_injected_card_key = None
            if project_changed:
                self._context_tracker.reset(
                    model_id=self._active_model_id,
                    context_window_tokens=self._config.session_rollover.context_window_for_model(
                        self._active_model_id
                    ),
                )

            argv, _ = resolve_launch_command(spec, user_files_dir=self._user_files_dir)
            client = AcpClient(
                argv,
                env=self._merged_env_for_agent(spec),
                cwd=cwd,
                user_files_dir=self._user_files_dir,
                on_update=self._on_acp_update,
                on_permission_request=self._on_acp_permission_request,
            )
            await client.start()
            try:
                await client.initialize(
                    allow_fs_read=self._config.permissions.allow_fs_read
                    or self._config.permissions.allow_project_fs_read,
                    allow_fs_write=self._config.permissions.allow_fs_write
                    or self._config.permissions.allow_project_fs_write,
                    allow_terminal=self._config.permissions.allow_terminal,
                )
            except Exception:
                await client.close()
                raise

            if self._session_generation != generation:
                await client.close()
                return None

            self._client = client
            self._active_client_agent_id = spec.id
            self._agent_auth_methods[spec.id] = parse_auth_methods(client.auth_methods, spec)

        if force_new_session or self._session_id is None:
            assert self._client is not None
            acp_system_prompt = build_acp_system_prompt(workspace)
            mcp_servers = self._ensure_mcp_servers()
            try:
                session_info = await self._client.new_session_info(
                    cwd=cwd,
                    mcp_servers=mcp_servers,
                    system_prompt=acp_system_prompt,
                )
            except JsonRpcError as exc:
                if mcp_servers and not is_auth_required_error(exc):
                    self._push_system_message(f"Anki MCP server unavailable for this agent ({exc}); running without Anki tools.")
                    session_info = await self._client.new_session_info(
                        cwd=cwd,
                        mcp_servers=[],
                        system_prompt=acp_system_prompt,
                    )
                else:
                    raise
            if self._session_generation != generation:
                return None

            self._session_id = str(session_info["sessionId"])
            self._active_project_dir = workspace.project_dir
            self._session_agents_md_injected = bool(self._client.supports_system_prompt)
            self._last_injected_card_key = None

            opts = parse_session_options(session_info)
            if (
                opts.model is None
                and auth_meta.get("authSource") == "magpie_connected"
                and auth_meta.get("authAccount")
            ):
                endpoint = _parse_host_port(str(auth_meta["authAccount"]))
                if endpoint is not None:
                    magpie_model = await asyncio.to_thread(fetch_magpie_models, endpoint[0], endpoint[1])
                    if magpie_model is not None:
                        opts = AgentSessionOptions(model=magpie_model, thought_level=opts.thought_level)

            saved = self._preferences.get_for_agent(spec.id)
            if saved and opts.has_any_options:
                opts = await restore_saved_preferences(self._client, self._session_id, opts, saved)

            if self._session_generation != generation:
                return None

            self._session_options_by_agent[spec.id] = opts
            model_id = opts.current_model_id or extract_session_model_id(session_info)
            if model_id:
                self._apply_model_id(model_id)
            self._session_options_loading = False
            if self._runtime_auth_status.get(spec.id) != "authenticated":
                self._runtime_auth_status[spec.id] = "authenticated"
                self._run_on_main(self._push_bootstrap_state)
            self._push_session_options_state(agent_id=spec.id)

        return self._session_id

    def _handle_set_session_option(self, kind: str, value: str) -> None:
        handle_set_session_option(self, kind, value)

    def _reset_session_async(self) -> None:
        handle_reset_session_async(self)

    def _build_card_injection_for_current_card(self) -> InjectedCardContext | None:
        cfg = self._config.card_context_injection
        if not cfg.enabled or not cfg.fields:
            return None
        return build_injected_card_context(self._current_snapshot, cfg.fields)

    def _cancel_prompt_async(self) -> None:
        self._permissions.cancel_all()
        if self._runtime is None or self._client is None or self._session_id is None:
            return
        self._runtime.submit(self._client.cancel_session(self._session_id))

    def _send_prompt_async(self, user_text: str) -> None:
        cleaned_user = user_text.strip()
        if not cleaned_user:
            return
        spec = self._active_agent_spec()
        if spec is None:
            self._push_error(f"Unknown ACP agent: {self._active_agent_id}")
            return

        runtime = self._ensure_runtime()
        workspace = self._sync_workspace_for_current_card()
        auth_meta = self._agent_auth_meta(spec)
        cwd = str(workspace.project_dir)
        gen = self._session_generation

        rollover_cfg = self._config.session_rollover
        candidate_injection = self._build_card_injection_for_current_card()
        will_start_new_session = (
            self._session_id is None
            or self._client is None
            or not self._client.is_running
            or self._active_client_agent_id != spec.id
            or (self._active_project_dir is not None and self._active_project_dir != workspace.project_dir)
        )
        needs_inject = candidate_injection is not None and (
            will_start_new_session or self._last_injected_card_key != candidate_injection.dedupe_key
        )
        base_prompt = self._compose_prompt(
            cleaned_user,
            workspace=workspace,
            include_agents_md=False,
            injected_card_context=candidate_injection.prompt_text if needs_inject and candidate_injection else "",
        )
        should_rollover = (
            self._session_id is not None
            and rollover_cfg.enabled
            and self._context_tracker.should_rollover(base_prompt)
        )
        if should_rollover:
            self._context_tracker.reset(
                model_id=self._active_model_id,
                context_window_tokens=rollover_cfg.context_window_for_model(self._active_model_id),
            )
            if candidate_injection is not None:
                needs_inject = True

        pending_injection = candidate_injection if needs_inject else None
        turn_started_payload: dict[str, Any] = {"userText": cleaned_user}
        if pending_injection is not None:
            turn_started_payload["injectedContext"] = pending_injection.to_ui_dict()
        self._push_ui_event("turn_started", turn_started_payload)

        async def _run_turn() -> None:
            prev_injected_key = self._last_injected_card_key
            try:
                async with self._get_session_lock():
                    session_id = await self._ensure_live_session(
                        spec,
                        workspace,
                        auth_meta=auth_meta,
                        generation=gen,
                        force_new_session=should_rollover,
                    )
                    if session_id is None or self._client is None:
                        self._push_ui_event(
                            "turn_done",
                            {"stopReason": "cancelled", "hasReply": False, "suppressed": True},
                        )
                        return
                    if should_rollover:
                        self._push_ui_event(
                            "session_rolled_over",
                            {"projectDir": cwd, "modelId": self._active_model_id},
                        )
                    include_agents_md = not self._session_agents_md_injected
                    self._session_agents_md_injected = True
                    prev_injected_key = self._last_injected_card_key
                    if pending_injection is not None:
                        self._last_injected_card_key = pending_injection.dedupe_key
                    client = self._client

                prompt_text = self._compose_prompt(
                    user_text,
                    workspace=workspace,
                    include_agents_md=include_agents_md,
                    injected_card_context=pending_injection.prompt_text if pending_injection else "",
                )
                if not prompt_text.strip():
                    strings = get_ui_strings(self._resolved_language())
                    self._push_error(strings.get("emptyPromptError", "Prompt content is empty."))
                    return

                self._turn_assistant_chunks.clear()
                result = await client.prompt(
                    session_id,
                    [{"type": "text", "text": prompt_text}],
                )
                if self._session_generation != gen:
                    return
                usage = result.get("usage") if isinstance(result, dict) else None
                if isinstance(usage, dict) and isinstance(usage.get("totalTokens"), int):
                    size = usage.get("contextWindow")
                    self._context_tracker.record_reported_usage(
                        int(usage["totalTokens"]),
                        context_window_tokens=int(size) if isinstance(size, int) else None,
                    )
                streamed_text = "".join(self._turn_assistant_chunks)
                fallback_text = "" if streamed_text.strip() else extract_prompt_result_text(result)
                final_reply = streamed_text or fallback_text
                self._context_tracker.record_turn(prompt_text, final_reply)
                self._pending_prompt_text = None

                cleaned_reply, inline_patches = extract_anki_patch_blocks(final_reply)
                inline_proposal_count = 0
                if inline_patches:
                    for patch_res, patch_err in apply_inline_note_patches(self, inline_patches):
                        if patch_err:
                            err_msg = str(patch_res.get("error", "")).strip()
                            if err_msg:
                                self._push_error(err_msg)
                        else:
                            inline_proposal_count += 1

                if self._runtime_auth_status.get(spec.id) != "authenticated":
                    self._runtime_auth_status[spec.id] = "authenticated"
                    self._run_on_main(self._push_bootstrap_state)
                stop_reason = (
                    str(result.get("stopReason", "end_turn"))
                    if isinstance(result, dict)
                    else "end_turn"
                )
                turn_done_payload: dict[str, Any] = {
                    "stopReason": stop_reason,
                    "hasReply": bool((cleaned_reply if inline_patches else final_reply).strip()),
                    "fallbackText": cleaned_reply if (inline_patches and fallback_text) else fallback_text,
                    "hasProposals": inline_proposal_count > 0,
                }
                if inline_patches:
                    turn_done_payload["cleanedText"] = cleaned_reply
                self._stream_coalescer.flush()
                self._push_ui_event("turn_done", turn_done_payload)
            except Exception as exc:
                if self._session_generation != gen:
                    return
                if pending_injection is not None:
                    self._last_injected_card_key = prev_injected_key
                self._stream_coalescer.flush()
                if is_auth_required_error(exc):
                    self._runtime_auth_status[spec.id] = "unauthenticated"
                    self._pending_prompt_text = user_text
                    if self._client is not None and self._client.auth_methods:
                        self._agent_auth_methods[spec.id] = parse_auth_methods(
                            self._client.auth_methods, spec
                        )
                    self._run_on_main(self._push_bootstrap_state)
                    self._push_ui_event("turn_done", {"suppressed": True})
                    self._push_auth_state(spec, required=True, reason=str(exc))
                else:
                    self._push_error(str(exc))

        runtime.submit(_run_turn())

    def _ensure_mcp_servers(self) -> list[dict[str, Any]]:
        try:
            if self._mcp_server is None:
                self._mcp_server = AnkiMcpServer(
                    lambda name, args: execute_anki_mcp_tool(self, name, args),
                    is_tool_enabled=lambda name: self._config.permissions.is_mcp_tool_enabled(name),
                )
            if not self._mcp_server.is_running:
                self._mcp_server.start()
            return [self._mcp_server.to_acp_http_spec()]
        except Exception:
            return []

    async def _on_acp_permission_request(self, params: dict[str, Any]) -> dict[str, Any]:
        self._stream_coalescer.flush()
        perms = self._config.permissions
        return await self._permissions.handle_request(
            params,
            auto_allow_all_tools=perms.auto_allow_all_tools,
            auto_allow_read_tools=perms.auto_allow_read_tools,
            allow_fs_read=perms.allow_fs_read,
            allow_project_fs_read=perms.allow_project_fs_read,
            project_dir=self._active_project_dir,
            has_interactive_ui=self._dock is not None,
        )

    def _apply_model_id(self, model_id: str) -> None:
        cleaned = model_id.strip()
        if not cleaned:
            return
        self._active_model_id = cleaned
        window = self._config.session_rollover.context_window_for_model(cleaned)
        self._context_tracker.update_model(cleaned, window)

    def _compose_prompt(
        self,
        user_text: str,
        *,
        workspace: ResolvedWorkspace,
        include_agents_md: bool,
        injected_card_context: str = "",
    ) -> str:
        return compose_agent_prompt(
            user_text,
            workspace=workspace,
            include_agents_md=include_agents_md,
            injected_card_context=injected_card_context,
        )

    def _on_acp_update(self, update: SessionUpdate) -> None:
        if update.update_type in {
            "agent_message_chunk",
            "agent_message",
            "agent_thought_chunk",
            "tool_call",
            "tool_call_update",
        } and (
            not self._session_id
            or (update.session_id and update.session_id != self._session_id)
        ):
            return
        if update.update_type in {"agent_message_chunk", "agent_message"} and update.text:
            self._turn_assistant_chunks.append(update.text)
        elif update.update_type == "usage_update":
            used = update.raw.get("used")
            size = update.raw.get("size")
            if isinstance(used, int):
                self._context_tracker.record_reported_usage(
                    used,
                    context_window_tokens=int(size) if isinstance(size, int) else None,
                )
        elif update.update_type in {"current_model_update", "config_option_update"}:
            aid = self._active_client_agent_id or self._active_agent_id
            if aid:
                updated = merge_session_options_update(
                    self._session_options_by_agent.get(aid),
                    update.raw,
                )
                self._session_options_by_agent[aid] = updated
                model_id = (
                    updated.current_model_id
                    or extract_session_model_id(update.raw)
                    or str(update.raw.get("modelId", "")).strip()
                )
                if model_id:
                    self._apply_model_id(model_id)
                if aid == self._active_agent_id:
                    self._push_session_options_state(agent_id=aid)
        self._stream_coalescer.push(build_update_ui_payload(update))

    def _push_error(self, message: str) -> None:
        self._push_ui_event("error", {"message": message})

    def _push_ui_event(self, event_type: str, payload: dict[str, Any]) -> None:
        def _deliver() -> None:
            if self._dock is not None:
                self._dock.push_event(event_type, payload)

        self._run_on_main(_deliver)

    def _run_on_main(self, fn: Any) -> None:
        if getattr(self._mw, "taskman", None) is not None:
            self._mw.taskman.run_on_main(fn)
        else:
            fn()

    def _call_on_main_sync(self, fn: Any, timeout: float = 15.0) -> Any:
        if getattr(self._mw, "taskman", None) is None:
            return fn()
        fut: concurrent.futures.Future[Any] = concurrent.futures.Future()

        def _invoke() -> None:
            try:
                fut.set_result(fn())
            except Exception as exc:
                fut.set_exception(exc)

        self._mw.taskman.run_on_main(_invoke)
        return fut.result(timeout=timeout)
