# MCP endpoint: spec divergences and implementation decisions

Spec: `work-tmp/agent-app-mcp-product-spec.md`. Plan: `work-tmp/reflective-coalescing-leaf-implementation-plan.md`.

## Resolved open questions (plan section 0, followed as decided except where noted)

1. `initialize` ignores an unsupported `MCP-Protocol-Version` header; `tools/list`, `tools/call`, and `ping` get HTTP 400 `-32600` echoing the id; `server/discover` is always 400 `-32600` echoing the id.
2. JSON that is not a JSON-RPC message (wrong/missing `jsonrpc`, no method and not a response, `null`/bool/float/lone-surrogate id, non-string method): HTTP 400 `-32600`, `id: null`.
3. Integral floats are accepted for `offset`/`limit` (`100.0` is `100`); booleans, fractions, strings, `offset < 0`, `limit < 1` are `invalid_request` (tables only). **Changed in review: `null` for `offset` or `limit` is the default (`0` and `500`), as omitting it is**, not `invalid_request` as decision 0.3 had it. `interact` documents that `null` in any field but `session_id` is the same as omitting it, models often send `null` for an optional argument, and refusing it on one tool but not the other would be inconsistent. `session_id: null` and `url: null` stay `invalid_request`. The `get_data` input schema types both bounds `["integer", "null"]` and says `null` is the same as omitting them, as the interact request schema types its optional fields.
4. Empty or whitespace-only body: HTTP 400 `-32700`, `id: null`.

## Divergences from the plan (not from the spec)

- **Image/audio `mimeType` is the normalized media type** (lowercased, parameters dropped, e.g. `IMAGE/PNG; foo=bar` -> `image/png`). The plan's decision 7 said "verbatim". Model APIs check these strings exactly, which is the reason the spec allow-lists the types at all. Embedded resources keep the stored type verbatim (a `charset` parameter matters there).
- **`MediaFileManager.read_file` does not take the manager's lock.** `add` holds that lock while it loads a file from disk (path-based `st.image`), so taking it on the event loop could stall every session; the `/media` route already reads storage without it, and one dict lookup sees a file whole or not at all.
- **`arguments: null` is handled like missing arguments (`{}`)**, not `-32602`. The spec's "a call without `arguments` is handled as `{}`" is read as covering `null`, which carries no arguments either and is what a client that serializes an unset optional field sends (the official Python client omits the field instead). Arguments of any other non-object type are `-32602`.
- **Unknown tool and non-object `arguments` share one `-32602` message** that names both tools and asks for an object, without echoing the caller's tool name.
- **Pre-parse refusal messages** are `"<code>: <existing route message>"` (e.g. `not_available: This app does not serve the agent API. ... server.enableAgentApi`). No `data` field, so no client mistakes the answer for a modern `-32022` refusal.
- **`unknown_session` from `get_data`** replaces both registry messages (unknown/expired/identity mismatch, and "app session is gone") with the `get_data`-specific text.
- **The protocol-mechanics module (`mcp.py`) owns the limits and versions; `protocol.py` imports them** to write the descriptions (plan had the descriptions import nothing from `mcp.py`). This keeps the dependency direction `protocol -> mcp` like `protocol -> interaction/errors`, so the descriptions are generated from the enforced values (`PAGE_ROWS`, `PAGE_CHARACTERS`, `MAX_RESULT_BYTES`, `PROTOCOL_VERSIONS`, `GET_DATA_FIELDS`).
- **The disabled OpenAPI notice** (`_DISABLED_NOTICE`) gained one clause saying the MCP server beside the document refuses every message.
- **`interaction._duration` was made public as `format_duration`** (the TTL in the `interact` description and the `get_data` `unknown_session` message, which reads `server.agentSessionTTL` itself, as the registry's message does); `json_encoding.dumps` and `json_encoding.response_body` were added, and the latter replaces the routes' `_render_json` (same bytes), so the routes and `mcp.py` share one renderer.
- **The real-runtime test helper** (`_served_app`/`_lifespan_with`) moved from `starlette_agent_routes_test.py` to `lib/tests/streamlit/web/server/starlette/agent_served_app.py` so both route test files share it.
- **A table whose rows cannot be converted to JSON** (a column neither Python nor Arrow's text cast can represent, such as a timestamp in an unknown time zone; the snapshot's preview of it is already empty and incomplete) is refused with `internal_error` and a message that says a retry fails the same way and to report that the rows cannot be read. It is logged at debug level, as `summarize_arrow` logs the same failure, instead of a traceback on every read. The spec does not cover this case. `read_unsupported` was not reused, because the spec defines it as the media store being unable to return bytes, and an embedded-resource fallback would hand the model base64 Arrow it cannot read. The `get_data` description lists `internal_error` (added in review).
- **Table rows are converted in chunks that start at one row and double, up to 100**, so a page of large cells converts at most about twice the rows it holds (added in review; the plan converted 100 rows at a time).
- **Audio aliases stay as stored** (after normalization): `audio/x-wav` and `audio/mp3` are not rewritten to `audio/wav` and `audio/mpeg`, and `audio/wave` stays an embedded resource, as the spec's type list says. Declined in review: model APIs disagree on the canonical form (OpenAI takes a `format` of `wav` or `mp3`; Gemini's docs list `audio/mp3`).

## Spec numbers that differ slightly

- `interact` description is ~2.2 KB (spec: "about 3 KB"); the whole `tools/list` (both descriptions plus input schemas, `json.dumps` default separators) is ~10.1 KB (spec: "about 9 KB"). A test keeps it under 12 KB.
- Size of the change: roughly 1,000 added lines of library code (mcp.py ~600 incl. docstrings and messages, protocol.py ~360 incl. the tool descriptions and the documented MCP operation, route ~230), above the spec's ~650 estimate. Tests are separate.

## Dependency

- `mcp` (official Python SDK) added to the root `pyproject.toml` `integration` dependency group (bare name; `uv lock` resolved `mcp 2.3.0`, adding `mcp-types`, `opentelemetry-api`, `sse-starlette`, `pywin32` on Windows). CI installs that group in the `py-integration-tests` job (`uv sync --group integration`) and runs only `require_integration` tests there, so the conformance test (`test_the_official_mcp_client_connects_and_uses_both_tools`) runs in CI.
- SDK 2.3.0's client defaults to `mode="auto"`: it probes `server/discover` at `2026-07-28` and falls back to `initialize` on our 400 `-32600`. The test covers `auto` and `legacy`, and asserts every request is a POST with no `Origin` (no GET stream, no DELETE, since no `Mcp-Session-Id` is issued).
- Locally, `--require-integration` refuses to run without Snowpark, so the conformance test was run by calling the test function directly (it passed), and the SDK was also connected to a live `make debug` server over real HTTP in both modes.

## Not done here (by design or needs a human)

- Hand verification against hosted connectors (Claude.ai / ChatGPT custom connectors), Claude Code's `claude mcp add`, Cursor/VS Code, and MCP Inspector, including whether hosted connectors send `Origin` and how they react to `/.well-known/oauth-protected-resource` answering with HTML (spec checklist; plan section 7).
- User-facing docs (connecting guide, API reference, deployment notes) and the embedded `developing-with-streamlit` skill: the plan defers these to the launch PR.

## QA follow-ups (work-tmp/reflective-coalescing-leaf-qa-report.md)

- Fixed: `get_data` now accepts any single extension on a media id (platform MIME databases yield extensions such as `.sfd-hdstx`), not only letters and digits.
- Fixed: a `POST` (or any non-GET method) to a reserved path under a page's URL, such as `/page2/_stcore/agent/mcp`, is a 404 rather than the static files' 405, as the spec requires. This also applies to the other reserved paths. At the app's root (the mount-relative path is exactly a reserved suffix), the static files' answer is unchanged: `POST /_stcore/health`, which the health route does not take, stays a 405 with `Allow: GET, HEAD`.
- Left as existing behavior: `/_stcore/agent/mcp/` (trailing slash) answers the static server's 301 redirect, which MCP SDKs do not follow for a POST; and rare methods such as `TRACE`/`PROPFIND` reach the static server (405 `Allow: GET, HEAD`, no `Link`). Both affect every route equally and are outside this change.
