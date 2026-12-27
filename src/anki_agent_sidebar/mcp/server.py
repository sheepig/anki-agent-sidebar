"""Pure-Python embedded local Streamable HTTP MCP server for Anki tools."""

from __future__ import annotations

import json
import secrets
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from .tools import ANKI_MCP_TOOLS

ToolExecutor = Callable[[str, dict[str, Any]], tuple[dict[str, Any], bool]]


def _jsonrpc_result(req_id: Any, result: Any) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def _jsonrpc_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


class AnkiMcpServer:
    """Local 127.0.0.1 Streamable HTTP MCP server authenticated with a per-session Bearer token."""

    def __init__(
        self,
        tool_executor: ToolExecutor,
        *,
        is_tool_enabled: Callable[[str], bool] | None = None,
    ) -> None:
        self._tool_executor = tool_executor
        self._is_tool_enabled = is_tool_enabled
        self._token = secrets.token_urlsafe(24)
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self._port = 0

    def _tool_allowed(self, tool_name: str) -> bool:
        if self._is_tool_enabled is None:
            return True
        try:
            return bool(self._is_tool_enabled(tool_name))
        except Exception:
            return True

    @property
    def is_running(self) -> bool:
        return self._server is not None

    @property
    def token(self) -> str:
        return self._token

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._port}/mcp"

    def to_acp_http_spec(self) -> dict[str, Any]:
        return {
            "type": "http",
            "name": "anki",
            "url": self.url,
            "headers": [
                {"name": "Authorization", "value": f"Bearer {self._token}"},
            ],
        }

    def start(self) -> None:
        if self._server is not None:
            return

        mcp_owner = self

        class _Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, format: str, *args: Any) -> None:
                return

            def _is_authorized(self) -> bool:
                auth = self.headers.get("Authorization", "")
                return secrets.compare_digest(auth, f"Bearer {mcp_owner._token}")

            def _send_json(self, status: int, payload: Any) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def _send_empty(self, status: int) -> None:
                self.send_response(status)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_GET(self) -> None:
                if not self._is_authorized():
                    self._send_empty(401)
                    return
                self._send_empty(405)

            def do_DELETE(self) -> None:
                if not self._is_authorized():
                    self._send_empty(401)
                    return
                self._send_empty(200)

            def do_POST(self) -> None:
                if not self._is_authorized():
                    self._send_empty(401)
                    return
                if self.path.split("?", 1)[0] != "/mcp":
                    self._send_empty(404)
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0"))
                except ValueError:
                    length = 0
                raw = self.rfile.read(max(0, length))
                try:
                    msg = json.loads(raw.decode("utf-8"))
                except Exception:
                    self._send_json(400, _jsonrpc_error(None, -32700, "Parse error"))
                    return

                if not isinstance(msg, dict):
                    self._send_json(400, _jsonrpc_error(None, -32600, "Invalid Request"))
                    return

                response = mcp_owner.handle_jsonrpc(msg)
                if response is None:
                    self._send_empty(202)
                    return
                self._send_json(200, response)

        server = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        server.daemon_threads = True
        self._server = server
        self._port = int(server.server_address[1])
        self._thread = threading.Thread(
            target=server.serve_forever,
            name="anki-agent-sidebar-mcp",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        server = self._server
        self._server = None
        if server is not None:
            try:
                server.shutdown()
            except Exception:
                pass
            try:
                server.server_close()
            except Exception:
                pass
        thread = self._thread
        self._thread = None
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)

    def handle_jsonrpc(self, msg: dict[str, Any]) -> dict[str, Any] | None:
        method = str(msg.get("method", ""))
        has_id = "id" in msg
        req_id = msg.get("id")
        params = msg.get("params") if isinstance(msg.get("params"), dict) else {}

        if not has_id:
            # Notifications such as notifications/initialized require no response body.
            return None

        if method == "initialize":
            client_version = str(params.get("protocolVersion") or "2025-03-26")
            return _jsonrpc_result(
                req_id,
                {
                    "protocolVersion": client_version,
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "anki-agent-sidebar", "version": "0.1.0"},
                },
            )

        if method == "ping":
            return _jsonrpc_result(req_id, {})

        if method == "tools/list":
            return _jsonrpc_result(
                req_id,
                {
                    "tools": [
                        tool.to_mcp_dict()
                        for tool in ANKI_MCP_TOOLS
                        if self._tool_allowed(tool.name)
                    ]
                },
            )

        if method == "tools/call":
            tool_name = str(params.get("name", "")).strip()
            raw_args = params.get("arguments")
            arguments = dict(raw_args) if isinstance(raw_args, dict) else {}
            if not tool_name:
                return _jsonrpc_error(req_id, -32602, "Missing tool name")
            if not self._tool_allowed(tool_name):
                result_data: dict[str, Any] = {
                    "error": f"MCP tool '{tool_name}' is disabled in Anki Agent Sidebar settings.",
                    "tool": tool_name,
                    "disabled": True,
                }
                return _jsonrpc_result(
                    req_id,
                    {
                        "content": [
                            {
                                "type": "text",
                                "text": json.dumps(result_data, ensure_ascii=False),
                            }
                        ],
                        "isError": True,
                    },
                )
            try:
                result_data, is_error = self._tool_executor(tool_name, arguments)
            except Exception as exc:
                result_data = {"error": str(exc)}
                is_error = True
            return _jsonrpc_result(
                req_id,
                {
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps(result_data, ensure_ascii=False),
                        }
                    ],
                    "isError": bool(is_error),
                },
            )

        return _jsonrpc_error(req_id, -32601, f"Method not found: {method}")
