"""Tests for built-in ACP agent catalog and official registry.json parser."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from anki_agent_sidebar.acp.registry import (
    BUILTIN_AGENTS,
    merge_agent_catalog,
    parse_registry_payload,
)


class TestAgentRegistry(unittest.TestCase):
    def test_builtin_agents_cover_major_acp_ecosystem(self) -> None:
        by_id = {spec.id: spec for spec in BUILTIN_AGENTS}
        expected = {
            "claude-code",
            "codex",
            "gemini-cli",
            "antigravity",
            "deepseek-harness",
            "opencode",
            "copilot",
            "cursor-agent",
            "kimi",
            "goose",
        }
        self.assertTrue(expected.issubset(set(by_id)))
        agy = by_id["antigravity"]
        self.assertEqual(agy.command, "agy")
        self.assertEqual(agy.args, ["acp"])
        self.assertEqual(agy.install_url, "https://antigravity.google/docs/getting-started")
        dsh = by_id["deepseek-harness"]
        self.assertEqual(dsh.command, "dsh")
        self.assertEqual(dsh.args, ["--profile", "acp"])
        self.assertEqual(dsh.install_command, ["npm", "install", "-g", "@deepseek-ai/dsh"])
        self.assertGreaterEqual(dsh.min_node_major, 24)

    def test_parse_registry_npx_uvx_binary(self) -> None:
        payload = {
            "version": "1.0.0",
            "agents": [
                {
                    "id": "demo-npx",
                    "name": "Demo NPX",
                    "version": "1.2.3",
                    "description": "NPX distributed agent",
                    "distribution": {"npx": {"package": "@demo/acp-agent@1.2.3", "args": ["--acp"]}},
                },
                {
                    "id": "demo-uvx",
                    "name": "Demo UVX",
                    "version": "0.4.0",
                    "description": "UVX distributed agent",
                    "distribution": {"uvx": {"package": "demo-acp", "args": ["serve"]}},
                },
                {
                    "id": "demo-bin",
                    "name": "Demo Binary",
                    "version": "2.0.0",
                    "description": "Binary agent",
                    "distribution": {
                        "binary": {
                            "darwin-aarch64": {"cmd": "./demo-bin", "args": ["acp"]},
                        }
                    },
                },
            ],
        }
        specs = parse_registry_payload(payload, platform_key="darwin-aarch64")
        by_id = {s.id: s for s in specs}

        self.assertEqual(by_id["demo-npx"].command, "npx")
        self.assertEqual(by_id["demo-npx"].args, ["-y", "@demo/acp-agent@1.2.3", "--acp"])
        self.assertEqual(by_id["demo-uvx"].command, "uvx")
        self.assertEqual(by_id["demo-uvx"].args, ["demo-acp", "serve"])
        self.assertEqual(by_id["demo-bin"].command, "./demo-bin")
        self.assertEqual(by_id["demo-bin"].args, ["acp"])

    def test_custom_agent_overrides_builtin(self) -> None:
        merged = merge_agent_catalog(
            custom_agents=[
                {
                    "id": "claude-code",
                    "name": "Claude Custom",
                    "command": "/usr/local/bin/claude-acp",
                    "args": ["--custom"],
                }
            ]
        )
        by_id = {s.id: s for s in merged}
        self.assertEqual(by_id["claude-code"].command, "/usr/local/bin/claude-acp")
        self.assertEqual(by_id["claude-code"].source, "custom")


if __name__ == "__main__":
    unittest.main()
