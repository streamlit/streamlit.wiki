---
author: lukasmasuch
created: 2026-08-28
---

# Agent interface for Streamlit apps — architecture

## Summary

How to serve a Streamlit app to a headless client: an `AgentSessionClient` that implements
the existing `SessionClient` protocol against the real `Runtime`, a document renderer that
turns the resulting element tree into compact Markdown, and a thin HTTP/MCP surface over
both. See [`product-spec.md`](./product-spec.md) for the problem, the user-facing API, and
the options considered at the product level. This document covers the *how* and the
technical alternatives.

## Problem

Everything needed to serve an app headlessly already exists in the codebase, but nothing
connects the pieces:

- `SessionClient` (`lib/streamlit/runtime/session_manager.py:63`) is a one-method
  `Protocol` — `write_forward_msg(msg)` plus an optional `client_context`. Its only
  implementation is `StarletteSessionClient`, which is WebSocket-specific.
- `Runtime.connect_session()` already takes a `session_id_override`, documented for
  "when the service that a Streamlit Runtime is running in wants to tie the lifecycle of a
  Streamlit session to some other session-like object that it manages"
  (`runtime.py:408`). That is exactly this use case.
- `Runtime.does_script_run_without_error()` (`runtime.py:619`) already constructs a
  throwaway `AppSession`, requests a rerun, and waits — with **no** `SessionClient`, so it
  discards every ForwardMsg and can only return 200/503. It is the shape of the solution
  with the interesting part removed.
- `AppTest` (`lib/streamlit/testing/v1/`) already reconstructs an element tree from deltas
  and synthesizes `WidgetStates`, but against a `MagicMock(spec=Runtime)` and with
  process-global mutation.
- Nothing anywhere converts an element tree to text. A search for `to_markdown`,
  `as_text`, `render_text`, and similar across `lib/` returns nothing. The closest artifact
  is `element_tree.repr_`, which deliberately omits content (`value` is a property, not a
  dataclass field, so it never appears).

So the work is: one new `SessionClient`, one new renderer, one route module, and a
capability registry to keep element coverage honest.

## Proposal

### Architecture

```mermaid
flowchart TB
    subgraph Client["Agent"]
        MCP[MCP client]
        HTTP[HTTP client]
    end

    subgraph Routes["starlette_agent_routes.py"]
        Manifest["GET /_stcore/agent/app"]
        Query["POST /_stcore/agent/query"]
        McpRoute["POST /_stcore/agent/mcp"]
    end

    subgraph New["New components"]
        ASC[AgentSessionClient]
        Store[AgentSessionStore]
        Doc[DocumentRenderer]
        Reg[CapabilityRegistry]
    end

    subgraph Existing["Existing runtime (unchanged)"]
        RT[Runtime]
        AS[AppSession]
        SR[ScriptRunner]
        SS[SessionState]
    end

    MCP --> McpRoute --> Query
    HTTP --> Manifest & Query
    Query --> Store --> ASC
    ASC -->|connect_session / handle_backmsg| RT
    RT --> AS --> SR --> SS
    AS -->|write_forward_msg| ASC
    ASC -->|ForwardMsgs| Doc
    Doc --> Reg
    Doc -->|document + inputs| Query
```

Nothing in the runtime changes. The agent interface is a second `SessionClient`
implementation plus a second renderer of the same message stream.

### `AgentSessionClient`

```python
class AgentSessionClient:
    """A SessionClient that accumulates ForwardMsgs for one run instead of
    writing them to a socket."""

    def write_forward_msg(self, msg: ForwardMsg) -> None:
        self._messages.append(msg)
        if msg.WhichOneof("type") == "script_finished":
            self._run_complete.set()

    @property
    def client_context(self) -> ClientContext | None:
        return self._context  # headers/cookies/IP from the originating HTTP request
```

Mechanics, and why each one works:

- **Delivery is pull-based, so nothing needs to change.** The runtime's main loop calls
  `flush_browser_queue()` on every active session every
  `MESSAGE_FLUSH_INTERVAL_SECS = 0.005` and pushes results through
  `client.write_forward_msg()` (`runtime.py:715`, `runtime.py:779`). The agent client is
  just another destination.
- **`write_forward_msg` is synchronous and called on the event-loop thread.** Appending to
  a list and setting an `asyncio.Event` is safe there;
  `StarletteSessionClient.write_forward_msg` does the same thing with an `asyncio.Queue`.
- **Serialization is skipped.** `StarletteSessionClient` calls `serialize_forward_msg`;
  the agent client keeps the in-memory protos, avoiding a serialize/parse round trip and
  the `server.maxMessageSize` rewrite path.
- **`connect_session` / `handle_backmsg` / `disconnect_session` are event-loop-only**
  (documented "Threading: UNSAFE" at `runtime.py:422`, `512`, `536`). All three are called
  from inside the Starlette async handler, which runs on that loop.
- **The first run must be requested explicitly.** `connect_session()` does not start the
  `ScriptRunner`; the browser's first `BackMsg.rerun_script` does
  (`AppSession.request_rerun` → creates the runner). The agent client sends the same
  `BackMsg`, as `AppTest` effectively does.

### One request, one run

```python
async def query(request):
    session_id, client = await store.acquire(request)      # new or resumed
    client.begin_run()

    back_msg = BackMsg(rerun_script=build_client_state(
        widget_states=serialize_inputs(inputs, client.last_tree),
        page_script_hash=resolve_page(page),
        context_info=default_context_info(),
    ))
    runtime.handle_backmsg(session_id, back_msg, client=client)

    await client.wait_for_run(timeout=timeout)             # script_finished
    tree = client.build_tree()                             # delta_path reconstruction
    return AgentQueryResponse(
        document=DocumentRenderer(tree).render(format),
        inputs=collect_inputs(tree),
        events=client.take_events(),
    )
```

Three details that need care:

1. **`ClientState.context_info`** is normally populated by the frontend (timezone, locale,
   URL, `color_scheme`, `is_embedded`). The agent client supplies defaults so
   `st.context.theme.type` and friends return sensible values rather than `None` for every
   session. The HTTP request's own headers flow through `client_context`, so
   `st.context.headers` reflects the agent's request.
2. **Completion is `script_finished`, not "the queue went quiet."** `AppTest` waits for
   its own `SHUTDOWN` event; over HTTP the signal is the `script_finished` ForwardMsg,
   which arrives after `st.rerun()` loops resolve. An app with a `run_every` fragment or a
   long `st.rerun()` cycle may never reach a settled state, so the timeout must return the
   current document with `status: "running"` rather than erroring.
3. **Widget serialization reuses production serdes.** `AppTest` already imports
   `SliderSerde`, `DateInputSerde`, `SelectSliderSerde`, and the rest to guarantee value
   round-tripping (`element_tree.py:41`). The agent interface must do the same, and must
   *not* re-implement value coercion — that is the source of AppTest bugs like
   [#10550](https://github.com/streamlit/streamlit/issues/10550) (formatted label vs. app
   value).

### Session store

```python
@dataclass
class AgentSession:
    handle: str            # opaque, unguessable; NOT the Streamlit session id
    session_id: str
    client: AgentSessionClient
    last_tree: ElementTree  # for name→element-id resolution and diffing
    last_used: float
```

- **Stateless mode** connects, runs, renders, and disconnects within the request. No entry
  is stored. This is the default and the only mode that works without sticky sessions,
  because `Runtime` is a process singleton with in-memory sessions
  (`MemorySessionStorage`).
- **Session mode** keeps the `AgentSessionClient` attached, so the `AppSession` stays
  *active* rather than relying on the `server.disconnectedSessionTTL` reconnect window.
  A background sweep closes sessions past `agentSessionTTL` (proposed default 300s) and
  enforces `maxAgentSessions`.
- **The handle is not the session id.** Streamlit session ids already appear in
  `/_stcore/upload_file/<session_id>/<file_id>` URLs and are not treated as secrets, so
  the agent handle is a separate random token mapped server-side. This also lets the
  server rotate the underlying session (e.g. after a crash) without invalidating the
  handle.

### Document renderer

A visitor over the reconstructed tree, driven by a per-element-type renderer table.

**Tree reconstruction** reuses AppTest's proven approach: seed `main`/`sidebar`/`event`
containers, walk `metadata.delta_path`, create placeholder blocks for paths that arrive
before their parents, and adopt placeholder children when the real block shows up
(`element_tree.py:2700`). Two fixes are required relative to AppTest:

- **Non-delta ForwardMsgs must not be dropped.** AppTest's parser skips them at
  `element_tree.py:2553` (`if not msg.HasField("delta"): continue`), throwing away
  `new_session`, `navigation`, `page_info_changed`, and `page_not_found`. The agent
  interface needs those for the manifest's page list, the current page, and navigation
  results.
- **`new_transient` deltas** (spinners) carry the app's "still working" state and should
  become a `status` signal rather than being skipped.

**Element coverage** comes from the capability registry, which assigns each of the current
55 `Element.proto` and 12 `Block.proto` variants a tier:

| Tier | Meaning | Examples |
|---|---|---|
| **Settable** | Renders, and an agent can assign a value | All input widgets, `button`, `chat_input`, `pagination`, selectable `dataframe`/charts |
| **Readable** | Renders faithfully as text | `markdown`, `heading`, `text`, `code`, `alert`, `metric`, `json`, `table`, `exception`, `toast` |
| **Summarized** | Renders as a described placeholder plus a resource URL | `dataframe`, `vega_lite_chart`, `plotly_chart`, `deck_gl_json_chart`, `graphviz_chart`, `imgs`, `audio`, `video`, `html`, `iframe` |
| **Opaque** | Type and `key` only, with an explanation | `component_instance`, `bidi_component`, `balloons`, `snow`, `skeleton`, `favicon` |

`st.mermaid_chart` needs no entry: it already emits a `markdown` element wrapping the
diagram in a ` ```mermaid ` fence (`mermaid_chart.py:87`), so it passes through the
readable tier unchanged. That is the shape to aim for generally — the closer an element
already is to Markdown, the less work the renderer does.

A CI check fails when a proto variant has no registry entry — the same mechanism the app
testing spec proposes, and the reason the two specs should share one registry rather than
two. The failure mode to design out is AppTest's `UnknownElement`, whose `value` property
raises `AttributeError` for `st.html` and `KeyError` for `st.link_button` because it
guesses at proto shape. "Opaque" must be an explicit, well-typed outcome.

**Summarized elements** need per-type summarizers, which is where most of the
implementation cost lives:

- `vega_lite_chart`: parse the spec, report `mark`, encodings with field and type, series
  names from the color/detail channel, row count, and per-axis extents. The spec often
  embeds its data; extents are cheap to compute and are usually what the agent wants.
- `plotly_chart` / `deck_gl_json_chart`: report trace types, names, and point counts. Do
  not attempt semantic interpretation of arbitrary Plotly JSON.
- `dataframe`: column names and dtypes from the Arrow schema, row count, and a head of
  N rows as a Markdown table. `lazy_data.initial_chunk` already provides a bounded head
  without materializing the full frame. Note the AppTest precedent
  (`lazy_df_source.py:423`) of forcing eager data under `global.appTest`; the agent
  interface should *not* copy that — staying lazy is the point.
- media: URL, MIME type, and any caption or alt text.

**Resource URLs** (`/_stcore/agent/resource/<token>`) serve full chart specs and full
dataframes as CSV or Arrow. Tokens are random, scoped to the session (or to the response
in stateless mode), and short-lived, so a document is not a capability grant to arbitrary
app data.

**Diffing** is an available optimization: because the previous document is retained per
session, the response can carry a unified diff instead of a full document
(`include: "changes"`). This is a real advantage over browser automation, where the agent
must re-read the page. It is a Phase 2+ concern, not a correctness requirement.

### MCP adapter

A thin translation layer, not a protocol implementation:

- `describe_app` → `GET /_stcore/agent/app`, annotated `readOnlyHint: true`.
- `query_app` → `POST /_stcore/agent/query`, with the `session` handle as the documented
  state handle per the spec's [stateful tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
  guidance.
- Do **not** declare `tools.listChanged`. The tool list is static by construction.
- Return the document as `content` (text) and the structured fields as
  `structuredContent` with an `outputSchema`, so both text-oriented and schema-oriented
  clients work.
- Media and full dataframes are returned as **resource links**, not inline blobs.

Use the official `mcp` Python SDK behind a `streamlit[mcp]` extra rather than hand-rolling
JSON-RPC. MCP has revised significantly and repeatedly (elicitation reworked, then
`notifications/elicitation/complete` removed in 2026-07-28; per-resource subscriptions
replaced by `subscriptions/listen`; `CacheableResult` with mandatory `ttlMs`/`cacheScope`
added). Owning that churn inside Streamlit's release cycle is the worse trade. The stable
public contract is therefore the **HTTP surface and the document format**; MCP is an
adapter whose supported protocol revision is documented and allowed to move.

### Configuration

| Option | Default | Notes |
|---|---|---|
| `server.enableAgentInterface` | `false` | Master switch. Also settable via `st.App(agent_interface=True)`. |
| `server.agentInterfaceToken` | `None` | Bearer token required on every agent request. **Sensitive** (cannot be set via CLI parameter), like `server.cookieSecret`. |
| `server.maxAgentSessions` | `10` | Concurrent session-mode sessions. |
| `server.agentSessionTTL` | `300` | Idle seconds before a session-mode session is closed. |
| `server.agentRunTimeout` | `30` | Seconds to wait for `script_finished` before returning `status: "running"`. |

Phase 1 should ship these `visibility="hidden"` with an "experimental Streamlit internal
API" note, following the `server.scriptHealthCheckEnabled` and
`server.trustedUserHeaders` precedent, since there is no formal experimental-config flag.

### Security model

This is the highest-risk part of the design, and each control exists for a specific reason.

| Threat | Control |
|---|---|
| **Unauthenticated app execution.** The endpoint runs the app's code, with the app's credentials, on request. | Off by default. When enabled with no `agentInterfaceToken`, bind to loopback only and log a warning. Platforms (Community Cloud, SiS) must opt in explicitly. |
| **XSRF is the wrong tool here.** The double-submit cookie in `_streamlit_xsrf` exists to stop a *browser* being used as a confused deputy; a non-browser client has no ambient credentials to abuse. | Do not require the XSRF handshake (which today needs a `GET /_stcore/health` first). Require the bearer token instead, checked with `hmac.compare_digest`. Reject the request if `Origin` is present — a browser should not be reaching this endpoint. |
| **Prompt injection.** App content, and anything the app read from a database or an upload, becomes input to the calling model. | Document it prominently. The document format must delimit app content unambiguously — this is a reason to prefer fenced blocks with a reserved `st:` info string over free-form inline annotations. |
| **Destructive actions.** A `button` may delete a record. | Never annotate `query_app` `readOnlyHint`. Surface `destructive` on inputs (author-declared in a later phase; conservatively `null`/unknown in Phase 2) so hosts can gate confirmation. |
| **Resource exhaustion.** Each session-mode session is a real `ScriptRunner` thread; each run can be arbitrarily expensive. | `maxAgentSessions`, `agentSessionTTL`, `agentRunTimeout`, and a request rate limit. Stateless mode holds no session between requests. |
| **Data exfiltration via resource URLs.** A chart spec or full dataframe is app data. | Random, session-scoped, short-lived tokens. No enumerable ids. Never expose `/media/*` ids that were not referenced by that session's document. |
| **Identity confusion.** `st.user` comes from a signed cookie set by the browser OIDC flow, which an agent cannot complete. | Agent sessions have no `st.user` identity by default. Document that the app therefore runs with app-level privileges, and that `server.trustedUserHeaders` is the supported way for a trusted proxy to attach identity. |
| **Path/route conflicts.** | `/_stcore/*` is already a reserved prefix that user `st.App` routes cannot override (`starlette_app.py:86`). Add the new paths to `_RESERVED_STATIC_PATH_SUFFIXES` so a 404 is a 404 rather than an `index.html` fallback, and to the `PathSecurityMiddleware` safe paths. |

One operational note for reviewers: connecting an `AgentSessionClient` flips
`RuntimeState` to `ONE_OR_MORE_SESSIONS_CONNECTED`, which changes the main loop's behavior
and what `/_stcore/health` reports. Session-mode sessions must therefore be swept
aggressively, or an idle agent session will make an app with no users look busy.

The design deliberately introduces no new cookie. Bearer tokens are passed in a header, so
none of the Community Cloud proxy cookie-allowlist constraints documented in
`starlette_server_config.py:21` apply.

## Alternatives considered

Product-level alternatives (documentation only, browser automation, author-declared tools,
read-only export) are in [`product-spec.md`](./product-spec.md#options-considered). This
section covers the implementation choices.

### Build on `AppTest` instead of the real runtime

Reuse `LocalScriptRunner` and expose it over HTTP.

- **Pros:** The tree parser, widget serdes, and interaction verbs already exist; no new
  `SessionClient`; fastest path to a prototype.
- **Cons:** Fatal for a server. `AppTest._run()` mutates `Runtime._instance`,
  `streamlit.secrets`, `PagesManager.uses_pages_directory`, `config.get_option` (patched),
  and `sys.modules["__main__"]` on every run, so two concurrent requests corrupt each
  other. It also has no real `Runtime`, so `media_file_mgr` is a per-run
  `MemoryMediaFileStorage` under `/mock/media`, caches leak across instances, and fragment-
  scoped reruns cannot be initiated at all (`RerunData.fragment_id` is never set). Its
  fidelity gaps are exactly what the app testing spec is trying to fix. Serving an app
  through a mocked runtime would inherit that whole backlog.

Reject as the execution engine; reuse its *tree parser* and *serde* patterns.

### Reuse the existing WebSocket instead of adding HTTP routes

Have the agent speak `/_stcore/stream` directly, or add a `BackendOperationRequest` payload.

- **Pros:** No new transport; `BackendOperationDispatcher.register()` already provides a
  clean request/response channel that does not trigger a rerun
  (`backend_operation_handler.py:182`).
- **Cons:** Forces every agent to implement Streamlit's protobuf protocol, subprotocol
  token handshake, and message caching — the opposite of the goal. Backend operations are
  also hard-bound to a session that the browser created (`app_session.py:1112` rejects
  `session_id` mismatches). And a long-lived WebSocket is the wrong shape for stateless,
  load-balanced, one-shot calls.

Reject as the primary transport. Worth revisiting for *streaming* observations in a
follow-up, where SSE or the existing socket both become plausible.

### Return JSON instead of Markdown

Return the element tree as structured JSON and let the client render it.

- **Pros:** Unambiguous, versionable, no format to design; trivially machine-parseable.
- **Cons:** Two to four times the tokens for the same information, and models read prose
  better than they read deeply nested JSON — the reason Playwright MCP switched to
  accessibility snapshots (~200–400 tokens) over DOM dumps. It also loses the
  human-readability that makes the document useful for debugging and for the `content`
  view.

Rejected as the primary format, but the response envelope stays JSON and carries the
structured `inputs` list, so schema-oriented clients are not forced to parse the document.

### A Playwright-style indented tree instead of Markdown

Emit `role "name" ref=e5` lines for everything, including content.

- **Pros:** Maximally compact; proven; one uniform grammar.
- **Cons:** It is designed for a DOM where content *is* structure. Streamlit's content is
  already Markdown authored by the app developer, so re-encoding it into a tree destroys
  formatting the author chose deliberately and that models parse natively (tables, code
  fences, emphasis).

Adopted as the `outline` view — where structure genuinely is the point — and shared with
`AppTest.snapshot()`. Not adopted as the default.

### Per-session generated tool schemas

Generate one MCP tool per currently rendered widget, refreshed with
`notifications/tools/list_changed`.

- **Pros:** The most natural-looking mapping; the agent sees "set_country" instead of a
  generic verb; strongest IDE/host affordances.
- **Cons:** Prohibited by the MCP specification — `tools/list` "MUST NOT vary
  per-connection or as a side effect of other requests on the connection"
  ([2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)) —
  and a widget-derived list violates both clauses. Beyond compliance, it breaks client-side
  tool caching, thrashes the model's prompt cache on every rerun, and cannot express
  ordering or dependencies between widgets. The spec's own remedy is the stateful-tools
  handle pattern.

Reject. Dynamism belongs in the tool *result*.

### Widget addressing by element id or delta path

Address widgets by their computed `element.id` or by `delta_path`.

- **Pros:** Exact and already unique; no name derivation.
- **Cons:** Element ids are hashes over the widget's parameters, so an id changes when the
  author edits a label — an agent's cached reference silently breaks. Delta paths shift
  whenever conditional rendering changes, which is
  [#13163](https://github.com/streamlit/streamlit/issues/13163). Neither is meaningful to
  a model.

Reject as the public addressing scheme; both remain the internal resolution target behind
`key` / derived name / `ref`.
