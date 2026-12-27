"""Tests for ACP session model / thought-level selection, per-agent persistence, and Magpie compatibility."""

from __future__ import annotations

import io
import json
import sys
import time
import types
from pathlib import Path
from typing import Any

from anki_agent_sidebar.acp.session_options import (
    AgentPreferencesStore,
    fetch_magpie_models,
    merge_session_options_update,
    parse_session_options,
)
from anki_agent_sidebar.addon import AddonController

MOCK_OPTIONS_AGENT_SCRIPT = r"""
import json, os, sys

mode = os.environ.get("MOCK_OPTIONS_MODE", "full")
current_model = "model-a"
current_thought = "medium"

def build_config_options():
    if mode == "no_options":
        return None
    if mode == "legacy_only":
        return None
    if mode == "model_only":
        return [
            {
                "id": "model",
                "name": "Model",
                "category": "model",
                "type": "select",
                "currentValue": current_model,
                "options": [
                    {"value": "model-a", "name": "Model A"},
                    {"value": "model-b", "name": "Model B"},
                ],
            }
        ]
    opts = [
        {
            "id": "model",
            "name": "Model",
            "category": "model",
            "type": "select",
            "currentValue": current_model,
            "options": [
                {
                    "group": "Standard",
                    "name": "Standard Models",
                    "options": [
                        {"value": "model-a", "name": "Model A", "description": "With reasoning"},
                        {"value": "model-b", "name": "Model B", "description": "No reasoning"},
                    ],
                }
            ],
        }
    ]
    if current_model == "model-a":
        opts.append(
            {
                "id": "reasoning_effort",
                "name": "Reasoning Effort",
                "category": "thought_level",
                "type": "select",
                "currentValue": current_thought,
                "options": [
                    {"value": "low", "name": "Low"},
                    {"value": "medium", "name": "Medium"},
                    {"value": "high", "name": "High"},
                ],
            }
        )
    return opts

for raw in sys.stdin:
    s = raw.strip()
    if not s:
        continue
    msg = json.loads(s)
    rid = msg.get("id")
    m = msg.get("method")
    p = msg.get("params") or {}

    if m == "initialize":
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {
                "protocolVersion": 1,
                "agentCapabilities": {},
                "agentInfo": {"name": "mock-opts", "version": "1.0"},
            },
        }) + "\n")
        sys.stdout.flush()
    elif m == "session/new":
        result = {"sessionId": "sess_opts_1"}
        if mode == "legacy_only":
            result["models"] = {
                "currentModelId": current_model,
                "availableModels": [
                    {"modelId": "model-a", "name": "Legacy A"},
                    {"modelId": "model-b", "name": "Legacy B"},
                ],
            }
        else:
            cfg = build_config_options()
            if cfg is not None:
                result["configOptions"] = cfg
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": rid, "result": result}) + "\n")
        sys.stdout.flush()
    elif m == "session/set_config_option":
        if mode == "no_options":
            sys.stdout.write(json.dumps({
                "jsonrpc": "2.0",
                "id": rid,
                "error": {"code": -32601, "message": "Method not found"},
            }) + "\n")
            sys.stdout.flush()
            continue
        cid = p.get("configId")
        val = p.get("value")
        if cid == "model":
            current_model = val
        elif cid in ("reasoning_effort", "thought_level"):
            current_thought = val
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {"configOptions": build_config_options()},
        }) + "\n")
        sys.stdout.flush()
    elif m == "session/set_model":
        if mode == "no_options":
            sys.stdout.write(json.dumps({
                "jsonrpc": "2.0",
                "id": rid,
                "error": {"code": -32601, "message": "set_model unsupported"},
            }) + "\n")
            sys.stdout.flush()
            continue
        current_model = p.get("modelId") or current_model
        sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": rid, "result": {}}) + "\n")
        sys.stdout.flush()
    elif m == "session/prompt":
        reply = json.dumps({"model": current_model, "thought": current_thought})
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "method": "session/update",
            "params": {
                "sessionId": p.get("sessionId"),
                "update": {
                    "sessionUpdate": "agent_message_chunk",
                    "content": {"type": "text", "text": reply},
                },
            },
        }) + "\n")
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {"stopReason": "end_turn"},
        }) + "\n")
        sys.stdout.flush()
"""


class _FakeAddonManager:
    def __init__(self, initial: dict[str, Any] | None = None) -> None:
        self.config: dict[str, Any] = dict(initial or {})

    def addonFromModule(self, module_name: str) -> str:
        return module_name

    def getConfig(self, module_name: str) -> dict[str, Any]:
        return dict(self.config)

    def writeConfig(self, module_name: str, data: dict[str, Any]) -> None:
        self.config = dict(data)

    def setWebExports(self, module_name: str, pattern: str) -> None:
        pass


class _RecordingDock:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []

    def push_event(self, event_type: str, payload: dict[str, Any]) -> None:
        self.events.append((event_type, payload))

    def close(self) -> None:
        pass

    def last_event(self, event_type: str) -> dict[str, Any]:
        for name, payload in reversed(self.events):
            if name == event_type:
                return payload
        raise AssertionError(f"No event {event_type!r}")


def _wait_for(predicate: Any, timeout: float = 8.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError("Timed out waiting for condition")


def test_parse_grouped_config_options_and_legacy_models() -> None:
    opts = parse_session_options(
        {
            "configOptions": [
                {
                    "id": "model",
                    "name": "Model",
                    "category": "model",
                    "type": "select",
                    "currentValue": "gemini-2.5-pro",
                    "options": [
                        {
                            "group": "google",
                            "name": "Google",
                            "options": [
                                {"value": "gemini-2.5-pro", "name": "Gemini 2.5 Pro"},
                                {"value": "gemini-2.5-flash", "name": "Gemini 2.5 Flash"},
                            ],
                        }
                    ],
                },
                {
                    "id": "reasoning_effort",
                    "name": "Reasoning",
                    "type": "select",
                    "currentValue": "high",
                    "options": [
                        {"value": "low", "name": "Low"},
                        {"value": "high", "name": "High"},
                    ],
                },
            ]
        }
    )
    assert opts.model is not None
    assert opts.model.current_value == "gemini-2.5-pro"
    assert [c.group for c in opts.model.choices] == ["Google", "Google"]
    assert opts.thought_level is not None
    assert opts.thought_level.config_id == "reasoning_effort"
    assert opts.thought_level.current_value == "high"

    legacy = parse_session_options(
        {
            "models": {
                "currentModelId": "claude-sonnet-4-6",
                "availableModels": [
                    {"modelId": "claude-sonnet-4-6", "name": "Claude Sonnet 4.6"},
                    {"modelId": "claude-opus-4-6", "name": "Claude Opus 4.6"},
                ],
            }
        }
    )
    assert legacy.model is not None
    assert legacy.model.source == "legacy_model"
    assert legacy.model.current_value == "claude-sonnet-4-6"
    assert legacy.thought_level is None

    updated = merge_session_options_update(legacy, {"modelId": "claude-opus-4-6"})
    assert updated.current_model_id == "claude-opus-4-6"


def test_logged_in_agent_loads_options_persists_per_agent_and_restores_on_restart(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))

    script = tmp_path / "mock_opts_agent.py"
    script.write_text(MOCK_OPTIONS_AGENT_SCRIPT, encoding="utf-8")
    user_files = tmp_path / "user_files"

    config = {
        "default_agent_id": "agent-full",
        "custom_agents": [
            {
                "id": "agent-full",
                "name": "Agent Full",
                "command": sys.executable,
                "args": ["-u", str(script)],
                "env": {"MOCK_OPTIONS_MODE": "full"},
            },
            {
                "id": "agent-legacy",
                "name": "Agent Legacy",
                "command": sys.executable,
                "args": ["-u", str(script)],
                "env": {"MOCK_OPTIONS_MODE": "legacy_only"},
            },
        ],
    }

    mw = types.SimpleNamespace(addonManager=_FakeAddonManager(config))
    controller = AddonController(mw, "anki_agent_sidebar", user_files_dir=user_files)
    # Mark both agents as logged in via saved credentials
    controller._credentials.set_env_var("agent-full", "TEST_KEY", "1")
    controller._credentials.set_env_var("agent-legacy", "TEST_KEY", "1")
    dock = _RecordingDock()
    controller._dock = dock  # type: ignore[assignment]

    try:
        controller._handle_frontend_command({"action": "ready"})
        _wait_for(
            lambda: any(
                evt == "session_options"
                and p.get("agentId") == "agent-full"
                and not p.get("loading")
                and p.get("model") is not None
                for evt, p in dock.events
            )
        )
        first_opts = dock.last_event("session_options")
        assert first_opts["model"]["currentValue"] == "model-a"
        assert first_opts["thoughtLevel"]["currentValue"] == "medium"

        # Change thought level to high -> persisted & applied
        controller._handle_frontend_command({"action": "set_session_thought_level", "value": "high"})
        _wait_for(
            lambda: dock.last_event("session_options").get("updating") is False
            and (dock.last_event("session_options").get("thoughtLevel") or {}).get("currentValue") == "high"
        )

        # Switch to model-b (which does not support thought_level) -> thoughtLevel hides cleanly
        controller._handle_frontend_command({"action": "set_session_model", "value": "model-b"})
        _wait_for(
            lambda: dock.last_event("session_options").get("updating") is False
            and (dock.last_event("session_options").get("model") or {}).get("currentValue") == "model-b"
            and dock.last_event("session_options").get("thoughtLevel") is None
        )

        # Switch back to model-a -> saved thoughtLevel="high" automatically re-applied!
        controller._handle_frontend_command({"action": "set_session_model", "value": "model-a"})
        _wait_for(
            lambda: dock.last_event("session_options").get("updating") is False
            and (dock.last_event("session_options").get("model") or {}).get("currentValue") == "model-a"
            and (dock.last_event("session_options").get("thoughtLevel") or {}).get("currentValue") == "high"
        )

        # Switch to agent-legacy (uses legacy models + session/set_model, no thoughtLevel)
        controller._handle_frontend_command({"action": "select_agent", "agentId": "agent-legacy"})
        _wait_for(
            lambda: any(
                evt == "session_options"
                and p.get("agentId") == "agent-legacy"
                and not p.get("loading")
                and (p.get("model") or {}).get("source") == "legacy_model"
                for evt, p in dock.events
            )
        )
        controller._handle_frontend_command({"action": "set_session_model", "value": "model-b"})
        _wait_for(
            lambda: dock.last_event("session_options").get("updating") is False
            and (dock.last_event("session_options").get("model") or {}).get("currentValue") == "model-b"
        )

        # Verify preferences saved separately per agent on disk, along with last selected agent
        prefs = AgentPreferencesStore(user_files / "agent_preferences.json")
        assert prefs.get_for_agent("agent-full") == {"model": "model-a", "thoughtLevel": "high"}
        assert prefs.get_for_agent("agent-legacy") == {"model": "model-b"}
        assert prefs.get_last_agent_id() == "agent-legacy"
    finally:
        controller._on_profile_will_close()

    # Restart controller -> remembers last selected agent (agent-legacy) & model-b automatically!
    mw2 = types.SimpleNamespace(addonManager=_FakeAddonManager(config))
    controller2 = AddonController(mw2, "anki_agent_sidebar", user_files_dir=user_files)
    dock2 = _RecordingDock()
    controller2._dock = dock2  # type: ignore[assignment]
    try:
        controller2._handle_frontend_command({"action": "ready"})
        assert dock2.last_event("bootstrap")["activeAgentId"] == "agent-legacy"
        _wait_for(
            lambda: any(
                evt == "session_options"
                and p.get("agentId") == "agent-legacy"
                and not p.get("loading")
                and (p.get("model") or {}).get("currentValue") == "model-b"
                for evt, p in dock2.events
            )
        )

        # Switching back to agent-full restores its saved model-a + thoughtLevel="high"
        controller2._handle_frontend_command({"action": "select_agent", "agentId": "agent-full"})
        _wait_for(
            lambda: any(
                evt == "session_options"
                and p.get("agentId") == "agent-full"
                and not p.get("loading")
                and (p.get("thoughtLevel") or {}).get("currentValue") == "high"
                for evt, p in dock2.events
            )
        )
        # Send prompt and confirm agent actually received thought="high"
        controller2._handle_frontend_command({"action": "send_prompt", "text": "check"})
        _wait_for(lambda: any(evt == "turn_done" for evt, _ in dock2.events))
        chunks = [
            p["text"]
            for evt, p in dock2.events
            if evt == "acp_update" and p.get("updateType") == "agent_message_chunk"
        ]
        reply = json.loads("".join(chunks))
        assert reply == {"model": "model-a", "thought": "high"}
    finally:
        controller2._on_profile_will_close()


def test_magpie_compatibility_fallback_and_graceful_degradation(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    port = 3425

    class _FakeHttpResp(io.BytesIO):
        def __enter__(self) -> _FakeHttpResp:
            return self

        def __exit__(self, *args: Any) -> None:
            return None

    def _fake_urlopen(req: Any, timeout: float = 1.5) -> _FakeHttpResp:
        assert req.full_url == f"http://127.0.0.1:{port}/v1/models"
        payload = json.dumps({"data": [{"id": "magpie-claude-sonnet"}, {"id": "magpie-gpt-5"}]}).encode(
            "utf-8"
        )
        return _FakeHttpResp(payload)

    monkeypatch.setattr("anki_agent_sidebar.acp.session_options.urllib.request.urlopen", _fake_urlopen)
    monkeypatch.setattr(
        "anki_agent_sidebar.acp.auth.is_local_gateway_reachable",
        lambda host, p, **kw: host == "127.0.0.1" and p == port,
    )
    monkeypatch.setattr(
        "anki_agent_sidebar.acp.runtime.is_local_gateway_reachable",
        lambda host, p, **kw: host == "127.0.0.1" and p == port,
    )

    # Direct fetch helper parses Magpie /v1/models payload cleanly
    magpie_ctrl = fetch_magpie_models("127.0.0.1", port)
    assert magpie_ctrl is not None
    assert [c.value for c in magpie_ctrl.choices] == ["magpie-claude-sonnet", "magpie-gpt-5"]

    fake_home = tmp_path / "home"
    (fake_home / ".claude").mkdir(parents=True)
    (fake_home / ".claude" / "settings.json").write_text(
        json.dumps(
            {
                "env": {
                    "ANTHROPIC_BASE_URL": f"http://127.0.0.1:{port}",
                    "ANTHROPIC_AUTH_TOKEN": "magpie-token",
                }
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))

    script = tmp_path / "mock_magpie_agent.py"
    script.write_text(MOCK_OPTIONS_AGENT_SCRIPT, encoding="utf-8")

    mw = types.SimpleNamespace(
        addonManager=_FakeAddonManager(
            {
                "default_agent_id": "claude-code",
                "custom_agents": [
                    {
                        "id": "claude-code",
                        "name": "Claude Code (Magpie)",
                        "command": sys.executable,
                        "args": ["-u", str(script)],
                        "env": {"MOCK_OPTIONS_MODE": "no_options"},
                    }
                ],
            }
        )
    )
    controller = AddonController(mw, "anki_agent_sidebar", user_files_dir=tmp_path / "user_files")
    dock = _RecordingDock()
    controller._dock = dock  # type: ignore[assignment]

    try:
        controller._handle_frontend_command({"action": "ready"})
        _wait_for(
            lambda: any(
                evt == "session_options"
                and p.get("agentId") == "claude-code"
                and not p.get("loading")
                and p.get("model") is not None
                for evt, p in dock.events
            )
        )
        opts_evt = dock.last_event("session_options")
        assert opts_evt["model"]["source"] == "magpie"
        assert [o["value"] for o in opts_evt["model"]["options"]] == [
            "magpie-claude-sonnet",
            "magpie-gpt-5",
        ]
        # Magpie proxy has no thought_level -> cleanly omitted
        assert opts_evt["thoughtLevel"] is None

        # Selecting a Magpie model when underlying ACP agent rejects set_config_option/set_model
        # degrades gracefully with a system notice instead of crashing.
        controller._handle_frontend_command({"action": "set_session_model", "value": "magpie-gpt-5"})
        _wait_for(
            lambda: dock.last_event("session_options").get("updating") is False
            and any(evt == "system_message" for evt, _ in dock.events)
        )
    finally:
        controller._on_profile_will_close()


def test_preferences_store_persists_last_agent_and_mode_alongside_per_agent_options(
    tmp_path: Path,
) -> None:
    path = tmp_path / "agent_preferences.json"
    # Pre-populate legacy format containing only per-agent options
    path.write_text(
        json.dumps({"antigravity": {"model": "gemini-helium", "thoughtLevel": "medium"}}),
        encoding="utf-8",
    )
    store = AgentPreferencesStore(path)
    assert store.get_last_agent_id() == ""
    assert store.get_last_mode_id() == ""
    assert store.get_for_agent("antigravity") == {
        "model": "gemini-helium",
        "thoughtLevel": "medium",
    }

    store.set_last_agent_id("codex")
    store.set_last_mode_id("quiz_mcq")
    store.set_preference("codex", model="gpt-5", thought_level="high")

    reloaded = AgentPreferencesStore(path)
    assert reloaded.get_last_agent_id() == "codex"
    assert reloaded.get_last_mode_id() == "quiz_mcq"
    assert reloaded.get_for_agent("antigravity") == {
        "model": "gemini-helium",
        "thoughtLevel": "medium",
    }
    assert reloaded.get_for_agent("codex") == {"model": "gpt-5", "thoughtLevel": "high"}


def test_last_selected_agent_and_mode_cached_and_restored_with_fallbacks(
    tmp_path: Path,
) -> None:
    user_files = tmp_path / "user_files"
    config = {
        "default_agent_id": "agent-a",
        "default_mode_id": "tutor",
        "custom_agents": [
            {
                "id": "agent-a",
                "name": "Agent A",
                "command": "/bin/sh",
                "args": ["-c", "exit 0"],
            },
            {
                "id": "agent-b",
                "name": "Agent B",
                "command": "/bin/sh",
                "args": ["-c", "exit 0"],
            },
            {
                "id": "agent-missing",
                "name": "Agent Missing",
                "command": "__definitely_nonexistent_cli_xyz__",
                "args": [],
            },
        ],
    }

    # 1. Select agent-b and a custom mode -> persisted to agent_preferences.json
    mw = types.SimpleNamespace(addonManager=_FakeAddonManager(config))
    c1 = AddonController(mw, "anki_agent_sidebar", user_files_dir=user_files)
    dock1 = _RecordingDock()
    c1._dock = dock1  # type: ignore[assignment]
    c1._handle_frontend_command({"action": "ready"})
    c1._handle_frontend_command({"action": "select_agent", "agentId": "agent-b"})
    # Attempting to select an unavailable agent must not overwrite cached lastAgentId
    c1._handle_frontend_command({"action": "select_agent", "agentId": "agent-missing"})
    c1._handle_frontend_command({"action": "select_mode", "modeId": "quiz_mcq"})

    prefs = AgentPreferencesStore(user_files / "agent_preferences.json")
    assert prefs.get_last_agent_id() == "agent-b"
    assert prefs.get_last_mode_id() == "quiz_mcq"

    # Creating a custom mode selects & caches it
    c1._handle_frontend_command(
        {
            "action": "save_mode",
            "name": "Saved Custom Template",
            "outputFormat": "markdown",
            "quickActions": ["Summarize"],
        }
    )
    custom_mode_id = c1._active_mode_id
    assert prefs.get_last_mode_id() == custom_mode_id

    # 2. Restart controller -> restores agent-b and the custom mode
    c2 = AddonController(
        types.SimpleNamespace(addonManager=_FakeAddonManager(config)),
        "anki_agent_sidebar",
        user_files_dir=user_files,
    )
    dock2 = _RecordingDock()
    c2._dock = dock2  # type: ignore[assignment]
    c2._handle_frontend_command({"action": "ready"})
    boot2 = dock2.last_event("bootstrap")
    assert boot2["activeAgentId"] == "agent-b"
    assert boot2["activeModeId"] == custom_mode_id

    # 3. Deleting the active custom mode updates cached lastModeId to fallback
    c2._handle_frontend_command({"action": "delete_mode", "modeId": custom_mode_id})
    fallback_mode_id = c2._active_mode_id
    assert fallback_mode_id != custom_mode_id
    assert prefs.get_last_mode_id() == fallback_mode_id

    # 4. If cached agent is unavailable and cached mode is missing, fall back to config defaults
    prefs.set_last_agent_id("agent-missing")
    prefs.set_last_mode_id("deleted_mode_xyz")
    c3 = AddonController(
        types.SimpleNamespace(addonManager=_FakeAddonManager(config)),
        "anki_agent_sidebar",
        user_files_dir=user_files,
    )
    dock3 = _RecordingDock()
    c3._dock = dock3  # type: ignore[assignment]
    c3._handle_frontend_command({"action": "ready"})
    boot3 = dock3.last_event("bootstrap")
    assert boot3["activeAgentId"] == "agent-a"
    assert boot3["activeModeId"] == "tutor"
