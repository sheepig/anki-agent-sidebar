#!/usr/bin/env python3
"""Deterministic stdio ACP agent used by local and CI E2E tests."""

from __future__ import annotations

import json
import os
import sys
from typing import Any


def send(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> None:
    session_counter = 0
    sessions: dict[str, dict[str, Any]] = {}

    for line in sys.stdin:
        stripped = line.strip()
        if not stripped:
            continue
        msg = json.loads(stripped)
        method = msg.get("method")
        req_id = msg.get("id")
        params = msg.get("params") or {}

        if method == "initialize":
            send(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": 1,
                        "agentCapabilities": {"loadSession": False},
                        "agentInfo": {"name": "mock-e2e-acp-agent", "version": "1.0.0"},
                    },
                }
            )
            continue

        if method == "session/new":
            session_counter += 1
            session_id = f"e2e_sess_{session_counter}"
            sessions[session_id] = {
                "cwd": params.get("cwd", os.getcwd()),
                "turns": 0,
                "model": "mock-small-4k",
            }
            send(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "sessionId": session_id,
                        "models": {"currentModelId": "mock-small-4k"},
                    },
                }
            )
            continue

        if method == "session/prompt":
            session_id = str(params.get("sessionId", ""))
            state = sessions.setdefault(
                session_id,
                {"cwd": os.getcwd(), "turns": 0, "model": "mock-small-1k"},
            )
            state["turns"] += 1

            blocks = params.get("prompt") or []
            prompt_text = "\n".join(
                str(b.get("text", "")) for b in blocks if isinstance(b, dict) and b.get("type") == "text"
            )

            summary = {
                "sessionId": session_id,
                "turn": state["turns"],
                "cwd": state["cwd"],
                "hasGlobalAgents": "[Global AGENTS.md]" in prompt_text,
                "hasProjectAgents": "[Project AGENTS.md" in prompt_text,
                "hasActiveCardContext": "[Active Anki Card Context]" in prompt_text,
                "hasStudyMode": "[Study Mode:" in prompt_text,
                "hasRawHtml": '"questionHtml"' in prompt_text or '"rawFields"' in prompt_text,
            }

            reply_text = "MOCK_ACP_OK " + json.dumps(summary, ensure_ascii=False)
            send(
                {
                    "jsonrpc": "2.0",
                    "method": "session/update",
                    "params": {
                        "sessionId": session_id,
                        "update": {
                            "sessionUpdate": "agent_message_chunk",
                            "content": {"type": "text", "text": reply_text},
                        },
                    },
                }
            )

            # Report high token usage when user asks to fill the context window,
            # allowing the E2E test to deterministically verify model-based rollover.
            reported_tokens = 3600 if "TRIGGER_FILL" in prompt_text else 120
            send(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "stopReason": "end_turn",
                        "usage": {
                            "totalTokens": reported_tokens,
                            "contextWindow": 4096,
                        },
                    },
                }
            )
            continue


if __name__ == "__main__":
    main()
