"""Tests for the embedded local Anki MCP server, note patch proposals, and Anki collection writes."""

from __future__ import annotations

import json
import sys
import types
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from anki.collection import Collection

from anki_agent_sidebar.addon import AddonController
from anki_agent_sidebar.anki_bridge.context import extract_snapshot_from_anki_card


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


def _post_mcp(url: str, token: str, body: dict[str, Any]) -> tuple[int, dict[str, Any] | None]:
    req = urllib.request.Request(
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=5.0) as resp:
        raw = resp.read()
        return (resp.status, json.loads(raw.decode("utf-8")) if raw else None)


def test_embedded_mcp_jsonrpc_tools_and_real_anki_note_update_with_undo(tmp_path: Path) -> None:
    col = Collection(str(tmp_path / "collection.anki2"))
    try:
        model = col.models.new("JPAnime")
        for fname in ("am-study-morphs", "Sentence", "Translation"):
            col.models.add_field(model, col.models.new_field(fname))
        tmpl = col.models.new_template("Card 1")
        tmpl["qfmt"] = "{{am-study-morphs}}<br>{{Sentence}}"
        tmpl["afmt"] = "{{FrontSide}}<hr id=answer>{{Translation}}"
        col.models.add_template(model, tmpl)
        col.models.add(model)
        saved_model = col.models.by_name("JPAnime")
        assert saved_model is not None

        did = col.decks.add_normal_deck_with_name("Japanese::Anime").id
        note = col.new_note(saved_model)
        note["am-study-morphs"] = "食べる"
        note["Sentence"] = "りんごを食べる"
        note["Translation"] = ""
        col.add_note(note, did)
        card = note.cards()[0]

        mw = types.SimpleNamespace(
            addonManager=_FakeAddonManager(),
            col=col,
            reviewer=types.SimpleNamespace(card=card, state="question"),
            state="review",
        )
        controller = AddonController(mw, "anki_agent_sidebar", user_files_dir=tmp_path / "user_files")
        dock = _RecordingDock()
        controller._dock = dock  # type: ignore[assignment]
        controller._current_snapshot = extract_snapshot_from_anki_card(card, phase="question")

        from anki_agent_sidebar.mcp.server import AnkiMcpServer
        from anki_agent_sidebar.mcp_handlers import execute_anki_mcp_tool

        server = AnkiMcpServer(lambda name, args: execute_anki_mcp_tool(controller, name, args))

        # Unknown method returns standard JSON-RPC -32601
        discover = server.handle_jsonrpc({"jsonrpc": "2.0", "id": 1, "method": "server/discover"})
        assert discover is not None and discover["error"]["code"] == -32601

        # initialize + notifications/initialized + tools/list
        init_resp = server.handle_jsonrpc(
            {"jsonrpc": "2.0", "id": 2, "method": "initialize", "params": {"protocolVersion": "2025-03-26"}}
        )
        assert init_resp is not None and init_resp["result"]["serverInfo"]["name"] == "anki-agent-sidebar"

        assert server.handle_jsonrpc({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None

        list_resp = server.handle_jsonrpc({"jsonrpc": "2.0", "id": 3, "method": "tools/list"})
        assert list_resp is not None
        tool_names = [t["name"] for t in list_resp["result"]["tools"]]
        assert {"get_current_card", "search_notes", "propose_note_patch", "propose_new_card", "add_tags"} <= set(
            tool_names
        )

        # tools/call get_current_card returns noteId + exact fields
        cur_resp = server.handle_jsonrpc(
            {"jsonrpc": "2.0", "id": 4, "method": "tools/call", "params": {"name": "get_current_card", "arguments": {}}}
        )
        assert cur_resp is not None and cur_resp["result"]["isError"] is False
        cur_data = json.loads(cur_resp["result"]["content"][0]["text"])
        assert cur_data["noteId"] == int(note.id)
        assert cur_data["fields"]["Sentence"] == "りんごを食べる"
        assert cur_data["fields"]["Translation"] == ""

        # tools/call propose_note_patch with omitted noteId & lowercase field names ('sentence', 'translation')
        patch_resp = server.handle_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 5,
                "method": "tools/call",
                "params": {
                    "name": "propose_note_patch",
                    "arguments": {
                        "fields": {
                            "sentence": "りんごを食[た]べる",
                            "translation": "Eat an apple.",
                        },
                        "addTags": ["ai_checked"],
                        "reason": "补充平假名发音与英文译句",
                    },
                },
            }
        )
        assert patch_resp is not None and patch_resp["result"]["isError"] is False
        patch_data = json.loads(patch_resp["result"]["content"][0]["text"])
        assert patch_data["status"] == "pending_user_approval"
        proposal_id = patch_data["proposalId"]

        # Sidebar received Diff preview proposal
        proposal_evts = [p for evt, p in dock.events if evt == "note_patch_proposal"]
        assert len(proposal_evts) == 1
        assert proposal_evts[0]["proposalId"] == proposal_id
        assert [fp["fieldName"] for fp in proposal_evts[0]["fieldPatches"]] == ["Sentence", "Translation"]

        # Note is NOT yet mutated before user clicks Apply
        assert col.get_note(note.id)["Sentence"] == "りんごを食べる"

        # User clicks Apply -> updates real Anki note with native Undo support
        controller._handle_frontend_command({"action": "apply_note_patch", "proposalId": proposal_id})
        updated_note = col.get_note(note.id)
        assert updated_note["Sentence"] == "りんごを食[た]べる"
        assert updated_note["Translation"] == "Eat an apple."
        assert "ai_checked" in updated_note.tags

        # Native Anki Undo restores previous note state
        col.undo()
        reverted = col.get_note(note.id)
        assert reverted["Sentence"] == "りんごを食べる"
        assert reverted["Translation"] == ""

        # tools/call search_notes finds the note
        search_resp = server.handle_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 6,
                "method": "tools/call",
                "params": {"name": "search_notes", "arguments": {"query": "食べる"}},
            }
        )
        assert search_resp is not None
        search_data = json.loads(search_resp["result"]["content"][0]["text"])
        assert search_data["count"] == 1
        assert search_data["notes"][0]["noteId"] == int(note.id)

        # Toggle requireConfirmNoteWrite=False -> subsequent patch auto-applies immediately
        controller._handle_frontend_command(
            {"action": "set_permissions", "autoAllowAllTools": True, "requireConfirmNoteWrite": False}
        )
        auto_resp = server.handle_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 7,
                "method": "tools/call",
                "params": {
                    "name": "propose_note_patch",
                    "arguments": {"fieldName": "translation", "content": "To eat an apple."},
                },
            }
        )
        assert auto_resp is not None
        auto_data = json.loads(auto_resp["result"]["content"][0]["text"])
        assert auto_data["status"] == "applied"
        assert col.get_note(note.id)["Translation"] == "To eat an apple."

        controller._on_profile_will_close()
    finally:
        col.close()


def test_embedded_mcp_http_transport_and_bearer_auth(tmp_path: Path) -> None:
    import pytest

    mw = types.SimpleNamespace(addonManager=_FakeAddonManager())
    controller = AddonController(mw, "anki_agent_sidebar", user_files_dir=tmp_path / "user_files")
    try:
        specs = controller._ensure_mcp_servers()
        assert len(specs) == 1
        spec = specs[0]
        assert spec["type"] == "http"
        assert spec["name"] == "anki"
        url = spec["url"]
        token = spec["headers"][0]["value"].removeprefix("Bearer ")

        bad_req = urllib.request.Request(
            url,
            data=b'{"jsonrpc":"2.0","id":1,"method":"ping"}',
            headers={"Content-Type": "application/json", "Authorization": "Bearer wrong"},
            method="POST",
        )
        try:
            urllib.request.urlopen(bad_req, timeout=5.0)
            raise AssertionError("Expected HTTP 401")
        except urllib.error.HTTPError as err:
            assert err.code == 401
        except urllib.error.URLError as err:
            if isinstance(err.reason, PermissionError):
                pytest.skip("Loopback HTTP client blocked by sandbox")
            raise

        status, resp = _post_mcp(url, token, {"jsonrpc": "2.0", "id": 1, "method": "ping"})
        assert status == 200
        assert resp == {"jsonrpc": "2.0", "id": 1, "result": {}}

        status, notif = _post_mcp(url, token, {"jsonrpc": "2.0", "method": "notifications/initialized"})
        assert status == 202
        assert notif is None
    finally:
        controller._on_profile_will_close()
        assert controller._mcp_server is None


def test_extract_anki_patch_blocks_and_single_turn_controller_apply(tmp_path: Path) -> None:
    import time

    from anki_agent_sidebar.anki_bridge.mutations import extract_anki_patch_blocks

    # 1. Parser extracts valid single/list blocks and leaves invalid/other fences intact
    raw_reply = (
        "译文如下：\n\n"
        "```anki-patch\n"
        '{"fields": {"translation": "Eat an apple."}, "reason": "Add translation"}\n'
        "```\n\n"
        "```python\nprint('keep me')\n```\n\n"
        "```anki-patch\n{not valid json}\n```"
    )
    cleaned, patches = extract_anki_patch_blocks(raw_reply)
    assert len(patches) == 1
    assert patches[0]["fields"] == {"translation": "Eat an apple."}
    assert "译文如下：" in cleaned
    assert "print('keep me')" in cleaned
    assert "{not valid json}" in cleaned
    assert "Eat an apple." not in cleaned

    # 2. End-to-end single-turn agent reply (0 MCP calls) -> Diff proposal -> Apply -> Undo, and auto-apply mode
    agent_script = tmp_path / "inline_patch_agent.py"
    agent_script.write_text(
        """
import json, sys

turn = 0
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
            "result": {
                "protocolVersion": 1,
                "agentCapabilities": {"sessionCapabilities": {"systemPrompt": {}}},
            },
        }) + "\\n")
        sys.stdout.flush()
    elif m == "session/new":
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {"sessionId": "sess_inline_1"},
        }) + "\\n")
        sys.stdout.flush()
    elif m == "session/prompt":
        turn += 1
        if turn == 1:
            reply = (
                "翻译完成。\\n\\n"
                "```anki-patch\\n"
                '{"fields": {"sentence": "りんごを食[た]べる", "translation": "Eat an apple."}, "reason": "补假名并译句"}\\n'
                "```"
            )
        else:
            reply = (
                "```anki-patch\\n"
                '{"fieldName": "translation", "operation": "append", "content": "(lit. eat apple)", "reason": "补充直译"}\\n'
                "```"
            )
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "method": "session/update",
            "params": {
                "sessionId": "sess_inline_1",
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

    col = Collection(str(tmp_path / "collection.anki2"))
    try:
        model = col.models.new("JPAnimeInline")
        for fname in ("Sentence", "Translation"):
            col.models.add_field(model, col.models.new_field(fname))
        tmpl = col.models.new_template("Card 1")
        tmpl["qfmt"] = "{{Sentence}}"
        tmpl["afmt"] = "{{FrontSide}}<hr id=answer>{{Translation}}"
        col.models.add_template(model, tmpl)
        col.models.add(model)
        saved_model = col.models.by_name("JPAnimeInline")
        assert saved_model is not None

        did = col.decks.add_normal_deck_with_name("Japanese::Inline").id
        note = col.new_note(saved_model)
        note["Sentence"] = "りんごを食べる"
        note["Translation"] = ""
        col.add_note(note, did)
        card = note.cards()[0]

        mgr = _FakeAddonManager(
            {
                "default_agent_id": "inline-mock",
                "custom_agents": [
                    {
                        "id": "inline-mock",
                        "name": "Inline Mock",
                        "command": sys.executable,
                        "args": ["-u", str(agent_script)],
                    }
                ],
            }
        )
        mw = types.SimpleNamespace(
            addonManager=mgr,
            col=col,
            reviewer=types.SimpleNamespace(card=card, state="question"),
            state="review",
        )
        controller = AddonController(mw, "anki_agent_sidebar", user_files_dir=tmp_path / "user_files")
        dock = _RecordingDock()
        controller._dock = dock  # type: ignore[assignment]
        controller._current_snapshot = extract_snapshot_from_anki_card(card, phase="question")

        try:
            # Turn 1: confirmation enabled -> creates pending proposal and strips raw block from cleanedText
            controller._handle_frontend_command({"action": "send_prompt", "text": "翻译并补假名"})
            deadline = time.monotonic() + 10.0
            while time.monotonic() < deadline and not any(evt == "turn_done" for evt, _ in dock.events):
                time.sleep(0.03)

            proposals = [p for evt, p in dock.events if evt == "note_patch_proposal"]
            assert len(proposals) == 1
            assert proposals[0]["status"] == "pending"
            assert proposals[0]["placement"] == "after"
            assert [fp["fieldName"] for fp in proposals[0]["fieldPatches"]] == ["Sentence", "Translation"]

            done1 = [p for evt, p in dock.events if evt == "turn_done"][-1]
            assert done1["cleanedText"] == "翻译完成。"
            assert done1["hasProposals"] is True
            assert col.get_note(note.id)["Translation"] == ""

            controller._handle_frontend_command(
                {"action": "apply_note_patch", "proposalId": proposals[0]["proposalId"]}
            )
            assert col.get_note(note.id)["Sentence"] == "りんごを食[た]べる"
            assert col.get_note(note.id)["Translation"] == "Eat an apple."

            # Turn 2: confirmation disabled + patch-only reply -> auto-applies immediately
            controller._handle_frontend_command(
                {"action": "set_permissions", "requireConfirmNoteWrite": False}
            )
            dock.events.clear()
            controller._handle_frontend_command({"action": "send_prompt", "text": "追加直译"})
            deadline = time.monotonic() + 10.0
            while time.monotonic() < deadline and not any(evt == "turn_done" for evt, _ in dock.events):
                time.sleep(0.03)

            proposals2 = [p for evt, p in dock.events if evt == "note_patch_proposal"]
            assert len(proposals2) == 1
            assert proposals2[0]["status"] == "applied"
            done2 = [p for evt, p in dock.events if evt == "turn_done"][-1]
            assert done2["cleanedText"] == ""
            assert done2["hasProposals"] is True
            assert col.get_note(note.id)["Translation"] == "Eat an apple.<br><br>(lit. eat apple)"
        finally:
            controller._on_profile_will_close()
    finally:
        col.close()
