#!/usr/bin/env python3
"""Deterministic showcase ACP agent that exercises real ACP audio & embedded Anki MCP tools.

Used by scripts/record_demos.py to record authentic, reproducible screenshots and
promo videos against real Anki Desktop + real embedded AnkiMcpServer.
"""

from __future__ import annotations

import json
import sys
import time
import urllib.request
from typing import Any


def send(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def stream_text(session_id: str, text: str, *, chunk_size: int = 10, delay_s: float = 0.025) -> None:
    for i in range(0, len(text), chunk_size):
        send(
            {
                "jsonrpc": "2.0",
                "method": "session/update",
                "params": {
                    "sessionId": session_id,
                    "update": {
                        "sessionUpdate": "agent_message_chunk",
                        "content": {"type": "text", "text": text[i : i + chunk_size]},
                    },
                },
            }
        )
        if delay_s > 0:
            time.sleep(delay_s)


def emit_tool_status(
    session_id: str,
    tool_call_id: str,
    title: str,
    status: str,
    kind: str = "other",
) -> None:
    send(
        {
            "jsonrpc": "2.0",
            "method": "session/update",
            "params": {
                "sessionId": session_id,
                "update": {
                    "sessionUpdate": "tool_call" if status == "in_progress" else "tool_call_update",
                    "toolCallId": tool_call_id,
                    "title": title,
                    "kind": kind,
                    "status": status,
                },
            },
        }
    )


def call_mcp_tool(
    mcp_spec: dict[str, Any] | None,
    session_id: str,
    tool_call_id: str,
    name: str,
    arguments: dict[str, Any],
    *,
    kind: str = "read",
) -> dict[str, Any]:
    emit_tool_status(session_id, tool_call_id, f"anki:{name}", "in_progress", kind=kind)
    time.sleep(0.18)
    result_obj: dict[str, Any] = {}
    ok = True
    if mcp_spec and mcp_spec.get("url"):
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        for h in mcp_spec.get("headers") or []:
            if isinstance(h, dict) and h.get("name") and h.get("value"):
                headers[str(h["name"])] = str(h["value"])
        req_body = json.dumps(
            {
                "jsonrpc": "2.0",
                "id": tool_call_id,
                "method": "tools/call",
                "params": {"name": name, "arguments": arguments},
            },
            ensure_ascii=False,
        ).encode("utf-8")
        req = urllib.request.Request(str(mcp_spec["url"]), data=req_body, headers=headers, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=10.0) as resp:
                parsed = json.loads(resp.read().decode("utf-8"))
                content = parsed.get("result", {}).get("content") or []
                if content and isinstance(content[0], dict) and content[0].get("text"):
                    result_obj = json.loads(content[0]["text"])
                ok = not bool(parsed.get("result", {}).get("isError", False))
        except Exception as exc:
            result_obj = {"error": str(exc)}
            ok = False
    emit_tool_status(
        session_id,
        tool_call_id,
        f"anki:{name}",
        "completed" if ok else "failed",
        kind=kind,
    )
    time.sleep(0.15)
    return result_obj


def handle_turn(
    session_id: str,
    prompt_text: str,
    has_audio: bool,
    mcp_spec: dict[str, Any] | None,
) -> None:
    lower = prompt_text.lower()

    # Scenario 1: Japanese Immersion (English learner + voice input + play_audio + propose_note_patch)
    if "窓際" in prompt_text or "ていたら" in prompt_text or "japanese" in lower:
        call_mcp_tool(
            mcp_spec,
            session_id,
            "tc_jp_audio",
            "play_audio",
            {
                "text": "窓際の席が空いていたら、そこに座りたいんですが。",
                "lang": "ja-JP",
                "speed": 1.0,
                "label": "Natural Japanese · Shadowing",
                "hideTranscript": False,
                "autoPlay": False,
            },
            kind="other",
        )
        stream_text(
            session_id,
            (
                "Clear pitch on **窓際 (まどぎわ)**! Soften the ending **〜んですが** slightly.\n"
                "- **`空いていたら`**: *\"if it happens to be open right now\"* (ongoing state).\n"
                "- **`座りたいんですが`**: Warm, polite café request (vs. blunt `座りたいです`)."
            ),
            chunk_size=12,
            delay_s=0.018,
        )
        call_mcp_tool(
            mcp_spec,
            session_id,
            "tc_jp_patch",
            "propose_note_patch",
            {
                "fieldName": "Notes",
                "operation": "append",
                "content": "<b>Nuance:</b> 〜たいんですが softens a wish into a polite café request (vs. blunt 〜たいです).",
                "addTags": ["polite_request", "n3_grammar"],
                "reason": "Save polite-form nuance to card Notes",
            },
            kind="edit",
        )
        return

    # Scenario 2a: English Vocab Listening Quiz (Chinese learner, spoiler-free blind front)
    if "听力题" in prompt_text or ("listening" in lower and "ambiguous" in lower):
        call_mcp_tool(mcp_spec, session_id, "tc_en_card", "get_current_card", {"scope": "full"}, kind="read")
        call_mcp_tool(
            mcp_spec,
            session_id,
            "tc_en_audio",
            "play_audio",
            {
                "text": "The client's ambiguous reply left the design team unsure whether to ship the prototype on Friday or wait for another review.",
                "lang": "en-US",
                "speed": 1.0,
                "label": "听力情景 · 职场沟通（盲测）",
                "hideTranscript": True,
                "autoPlay": False,
            },
            kind="other",
        )
        stream_text(
            session_id,
            (
                "### 🎧 听力理解盲测\n"
                "**设计团队为什么感到不确定？**（卡片正面保持隐藏，先听音频再作答）\n"
                "- **A.** 客户要求推迟到下周发布\n"
                "- **B.** 客户回复含糊不清，不确定周五是否发布原型\n"
                "- **C.** 原型尚未完成设计\n"
                "- **D.** 客户对方案表示强烈不满"
            ),
            chunk_size=12,
            delay_s=0.016,
        )
        return

    # Scenario 2b: Learner answers B -> feedback (still keep card unflipped until grammar quiz finishes)
    if prompt_text.strip().upper() == "B" or prompt_text.strip().upper().endswith("\nB") or "选b" in lower:
        stream_text(
            session_id,
            (
                "✅ **听力题正确（选 B）！** 你准确捕捉到了关键信息 *unsure whether to ship*。可展开上方 **查看原文** 精听，接着点「出语法题」完成综合评估后再翻卡评分。"
            ),
            chunk_size=12,
            delay_s=0.016,
        )
        return

    # Scenario 2c: Grammar & confusable-word quiz (spoiler-free MCQ, card still on blind front)
    if "语法题" in prompt_text or "易混词" in prompt_text:
        stream_text(
            session_id,
            (
                "### 📝 语法与易混词填空（卡片仍保持隐藏）\n"
                "> *The contract wording was deliberately `______`, so both sides interpreted it differently.*\n\n"
                "- **A.** `ambiguous`\n"
                "- **B.** `ambivalent`\n"
                "- **C.** `obscure`\n\n"
                "请回复选项（A / B / C），我将结合听力和语法表现**全方位评估熟悉度并自动翻卡评分**。"
            ),
            chunk_size=14,
            delay_s=0.015,
        )
        return

    # Scenario 2d: Learner answers A -> holistic mastery evaluation + MCP show_answer + MCP answer_card (Good)
    if prompt_text.strip().upper() == "A" or prompt_text.strip().upper().endswith("\nA") or "选a" in lower:
        call_mcp_tool(mcp_spec, session_id, "tc_en_hist", "get_study_history", {"deckName": "英语词汇::雅思核心", "days": 30}, kind="read")
        call_mcp_tool(
            mcp_spec,
            session_id,
            "tc_en_flip",
            "reviewer_action",
            {"action": "show_answer"},
            kind="other",
        )
        stream_text(
            session_id,
            (
                "### 🎯 全方位熟悉度评价（已自动翻卡）\n"
                "| 评估维度 | 表现 | 诊断说明 |\n"
                "| :--- | :--- | :--- |\n"
                "| 🎧 听力语境 | ✅ 熟练 | 一次听懂 *ambiguous reply* 隐含语义 |\n"
                "| 📝 易混词辨析 | ✅ 精准 | 准确区分 `ambiguous` 与 `ambivalent / obscure` |\n"
                "| 📊 综合熟悉度 | **92%** | 已自动翻卡核对，并调用 MCP 按 **`Good (3)`** 评分 |"
            ),
            chunk_size=16,
            delay_s=0.014,
        )
        time.sleep(2.4)
        call_mcp_tool(
            mcp_spec,
            session_id,
            "tc_en_rate",
            "reviewer_action",
            {"action": "answer_card", "ease": 3},
            kind="other",
        )
        return

    # Scenario 3: English Legal Statute Recitation (English learner + text recitation + MCP audit + flip card)
    if "warrants" in lower or "searches and seizures" in lower or "fourth amendment" in lower or "recite" in lower:
        call_mcp_tool(mcp_spec, session_id, "tc_law_card", "get_current_card", {"scope": "full"}, kind="read")
        stream_text(
            session_id,
            (
                "### ⚖️ Fourth Amendment — Recitation Audit\n"
                "| Clause Element | Status | Exact Statutory Wording |\n"
                "| :--- | :--- | :--- |\n"
                "| Protected scope | ✅ Exact | *persons, houses, papers, and effects* |\n"
                "| Probable cause | ✅ Exact | *but upon probable cause* |\n"
                "| **Oath clause** | ❌ Missing | ***supported by Oath or affirmation*** |\n"
                "| **Particularity** | ⚠️ Partial | *…and **the persons or things to be seized*** |\n\n"
                "> **Verbatim Warrant Clause to memorize:**\n"
                "> *\"…and no Warrants shall issue, but upon probable cause, **supported by Oath or affirmation**, and particularly describing the place to be searched, **and the persons or things to be seized**.\"*\n\n"
                "**Suggested Rating:** `Hard` — compare against the full statute on the left."
            ),
            chunk_size=16,
            delay_s=0.016,
        )
        call_mcp_tool(
            mcp_spec,
            session_id,
            "tc_law_flip",
            "reviewer_action",
            {"action": "show_answer"},
            kind="other",
        )
        return

    stream_text(session_id, "Ready to help you review this card!")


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
                        "agentCapabilities": {
                            "loadSession": False,
                            "promptCapabilities": {"audio": True, "image": True},
                            "sessionCapabilities": {"systemPrompt": {}},
                        },
                        "agentInfo": {"name": "demo-showcase-acp", "version": "1.0.0"},
                    },
                }
            )
            continue

        if method == "session/new":
            session_counter += 1
            sid = f"demo_sess_{session_counter}"
            mcp_servers = params.get("mcpServers") or []
            mcp_spec = mcp_servers[0] if (isinstance(mcp_servers, list) and mcp_servers) else None
            sessions[sid] = {"mcp": mcp_spec}
            send(
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "sessionId": sid,
                        "configOptions": [
                            {
                                "id": "model",
                                "name": "Model",
                                "category": "model",
                                "type": "select",
                                "currentValue": "gemini-2.5-pro",
                                "options": [
                                    {"value": "gemini-2.5-pro", "name": "Gemini 2.5 Pro"},
                                    {"value": "claude-sonnet-4-5", "name": "Claude Sonnet 4.5"},
                                    {"value": "gpt-5.1", "name": "GPT-5.1"},
                                ],
                            },
                            {
                                "id": "thought_level",
                                "name": "Thinking",
                                "category": "thought_level",
                                "type": "select",
                                "currentValue": "medium",
                                "options": [
                                    {"value": "low", "name": "Low"},
                                    {"value": "medium", "name": "Medium"},
                                    {"value": "high", "name": "High"},
                                ],
                            },
                        ],
                    },
                }
            )
            continue

        if method == "session/set_config_option":
            send({"jsonrpc": "2.0", "id": req_id, "result": {}})
            continue

        if method == "session/prompt":
            sid = str(params.get("sessionId", ""))
            blocks = params.get("prompt") or []
            prompt_text = "\n".join(
                str(b.get("text", "")) for b in blocks if isinstance(b, dict) and b.get("type") == "text"
            )
            has_audio = any(isinstance(b, dict) and b.get("type") == "audio" for b in blocks)
            mcp_spec = sessions.get(sid, {}).get("mcp")
            handle_turn(sid, prompt_text, has_audio, mcp_spec)
            send({"jsonrpc": "2.0", "id": req_id, "result": {"stopReason": "end_turn"}})
            continue


if __name__ == "__main__":
    main()
