"""Authentication and agent installation handlers for AddonController."""

from __future__ import annotations

import sys
from typing import Any

from .acp.auth import (
    AuthMethodInfo,
    default_env_var_for_agent,
    parse_auth_methods,
    resolve_terminal_login_argv,
)
from .acp.registry import (
    can_auto_install_agent,
    clear_effective_path_cache,
    get_effective_path,
    resolve_launch_command,
)
from .acp.runtime import INSTALL_PROGRESS_NOTICE_KEYS
from .i18n import get_ui_strings


def _addon_mod(controller: Any) -> Any:
    return sys.modules[controller.__class__.__module__]


def handle_open_auth(controller: Any) -> None:
    spec = controller._active_agent_spec()
    if spec is None:
        return
    controller._push_bootstrap_state()
    controller._push_auth_state(spec, required=False)


def handle_refresh_auth(controller: Any) -> None:
    controller._runtime_auth_status.clear()
    clear_effective_path_cache()
    controller._push_bootstrap_state()
    spec = controller._active_agent_spec()
    if spec is not None:
        controller._push_auth_state(spec, required=False)
        controller._maybe_prepare_active_agent_session()


def handle_authenticate_agent(controller: Any, agent_id: str, method_id: str) -> None:
    spec = next((a for a in controller._agents if a.id == agent_id), None)
    if spec is None or not method_id:
        return

    methods = controller._agent_auth_methods.get(spec.id) or parse_auth_methods([], spec)
    method = next((m for m in methods if m.id == method_id), None)
    if method is None:
        method = AuthMethodInfo(id=method_id, name=method_id, auth_type="agent")

    strings = get_ui_strings(controller._resolved_language())
    mod = _addon_mod(controller)

    if method.auth_type == "terminal":
        argv = resolve_terminal_login_argv(method, spec, user_files_dir=controller._user_files_dir)
        workspace = controller._sync_workspace_for_current_card()
        controller._reset_session_async()
        ok, detail = mod.launch_terminal_login(
            argv,
            env=controller._merged_env_for_agent(spec),
            cwd=str(workspace.project_dir),
            user_files_dir=controller._user_files_dir,
        )
        if ok:
            controller._push_system_message(
                strings["authTerminalLaunchedNotice"].format(name=spec.name)
            )
        else:
            controller._push_system_message(
                strings["authTerminalFailedNotice"].format(cmd=detail)
            )
        controller._push_auth_state(spec, required=False)
        return

    if method.auth_type == "env_var":
        controller._push_auth_state(spec, required=False)
        return

    controller._authenticating_method_id = method.id
    controller._push_auth_state(spec, required=False)

    runtime = controller._ensure_runtime()
    workspace = controller._sync_workspace_for_current_card()
    argv, _ = resolve_launch_command(spec, user_files_dir=controller._user_files_dir)
    cwd = str(workspace.project_dir)

    async def _run_auth() -> None:
        try:
            async with controller._get_session_lock():
                if (
                    controller._client is None
                    or not controller._client.is_running
                    or controller._active_client_agent_id != spec.id
                ):
                    if controller._client is not None:
                        await controller._client.close()
                    controller._client = mod.AcpClient(
                        argv,
                        env=controller._merged_env_for_agent(spec),
                        cwd=cwd,
                        user_files_dir=controller._user_files_dir,
                        on_update=controller._on_acp_update,
                        on_permission_request=controller._on_acp_permission_request,
                    )
                    controller._active_client_agent_id = spec.id
                    controller._session_id = None
                    controller._session_agents_md_injected = False
                    await controller._client.start()
                    await controller._client.initialize(
                        allow_fs_read=controller._config.permissions.allow_fs_read
                        or controller._config.permissions.allow_project_fs_read,
                        allow_fs_write=controller._config.permissions.allow_fs_write
                        or controller._config.permissions.allow_project_fs_write,
                        allow_terminal=controller._config.permissions.allow_terminal,
                    )
                    controller._agent_auth_methods[spec.id] = parse_auth_methods(
                        controller._client.auth_methods, spec
                    )
                await controller._client.authenticate(method.id)

            def _on_ok() -> None:
                controller._authenticating_method_id = None
                controller._runtime_auth_status[spec.id] = "authenticated"
                latest = get_ui_strings(controller._resolved_language())
                controller._push_bootstrap_state()
                controller._push_ui_event("auth_succeeded", {"agentId": spec.id})
                controller._push_system_message(latest["authSuccessNotice"].format(name=spec.name))
                pending = controller._pending_prompt_text
                controller._pending_prompt_text = None
                if pending:
                    controller._send_prompt_async(pending)
                else:
                    controller._maybe_prepare_active_agent_session()

            controller._run_on_main(_on_ok)
        except Exception as exc:
            err_text = str(exc)

            def _on_err() -> None:
                controller._authenticating_method_id = None
                latest = get_ui_strings(controller._resolved_language())
                controller._push_auth_state(spec, required=True, reason=err_text)
                controller._push_error(
                    latest["authFailedNotice"].format(name=spec.name, detail=err_text)
                )

            controller._run_on_main(_on_err)

    runtime.submit(_run_auth())


def handle_save_agent_api_key(controller: Any, message: dict[str, Any]) -> None:
    agent_id = str(message.get("agentId", "")).strip() or controller._active_agent_id
    spec = next((a for a in controller._agents if a.id == agent_id), None)
    if spec is None:
        return
    env_var = str(message.get("envVar", "")).strip() or default_env_var_for_agent(spec.id)
    api_key = str(message.get("apiKey", "")).strip()
    clear_all = bool(message.get("clear", False))

    strings = get_ui_strings(controller._resolved_language())
    if clear_all:
        controller._credentials.clear_agent(spec.id)
        notice = strings["authClearedKeyNotice"].format(name=spec.name)
    elif env_var:
        controller._credentials.set_env_var(spec.id, env_var, api_key)
        notice = (
            strings["authSavedKeyNotice"].format(name=spec.name)
            if api_key
            else strings["authClearedKeyNotice"].format(name=spec.name)
        )
    else:
        return

    controller._runtime_auth_status.pop(spec.id, None)
    controller._reset_session_async()
    controller._push_bootstrap_state()
    controller._push_system_message(notice)

    if api_key and not clear_all:
        controller._push_ui_event("auth_succeeded", {"agentId": spec.id})
        pending = controller._pending_prompt_text
        controller._pending_prompt_text = None
        if pending:
            controller._send_prompt_async(pending)
        else:
            controller._maybe_prepare_active_agent_session()
    else:
        controller._push_auth_state(spec, required=False)
        controller._maybe_prepare_active_agent_session()


def handle_retry_after_auth(controller: Any) -> None:
    spec = controller._active_agent_spec()
    if spec is not None:
        controller._runtime_auth_status.pop(spec.id, None)
    controller._reset_session_async()
    controller._push_bootstrap_state()
    if spec is not None:
        controller._push_ui_event("auth_succeeded", {"agentId": spec.id})
    pending = controller._pending_prompt_text
    controller._pending_prompt_text = None
    if pending:
        controller._send_prompt_async(pending)
    else:
        controller._maybe_prepare_active_agent_session()


def handle_install_agent(controller: Any, agent_id: str) -> None:
    spec = next((a for a in controller._agents if a.id == agent_id), None)
    if spec is None or agent_id in controller._installing_agents:
        return

    strings = get_ui_strings(controller._resolved_language())
    effective_path = get_effective_path(user_files_dir=controller._user_files_dir)
    if not can_auto_install_agent(spec, path=effective_path, user_files_dir=controller._user_files_dir):
        if spec.install_url:
            controller._open_external_url(spec.install_url)
            controller._push_system_message(
                strings["installDocsOpenedNotice"].format(name=spec.name)
            )
        else:
            controller._push_system_message(
                strings["installUnavailableNotice"].format(name=spec.name)
            )
        return

    controller._installing_agents.add(agent_id)
    controller._push_bootstrap_state()

    runtime = controller._ensure_runtime()
    mod = _addon_mod(controller)

    def _on_progress(stage: str) -> None:
        key = INSTALL_PROGRESS_NOTICE_KEYS.get(stage)
        if not key:
            return

        def _notify() -> None:
            latest_strings = get_ui_strings(controller._resolved_language())
            if key in latest_strings:
                controller._push_system_message(latest_strings[key].format(name=spec.name))

        controller._run_on_main(_notify)

    async def _run_install() -> None:
        succeeded, detail = await mod.install_agent_workflow(
            spec,
            user_files_dir=controller._user_files_dir,
            on_progress=_on_progress,
        )

        def _finish() -> None:
            controller._installing_agents.discard(agent_id)
            clear_effective_path_cache()
            latest_strings = get_ui_strings(controller._resolved_language())
            if succeeded:
                _, now_available = resolve_launch_command(
                    spec,
                    user_files_dir=controller._user_files_dir,
                )
                if now_available:
                    controller._active_agent_id = spec.id
                    controller._preferences.set_last_agent_id(spec.id)
                controller._push_bootstrap_state()
                controller._push_system_message(
                    latest_strings["installSuccessNotice"].format(name=spec.name)
                )
                controller._maybe_prepare_active_agent_session()
            else:
                controller._push_bootstrap_state()
                controller._push_error(
                    latest_strings["installFailedNotice"].format(
                        name=spec.name,
                        detail=detail or "unknown error",
                    )
                )

        controller._run_on_main(_finish)

    runtime.submit(_run_install())
