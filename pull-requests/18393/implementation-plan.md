# Implementation Plan: Issue #18389

**Issue:** [streamlit/streamlit#18389](https://github.com/streamlit/streamlit/issues/18389) — `App.run() does not serve a mounted ASGI app (routes=[Mount(...)]) that works with uvicorn.run(app)`

**Status:** Reproducible and fixable in this repository.

---

## 1. Verified Root Cause

### The Bug

In `lib/streamlit/web/server/starlette/starlette_server.py` (lines 202–215 and 268), `_get_uvicorn_config_kwargs()` calls `_get_websocket_protocol()`:

```python
def _get_websocket_protocol() -> str:
    import uvicorn

    if is_version_less_than(uvicorn.__version__, "0.44.0"):
        return "auto"
    return "websockets-sansio"
```

Both `App.run()` and `streamlit run app.py` launch `UvicornRunner`, which constructs `uvicorn.Config(..., **_get_uvicorn_config_kwargs())` — forcing `ws="websockets-sansio"` for every `uvicorn >= 0.44.0` (note that `lib/pyproject.toml` permits `uvicorn>=0.30.0,<1`).

By contrast, `uvicorn.run(app, host="localhost", port=8501)` uses Uvicorn's default `ws="auto"`.

### Why This Breaks `BokehASGI` (and Other Mounted ASGI WebSocket Apps)

Across Uvicorn versions, `Sec-WebSocket-Protocol` parsing behaves as follows:

| Uvicorn version | `ws="auto"` (`uvicorn.run(app)`) | `ws="websockets-sansio"` (`app.run()` / `streamlit run`) | `scope["subprotocols"]` for `Sec-WebSocket-Protocol: bokeh, <token>` |
|---|---|---|---|
| `0.30.0` – `0.43.x` | `WebSocketProtocol` | Streamlit uses `"auto"` -> `WebSocketProtocol` | `["bokeh", "<token>"]` (OK) |
| **`0.44.0` – `0.49.x`** | **`WebSocketProtocol` (OK)** | **Streamlit forces `WebSocketsSansIOProtocol` (BROKEN)** | `auto`: `["bokeh", "<token>"]`<br>`websockets-sansio`: **`["bokeh, <token>"]` (BUG)** |
| `0.50.0` | `WebSocketsSansIOProtocol` (BUG) | `WebSocketsSansIOProtocol` (BUG) | `["bokeh, <token>"]` (upstream 48h release bug) |
| `0.50.1`+ (`0.50.1`, `0.50.2`, `0.51.0`–`0.57.0`) | `WebSocketsSansIOProtocol` (OK) | `WebSocketsSansIOProtocol` (OK) | `["bokeh", "<token>"]` (OK) |

Specifically, in `uvicorn 0.44.0`–`0.50.0`, `WebSocketsSansIOProtocol.handle_connect()` (`uvicorn/protocols/websockets/websockets_sansio_impl.py`) set:

```python
"subprotocols": event.headers.get_all("Sec-WebSocket-Protocol"),
```

instead of splitting comma-separated tokens (which `WebSocketProtocol.process_request()` in `websockets_impl.py` already did, and which `WebSocketsSansIOProtocol` fixed in `uvicorn 0.50.1`):

```python
subprotocols: list[str] = []
for header in event.headers.get_all("Sec-WebSocket-Protocol"):
    subprotocols.extend([token.strip() for token in header.split(",")])
```

When a browser opens `/bokeh/app`:
1. `GET /bokeh/app` returns `200 OK` with Bokeh's HTML shell and JS assets.
2. BokehJS connects to `ws://localhost:8501/bokeh/app/ws` with `new WebSocket(url, ["bokeh", token])`, serialized by browsers as a single header `Sec-WebSocket-Protocol: bokeh, <token>`.
3. `BokehASGI._websocket` inspects `scope.get("subprotocols", [])`:
   ```python
   subprotocols = scope.get("subprotocols", [])
   if len(subprotocols) != 2 or subprotocols[0] != "bokeh":
       await transport.close(1002, "Bokeh subprotocol and token required")
       return
   ```
4. Under `uvicorn 0.44.0`–`0.49.x`:
   - `uvicorn.run(app)` uses `ws="auto"` -> `WebSocketProtocol` -> `scope["subprotocols"] == ["bokeh", "<token>"]` -> **succeeds**, renders `"Hello from Bokeh"`.
   - `app.run()` / `streamlit run app.py` forces `ws="websockets-sansio"` -> `WebSocketsSansIOProtocol` -> `scope["subprotocols"] == ["bokeh, <token>"]` (length 1) -> `BokehASGI` closes pre-accept -> Uvicorn responds with **HTTP 403 Forbidden**.
5. Because `UvicornRunner` sets `access_log=False`, nothing is printed in the terminal, and BokehJS leaves `/bokeh/app` as a **blank white page** (and `st.iframe("/bokeh/app")` empty).
6. Streamlit's own `/_stcore/stream` endpoint was unaffected only because `_parse_subprotocols()` in `lib/streamlit/web/server/starlette/starlette_websocket.py` parses `websocket.headers.get("sec-websocket-protocol")` manually instead of reading `scope["subprotocols"]`.

### Why Forcing `"websockets-sansio"` Is Now Strictly Harmful/Redundant

- On `uvicorn < 0.44.0`: `websockets-sansio` lacked ping interval/timeout support -> `"auto"` is required.
- On `uvicorn 0.44.0`–`0.49.x`: `websockets-sansio` has the unsplit `Sec-WebSocket-Protocol` bug -> `"auto"` (`WebSocketProtocol`, which also supports `ws_ping_interval`/`ws_ping_timeout`) is required so mounted ASGI WebSocket apps work and match `uvicorn.run(app)`.
- On `uvicorn >= 0.50.0`: `uvicorn`'s own `ws="auto"` (`uvicorn/protocols/websockets/auto.py`) **already resolves to `WebSocketsSansIOProtocol`** whenever `websockets` is installed (and `websockets>=12.0.0,<18` is a required Streamlit dependency).

There is therefore **no Uvicorn version** where forcing `ws="websockets-sansio"` is better than `ws="auto"`.

---

## 2. Confirmed Reproduction Artifacts

Saved under `work-tmp/repro_18389/`:

- `work-tmp/repro_18389/page.py` — Streamlit page with `st.write(...)` and `st.iframe("/bokeh/app", height=300)`.
- `work-tmp/repro_18389/user_app.py` — Verbatim MRE from issue #18389 (`BokehASGI` mounted at `/bokeh` on `st.App`).
- `work-tmp/repro_18389/bisect_uvicorn.py` — Playwright bisect across `uvicorn` 0.44.0–0.53.0 and `websockets` 16.0/17.4 confirming:
  - `uvicorn 0.44.0`–`0.49.0` + `uvicorn.run(app)` -> **renders `"Hello from Bokeh"`**
  - `uvicorn 0.44.0`–`0.49.0` + `app.run()` or `streamlit run` -> **HTTP 403 on `/bokeh/app/ws` -> blank white page, no terminal errors**
  - `uvicorn >= 0.50.1` -> **renders `"Hello from Bokeh"` in all modes**
- `work-tmp/repro_18389/pure_asgi_app.py` — Pure ASGI sub-app reproduction (zero Bokeh dependency) mounted via `st.App(..., routes=[Mount("/sub", app=subprotocol_echo_asgi)])`, verified against current `develop` (`--with-editable ./lib`) + `uvicorn==0.49.0`:
  - `uvicorn.run(app)` -> `OK: subprotocol='bokeh', received=["bokeh", "token123"]`
  - `app.run()` -> `FAIL: InvalidStatus: server rejected WebSocket connection: HTTP 403`

---

## 3. Related Issues Assessment

- **#15378** — Unrelated. That issue was caused by Windows IPv6 localhost resolution and >8 KB auth cookies hitting `websockets.http11.MAX_LINE_LENGTH` (see closed PR #15492). Not resolved by this change.
- **#16030** (closed) — Different bug (`websockets` 16.1 / 17.x latin-1 header decoding with `uvicorn < 0.52.0`), already handled by `_maybe_warn_uvicorn_websockets_mismatch()`.
- **#15372** (closed) — Different cause (ASGI lifespan propagation to mounted sub-apps).

---

## 4. Minimal, Proportionate Fix Design

### File 1: `lib/streamlit/web/server/starlette/starlette_server.py`

1. Remove `_get_websocket_protocol()`.
2. In `_get_uvicorn_config_kwargs()`, set `"ws": "auto"` directly, with a brief comment explaining why we rely on Uvicorn's `"auto"` default instead of forcing `"websockets-sansio"`:
   - On `uvicorn < 0.50.0` (including `0.44.0`–`0.49.x`), `"auto"` selects `WebSocketProtocol`, which splits comma-separated `Sec-WebSocket-Protocol` headers into `scope["subprotocols"]` (avoiding `websockets-sansio`'s unsplit-subprotocols bug in `0.44.0`–`0.49.x` while keeping ping interval/timeout support and matching `uvicorn.run(app)`).
   - On `uvicorn >= 0.50.0`, `"auto"` already selects `WebSocketsSansIOProtocol` when `websockets` is installed.
3. Verify `is_version_less_than` import remains used by `_maybe_warn_uvicorn_websockets_mismatch()` (it is).

No changes needed to `lib/pyproject.toml`, `uv.lock`, `starlette_app.py`, or any frontend files. (Note: `uvicorn==0.50.0` was superseded 48 hours later by `0.50.1` and broke `uvicorn.run(app)` identically; mutating ASGI scopes or adding `!=0.50.0` lockfile churn is disproportionate.)

### File 2: `lib/tests/streamlit/web/server/starlette/starlette_server_test.py`

1. Update `TestGetUvicornConfigKwargs`:
   - Replace `test_websocket_protocol_by_uvicorn_version` with a test verifying that `_get_uvicorn_config_kwargs()["ws"] == "auto"` across Uvicorn versions (including `0.30.0`, `0.44.0`, `0.49.0`, `0.50.1`, `1.0.0`), ensuring we do not regress back to forcing `"websockets-sansio"` on `0.44.0`–`0.49.x`.
   - Tighten `test_uvicorn_accepts_config_kwargs` to assert `uvicorn_config.ws == "auto"`.
2. Add a targeted integration unit test (either in `starlette_server_test.py` or `starlette_app_test.py`) that mounts a pure ASGI WebSocket sub-app via `st.App(..., routes=[Mount("/sub", app=...)])`, runs it with `uvicorn.Config(..., **_get_uvicorn_config_kwargs())` on an ephemeral localhost port, connects with `websockets.connect(..., subprotocols=["bokeh", "token123"])`, and asserts the mounted sub-app receives `scope["subprotocols"] == ["bokeh", "token123"]` and echoes it back cleanly.

### Optional E2E Test Consideration

- `e2e_playwright/st_app_advanced.py` + `e2e_playwright/st_app_advanced_test.py` currently tests `Route(...)` custom HTTP routes on `st.App`, not `Mount(...)` with a WebSocket sub-app.
- Because the repo's locked environment uses `uvicorn 0.56.0`, an E2E test cannot fail on `0.44.0`–`0.49.x` in CI anyway, whereas the unit test in `starlette_server_test.py` directly asserts `kwargs["ws"] == "auto"` for `uvicorn == "0.44.0"` / `"0.49.0"` (failing before the fix and passing after), and the real-uvicorn unit test covers end-to-end `Mount(...)` WebSocket subprotocol negotiation without adding browser/Playwright overhead.
- Adding a new E2E test is therefore unnecessary; keep testing fast and focused in Python unit tests.

---

## 5. Verification Plan (Phase 2)

1. Confirm the updated unit test (`kwargs["ws"] == "auto"` for `uvicorn == "0.44.0"` / `"0.49.0"`) **fails before the fix** and **passes after the fix**.
2. Run `uv run pytest lib/tests/streamlit/web/server/starlette/starlette_server_test.py`.
3. Re-run the live reproduction against `uvicorn==0.49.0` with BOTH:
   - `work-tmp/repro_18389/pure_asgi_app.py` (`uv run --no-project --python 3.13 --with-editable ./lib --with uvicorn==0.49.0 --with websockets==16.0`)
   - `work-tmp/repro_18389/user_app.py` with `bokeh==3.10.0` in Playwright (Chromium + Firefox) for `uvicorn.run(app)`, `app.run()`, and `streamlit run user_app.py` — verifying all three render `"Hello from Bokeh"` both at `/bokeh/app` and inside `st.iframe("/bokeh/app")`.
4. Run `make check` to validate formatting, linting, typing (`mypy` + `ty`), and unit tests on changed files.

---

## 6. Is Phase 3 QA (`qa-testing-feature`) Warranted?

**No.** This is a small, surgical backend Uvicorn configuration fix (switching `ws` from forced `"websockets-sansio"` to `"auto"` in `_get_uvicorn_config_kwargs()`), with no frontend, UI, or public API changes. Direct Playwright verification of the Bokeh 3.10.0 MRE under `uvicorn==0.49.0` and current `uvicorn==0.56.0` in Phase 2 provides complete end-to-end verification.
