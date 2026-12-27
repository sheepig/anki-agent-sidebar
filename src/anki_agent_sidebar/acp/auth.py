"""ACP authentication negotiation, credential storage, and terminal-auth launcher."""

from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import socket
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .protocol import JsonRpcError
from .registry import AgentSpec, build_subprocess_env, get_effective_path

AUTH_REQUIRED_ERROR_CODE = -32000


@dataclass(slots=True)
class AuthMethodInfo:
    """Normalized authentication option rendered in the sidebar Login panel."""

    id: str
    name: str
    description: str = ""
    auth_type: str = "agent"  # "agent" | "terminal" | "env_var"
    command: str = ""
    args: list[str] = field(default_factory=list)
    env_var: str = ""

    def to_ui_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "authType": self.auth_type,
            "command": self.command,
            "args": list(self.args),
            "envVar": self.env_var,
        }


# Known fallback API key env vars and interactive CLI login commands for built-in agents.
BUILTIN_AGENT_AUTH_HINTS: dict[str, dict[str, Any]] = {
    "claude-code": {
        "env_var": "ANTHROPIC_API_KEY",
        "env_vars": ["ANTHROPIC_API_KEY"],
        "terminal_command": ["claude", "auth", "login"],
        "alt_terminal_command": ["claude"],
    },
    "codex": {
        "env_var": "OPENAI_API_KEY",
        "env_vars": ["OPENAI_API_KEY", "CODEX_API_KEY"],
        "terminal_command": ["codex", "login"],
    },
    "gemini-cli": {
        "env_var": "GEMINI_API_KEY",
        "env_vars": ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
        "default_methods": [
            {
                "id": "oauth-personal",
                "name": "Log in with Google",
                "description": "Automatic browser sign-in via Gemini CLI ACP.",
                "type": "agent",
            },
        ],
        "terminal_command": ["npx", "-y", "@google/gemini-cli"],
    },
    "antigravity": {
        "env_var": "GEMINI_API_KEY",
        "env_vars": ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
        "default_methods": [
            {
                "id": "oauth-personal",
                "name": "Log in with Google",
                "description": "Automatic browser sign-in via Antigravity ACP (no code paste needed).",
                "type": "agent",
            },
            {
                "id": "oauth-business",
                "name": "Log in with Gemini Enterprise",
                "description": "Sign in with your Gemini Enterprise account.",
                "type": "agent",
            },
        ],
        "terminal_command": ["agy", "acp", "--login"],
        "terminal_description": "Open Terminal for manual login (paste the auth code into Terminal, then click Retry).",
    },
    "deepseek-harness": {
        "env_var": "DEEPSEEK_API_KEY",
        "env_vars": ["DEEPSEEK_API_KEY", "OPENAI_API_KEY"],
        "terminal_command": ["dsh", "web"],
    },
    "opencode": {
        "env_var": "OPENAI_API_KEY",
        "env_vars": ["OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY"],
        "terminal_command": ["opencode", "auth", "login"],
    },
    "copilot": {
        "env_var": "GITHUB_TOKEN",
        "env_vars": ["GITHUB_TOKEN", "GH_TOKEN"],
        "terminal_command": ["copilot"],
    },
    "cursor-agent": {
        "env_var": "CURSOR_API_KEY",
        "env_vars": ["CURSOR_API_KEY"],
        "terminal_command": ["cursor-agent", "login"],
    },
    "qwen-code": {
        "env_var": "DASHSCOPE_API_KEY",
        "env_vars": ["DASHSCOPE_API_KEY", "OPENAI_API_KEY"],
        "terminal_command": ["qwen"],
    },
    "kimi": {
        "env_var": "MOONSHOT_API_KEY",
        "env_vars": ["MOONSHOT_API_KEY", "KIMI_API_KEY"],
        "terminal_command": ["kimi", "login"],
    },
    "kiro": {
        "env_var": "KIRO_API_KEY",
        "env_vars": ["KIRO_API_KEY"],
        "terminal_command": ["kiro-cli-chat", "login"],
    },
    "goose": {
        "env_var": "OPENAI_API_KEY",
        "env_vars": ["OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GOOGLE_API_KEY"],
        "terminal_command": ["goose", "configure"],
    },
    "mistral-vibe": {
        "env_var": "MISTRAL_API_KEY",
        "env_vars": ["MISTRAL_API_KEY"],
        "terminal_command": ["vibe"],
    },
    "cline": {
        "env_var": "OPENAI_API_KEY",
        "env_vars": ["OPENAI_API_KEY", "ANTHROPIC_API_KEY"],
        "terminal_command": ["cline", "auth"],
    },
    "droid": {
        "env_var": "FACTORY_API_KEY",
        "env_vars": ["FACTORY_API_KEY"],
        "terminal_command": ["droid"],
    },
    "pi": {
        "env_var": "OPENAI_API_KEY",
        "env_vars": ["OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY"],
        "terminal_command": ["pi"],
    },
}


@dataclass(slots=True)
class DetectedAuthStatus:
    """Lightweight local + Magpie gateway + runtime login status for an ACP agent."""

    logged_in: bool
    source: str  # "none" | "magpie_connected" | "magpie_offline" | "local_cli" | "saved_key" | "env_var" | "session"
    account: str = ""

    def to_ui_dict(self) -> dict[str, Any]:
        return {
            "loggedIn": self.logged_in,
            "authSource": self.source,
            "authAccount": self.account,
        }


DEFAULT_MAGPIE_PORT = 3425
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_URL_RE = re.compile(r"https?://[^\s\"'<>]+", re.IGNORECASE)
_BASE_URL_ENV_BY_AGENT: dict[str, tuple[str, ...]] = {
    "claude-code": ("ANTHROPIC_BASE_URL",),
    "codex": ("OPENAI_BASE_URL", "CODEX_BASE_URL"),
    "gemini-cli": ("GOOGLE_GEMINI_BASE_URL", "GEMINI_API_BASE_URL"),
    "deepseek-harness": ("DEEPSEEK_BASE_URL", "OPENAI_BASE_URL"),
    "opencode": ("OPENAI_BASE_URL", "ANTHROPIC_BASE_URL"),
    "qwen-code": ("OPENAI_BASE_URL",),
    "cline": ("OPENAI_BASE_URL", "ANTHROPIC_BASE_URL"),
}


def _non_empty_file(path: Path) -> bool:
    try:
        return path.is_file() and path.stat().st_size > 2
    except OSError:
        return False


def _read_json_dict(path: Path) -> dict[str, Any]:
    try:
        if not path.is_file():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _extract_magpie_endpoint_from_url(raw_url: str, *, require_magpie_hint: bool = False) -> tuple[str, int] | None:
    url = raw_url.strip()
    if not url:
        return None
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host not in _LOOPBACK_HOSTS:
        return None
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    if port == DEFAULT_MAGPIE_PORT or "magpie" in url.lower():
        return (host, port)
    if not require_magpie_hint:
        return (host, port)
    return None


def _safe_read_text(path: Path) -> str:
    try:
        if not path.is_file():
            return ""
        return path.read_text(encoding="utf-8")
    except OSError:
        return ""


def _read_dotenv_vars(path: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    text = _safe_read_text(path)
    if not text:
        return out
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        k, v = stripped.split("=", 1)
        out[k.strip()] = v.strip().strip('"').strip("'")
    return out


def _detect_magpie_endpoint_for_agent(
    agent_id: str,
    home: Path,
    environ: dict[str, str],
) -> tuple[str, int] | None:
    """Detect if an agent's CLI config or env routes through a local Magpie gateway."""
    for env_key in _BASE_URL_ENV_BY_AGENT.get(agent_id, ()):
        endpoint = _extract_magpie_endpoint_from_url(environ.get(env_key, ""), require_magpie_hint=True)
        if endpoint is not None:
            return endpoint

    if agent_id == "claude-code":
        settings = _read_json_dict(home / ".claude" / "settings.json")
        env_block = settings.get("env") if isinstance(settings.get("env"), dict) else {}
        base_url = str(env_block.get("ANTHROPIC_BASE_URL", "")).strip()
        auth_token = str(env_block.get("ANTHROPIC_AUTH_TOKEN", "") or env_block.get("ANTHROPIC_API_KEY", ""))
        has_magpie_hint = "magpie" in base_url.lower() or "magpie" in auth_token.lower()
        endpoint = _extract_magpie_endpoint_from_url(base_url, require_magpie_hint=not has_magpie_hint)
        if endpoint is not None:
            return endpoint

    elif agent_id == "codex":
        text = _safe_read_text(home / ".codex" / "config.toml")
        if text:
            has_magpie_hint = "magpie" in text.lower()
            for match in _URL_RE.findall(text):
                endpoint = _extract_magpie_endpoint_from_url(match, require_magpie_hint=not has_magpie_hint)
                if endpoint is not None:
                    return endpoint
            if has_magpie_hint:
                return ("127.0.0.1", DEFAULT_MAGPIE_PORT)

    elif agent_id == "gemini-cli":
        dotenv_vars = _read_dotenv_vars(home / ".gemini" / ".env")
        for key in ("GOOGLE_GEMINI_BASE_URL", "GEMINI_API_BASE_URL"):
            endpoint = _extract_magpie_endpoint_from_url(dotenv_vars.get(key, ""), require_magpie_hint=True)
            if endpoint is not None:
                return endpoint
        text = _safe_read_text(home / ".gemini" / "settings.json")
        if text:
            has_magpie_hint = "magpie" in text.lower()
            for match in _URL_RE.findall(text):
                endpoint = _extract_magpie_endpoint_from_url(match, require_magpie_hint=not has_magpie_hint)
                if endpoint is not None:
                    return endpoint
            if has_magpie_hint:
                return ("127.0.0.1", DEFAULT_MAGPIE_PORT)

    return None


def is_local_gateway_reachable(host: str, port: int, *, timeout: float = 0.15) -> bool:
    """Fast non-blocking TCP check to test if a local Magpie gateway is listening."""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _detect_local_cli_login(
    agent_id: str,
    home: Path,
    environ: dict[str, str] | None = None,
) -> tuple[bool, str]:
    """Zero-subprocess detection of existing local CLI credentials for reuse."""
    if agent_id == "gemini-cli":
        accounts = _read_json_dict(home / ".gemini" / "google_accounts.json")
        active_email = str(accounts.get("active", "")).strip()
        if active_email:
            return (True, active_email)
        if _non_empty_file(home / ".gemini" / "oauth_creds.json"):
            return (True, "")
        return (False, "")

    if agent_id == "antigravity":
        # Antigravity stores OAuth tokens in the OS keyring (Keychain/Secret Service) and
        # writes installation/config state under ~/.gemini/{antigravity-cli,antigravity,config}.
        # Detecting local app state lets the sidebar reuse the keyring login via `agy acp`;
        # if the keyring token is missing or logged out, `session/new` returns -32000 and
        # immediately flips runtime status to unauthenticated.
        candidates = (
            home / ".gemini" / "antigravity-cli" / "installation_id",
            home / ".gemini" / "antigravity-cli" / "settings.json",
            home / ".gemini" / "antigravity" / "installation_id",
            home / ".gemini" / "config" / "config.json",
        )
        if any(_non_empty_file(path) for path in candidates):
            return (True, "")
        return (False, "")

    if agent_id == "claude-code":
        claude_cfg = _read_json_dict(home / ".claude.json")
        oauth_acc = claude_cfg.get("oauthAccount")
        if isinstance(oauth_acc, dict):
            email = str(oauth_acc.get("emailAddress") or oauth_acc.get("accountUuid") or "").strip()
            if email:
                return (True, email)
        if _non_empty_file(home / ".claude" / ".credentials.json"):
            return (True, "")
        return (False, "")

    if agent_id == "codex":
        auth_json = _read_json_dict(home / ".codex" / "auth.json")
        if auth_json.get("OPENAI_API_KEY") or auth_json.get("tokens") or auth_json.get("access_token"):
            return (True, "")
        cfg_toml = home / ".codex" / "config.toml"
        try:
            if cfg_toml.is_file() and "keyring" in cfg_toml.read_text(encoding="utf-8"):
                return (True, "")
        except OSError:
            pass
        return (False, "")

    if agent_id == "copilot":
        if _non_empty_file(home / ".config" / "gh" / "hosts.yml") or _non_empty_file(
            home / ".copilot" / "config.json"
        ):
            return (True, "")
        return (False, "")

    if agent_id == "qwen-code":
        return (_non_empty_file(home / ".qwen" / "oauth_creds.json"), "")

    if agent_id == "opencode":
        return (_non_empty_file(home / ".local" / "share" / "opencode" / "auth.json"), "")

    if agent_id == "kimi":
        return (
            _non_empty_file(home / ".kimi" / "credentials.json")
            or _non_empty_file(home / ".kimi" / "config.toml"),
            "",
        )

    if agent_id == "goose":
        return (_non_empty_file(home / ".config" / "goose" / "config.yaml"), "")

    if agent_id == "mistral-vibe":
        return (_non_empty_file(home / ".vibe" / ".env"), "")

    if agent_id == "cline":
        return (_non_empty_file(home / ".cline" / "data" / "globalState.json"), "")

    if agent_id == "deepseek-harness":
        raw_dsh_home = (environ or {}).get("DSH_HOME", "").strip()
        dsh_home = Path(raw_dsh_home).expanduser() if raw_dsh_home else (home / ".dsh")
        if _non_empty_file(dsh_home / "settings.yaml") or _non_empty_file(dsh_home / "credentials.json"):
            return (True, "")
        return (False, "")

    if agent_id == "cursor-agent":
        if _non_empty_file(home / ".cursor" / "auth.json") or _non_empty_file(
            home / ".cursor" / "cli-config.json"
        ):
            return (True, "")
        return (False, "")

    if agent_id == "kiro":
        kiro_dir = home / ".local" / "share" / "kiro-cli"
        try:
            if kiro_dir.is_dir() and any(_non_empty_file(p) for p in kiro_dir.iterdir()):
                return (True, "")
        except OSError:
            pass
        return (False, "")

    if agent_id == "droid":
        if any(
            _non_empty_file(home / ".factory" / name)
            for name in ("auth.json", "settings.json", "config.json")
        ):
            return (True, "")
        return (False, "")

    if agent_id == "pi":
        return (_non_empty_file(home / ".pi" / "agent" / "auth.json"), "")

    return (False, "")


def detect_agent_auth_status(
    spec: AgentSpec,
    *,
    saved_env: dict[str, str] | None = None,
    runtime_status: str | None = None,
    home_dir: Path | None = None,
    environ: dict[str, str] | None = None,
    gateway_probe: Callable[[str, int], bool] | None = None,
) -> DetectedAuthStatus:
    """Detect Magpie gateway connection or reusable local login state (zero subprocesses)."""
    if runtime_status == "unauthenticated":
        return DetectedAuthStatus(logged_in=False, source="none")

    user_home = home_dir or Path.home()
    env_map = environ if environ is not None else dict(os.environ)

    # Check Magpie local gateway routing first so Magpie-routed CLIs clearly show Magpie status.
    magpie_endpoint = _detect_magpie_endpoint_for_agent(spec.id, user_home, env_map)
    if magpie_endpoint is not None:
        host, port = magpie_endpoint
        probe = gateway_probe or is_local_gateway_reachable
        if probe(host, port):
            return DetectedAuthStatus(
                logged_in=True,
                source="magpie_connected",
                account=f"{host}:{port}",
            )
        return DetectedAuthStatus(
            logged_in=False,
            source="magpie_offline",
            account=f"{host}:{port}",
        )

    if runtime_status == "authenticated":
        return DetectedAuthStatus(logged_in=True, source="session")

    if saved_env:
        return DetectedAuthStatus(logged_in=True, source="saved_key")

    hint = BUILTIN_AGENT_AUTH_HINTS.get(spec.id) or {}
    for var in hint.get("env_vars") or []:
        if env_map.get(var) or spec.env.get(var):
            return DetectedAuthStatus(logged_in=True, source="env_var", account=var)

    cli_ok, account = _detect_local_cli_login(spec.id, user_home, env_map)
    if cli_ok:
        return DetectedAuthStatus(logged_in=True, source="local_cli", account=account)

    return DetectedAuthStatus(logged_in=False, source="none")


def build_auth_panel_payload(
    spec: AgentSpec,
    *,
    methods: list[AuthMethodInfo] | None,
    saved_env: dict[str, str],
    runtime_status: str | None = None,
    required: bool = False,
    reason: str = "",
    authenticating_method_id: str = "",
    has_pending_prompt: bool = False,
) -> dict[str, Any]:
    resolved_methods = methods if methods is not None else parse_auth_methods([], spec)
    default_var = default_env_var_for_agent(spec.id)
    if not default_var:
        for method in resolved_methods:
            if method.env_var:
                default_var = method.env_var
                break
    if not default_var and saved_env:
        default_var = next(iter(saved_env.keys()))
    status = detect_agent_auth_status(
        spec,
        saved_env=saved_env,
        runtime_status=runtime_status,
    )
    return {
        "agentId": spec.id,
        "agentName": spec.name,
        "required": required,
        "reason": reason,
        "methods": [m.to_ui_dict() for m in resolved_methods],
        "envVar": default_var,
        "hasSavedKey": bool(saved_env),
        "savedEnvVars": list(saved_env.keys()),
        "authenticatingMethodId": authenticating_method_id,
        "hasPendingPrompt": has_pending_prompt,
        **status.to_ui_dict(),
    }


def is_auth_required_error(exc: Exception) -> bool:
    """Return True if an exception indicates ACP authentication is required."""
    if isinstance(exc, JsonRpcError):
        if exc.code == AUTH_REQUIRED_ERROR_CODE:
            return True
        msg = exc.message.lower()
        return any(
            token in msg
            for token in ("authentication required", "not authenticated", "unauthenticated", "login required")
        )
    msg = str(exc).lower()
    return any(
        token in msg
        for token in ("authentication required", "not authenticated", "login required", "api key")
    )


def default_env_var_for_agent(agent_id: str) -> str:
    hint = BUILTIN_AGENT_AUTH_HINTS.get(agent_id) or {}
    return str(hint.get("env_var", ""))


def parse_auth_methods(
    raw_methods: list[dict[str, Any]] | None,
    spec: AgentSpec,
) -> list[AuthMethodInfo]:
    """Normalize ACP initialize authMethods and append safe fallback options."""
    methods: list[AuthMethodInfo] = []
    seen_ids: set[str] = set()

    hint = BUILTIN_AGENT_AUTH_HINTS.get(spec.id) or {}
    effective_raw = raw_methods if raw_methods else list(hint.get("default_methods") or [])

    for item in effective_raw:
        if not isinstance(item, dict):
            continue
        method_id = str(item.get("id", "")).strip()
        if not method_id or method_id in seen_ids:
            continue
        name = str(item.get("name", method_id)).strip() or method_id
        description = str(item.get("description", "")).strip()
        raw_type = str(item.get("type", "")).strip().lower()
        meta = item.get("_meta") if isinstance(item.get("_meta"), dict) else {}
        terminal_meta = meta.get("terminal-auth") if isinstance(meta.get("terminal-auth"), dict) else None

        if raw_type == "terminal" or method_id == "terminal-auth" or terminal_meta is not None:
            cmd = ""
            args: list[str] = []
            if terminal_meta is not None:
                cmd = str(terminal_meta.get("command", "")).strip()
                args = [str(a) for a in (terminal_meta.get("args") or [])]
            else:
                cmd = str(item.get("command", "")).strip() or spec.command
                args = [str(a) for a in (item.get("args") or [])]
            methods.append(
                AuthMethodInfo(
                    id=method_id,
                    name=name,
                    description=description,
                    auth_type="terminal",
                    command=cmd,
                    args=args,
                )
            )
        elif raw_type in {"env_var", "env"} or item.get("varName") or item.get("envVar"):
            env_var = str(item.get("varName") or item.get("envVar") or default_env_var_for_agent(spec.id)).strip()
            methods.append(
                AuthMethodInfo(
                    id=method_id,
                    name=name,
                    description=description,
                    auth_type="env_var",
                    env_var=env_var,
                )
            )
        else:
            methods.append(
                AuthMethodInfo(
                    id=method_id,
                    name=name,
                    description=description,
                    auth_type="agent",
                )
            )
        seen_ids.add(method_id)

    # Ensure a terminal login fallback is offered when the agent has a known CLI login command.
    has_terminal = any(m.auth_type == "terminal" for m in methods)
    term_cmd = list(hint.get("terminal_command") or [])
    if not has_terminal and term_cmd:
        term_desc = str(
            hint.get("terminal_description")
            or "Open an interactive terminal window to complete CLI sign-in."
        )
        methods.append(
            AuthMethodInfo(
                id="local_terminal_login",
                name=f"Terminal Login ({' '.join(term_cmd)})",
                description=term_desc,
                auth_type="terminal",
                command=term_cmd[0],
                args=term_cmd[1:],
            )
        )
    return methods


def resolve_terminal_login_argv(
    method: AuthMethodInfo,
    spec: AgentSpec,
    *,
    user_files_dir: Path | None = None,
) -> list[str]:
    """Resolve the executable argv for an interactive terminal login method."""
    cmd = method.command or spec.command
    args = list(method.args)
    effective_path = get_effective_path(user_files_dir=user_files_dir)
    resolved = shutil.which(cmd, path=effective_path)
    return [resolved or cmd, *args]


def launch_terminal_login(
    argv: list[str],
    *,
    env: dict[str, str] | None = None,
    cwd: str | None = None,
    user_files_dir: Path | None = None,
) -> tuple[bool, str]:
    """Launch an interactive OS terminal running the agent's login CLI command."""
    if not argv:
        return (False, "Empty login command")
    cmdline = " ".join(shlex.quote(part) for part in argv)
    merged_env = build_subprocess_env(env, user_files_dir=user_files_dir)
    path_export = f"export PATH={shlex.quote(merged_env['PATH'])}"
    cd_prefix = f"cd {shlex.quote(cwd)} && " if cwd else ""
    shell_script = f"{path_export}; {cd_prefix}{cmdline}"

    try:
        if sys.platform == "darwin":
            escaped = shell_script.replace("\\", "\\\\").replace('"', '\\"')
            apple_script = (
                'tell application "Terminal"\n'
                "  activate\n"
                f'  do script "{escaped}"\n'
                "end tell"
            )
            subprocess.Popen(
                ["osascript", "-e", apple_script],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return (True, cmdline)

        if os.name == "nt":
            subprocess.Popen(
                ["cmd", "/c", "start", "cmd", "/k", subprocess.list2cmdline(argv)],
                cwd=cwd,
                env=merged_env,
            )
            return (True, cmdline)

        for term_bin, flag in (
            ("x-terminal-emulator", "-e"),
            ("gnome-terminal", "--"),
            ("konsole", "-e"),
            ("xterm", "-e"),
        ):
            found = shutil.which(term_bin)
            if found:
                subprocess.Popen(
                    [found, flag, "sh", "-lc", f"{shell_script}; exec sh"],
                    cwd=cwd,
                    env=merged_env,
                )
                return (True, cmdline)
        return (False, cmdline)
    except OSError as exc:
        return (False, str(exc))


class AgentCredentialsStore:
    """Stores per-agent API keys / env overrides privately in user_files/agent_credentials.json."""

    def __init__(self, path: Path) -> None:
        self._path = path

    @property
    def path(self) -> Path:
        return self._path

    def _read_all(self) -> dict[str, dict[str, str]]:
        if not self._path.is_file():
            return {}
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except Exception:
            return {}
        if not isinstance(raw, dict):
            return {}
        out: dict[str, dict[str, str]] = {}
        for agent_id, mapping in raw.items():
            if isinstance(mapping, dict):
                cleaned = {
                    str(k).strip(): str(v)
                    for k, v in mapping.items()
                    if str(k).strip() and str(v)
                }
                if cleaned:
                    out[str(agent_id)] = cleaned
        return out

    def _write_all(self, data: dict[str, dict[str, str]]) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        if os.name != "nt":
            try:
                os.chmod(self._path, 0o600)
            except OSError:
                pass

    def get_env_for_agent(self, agent_id: str) -> dict[str, str]:
        return dict(self._read_all().get(agent_id) or {})

    def set_env_var(self, agent_id: str, env_var: str, value: str) -> None:
        key = env_var.strip()
        if not agent_id or not key:
            return
        all_data = self._read_all()
        agent_map = dict(all_data.get(agent_id) or {})
        cleaned_val = value.strip()
        if cleaned_val:
            agent_map[key] = cleaned_val
            all_data[agent_id] = agent_map
        else:
            agent_map.pop(key, None)
            if agent_map:
                all_data[agent_id] = agent_map
            else:
                all_data.pop(agent_id, None)
        self._write_all(all_data)

    def clear_agent(self, agent_id: str) -> None:
        all_data = self._read_all()
        if agent_id in all_data:
            all_data.pop(agent_id, None)
            self._write_all(all_data)
