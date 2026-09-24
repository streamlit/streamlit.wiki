# Implementation plan: #16569 OIDC cookie overflow

## Bug summary

After Authentik 2026.08, some users hang on the Streamlit loading spinner after `st.login()`. Logs show:

```
Cookie size (4672 bytes) exceeds browser limit. Splitting into multiple cookies.
Split cookie '_streamlit_user_tokens' into 5 chunks
Runtime state: ... -> NO_SESSIONS_CONNECTED
```

Reproduced on current `develop` with the real itsdangerous signer (`work-tmp/debug/repro_16569.py`):

- Duplicate id+access JWTs with many group claims: **54KB uncompressed JSON** compresses to a **4111-byte** signed cookie (just over 4096).
- Chunking then slices the **uncompressed** JSON with a 4/3 estimate → **19 cookies**, **9919-byte** Cookie header.
- uvicorn/websockets handshake limit is **8192** bytes per header line (`#15378`), so the post-login WebSocket dies and the UI stays on the spinner.
- Same payload with **id_token only**: 3022 bytes, **no split**.

## Root cause

1. `_auth_callback` always persists both `id_token` and `access_token`, even when `expose_tokens` is unset. The product spec says access tokens are opt-in.
2. `set_cookie_with_chunks` sizes the **zlib-compressed** signed value, then splits **uncompressed** JSON. Highly compressible OIDC payloads (shared group claims) become many independently signed cookies. Total Cookie header exceeds proxy/uvicorn limits.

## Approach

1. Add `get_tokens_to_store()`: always keep `id_token` (logout `id_token_hint`); store `access_token` only when `expose_tokens` includes `"access"`. Skip an empty tokens cookie. Clear leftover token chunk cookies on login so a previous 19-chunk login cannot keep bloating the header.
2. When the signed JSON exceeds 4096, compress the payload (`z:` + urlsafe-b64 zlib) and split **that** compact string using **measured** signed sizes (fewest chunks that each fit). Old `chunks-N` JSON-slice cookies still round-trip (concatenated value does not start with `z:`).

## Files

- `lib/streamlit/auth_util.py` — token filter, compress-then-split chunking
- `lib/streamlit/web/server/starlette/starlette_auth_routes.py` — use filter; clear leftover chunks
- `lib/tests/streamlit/auth_util_test.py` — real-signer compressible payload + token filter
- `lib/tests/streamlit/web/server/starlette/starlette_auth_routes_test.py` — callback storage
- `e2e_playwright/shared/oidc_mock_server.py` + `e2e_playwright/auth_test.py` — large-token login

## Tests

- Unit: `get_tokens_to_store`; compressible JWT payload with real `create_signed_value` stays under an 8KiB Cookie header and round-trips; legacy uncompressed chunks still decode.
- E2E: existing auth flow plus login with large mock OIDC tokens (user-visible spinner path).
- Phase 4 QA: skip a full QA pass. This is server cookie/login plumbing; e2e login covers the user-visible failure. No widget/layout change.

## Risks

- Apps with `expose_tokens = ["access"]` still store large access tokens; compress-then-split must keep the Cookie header small. Extreme incompressible tokens can still exceed 8KiB — log/raise rather than hang.
- Logout still needs `id_token` in the cookie; we always persist it when the provider returns one.
