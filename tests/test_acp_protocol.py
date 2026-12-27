"""Unit and stdio subprocess round-trip tests for the ACP JSON-RPC 2.0 client."""

from __future__ import annotations

import asyncio
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from anki_agent_sidebar.acp.client import AcpClient
from anki_agent_sidebar.acp.protocol import (
    ACP_PROTOCOL_VERSION,
    SessionUpdate,
    build_request,
    decode_message,
    encode_message,
    parse_session_update,
)

MOCK_AGENT_SCRIPT = """
import json, sys

for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    msg = json.loads(line)
    method = msg.get("method")
    req_id = msg.get("id")

    if method == "initialize":
        resp = {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": 1,
                "agentCapabilities": {"loadSession": True},
                "agentInfo": {"name": "mock-acp-agent", "version": "0.0.1"},
            },
        }
        sys.stdout.write(json.dumps(resp) + "\\n")
        sys.stdout.flush()
    elif method == "session/new":
        resp = {"jsonrpc": "2.0", "id": req_id, "result": {"sessionId": "sess_test_1"}}
        sys.stdout.write(json.dumps(resp) + "\\n")
        sys.stdout.flush()
    elif method == "session/prompt":
        perm_req = {
            "jsonrpc": "2.0",
            "id": "perm_1",
            "method": "session/request_permission",
            "params": {"sessionId": "sess_test_1", "toolCall": {"title": "get_current_card"}},
        }
        sys.stdout.write(json.dumps(perm_req) + "\\n")
        sys.stdout.flush()

        perm_reply = json.loads(sys.stdin.readline())
        chosen = perm_reply.get("result", {}).get("outcome", {}).get("outcome", "unknown")

        chunk = {
            "jsonrpc": "2.0",
            "method": "session/update",
            "params": {
                "sessionId": "sess_test_1",
                "update": {
                    "sessionUpdate": "agent_message_chunk",
                    "content": {"type": "text", "text": f"ack:{chosen}"},
                },
            },
        }
        sys.stdout.write(json.dumps(chunk) + "\\n")
        sys.stdout.flush()

        resp = {"jsonrpc": "2.0", "id": req_id, "result": {"stopReason": "end_turn"}}
        sys.stdout.write(json.dumps(resp) + "\\n")
        sys.stdout.flush()
"""


class TestAcpProtocol(unittest.TestCase):
    def test_encode_decode_roundtrip(self) -> None:
        req = build_request(1, "initialize", {"protocolVersion": ACP_PROTOCOL_VERSION})
        raw = encode_message(req)
        self.assertTrue(raw.endswith(b"\n"))
        self.assertEqual(decode_message(raw), req)

    def test_parse_session_update_text_chunk(self) -> None:
        update = parse_session_update(
            {
                "sessionId": "s1",
                "update": {
                    "sessionUpdate": "agent_message_chunk",
                    "content": {"type": "text", "text": "hello"},
                },
            }
        )
        self.assertEqual(update.session_id, "s1")
        self.assertEqual(update.update_type, "agent_message_chunk")
        self.assertEqual(update.text, "hello")

    def test_stdio_client_full_turn_with_permission_callback(self) -> None:
        updates: list[SessionUpdate] = []

        async def _approve(params: dict) -> dict:
            self.assertEqual(params["toolCall"]["title"], "get_current_card")
            return {"outcome": {"outcome": "selected", "optionId": "allow_once"}}

        async def _run() -> None:
            client = AcpClient(
                [sys.executable, "-u", "-c", MOCK_AGENT_SCRIPT],
                on_update=updates.append,
                on_permission_request=_approve,
            )
            await client.start()
            try:
                init = await client.initialize()
                self.assertEqual(init["agentInfo"]["name"], "mock-acp-agent")
                sess_id = await client.new_session(cwd=".")
                self.assertEqual(sess_id, "sess_test_1")
                res = await client.prompt(sess_id, [{"type": "text", "text": "ping"}])
                self.assertEqual(res["stopReason"], "end_turn")
            finally:
                await client.close()

        asyncio.run(_run())
        self.assertEqual(len(updates), 1)
        self.assertEqual(updates[0].text, "ack:selected")

    def test_acp_session_system_prompt_only_sent_when_advertised(self) -> None:
        script = """
import json, sys
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    msg = json.loads(line)
    m = msg.get("method")
    rid = msg.get("id")
    if m == "initialize":
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {
                "protocolVersion": 1,
                "agentCapabilities": {"sessionCapabilities": {"systemPrompt": {}}},
                "agentInfo": {"name": "sysprompt-agent", "version": "1.0"},
            },
        }) + "\\n")
        sys.stdout.flush()
    elif m == "session/new":
        sp = (msg.get("params") or {}).get("systemPrompt")
        sys.stdout.write(json.dumps({
            "jsonrpc": "2.0",
            "id": rid,
            "result": {"sessionId": "sess_sp", "receivedSystemPrompt": sp},
        }) + "\\n")
        sys.stdout.flush()
"""

        async def _run() -> dict:
            client = AcpClient([sys.executable, "-u", "-c", script])
            await client.start()
            try:
                await client.initialize()
                self.assertTrue(client.supports_system_prompt)
                return await client.new_session_info(
                    cwd="/tmp",
                    system_prompt={
                        "mode": "append",
                        "content": [{"type": "text", "text": "# Global AGENTS.md"}],
                    },
                )
            finally:
                await client.close()

        result = asyncio.run(_run())
        self.assertEqual(result["sessionId"], "sess_sp")
        self.assertEqual(result["receivedSystemPrompt"]["mode"], "append")
        self.assertEqual(
            result["receivedSystemPrompt"]["content"][0]["text"],
            "# Global AGENTS.md",
        )


if __name__ == "__main__":
    unittest.main()
