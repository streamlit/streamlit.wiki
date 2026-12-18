"""Repro for the combined Cookie-header budget of the auth cookies (PR #17114 review).

Drives the real ``/oauth2callback`` route, SessionMiddleware and itsdangerous
signer through ``TestClient``; only the authlib token exchange is mocked. A
``_streamlit_xsrf`` cookie is put in the jar first, as Streamlit's server sets
one on the page load before login. ``/echo`` reports the Cookie header the
server receives afterwards, which is what the WebSocket handshake carries.

Scenarios:

1. Entra-like ID token with 100 GUID groups, default config (only the ID token
   is selected for storage).
2. Same with 170 groups.
3. The e2e mock IdP's ``--large-tokens`` response (700 groups, ID and access
   JWTs) with ``expose_tokens = ["id", "access"]``.

websockets (uvicorn's WebSocket parser) answers 431 when the whole
``Cookie: ...\\r\\n`` line is longer than 8192 bytes.

Run from the repo root:

- ``uv run python work-tmp/bug-14290/repro_combined_budget.py`` (working tree)
- ``uv run python work-tmp/bug-14290/repro_combined_budget.py --before``
  (loads the pre-change ``head_files/`` copies of ``auth_util.py`` and
  ``starlette_auth_routes.py`` over the package; the worktree is not modified)
"""

from __future__ import annotations

import base64
import importlib
import importlib.util
import json
import logging
import pathlib
import secrets
import sys
import time
import uuid
from typing import Any

_HERE = pathlib.Path(__file__).resolve().parent
_WEBSOCKETS_MAX_LINE_LENGTH = 8192


def _load(module_name: str, path: pathlib.Path) -> None:
    spec = importlib.util.spec_from_file_location(module_name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    parent_name, _, child = module_name.rpartition(".")
    setattr(sys.modules[parent_name], child, module)


if "--before" in sys.argv:
    importlib.import_module("streamlit")
    importlib.import_module("streamlit.web.server.starlette")
    _load("streamlit.auth_util", _HERE / "head_files" / "auth_util.py")
    _load(
        "streamlit.web.server.starlette.starlette_auth_routes",
        _HERE / "head_files" / "starlette_auth_routes.py",
    )

from starlette.applications import Starlette  # noqa: E402
from starlette.middleware.sessions import SessionMiddleware  # noqa: E402
from starlette.responses import JSONResponse, PlainTextResponse  # noqa: E402
from starlette.routing import Route  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402

from streamlit import auth_util, config  # noqa: E402
from streamlit.web.server.starlette import (  # noqa: E402
    starlette_app_utils,
    starlette_auth_routes,
)
from streamlit.web.server.starlette.starlette_server_config import (  # noqa: E402
    TOKENS_COOKIE_NAME,
    USER_COOKIE_NAME,
    XSRF_COOKIE_NAME,
)

SECRET = "repro-cookie-secret-0123456789"
config.set_option("server.cookieSecret", SECRET)
logging.getLogger("streamlit").setLevel(logging.WARNING)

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


async def _root(_: Any) -> PlainTextResponse:
    return PlainTextResponse("ok")


async def _echo(request: Any) -> JSONResponse:
    raw = request.headers.get("cookie", "")
    return JSONResponse(
        {"bytes": len(raw.encode("latin-1")), "names": list(request.cookies)}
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


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def _jwt(claims: dict[str, Any]) -> str:
    header = {"typ": "JWT", "alg": "RS256", "kid": "kid-" + secrets.token_hex(8)}
    return ".".join(
        [
            _b64(json.dumps(header).encode()),
            _b64(json.dumps(claims).encode()),
            _b64(secrets.token_bytes(256)),
        ]
    )


def _entra_claims(group_count: int) -> dict[str, Any]:
    tenant = str(uuid.uuid4())
    now = int(time.time())
    return {
        "aud": str(uuid.uuid4()),
        "iss": f"https://login.microsoftonline.com/{tenant}/v2.0",
        "iat": now,
        "nbf": now,
        "exp": now + 3600,
        "aio": secrets.token_urlsafe(100),
        "email": "jane.doe@contoso.com",
        "groups": [str(uuid.uuid4()) for _ in range(group_count)],
        "name": "Jane Doe",
        "nonce": secrets.token_urlsafe(20),
        "oid": str(uuid.uuid4()),
        "preferred_username": "jane.doe@contoso.com",
        "rh": secrets.token_urlsafe(40) + ".",
        "sid": str(uuid.uuid4()),
        "sub": secrets.token_urlsafe(32),
        "tid": tenant,
        "uti": secrets.token_urlsafe(16),
        "ver": "2.0",
    }


def _e2e_mock_claims() -> dict[str, Any]:
    """Mirror ``e2e_playwright/shared/oidc_mock_server.py --large-tokens``."""
    now = int(time.time())
    return {
        "aud": "test-client-id",
        "iss": "http://localhost:9999",
        "sub": str(uuid.uuid4()),
        "iat": now,
        "name": "John Doe",
        "email": "authtest@example.com",
        "exp": now + 3600,
        "nonce": secrets.token_urlsafe(16),
        "groups": [f"authentik-group-{i:03d}" for i in range(700)],
    }


def _decode(jar: dict[str, str], name: str) -> bytes | None:
    raw = jar.get(name)
    if raw is None:
        return None
    return starlette_app_utils.decode_signed_value(SECRET, name, raw.encode("latin-1"))


def _family_bytes(jar: dict[str, str], base: str) -> int:
    names = [
        n
        for n in jar
        if n == base or (n.startswith(f"{base}_") and n[len(base) + 1 :].isdigit())
    ]
    return sum(len(n) + 1 + len(jar[n]) for n in names) + 2 * max(len(names) - 1, 0)


def _family_form(jar: dict[str, str], base: str) -> str:
    main = _decode(jar, base)
    if main is None:
        return "absent"
    if main.startswith(b"chunks-"):
        joined = b"".join(
            _decode(jar, f"{base}_{i + 1}") or b""
            for i in range(int(main.split(b"-")[1]))
        )
        kind = "z:" if joined.startswith(b"z:") else "JSON"
        return f"{main.decode()} of {kind}"
    return "one z: cookie" if main.startswith(b"z:") else "one JSON cookie"


def _run(label: str, token: dict[str, Any], *, expose: list[str]) -> None:
    print(f"\n{label}")
    auth_util.get_expose_tokens_config = lambda: expose  # type: ignore[assignment]
    _next_token.clear()
    _next_token.update(token)
    with TestClient(_build_app()) as client:
        client.cookies.set(
            XSRF_COOKIE_NAME, starlette_app_utils.generate_xsrf_token_string()
        )
        response = client.get("/oauth2callback?state=abc", follow_redirects=False)
        jar = {c.name: c.value for c in client.cookies.jar if c.value is not None}
        echo = client.get("/echo").json()

    auth_names = sorted(n for n in jar if n.startswith(USER_COOKIE_NAME))
    line = len("Cookie: ") + echo["bytes"] + 2
    print(f"  callback: {response.status_code} -> {response.headers.get('location')}")
    print(f"  auth cookies: {auth_names}")
    print(
        f"  identity cookie family: {_family_bytes(jar, USER_COOKIE_NAME)} B "
        f"({_family_form(jar, USER_COOKIE_NAME)})"
    )
    print(
        f"  tokens cookie family:   {_family_bytes(jar, TOKENS_COOKIE_NAME)} B "
        f"({_family_form(jar, TOKENS_COOKIE_NAME)})"
    )
    print(f"  Cookie header received (incl. {XSRF_COOKIE_NAME}): {echo['bytes']} B")
    verdict = (
        "101 OK" if line <= _WEBSOCKETS_MAX_LINE_LENGTH else "431, app hangs on load"
    )
    print(f"  'Cookie: ...\\r\\n' line: {line} B -> WebSocket handshake: {verdict}")

    def get_single(name: str) -> bytes | None:
        return _decode(jar, name)

    tokens_raw = auth_util.get_cookie_with_chunks(get_single, TOKENS_COOKIE_NAME)
    stored = sorted(json.loads(tokens_raw)) if tokens_raw else []
    print(f"  stored tokens: {stored}")
    user_raw = auth_util.get_cookie_with_chunks(get_single, USER_COOKIE_NAME)
    print(f"  logged in: {bool(user_raw and json.loads(user_raw).get('is_logged_in'))}")


def main() -> None:
    which = "before (head_files)" if "--before" in sys.argv else "after (working tree)"
    print(f"Auth modules: {which}")
    for group_count in (100, 170):
        claims = _entra_claims(group_count)
        _run(
            f"Entra-like, {group_count} GUID groups, default config",
            {
                "userinfo": claims,
                "id_token": _jwt(claims),
                "access_token": _jwt({**claims, "scp": "User.Read"}),
            },
            expose=[],
        )

    claims = _e2e_mock_claims()
    _run(
        "e2e mock --large-tokens, expose_tokens = ['id', 'access']",
        {
            "userinfo": claims,
            "id_token": _jwt(claims),
            "access_token": _jwt({**claims, "token_use": "access"}),
        },
        expose=["id", "access"],
    )


if __name__ == "__main__":
    main()
