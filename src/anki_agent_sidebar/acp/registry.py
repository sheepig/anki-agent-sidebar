"""Built-in popular ACP agent catalog and official ACP Registry parser."""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from ..config import USER_FILES_DIR
from .node_runtime import (
    managed_runtime_bin_dirs,
    node_platform_spec,
    rewrite_npm_global_install_argv,
)

_CACHED_EFFECTIVE_PATHS: dict[Path, str] = {}


@dataclass(slots=True)
class AgentSpec:
    id: str
    name: str
    description: str
    command: str
    args: list[str] = field(default_factory=list)
    env: dict[str, str] = field(default_factory=dict)
    distribution: str = "command"
    source: str = "builtin"
    version: str = ""
    install_command: list[str] = field(default_factory=list)
    install_url: str = ""
    min_node_major: int = 0


BUILTIN_AGENTS: tuple[AgentSpec, ...] = (
    AgentSpec(
        id="claude-code",
        name="Claude Code (ACP)",
        description="Anthropic Claude Code via official @agentclientprotocol/claude-agent-acp adapter.",
        command="npx",
        args=["-y", "@agentclientprotocol/claude-agent-acp"],
        distribution="npx",
        install_url="https://nodejs.org/",
    ),
    AgentSpec(
        id="codex",
        name="OpenAI Codex (ACP)",
        description="OpenAI Codex CLI via official @agentclientprotocol/codex-acp adapter.",
        command="npx",
        args=["-y", "@agentclientprotocol/codex-acp"],
        distribution="npx",
        install_url="https://nodejs.org/",
    ),
    AgentSpec(
        id="gemini-cli",
        name="Gemini CLI",
        description="Google Gemini CLI running in native --acp mode.",
        command="npx",
        args=["-y", "@google/gemini-cli", "--acp"],
        distribution="npx",
        install_url="https://nodejs.org/",
    ),
    AgentSpec(
        id="antigravity",
        name="Antigravity (agy)",
        description="Google Antigravity CLI running in native ACP mode (agy acp).",
        command="agy",
        args=["acp"],
        distribution="command",
        install_url="https://antigravity.google/docs/getting-started",
    ),
    AgentSpec(
        id="deepseek-harness",
        name="DeepSeek Harness (dsh)",
        description="DeepSeek Harness (dsh) running in native ACP profile.",
        command="dsh",
        args=["--profile", "acp"],
        distribution="command",
        install_command=["npm", "install", "-g", "@deepseek-ai/dsh"],
        install_url="https://github.com/deepseek-ai/deepseek-harness",
        min_node_major=24,
    ),
    AgentSpec(
        id="opencode",
        name="OpenCode",
        description="Open-source coding agent speaking native ACP (opencode acp).",
        command="opencode",
        args=["acp"],
        distribution="command",
        install_command=["npm", "install", "-g", "@opencode/cli"],
        install_url="https://opencode.ai/",
    ),
    AgentSpec(
        id="copilot",
        name="GitHub Copilot CLI",
        description="GitHub Copilot CLI running in ACP stdio mode.",
        command="copilot",
        args=["--acp", "--stdio"],
        distribution="command",
        install_command=["npm", "install", "-g", "@github/copilot"],
        install_url="https://docs.github.com/en/copilot/how-tos/using-copilot-cli/installing-github-copilot-cli",
    ),
    AgentSpec(
        id="cursor-agent",
        name="Cursor Agent",
        description="Cursor CLI agent via native ACP subcommand.",
        command="cursor-agent",
        args=["acp"],
        distribution="command",
        install_url="https://docs.cursor.com/en/cli/overview",
    ),
    AgentSpec(
        id="qwen-code",
        name="Qwen Code",
        description="Alibaba Qwen Code CLI in ACP mode.",
        command="qwen",
        args=["--acp"],
        distribution="command",
        install_command=["npm", "install", "-g", "@qwen-code/qwen-code@latest"],
        install_url="https://github.com/QwenLM/qwen-code",
    ),
    AgentSpec(
        id="kimi",
        name="Kimi CLI",
        description="Moonshot Kimi CLI in native ACP mode.",
        command="kimi",
        args=["acp"],
        distribution="command",
        install_url="https://www.kimi.com/",
    ),
    AgentSpec(
        id="kiro",
        name="Kiro CLI",
        description="AWS Kiro CLI agent in ACP mode.",
        command="kiro-cli-chat",
        args=["acp"],
        distribution="command",
        install_url="https://kiro.dev/",
    ),
    AgentSpec(
        id="goose",
        name="Goose",
        description="Block Goose agent speaking native ACP.",
        command="goose",
        args=["acp"],
        distribution="command",
        install_url="https://github.com/aaif-goose/goose",
    ),
    AgentSpec(
        id="mistral-vibe",
        name="Mistral Vibe",
        description="Mistral Vibe CLI agent via ACP.",
        command="vibe-acp",
        args=[],
        distribution="command",
        install_command=["uv", "tool", "install", "mistral-vibe"],
        install_url="https://github.com/mistralai/mistral-vibe",
    ),
    AgentSpec(
        id="cline",
        name="Cline CLI",
        description="Cline CLI agent via ACP.",
        command="cline",
        args=["--acp"],
        distribution="command",
        install_command=["npm", "install", "-g", "cline"],
        install_url="https://cline.bot/",
    ),
    AgentSpec(
        id="droid",
        name="Factory Droid",
        description="Factory Droid CLI running with ACP output format.",
        command="droid",
        args=["exec", "--output-format", "acp"],
        distribution="command",
        install_url="https://docs.factory.ai/cli/getting-started/quickstart",
    ),
    AgentSpec(
        id="pi",
        name="Pi (ACP)",
        description="Pi coding agent via pi-acp npm adapter.",
        command="npx",
        args=["-y", "--package=pi-acp", "--", "pi-acp"],
        distribution="npx",
        install_url="https://nodejs.org/",
    ),
)


def current_platform_key() -> str:
    sys_name = platform.system().lower()
    machine = platform.machine().lower()

    os_part = {
        "darwin": "darwin",
        "linux": "linux",
        "windows": "windows",
    }.get(sys_name, sys_name)

    arch_part = {
        "arm64": "aarch64",
        "aarch64": "aarch64",
        "x86_64": "x86_64",
        "amd64": "x86_64",
    }.get(machine, machine)
    return f"{os_part}-{arch_part}"


def parse_registry_payload(
    payload: dict[str, Any],
    platform_key: str | None = None,
) -> list[AgentSpec]:
    """Parse official ACP registry.json into launchable AgentSpec entries."""
    target_platform = platform_key or current_platform_key()
    raw_agents = payload.get("agents")
    if not isinstance(raw_agents, list):
        return []

    specs: list[AgentSpec] = []
    for item in raw_agents:
        if not isinstance(item, dict):
            continue
        agent_id = str(item.get("id", "")).strip()
        name = str(item.get("name", agent_id)).strip()
        if not agent_id:
            continue
        description = str(item.get("description", "")).strip()
        version = str(item.get("version", "")).strip()
        dist = item.get("distribution")
        if not isinstance(dist, dict):
            continue

        resolved = _resolve_distribution(dist, target_platform)
        if resolved is None:
            continue
        dist_type, command, args, env = resolved
        specs.append(
            AgentSpec(
                id=agent_id,
                name=name,
                description=description,
                command=command,
                args=args,
                env=env,
                distribution=dist_type,
                source="registry",
                version=version,
            )
        )
    return specs


def _resolve_distribution(
    dist: dict[str, Any],
    platform_key: str,
) -> tuple[str, str, list[str], dict[str, str]] | None:
    if isinstance(dist.get("npx"), dict):
        npx_cfg = dist["npx"]
        pkg = str(npx_cfg.get("package", "")).strip()
        if pkg:
            extra_args = [str(a) for a in (npx_cfg.get("args") or [])]
            env = {str(k): str(v) for k, v in (npx_cfg.get("env") or {}).items()}
            return ("npx", "npx", ["-y", pkg, *extra_args], env)

    if isinstance(dist.get("uvx"), dict):
        uvx_cfg = dist["uvx"]
        pkg = str(uvx_cfg.get("package", "")).strip()
        if pkg:
            extra_args = [str(a) for a in (uvx_cfg.get("args") or [])]
            env = {str(k): str(v) for k, v in (uvx_cfg.get("env") or {}).items()}
            return ("uvx", "uvx", [pkg, *extra_args], env)

    if isinstance(dist.get("binary"), dict):
        target = dist["binary"].get(platform_key)
        if isinstance(target, dict):
            cmd = str(target.get("cmd", "")).strip()
            if cmd:
                extra_args = [str(a) for a in (target.get("args") or [])]
                env = {str(k): str(v) for k, v in (target.get("env") or {}).items()}
                return ("binary", cmd, extra_args, env)

    return None


def merge_agent_catalog(
    registry_agents: list[AgentSpec] | None = None,
    custom_agents: list[dict[str, Any]] | None = None,
) -> list[AgentSpec]:
    """Merge built-in presets, official registry entries, and custom overrides."""
    by_id: dict[str, AgentSpec] = {spec.id: spec for spec in BUILTIN_AGENTS}

    for spec in registry_agents or []:
        by_id[spec.id] = spec

    for raw in custom_agents or []:
        if not isinstance(raw, dict):
            continue
        agent_id = str(raw.get("id", "")).strip()
        command = str(raw.get("command", "")).strip()
        if not agent_id or not command:
            continue
        by_id[agent_id] = AgentSpec(
            id=agent_id,
            name=str(raw.get("name", agent_id)),
            description=str(raw.get("description", "Custom ACP agent")),
            command=command,
            args=[str(a) for a in (raw.get("args") or [])],
            env={str(k): str(v) for k, v in (raw.get("env") or {}).items()},
            distribution="custom",
            source="custom",
            install_command=[str(a) for a in (raw.get("install_command") or [])],
            install_url=str(raw.get("install_url", "")).strip(),
            min_node_major=int(raw.get("min_node_major") or 0),
        )
    return list(by_id.values())


def agent_requires_node(spec: AgentSpec) -> bool:
    """Return True if launching or installing this agent depends on Node.js (node/npm/npx)."""
    cmd_name = Path(spec.command).name.lower()
    if cmd_name in {"npx", "npx.cmd", "node", "node.exe", "npm", "npm.cmd"}:
        return True
    if spec.install_command:
        installer_name = Path(spec.install_command[0]).name.lower()
        if installer_name in {"npm", "npm.cmd", "npx", "npx.cmd"}:
            return True
    return False


def _version_sort_key(name: str) -> tuple[int, ...]:
    cleaned = name.lstrip("vV")
    parts: list[int] = []
    for token in cleaned.split("."):
        digits = "".join(ch for ch in token if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts)


def _discover_nvm_bin_dirs(home: Path) -> list[str]:
    versions_dir = home / ".nvm" / "versions" / "node"
    if not versions_dir.is_dir():
        return []

    found: list[str] = []
    default_alias = home / ".nvm" / "alias" / "default"
    if default_alias.is_file():
        try:
            target = default_alias.read_text(encoding="utf-8").strip()
            if target:
                prefix = target if target.startswith("v") else f"v{target}"
                matches = sorted(
                    (
                        d
                        for d in versions_dir.iterdir()
                        if d.is_dir() and (d.name == target or d.name.startswith(prefix))
                    ),
                    key=lambda p: _version_sort_key(p.name),
                    reverse=True,
                )
                for match in matches:
                    bin_dir = match / "bin"
                    if bin_dir.is_dir():
                        found.append(str(bin_dir))
                        break
        except OSError:
            pass

    try:
        all_versions = sorted(
            (d for d in versions_dir.iterdir() if d.is_dir()),
            key=lambda p: _version_sort_key(p.name),
            reverse=True,
        )
        for ver_dir in all_versions:
            bin_dir = ver_dir / "bin"
            if bin_dir.is_dir():
                bin_str = str(bin_dir)
                if bin_str not in found:
                    found.append(bin_str)
                break
    except OSError:
        pass
    return found


def _discover_common_bin_dirs(home: Path | None = None) -> list[str]:
    """Fast filesystem-only discovery of standard user/homebrew/node/python tool paths."""
    if os.name == "nt":
        return []

    user_home = home or Path.home()
    candidates: list[str] = [
        "/opt/homebrew/bin",
        "/opt/homebrew/sbin",
        "/usr/local/bin",
        "/usr/local/sbin",
        str(user_home / ".local" / "bin"),
        str(user_home / ".volta" / "bin"),
        str(user_home / ".bun" / "bin"),
        str(user_home / ".cargo" / "bin"),
        str(user_home / ".asdf" / "shims"),
        str(user_home / ".mise" / "shims"),
        str(user_home / "Library" / "pnpm"),
        str(user_home / ".npm-global" / "bin"),
        *_discover_nvm_bin_dirs(user_home),
    ]
    return [d for d in candidates if Path(d).is_dir()]


def _probe_login_shell_path(timeout: float = 1.0) -> str:
    """Best-effort one-shot non-interactive login shell PATH lookup for macOS/Linux GUI apps."""
    if os.name == "nt":
        return ""
    shell = os.environ.get("SHELL") or "/bin/zsh"
    if not Path(shell).is_file():
        return ""
    try:
        completed = subprocess.run(
            [shell, "-lc", 'printf "%s" "$PATH"'],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=timeout,
            check=False,
        )
        if completed.returncode == 0:
            return completed.stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""
    return ""


def _merge_path_segments(*path_strings: str) -> str:
    seen: set[str] = set()
    ordered: list[str] = []
    for raw in path_strings:
        if not raw:
            continue
        for entry in raw.split(os.pathsep):
            cleaned = entry.strip()
            if cleaned and cleaned not in seen:
                seen.add(cleaned)
                ordered.append(cleaned)
    return os.pathsep.join(ordered)


def clear_effective_path_cache() -> None:
    _CACHED_EFFECTIVE_PATHS.clear()


def get_effective_path(
    *,
    refresh: bool = False,
    probe_shell: bool = True,
    user_files_dir: Path | None = None,
) -> str:
    """Return a cached PATH augmented with managed runtime + Homebrew/NVM/user bins."""
    target_user_files = (user_files_dir or USER_FILES_DIR).resolve()
    if not refresh and target_user_files in _CACHED_EFFECTIVE_PATHS:
        return _CACHED_EFFECTIVE_PATHS[target_user_files]

    managed_dirs = os.pathsep.join(managed_runtime_bin_dirs(target_user_files))
    current = os.environ.get("PATH", "")
    common_dirs = os.pathsep.join(_discover_common_bin_dirs())
    merged = _merge_path_segments(managed_dirs, current, common_dirs)

    # Only probe login shell when PATH appears stripped (typical macOS GUI launch)
    # and npx is still not found via fast filesystem discovery.
    if probe_shell and os.name != "nt" and shutil.which("npx", path=merged) is None:
        shell_path = _probe_login_shell_path()
        merged = _merge_path_segments(merged, shell_path)

    _CACHED_EFFECTIVE_PATHS[target_user_files] = merged
    return merged


def build_subprocess_env(
    extra_env: dict[str, str] | None = None,
    *,
    user_files_dir: Path | None = None,
) -> dict[str, str]:
    """Build subprocess environment inheriting augmented PATH so shims like `env node` work."""
    merged = os.environ.copy()
    merged["PATH"] = get_effective_path(user_files_dir=user_files_dir)
    if extra_env:
        merged.update(extra_env)
    return merged


def resolve_install_command(
    spec: AgentSpec,
    *,
    path: str | None = None,
    user_files_dir: Path | None = None,
) -> list[str] | None:
    """Return executable install argv if the agent defines one and its installer binary is available."""
    if not spec.install_command:
        return None
    target_user_files = user_files_dir or USER_FILES_DIR
    installer = spec.install_command[0]
    if Path(installer).is_file():
        argv = list(spec.install_command)
    else:
        effective_path = path if path is not None else get_effective_path(user_files_dir=target_user_files)
        resolved = shutil.which(installer, path=effective_path)
        if resolved is None:
            return None
        argv = [resolved, *spec.install_command[1:]]
    return rewrite_npm_global_install_argv(argv, target_user_files)


def can_auto_install_agent(
    spec: AgentSpec,
    *,
    path: str | None = None,
    user_files_dir: Path | None = None,
) -> bool:
    """Return True if the add-on can install this agent automatically (including bootstrapping Node.js)."""
    if resolve_install_command(spec, path=path, user_files_dir=user_files_dir) is not None:
        return True
    if agent_requires_node(spec) and node_platform_spec() is not None:
        return True
    return False


def resolve_launch_command(
    spec: AgentSpec,
    *,
    path: str | None = None,
    user_files_dir: Path | None = None,
) -> tuple[list[str], bool]:
    """Return full argv and whether the executable is resolvable without spawning any agent."""
    if Path(spec.command).is_file():
        return ([spec.command, *spec.args], True)
    effective_path = path if path is not None else get_effective_path(user_files_dir=user_files_dir)
    resolved_bin = shutil.which(spec.command, path=effective_path)
    executable = resolved_bin or spec.command
    return ([executable, *spec.args], resolved_bin is not None)


def fetch_and_cache_registry(registry_url: str, cache_path: Path, timeout: float = 10.0) -> list[AgentSpec]:
    """Fetch official registry.json and persist a local cache under user_files/."""
    req = urllib.request.Request(
        registry_url,
        headers={"User-Agent": "anki-agent-sidebar/0.1.0"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw_bytes = resp.read()
    payload = json.loads(raw_bytes.decode("utf-8"))
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    cache_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return parse_registry_payload(payload)
