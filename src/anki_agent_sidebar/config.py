"""Typed configuration loading and defaults for Anki Agent Sidebar."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ADDON_ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = ADDON_ROOT / "config.json"
USER_FILES_DIR = ADDON_ROOT / "user_files"


@dataclass(slots=True)
class SessionRolloverConfig:
    enabled: bool = True
    default_context_window_tokens: int = 128000
    rollover_threshold_ratio: float = 0.8
    model_context_windows: dict[str, int] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> SessionRolloverConfig:
        raw = data or {}
        ratio = float(raw.get("rollover_threshold_ratio", 0.8))
        ratio = max(0.5, min(0.95, ratio))
        default_window = max(4096, int(raw.get("default_context_window_tokens", 128000)))
        windows: dict[str, int] = {}
        for k, v in (raw.get("model_context_windows") or {}).items():
            key = str(k).strip()
            if not key:
                continue
            try:
                windows[key] = max(4096, int(v))
            except (TypeError, ValueError):
                continue
        return cls(
            enabled=bool(raw.get("enabled", True)),
            default_context_window_tokens=default_window,
            rollover_threshold_ratio=ratio,
            model_context_windows=windows,
        )

    def context_window_for_model(self, model_id: str | None) -> int:
        if not model_id:
            return self.default_context_window_tokens
        raw_name = model_id.strip().lower()
        candidates = [raw_name]
        if "/" in raw_name:
            candidates.append(raw_name.rsplit("/", 1)[-1])

        normalized = {k.lower(): v for k, v in self.model_context_windows.items()}
        for candidate in candidates:
            if candidate in normalized:
                return normalized[candidate]

        best_match: tuple[int, int] | None = None
        for prefix, window in normalized.items():
            for candidate in candidates:
                if candidate.startswith(prefix):
                    if best_match is None or len(prefix) > best_match[0]:
                        best_match = (len(prefix), window)
        if best_match is not None:
            return best_match[1]
        return self.default_context_window_tokens


@dataclass(slots=True)
class WorkspaceBindingConfig:
    binding_strategy: str = "per_deck"  # "per_deck" | "single_project" | "manual"
    default_projects_root: str = ""
    inherit_parent_deck_binding: bool = True
    auto_create_deck_dir: bool = True
    deck_bindings: dict[str, str] = field(default_factory=dict)
    global_agents_md_path: str = ""
    load_project_agents_md: bool = True

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> WorkspaceBindingConfig:
        raw = data or {}
        strategy = str(raw.get("binding_strategy", "per_deck"))
        if strategy not in {"per_deck", "single_project", "manual"}:
            strategy = "per_deck"
        bindings = {
            str(k): str(v)
            for k, v in (raw.get("deck_bindings") or {}).items()
            if str(k).strip() and str(v).strip()
        }
        return cls(
            binding_strategy=strategy,
            default_projects_root=str(raw.get("default_projects_root", "")).strip(),
            inherit_parent_deck_binding=bool(raw.get("inherit_parent_deck_binding", True)),
            auto_create_deck_dir=bool(raw.get("auto_create_deck_dir", True)),
            deck_bindings=bindings,
            global_agents_md_path=str(raw.get("global_agents_md_path", "")).strip(),
            load_project_agents_md=bool(raw.get("load_project_agents_md", True)),
        )


@dataclass(slots=True)
class PermissionPolicy:
    auto_allow_all_tools: bool = True
    auto_allow_read_tools: bool = True
    allow_fs_read: bool = False
    allow_fs_write: bool = False
    allow_project_fs_read: bool = True
    allow_project_fs_write: bool = False
    allow_terminal: bool = True
    require_confirm_note_write: bool = True
    mcp_tools: dict[str, bool] = field(default_factory=dict)

    def is_mcp_tool_enabled(self, tool_name: str) -> bool:
        if tool_name in self.mcp_tools:
            return bool(self.mcp_tools[tool_name])
        return True

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> PermissionPolicy:
        raw = data or {}
        raw_mcp = raw.get("mcp_tools")
        mcp_tools: dict[str, bool] = {}
        if isinstance(raw_mcp, dict):
            for k, v in raw_mcp.items():
                name = str(k).strip()
                if name:
                    mcp_tools[name] = bool(v)
        return cls(
            auto_allow_all_tools=bool(raw.get("auto_allow_all_tools", True)),
            auto_allow_read_tools=bool(raw.get("auto_allow_read_tools", True)),
            allow_fs_read=bool(raw.get("allow_fs_read", False)),
            allow_fs_write=bool(raw.get("allow_fs_write", False)),
            allow_project_fs_read=bool(raw.get("allow_project_fs_read", True)),
            allow_project_fs_write=bool(raw.get("allow_project_fs_write", False)),
            allow_terminal=bool(raw.get("allow_terminal", True)),
            require_confirm_note_write=bool(raw.get("require_confirm_note_write", True)),
            mcp_tools=mcp_tools,
        )


@dataclass(slots=True)
class CardContextInjectionConfig:
    enabled: bool = False
    fields: list[str] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any] | None) -> CardContextInjectionConfig:
        raw = data or {}
        raw_fields = raw.get("fields")
        fields: list[str] = []
        seen: set[str] = set()
        if isinstance(raw_fields, list):
            for item in raw_fields:
                name = str(item).strip()
                key = name.lower()
                if name and key not in seen:
                    seen.add(key)
                    fields.append(name)
        return cls(
            enabled=bool(raw.get("enabled", False)),
            fields=fields,
        )


@dataclass(slots=True)
class AddonConfig:
    language: str = "auto"
    default_agent_id: str = "claude-code"
    default_mode_id: str = "tutor"
    dock_area: str = "right"
    auto_open_on_review: bool = False
    sync_card_context: bool = True
    card_context_injection: CardContextInjectionConfig = field(
        default_factory=CardContextInjectionConfig
    )
    session_scope: str = "per_deck"
    registry_url: str = "https://cdn.agentclientprotocol.com/registry/v1/latest/registry.json"
    auto_sync_registry: bool = True
    session_rollover: SessionRolloverConfig = field(default_factory=SessionRolloverConfig)
    workspace_binding: WorkspaceBindingConfig = field(default_factory=WorkspaceBindingConfig)
    permissions: PermissionPolicy = field(default_factory=PermissionPolicy)
    custom_agents: list[dict[str, Any]] = field(default_factory=list)
    custom_modes: list[dict[str, Any]] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AddonConfig:
        dock_area = str(data.get("dock_area", "right")).lower()
        if dock_area not in {"left", "right"}:
            dock_area = "right"

        session_scope = str(data.get("session_scope", "per_deck"))
        if session_scope not in {"per_deck", "per_card", "global"}:
            session_scope = "per_deck"

        raw_language = str(data.get("language", "auto")).strip().lower()
        if raw_language == "auto":
            language = "auto"
        else:
            from .i18n import normalize_language_code

            language = normalize_language_code(raw_language) or "auto"

        return cls(
            language=language,
            default_agent_id=str(data.get("default_agent_id", "claude-code")),
            default_mode_id=str(data.get("default_mode_id", "tutor")),
            dock_area=dock_area,
            auto_open_on_review=bool(data.get("auto_open_on_review", False)),
            sync_card_context=bool(data.get("sync_card_context", True)),
            card_context_injection=CardContextInjectionConfig.from_dict(
                data.get("card_context_injection")
            ),
            session_scope=session_scope,
            registry_url=str(
                data.get(
                    "registry_url",
                    "https://cdn.agentclientprotocol.com/registry/v1/latest/registry.json",
                )
            ),
            auto_sync_registry=bool(data.get("auto_sync_registry", True)),
            session_rollover=SessionRolloverConfig.from_dict(data.get("session_rollover")),
            workspace_binding=WorkspaceBindingConfig.from_dict(data.get("workspace_binding")),
            permissions=PermissionPolicy.from_dict(data.get("permissions")),
            custom_agents=list(data.get("custom_agents") or []),
            custom_modes=list(data.get("custom_modes") or []),
        )


def load_default_config_dict() -> dict[str, Any]:
    with DEFAULT_CONFIG_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


_NESTED_DICT_KEYS = (
    "card_context_injection",
    "session_rollover",
    "workspace_binding",
    "permissions",
)


def merge_config(override: dict[str, Any] | None) -> AddonConfig:
    merged = load_default_config_dict()
    if override:
        for key, value in override.items():
            if key in _NESTED_DICT_KEYS and isinstance(value, dict):
                section = dict(merged.get(key) or {})
                for sub_k, sub_v in value.items():
                    if isinstance(sub_v, dict) and isinstance(section.get(sub_k), dict):
                        nested = dict(section[sub_k])
                        nested.update(sub_v)
                        section[sub_k] = nested
                    else:
                        section[sub_k] = sub_v
                merged[key] = section
            else:
                merged[key] = value
    return AddonConfig.from_dict(merged)
