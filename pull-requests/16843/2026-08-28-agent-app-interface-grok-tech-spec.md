---
author: lukasmasuch
created: 2026-08-28
---

# Agent interface — architecture

## Summary

Implement the [product spec](./product-spec.md) as a new **Agent Session
protocol** on top of the existing `Runtime` / `AppSession` / `ScriptRunner`
path — not on `st.testing.v1.AppTest`. An `AgentSessionClient` satisfies
`SessionClient`, buffers `ForwardMsg`s, and materializes a snapshot at
`script_finished`. REST and MCP are thin adapters over that snapshot plus
`Runtime.handle_backmsg`.

This spec is the *how*. Product decisions (stable inspect/act, content
dialect, opt-in, no session_state dump) live in the product spec.

## Problem

Three technical facts constrain the design:

1. **The backend does not keep a render tree.** `DeltaGenerator` enqueues
   protobuf deltas; `AppRoot` lives in the frontend. Any agent surface must
   rebuild a tree from `ForwardMsg`s the same way AppTest
   (`parse_tree_from_messages`) and the React client already do.

2. **Legal inputs are an output of the last run.** Widget protos in the
   tree (plus `WidgetStates` / serdes) define what the next
   `BackMsg.rerun_script` may contain. There is no static OpenAPI of the
   app.

3. **AppTest is the wrong hosted runtime.** It is an in-process
   `LocalScriptRunner` with a mock upload dir, fake user info, incomplete
   element classes (everything unknown — including Vega-Lite, Plotly,
   audio, video, maps, components — becomes `UnknownElement`), no
   `Runtime` session lifecycle, and no media URLs. Using it for MCP would
   fork behavior from the app humans run.

We need one snapshot pipeline, one widget-value codec, and a
`SessionClient` that is not a WebSocket.

## Proposal

### Layering

```
┌─────────────────────────────────────────────────────────────┐
│  Adapters: REST /_stagent/v1 │ MCP HTTP │ MCP stdio CLI     │
├─────────────────────────────────────────────────────────────┤
│  Agent protocol: open / inspect / act / get_resource / close│
├─────────────────────────────────────────────────────────────┤
│  Snapshotter: ForwardMsg[] → AgentTree → document+catalog   │
│  Codec: action ids + JSON values ↔ WidgetStates proto       │
├─────────────────────────────────────────────────────────────┤
│  Runtime.connect_session(AgentSessionClient)                │
│  AppSession + ScriptRunner + SessionState + media/uploads   │
└─────────────────────────────────────────────────────────────┘
```

No new protobuf is required for v1. Agents never see `ForwardMsg`. We
translate at the snapshot/codec boundary. If a future native websocket
client wants the same payload, that can be a `ForwardMsg` type — not v1.

### AgentSessionClient

`Runtime.connect_session` already takes a `SessionClient` (the websocket
handler is one implementation). Add a client that:

- `enqueue(msg)`: append to an in-memory list (respect `ref_hash` by
  resolving against a per-session msg cache, same as the frontend
  `ForwardMsgCache`).
- On `script_finished` / compile error / exception: snapshot the
  accumulated deltas, replace the published inspect payload, and set an
  `asyncio.Event`.
- Implements enough of heartbeat / disconnect that session TTL still
  runs. Agent HTTP traffic counts as activity.

`open`:

1. `connect_session(client=AgentSessionClient, user_info=…)`
2. Send an initial `BackMsg(rerun_script=ClientState(context_info=defaults))`
3. Await snapshot event (timeout → 504)
4. Return inspect JSON + `session_id`

`act`:

1. Merge `set` / `trigger` into a `WidgetStates` using the last snapshot's
   id map (user key / fallback id → element id + serde)
2. `handle_backmsg(session_id, BackMsg(rerun_script=ClientState(
     widget_states=…, page_script_hash=…, fragment_id=…, context_info=…
   )))`
3. Await the next snapshot

`AgentSessionClient` must not call `handle_backmsg` re-entrantly: a second
`act` while a run is in flight returns 409.

This reuses callbacks, `st.rerun`, fragments (once `fragment_id` is
plumbed), media file manager, uploaded file manager, pages, and auth
`user_info` unchanged.

### Snapshotter (extract from AppTest)

`parse_tree_from_messages` in
`lib/streamlit/testing/v1/element_tree.py` is the seed, but it should not
stay testing-only. Extract a runtime-neutral tree builder:

- Input: `Sequence[ForwardMsg]` (one run, after queue clear on
  `SCRIPT_STARTED` — same retain rules as `ForwardMsgQueue.clear` for
  fragment reruns).
- Output: a walkable tree of typed nodes (elements + blocks), including
  types AppTest currently skips: `vega_lite_chart`, `plotly_chart`,
  `graphviz_chart`, `deck_gl_json_chart`, `audio`, `video`, `html`,
  `iframe`, `bidi_component`, `component_instance`, `progress`, etc.

AppTest then becomes a consumer of this tree (behavior-preserving
refactor). The agent snapshotter is another consumer: it walks the tree
into `{document, actions, resources}`.

Do not try to keep a live tree inside `DeltaGenerator` during the run.
Enqueueing is a hot path; snapshotting once per finished run is enough
(agents need the completed page, not every spinner frame). Streaming
later can emit partial snapshots on a timer without changing DG.

### Action catalog and WidgetStates codec

For each widget node:

```
Action = {
  id,          # key= or fallback
  element_id,  # internal, never serialized to the agent
  kind,        # selectbox, button, …
  label, help, disabled,
  value,       # deserialized current value (JSON-safe)
  trigger,     # bool — button / chat_input / form submit
  form_id,     # group form fields
  fragment_id, # if present on delta metadata
  schema,      # JSON Schema fragment
}
```

Value encoding must go through existing widget **serdes** (the same
objects AppTest and the frontend use). Never write raw
`session_state[key] = …` as the act path: that bypasses min/max, option
membership, and trigger reset semantics.

Fallback ids: `{kind}:{slug(label)}`, disambiguate with `#2`. If label is
empty (`label_visibility="collapsed"`), require `key=` or use a short
hash of `element_id` so the catalog still has a handle.

Triggers: `act.trigger` is a single action id. The codec sets
`trigger_value` / `chat_input_value` / `string_trigger_value` as
appropriate. Multiple triggers in one rerun are invalid (409).

Forms: if any `set` key belongs to a `form_id`, require that `trigger` is
that form's submit button (or reject). This approximates frontend "values
are held until submit" without implementing a second WidgetStateManager.

Pages: `Navigation` / `page_info_changed` ForwardMsgs populate
`inspect.pages`. `act.page` sets `ClientState.page_script_hash` /
`page_name` the same way the frontend does on `st.navigation` clicks.

### Content projection

Implemented as a pure function `tree → document: str` plus a resource
index. Keep it boring and table-driven (one renderer per node kind).

Size budgets (config later; constants in v1):

- Vega-Lite / Plotly spec inlined in `document` only if under ~8 KiB;
  otherwise stub + resource id.
- Dataframe preview: 30×12, cells truncated; Arrow stays in
  `get_resource`.
- Images: MCP may attach small images as content blocks; REST uses
  `/_stagent/v1/sessions/{id}/resources/{rid}` which can wrap the existing
  `/media/*` bytes with session auth.

`get_resource` is also how we reuse **lazy dataframe chunks**
(`BackendOperationRequest.dataframe_chunk`) without teaching agents the
internal op protocol.

### HTTP routes

Reserved prefix `/_stagent/*` (same protection as `/_stcore/*` in
`st.App` route conflicts). Suggested v1:

| Method | Path | Purpose |
|--------|------|---------|
| `POST` | `/_stagent/v1/sessions` | `open` |
| `GET`  | `/_stagent/v1/sessions/{id}` | `inspect` |
| `GET`  | `/_stagent/v1/sessions/{id}/schema` | JSON Schema of current `set` object |
| `POST` | `/_stagent/v1/sessions/{id}/act` | `act` |
| `GET`  | `/_stagent/v1/sessions/{id}/resources/{rid}` | bytes / JSON |
| `POST` | `/_stagent/v1/sessions/{id}/uploads` | file_uploader (v1.1) |
| `DELETE` | `/_stagent/v1/sessions/{id}` | `close` |
| `POST` | `/_stagent/mcp` | MCP Streamable HTTP |

Config: `server.enableAgentApi` (bool, default `False`). When false, all
of the above 404 so we do not advertise the surface.

JSON Schema at `GET …/schema` is generated from `actions`: value widgets
become properties of `set`; trigger ids become an enum on `trigger`.
This is a view — MCP does not use it.

### MCP adapter

Stable tools, no `list_changed` gymnastics:

- `open_session(context?) → inspect payload`
- `inspect_app(session_id) → inspect payload`
- `act_on_app(session_id, set, trigger?, page?) → inspect payload`
- `get_resource(session_id, resource_id, offset?, limit?)`
- `close_session(session_id)`

stdio CLI `streamlit mcp app.py` starts the normal server bound to
localhost (or in-process Runtime without serving the frontend — nice to
have, not required if we already start `streamlit run`). Prefer one
codepath with the frontend still available; waste is one static mount,
gain is easier "open this URL if you want to watch" later.

Do not add `mcp` as a required runtime dependency if we can speak
Streamable HTTP with Starlette. If the official SDK saves a large amount
of spec edge-case work, gate it on `streamlit[mcp]`.

### Why not a new ForwardMsg type for agents

Agents should not speak protobuf. Keeping the agent payload JSON lets us
evolve projection without a proto compile, and keeps MCP/REST identical.
Internal snapshot code is the only protobuf consumer besides the existing
frontend.

### Testing strategy

- Unit-test snapshot projection from recorded `ForwardMsg` lists (golden
  markdown + catalog for a small gallery app).
- Unit-test codec: JSON values round-trip through each widget serde.
- Python tests that `open` → `act` → `inspect` against a real Runtime in
  process (pattern already used in `app_session_test.py`), not Playwright.
- One Playwright test that `enableAgentApi=false` hides routes, and that
  a human UI session is unaffected by an agent session on the same server.
- Do not make e2e browser tests the primary coverage for inspect/act.

### Platform notes

- **Community Cloud / self-host:** routes are just more Starlette paths.
- **SiS / some embeds:** host may not forward `/_stagent`; out of v1.
- **`st.App` middleware:** agent routes sit behind user middleware, so
  existing auth middleware applies — desirable.
- **CORS:** mutating routes follow `server.enableXsrfProtection` /
  `enableCORS`. MCP from a browser needs an explicit story (token header
  rather than cookie) to avoid CSRF.

## Alternatives considered

**AppTest as the engine.** Fast to ship a demo; permanently wrong
lifecycle and coverage. Rejected for hosted; parser extraction is the
takeaway.

**Translate agent calls into Playwright against the live app.** We
already can; this spec exists to not do that. Still the fallback for
custom components.

**Maintain a parallel element tree in `DeltaGenerator._enqueue`.** Would
make snapshots easier and would duplicate `AppRoot` in Python on the
hottest path in the library. Rebuild-from-msgs is proven (AppTest,
frontend).

**One generated FastAPI route per widget, regenerated each run.** OpenAPI
clients cannot consume a schema that mutates under them without a session
header and constant rediscovery. The catalog-in-inspect model is the same
information with less ceremony. `GET …/schema` is enough for the
"generated form" crowd.

**WebSocket-only agent protocol (send JSON on `/_stcore/stream`).** Mixes
two clients on a proto designed for the React app. HTTP request/response
matches inspect/act; use SSE later for progress.

**Execute arbitrary Python against the session.** Unsafe and unbounded.
Widget codec only.

## Open implementation questions

These do not block the product direction; they should be settled in the
implementation PR:

1. Exact size caps for inlined charts/tables.
2. Whether v1 fragment reruns are targeted or always full-app.
3. Whether `streamlit mcp` starts the full web server or an in-process
   Runtime without static assets.
4. MCP dependency vs. hand-rolled Streamable HTTP.
5. Bearer token vs. cookie for non-localhost HTTP.
