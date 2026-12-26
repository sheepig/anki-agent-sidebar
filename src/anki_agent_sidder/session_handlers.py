"""Session lifecycle and option update handlers for AddonController."""

from __future__ import annotations

from typing import Any

from .acp.auth import is_auth_required_error, parse_auth_methods
from .acp.session_options import AgentSessionOptions, apply_session_option
from .i18n import get_ui_strings


def handle_prepare_active_agent_session(controller: Any) -> None:
    """Warm up ONLY the active logged-in agent to discover model & thought-level options."""
    spec = controller._active_agent_spec()
    if spec is None:
        controller._session_options_loading = False
        controller._push_session_options_state(agent_id="", clear_when_unauthenticated=True)
        return

    meta = controller._agent_auth_meta(spec)
    if not meta.get("available") or not meta.get("loggedIn"):
        controller._session_options_loading = False
        controller._push_session_options_state(agent_id=spec.id, clear_when_unauthenticated=True)
        return

    workspace = controller._sync_workspace_for_current_card()
    if (
        controller._client is not None
        and controller._client.is_running
        and controller._active_client_agent_id == spec.id
        and controller._session_id is not None
        and controller._active_project_dir == workspace.project_dir
        and spec.id in controller._session_options_by_agent
    ):
        controller._session_options_loading = False
        controller._push_session_options_state(agent_id=spec.id)
        return

    gen = controller._session_generation
    controller._session_options_loading = True
    controller._push_session_options_state(agent_id=spec.id)
    runtime = controller._ensure_runtime()

    async def _prepare() -> None:
        try:
            async with controller._get_session_lock():
                if controller._session_generation != gen or controller._active_agent_id != spec.id:
                    return
                await controller._ensure_live_session(
                    spec,
                    workspace,
                    auth_meta=meta,
                    generation=gen,
                )
        except Exception as exc:
            if controller._session_generation != gen or controller._active_agent_id != spec.id:
                return
            if is_auth_required_error(exc):
                controller._runtime_auth_status[spec.id] = "unauthenticated"
                controller._session_options_loading = False
                if controller._client is not None and controller._client.auth_methods:
                    controller._agent_auth_methods[spec.id] = parse_auth_methods(
                        controller._client.auth_methods, spec
                    )

                def _mark_unauth() -> None:
                    controller._push_bootstrap_state()
                    controller._push_session_options_state(
                        agent_id=spec.id,
                        clear_when_unauthenticated=True,
                    )

                controller._run_on_main(_mark_unauth)
                return
            controller._session_options_loading = False
            controller._push_session_options_state(agent_id=spec.id)
            return

        if controller._session_generation == gen and controller._active_agent_id == spec.id:
            controller._session_options_loading = False
            controller._push_session_options_state(agent_id=spec.id)

    runtime.submit(_prepare())


def handle_reset_session_async(controller: Any) -> None:
    """Tear down the active ACP client and reset session-scoped state."""
    controller._session_generation += 1
    controller._stream_coalescer.clear()
    controller._permissions.cancel_all()
    controller._session_id = None
    controller._active_project_dir = None
    controller._session_agents_md_injected = False
    controller._last_injected_card_key = None
    if controller._runtime is None or controller._client is None:
        controller._active_client_agent_id = None
        return

    old_client = controller._client
    controller._client = None
    controller._active_client_agent_id = None

    async def _reset() -> None:
        await old_client.close()

    controller._runtime.submit(_reset())


def handle_start_new_chat(controller: Any) -> None:
    """Start a fresh ACP chat session while reusing an already-running subprocess."""
    controller._session_generation += 1
    controller._stream_coalescer.clear()
    controller._pending_prompt_text = None
    controller._permissions.cancel_all()
    controller._note_proposals.clear()
    controller._new_card_proposals.clear()
    controller._context_tracker.reset(
        model_id=controller._active_model_id,
        context_window_tokens=controller._config.session_rollover.context_window_for_model(
            controller._active_model_id
        ),
    )
    old_session_id = controller._session_id
    controller._session_id = None
    controller._session_agents_md_injected = False
    controller._last_injected_card_key = None
    if (
        controller._runtime is not None
        and controller._client is not None
        and controller._client.is_running
        and old_session_id
    ):
        controller._runtime.submit(controller._client.cancel_session(old_session_id))


def handle_set_session_option(controller: Any, kind: str, value: str) -> None:
    """Persist and apply a model or thought_level change on the active ACP session."""
    spec = controller._active_agent_spec()
    if spec is None or not value:
        return

    if kind == "model":
        controller._preferences.set_preference(spec.id, model=value)
    else:
        controller._preferences.set_preference(spec.id, thought_level=value)

    gen = controller._session_generation
    workspace = controller._sync_workspace_for_current_card()
    auth_meta = controller._agent_auth_meta(spec)
    controller._session_options_updating = True
    controller._push_session_options_state(agent_id=spec.id)
    runtime = controller._ensure_runtime()

    async def _apply() -> None:
        err_msg: str | None = None
        try:
            async with controller._get_session_lock():
                if controller._session_generation != gen or controller._active_agent_id != spec.id:
                    return
                session_id = await controller._ensure_live_session(
                    spec,
                    workspace,
                    auth_meta=auth_meta,
                    generation=gen,
                )
                if session_id is None or controller._client is None:
                    return
                current_opts = controller._session_options_by_agent.get(spec.id) or AgentSessionOptions()
                current_val = (
                    current_opts.current_model_id
                    if kind == "model"
                    else current_opts.current_thought_level
                )
                if current_val != value:
                    updated, err_msg = await apply_session_option(
                        controller._client,
                        session_id,
                        current_opts,
                        kind=kind,
                        value=value,
                    )
                    if err_msg is None and kind == "model":
                        saved = controller._preferences.get_for_agent(spec.id)
                        saved_thought = saved.get("thoughtLevel", "")
                        if (
                            saved_thought
                            and updated.thought_level is not None
                            and updated.thought_level.has_value(saved_thought)
                            and updated.thought_level.current_value != saved_thought
                        ):
                            re_updated, _ = await apply_session_option(
                                controller._client,
                                session_id,
                                updated,
                                kind="thought_level",
                                value=saved_thought,
                            )
                            updated = re_updated
                    controller._session_options_by_agent[spec.id] = updated
                    if updated.current_model_id:
                        controller._apply_model_id(updated.current_model_id)
        except Exception as exc:
            err_msg = str(exc)

        if controller._session_generation != gen or controller._active_agent_id != spec.id:
            return
        controller._session_options_updating = False
        controller._push_session_options_state(agent_id=spec.id)
        if err_msg:
            strings = get_ui_strings(controller._resolved_language())
            opt_label = (
                strings.get("modelLabel", "Model")
                if kind == "model"
                else strings.get("thoughtLevelLabel", "Thinking")
            )
            controller._push_system_message(
                strings["optionUpdateFailedNotice"].format(option=opt_label, detail=err_msg)
            )

    runtime.submit(_apply())
