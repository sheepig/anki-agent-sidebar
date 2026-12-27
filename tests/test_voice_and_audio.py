"""Tests for ACP voice input capability gating, audio content blocks, and play_audio MCP tool."""

from __future__ import annotations

import asyncio
import base64
import json
import sys
import time
import types
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from anki.collection import Collection

from anki_agent_sidebar.acp.client import AcpClient
from anki_agent_sidebar.acp.permissions import build_update_ui_payload
from anki_agent_sidebar.acp.protocol import (
    extract_prompt_result_audio,
    parse_session_update,
)
from anki_agent_sidebar.acp.stream_coalescer import StreamUpdateCoalescer
from anki_agent_sidebar.addon import AddonController
from anki_agent_sidebar.audio_handlers import validate_audio_attachment
from anki_agent_sidebar.mcp.audio_tools import (
    detect_speech_language,
    extract_anki_audio_blocks,
    strip_markdown_for_speech,
)
from anki_agent_sidebar.mcp.server import AnkiMcpServer
from anki_agent_sidebar.mcp_handlers import execute_anki_mcp_tool


class _FakeAddonManager:
    def __init__(self, initial: dict[str, Any] | None = None) -> None:
        self.config: dict[str, Any] = dict(initial or {})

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


SAMPLE_WAV_B64 = base64.b64encode(b"RIFF\x24\x00\x00\x00WAVEfmt \x10\x00\x00\x00data\x00\x00\x00\x00").decode(
    "ascii"
)


def _make_audio_mock_script(tmp_path: Path, *, supports_audio: bool) -> Path:
    script = tmp_path / f"audio_agent_{'yes' if supports_audio else 'no'}.py"
    script.write_text(
        f"""
import json, sys

for line in sys.stdin:
    s = line.strip()
    if not s:
        continue
    msg = json.loads(s)
    m = msg.get("method")
    rid = msg.get("id")
    p = msg.get("params") or {{}}
    if m == "initialize":
        sys.stdout.write(json.dumps({{
            "jsonrpc": "2.0",
            "id": rid,
            "result": {{
                "protocolVersion": 1,
                "agentCapabilities": {{
                    "promptCapabilities": {{"audio": {str(supports_audio)}, "image": False}},
                }},
                "agentInfo": {{"name": "audio-mock", "version": "1.0"}},
            }},
        }}) + "\\n")
        sys.stdout.flush()
    elif m == "session/new":
        sys.stdout.write(json.dumps({{
            "jsonrpc": "2.0",
            "id": rid,
            "result": {{"sessionId": "sess_audio_1"}},
        }}) + "\\n")
        sys.stdout.flush()
    elif m == "session/prompt":
        blocks = p.get("prompt") or []
        audio_blocks = [b for b in blocks if isinstance(b, dict) and b.get("type") == "audio"]
        reply_text = json.dumps({{
            "blockTypes": [b.get("type") for b in blocks if isinstance(b, dict)],
            "audioCount": len(audio_blocks),
            "audioMime": audio_blocks[0].get("mimeType") if audio_blocks else "",
        }})
        sys.stdout.write(json.dumps({{
            "jsonrpc": "2.0",
            "method": "session/update",
            "params": {{
                "sessionId": "sess_audio_1",
                "update": {{
                    "sessionUpdate": "agent_message_chunk",
                    "content": [
                        {{"type": "text", "text": reply_text}},
                        {{"type": "audio", "mimeType": "audio/wav", "data": "{SAMPLE_WAV_B64}"}},
                    ],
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
    return script


def test_acp_protocol_audio_parsing_and_coalescer() -> None:
    update = parse_session_update(
        {
            "sessionId": "s1",
            "update": {
                "sessionUpdate": "agent_message_chunk",
                "content": [
                    {"type": "text", "text": "Listen carefully."},
                    {"type": "audio", "mimeType": "audio/mp3", "data": SAMPLE_WAV_B64},
                ],
            },
        }
    )
    assert update.text == "Listen carefully."
    assert update.audio_blocks == [{"mimeType": "audio/mp3", "data": SAMPLE_WAV_B64}]

    ui_payload = build_update_ui_payload(update)
    assert ui_payload["audioBlocks"] == [{"mimeType": "audio/mp3", "data": SAMPLE_WAV_B64}]

    emitted: list[dict[str, Any]] = []
    coalescer = StreamUpdateCoalescer(emitted.append, flush_interval_ms=50)
    coalescer.push({"sessionId": "s1", "updateType": "agent_message_chunk", "text": "Hello "})
    coalescer.push(ui_payload)
    coalescer.flush()
    assert len(emitted) == 2
    assert emitted[0]["text"] == "Hello "
    assert emitted[1]["audioBlocks"] == [{"mimeType": "audio/mp3", "data": SAMPLE_WAV_B64}]

    fallback = extract_prompt_result_audio(
        {"content": [{"type": "audio", "mimeType": "audio/wav", "data": SAMPLE_WAV_B64}]}
    )
    assert fallback == [{"mimeType": "audio/wav", "data": SAMPLE_WAV_B64}]


def test_speech_language_detection_markdown_strip_and_inline_anki_audio() -> None:
    assert detect_speech_language("窓際の席が空いていたら") == "ja-JP"
    assert detect_speech_language("请听下面这段英语对话") == "zh-CN"
    assert detect_speech_language("The Fourth Amendment protects citizens.") == "en-US"
    assert detect_speech_language("hello", "en_GB") == "en-GB"

    assert strip_markdown_for_speech("### Title\nUse **bold** and `code` [link](https://x.io)") == (
        "Title Use bold and code link"
    )

    raw = (
        "Here is your listening quiz:\n\n"
        "```anki-audio\n"
        '{"text": "The policy remains ambiguous.", "lang": "en-US", "hideTranscript": true, "label": "Clip 1"}\n'
        "```\n\n"
        "What does the speaker mean?"
    )
    cleaned, clips = extract_anki_audio_blocks(raw)
    assert "anki-audio" not in cleaned
    assert "What does the speaker mean?" in cleaned
    assert len(clips) == 1
    assert clips[0]["hideTranscript"] is True
    assert clips[0]["lang"] == "en-US"


def test_validate_audio_attachment() -> None:
    att, err = validate_audio_attachment({"data": SAMPLE_WAV_B64, "mimeType": "audio/wav", "durationMs": 1200})
    assert err == ""
    assert att is not None and att["mimeType"] == "audio/wav" and att["durationMs"] == 1200

    bad, err2 = validate_audio_attachment({"data": "not_valid_base64!!!", "mimeType": "audio/wav"})
    assert bad is None and "base64" in err2.lower()

    bad2, err3 = validate_audio_attachment({"data": SAMPLE_WAV_B64, "mimeType": "text/plain"})
    assert bad2 is None and "mime" in err3.lower()


def test_acp_client_prompt_capabilities_and_controller_voice_turn(tmp_path: Path) -> None:
    yes_script = _make_audio_mock_script(tmp_path, supports_audio=True)
    no_script = _make_audio_mock_script(tmp_path, supports_audio=False)

    async def _check_caps(script: Path) -> bool:
        client = AcpClient([sys.executable, "-u", str(script)])
        await client.start()
        try:
            await client.initialize()
            return client.supports_audio_input
        finally:
            await client.close()

    assert asyncio.run(_check_caps(yes_script)) is True
    assert asyncio.run(_check_caps(no_script)) is False

    # 1. Audio-capable agent: sends audio block and receives audio chunk back
    mgr = _FakeAddonManager(
        {
            "default_agent_id": "audio-yes",
            "custom_agents": [
                {
                    "id": "audio-yes",
                    "name": "Audio Yes",
                    "command": sys.executable,
                    "args": ["-u", str(yes_script)],
                },
                {
                    "id": "audio-no",
                    "name": "Audio No",
                    "command": sys.executable,
                    "args": ["-u", str(no_script)],
                },
            ],
        }
    )
    mw = types.SimpleNamespace(addonManager=mgr)
    controller = AddonController(mw, "anki_agent_sidebar", user_files_dir=tmp_path / "uf1")
    dock = _RecordingDock()
    controller._dock = dock  # type: ignore[assignment]
    try:
        controller._handle_frontend_command(
            {
                "action": "send_prompt",
                "text": "Check my pronunciation",
                "audio": {"data": SAMPLE_WAV_B64, "mimeType": "audio/wav", "durationMs": 1500},
            }
        )
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            if any(evt == "turn_done" for evt, _ in dock.events):
                break
            time.sleep(0.05)

        sess_opts = [p for evt, p in dock.events if evt == "session_options"]
        assert sess_opts and sess_opts[-1]["capabilities"]["audioInput"] is True

        updates = [
            p for evt, p in dock.events if evt == "acp_update" and p.get("updateType") == "agent_message_chunk"
        ]
        assert updates
        rec = json.loads("".join(u["text"] for u in updates))
        assert rec["blockTypes"] == ["text", "audio"]
        assert rec["audioCount"] == 1
        assert rec["audioMime"] == "audio/wav"
        assert any(u.get("audioBlocks") for u in updates)
    finally:
        controller._on_profile_will_close()

    # 2. Non-audio agent: rejects audio attachment cleanly without crashing
    mgr2 = _FakeAddonManager(
        {
            "default_agent_id": "audio-no",
            "custom_agents": mgr.config["custom_agents"],
        }
    )
    mw2 = types.SimpleNamespace(addonManager=mgr2)
    controller2 = AddonController(mw2, "anki_agent_sidebar", user_files_dir=tmp_path / "uf2")
    dock2 = _RecordingDock()
    controller2._dock = dock2  # type: ignore[assignment]
    try:
        controller2._handle_frontend_command(
            {
                "action": "send_prompt",
                "text": "",
                "audio": {"data": SAMPLE_WAV_B64, "mimeType": "audio/wav", "durationMs": 800},
            }
        )
        deadline = time.monotonic() + 10.0
        while time.monotonic() < deadline:
            if any(evt == "error" for evt, _ in dock2.events):
                break
            time.sleep(0.05)

        errors = [p["message"] for evt, p in dock2.events if evt == "error"]
        assert errors and "audio" in errors[-1].lower()
        sess_opts2 = [p for evt, p in dock2.events if evt == "session_options"]
        assert sess_opts2 and sess_opts2[-1]["capabilities"]["audioInput"] is False
    finally:
        controller2._on_profile_will_close()


def test_play_audio_mcp_tool_and_sidebar_playback_commands(tmp_path: Path) -> None:
    col = Collection(str(tmp_path / "collection.anki2"))
    try:
        media_dir = Path(col.media.dir())
        (media_dir / "sample_vocab.mp3").write_bytes(b"ID3\x03\x00")

        mw = types.SimpleNamespace(addonManager=_FakeAddonManager(), col=col)
        controller = AddonController(mw, "anki_agent_sidebar", user_files_dir=tmp_path / "user_files")
        dock = _RecordingDock()
        controller._dock = dock  # type: ignore[assignment]
        server = AnkiMcpServer(
            lambda name, args: execute_anki_mcp_tool(controller, name, args),
            is_tool_enabled=lambda name: controller._config.permissions.is_mcp_tool_enabled(name),
        )

        # 1. TTS listening quiz clip with hidden transcript
        resp = server.handle_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "tools/call",
                "params": {
                    "name": "play_audio",
                    "arguments": {
                        "text": "The manager gave an ambiguous answer.",
                        "lang": "en-US",
                        "speed": 0.9,
                        "label": "Listening Question 1",
                        "hideTranscript": True,
                        "autoPlay": True,
                    },
                },
            }
        )
        assert resp is not None and not resp["result"]["isError"]
        result = json.loads(resp["result"]["content"][0]["text"])
        assert result["lang"] == "en-US"
        assert result["speed"] == 0.9
        assert result["hideTranscript"] is True

        clip_events = [p for evt, p in dock.events if evt == "audio_clip"]
        assert len(clip_events) == 1
        assert clip_events[0]["label"] == "Listening Question 1"
        assert clip_events[0]["hideTranscript"] is True

        # 2. Missing media file returns clean error; path traversal is rejected
        bad_resp = server.handle_jsonrpc(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {"name": "play_audio", "arguments": {"mediaFile": "../secret.mp3"}},
            }
        )
        assert bad_resp is not None and bad_resp["result"]["isError"] is True

        # 3. Frontend play_audio / stop_audio commands emit audio_playback_state
        controller._handle_frontend_command(
            {"action": "play_audio", "clipId": "c1", "text": "こんにちは", "speed": 1.0}
        )
        assert dock.events[-1] == ("audio_playback_state", {"clipId": "c1", "playing": True, "error": ""})
        controller._handle_frontend_command({"action": "stop_audio"})
        assert dock.events[-1] == ("audio_playback_state", {"clipId": "", "playing": False})
    finally:
        col.close()
