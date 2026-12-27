"""Tests for GUI PATH resolution, lazy spawning, editable modes, settings, and i18n."""

from __future__ import annotations

import os
import re
import stat
import types
from pathlib import Path
from typing import Any

from anki_agent_sidebar.acp import registry
from anki_agent_sidebar.addon import AddonController
from anki_agent_sidebar.i18n import (
    BUILTIN_MODE_L10N,
    LANGUAGE_OPTIONS,
    MCP_TOOL_DESCRIPTIONS,
    SUPPORTED_LANGUAGES,
    UI_TRANSLATIONS,
    is_rtl_language,
    resolve_language,
)
from anki_agent_sidebar.mcp.tools import ANKI_MCP_TOOL_NAMES
from anki_agent_sidebar.modes.schema import BUILTIN_MODE_IDS, QuickAction, load_modes


class _FakeAddonManager:
    def __init__(self, initial: dict[str, Any] | None = None) -> None:
        self.config: dict[str, Any] = dict(initial or {})
        self.write_count = 0

    def addonFromModule(self, module_name: str) -> str:
        return module_name

    def getConfig(self, module_name: str) -> dict[str, Any]:
        return dict(self.config)

    def writeConfig(self, module_name: str, data: dict[str, Any]) -> None:
        self.config = dict(data)
        self.write_count += 1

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
        raise AssertionError(f"No event of type {event_type!r} recorded")


def test_discover_nvm_and_effective_path_without_shell(tmp_path: Path, monkeypatch: Any) -> None:
    fake_home = tmp_path / "home"
    nvm_bin = fake_home / ".nvm" / "versions" / "node" / "v22.23.1" / "bin"
    nvm_bin.mkdir(parents=True)
    npx_bin = nvm_bin / "npx"
    npx_bin.write_text("#!/bin/sh\necho ok\n", encoding="utf-8")
    npx_bin.chmod(npx_bin.stat().st_mode | stat.S_IEXEC)

    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))
    monkeypatch.setenv("PATH", "/usr/bin:/bin")
    registry.clear_effective_path_cache()

    effective = registry.get_effective_path(refresh=True, probe_shell=False)
    assert str(nvm_bin) in effective.split(os.pathsep)

    claude_spec = next(a for a in registry.BUILTIN_AGENTS if a.id == "claude-code")
    argv, available = registry.resolve_launch_command(claude_spec, path=effective)
    assert available is True
    assert argv[0] == str(npx_bin)

    env = registry.build_subprocess_env({"CUSTOM_KEY": "1"})
    assert str(nvm_bin) in env["PATH"].split(os.pathsep)
    assert env["CUSTOM_KEY"] == "1"
    registry.clear_effective_path_cache()


def test_unselected_agents_never_spawn_processes(tmp_path: Path, monkeypatch: Any) -> None:
    empty_home = tmp_path / "empty_home"
    empty_home.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: empty_home))
    for var in (
        "ANTHROPIC_API_KEY",
        "OPENAI_API_KEY",
        "CODEX_API_KEY",
        "GEMINI_API_KEY",
        "GOOGLE_API_KEY",
        "DEEPSEEK_API_KEY",
        "ANTHROPIC_BASE_URL",
        "OPENAI_BASE_URL",
        "CODEX_BASE_URL",
        "GOOGLE_GEMINI_BASE_URL",
        "GEMINI_API_BASE_URL",
    ):
        monkeypatch.delenv(var, raising=False)

    spawn_calls: list[Any] = []

    class _FailIfSpawnedClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            spawn_calls.append((args, kwargs))

    monkeypatch.setattr("anki_agent_sidebar.addon.AcpClient", _FailIfSpawnedClient)

    mw = types.SimpleNamespace(addonManager=_FakeAddonManager())
    controller = AddonController(mw, "anki_agent_sidebar", user_files_dir=tmp_path / "user_files")
    dock = _RecordingDock()
    controller._dock = dock  # type: ignore[assignment]

    controller._handle_frontend_command({"action": "ready"})
    for spec in controller._agents[:5]:
        controller._handle_frontend_command({"action": "select_agent", "agentId": spec.id})

    assert spawn_calls == []
    assert controller._runtime is None
    assert controller._client is None


def test_builtin_and_custom_modes_editable_and_resettable(tmp_path: Path) -> None:
    user_files = tmp_path / "user_files"
    mw = types.SimpleNamespace(addonManager=_FakeAddonManager())
    controller = AddonController(mw, "anki_agent_sidebar", user_files_dir=user_files)
    dock = _RecordingDock()
    controller._dock = dock  # type: ignore[assignment]

    # 1. Edit built-in 'tutor' mode
    controller._handle_frontend_command(
        {
            "action": "save_mode",
            "id": "tutor",
            "name": "My Custom Tutor",
            "description": "Custom desc",
            "outputFormat": "markdown",
            "quickActions": "Action 1\nAction 2",
        }
    )

    reloaded = {m.id: m for m in load_modes(custom_modes_dir=user_files / "modes")}
    assert reloaded["tutor"].name == "My Custom Tutor"
    assert reloaded["tutor"].quick_actions == [
        QuickAction(label="Action 1", prompt="Action 1"),
        QuickAction(label="Action 2", prompt="Action 2"),
    ]

    # Structured quick actions with distinct label and {{field}} prompt persist intact
    controller._handle_frontend_command(
        {
            "action": "save_mode",
            "id": "tutor",
            "name": "My Custom Tutor",
            "outputFormat": "markdown",
            "quickActions": [
                {"label": "Explain Word", "prompt": "Explain {{Front}} in context"},
            ],
        }
    )
    reloaded2 = {m.id: m for m in load_modes(custom_modes_dir=user_files / "modes")}
    assert reloaded2["tutor"].quick_actions == [
        QuickAction(label="Explain Word", prompt="Explain {{Front}} in context")
    ]

    bootstrap = dock.last_event("bootstrap")
    tutor_ui = next(m for m in bootstrap["modes"] if m["id"] == "tutor")
    assert tutor_ui["isBuiltin"] is True
    assert tutor_ui["isCustomized"] is True
    assert tutor_ui["name"] == "My Custom Tutor"
    assert "systemInstruction" not in tutor_ui
    assert "promptTemplate" not in tutor_ui
    assert "cardData" not in tutor_ui

    # 2. Reset built-in 'tutor' back to default
    controller._handle_frontend_command({"action": "reset_builtin_mode", "modeId": "tutor"})
    bootstrap_after_reset = dock.last_event("bootstrap")
    tutor_reset = next(m for m in bootstrap_after_reset["modes"] if m["id"] == "tutor")
    assert tutor_reset["isBuiltin"] is True
    assert tutor_reset["isCustomized"] is False

    # 3. Create two brand-new custom modes WITHOUT passing id -> auto-incrementing unique IDs
    controller._handle_frontend_command(
        {
            "action": "save_mode",
            "name": "First Auto Mode",
            "outputFormat": "quiz_card",
            "quickActions": ["Run drill 1"],
        }
    )
    first_id = controller._active_mode_id
    assert first_id.startswith("mode_0001_")

    controller._handle_frontend_command(
        {
            "action": "save_mode",
            "name": "Second Auto Mode",
            "outputFormat": "markdown",
            "quickActions": ["Run drill 2"],
        }
    )
    second_id = controller._active_mode_id
    assert second_id.startswith("mode_0002_")
    assert second_id != first_id
    assert any(m["id"] == first_id and not m["isBuiltin"] for m in dock.last_event("bootstrap")["modes"])
    assert any(m["id"] == second_id and not m["isBuiltin"] for m in dock.last_event("bootstrap")["modes"])

    controller._handle_frontend_command({"action": "delete_mode", "modeId": first_id})
    assert all(m["id"] != first_id for m in dock.last_event("bootstrap")["modes"])


def test_project_binding_and_prompts_saved_from_ui(tmp_path: Path) -> None:
    user_files = tmp_path / "user_files"
    project_dir = tmp_path / "my_deck_project"
    project_dir.mkdir()

    mgr = _FakeAddonManager()
    mw = types.SimpleNamespace(addonManager=mgr)
    controller = AddonController(mw, "anki_agent_sidebar", user_files_dir=user_files)
    dock = _RecordingDock()
    controller._dock = dock  # type: ignore[assignment]

    controller._handle_frontend_command(
        {
            "action": "save_project_settings",
            "deckName": "Japanese::N2",
            "projectDir": str(project_dir),
        }
    )
    assert mgr.config["workspace_binding"]["deck_bindings"]["Japanese::N2"] == str(project_dir)

    controller._handle_frontend_command(
        {
            "action": "save_prompts",
            "deckName": "Japanese::N2",
            "globalAgentsPath": "",
            "globalAgentsMd": "# Global Rules",
            "projectAgentsMd": "# Project Rules",
        }
    )
    assert (user_files / "AGENTS.md").read_text(encoding="utf-8") == "# Global Rules"
    assert (project_dir / "AGENTS.md").read_text(encoding="utf-8") == "# Project Rules"

    settings_state = dock.last_event("settings_state")
    assert settings_state["globalAgentsMd"] == "# Global Rules"
    assert settings_state["projectAgentsMd"] == "# Project Rules"


def test_i18n_all_languages_complete_and_switchable(tmp_path: Path) -> None:
    expected_langs = {
        "zh",
        "zh-tw",
        "en",
        "ja",
        "ko",
        "es",
        "fr",
        "de",
        "pt-br",
        "ru",
        "it",
        "pl",
        "tr",
        "vi",
        "nl",
        "id",
        "uk",
        "th",
        "cs",
        "ar",
    }
    assert set(SUPPORTED_LANGUAGES) == expected_langs
    assert {opt["code"] for opt in LANGUAGE_OPTIONS} == ({"auto"} | expected_langs)

    # Anki locale codes (matching anki.lang.langs) and regional variants
    assert resolve_language("auto", "zh_CN") == "zh"
    assert resolve_language("auto", "zh_TW") == "zh-tw"
    assert resolve_language("auto", "zh_HK") == "zh-tw"
    assert resolve_language("auto", "zh-Hant") == "zh-tw"
    assert resolve_language("auto", "en_US") == "en"
    assert resolve_language("auto", "en_GB") == "en"
    assert resolve_language("auto", "ja") == "ja"
    assert resolve_language("auto", "ja_JP") == "ja"
    assert resolve_language("auto", "ko_KR") == "ko"
    assert resolve_language("auto", "es_ES") == "es"
    assert resolve_language("auto", "fr_FR") == "fr"
    assert resolve_language("auto", "de_DE") == "de"
    assert resolve_language("auto", "pt_BR") == "pt-br"
    assert resolve_language("auto", "pt_PT") == "pt-br"
    assert resolve_language("auto", "ru_RU") == "ru"
    assert resolve_language("auto", "it_IT") == "it"
    assert resolve_language("auto", "pl_PL") == "pl"
    assert resolve_language("auto", "tr_TR") == "tr"
    assert resolve_language("auto", "vi_VN") == "vi"
    assert resolve_language("auto", "nl_NL") == "nl"
    assert resolve_language("auto", "id_ID") == "id"
    assert resolve_language("auto", "uk_UA") == "uk"
    assert resolve_language("auto", "th_TH") == "th"
    assert resolve_language("auto", "cs_CZ") == "cs"
    assert resolve_language("auto", "ar_SA") == "ar"
    assert resolve_language("auto", "eo_UY") == "en"
    assert resolve_language("ja", "en_US") == "ja"
    assert resolve_language("zh_TW", "en_US") == "zh-tw"

    assert is_rtl_language("ar") is True
    assert is_rtl_language("en") is False
    assert is_rtl_language("zh-tw") is False

    placeholder_re = re.compile(r"(?<!\{)\{([a-zA-Z_][a-zA-Z0-9_]*)\}(?!\})")
    en_keys = set(UI_TRANSLATIONS["en"].keys())
    en_placeholders = {
        k: set(placeholder_re.findall(v)) for k, v in UI_TRANSLATIONS["en"].items()
    }
    for lang in SUPPORTED_LANGUAGES:
        assert set(UI_TRANSLATIONS[lang].keys()) == en_keys, f"UI keys mismatch in {lang}"
        for k, v in UI_TRANSLATIONS[lang].items():
            assert isinstance(v, str) and v.strip(), f"Empty UI string {lang}.{k}"
            assert set(placeholder_re.findall(v)) == en_placeholders[k], (
                f"Placeholder mismatch in {lang}.{k}: {v!r}"
            )
        assert set(BUILTIN_MODE_L10N[lang].keys()) == set(BUILTIN_MODE_IDS)
        for mode_id in BUILTIN_MODE_IDS:
            entry = BUILTIN_MODE_L10N[lang][mode_id]
            en_entry = BUILTIN_MODE_L10N["en"][mode_id]
            assert entry["name"].strip()
            assert entry["description"].strip()
            assert len(entry["quick_actions"]) == len(en_entry["quick_actions"])
            assert all(str(item).strip() for item in entry["quick_actions"])
        assert set(MCP_TOOL_DESCRIPTIONS[lang].keys()) == set(ANKI_MCP_TOOL_NAMES)
        assert all(v.strip() for v in MCP_TOOL_DESCRIPTIONS[lang].values())

    mgr = _FakeAddonManager()
    mw = types.SimpleNamespace(addonManager=mgr)
    controller = AddonController(mw, "anki_agent_sidebar", user_files_dir=tmp_path / "user_files")
    dock = _RecordingDock()
    controller._dock = dock  # type: ignore[assignment]

    for lang in SUPPORTED_LANGUAGES:
        controller._handle_frontend_command({"action": "set_language", "language": lang})
        assert mgr.config["language"] == lang
        bootstrap = dock.last_event("bootstrap")
        assert bootstrap["resolvedLanguage"] == lang
        assert bootstrap["isRtl"] is is_rtl_language(lang)
        assert bootstrap["i18n"]["settingsBtn"] == UI_TRANSLATIONS[lang]["settingsBtn"]


def test_unavailable_agent_cannot_be_selected_and_install_triggers_action(
    tmp_path: Path,
    monkeypatch: Any,
) -> None:
    mgr = _FakeAddonManager(
        {
            "default_agent_id": "missing-cli",
            "custom_agents": [
                {
                    "id": "available-cli",
                    "name": "Available CLI",
                    "command": "/bin/sh",
                    "args": ["-c", "exit 0"],
                },
                {
                    "id": "missing-cli",
                    "name": "Missing CLI",
                    "command": "__definitely_nonexistent_cli_xyz__",
                    "args": [],
                    "install_url": "https://example.com/install-missing-cli",
                },
            ],
        }
    )
    mw = types.SimpleNamespace(addonManager=mgr)
    controller = AddonController(mw, "anki_agent_sidebar", user_files_dir=tmp_path / "user_files")
    dock = _RecordingDock()
    controller._dock = dock  # type: ignore[assignment]

    controller._handle_frontend_command({"action": "ready"})
    bootstrap = dock.last_event("bootstrap")
    # Unavailable default automatically falls back to an available agent
    assert bootstrap["activeAgentId"] != "missing-cli"
    missing_ui = next(a for a in bootstrap["agents"] if a["id"] == "missing-cli")
    assert missing_ui["available"] is False
    assert missing_ui["canInstall"] is True

    prev_active = controller._active_agent_id
    # Attempting to select unavailable agent is ignored
    controller._handle_frontend_command({"action": "select_agent", "agentId": "missing-cli"})
    assert controller._active_agent_id == prev_active

    # Clicking install opens the official install URL for docs-only agents
    opened_urls: list[str] = []
    monkeypatch.setattr(controller, "_open_external_url", lambda url: opened_urls.append(url))
    controller._handle_frontend_command({"action": "install_agent", "agentId": "missing-cli"})
    assert opened_urls == ["https://example.com/install-missing-cli"]
    assert "Missing CLI" in dock.last_event("system_message")["message"]


def test_quick_action_template_send_and_agents_md_uses_acp_system_prompt(
    tmp_path: Path,
) -> None:
    import json
    import sys
    import time

    from anki_agent_sidebar.anki_bridge.context import CardContextSnapshot

    agent_script = tmp_path / "sysprompt_mock.py"
    agent_script.write_text(
        """
import json, sys
session_sp = None
turn = 0
for line in sys.stdin:
    s = line.strip()
    if not s:
        continue
    msg = json.loads(s)
    m = msg.get("method")
    rid = msg.get("id")
    p = msg.get("params") or {}
    if m == "initialize":
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {
                "protocolVersion": 1,
                "agentCapabilities": {"sessionCapabilities": {"systemPrompt": {}}},
                "agentInfo": {"name": "sp-mock", "version": "1.0"},
            },
        }) + "\\n")
        sys.stdout.flush()
    elif m == "session/new":
        session_sp = p.get("systemPrompt")
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {"sessionId": "s_sp_1"},
        }) + "\\n")
        sys.stdout.flush()
    elif m == "session/prompt":
        turn += 1
        text = "\\n".join(b.get("text", "") for b in (p.get("prompt") or []) if isinstance(b, dict))
        reply = json.dumps({
            "turn": turn,
            "sessionSystemPrompt": session_sp,
            "promptText": text,
        }, ensure_ascii=False)
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "method": "session/update",
            "params": {
                "sessionId": "s_sp_1",
                "update": {
                    "sessionUpdate": "agent_message_chunk",
                    "content": {"type": "text", "text": reply},
                },
            },
        }) + "\\n")
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {"stopReason": "end_turn"},
        }) + "\\n")
        sys.stdout.flush()
""",
        encoding="utf-8",
    )

    user_files = tmp_path / "user_files"
    user_files.mkdir()
    (user_files / "AGENTS.md").write_text("# My Global Rule", encoding="utf-8")

    mgr = _FakeAddonManager(
        {
            "default_agent_id": "sp-mock",
            "custom_agents": [
                {
                    "id": "sp-mock",
                    "name": "SP Mock",
                    "command": sys.executable,
                    "args": ["-u", str(agent_script)],
                }
            ],
        }
    )
    mw = types.SimpleNamespace(addonManager=mgr)
    controller = AddonController(mw, "anki_agent_sidebar", user_files_dir=user_files)
    dock = _RecordingDock()
    controller._dock = dock  # type: ignore[assignment]
    controller._current_snapshot = CardContextSnapshot(
        card_id=42,
        note_id=84,
        deck_name="Default",
        note_type="Basic",
        phase="answer",
        question_html="FrontVal",
        answer_html="BackVal",
        fields={"Front": "FrontVal", "Back": "BackVal"},
    )
    controller._handle_frontend_command(
        {
            "action": "save_mode",
            "name": "Tpl Mode",
            "quickActions": [{"label": "Explain", "prompt": "F={{Front}} / B={{Back}}"}],
        }
    )

    # Send via quick-action template -> expands {{Front}}/{{Back}}; AGENTS.md via ACP session/new systemPrompt!
    controller._handle_frontend_command(
        {"action": "send_prompt", "text": "F={{Front}} / B={{Back}}", "isTemplate": True}
    )
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline:
        if any(evt == "turn_done" for evt, _ in dock.events):
            break
        time.sleep(0.05)

    try:
        chunks = [
            p["text"]
            for evt, p in dock.events
            if evt == "acp_update" and p.get("updateType") == "agent_message_chunk"
        ]
        assert chunks, f"Expected ACP reply, got events: {dock.events}"
        rec = json.loads("".join(chunks))
        assert rec["turn"] == 1
        assert rec["sessionSystemPrompt"]["mode"] == "append"
        assert "# My Global Rule" in rec["sessionSystemPrompt"]["content"][0]["text"]
        assert "[Global AGENTS.md]" not in rec["promptText"]
        assert "[Card Content]" not in rec["promptText"]
        assert "cardId: 42" in rec["promptText"]
        assert rec["promptText"].endswith("[Learner Message]\nF=FrontVal / B=BackVal")
    finally:
        controller._on_profile_will_close()


def test_auto_rollover_setting_toggle_and_manual_new_chat(tmp_path: Path) -> None:
    import json
    import sys
    import time

    agent_script = tmp_path / "rollover_newchat_mock.py"
    agent_script.write_text(
        """
import json, sys
session_seq = 0
turns_by_session = {}
sp_by_session = {}
for line in sys.stdin:
    s = line.strip()
    if not s:
        continue
    msg = json.loads(s)
    m = msg.get("method")
    rid = msg.get("id")
    p = msg.get("params") or {}
    if m == "initialize":
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {
                "protocolVersion": 1,
                "agentCapabilities": {"sessionCapabilities": {"systemPrompt": {}}},
                "agentInfo": {"name": "rc-mock", "version": "1.0"},
            },
        }) + "\\n")
        sys.stdout.flush()
    elif m == "session/new":
        session_seq += 1
        sid = f"s_rc_{session_seq}"
        turns_by_session[sid] = 0
        sp_by_session[sid] = bool(p.get("systemPrompt"))
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {"sessionId": sid},
        }) + "\\n")
        sys.stdout.flush()
    elif m == "session/prompt":
        sid = p.get("sessionId", "")
        turns_by_session[sid] = turns_by_session.get(sid, 0) + 1
        reply = json.dumps({
            "sessionId": sid,
            "turn": turns_by_session[sid],
            "hasSystemPrompt": sp_by_session.get(sid, False),
        })
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "method": "session/update",
            "params": {
                "sessionId": sid,
                "update": {
                    "sessionUpdate": "agent_message_chunk",
                    "content": {"type": "text", "text": reply},
                },
            },
        }) + "\\n")
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {
                "stopReason": "end_turn",
                "usage": {"totalTokens": 950, "contextWindow": 1000},
            },
        }) + "\\n")
        sys.stdout.flush()
""",
        encoding="utf-8",
    )

    user_files = tmp_path / "user_files"
    user_files.mkdir()
    (user_files / "AGENTS.md").write_text("# Rollover Rule", encoding="utf-8")

    mgr = _FakeAddonManager(
        {
            "default_agent_id": "rc-mock",
            "session_rollover": {
                "enabled": True,
                "default_context_window_tokens": 1000,
                "rollover_threshold_ratio": 0.8,
            },
            "custom_agents": [
                {
                    "id": "rc-mock",
                    "name": "RC Mock",
                    "command": sys.executable,
                    "args": ["-u", str(agent_script)],
                }
            ],
        }
    )
    mw = types.SimpleNamespace(addonManager=mgr)
    controller = AddonController(mw, "anki_agent_sidebar", user_files_dir=user_files)
    dock = _RecordingDock()
    controller._dock = dock  # type: ignore[assignment]

    def _send_and_wait(text: str) -> dict[str, Any]:
        start_idx = len(dock.events)
        controller._handle_frontend_command({"action": "send_prompt", "text": text})
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            if any(evt == "turn_done" for evt, _ in dock.events[start_idx:]):
                break
            time.sleep(0.05)
        chunks = [
            p["text"]
            for evt, p in dock.events[start_idx:]
            if evt == "acp_update" and p.get("updateType") == "agent_message_chunk"
        ]
        assert chunks, f"No reply chunks recorded in {dock.events[start_idx:]}"
        return json.loads("".join(chunks))

    try:
        # 1. Settings toggle disables auto-rollover and persists to config + settings_state + bootstrap
        controller._handle_frontend_command({"action": "set_session_rollover", "enabled": False})
        assert mgr.config["session_rollover"]["enabled"] is False
        assert controller._config.session_rollover.enabled is False
        assert dock.last_event("settings_state")["rolloverEnabled"] is False
        assert dock.last_event("bootstrap")["rolloverEnabled"] is False

        # 2. Turn 1 reports 950/1000 usage; Turn 2 must NOT auto-rollover while disabled
        r1 = _send_and_wait("First turn")
        assert r1 == {"sessionId": "s_rc_1", "turn": 1, "hasSystemPrompt": True}
        r2 = _send_and_wait("Second turn while rollover off")
        assert r2 == {"sessionId": "s_rc_1", "turn": 2, "hasSystemPrompt": True}
        assert not any(evt == "session_rolled_over" for evt, _ in dock.events)

        # 3. Manual New Chat (reset_session) creates a fresh session while reusing the running client
        client_before = controller._client
        assert client_before is not None and client_before.is_running
        controller._handle_frontend_command({"action": "reset_session"})
        assert controller._session_id is None
        assert controller._context_tracker.effective_used_tokens == 0
        assert controller._client is client_before

        r3 = _send_and_wait("Fresh manual chat")
        assert r3 == {"sessionId": "s_rc_2", "turn": 1, "hasSystemPrompt": True}
        assert controller._client is client_before

        # 4. Re-enabling auto-rollover triggers rollover on the next turn (since r3 reported 950/1000)
        controller._handle_frontend_command({"action": "set_session_rollover", "enabled": True})
        assert mgr.config["session_rollover"]["enabled"] is True
        assert dock.last_event("settings_state")["rolloverEnabled"] is True

        r4 = _send_and_wait("Turn after re-enabling rollover")
        assert r4 == {"sessionId": "s_rc_3", "turn": 1, "hasSystemPrompt": True}
        assert any(evt == "session_rolled_over" for evt, _ in dock.events)
    finally:
        controller._on_profile_will_close()


def test_quick_action_uses_latest_saved_template_and_live_card_fields(
    tmp_path: Path,
) -> None:
    import json

    from anki_agent_sidebar.anki_bridge.context import CardContextSnapshot

    class _FakeNote(dict):
        def __init__(self, nid: int, fields: dict[str, str]) -> None:
            super().__init__(fields)
            self.id = nid
            self.tags: list[str] = []
            self.guid = f"guid-{nid}"
            self.mod = 1

        def note_type(self) -> dict[str, Any]:
            return {"id": 1, "name": "JPAnime", "tmpls": [{"name": "Card 1"}], "css": ""}

    class _FakeCard:
        def __init__(self, cid: int, note: _FakeNote, sentence: str) -> None:
            self.id = cid
            self.did = 1
            self.ord = 0
            self._note = note
            self._sentence = sentence
            self.col = None

        def note(self) -> _FakeNote:
            return self._note

        def question(self) -> str:
            return f"<div>{self._sentence}</div>"

        def answer(self) -> str:
            return f"<div>{self._sentence}</div>"

    user_files = tmp_path / "user_files"
    user_files.mkdir()
    note1 = _FakeNote(101, {"Sentence": "古い文", "Word": "古い"})
    card1 = _FakeCard(1001, note1, "古い文")
    reviewer = types.SimpleNamespace(card=card1, state="question")
    mw = types.SimpleNamespace(addonManager=_FakeAddonManager(), reviewer=reviewer)
    controller = AddonController(mw, "anki_agent_sidebar", user_files_dir=user_files)
    dock = _RecordingDock()
    controller._dock = dock  # type: ignore[assignment]
    controller._current_snapshot = CardContextSnapshot(
        card_id=1001,
        note_id=101,
        deck_name="Japanese",
        note_type="JPAnime",
        phase="question",
        question_html="<div>古い文</div>",
        answer_html="<div>古い文</div>",
        fields={"Sentence": "古い文", "Word": "古い"},
    )

    sent_prompts: list[str] = []
    controller._send_prompt_async = lambda text: sent_prompts.append(text)  # type: ignore[method-assign]

    # 1. Save custom mode with quick action v1
    controller._handle_frontend_command(
        {
            "action": "save_mode",
            "id": "jp_mode",
            "name": "JP Mode",
            "quickActions": [{"label": "Explain", "prompt": "V1 {{Word}} / {{Sentence}}"}],
        }
    )

    # 2. Save updated quick action v2, then advance to card 2 in reviewer
    controller._handle_frontend_command(
        {
            "action": "save_mode",
            "id": "jp_mode",
            "name": "JP Mode",
            "quickActions": [{"label": "Explain", "prompt": "V2 {{Word}} :: {{Sentence}}"}],
        }
    )
    note2 = _FakeNote(102, {"Sentence": "新しい文", "Word": "新しい"})
    reviewer.card = _FakeCard(1002, note2, "新しい文")

    # Even if the frontend sends a stale text payload alongside (modeId, quickActionIndex),
    # backend must resolve the latest saved quick action template against the live reviewer card.
    controller._handle_frontend_command(
        {
            "action": "send_prompt",
            "text": "V1 古い / 古い文",
            "isTemplate": True,
            "modeId": "jp_mode",
            "quickActionIndex": 0,
        }
    )
    assert sent_prompts[-1] == "V2 新しい :: 新しい文"

    # 3. External edit to user_files/modes/jp_mode.json while Anki is open is hot-reloaded on send
    mode_file = user_files / "modes" / "jp_mode.json"
    raw = json.loads(mode_file.read_text(encoding="utf-8"))
    raw["quick_actions"][0]["prompt"] = "V3 {{Word}} => {{Sentence}}"
    mode_file.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")

    controller._handle_frontend_command(
        {
            "action": "send_prompt",
            "text": "V2 新しい :: 新しい文",
            "isTemplate": True,
            "modeId": "jp_mode",
            "quickActionIndex": 0,
        }
    )
    assert sent_prompts[-1] == "V3 新しい => 新しい文"




