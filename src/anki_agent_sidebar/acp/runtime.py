"""Dedicated background asyncio thread and CLI installer runner for ACP subprocesses."""

from __future__ import annotations

import asyncio
import os
import shutil
import threading
import webbrowser
from collections.abc import Callable
from pathlib import Path
from typing import Any

from ..config import USER_FILES_DIR
from .auth import AgentCredentialsStore, detect_agent_auth_status, is_local_gateway_reachable
from .node_runtime import (
    DEFAULT_MIN_NODE_MAJOR,
    DEFAULT_NODE_DIST_BASE_URL,
    detect_node_major_version,
    ensure_managed_node,
    managed_npm_prefix,
)
from .registry import (
    AgentSpec,
    agent_requires_node,
    build_subprocess_env,
    can_auto_install_agent,
    clear_effective_path_cache,
    get_effective_path,
    resolve_install_command,
    resolve_launch_command,
)


INSTALL_PROGRESS_NOTICE_KEYS: dict[str, str] = {
    "node_start": "installNodeStartedNotice",
    "node_ready": "installNodeReadyNotice",
    "agent_start": "installStartedNotice",
}


def extract_session_model_id(payload: dict[str, Any]) -> str:
    """Extract the active model id from ACP session/new or session/update payloads."""
    models = payload.get("models")
    if isinstance(models, dict) and models.get("currentModelId"):
        return str(models["currentModelId"])
    if isinstance(payload.get("configOptions"), list):
        for opt in payload["configOptions"]:
            if isinstance(opt, dict) and opt.get("category") == "model" and opt.get("currentValue"):
                return str(opt["currentValue"])
    return ""


def build_agents_ui_catalog(
    agents: list[AgentSpec],
    *,
    credentials: AgentCredentialsStore,
    runtime_auth_status: dict[str, str],
    installing_agents: set[str],
    user_files_dir: Path | None = None,
) -> tuple[list[dict[str, Any]], list[str]]:
    """Build sidebar agent picker entries and available agent IDs without spawning processes."""
    effective_path = get_effective_path(user_files_dir=user_files_dir)
    gateway_cache: dict[tuple[str, int], bool] = {}

    def _cached_probe(host: str, port: int) -> bool:
        key = (host, port)
        if key not in gateway_cache:
            gateway_cache[key] = is_local_gateway_reachable(host, port)
        return gateway_cache[key]

    agents_ui: list[dict[str, Any]] = []
    available_ids: list[str] = []
    for spec in agents:
        _, available = resolve_launch_command(spec, path=effective_path, user_files_dir=user_files_dir)
        if available:
            available_ids.append(spec.id)
        can_auto_install = can_auto_install_agent(
            spec,
            path=effective_path,
            user_files_dir=user_files_dir,
        )
        saved_env = credentials.get_env_for_agent(spec.id)
        auth_status = detect_agent_auth_status(
            spec,
            saved_env=saved_env,
            runtime_status=runtime_auth_status.get(spec.id),
            gateway_probe=_cached_probe,
        )
        agents_ui.append(
            {
                "id": spec.id,
                "name": spec.name,
                "available": available,
                "source": spec.source,
                "installing": spec.id in installing_agents,
                "canInstall": can_auto_install or bool(spec.install_url),
                "canAutoInstall": can_auto_install,
                "installUrl": spec.install_url,
                "hasSavedKey": bool(saved_env),
                **auth_status.to_ui_dict(),
            }
        )
    return (agents_ui, available_ids)


def open_external_url(url: str) -> None:
    """Open an external URL via Anki's openLink helper or Python's webbrowser fallback."""
    try:
        from aqt.utils import openLink

        openLink(url)
        return
    except Exception:
        pass
    webbrowser.open(url)


class AsyncRuntime:
    """Dedicated daemon thread running an asyncio loop for ACP subprocess I/O."""

    def __init__(self) -> None:
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(
            target=self._run,
            name="anki-agent-sidebar-asyncio",
            daemon=True,
        )
        self._thread.start()

    def _run(self) -> None:
        asyncio.set_event_loop(self._loop)
        self._loop.run_forever()

    def submit(self, coro: Any) -> Any:
        if not self._loop.is_running():
            coro.close()
            return None
        return asyncio.run_coroutine_threadsafe(coro, self._loop)

    def stop(self) -> None:
        if self._loop.is_running():
            async def _cancel_pending() -> None:
                current = asyncio.current_task()
                tasks = [t for t in asyncio.all_tasks() if t is not current and not t.done()]
                for task in tasks:
                    task.cancel()
                if tasks:
                    await asyncio.gather(*tasks, return_exceptions=True)

            try:
                asyncio.run_coroutine_threadsafe(_cancel_pending(), self._loop).result(timeout=1.5)
            except Exception:
                pass
            self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(timeout=2.0)


async def run_install_subprocess(
    argv: list[str],
    *,
    user_files_dir: Path | None = None,
    timeout: float = 300.0,
) -> tuple[bool, str]:
    """Run an agent CLI installation command asynchronously off the Qt main thread."""
    exec_argv = list(argv)
    if os.name == "nt" and exec_argv and exec_argv[0].lower().endswith((".cmd", ".bat")):
        exec_argv = ["cmd.exe", "/c", *exec_argv]
    try:
        proc = await asyncio.create_subprocess_exec(
            *exec_argv,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=build_subprocess_env(user_files_dir=user_files_dir),
        )
        stdout_b, stderr_b = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        if proc.returncode == 0:
            return (True, "")
        raw_err = (stderr_b or stdout_b).decode("utf-8", errors="replace").strip()
        detail = raw_err.splitlines()[-1] if raw_err else f"exit code {proc.returncode}"
        return (False, detail)
    except Exception as exc:
        return (False, str(exc))


def _needs_node_bootstrap(spec: AgentSpec, effective_path: str) -> bool:
    if not agent_requires_node(spec):
        return False
    if spec.install_command and Path(spec.install_command[0]).name.lower() in {"npm", "npm.cmd"}:
        if shutil.which("npm", path=effective_path) is None:
            return True
    if Path(spec.command).name.lower() in {"npx", "npx.cmd", "node", "node.exe", "npm", "npm.cmd"}:
        if shutil.which(spec.command, path=effective_path) is None:
            return True
    if spec.min_node_major > 0:
        detected = detect_node_major_version(effective_path)
        if detected is None or detected < spec.min_node_major:
            return True
    return False


async def install_agent_workflow(
    spec: AgentSpec,
    *,
    user_files_dir: Path | None = None,
    on_progress: Callable[[str], None] | None = None,
    dist_base_url: str = DEFAULT_NODE_DIST_BASE_URL,
    timeout: float = 300.0,
) -> tuple[bool, str]:
    """Install an ACP agent, automatically bootstrapping portable Node.js when missing or outdated."""
    target_user_files = user_files_dir or USER_FILES_DIR
    effective_path = get_effective_path(user_files_dir=target_user_files)

    if _needs_node_bootstrap(spec, effective_path):
        if on_progress is not None:
            on_progress("node_start")
        try:
            target_major = max(spec.min_node_major, DEFAULT_MIN_NODE_MAJOR)
            await asyncio.to_thread(
                ensure_managed_node,
                target_user_files,
                min_major=target_major,
                dist_base_url=dist_base_url,
            )
        except Exception as exc:
            return (False, str(exc))
        clear_effective_path_cache()
        effective_path = get_effective_path(refresh=True, user_files_dir=target_user_files)
        if on_progress is not None:
            on_progress("node_ready")

    install_argv = resolve_install_command(
        spec,
        path=effective_path,
        user_files_dir=target_user_files,
    )
    if install_argv is None:
        _, available = resolve_launch_command(
            spec,
            path=effective_path,
            user_files_dir=target_user_files,
        )
        if available:
            return (True, "")
        return (False, f"No installer command available for {spec.name}")

    if any(arg == "--prefix" for arg in install_argv):
        managed_npm_prefix(target_user_files).mkdir(parents=True, exist_ok=True)
    if on_progress is not None:
        on_progress("agent_start")
    return await run_install_subprocess(
        install_argv,
        user_files_dir=target_user_files,
        timeout=timeout,
    )
