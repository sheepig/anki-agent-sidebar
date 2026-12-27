"""Tests for pre-send card switch detection, cross-note-type fallback, and error rollback."""

from __future__ import annotations

import json
import sys
import time
import types
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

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


def test_pre_send_card_switch_hint_dedupe_cross_note_type_and_rollback(tmp_path: Path) -> None:
    prompts_log = tmp_path / "switch_prompts.jsonl"
    fail_flag = tmp_path / "fail_once.flag"
    agent_script = tmp_path / "switch_hint_agent.py"
    agent_script.write_text(
        f"""
import json, sys
from pathlib import Path

log_path = Path({str(prompts_log)!r})
fail_flag = Path({str(fail_flag)!r})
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
            "result": {{"sessionId": "sess_switch"}},
        }}) + "\\n")
        sys.stdout.flush()
    elif m == "session/prompt":
        blocks = msg.get("params", {{}}).get("prompt", [])
        text = "\\n".join(b.get("text", "") for b in blocks if isinstance(b, dict))
        with log_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({{"text": text}}, ensure_ascii=False) + "\\n")
        if fail_flag.exists():
            fail_flag.unlink()
            sys.stdout.write(json.dumps({{
                "jsonrpc": "2.0",
                "id": rid,
                "error": {{"code": -32001, "message": "temporary failure"}},
            }}) + "\\n")
            sys.stdout.flush()
            continue
        sys.stdout.write(json.dumps({{
            "jsonrpc": "2.0",
            "method": "session/update",
            "params": {{
                "sessionId": "sess_switch",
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
            "default_agent_id": "switch-mock",
            "custom_agents": [
                {
                    "id": "switch-mock",
                    "name": "Switch Mock",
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
        card_id=101,
        note_id=201,
        deck_name="JP::Anime",
        note_type="JP Card",
        phase="question",
        question_html="<div>食べる</div>",
        answer_html="<div>食べる</div>",
        fields={"sentence": "りんごを食べる"},
    )
    card_b = CardContextSnapshot(
        card_id=102,
        note_id=202,
        deck_name="JP::Anime",
        note_type="JP Card",
        phase="question",
        question_html="<div>飲む</div>",
        answer_html="<div>飲む</div>",
        fields={"sentence": "水を飲む"},
    )
    card_c = CardContextSnapshot(
        card_id=103,
        note_id=203,
        deck_name="JP::Anime",
        note_type="Vocab Only",
        phase="question",
        question_html="<div>走る</div>",
        answer_html="<div>走る</div>",
        fields={"word": "走る"},
    )

    def _wait_event_count(evt_name: str, expected: int) -> None:
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            if sum(1 for evt, _ in dock.events if evt == evt_name) >= expected:
                return
            time.sleep(0.03)
        raise AssertionError(f"Timed out waiting for {expected} {evt_name} events")

    try:
        # 1. First turn on card A (no selected fields) -> lightweight active card hint
        controller._current_snapshot = card_a
        controller._handle_frontend_command({"action": "send_prompt", "text": "这个句子什么意思"})
        _wait_event_count("turn_done", 1)

        # 2. Follow-up on same card A -> deduplicated (no cardId repeated)
        controller._handle_frontend_command({"action": "send_prompt", "text": "再解释一下助词"})
        _wait_event_count("turn_done", 2)

        # 3. Switch to card B and send plain follow-up -> notifies card switch A -> B
        controller._current_snapshot = card_b
        controller._handle_frontend_command({"action": "send_prompt", "text": "这个句子怎么读"})
        _wait_event_count("turn_done", 3)

        # 4. Same card B again -> deduplicated
        controller._handle_frontend_command({"action": "send_prompt", "text": "给个例句"})
        _wait_event_count("turn_done", 4)

        # 5. Select field 'sentence', then switch to card C lacking 'sentence' -> falls back to switch hint
        controller._handle_frontend_command(
            {"action": "set_card_context_injection", "enabled": True, "fields": ["sentence"]}
        )
        controller._current_snapshot = card_c
        controller._handle_frontend_command({"action": "send_prompt", "text": "这个词怎么用"})
        _wait_event_count("turn_done", 5)

        # 6. Switch back to card A, fail once, then retry -> rollback ensures retry still injects card A
        controller._handle_frontend_command(
            {"action": "set_card_context_injection", "enabled": False}
        )
        controller._current_snapshot = card_a
        fail_flag.write_text("1", encoding="utf-8")
        controller._handle_frontend_command({"action": "send_prompt", "text": "再看一次"})
        _wait_event_count("error", 1)
        assert controller._last_prompt_card_id == 103

        controller._handle_frontend_command({"action": "send_prompt", "text": "再看一次"})
        _wait_event_count("turn_done", 6)
        assert controller._last_prompt_card_id == 101

        recorded = [
            json.loads(line)["text"]
            for line in prompts_log.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]
        assert len(recorded) == 7
        assert "cardId: 101" in recorded[0]
        assert "cardId: 101" not in recorded[1]
        assert "cardId: 102" in recorded[2]
        assert "101" in recorded[2]
        assert "cardId: 102" not in recorded[3]
        assert "cardId: 103" in recorded[4]
        assert "102" in recorded[4]
        assert "cardId: 101" in recorded[5]
        assert "cardId: 101" in recorded[6]
        assert "103" in recorded[6]
    finally:
        controller._on_profile_will_close()
