# Copyright (c) Streamlit Inc. (2018-2022) Snowflake Inc. (2022-2026)
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Repro for streamlit/streamlit#14290 on the current checkout.

Drives the real Starlette auth routes (``/oauth2callback``, ``/auth/logout``) and
the real itsdangerous signer through ``TestClient``. Only the authlib token
exchange is mocked (as the unit tests in
``lib/tests/streamlit/web/server/starlette/starlette_auth_routes_test.py`` do).

Scenarios:

A. Identity cookie: login 1 with a large ``groups`` claim (chunked), then login 2
   with a small claim in the same cookie jar. Shows the leftover
   ``_streamlit_user_<n>`` chunks and the Cookie header the server receives.
B. Tokens cookie: login 1 with large tokens (chunked), login 2 with small tokens.
   Shows leftover ``_streamlit_user_tokens_<n>`` chunks.
C. Default config (no ``expose_tokens``): Entra-sized ID + access tokens. Shows
   which tokens are persisted in ``_streamlit_user_tokens``, its size, and the
   "Split cookie" log record level.
D. Control: logout after the orphaned state clears everything.

Run from the repo root: ``uv run python work-tmp/bug-14290/repro_orphaned_chunks.py``
"""

from __future__ import annotations

import json
import logging
import re
import secrets
from typing import TYPE_CHECKING, Any

from starlette.applications import Starlette
from starlette.middleware.sessions import SessionMiddleware
from starlette.responses import JSONResponse, PlainTextResponse
from starlette.routing import Route
from starlette.testclient import TestClient

import streamlit
from streamlit import config
from streamlit.auth_util import get_cookie_with_chunks, get_expose_tokens_config
from streamlit.web.server.starlette import (
    starlette_app_utils,
    starlette_auth_routes,
    starlette_websocket,
)
from streamlit.web.server.starlette.starlette_server_config import (
    TOKENS_COOKIE_NAME,
    USER_COOKIE_NAME,
)

if TYPE_CHECKING:
    from starlette.requests import Request

SECRET = "repro-cookie-secret-0123456789"
config.set_option("server.cookieSecret", SECRET)


class _CaptureHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.records: list[logging.LogRecord] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.records.append(record)


_capture = _CaptureHandler()
_auth_util_logger = logging.getLogger("streamlit.auth_util")
_auth_util_logger.addHandler(_capture)

_next_token: dict[str, Any] = {}


class _DummyOAuthClient:
    async def authorize_access_token(self, request: Any) -> dict[str, Any]:
        return _next_token


starlette_auth_routes._create_oauth_client = lambda provider: (  # type: ignore[assignment]
    _DummyOAuthClient(),
    "/redirect",
)
starlette_auth_routes._get_provider_by_state = lambda request, state: "default"  # type: ignore[assignment]
starlette_auth_routes._get_origin_from_secrets = lambda: "http://testserver"  # type: ignore[assignment]


async def _root(_: Request) -> PlainTextResponse:
    return PlainTextResponse("ok")


async def _echo(request: Request) -> JSONResponse:
    """Report the Cookie header exactly as the server receives it."""
    raw = request.headers.get("cookie", "")
    return JSONResponse(
        {
            "cookie_header_bytes": len(raw.encode("latin-1")),
            "names": list(request.cookies),
        }
    )


def _build_app() -> Starlette:
    app = Starlette(
        routes=[
            *starlette_auth_routes.create_auth_routes(""),
            Route("/", _root, methods=["GET"]),
            Route("/echo", _echo, methods=["GET"]),
        ]
    )
    app.add_middleware(SessionMiddleware, secret_key="session-secret")
    return app


def _jar(client: TestClient) -> dict[str, str]:
    return {c.name: c.value for c in client.cookies.jar if c.value is not None}


def _auth_names(jar: dict[str, str]) -> list[str]:
    return sorted(
        (n for n in jar if n.startswith(USER_COOKIE_NAME)),
        key=lambda n: (n.startswith(TOKENS_COOKIE_NAME), len(n), n),
    )


def _decode(jar: dict[str, str], name: str) -> bytes | None:
    raw = jar.get(name)
    if raw is None:
        return None
    return starlette_app_utils.decode_signed_value(SECRET, name, raw.encode("latin-1"))


def _orphans(jar: dict[str, str], base: str) -> list[str]:
    main = _decode(jar, base)
    expected: set[str] = set()
    if main is not None:
        m = re.match(rb"chunks-(\d+)", main)
        if m:
            expected = {f"{base}_{i + 1}" for i in range(int(m.group(1)))}
    pattern = re.compile(rf"^{re.escape(base)}_(\d+)$")
    present = {n for n in jar if pattern.match(n)}
    return sorted(present - expected, key=lambda n: int(n.rsplit("_", 1)[1]))


def _set_cookie_bytes(response: Any) -> int:
    return sum(
        len(f"set-cookie: {h}\r\n") for h in response.headers.get_list("set-cookie")
    )


def _report(label: str, client: TestClient, response: Any | None = None) -> None:
    jar = _jar(client)
    echo = client.get("/echo").json()
    names = _auth_names(jar)
    print(f"  [{label}]")
    if response is not None:
        print(
            f"    response: {response.status_code}, "
            f"{len(response.headers.get_list('set-cookie'))} Set-Cookie headers, "
            f"{_set_cookie_bytes(response)} B of Set-Cookie headers"
        )
    print(f"    auth cookies in jar ({len(names)}): {names}")
    print(
        f"    Cookie request header received by server: {echo['cookie_header_bytes']} B"
    )
    print(f"    orphaned identity chunks: {_orphans(jar, USER_COOKIE_NAME)}")
    print(f"    orphaned tokens chunks:   {_orphans(jar, TOKENS_COOKIE_NAME)}")
    user = starlette_websocket._get_signed_cookie_with_chunks(jar, USER_COOKIE_NAME)
    if user is not None:
        groups = json.loads(user).get("groups", [])
        print(f"    websocket-side identity cookie decodes to {len(groups)} groups")


def _login(client: TestClient, token: dict[str, Any]) -> Any:
    _next_token.clear()
    _next_token.update(token)
    return client.get("/oauth2callback?state=abc", follow_redirects=False)


def _groups(n: int) -> list[str]:
    return [secrets.token_hex(32) for _ in range(n)]


def _jwt_like(n_chars: int) -> str:
    return secrets.token_urlsafe(n_chars)[:n_chars]


def scenario_a() -> None:
    print("\nScenario A: identity cookie shrinks between two logins (400 -> 1 groups)")
    with TestClient(_build_app()) as client:
        r1 = _login(
            client, {"userinfo": {"email": "u@example.com", "groups": _groups(400)}}
        )
        _report("after login 1 (400 groups)", client, r1)
        r2 = _login(
            client, {"userinfo": {"email": "u@example.com", "groups": _groups(1)}}
        )
        _report("after login 2 (1 group)", client, r2)
        deleted = [
            h.split("=", 1)[0]
            for h in r2.headers.get_list("set-cookie")
            if "Max-Age=0" in h
        ]
        print(f"    cookies deleted by login 2 response: {deleted}")

        r3 = client.get("/auth/logout", follow_redirects=False)
        _report("control D: after logout", client, r3)


def scenario_a2() -> None:
    print("\nScenario A2: identity cookie shrinks between two logins (90 -> 1 groups)")
    with TestClient(_build_app()) as client:
        r1 = _login(
            client, {"userinfo": {"email": "u@example.com", "groups": _groups(90)}}
        )
        _report("after login 1 (90 groups)", client, r1)
        r2 = _login(
            client, {"userinfo": {"email": "u@example.com", "groups": _groups(1)}}
        )
        _report("after login 2 (1 group)", client, r2)


def scenario_b() -> None:
    print("\nScenario B: tokens cookie shrinks between two logins")
    with TestClient(_build_app()) as client:
        big = {
            "userinfo": {"email": "u@example.com"},
            "id_token": _jwt_like(4000),
            "access_token": _jwt_like(6000),
        }
        small = {
            "userinfo": {"email": "u@example.com"},
            "id_token": _jwt_like(300),
            "access_token": _jwt_like(300),
        }
        r1 = _login(client, big)
        _report("after login 1 (~10 KB of tokens)", client, r1)
        r2 = _login(client, small)
        _report("after login 2 (~600 B of tokens)", client, r2)


def scenario_c() -> None:
    print("\nScenario C: default config (no expose_tokens), Entra-sized tokens")
    print(f"  get_expose_tokens_config() = {get_expose_tokens_config()!r}")
    _capture.records.clear()
    with TestClient(_build_app()) as client:
        token = {
            "userinfo": {
                "email": "u@example.com",
                "name": "User",
                "groups": _groups(5),
            },
            "id_token": _jwt_like(1500),
            "access_token": _jwt_like(2400),
            "refresh_token": _jwt_like(1200),
        }
        r = _login(client, token)
        _report("after login", client, r)
        jar = _jar(client)

        def get_single(name: str) -> bytes | None:
            return _decode(jar, name)

        tokens_raw = get_cookie_with_chunks(get_single, TOKENS_COOKIE_NAME)
        tokens = json.loads(tokens_raw) if tokens_raw else {}
        print(
            "    _streamlit_user_tokens payload keys/lengths: "
            f"{ {k: len(v) for k, v in tokens.items()} }"
        )
        tokens_cookie_bytes = sum(
            len(n) + 1 + len(v)
            for n, v in jar.items()
            if n == TOKENS_COOKIE_NAME or n.startswith(f"{TOKENS_COOKIE_NAME}_")
        )
        print(
            f"    bytes of tokens cookie(s) in Cookie header: {tokens_cookie_bytes} B"
        )
        main_raw = jar.get(TOKENS_COOKIE_NAME, "")
        print(
            "    tokens cookie value is signed, not encrypted (itsdangerous payload "
            f"starts with '.' when zlib-compressed): {main_raw[:12]}..."
        )
    print("  log records from streamlit.auth_util during this login:")
    for rec in _capture.records:
        print(f"    {rec.levelname}: {rec.getMessage()}")


if __name__ == "__main__":
    print(f"streamlit {streamlit.__version__} from {streamlit.__file__}")
    print(
        f"logger level of streamlit.auth_util: {logging.getLevelName(_auth_util_logger.getEffectiveLevel())}"
    )
    scenario_a()
    scenario_a2()
    scenario_b()
    scenario_c()
