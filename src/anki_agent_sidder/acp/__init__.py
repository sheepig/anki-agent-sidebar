"""Agent Client Protocol (ACP) client, protocol codecs, rollover tracker, and agent registry."""

from .client import AcpClient, AcpClientError, PermissionHandler, UpdateHandler
from .protocol import (
    ACP_PROTOCOL_VERSION,
    JsonRpcError,
    SessionUpdate,
    build_notification,
    build_request,
    build_response,
    parse_session_update,
)
from .registry import (
    BUILTIN_AGENTS,
    AgentSpec,
    current_platform_key,
    merge_agent_catalog,
    parse_registry_payload,
    resolve_launch_command,
)
from .rollover import SessionContextTracker, estimate_tokens
from .session_options import (
    AgentPreferencesStore,
    AgentSessionOptions,
    OptionControl,
    SelectChoice,
    apply_session_option,
    fetch_magpie_models,
    merge_session_options_update,
    parse_session_options,
    restore_saved_preferences,
)

__all__ = [
    "ACP_PROTOCOL_VERSION",
    "BUILTIN_AGENTS",
    "AcpClient",
    "AcpClientError",
    "AgentPreferencesStore",
    "AgentSessionOptions",
    "AgentSpec",
    "JsonRpcError",
    "OptionControl",
    "PermissionHandler",
    "SelectChoice",
    "SessionContextTracker",
    "SessionUpdate",
    "UpdateHandler",
    "apply_session_option",
    "build_notification",
    "build_request",
    "build_response",
    "current_platform_key",
    "estimate_tokens",
    "fetch_magpie_models",
    "merge_agent_catalog",
    "merge_session_options_update",
    "parse_registry_payload",
    "parse_session_options",
    "parse_session_update",
    "resolve_launch_command",
    "restore_saved_preferences",
]
