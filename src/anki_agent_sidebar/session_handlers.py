"""Session lifecycle and option update handlers for AddonController."""

from __future__ import annotations

from typing import Any

from .acp.auth import is_auth_required_error, parse_auth_methods
from .acp.protocol import extract_prompt_result_audio, extract_prompt_result_text
from .acp.session_options import AgentSessionOptions, apply_session_option
from .anki_bridge.context import build_card_switch_hint
from .anki_bridge.mutations import extract_anki_patch_blocks
from .audio_handlers import apply_inline_audio_clips, build_prompt_blocks
from .i18n import get_ui_strings
from .mcp.audio_tools import extract_anki_audio_blocks
from .mcp_handlers import apply_inline_note_patches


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
    deck_fields_context = controller._build_deck_fields_context()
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
                    deck_fields_context=deck_fields_context,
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
    controller._last_prompt_card_id = None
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
    controller._last_prompt_card_id = None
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
    deck_fields_context = controller._build_deck_fields_context()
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
                    deck_fields_context=deck_fields_context,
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


def handle_send_prompt(
    controller: Any,
    user_text: str,
    *,
    audio: dict[str, Any] | None = None,
) -> None:
    """Execute one ACP prompt turn (with optional ACP audio content block)."""
    cleaned_user = user_text.strip()
    if not cleaned_user and audio is None:
        return
    spec = controller._active_agent_spec()
    if spec is None:
        controller._push_error(f"Unknown ACP agent: {controller._active_agent_id}")
        return

    runtime = controller._ensure_runtime()
    workspace = controller._sync_workspace_for_current_card()
    deck_fields_context = controller._build_deck_fields_context()
    auth_meta = controller._agent_auth_meta(spec)
    cwd = str(workspace.project_dir)
    gen = controller._session_generation

    rollover_cfg = controller._config.session_rollover
    current_snapshot = controller._current_snapshot
    current_card_id = current_snapshot.card_id if current_snapshot is not None else None
    candidate_injection = controller._build_card_injection_for_current_card()
    will_start_new_session = (
        controller._session_id is None
        or controller._client is None
        or not controller._client.is_running
        or controller._active_client_agent_id != spec.id
        or (controller._active_project_dir is not None and controller._active_project_dir != workspace.project_dir)
    )
    needs_inject = candidate_injection is not None and (
        will_start_new_session or controller._last_injected_card_key != candidate_injection.dedupe_key
    )
    effective_prev_card_id = None if will_start_new_session else controller._last_prompt_card_id

    def _resolve_card_context_text(use_full_injection: bool, prev_card_id: int | None) -> str:
        if use_full_injection and candidate_injection is not None:
            return candidate_injection.prompt_text
        return build_card_switch_hint(current_snapshot, prev_card_id)

    card_context_text = _resolve_card_context_text(needs_inject, effective_prev_card_id)
    base_prompt = controller._compose_prompt(
        cleaned_user,
        workspace=workspace,
        include_agents_md=False,
        injected_card_context=card_context_text,
    )
    should_rollover = (
        controller._session_id is not None
        and rollover_cfg.enabled
        and controller._context_tracker.should_rollover(base_prompt)
    )
    if should_rollover:
        controller._context_tracker.reset(
            model_id=controller._active_model_id,
            context_window_tokens=rollover_cfg.context_window_for_model(controller._active_model_id),
        )
        if candidate_injection is not None:
            needs_inject = True
        card_context_text = _resolve_card_context_text(needs_inject, None)

    pending_injection = candidate_injection if needs_inject else None
    turn_started_payload: dict[str, Any] = {"userText": cleaned_user}
    if pending_injection is not None:
        turn_started_payload["injectedContext"] = pending_injection.to_ui_dict()
    if audio is not None:
        turn_started_payload["userAudio"] = {
            "mimeType": audio["mimeType"],
            "data": audio["data"],
            "durationMs": audio.get("durationMs", 0),
        }
    controller._push_ui_event("turn_started", turn_started_payload)

    async def _run_turn() -> None:
        prev_injected_key = controller._last_injected_card_key
        prev_prompt_card_id = controller._last_prompt_card_id
        did_update_card_state = False
        try:
            async with controller._get_session_lock():
                session_id = await controller._ensure_live_session(
                    spec,
                    workspace,
                    auth_meta=auth_meta,
                    generation=gen,
                    force_new_session=should_rollover,
                    deck_fields_context=deck_fields_context,
                )
                if session_id is None or controller._client is None:
                    controller._push_ui_event(
                        "turn_done",
                        {"stopReason": "cancelled", "hasReply": False, "suppressed": True},
                    )
                    return
                if should_rollover:
                    controller._push_ui_event(
                        "session_rolled_over",
                        {"projectDir": cwd, "modelId": controller._active_model_id},
                    )
                client = controller._client
                if audio is not None and not client.supports_audio_input:
                    strings = get_ui_strings(controller._resolved_language())
                    controller._push_error(
                        strings.get(
                            "voiceUnsupportedError",
                            "The active ACP agent/model does not support audio input (promptCapabilities.audio).",
                        )
                    )
                    return
                include_agents_md = not controller._session_agents_md_injected
                controller._session_agents_md_injected = True
                prev_injected_key = controller._last_injected_card_key
                prev_prompt_card_id = controller._last_prompt_card_id
                if pending_injection is not None:
                    controller._last_injected_card_key = pending_injection.dedupe_key
                if current_card_id is not None:
                    controller._last_prompt_card_id = current_card_id
                did_update_card_state = True

            effective_user = user_text
            if not effective_user.strip() and audio is not None:
                effective_user = "[Voice audio attached]"
            prompt_text = controller._compose_prompt(
                effective_user,
                workspace=workspace,
                include_agents_md=include_agents_md,
                injected_card_context=card_context_text,
                deck_fields_context=deck_fields_context,
            )
            prompt_blocks = build_prompt_blocks(prompt_text, audio)
            if not prompt_blocks:
                strings = get_ui_strings(controller._resolved_language())
                controller._push_error(strings.get("emptyPromptError", "Prompt content is empty."))
                return

            controller._turn_assistant_chunks.clear()
            controller._turn_assistant_audio_count = 0
            result = await client.prompt(session_id, prompt_blocks)
            if controller._session_generation != gen:
                return
            usage = result.get("usage") if isinstance(result, dict) else None
            if isinstance(usage, dict) and isinstance(usage.get("totalTokens"), int):
                size = usage.get("contextWindow")
                controller._context_tracker.record_reported_usage(
                    int(usage["totalTokens"]),
                    context_window_tokens=int(size) if isinstance(size, int) else None,
                )
            streamed_text = "".join(controller._turn_assistant_chunks)
            fallback_text = "" if streamed_text.strip() else extract_prompt_result_text(result)
            fallback_audio = (
                [] if controller._turn_assistant_audio_count > 0 else extract_prompt_result_audio(result)
            )
            final_reply = streamed_text or fallback_text
            controller._context_tracker.record_turn(prompt_text, final_reply)
            controller._pending_prompt_text = None

            cleaned_reply, inline_patches = extract_anki_patch_blocks(final_reply)
            cleaned_reply, inline_audios = extract_anki_audio_blocks(cleaned_reply)
            inline_proposal_count = 0
            if inline_patches:
                for patch_res, patch_err in apply_inline_note_patches(controller, inline_patches):
                    if patch_err:
                        err_msg = str(patch_res.get("error", "")).strip()
                        if err_msg:
                            controller._push_error(err_msg)
                    else:
                        inline_proposal_count += 1
            inline_audio_count = 0
            if inline_audios:
                for audio_res, audio_err in apply_inline_audio_clips(controller, inline_audios):
                    if not audio_err:
                        inline_audio_count += 1

            if controller._runtime_auth_status.get(spec.id) != "authenticated":
                controller._runtime_auth_status[spec.id] = "authenticated"
                controller._run_on_main(controller._push_bootstrap_state)
            stop_reason = (
                str(result.get("stopReason", "end_turn"))
                if isinstance(result, dict)
                else "end_turn"
            )
            has_cleaned = bool(inline_patches or inline_audios)
            has_audio = bool(
                controller._turn_assistant_audio_count > 0 or fallback_audio or inline_audio_count > 0
            )
            turn_done_payload: dict[str, Any] = {
                "stopReason": stop_reason,
                "hasReply": bool((cleaned_reply if has_cleaned else final_reply).strip()) or has_audio,
                "fallbackText": cleaned_reply if (has_cleaned and fallback_text) else fallback_text,
                "hasProposals": inline_proposal_count > 0 or inline_audio_count > 0,
            }
            if has_cleaned:
                turn_done_payload["cleanedText"] = cleaned_reply
            if fallback_audio:
                turn_done_payload["fallbackAudio"] = fallback_audio
            controller._stream_coalescer.flush()
            controller._push_ui_event("turn_done", turn_done_payload)
        except Exception as exc:
            if controller._session_generation != gen:
                return
            if did_update_card_state:
                if pending_injection is not None:
                    controller._last_injected_card_key = prev_injected_key
                if current_card_id is not None:
                    controller._last_prompt_card_id = prev_prompt_card_id
            controller._stream_coalescer.flush()
            if is_auth_required_error(exc):
                controller._runtime_auth_status[spec.id] = "unauthenticated"
                controller._pending_prompt_text = user_text
                if controller._client is not None and controller._client.auth_methods:
                    controller._agent_auth_methods[spec.id] = parse_auth_methods(
                        controller._client.auth_methods, spec
                    )
                controller._run_on_main(controller._push_bootstrap_state)
                controller._push_ui_event("turn_done", {"suppressed": True})
                controller._push_auth_state(spec, required=True, reason=str(exc))
            else:
                controller._push_error(str(exc))

    runtime.submit(_run_turn())
