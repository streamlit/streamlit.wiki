"""Probe how large a Cookie header Streamlit's own server accepts.

Sends raw HTTP/1.1 requests to a running ``streamlit run`` server:

- a plain GET of ``/_stcore/health`` (HTTP path: httptools/h11), and
- a WebSocket upgrade of ``/_stcore/stream`` (WS path: uvicorn's ws="auto"
  protocol, which re-parses the handshake with ``websockets.http11``),

each with a single Cookie header line of increasing size, and prints the
response status line.

Usage: ``uv run python work-tmp/bug-14290/probe_ws_cookie_limit.py <port>``
"""

from __future__ import annotations

import base64
import os
import socket
import sys


def _cookie_header(total_bytes: int) -> str:
    # Mimic chunked auth cookies: ~4 KB name=value pairs joined by "; ".
    parts: list[str] = []
    size = 0
    i = 0
    while size < total_bytes:
        name = "_streamlit_user" if i == 0 else f"_streamlit_user_{i}"
        value_len = min(4000, max(1, total_bytes - size - len(name) - 3))
        value = "x" * value_len
        parts.append(f"{name}={value}")
        size = len("; ".join(parts))
        i += 1
    return "; ".join(parts)[:total_bytes]


def _send(port: int, request: bytes) -> str:
    with socket.create_connection(("127.0.0.1", port), timeout=5) as sock:
        sock.sendall(request)
        data = b""
        try:
            while b"\r\n" not in data:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                data += chunk
        except TimeoutError:
            return "<timeout>"
    return data.split(b"\r\n", 1)[0].decode("latin-1") or "<connection closed>"


def main() -> None:
    port = int(sys.argv[1])
    for size in (4000, 8000, 8180, 8200, 12000, 16000, 21500, 33000, 70000):
        cookie = _cookie_header(size)
        http_req = (
            f"GET /_stcore/health HTTP/1.1\r\nHost: localhost:{port}\r\n"
            f"Cookie: {cookie}\r\nConnection: close\r\n\r\n"
        ).encode("latin-1")
        key = base64.b64encode(os.urandom(16)).decode()
        ws_req = (
            f"GET /_stcore/stream HTTP/1.1\r\nHost: localhost:{port}\r\n"
            f"Origin: http://localhost:{port}\r\n"
            "Upgrade: websocket\r\nConnection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n"
            "Sec-WebSocket-Protocol: streamlit\r\n"
            f"Cookie: {cookie}\r\n\r\n"
        ).encode("latin-1")
        line_len = len(f"Cookie: {cookie}")
        print(
            f"Cookie line {line_len:>6} B | HTTP GET: {_send(port, http_req):<40} "
            f"| WS upgrade: {_send(port, ws_req)}"
        )


if __name__ == "__main__":
    main()
