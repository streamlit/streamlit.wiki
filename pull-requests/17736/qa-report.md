# QA Report: MCP endpoint at `/_stcore/agent/mcp`

> **Status in PR #17736:** issues 1 (media-file extensions with hyphens) and 2 (`POST` to a reserved path under a page URL returned 405) are fixed. Issues 3 (trailing-slash 301) and 4 (rare HTTP methods) are existing static-server behavior, left out of scope.

## Summary
- **Date:** 2026-10-29
- **Branch:** `worktree-reflective-coalescing-leaf` (uncommitted changes on top of `5b2c0aca26`)
- **Total automated checks:** 380 unique checks, plus manual probes (curl, TypeScript SDK, JS-disabled browser)
- **Passed:** 373
- **Failed:** 7 checks, which come down to 3 Low-severity issues. 2 of them are pre-existing static-mount behaviour that the interact route shares. One more Low issue came from a manual probe.
- **Blocked / not run:** `read_unsupported` (needs a custom `MediaFileStorage`; unit-tested only). Hosted connectors (Claude.ai, ChatGPT) and desktop clients were not tried, as the spec's checklist expects.

## Overall status
**PASS with Low-severity findings.** The JSON-RPC surface, both tools, the security checks, and discovery behave as the spec and the plan's section-0 decisions say. This holds against hand-written HTTP clients, the official Python MCP SDK 2.3.0 (`auto` and `legacy` modes), and the official TypeScript MCP SDK 1.32.2. No server-side exception showed up in any backend log. The only tracebacks came from intentional app errors.

## Environment
Production-mode servers (`--global.developmentMode=false`, built `lib/streamlit/static`, which already contains the new `<noscript>` text), all running the same app `work-tmp/qa/mcp_app.py`:

| Server | URL | Config |
|---|---|---|
| A | `http://localhost:8761` | enabled, `corsAllowedOrigins=https://allowed.example`, `trustedUserHeaders={"X-User-Email":"email"}` |
| B | `http://localhost:8762` | API off |
| C | `http://localhost:8763/prefix/sub` | enabled, `baseUrlPath=prefix/sub` |
| E | `http://localhost:8764` | enabled, `agentWaitTimeout=2`, `maxWidgetStateSize=1`, `allowedHosts=localhost,127.0.0.1` |
| F | `http://localhost:8765` | enabled, `agentSessionTTL=4`, `agentMaxSessions=2` |

Artifacts are in `work-tmp/qa/`:
- Scripts: `qa_mcp.py` (main HTTP suite), `qa_extra.py` (TTL, caps, disconnects, performance), `qa_sdk.py` (Python SDK), `ts_client.mjs` (TypeScript SDK; its output is in `ts_client_output.txt`), `qa_schema.py`, `qa_exotic.py`, `qa_noscript.py`
- Results: `results_*.json`
- Screenshots: `noscript_*.png`
- Served OpenAPI documents: `openapi_{A,B,C}.json`
- Plan: `test-plan.md`

## Issues found

### Issue 1: `get_data` calls a real media URL "not a media file" when its extension has `-` or `_`
- **Severity:** Low
- **Spec:** `get_data` > "Reading the argument": "A media-file id with at most one extension, bare or as the last segment of a URL ... the server looks up that id, without the extension". The extension may be whatever the media store appends.
- **Description:** `mcp._MEDIA_FILE_NAME` only allows `\.[A-Za-z0-9]+` after the id. The media store builds extensions with `mimetypes.guess_extension`, and on macOS that returns extensions such as `.sfd-hdstx`, `.n-gage`, and `.fe_launch` for a few registered types. The snapshot's own URL for such a file is then refused with the "not a media file ... do not call `get_data` for it again" message. That tells the model never to retry a file the app does store. The bare id works.
- **Steps to reproduce:**
  1. App: `st.download_button("OddExt", data=b"odd", file_name="x.sfd", mime="application/vnd.hydrostatix.sof-data")`
  2. Call `interact {}`. The button's `props.url` is `../../media/<id>.sfd-hdstx`, and `GET` on that URL returns 200.
  3. Call `get_data {"session_id": ..., "url": "../../media/<id>.sfd-hdstx"}`.
- **Expected:** An embedded resource, as you get for the bare `<id>`.
- **Actual:** `isError: true`, `unknown_file`, "`url` is not a media file this app stores ... do not call `get_data` for it again".
- **Suggested fix:** Accept any single extension the store can produce, for example `(?:\.[^./?#]+)?`, or `[A-Za-z0-9_+-]`.
- **Impact:** Rare. It needs an unusual MIME type and depends on the platform's `mime.types`.

### Issue 2: `POST` to a page-prefixed MCP URL returns 405 "Method Not Allowed", not the spec's 404
- **Severity:** Low (pre-existing static-mount behaviour, shared with `/page2/_stcore/agent/interact` and `openapi.json`)
- **Spec:** "Connecting an app": "Appended to a page's URL ... such as `/page2/_stcore/agent/mcp`, it is a `404` rather than the app's HTML with a `200`, as the other agent routes are." Plan section 1, "Route and wiring".
- **Description:**
  - `GET /page2/_stcore/agent/mcp` is a 404, as specified.
  - `POST`, the only method an MCP client sends, gets `405 Method Not Allowed` (`text/plain`, `Allow: GET, HEAD`, no `Link`). The static files mount answers non-GET/HEAD requests before the reserved-suffix 404 check in `starlette_static_routes.py` runs (`get_response` only runs for GET/HEAD).
  - The main goal holds: the answer is never the app's HTML with a 200.
  - The error clients show points at the HTTP method rather than the URL:
    - TypeScript SDK: "Streamable HTTP error: Error POSTing to endpoint: Method Not Allowed" (code 405).
    - Python SDK: `MCPError(-32603, 'Server returned an error response')`.
  - The `<noscript>` text says "under the app's root URL", but someone who appends `_stcore/agent/mcp` to a page URL hits this.
- **Steps to reproduce:** `curl -i -X POST http://localhost:8761/page2/_stcore/agent/mcp -H 'Content-Type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"initialize"}'`. The same happens for `/anything/_stcore/agent/mcp`, and with `baseUrlPath` (`/prefix/sub/page2/_stcore/agent/mcp`).
- **Expected:** 404.
- **Actual:** 405 with `Allow: GET, HEAD`.
- **Evidence:** checks `O11-*-POST` and `R7` (the same behaviour on the interact route) in `results_outcomes.json` and `results_huge_discovery_regression.json`; `ts_client_output.txt` ("A page URL").

### Issue 3: A trailing slash (`/_stcore/agent/mcp/`) answers `301`, which neither official MCP SDK follows for `POST`
- **Severity:** Low (pre-existing static-mount trailing-slash redirect; the interact route behaves the same)
- **Spec:** "Connecting an app" says "a person can add the app ... by pasting one URL". Nothing in the spec covers trailing slashes. This is a UX risk for that paste-a-URL use case.
- **Description:**
  - The static mount redirects every method on `/_stcore/agent/mcp/` with `301` to the path without the slash. The redirect carries no `Link` header.
  - A 301 does not preserve `POST`, so both SDKs refuse it. In the TypeScript SDK this happens even under its `same-origin` redirect policy:
    - Python: "Redirect to http://localhost:8761/_stcore/agent/mcp not followed; use that URL as the endpoint".
    - TypeScript: "Redirect to ... not followed (redirectPolicy: 'same-origin')" (code 301).
  - The connection fails at `initialize`.
- **Steps to reproduce:** `curl -i -X POST http://localhost:8761/_stcore/agent/mcp/ -H 'Content-Type: application/json' -d '{"jsonrpc":"2.0","id":1,"method":"ping"}'` returns `301`, `location: /_stcore/agent/mcp`.
- **Expected (suggested):** Either answer the slash variant directly, or redirect non-GET methods with `308`. The Python SDK says it follows a same-origin 307/308 for POST.
- **Actual:** 301, and the client fails to connect.

### Issue 4: Methods outside the registered list fall through to the static mount (no `Allow: POST`, no `Link`)
- **Severity:** Low / cosmetic (pre-existing; the other agent routes behave the same; MCP clients never send these methods)
- **Spec:** Protocol surface table: "`GET`, `DELETE`, or any other method: `405`, with `Allow: POST`". Discovery: "Every response from the route carries `Link`".
- **Description:**
  - `TRACE` and `PROPFIND` on `/_stcore/agent/mcp` get `405` with `Allow: GET, HEAD` and no `Link`. These methods are not in `_ROUTE_METHODS`, so the static mount answers them.
  - An unknown method token such as `FOO` is rejected by uvicorn with a 400 before Starlette sees it. That is not app-level.
  - Production mode only (with the static mount).
  - `GET`, `HEAD`, `PUT`, `PATCH`, `DELETE`, and `OPTIONS` are correct: 405, `Allow: POST`, `Link`, empty body.
- **Steps to reproduce:** `curl -i -X TRACE http://localhost:8761/_stcore/agent/mcp`
- **Evidence:** checks `O1-TRACE` and `O1-PROPFIND`, with the interact-route baseline in `O1-TRACE-interact`.

### Observations (no action needed, or by design)
- **Sizes differ from the spec's estimates (already in the divergences doc).** The `tools/list` result is 10,104 bytes (spec: about 9 KB). The `interact` description is 2,219 characters (spec: about 3 KB).
- **`get_data`'s `inputSchema` declares `limit.minimum: 1`.** The server accepts `limit: 0` on non-table files, as the spec requires. A client that validates arguments locally would refuse `limit: 0` before sending. This is harmless, because the schema describes the table case.
- **OAuth discovery probes get the app's HTML with a 200.** This covers `/.well-known/oauth-protected-resource`, `/.well-known/oauth-authorization-server`, `/.well-known/openid-configuration`, and `/.well-known/mcp.json`, as the spec anticipates; it still needs checking by hand against hosted connectors. The RFC 9728 path form `/.well-known/oauth-protected-resource/_stcore/agent/mcp` is a 404, because the reserved suffix matches. That is the better answer for the TypeScript SDK's first probe.
- **File ids are content hashes, so files are shared across sessions.** A rerun that replaces a table only makes the old id `unknown_file` once no other session references the same content (as the spec's "Lifetime" says). The stale-id check therefore used per-session unique data.
- **A 160 MB Arrow table that is not lazily loaded serves `data.url` and pages fast.** A default `st.dataframe` of 4M rows is lazily loaded and reports `unavailable: lazy_loading` with no `url`, as designed. The QA app used `lazy=False` to get a URL.

## Test results

### Passed (grouped)
| Area | Checks | Notes |
|---|---|---|
| Handshake (H) | 52/52 | `initialize` echoes `2025-11-25` and `2025-06-18`. Every other revision (`2025-03-26`, `2024-11-05`, `2026-07-28`, garbage, int, list, missing params, `params: null`) gets `2025-11-25`. Array params give -32602. Capabilities are tools only with `listChanged: false`. `serverInfo` is `{name: streamlit, version: 1.66.1}` with no title. `instructions` is the OpenAPI overview. A `2026-07-28` or garbage header on `initialize` still succeeds (decision 0.1). Notifications get 202 with an empty body and `Link`. `ping` returns `{}` and echoes string and 0 ids. `tools/list`: names and order, exact annotations, no `$ref`, both input schemas valid JSON Schema 2020-12, `session_id` a string and not nullable, `get_data` with `required` and `additionalProperties: false`, the TTL "15 minutes" stated, no unformatted placeholders. `server/discover` with no header, `2026-07-28`, or `2025-11-25` gets 400 -32600 echoing int and string ids, with no `data`. An unsupported header on `tools/list`, `ping`, or `tools/call` gets 400 -32600 echoing the id, and the refused `tools/call` ran no app code. |
| Outcome table (O) | 95/101 | `GET`/`HEAD`/`PUT`/`PATCH`/`DELETE`/`OPTIONS` get 405, `Allow: POST`, `Link`, and an empty body, and the method is checked before enablement. With the API off, `initialize`, `tools/list`, `notifications/initialized`, `server/discover`, `tools/call`, invalid JSON, and a disallowed Origin all get 400 -32600 with `id: null` and `not_available` plus `server.enableAgentApi` in the message (HTTP interact still gets 403). Disallowed Origins (`https://evil.example`, `null`, and same-origin `http://localhost:8761`) get 403 `origin_not_allowed`. A listed Origin without JSON (no type, text/plain, form, multipart, `application/jsonx`, `application/json-patch+json`) gets 400 `invalid_request` asking for `application/json`. `application/json; charset=utf-8`, `APPLICATION/JSON`, and `application/json ;foo=bar` are accepted, and so is a request without an Origin, whatever its type. A disallowed Host gets 403 `host_not_allowed`, checked before Origin. A body over the limit gets 413 whether sent with Content-Length or chunked; Origin is checked before size, and content type before size (26 MB on the default 25 MB limit). Garbage, empty, whitespace-only, NaN, Latin-1, trailing-garbage, 100k-deep, and 5000-digit-int bodies get 400 -32700 with `id: null`. Batches (two messages or empty) get a single 200 -32600 and run nothing. Unknown methods get -32601 echoing the id. Unknown tools and non-object arguments get -32602, while missing or null `arguments` count as `{}`. Non-JSON-RPC bodies (wrong `jsonrpc`, null/float/bool/object id, lone-surrogate id, int method, scalars) get 400 -32600 with `id: null`. Client responses get 202. `baseUrlPath` works, and its relative `data.url` resolves to the Arrow. No `Mcp-Session-Id` header is sent. |
| interact (I) | 20/20 + 10/10 | The MCP text is byte-identical to the HTTP body apart from `observed_at` (171,198 bytes each). The result holds only `content` and `isError`. `widget_state` and page switching work. `unknown_session`, `unknown_page` (with `pages` and `session_id` on a creating call), `unknown_key`, `invalid_value`, and unknown fields each equal the HTTP body. `session_id: null` or an int gives `invalid_request` ("Omit it to create a session") and creates nothing. An app exception gives `isError: false` and `status: "error"`. The trusted header maps to `st.user.email`, and `Cookie`, `Authorization`, and `Proxy-Authorization` are dropped from `st.context.headers`. Another identity gets `unknown_session`. `session_busy` works. `wait_timed_out` on an existing and on a creating session gives `isError: false` with `session_id` after about 2 s, and an only-`session_id` call then collects the run. After a mid-run client disconnect the next call collects the run, not `session_busy`. `agentMaxSessions` gives `too_many_sessions`, the same code as HTTP's 429. A `tools/call` sent as a notification gets 202 and runs nothing. |
| get_data (G) | 89/89 + 10/10 + 12/12 | **Tables:** Page 0 equals `data.preview.rows` exactly, including NaN, nullable ints, 2^60 ints, dates, tz timestamps, decimals, bytes, and unicode. The default limit is 500 rows. A wide table (60 columns) is cut at 26 rows / 39,961 characters per page, with `next_offset = offset + len(rows)`, and reassembles all 600 rows. Offsets past the end, including 10^12, give an empty page with `next_offset: null`. Integral floats are accepted. -1, "5", true, 1.5, null, 0, -3, false, "10", 2.5, and 1e400 give `invalid_request`. `st.table`, empty tables, line-chart Arrow, and a download with MIME `Application/Vnd.Apache.Arrow.Stream; x=1` all page as tables. **Other files:** image, audio, video, text, JSON, SVG, PDF, octet-stream, Latin-1 text, and non-decoding Arrow each get the right content type. **`url` forms:** see Issue 1 for the one miss. **Session checks:** foreign or unknown sessions get the `get_data`-specific `unknown_session` message, with no "Omit `session_id`". **Side effects:** no session is created, and no app code runs (the run log is unchanged). A parallel `get_data` during an in-flight `interact` answers in under 10 ms instead of `session_busy`. The deferred download callable never runs. A stale id gives the "gone" message. **TTL:** reads keep a 4 s session alive, and an expired session names "4 seconds". **Size cap:** a 4.3 MB PNG, 5.1 MB text, 2.6 MB of quotes (5.2 MB once escaped), and 3,749,900 binary bytes all give `result_too_large` in about 265-byte responses, while 3,700,000 bytes returns a 4,933,541-byte response. A 6 MB cell at row 150 ends the previous page at `next_offset: 150`, row 150 gives `result_too_large` ("Read on from offset 151"), and offset 151 reads on. |
| Discovery (D) | 8/8 | The enabled document lists `/_stcore/agent/mcp` with 200/202/400/403/413, and `info.description` mentions `mcp`. The disabled document lists it with only its 400 and omits the version. The `baseUrlPath` document lists `/prefix/sub/_stcore/agent/mcp`. All three documents pass `openapi-spec-validator`. With JavaScript disabled, the `<noscript>` text on `/`, `/prefix/sub/`, and `/page2` reads "one HTTP operation ... also an MCP server at `_stcore/agent/mcp` under the app's root URL" (screenshots `noscript_*.png`). The `Link` target resolved against the MCP URL is the OpenAPI document. `interact`'s `inputSchema` equals the OpenAPI `InteractRequest` with refs inlined. |
| Official clients (S) | 59/59 + TypeScript | **Python SDK 2.3.0**, `auto` and `legacy`, on A and on C (`baseUrlPath`): the `server/discover` probe falls back to `initialize`. Tools, annotations, `interact`, and a table page all work. Image, audio, resource, and text results parse as the SDK's `ImageContent`, `AudioContent`, `EmbeddedResource`/`BlobResourceContents`, and `TextContent`. Refused reads come back as `is_error`, and an unknown tool raises `MCPError(-32602)`. Only `POST` is sent, never with an `Origin`, and every response carries `Link`. Against the disabled server, `MCPError(-32600, 'not_available: ... server.enableAgentApi')` surfaces in both modes. **TypeScript SDK 1.32.2:** the same flow passes on A and C. Its `GET` stream probe gets the expected 405. The disabled server surfaces the `not_available` message (code 400). |
| Regression (R) | 7/8 | The HTTP `interact` route is unchanged: 200 snapshot with `Link`, GET 405, Origin 403, invalid JSON 400, empty body counts as `{}`, 413 over the limit. R7 (page-prefixed POST is a 405) is pre-existing; see Issue 2. Unit tests: `lib/tests/streamlit/runtime/agent`, `starlette_agent_mcp_test.py`, `starlette_agent_routes_test.py`, `starlette_static_routes_test.py`, and `media_file_manager_test.py` give 805 passed, 1 skipped. `make run-e2e-test agent_api_interact_test.py` gives 8 passed, including `test_mcp_clients_drive_the_app_and_read_its_data`. `IndexHtml.test.ts` gives 2 passed. |
| Performance (P) | 5/5 | A single wide-table page takes 3 ms. 16 clients × 5 pages in parallel finish in 0.22 s, with ping p95 at 3 ms. On a 160 MB Arrow table (4M rows), pages at offsets 100, 2,000,000, and 3,999,600 take 3 to 5 ms. 10 clients × 3 concurrent pages finish in 0.08 s, with ping p95 at 4 ms and max 20 ms, so the event loop is not blocked. |

### Failed checks
| ID | Scenario | Issue |
|---|---|---|
| O11 (×3), R7 | POST to `/page2/_stcore/agent/mcp`, `/nonexistent/...`, under `baseUrlPath`, and the interact route | Issue 2 |
| O1-TRACE, O1-PROPFIND | Methods outside `_ROUTE_METHODS` | Issue 4 |
| O1-FOO | Unknown method token | uvicorn rejects it with 400 before the app. Not a finding. |
| (manual) | `url` with a hyphenated extension | Issue 1 |
| (manual) | Trailing slash | Issue 3 |

### Blocked / not run
| Scenario | Reason |
|---|---|
| `read_unsupported` | Needs a custom `RuntimeConfig.media_file_storage`. Covered by unit tests only. |
| Hosted connectors (Claude.ai, ChatGPT), Claude Code `claude mcp add`, Cursor, VS Code, MCP Inspector, and whether hosted connectors send `Origin` | Need real accounts and a public URL. The spec's checklist already plans these as hand verification. |
| `make debug` (Vite dev proxy) path | Not exercised. The divergences doc says the SDK was run against `make debug`, and `vite.config.ts` proxies `^.*/_stcore/.*`. |

## Recommendations
1. Relax `_MEDIA_FILE_NAME` to accept any single extension the store produces (Issue 1), and add a unit test with a `-`/`_` extension.
2. Think about making the agent routes immune to the static mount for every method:
   - a 404 for non-GET methods on reserved suffixes (Issue 2);
   - no 301 for POST, or a 308 instead (Issue 3);
   - register all methods, or add a catch-all `Route` (Issue 4).
   All three are pre-existing and shared with `interact`, so a separate PR may fit better. They matter more for MCP, because `POST` is the only method MCP clients send and the use case is pasting a URL.
3. Optional: the connecting guide (docs follow-up) should say to use the URL without a trailing slash and under the app's root, not a page.

## Notes
- No library code was modified and nothing was committed. QA apps and scripts are in `work-tmp/qa/`. The TypeScript SDK was installed into `/tmp/qa-ts-mcp-sdk`, which was removed afterwards.
- Distinguishing pre-existing from new behaviour (Issues 2 to 4): the interact route on this branch behaves the same way, and this diff only adds `_stcore/agent/mcp` to `_RESERVED_STATIC_PATH_SUFFIXES` in the static-routes code. I did not run a nightly A/B.
- `st.image` re-encodes PNG and BMP bytes or paths to JPEG (`.jpg` URLs), so BMP/GIF/MP3/x-wav branches were tested through `st.download_button` with explicit MIME types.
