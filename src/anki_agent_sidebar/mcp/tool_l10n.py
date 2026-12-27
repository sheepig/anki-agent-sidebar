"""Localized short descriptions for built-in Anki MCP tools (used in Settings UI)."""

from __future__ import annotations

from ..i18n import MCP_TOOL_DESCRIPTIONS


def get_mcp_tool_description(tool_name: str, lang: str, fallback: str = "") -> str:
    table = MCP_TOOL_DESCRIPTIONS.get(lang) or MCP_TOOL_DESCRIPTIONS["en"]
    return table.get(tool_name) or MCP_TOOL_DESCRIPTIONS["en"].get(tool_name) or fallback
