"""QA copy of e2e_playwright/shared/oidc_mock_server.py with runtime-tunable claims.

Control endpoint (GET): /_qa/config?groups=N&style=guid|authentik&access=uuid|jwt&fail=0|1
State endpoint (GET):   /_qa/state  -> current config + logout/token request log.

Group styles:
- guid:      Entra-like random GUIDs (poorly compressible).
- authentik: "authentik-group-000" ... (highly compressible), like --large-tokens.

access=jwt issues an access-token JWT with the same claims (Entra access tokens
carry groups too); access=uuid issues a short opaque token.
"""

from __future__ import annotations

import argparse
import base64
import json
import time
import uuid
from typing import Any
from urllib.parse import parse_qs
from wsgiref.simple_server import WSGIRequestHandler, make_server

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
numbers = private_key.public_key().public_numbers()


def _b64(i: int) -> str:
    return (
        base64.urlsafe_b64encode(i.to_bytes((i.bit_length() + 7) // 8, "big"))
        .decode()
        .rstrip("=")
    )


N, E = _b64(numbers.n), _b64(numbers.e)
NONCE_REGISTRY: dict[str, str] = {}
CONFIG: dict[str, Any] = {"groups": 0, "style": "guid", "access": "uuid", "fail": False}
LOG: list[dict[str, Any]] = []


def generate_token(payload: dict[str, Any]) -> str:
    header = {"typ": "JWT", "alg": "RS256", "kid": "1"}
    h = base64.urlsafe_b64encode(json.dumps(header).encode()).rstrip(b"=")
    p = base64.urlsafe_b64encode(json.dumps(payload).encode()).rstrip(b"=")
    msg = b".".join([h, p])
    sig = private_key.sign(msg, padding.PKCS1v15(), hashes.SHA256())
    return b".".join([h, p, base64.urlsafe_b64encode(sig).rstrip(b"=")]).decode()


def _groups() -> list[str]:
    n = int(CONFIG["groups"])
    if CONFIG["style"] == "authentik":
        return [f"authentik-group-{i:03d}" for i in range(n)]
    if CONFIG["style"] == "unicode":
        return [f"Gruppe-Ünïcødé-{i:03d}-東京-🚀" for i in range(n)]
    return [str(uuid.uuid4()) for _ in range(n)]


def _json(start_response: Any, obj: Any, status: str = "200 OK") -> list[bytes]:
    start_response(status, [("Content-Type", "application/json")])
    return [json.dumps(obj).encode()]


def oidc_app(environ: dict[str, Any], start_response: Any) -> list[bytes]:
    path = environ["PATH_INFO"]
    port = environ["SERVER_PORT"]
    qs = parse_qs(environ.get("QUERY_STRING", ""))

    if path == "/_qa/config":
        for key in ("groups", "style", "access"):
            if key in qs:
                CONFIG[key] = qs[key][0]
        if "fail" in qs:
            CONFIG["fail"] = qs["fail"][0] == "1"
        return _json(start_response, CONFIG)

    if path == "/_qa/state":
        return _json(start_response, {"config": CONFIG, "log": LOG})

    if path == "/.well-known/openid-configuration":
        return _json(
            start_response,
            {
                "authorization_endpoint": f"http://localhost:{port}/auth",
                "token_endpoint": f"http://localhost:{port}/token",
                "jwks_uri": f"http://localhost:{port}/jwks",
                "end_session_endpoint": f"http://localhost:{port}/logout",
            },
        )

    if path == "/auth":
        redirect_uri = qs.get("redirect_uri", [""])[0]
        state = qs.get("state", [""])[0]
        nonce = qs.get("nonce", [""])[0]
        code = str(uuid.uuid4())
        NONCE_REGISTRY[code] = nonce
        if CONFIG["fail"]:
            location = f"{redirect_uri}?error=access_denied&state={state}"
        else:
            location = f"{redirect_uri}?code={code}&state={state}&nonce={nonce}"
        start_response("302 Found", [("Location", location)])
        return []

    if path == "/token":
        length = int(environ.get("CONTENT_LENGTH", "0") or 0)
        body = environ["wsgi.input"].read(length)
        code = parse_qs(body.decode())["code"][0]
        claims: dict[str, Any] = {
            "aud": "test-client-id",
            "iss": f"http://localhost:{port}",
            "sub": str(uuid.uuid4()),
            "iat": int(time.time()),
            "name": "John Doe",
            "email": "authtest@example.com",
            "exp": int(time.time()) + 3600,
            "nonce": NONCE_REGISTRY[code],
        }
        groups = _groups()
        if groups:
            claims["groups"] = groups
        id_token = generate_token(claims)
        if CONFIG["access"] == "jwt":
            access_token = generate_token(dict(claims, token_use="access"))
        else:
            access_token = str(uuid.uuid4())
        LOG.append(
            {
                "event": "token",
                "groups": len(groups),
                "id_token_len": len(id_token),
                "access_token_len": len(access_token),
            }
        )
        return _json(
            start_response,
            {
                "access_token": access_token,
                "token_type": "Bearer",
                "id_token": id_token,
            },
        )

    if path == "/jwks":
        return _json(
            start_response,
            {
                "keys": [
                    {
                        "n": N,
                        "use": "sig",
                        "alg": "RS256",
                        "e": E,
                        "kid": "1",
                        "kty": "RSA",
                    }
                ]
            },
        )

    if path == "/logout":
        hint = qs.get("id_token_hint", [""])[0]
        LOG.append(
            {
                "event": "logout",
                "has_id_token_hint": bool(hint),
                "id_token_hint_len": len(hint),
            }
        )
        post_logout = qs.get("post_logout_redirect_uri", [""])[0]
        if post_logout:
            start_response("302 Found", [("Location", post_logout)])
            return []
        start_response("200 OK", [("Content-Type", "text/html")])
        return [b"<html><body>Logged out</body></html>"]

    start_response("404 Not Found", [("Content-Type", "text/plain")])
    return [b"Not Found"]


class _QuietHandler(WSGIRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        print("OIDC", format % args, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=9791)
    args = parser.parse_args()
    httpd = make_server("", args.port, oidc_app, handler_class=_QuietHandler)
    print(f"Serving on port {args.port}...", flush=True)
    httpd.serve_forever()
