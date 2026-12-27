"""Tests for ACP initialize authMethods, -32000 interception, authenticate RPC, terminal login, and API key store."""

from __future__ import annotations

import asyncio
import os
import sys
import time
import types
from pathlib import Path
from typing import Any

from anki_agent_sidebar.acp.auth import (
    AUTH_REQUIRED_ERROR_CODE,
    AgentCredentialsStore,
    detect_agent_auth_status,
    is_auth_required_error,
    parse_auth_methods,
)
from anki_agent_sidebar.acp.client import AcpClient
from anki_agent_sidebar.acp.protocol import JsonRpcError
from anki_agent_sidebar.acp.registry import AgentSpec
from anki_agent_sidebar.addon import AddonController

MOCK_AUTH_AGENT_SCRIPT = r"""
import json, os, sys

authenticated = bool(os.environ.get("MOCK_API_KEY"))

for raw_line in sys.stdin:
    line = raw_line.strip()
    if not line:
        continue
    msg = json.loads(line)
    req_id = msg.get("id")
    method = msg.get("method")
    params = msg.get("params") or {}

    if method == "initialize":
        resp = {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": 1,
                "agentCapabilities": {},
                "authMethods": [
                    {
                        "id": "oauth-personal",
                        "name": "Sign in with Account",
                        "description": "Browser OAuth flow",
                        "type": "agent",
                    },
                    {
                        "id": "terminal-auth",
                        "name": "Terminal Login",
                        "type": "terminal",
                        "command": "mock-cli",
                        "args": ["login"],
                    },
                ],
            },
        }
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()
    elif method == "authenticate":
        if params.get("methodId") == "oauth-personal":
            authenticated = True
            resp = {"jsonrpc": "2.0", "id": req_id, "result": {}}
        else:
            resp = {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32602, "message": "Unknown auth method"},
            }
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()
    elif method == "session/new":
        if not authenticated:
            resp = {
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32000, "message": "Authentication required"},
            }
        else:
            resp = {"jsonrpc": "2.0", "id": req_id, "result": {"sessionId": "auth_sess_1"}}
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()
    elif method == "session/prompt":
        update = {
            "jsonrpc": "2.0",
            "method": "session/update",
            "params": {
                "sessionId": params.get("sessionId"),
                "update": {
                    "sessionUpdate": "agent_message_chunk",
                    "content": {"type": "text", "text": "AUTH_OK_REPLY"},
                },
            },
        }
        sys.stdout.write(json.dumps(update) + "\n")
        sys.stdout.write(
            json.dumps({"jsonrpc": "2.0", "id": req_id, "result": {"stopReason": "end_turn"}}) + "\n"
        )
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

    def has_event(self, event_type: str) -> bool:
        return any(name == event_type for name, _ in self.events)

    def last_event(self, event_type: str) -> dict[str, Any]:
        for name, payload in reversed(self.events):
            if name == event_type:
                return payload
        raise AssertionError(f"No event {event_type!r}")


def _wait_for(predicate: Any, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.05)
    raise AssertionError("Timed out waiting for condition")


def test_acp_client_authenticate_flow_over_stdio(tmp_path: Path) -> None:
    agent_script = tmp_path / "mock_auth_agent.py"
    agent_script.write_text(MOCK_AUTH_AGENT_SCRIPT, encoding="utf-8")

    async def _run() -> None:
        client = AcpClient([sys.executable, "-u", str(agent_script)])
        await client.start()
        try:
            await client.initialize()
            assert [m["id"] for m in client.auth_methods] == ["oauth-personal", "terminal-auth"]

            caught: Exception | None = None
            try:
                await client.new_session_info(cwd=str(tmp_path))
            except JsonRpcError as exc:
                caught = exc
            assert caught is not None
            assert isinstance(caught, JsonRpcError)
            assert caught.code == AUTH_REQUIRED_ERROR_CODE
            assert is_auth_required_error(caught) is True

            await client.authenticate("oauth-personal")
            session_info = await client.new_session_info(cwd=str(tmp_path))
            assert session_info["sessionId"] == "auth_sess_1"
        finally:
            await client.close()

    asyncio.run(_run())


def test_controller_intercepts_32000_authenticates_and_resumes_prompt(tmp_path: Path) -> None:
    agent_script = tmp_path / "mock_auth_agent.py"
    agent_script.write_text(MOCK_AUTH_AGENT_SCRIPT, encoding="utf-8")

    mgr = _FakeAddonManager(
        {
            "default_agent_id": "mock-auth",
            "custom_agents": [
                {
                    "id": "mock-auth",
                    "name": "Mock Auth Agent",
                    "command": sys.executable,
                    "args": ["-u", str(agent_script)],
                }
            ],
        }
    )
    mw = types.SimpleNamespace(addonManager=mgr)
    controller = AddonController(mw, "anki_agent_sidebar", user_files_dir=tmp_path / "user_files")
    dock = _RecordingDock()
    controller._dock = dock  # type: ignore[assignment]

    try:
        controller._handle_frontend_command({"action": "ready"})
        controller._handle_frontend_command({"action": "send_prompt", "text": "Hello"})

        _wait_for(lambda: dock.has_event("auth_required"))
        auth_evt = dock.last_event("auth_required")
        assert auth_evt["agentId"] == "mock-auth"
        assert auth_evt["required"] is True
        assert auth_evt["hasPendingPrompt"] is True
        method_ids = [m["id"] for m in auth_evt["methods"]]
        assert "oauth-personal" in method_ids
        assert "terminal-auth" in method_ids

        # User clicks in-protocol Sign in -> authenticates and auto-resumes pending prompt
        controller._handle_frontend_command(
            {
                "action": "authenticate_agent",
                "agentId": "mock-auth",
                "methodId": "oauth-personal",
            }
        )
        _wait_for(lambda: dock.has_event("auth_succeeded"))
        _wait_for(
            lambda: any(
                name == "acp_update" and payload.get("text") == "AUTH_OK_REPLY"
                for name, payload in dock.events
            )
        )
    finally:
        controller._on_profile_will_close()


def test_terminal_auth_and_credentials_store(tmp_path: Path, monkeypatch: Any) -> None:
    store = AgentCredentialsStore(tmp_path / "agent_credentials.json")
    store.set_env_var("claude-code", "ANTHROPIC_API_KEY", "sk-test-123")
    assert store.get_env_for_agent("claude-code") == {"ANTHROPIC_API_KEY": "sk-test-123"}
    if os.name != "nt":
        assert (store.path.stat().st_mode & 0o777) == 0o600
    store.clear_agent("claude-code")
    assert store.get_env_for_agent("claude-code") == {}

    spec = AgentSpec(id="codex", name="OpenAI Codex (ACP)", description="", command="npx")
    parsed = parse_auth_methods(
        [
            {
                "id": "codex-term",
                "name": "Codex Terminal Login",
                "_meta": {"terminal-auth": {"command": "codex", "args": ["login"]}},
            }
        ],
        spec,
    )
    assert len(parsed) == 1
    assert parsed[0].auth_type == "terminal"
    assert parsed[0].command == "codex"
    assert parsed[0].args == ["login"]

    launched: list[list[str]] = []
    monkeypatch.setattr(
        "anki_agent_sidebar.addon.launch_terminal_login",
        lambda argv, **kwargs: (launched.append(argv) or (True, " ".join(argv))),
    )
    mw = types.SimpleNamespace(addonManager=_FakeAddonManager({"default_agent_id": "codex"}))
    controller = AddonController(mw, "anki_agent_sidebar", user_files_dir=tmp_path / "user_files")
    dock = _RecordingDock()
    controller._dock = dock  # type: ignore[assignment]
    controller._agent_auth_methods["codex"] = parsed
    controller._handle_frontend_command(
        {"action": "authenticate_agent", "agentId": "codex", "methodId": "codex-term"}
    )
    assert len(launched) == 1
    assert launched[0][-1] == "login"
    assert dock.has_event("system_message")


def test_detect_local_cli_login_for_gemini_claude_codex_and_env(tmp_path: Path) -> None:
    fake_home = tmp_path / "home"
    fake_home.mkdir()

    gemini_spec = AgentSpec(id="gemini-cli", name="Gemini CLI", description="", command="npx")
    claude_spec = AgentSpec(id="claude-code", name="Claude Code", description="", command="npx")
    codex_spec = AgentSpec(id="codex", name="Codex", description="", command="npx")

    # Initially nothing detected
    assert detect_agent_auth_status(gemini_spec, home_dir=fake_home, environ={}).logged_in is False
    assert detect_agent_auth_status(claude_spec, home_dir=fake_home, environ={}).logged_in is False
    assert detect_agent_auth_status(codex_spec, home_dir=fake_home, environ={}).logged_in is False

    # Gemini CLI local login via google_accounts.json
    (fake_home / ".gemini").mkdir()
    (fake_home / ".gemini" / "google_accounts.json").write_text(
        '{"active": "learner@example.com"}', encoding="utf-8"
    )
    g_status = detect_agent_auth_status(gemini_spec, home_dir=fake_home, environ={})
    assert g_status.logged_in is True
    assert g_status.source == "local_cli"
    assert g_status.account == "learner@example.com"

    # Claude Code macOS Keychain account metadata in ~/.claude.json
    (fake_home / ".claude.json").write_text(
        '{"oauthAccount": {"emailAddress": "dev@example.com"}}', encoding="utf-8"
    )
    c_status = detect_agent_auth_status(claude_spec, home_dir=fake_home, environ={})
    assert c_status.logged_in is True
    assert c_status.source == "local_cli"
    assert c_status.account == "dev@example.com"

    # Codex auth.json
    (fake_home / ".codex").mkdir()
    (fake_home / ".codex" / "auth.json").write_text('{"tokens": {"access_token": "x"}}', encoding="utf-8")
    x_status = detect_agent_auth_status(codex_spec, home_dir=fake_home, environ={})
    assert x_status.logged_in is True
    assert x_status.source == "local_cli"

    # Env var & saved key & runtime override
    env_status = detect_agent_auth_status(
        gemini_spec, home_dir=tmp_path / "empty", environ={"GEMINI_API_KEY": "k"}
    )
    assert env_status.logged_in is True
    assert env_status.source == "env_var"

    key_status = detect_agent_auth_status(
        gemini_spec,
        saved_env={"GEMINI_API_KEY": "saved"},
        home_dir=tmp_path / "empty",
        environ={},
    )
    assert key_status.logged_in is True
    assert key_status.source == "saved_key"

    unauth_override = detect_agent_auth_status(
        gemini_spec,
        runtime_status="unauthenticated",
        home_dir=fake_home,
        environ={"GEMINI_API_KEY": "k"},
    )
    assert unauth_override.logged_in is False


def test_magpie_detection_offline_then_connected_on_refresh(tmp_path: Path, monkeypatch: Any) -> None:
    fake_home = tmp_path / "home"
    (fake_home / ".claude").mkdir(parents=True)
    (fake_home / ".codex").mkdir(parents=True)
    (fake_home / ".gemini").mkdir(parents=True)

    port = 3425
    (fake_home / ".claude" / "settings.json").write_text(
        f'{{"env": {{"ANTHROPIC_BASE_URL": "http://127.0.0.1:{port}", "ANTHROPIC_AUTH_TOKEN": "magpie-token"}}}}',
        encoding="utf-8",
    )
    (fake_home / ".codex" / "config.toml").write_text(
        f'model_provider = "magpie"\n[model_providers.magpie]\nbase_url = "http://127.0.0.1:{port}/v1"\n',
        encoding="utf-8",
    )
    (fake_home / ".gemini" / ".env").write_text(
        f"GOOGLE_GEMINI_BASE_URL=http://127.0.0.1:{port}/magpie\n",
        encoding="utf-8",
    )

    claude_spec = AgentSpec(id="claude-code", name="Claude Code", description="", command="/bin/sh")
    codex_spec = AgentSpec(id="codex", name="Codex", description="", command="/bin/sh")
    gemini_spec = AgentSpec(id="gemini-cli", name="Gemini CLI", description="", command="/bin/sh")

    magpie_running = {"value": False}

    def _fake_probe(host: str, target_port: int) -> bool:
        return host == "127.0.0.1" and target_port == port and magpie_running["value"]

    # Offline before Magpie starts
    for spec in (claude_spec, codex_spec, gemini_spec):
        st = detect_agent_auth_status(spec, home_dir=fake_home, environ={}, gateway_probe=_fake_probe)
        assert st.logged_in is False
        assert st.source == "magpie_offline"
        assert st.account == f"127.0.0.1:{port}"

    # Verify controller transitions from magpie_offline -> magpie_connected on refresh_auth
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))
    monkeypatch.setattr("anki_agent_sidebar.acp.auth.is_local_gateway_reachable", _fake_probe)
    monkeypatch.setattr("anki_agent_sidebar.acp.runtime.is_local_gateway_reachable", _fake_probe)
    mw = types.SimpleNamespace(
        addonManager=_FakeAddonManager(
            {
                "default_agent_id": "claude-code",
                "custom_agents": [
                    {"id": "claude-code", "name": "Claude Code", "command": "/bin/sh", "args": []}
                ],
            }
        )
    )
    controller = AddonController(mw, "anki_agent_sidebar", user_files_dir=tmp_path / "user_files")
    dock = _RecordingDock()
    controller._dock = dock  # type: ignore[assignment]

    controller._handle_frontend_command({"action": "open_auth"})
    assert dock.last_event("auth_state")["authSource"] == "magpie_offline"
    assert dock.last_event("auth_state")["loggedIn"] is False

    # User starts Magpie after opening Anki and clicks Refresh
    magpie_running["value"] = True
    for spec in (claude_spec, codex_spec, gemini_spec):
        st = detect_agent_auth_status(spec, home_dir=fake_home, environ={}, gateway_probe=_fake_probe)
        assert st.logged_in is True
        assert st.source == "magpie_connected"
        assert st.account == f"127.0.0.1:{port}"

    controller._handle_frontend_command({"action": "refresh_auth"})
    auth_state = dock.last_event("auth_state")
    assert auth_state["loggedIn"] is True
    assert auth_state["authSource"] == "magpie_connected"
    assert auth_state["authAccount"] == f"127.0.0.1:{port}"
    controller._on_profile_will_close()


def test_antigravity_auth_methods_and_env_detection(tmp_path: Path) -> None:
    agy_spec = AgentSpec(id="antigravity", name="Antigravity (agy)", description="", command="agy", args=["acp"])

    # Before initialize runs, default methods offer automatic loopback OAuth first (no code paste).
    pre_init_methods = parse_auth_methods([], agy_spec)
    assert pre_init_methods[0].id == "oauth-personal"
    assert pre_init_methods[0].auth_type == "agent"
    assert pre_init_methods[-1].id == "local_terminal_login"
    assert pre_init_methods[-1].args == ["acp", "--login"]

    methods = parse_auth_methods(
        [
            {"id": "oauth-personal", "name": "Log in with Google"},
            {"id": "gemini-api-key", "name": "Gemini API key"},
        ],
        agy_spec,
    )
    by_id = {m.id: m for m in methods}
    assert by_id["oauth-personal"].auth_type == "agent"
    assert by_id["gemini-api-key"].auth_type == "agent"
    assert by_id["local_terminal_login"].auth_type == "terminal"
    assert by_id["local_terminal_login"].command == "agy"
    assert by_id["local_terminal_login"].args == ["acp", "--login"]

    # Empty home -> not logged in
    empty_home = tmp_path / "empty_home"
    empty_home.mkdir()
    assert detect_agent_auth_status(agy_spec, home_dir=empty_home, environ={}).logged_in is False

    # Existing local agy state -> detected as local_cli so sidebar reuses OS keyring login
    agy_home = tmp_path / "agy_home"
    (agy_home / ".gemini" / "antigravity-cli").mkdir(parents=True)
    (agy_home / ".gemini" / "antigravity-cli" / "installation_id").write_text(
        "12345678-1234-1234-1234-1234567890ab", encoding="utf-8"
    )
    local_status = detect_agent_auth_status(agy_spec, home_dir=agy_home, environ={})
    assert local_status.logged_in is True
    assert local_status.source == "local_cli"

    # Runtime -32000 immediately overrides local_cli back to unauthenticated
    unauth_status = detect_agent_auth_status(
        agy_spec,
        home_dir=agy_home,
        environ={},
        runtime_status="unauthenticated",
    )
    assert unauth_status.logged_in is False

    env_status = detect_agent_auth_status(
        agy_spec,
        home_dir=empty_home,
        environ={"GEMINI_API_KEY": "k"},
    )
    assert env_status.logged_in is True
    assert env_status.source == "env_var"
    assert env_status.account == "GEMINI_API_KEY"


def test_other_builtin_agents_local_login_detection_and_auth_commands(tmp_path: Path) -> None:
    empty_home = tmp_path / "empty"
    empty_home.mkdir()

    # Claude Code uses `claude auth login` (not `claude login`)
    claude_methods = parse_auth_methods(
        [], AgentSpec(id="claude-code", name="Claude Code", description="", command="npx")
    )
    assert claude_methods[0].command == "claude"
    assert claude_methods[0].args == ["auth", "login"]

    # Gemini CLI offers automatic oauth-personal before terminal fallback
    gemini_methods = parse_auth_methods(
        [], AgentSpec(id="gemini-cli", name="Gemini CLI", description="", command="npx")
    )
    assert gemini_methods[0].id == "oauth-personal"
    assert gemini_methods[0].auth_type == "agent"

    # Pi uses interactive `pi` CLI rather than hanging on `pi-acp` stdio server
    pi_methods = parse_auth_methods(
        [], AgentSpec(id="pi", name="Pi (ACP)", description="", command="npx")
    )
    assert pi_methods[0].command == "pi"
    assert pi_methods[0].args == []

    # Local login detection for cursor-agent, kiro, droid, pi
    home = tmp_path / "home"
    (home / ".cursor").mkdir(parents=True)
    (home / ".cursor" / "cli-config.json").write_text('{"version": 1}', encoding="utf-8")
    (home / ".local" / "share" / "kiro-cli").mkdir(parents=True)
    (home / ".local" / "share" / "kiro-cli" / "data.sqlite3").write_text("sqlite", encoding="utf-8")
    (home / ".factory").mkdir(parents=True)
    (home / ".factory" / "settings.json").write_text('{"model": "auto"}', encoding="utf-8")
    (home / ".pi" / "agent").mkdir(parents=True)
    (home / ".pi" / "agent" / "auth.json").write_text('{"openai": {"key": "x"}}', encoding="utf-8")

    for aid in ("cursor-agent", "kiro", "droid", "pi"):
        spec = AgentSpec(id=aid, name=aid, description="", command=aid)
        assert detect_agent_auth_status(spec, home_dir=empty_home, environ={}).logged_in is False
        st = detect_agent_auth_status(spec, home_dir=home, environ={})
        assert st.logged_in is True, aid
        assert st.source == "local_cli", aid

    # Kiro also supports KIRO_API_KEY env var
    kiro_env = detect_agent_auth_status(
        AgentSpec(id="kiro", name="Kiro", description="", command="kiro-cli-chat"),
        home_dir=empty_home,
        environ={"KIRO_API_KEY": "ksk_test"},
    )
    assert kiro_env.logged_in is True
    assert kiro_env.source == "env_var"




