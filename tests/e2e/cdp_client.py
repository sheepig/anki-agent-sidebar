"""Minimal RFC 6455 WebSocket + Chrome DevTools Protocol (CDP) client for QtWebEngine."""

from __future__ import annotations

import base64
import json
import os
import socket
import struct
import time
import urllib.parse
import urllib.request
from typing import Any


def list_cdp_targets(port: int) -> list[dict[str, Any]]:
    url = f"http://127.0.0.1:{port}/json/list"
    with urllib.request.urlopen(url, timeout=2.0) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    return [item for item in data if isinstance(item, dict) and item.get("webSocketDebuggerUrl")]


class CdpPage:
    """Direct CDP WebSocket session to a single QtWebEngine page target."""

    def __init__(self, ws_url: str, *, timeout: float = 10.0) -> None:
        parsed = urllib.parse.urlparse(ws_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or 80
        path = parsed.path or "/"
        if parsed.query:
            path = f"{path}?{parsed.query}"

        self._sock = socket.create_connection((host, port), timeout=timeout)
        self._sock.settimeout(timeout)
        self._buf = bytearray()
        self._next_id = 0

        ws_key = base64.b64encode(os.urandom(16)).decode("ascii")
        handshake = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {host}:{port}\r\n"
            f"Upgrade: websocket\r\n"
            f"Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {ws_key}\r\n"
            f"Sec-WebSocket-Version: 13\r\n"
            f"\r\n"
        ).encode("ascii")
        self._sock.sendall(handshake)

        header = self._read_until(b"\r\n\r\n")
        if b"101 " not in header.split(b"\r\n", 1)[0]:
            self.close()
            raise RuntimeError(f"WebSocket handshake failed: {header!r}")

    def close(self) -> None:
        try:
            self._sock.close()
        except OSError:
            pass

    def __enter__(self) -> CdpPage:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def call(self, method: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        self._next_id += 1
        req_id = self._next_id
        payload = {"id": req_id, "method": method, "params": params or {}}
        self._send_text(json.dumps(payload, ensure_ascii=False))

        while True:
            raw = self._recv_text()
            msg = json.loads(raw)
            if msg.get("id") == req_id:
                if "error" in msg:
                    raise RuntimeError(f"CDP error in {method}: {msg['error']}")
                return dict(msg.get("result") or {})

    def eval_js(self, expression: str) -> Any:
        res = self.call(
            "Runtime.evaluate",
            {
                "expression": expression,
                "returnByValue": True,
                "awaitPromise": True,
            },
        )
        if "exceptionDetails" in res:
            raise RuntimeError(f"JS exception: {res['exceptionDetails']}")
        return res.get("result", {}).get("value")

    def has_selector(self, selector: str) -> bool:
        return bool(self.eval_js(f"Boolean(document.querySelector({json.dumps(selector)}))"))

    def text_of(self, selector: str) -> str:
        val = self.eval_js(
            f"(() => {{ const el = document.querySelector({json.dumps(selector)}); return el ? el.textContent : ''; }})()"
        )
        return str(val or "")

    def texts_of(self, selector: str) -> list[str]:
        val = self.eval_js(
            f"Array.from(document.querySelectorAll({json.dumps(selector)})).map(el => el.textContent || '')"
        )
        return [str(v) for v in (val or [])]

    def click(self, selector: str) -> None:
        ok = self.eval_js(
            f"(() => {{ const el = document.querySelector({json.dumps(selector)}); if (!el) return false; el.click(); return true; }})()"
        )
        if not ok:
            raise AssertionError(f"Element not found for click: {selector}")

    def fill(self, selector: str, value: str) -> None:
        ok = self.eval_js(
            f"(() => {{ const el = document.querySelector({json.dumps(selector)}); if (!el) return false; "
            f"el.value = {json.dumps(value)}; el.dispatchEvent(new Event('input', {{bubbles: true}})); return true; }})()"
        )
        if not ok:
            raise AssertionError(f"Element not found for fill: {selector}")

    def select_option(self, selector: str, value: str) -> None:
        ok = self.eval_js(
            f"(() => {{ const el = document.querySelector({json.dumps(selector)}); if (!el) return false; "
            f"el.value = {json.dumps(value)}; el.dispatchEvent(new Event('change', {{bubbles: true}})); return true; }})()"
        )
        if not ok:
            raise AssertionError(f"Element not found for select_option: {selector}")

    def _read_exact(self, n: int) -> bytes:
        while len(self._buf) < n:
            chunk = self._sock.recv(65536)
            if not chunk:
                raise ConnectionError("CDP WebSocket closed unexpectedly")
            self._buf.extend(chunk)
        out = bytes(self._buf[:n])
        del self._buf[:n]
        return out

    def _read_until(self, marker: bytes) -> bytes:
        while True:
            idx = self._buf.find(marker)
            if idx != -1:
                end = idx + len(marker)
                out = bytes(self._buf[:end])
                del self._buf[:end]
                return out
            chunk = self._sock.recv(4096)
            if not chunk:
                raise ConnectionError("CDP WebSocket closed during handshake")
            self._buf.extend(chunk)

    def _send_frame(self, opcode: int, data: bytes) -> None:
        mask = os.urandom(4)
        length = len(data)
        header = bytearray([0x80 | opcode])
        if length < 126:
            header.append(0x80 | length)
        elif length < 65536:
            header.append(0x80 | 126)
            header.extend(struct.pack("!H", length))
        else:
            header.append(0x80 | 127)
            header.extend(struct.pack("!Q", length))
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        self._sock.sendall(bytes(header) + mask + masked)

    def _send_text(self, text: str) -> None:
        self._send_frame(0x1, text.encode("utf-8"))

    def _recv_text(self) -> str:
        fragments: list[bytes] = []
        while True:
            b1, b2 = self._read_exact(2)
            fin = bool(b1 & 0x80)
            opcode = b1 & 0x0F
            masked = bool(b2 & 0x80)
            length = b2 & 0x7F
            if length == 126:
                (length,) = struct.unpack("!H", self._read_exact(2))
            elif length == 127:
                (length,) = struct.unpack("!Q", self._read_exact(8))
            mask = self._read_exact(4) if masked else b""
            payload = self._read_exact(length)
            if masked:
                payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))

            if opcode == 0x9:  # ping -> pong
                self._send_frame(0xA, payload)
                continue
            if opcode == 0x8:  # close
                raise ConnectionError("CDP WebSocket received close frame")
            if opcode in (0x1, 0x0):
                fragments.append(payload)
                if fin:
                    return b"".join(fragments).decode("utf-8")


def wait_for_target_with_selector(
    port: int,
    selector: str,
    *,
    timeout: float = 25.0,
) -> CdpPage:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            targets = list_cdp_targets(port)
        except Exception:
            time.sleep(0.25)
            continue
        for target in targets:
            ws_url = target.get("webSocketDebuggerUrl")
            if not ws_url:
                continue
            try:
                page = CdpPage(ws_url, timeout=3.0)
                if page.has_selector(selector):
                    return page
                page.close()
            except Exception:
                continue
        time.sleep(0.25)
    raise AssertionError(f"Timed out waiting for Anki WebView containing selector {selector!r}")


def wait_until(predicate: Any, *, timeout: float = 15.0, interval: float = 0.2, description: str = "") -> Any:
    deadline = time.monotonic() + timeout
    last_val: Any = None
    while time.monotonic() < deadline:
        last_val = predicate()
        if last_val:
            return last_val
        time.sleep(interval)
    raise AssertionError(f"Condition timed out ({description}), last value: {last_val!r}")
