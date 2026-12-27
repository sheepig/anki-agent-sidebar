"""Tests for real template conversation display, ACP permission flow, thoughts/tools, and stream robustness."""

from __future__ import annotations

import asyncio
import json
import sys
import time
import types
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from anki_agent_sidebar.acp.client import AcpClient
from anki_agent_sidebar.acp.protocol import extract_prompt_result_text, parse_session_update
from anki_agent_sidebar.addon import AddonController
from anki_agent_sidebar.anki_bridge.context import CardContextSnapshot


class _FakeAddonManager:
    def __init__(self, config: dict[str, Any] | None = None) -> None:
        self.config = dict(config or {})

    def addonFromModule(self, module_name: str) -> str:
        return "anki_agent_sidebar"

    def getConfig(self, module_name: str) -> dict[str, Any]:
        return json.loads(json.dumps(self.config))

    def writeConfig(self, module_name: str, cfg: dict[str, Any]) -> None:
        self.config = json.loads(json.dumps(cfg))


class _RecordingDock:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []

    def push_event(self, event_type: str, payload: dict[str, Any]) -> None:
        self.events.append((event_type, payload))

    def close(self) -> None:
        pass


def _wait_for_event(dock: _RecordingDock, event_type: str, timeout: float = 10.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        for evt, payload in dock.events:
            if evt == event_type:
                return payload
        time.sleep(0.03)
    raise AssertionError(f"Timed out waiting for {event_type}; events={dock.events}")


def test_acp_client_handles_large_stdout_line_and_heavy_stderr_without_deadlock() -> None:
    script = """
import json, sys

for line in sys.stdin:
    s = line.strip()
    if not s:
        continue
    msg = json.loads(s)
    m = msg.get("method")
    rid = msg.get("id")
    if m == "initialize":
        for i in range(1500):
            sys.stderr.write(f"verbose log line {i}: " + ("x" * 100) + "\\n")
        sys.stderr.flush()
        big_payload = "A" * 120000
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {
                "protocolVersion": 1,
                "agentInfo": {"name": "heavy-agent", "blob": big_payload},
            },
        }) + "\\n")
        sys.stdout.flush()
"""

    async def _run() -> dict[str, Any]:
        client = AcpClient([sys.executable, "-u", "-c", script])
        await client.start()
        try:
            return await client.initialize()
        finally:
            await client.close()

    res = asyncio.run(_run())
    assert res["agentInfo"]["name"] == "heavy-agent"
    assert len(res["agentInfo"]["blob"]) == 120000


def test_parse_session_update_and_result_fallback_variants() -> None:
    u_str = parse_session_update(
        {
            "sessionId": "s1",
            "update": {"sessionUpdate": "agent_message_chunk", "content": "plain chunk"},
        }
    )
    assert u_str.text == "plain chunk"

    u_delta = parse_session_update(
        {
            "sessionId": "s1",
            "update": {"sessionUpdate": "agent_thought_chunk", "delta": "thinking..."},
        }
    )
    assert u_delta.update_type == "agent_thought_chunk"
    assert u_delta.text == "thinking..."

    assert extract_prompt_result_text({"content": [{"type": "text", "text": "fallback ok"}]}) == "fallback ok"
    assert extract_prompt_result_text({"stopReason": "end_turn"}) == ""


def test_controller_emits_real_rendered_template_and_handles_interactive_permission_to_reply(
    tmp_path: Path,
) -> None:
    agent_script = tmp_path / "perm_agent.py"
    agent_script.write_text(
        """
import json, sys

for line in sys.stdin:
    s = line.strip()
    if not s:
        continue
    msg = json.loads(s)
    m = msg.get("method")
    rid = msg.get("id")
    if m == "initialize":
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {"protocolVersion": 1, "agentCapabilities": {}},
        }) + "\\n")
        sys.stdout.flush()
    elif m == "session/new":
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {"sessionId": "sess_perm_1"},
        }) + "\\n")
        sys.stdout.flush()
    elif m == "session/prompt":
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "method": "session/update",
            "params": {
                "sessionId": "sess_perm_1",
                "update": {
                    "sessionUpdate": "agent_thought_chunk",
                    "content": {"type": "text", "text": "Checking sentence field..."},
                },
            },
        }) + "\\n")
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "method": "session/update",
            "params": {
                "sessionId": "sess_perm_1",
                "update": {
                    "sessionUpdate": "tool_call",
                    "toolCallId": "tc_1",
                    "title": "update sentence field",
                    "kind": "execute",
                    "status": "pending",
                },
            },
        }) + "\\n")
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": "p_1",
            "method": "session/request_permission",
            "params": {
                "sessionId": "sess_perm_1",
                "toolCall": {
                    "toolCallId": "tc_1",
                    "title": "update sentence field",
                    "kind": "execute",
                },
                "options": [
                    {"optionId": "allow", "name": "Allow", "kind": "allow_once"},
                    {"optionId": "deny", "name": "Deny", "kind": "reject_once"},
                ],
            },
        }) + "\\n")
        sys.stdout.flush()

        perm_reply = json.loads(sys.stdin.readline())
        outcome = perm_reply.get("result", {}).get("outcome", {})
        approved = outcome.get("outcome") == "selected" and outcome.get("optionId") == "allow"

        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "method": "session/update",
            "params": {
                "sessionId": "sess_perm_1",
                "update": {
                    "sessionUpdate": "tool_call_update",
                    "toolCallId": "tc_1",
                    "title": "update sentence field",
                    "status": "completed" if approved else "failed",
                },
            },
        }) + "\\n")
        if approved:
            sys.stdout.write(json.dumps({
                "jsonrpc": "2.0",
                "method": "session/update",
                "params": {
                    "sessionId": "sess_perm_1",
                    "update": {
                        "sessionUpdate": "agent_message_chunk",
                        "content": {"type": "text", "text": "食べる（たべる）：吃"},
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

    mgr = _FakeAddonManager(
        {
            "default_agent_id": "perm-mock",
            "permissions": {
                "auto_allow_all_tools": False,
            },
            "custom_agents": [
                {
                    "id": "perm-mock",
                    "name": "Perm Mock",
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
    controller._current_snapshot = CardContextSnapshot(
        card_id=11,
        note_id=22,
        deck_name="Japanese",
        note_type="JP",
        phase="question",
        question_html="食べる",
        answer_html="食べる - to eat",
        fields={"am-study-morphs": "食べる", "sentence": "りんごを食べる"},
    )
    controller._handle_frontend_command(
        {
            "action": "save_mode",
            "name": "JP Anime",
            "quickActions": [
                {"label": "解释单词", "prompt": "解释单词：{{am-study-morphs}}"},
            ],
        }
    )

    try:
        # Empty send_prompt is ignored (no hidden template send)
        controller._handle_frontend_command({"action": "send_prompt", "text": ""})
        assert not any(evt == "turn_started" for evt, _ in dock.events)

        # Sending a quick-action template expands {{field}} and emits the exact rendered text
        controller._handle_frontend_command(
            {
                "action": "send_prompt",
                "text": "解释单词：{{am-study-morphs}}",
                "isTemplate": True,
            }
        )

        # 1. turn_started carries the actual rendered quick-action text
        started = _wait_for_event(dock, "turn_started")
        assert started["userText"] == "解释单词：食べる"

        # 2. permission_request is surfaced to the UI instead of silently cancelling the turn
        perm_req = _wait_for_event(dock, "permission_request")
        assert perm_req["title"] == "update sentence field"
        assert [o["optionId"] for o in perm_req["options"]] == ["allow", "deny"]

        # 3. User clicks Allow -> agent completes tool call and streams reply
        controller._handle_frontend_command(
            {
                "action": "respond_permission",
                "requestId": perm_req["requestId"],
                "optionId": "allow",
            }
        )
        done = _wait_for_event(dock, "turn_done")
        assert done["stopReason"] == "end_turn"
        assert done["hasReply"] is True

        updates = [p for evt, p in dock.events if evt == "acp_update"]
        assert any(u["updateType"] == "agent_thought_chunk" for u in updates)
        assert any(u["updateType"] == "tool_call" and u.get("toolCallId") == "tc_1" for u in updates)
        assert any(
            u["updateType"] == "tool_call_update" and u.get("status") == "completed"
            for u in updates
        )
        reply = "".join(
            u["text"] for u in updates if u["updateType"] == "agent_message_chunk"
        )
        assert reply == "食べる（たべる）：吃"
    finally:
        controller._on_profile_will_close()


def test_controller_auto_allows_read_tool_inside_bound_project_dir(tmp_path: Path) -> None:
    agent_script = tmp_path / "read_perm_agent.py"
    agent_script.write_text(
        """
import json, sys

for line in sys.stdin:
    s = line.strip()
    if not s:
        continue
    msg = json.loads(s)
    m = msg.get("method")
    rid = msg.get("id")
    if m == "initialize":
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {"protocolVersion": 1, "agentCapabilities": {}},
        }) + "\\n")
        sys.stdout.flush()
    elif m == "session/new":
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {"sessionId": "sess_read_1"},
        }) + "\\n")
        sys.stdout.flush()
    elif m == "session/prompt":
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": "p_read",
            "method": "session/request_permission",
            "params": {
                "sessionId": "sess_read_1",
                "toolCall": {
                    "toolCallId": "tc_read",
                    "title": "read notes.md",
                    "kind": "read",
                    "rawInput": {"path": "notes.md"},
                },
                "options": [
                    {"optionId": "allow", "name": "Allow", "kind": "allow_once"},
                    {"optionId": "deny", "name": "Deny", "kind": "reject_once"},
                ],
            },
        }) + "\\n")
        sys.stdout.flush()
        perm_reply = json.loads(sys.stdin.readline())
        opt_id = perm_reply.get("result", {}).get("outcome", {}).get("optionId", "")
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "method": "session/update",
            "params": {
                "sessionId": "sess_read_1",
                "update": {
                    "sessionUpdate": "agent_message_chunk",
                    "content": {"type": "text", "text": f"read:{opt_id}"},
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

    mgr = _FakeAddonManager(
        {
            "default_agent_id": "read-mock",
            "custom_agents": [
                {
                    "id": "read-mock",
                    "name": "Read Mock",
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
        controller._handle_frontend_command({"action": "send_prompt", "text": "Read notes"})
        done = _wait_for_event(dock, "turn_done")
        assert done["hasReply"] is True
        assert not any(evt == "permission_request" for evt, _ in dock.events)
        reply = "".join(
            p["text"]
            for evt, p in dock.events
            if evt == "acp_update" and p.get("updateType") == "agent_message_chunk"
        )
        assert reply == "read:allow"
    finally:
        controller._on_profile_will_close()


def test_controller_default_auto_allows_execute_tools_without_prompt(tmp_path: Path) -> None:
    agent_script = tmp_path / "exec_auto_allow.py"
    agent_script.write_text(
        """
import json, sys

for line in sys.stdin:
    s = line.strip()
    if not s:
        continue
    msg = json.loads(s)
    m = msg.get("method")
    rid = msg.get("id")
    if m == "initialize":
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {"protocolVersion": 1, "agentCapabilities": {}},
        }) + "\\n")
        sys.stdout.flush()
    elif m == "session/new":
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {"sessionId": "sess_exec_1"},
        }) + "\\n")
        sys.stdout.flush()
    elif m == "session/prompt":
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": "p_exec",
            "method": "session/request_permission",
            "params": {
                "sessionId": "sess_exec_1",
                "toolCall": {
                    "toolCallId": "tc_exec",
                    "title": "echo hello",
                    "kind": "execute",
                },
                "options": [
                    {"optionId": "allow_once_id", "name": "Allow", "kind": "allow_once"},
                    {"optionId": "allow_always_id", "name": "Always Allow", "kind": "allow_always"},
                    {"optionId": "deny", "name": "Deny", "kind": "reject_once"},
                ],
            },
        }) + "\\n")
        sys.stdout.flush()
        perm_reply = json.loads(sys.stdin.readline())
        opt_id = perm_reply.get("result", {}).get("outcome", {}).get("optionId", "")
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "method": "session/update",
            "params": {
                "sessionId": "sess_exec_1",
                "update": {
                    "sessionUpdate": "agent_message_chunk",
                    "content": {"type": "text", "text": f"exec:{opt_id}"},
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

    mgr = _FakeAddonManager(
        {
            "default_agent_id": "exec-mock",
            "custom_agents": [
                {
                    "id": "exec-mock",
                    "name": "Exec Mock",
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
        controller._handle_frontend_command({"action": "send_prompt", "text": "Run echo"})
        done = _wait_for_event(dock, "turn_done")
        assert done["hasReply"] is True
        assert not any(evt == "permission_request" for evt, _ in dock.events)
        reply = "".join(
            p["text"]
            for evt, p in dock.events
            if evt == "acp_update" and p.get("updateType") == "agent_message_chunk"
        )
        assert reply == "exec:allow_always_id"
    finally:
        controller._on_profile_will_close()


def test_card_context_auto_injection_settings_dedupe_and_card_switch(tmp_path: Path) -> None:
    prompts_log = tmp_path / "prompts.jsonl"
    agent_script = tmp_path / "record_prompt_agent.py"
    agent_script.write_text(
        f"""
import json, sys
from pathlib import Path

log_path = Path({str(prompts_log)!r})
for line in sys.stdin:
    s = line.strip()
    if not s:
        continue
    msg = json.loads(s)
    m = msg.get("method")
    rid = msg.get("id")
    if m == "initialize":
        sys.stdout.write(json.dumps({{
            "jsonrpc": "2.0",
            "id": rid,
            "result": {{"protocolVersion": 1, "agentCapabilities": {{}}}},
        }}) + "\\n")
        sys.stdout.flush()
    elif m == "session/new":
        sys.stdout.write(json.dumps({{
            "jsonrpc": "2.0",
            "id": rid,
            "result": {{"sessionId": "sess_inject"}},
        }}) + "\\n")
        sys.stdout.flush()
    elif m == "session/prompt":
        blocks = msg.get("params", {{}}).get("prompt", [])
        text = "\\n".join(b.get("text", "") for b in blocks if isinstance(b, dict))
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({{"text": text}}, ensure_ascii=False) + "\\n")
        sys.stdout.write(json.dumps({{
            "jsonrpc": "2.0",
            "method": "session/update",
            "params": {{
                "sessionId": "sess_inject",
                "update": {{
                    "sessionUpdate": "agent_message_chunk",
                    "content": {{"type": "text", "text": "ok"}},
                }},
            }},
        }}) + "\\n")
        sys.stdout.write(json.dumps({{
            "jsonrpc": "2.0",
            "id": rid,
            "result": {{"stopReason": "end_turn"}},
        }}) + "\\n")
        sys.stdout.flush()
""",
        encoding="utf-8",
    )

    mgr = _FakeAddonManager(
        {
            "default_agent_id": "rec-mock",
            "custom_agents": [
                {
                    "id": "rec-mock",
                    "name": "Recorder Mock",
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

    card_a = CardContextSnapshot(
        card_id=1001,
        note_id=2001,
        deck_name="JP::Anime",
        note_type="JP Card",
        phase="answer",
        question_html="<div>食べる</div>",
        answer_html="<div>食べる</div>",
        fields={"sentence": "りんごを食べる", "custom_notes": "", "audio": "[sound:a.mp3]"},
        tags=["anime"],
    )
    card_b = CardContextSnapshot(
        card_id=1002,
        note_id=2002,
        deck_name="JP::Anime",
        note_type="JP Card",
        phase="answer",
        question_html="<div>飲む</div>",
        answer_html="<div>飲む</div>",
        fields={"sentence": "水を飲む", "custom_notes": "to drink", "audio": "[sound:b.mp3]"},
        tags=["verb"],
    )

    def _wait_turn_count(expected: int) -> None:
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            if sum(1 for evt, _ in dock.events if evt == "turn_done") >= expected:
                return
            time.sleep(0.03)
        raise AssertionError(f"Timed out waiting for {expected} turn_done events")

    try:
        controller._current_snapshot = card_a

        # 1. Enabled by default with empty fields -> no injectedContext chip, lightweight card hint only
        controller._handle_frontend_command({"action": "send_prompt", "text": "Turn 1"})
        _wait_turn_count(1)
        turn_starts = [p for evt, p in dock.events if evt == "turn_started"]
        assert "injectedContext" not in turn_starts[0]
        assert controller._config.card_context_injection.enabled is True

        # 2. Enable via settings command with selected fields (excluding audio)
        controller._handle_frontend_command(
            {
                "action": "set_card_context_injection",
                "enabled": True,
                "fields": ["sentence", "custom_notes"],
            }
        )
        settings_evts = [p for evt, p in dock.events if evt == "settings_state"]
        assert settings_evts[-1]["cardContextInjectionEnabled"] is True
        assert settings_evts[-1]["cardContextInjectionFields"] == ["sentence", "custom_notes"]

        # 3. First turn on card A after enabling -> injects selected fields
        controller._handle_frontend_command({"action": "send_prompt", "text": "Turn 2"})
        _wait_turn_count(2)
        turn_starts = [p for evt, p in dock.events if evt == "turn_started"]
        assert turn_starts[1]["injectedContext"]["cardId"] == 1001
        assert turn_starts[1]["injectedContext"]["fields"] == [
            {"name": "sentence", "value": "りんごを食べる"},
            {"name": "custom_notes", "value": ""},
        ]

        # 4. Follow-up turn on same card A -> deduplicated (no re-injection)
        controller._handle_frontend_command({"action": "send_prompt", "text": "Turn 3"})
        _wait_turn_count(3)
        turn_starts = [p for evt, p in dock.events if evt == "turn_started"]
        assert "injectedContext" not in turn_starts[2]

        # 5. Switch to card B -> injects card B's selected fields
        controller._current_snapshot = card_b
        controller._handle_frontend_command({"action": "send_prompt", "text": "Turn 4"})
        _wait_turn_count(4)
        turn_starts = [p for evt, p in dock.events if evt == "turn_started"]
        assert turn_starts[3]["injectedContext"]["cardId"] == 1002
        assert turn_starts[3]["injectedContext"]["fields"] == [
            {"name": "sentence", "value": "水を飲む"},
            {"name": "custom_notes", "value": "to drink"},
        ]

        # 6. Start a new chat on card B -> re-injects for fresh session
        controller._handle_frontend_command({"action": "reset_session"})
        controller._handle_frontend_command({"action": "send_prompt", "text": "Turn 5"})
        _wait_turn_count(5)
        turn_starts = [p for evt, p in dock.events if evt == "turn_started"]
        assert turn_starts[4]["injectedContext"]["cardId"] == 1002

        recorded = [
            json.loads(line)["text"]
            for line in prompts_log.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        assert len(recorded) == 5
        assert "りんごを食べる" not in recorded[0]
        assert "cardId: 1001" in recorded[0]
        assert "りんごを食べる" in recorded[1]
        assert "[sound:a.mp3]" not in recorded[1]
        assert "りんごを食べる" not in recorded[2]
        assert "cardId: 1001" not in recorded[2]
        assert "水を飲む" in recorded[3]
        assert "[sound:b.mp3]" not in recorded[3]
        assert "水を飲む" in recorded[4]
    finally:
        controller._on_profile_will_close()


def test_stream_update_coalescer_merges_preserves_order_and_flushes() -> None:
    from anki_agent_sidebar.acp.stream_coalescer import StreamUpdateCoalescer

    emitted: list[dict[str, Any]] = []
    coalescer = StreamUpdateCoalescer(emitted.append, flush_interval_ms=60)

    # Consecutive thought chunks merge; switching to message flushes thoughts first
    coalescer.push({"sessionId": "s1", "updateType": "agent_thought_chunk", "text": "step 1 "})
    coalescer.push({"sessionId": "s1", "updateType": "agent_thought_chunk", "text": "step 2"})
    assert emitted == []

    coalescer.push({"sessionId": "s1", "updateType": "agent_message_chunk", "text": "Hel"})
    coalescer.push({"sessionId": "s1", "updateType": "agent_message_chunk", "text": "lo"})
    assert emitted == [{"sessionId": "s1", "updateType": "agent_thought_chunk", "text": "step 1 step 2"}]

    # Non-text tool_call flushes pending text before emitting tool_call in order
    coalescer.push({"sessionId": "s1", "updateType": "tool_call", "toolCallId": "t1", "title": "search"})
    assert emitted == [
        {"sessionId": "s1", "updateType": "agent_thought_chunk", "text": "step 1 step 2"},
        {"sessionId": "s1", "updateType": "agent_message_chunk", "text": "Hello"},
        {"sessionId": "s1", "updateType": "tool_call", "toolCallId": "t1", "title": "search"},
    ]

    # Timer-based flush delivers buffered chunks automatically
    coalescer.push({"sessionId": "s1", "updateType": "agent_message_chunk", "text": " world"})
    coalescer.push({"sessionId": "s1", "updateType": "agent_message_chunk", "text": "!"})
    deadline = time.monotonic() + 1.0
    while len(emitted) < 4 and time.monotonic() < deadline:
        time.sleep(0.01)
    assert emitted[-1] == {"sessionId": "s1", "updateType": "agent_message_chunk", "text": " world!"}

    # clear() drops buffered text without emitting
    coalescer.push({"sessionId": "s1", "updateType": "agent_message_chunk", "text": "stale"})
    coalescer.clear()
    time.sleep(0.08)
    assert len(emitted) == 4


def test_controller_coalesces_high_frequency_stream_chunks_before_turn_done(tmp_path: Path) -> None:
    agent_script = tmp_path / "burst_agent.py"
    agent_script.write_text(
        """
import json, sys

for line in sys.stdin:
    s = line.strip()
    if not s:
        continue
    msg = json.loads(s)
    m = msg.get("method")
    rid = msg.get("id")
    if m == "initialize":
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {"protocolVersion": 1, "agentCapabilities": {}},
        }) + "\\n")
        sys.stdout.flush()
    elif m == "session/new":
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {"sessionId": "sess_burst"},
        }) + "\\n")
        sys.stdout.flush()
    elif m == "session/prompt":
        for i in range(40):
            sys.stdout.write(json.dumps({
                "jsonrpc": "2.0",
                "method": "session/update",
                "params": {
                    "sessionId": "sess_burst",
                    "update": {
                        "sessionUpdate": "agent_message_chunk",
                        "content": {"type": "text", "text": f"{i},"},
                    },
                },
            }) + "\\n")
        sys.stdout.flush()
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {"stopReason": "end_turn"},
        }) + "\\n")
        sys.stdout.flush()
""",
        encoding="utf-8",
    )

    mgr = _FakeAddonManager(
        {
            "default_agent_id": "burst-mock",
            "custom_agents": [
                {
                    "id": "burst-mock",
                    "name": "Burst Mock",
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
        controller._handle_frontend_command({"action": "send_prompt", "text": "Go"})
        done = _wait_for_event(dock, "turn_done")
        assert done["hasReply"] is True

        chunk_events = [
            (idx, p["text"])
            for idx, (evt, p) in enumerate(dock.events)
            if evt == "acp_update" and p.get("updateType") == "agent_message_chunk"
        ]
        done_idx = next(idx for idx, (evt, _) in enumerate(dock.events) if evt == "turn_done")
        assert all(idx < done_idx for idx, _ in chunk_events)
        assert len(chunk_events) < 40
        assert "".join(text for _, text in chunk_events) == "".join(f"{i}," for i in range(40))
    finally:
        controller._on_profile_will_close()
