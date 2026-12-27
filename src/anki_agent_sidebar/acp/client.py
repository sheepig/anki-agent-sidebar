"""Async pure-Python JSON-RPC 2.0 stdio client for ACP agents."""

from __future__ import annotations

import asyncio
from collections import deque
import contextlib
import os
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from .protocol import (
    ACP_PROTOCOL_VERSION,
    JsonRpcError,
    SessionUpdate,
    build_error_response,
    build_notification,
    build_request,
    build_response,
    decode_message,
    encode_message,
    parse_session_update,
)
from .registry import build_subprocess_env

UpdateHandler = Callable[[SessionUpdate], None]
PermissionHandler = Callable[[dict[str, Any]], Awaitable[dict[str, Any]]]

STREAM_READER_LIMIT = 10 * 1024 * 1024  # 10 MiB per JSON-RPC line


class AcpClientError(RuntimeError):
    """Raised when the ACP transport or agent subprocess fails."""


class AcpClient:
    """Manages one ACP agent subprocess over JSON-RPC 2.0 stdio."""

    def __init__(
        self,
        command: list[str],
        *,
        env: dict[str, str] | None = None,
        cwd: str | None = None,
        user_files_dir: Path | None = None,
        on_update: UpdateHandler | None = None,
        on_permission_request: PermissionHandler | None = None,
    ) -> None:
        self._command = command
        self._env = env or {}
        self._cwd = cwd
        self._user_files_dir = user_files_dir
        self._on_update = on_update
        self._on_permission_request = on_permission_request

        self._process: asyncio.subprocess.Process | None = None
        self._reader_task: asyncio.Task[None] | None = None
        self._stderr_task: asyncio.Task[None] | None = None
        self._stderr_tail: deque[str] = deque(maxlen=20)
        self._bg_tasks: set[asyncio.Task[None]] = set()
        self._next_id = 0
        self._pending: dict[int | str, asyncio.Future[Any]] = {}
        self.agent_capabilities: dict[str, Any] = {}
        self.agent_info: dict[str, Any] = {}
        self.auth_methods: list[dict[str, Any]] = []

    @property
    def is_running(self) -> bool:
        return self._process is not None and self._process.returncode is None

    @property
    def supports_system_prompt(self) -> bool:
        """Return True if the agent advertised ACP sessionCapabilities.systemPrompt."""
        session_caps = self.agent_capabilities.get("sessionCapabilities")
        if not isinstance(session_caps, dict):
            return False
        sp = session_caps.get("systemPrompt")
        return sp is True or isinstance(sp, dict)

    @property
    def supports_audio_input(self) -> bool:
        """Return True if the agent advertised ACP promptCapabilities.audio."""
        prompt_caps = self.agent_capabilities.get("promptCapabilities")
        if not isinstance(prompt_caps, dict):
            return False
        return prompt_caps.get("audio") is True

    @property
    def supports_image_input(self) -> bool:
        """Return True if the agent advertised ACP promptCapabilities.image."""
        prompt_caps = self.agent_capabilities.get("promptCapabilities")
        if not isinstance(prompt_caps, dict):
            return False
        return prompt_caps.get("image") is True

    @property
    def prompt_capabilities(self) -> dict[str, bool]:
        return {
            "audioInput": self.supports_audio_input,
            "imageInput": self.supports_image_input,
        }

    async def start(self) -> None:
        if self.is_running:
            return
        self._stderr_tail.clear()
        merged_env = build_subprocess_env(self._env, user_files_dir=self._user_files_dir)
        self._process = await asyncio.create_subprocess_exec(
            *self._command,
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=self._cwd,
            env=merged_env,
            limit=STREAM_READER_LIMIT,
        )
        self._reader_task = asyncio.create_task(self._read_loop())
        self._stderr_task = asyncio.create_task(self._drain_stderr())

    async def close(self) -> None:
        bg_tasks = list(self._bg_tasks)
        self._bg_tasks.clear()
        for task in bg_tasks:
            task.cancel()
        if bg_tasks:
            await asyncio.gather(*bg_tasks, return_exceptions=True)

        if self._reader_task is not None:
            self._reader_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._reader_task
            self._reader_task = None

        if self._stderr_task is not None:
            self._stderr_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._stderr_task
            self._stderr_task = None

        if self._process is not None:
            if self._process.returncode is None:
                self._process.terminate()
                try:
                    await asyncio.wait_for(self._process.wait(), timeout=3.0)
                except TimeoutError:
                    self._process.kill()
                    await self._process.wait()
            self._process = None

        for future in self._pending.values():
            if not future.done():
                future.set_exception(AcpClientError("ACP client closed"))
        self._pending.clear()

    async def initialize(
        self,
        *,
        client_name: str = "anki-agent-sidebar",
        client_version: str = "0.1.0",
        allow_fs_read: bool = False,
        allow_fs_write: bool = False,
        allow_terminal: bool = False,
    ) -> dict[str, Any]:
        result = await self.request(
            "initialize",
            {
                "protocolVersion": ACP_PROTOCOL_VERSION,
                "clientCapabilities": {
                    "fs": {
                        "readTextFile": allow_fs_read,
                        "writeTextFile": allow_fs_write,
                    },
                    "terminal": allow_terminal,
                    "_meta": {
                        "terminal-auth": True,
                    },
                },
                "clientInfo": {
                    "name": client_name,
                    "version": client_version,
                },
            },
        )
        self.agent_capabilities = dict(result.get("agentCapabilities") or {})
        self.agent_info = dict(result.get("agentInfo") or {})
        raw_auth = result.get("authMethods")
        self.auth_methods = [dict(item) for item in raw_auth if isinstance(item, dict)] if isinstance(raw_auth, list) else []
        return result

    async def authenticate(self, method_id: str, *, timeout: float = 300.0) -> dict[str, Any]:
        result = await self.request("authenticate", {"methodId": method_id}, timeout=timeout)
        return dict(result) if isinstance(result, dict) else {}

    async def new_session(
        self,
        *,
        cwd: str,
        mcp_servers: list[dict[str, Any]] | None = None,
        system_prompt: dict[str, Any] | None = None,
    ) -> str:
        result = await self.new_session_info(
            cwd=cwd,
            mcp_servers=mcp_servers,
            system_prompt=system_prompt,
        )
        return str(result["sessionId"])

    async def new_session_info(
        self,
        *,
        cwd: str,
        mcp_servers: list[dict[str, Any]] | None = None,
        system_prompt: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {
            "cwd": cwd,
            "mcpServers": mcp_servers or [],
        }
        if system_prompt and self.supports_system_prompt:
            params["systemPrompt"] = system_prompt
        result = await self.request("session/new", params)
        return dict(result)

    async def prompt(
        self,
        session_id: str,
        prompt_blocks: list[dict[str, Any]],
    ) -> dict[str, Any]:
        return await self.request(
            "session/prompt",
            {
                "sessionId": session_id,
                "prompt": prompt_blocks,
            },
        )

    async def cancel_session(self, session_id: str) -> None:
        await self.notify("session/cancel", {"sessionId": session_id})

    async def set_mode(self, session_id: str, mode_id: str) -> dict[str, Any]:
        return await self.request(
            "session/set_mode",
            {
                "sessionId": session_id,
                "modeId": mode_id,
            },
        )

    async def set_config_option(
        self,
        session_id: str,
        config_id: str,
        value: str,
    ) -> dict[str, Any]:
        result = await self.request(
            "session/set_config_option",
            {
                "sessionId": session_id,
                "configId": config_id,
                "value": value,
            },
        )
        return dict(result) if isinstance(result, dict) else {}

    async def set_model(self, session_id: str, model_id: str) -> dict[str, Any]:
        result = await self.request(
            "session/set_model",
            {
                "sessionId": session_id,
                "modelId": model_id,
            },
        )
        return dict(result) if isinstance(result, dict) else {}

    async def request(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        timeout: float = 120.0,
    ) -> Any:
        if not self.is_running or self._process is None or self._process.stdin is None:
            raise AcpClientError("ACP subprocess is not running")

        self._next_id += 1
        req_id = self._next_id
        loop = asyncio.get_running_loop()
        future: asyncio.Future[Any] = loop.create_future()
        self._pending[req_id] = future

        payload = build_request(req_id, method, params)
        self._process.stdin.write(encode_message(payload))
        await self._process.stdin.drain()

        try:
            return await asyncio.wait_for(future, timeout=timeout)
        finally:
            self._pending.pop(req_id, None)

    async def notify(self, method: str, params: dict[str, Any] | None = None) -> None:
        if not self.is_running or self._process is None or self._process.stdin is None:
            raise AcpClientError("ACP subprocess is not running")
        payload = build_notification(method, params)
        self._process.stdin.write(encode_message(payload))
        await self._process.stdin.drain()

    async def _send_raw(self, payload: dict[str, Any]) -> None:
        if self._process is None or self._process.stdin is None:
            return
        self._process.stdin.write(encode_message(payload))
        await self._process.stdin.drain()

    async def _drain_stderr(self) -> None:
        if self._process is None or self._process.stderr is None:
            return
        try:
            while True:
                line = await self._process.stderr.readline()
                if not line:
                    break
                text = line.decode("utf-8", errors="replace").strip()
                if text:
                    self._stderr_tail.append(text)
        except Exception:
            pass

    async def _read_loop(self) -> None:
        assert self._process is not None and self._process.stdout is not None
        read_error: str | None = None
        try:
            while True:
                line = await self._process.stdout.readline()
                if not line:
                    break
                stripped = line.strip()
                if not stripped:
                    continue
                try:
                    msg = decode_message(stripped)
                except Exception:
                    continue
                await self._dispatch_incoming(msg)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            read_error = str(exc)
        finally:
            detail = read_error or (self._stderr_tail[-1] if self._stderr_tail else "")
            err_msg = (
                f"ACP subprocess exited unexpectedly: {detail}"
                if detail
                else "ACP subprocess exited unexpectedly"
            )
            for future in self._pending.values():
                if not future.done():
                    future.set_exception(AcpClientError(err_msg))
            self._pending.clear()

    async def _dispatch_incoming(self, msg: dict[str, Any]) -> None:
        has_id = "id" in msg
        method = msg.get("method")

        if has_id and method is None:
            req_id = msg["id"]
            future = self._pending.get(req_id)
            if future is None or future.done():
                return
            if "error" in msg:
                err = msg["error"]
                future.set_exception(
                    JsonRpcError(
                        code=int(err.get("code", -32000)),
                        message=str(err.get("message", "Unknown ACP error")),
                        data=err.get("data"),
                    )
                )
            else:
                future.set_result(msg.get("result"))
            return

        if method == "session/update" and not has_id:
            if self._on_update is not None:
                self._on_update(parse_session_update(dict(msg.get("params") or {})))
            return

        if has_id and method == "session/request_permission":
            task = asyncio.create_task(
                self._handle_permission_request(msg["id"], dict(msg.get("params") or {}))
            )
            self._bg_tasks.add(task)
            task.add_done_callback(self._bg_tasks.discard)
            return

        if has_id and method is not None:
            await self._send_raw(
                build_error_response(msg["id"], -32601, f"Unsupported client method: {method}")
            )

    async def _handle_permission_request(self, req_id: int | str, params: dict[str, Any]) -> None:
        if self._on_permission_request is None:
            outcome = {"outcome": {"outcome": "cancelled"}}
            await self._send_raw(build_response(req_id, outcome))
            return
        try:
            result = await self._on_permission_request(params)
            await self._send_raw(build_response(req_id, result))
        except Exception as exc:
            await self._send_raw(build_error_response(req_id, -32000, str(exc)))
