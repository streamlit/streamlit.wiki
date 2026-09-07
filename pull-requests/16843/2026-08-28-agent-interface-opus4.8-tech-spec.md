---
author: lukasmasuch
created: 2026-08-28
---

# Agent interface — architecture

## Summary

This tech spec describes how to implement the [agent interface](./product-spec.md): a
headless way for AI agents to read a Streamlit app's content as text and drive it via an
auto-generated action schema, exposed over MCP and REST. The design **reuses three
existing subsystems** rather than inventing new ones: (1) the headless script-execution
path behind `AppTest`/`LocalScriptRunner`, (2) the `ForwardMsg → element tree` transform
in `lib/streamlit/testing/v1/element_tree.py`, and (3) the `st.App` Starlette/ASGI
routing + `SessionClient`/`SessionManager` runtime abstractions. The net-new pieces are a
**headless `SessionClient`**, a **Markdown/structured serializer**, an **action-schema
generator**, and a thin **transport layer** (REST routes + a built-in MCP server).

## Problem

The [product spec](./product-spec.md) covers the "why". The technical constraints:

- The only client↔app channel is the `/_stcore/stream` WebSocket
  (`starlette_websocket.py`); all HTTP routes are infra (health/media/upload/component).
  We need a browser-free way to run a session, collect its `ForwardMsg`s, and feed
  `WidgetStates` back in.
- Streamlit's rerun/state/caching semantics must be preserved (an agent session must
  behave like a browser tab), so we cannot fork execution logic — we must run the real
  `ScriptRunner` under a real `AppSession`.
- MCP expects a relatively stable tool list, but a Streamlit app's action space changes
  on every rerun. The transport must bridge that impedance mismatch.
- Security: this opens a non-browser execution surface and must be off by default and
  gated by the same auth/middleware as the app.

## Proposal

### Component overview

```mermaid
flowchart TB
    subgraph Transport["Transport layer (Starlette routes on st.App)"]
        MCP["MCP server<br/>/_stcore/mcp"]
        REST["REST API<br/>/_stcore/agent/*"]
    end
    subgraph Core["Agent core (new)"]
        AM["AgentSessionManager"]
        SER["ContentSerializer<br/>(element tree → Markdown)"]
        SCH["ActionSchemaBuilder<br/>(widgets → JSON Schema)"]
        APP["ActionApplier<br/>(values → WidgetStates)"]
    end
    subgraph Runtime["Existing runtime (reused)"]
        RT["Runtime"]
        AS["AppSession + ScriptRunner"]
        HC["HeadlessSessionClient<br/>(new SessionClient impl)"]
        ET["parse_tree_from_messages<br/>(element_tree.py)"]
    end

    MCP --> AM
    REST --> AM
    AM --> AS
    AS --> HC
    HC -->|ForwardMsgs| ET
    ET --> SER
    ET --> SCH
    AM --> APP
    APP -->|WidgetStates BackMsg| AS
    RT --> AS
```

### 1. Headless session (reuse `AppSession`, new `SessionClient`)

An agent session is a real `AppSession`, created via the existing
`Runtime.connect_session(client, user_info, …)` seam (`runtime.py:382`). The novelty is a
**`HeadlessSessionClient`** implementing the `SessionClient` interface (the same interface
`StarletteSessionClient` implements, `starlette_websocket.py:313`):

```python
class HeadlessSessionClient(SessionClient):
    """Collects ForwardMsgs for one agent session instead of writing to a socket."""
    def __init__(self) -> None:
        self._queue: list[ForwardMsg] = []
        self._run_complete = asyncio.Event()

    def write_forward_msg(self, msg: ForwardMsg) -> None:
        self._queue.append(msg)
        if msg.WhichOneof("type") == "script_finished":
            self._run_complete.set()

    def drain(self) -> list[ForwardMsg]:  # snapshot + clear for the next run
        ...
```

Driving a run then mirrors `LocalScriptRunner.run` (`local_script_runner.py:133`) but goes
through the production `Runtime`/`AppSession` path (not the test subclass) so caching,
fragments, reconnection, media, and file managers are the real implementations:

1. `AgentSessionManager.act()` builds a `BackMsg.rerun_script` (`ClientState`) with the
   agent's `WidgetStates` + `page_script_hash`.
2. `Runtime.handle_backmsg(session_id, backmsg)` (`runtime.py:519`) requests the rerun.
3. Await `HeadlessSessionClient._run_complete` (a `script_finished` `ForwardMsg`), bounded
   by a timeout (as `AppTest` does with `require_widgets_deltas`).
4. `parse_tree_from_messages(client.drain())` → element tree → serializer + schema builder.

Because we reuse `AppSession`, we also inherit **session isolation, TTL, and reconnection**
from `WebsocketSessionManager`/`MemorySessionStorage`. An MCP connection or a REST session
id maps to one `AppSession`.

> **Refactor note:** `parse_tree_from_messages` and the `Element`/`Block`/`Widget`
> wrappers currently live under `lib/streamlit/testing/v1/`. We should extract the
> proto→tree/value logic into a shared internal module (e.g.
> `lib/streamlit/runtime/agent/element_tree.py` or `lib/streamlit/proto_tree/`) that both
> `AppTest` and the agent interface depend on, so the two never diverge. This is the
> highest-leverage refactor in the project.

### 2. Content serialization (element tree → Markdown + blocks)

`ContentSerializer` walks the parsed tree (depth-first over `Block.children`, preserving
delta-path order) and emits Markdown per the mapping table in the product spec. Notes:

- **Reuse existing value extraction.** `Markdown.value`, `Metric`, `Dataframe.value`
  (Arrow→pandas), `Json`, `Alert`, etc. already expose clean values in `element_tree.py`.
  We add classes/branches for the currently-unwrapped chart & media element types
  (`vega_lite_chart`, `plotly_chart`, `graphviz_chart`, `deck_gl_json_chart`, `audio`,
  `video`, `imgs`, `html`, `iframe`, `component_instance`) — today these fall back to
  `UnknownElement`.
- **Charts** emit a fenced block tagged by kind (` ```vega-lite `, ` ```plotly `,
  ` ```graphviz `, ` ```deckgl `) containing the spec JSON already in the proto, plus a
  generated one-line caption. This is the "GitHub renders Mermaid" model the request asks
  for and needs no bespoke chart rendering.
- **Dataframes** render the first `N` rows × `M` cols as a Markdown table (config-bounded)
  with a footer noting total shape and the element id for full-data fetch.
- **Media** keeps using the existing `/media/*` route and `MediaFileManager`; the
  serializer emits links/alt text, not bytes.
- **Widgets** render as inline placeholders (`[<type> action=<key>] <label>: <value>`) so
  the agent sees _where_ inputs sit within the content, while the machine-readable schema
  (§3) is delivered separately.
- Each node carries `element_id` (proto `id` for widgets; a delta-path-derived id
  otherwise) and its delta path for unambiguous references.

### 3. Action schema generation (widgets → JSON Schema)

`ActionSchemaBuilder` collects every widget node in the current tree and emits a JSON
Schema `properties` map keyed by user `key` (via `user_key_from_element_id`,
`common.py:265`) or a stable generated id when no key is set. Widget metadata already in
the proto maps directly: `label`→`title`, `help`→`description`, `disabled`→omit or mark
read-only, options→`enum`, min/max/step→`minimum`/`maximum`/`multipleOf`, `max_chars`→
`maxLength`, `type="email"`→`format: email`, etc. Buttons/triggers are emitted as
zero-value **actions**. `file_uploader`/`camera_input`/`audio_input` are emitted with an
`x-streamlit-unsupported` marker and a human-readable reason.

**Forms** (`Block` of type form) group their child widgets under one action whose id is the
form key, giving a typed multi-parameter tool — the natural MCP-tool boundary.

### 4. Applying actions (values → `WidgetStates`)

`ActionApplier` is the inverse of the schema builder and reuses the exact serialization the
`AppTest` widget wrappers already implement (`element_tree.py` `_widget_state` +
`SliderSerde`/`DateInputSerde`/… from `runtime/state/`). For each incoming `values` entry
it looks up the widget node by key/id, validates against the current schema (unknown key,
type, range, `enum` membership, disabled), and sets the correct `WidgetState` value field
(`bool_value`, `double_value`, `string_value`, `string_array_value`, `trigger_value`, …
per `ValueFieldName`, `common.py:105`). A `trigger` sets the button's `trigger_value` so it
returns `True` for exactly one run (auto-reset by `SessionState._reset_triggers`,
matching browser semantics). The assembled `WidgetStates` proto is identical to what a
browser sends, so the backend path is unchanged.

Server-side validation is authoritative: `SessionState.register_widget` already discards
frontend values for `disabled` widgets, so a forged agent action cannot bypass it.

### 5. Transport layer

Routes are registered exactly like existing routes — via a `create_agent_routes(runtime)`
factory added to `create_streamlit_routes()` (`starlette_app.py:161`), and under the
reserved `/_stcore/` prefix (`_RESERVED_ROUTE_PREFIXES`, `starlette_app.py:86`) so user
`st.App` routes cannot shadow it and, crucially, user/`st.App` **middleware wraps it**
(auth runs first).

**REST** endpoints are the substrate (see product spec table). Each maps to
`AgentSessionManager` calls; responses are JSON `{ "content": <markdown>, "actions":
<schema>, "page": …, "elements": [...] }`.

**MCP server** at `/_stcore/mcp` (streamable HTTP transport) is a thin adapter over the
same manager:

- **Initialize/session:** an MCP session binds to (or creates) one agent `AppSession`.
- **Resources:** `list_resources` → one per `st.navigation` page (from the `Navigation`/
  `AppPage` protos); `read_resource(page)` → serialized Markdown view.
- **Tools:** `view`, `act`, `open_page`, `get_data`. Tool _input_ schemas are stable; the
  per-state `available_actions` schema rides in each tool _result_ as MCP structured
  content, so agents always see the current action space without tool-list churn.
- **Phase 2 typed tools:** optionally project each form/button as its own MCP tool with a
  concrete input schema, emitting `notifications/tools/list_changed` after runs that change
  the widget set. Gated behind a flag because many MCP hosts cache tool lists.

MCP dependency decision (open): either add a maintained MCP Python SDK to `lib/` deps or
implement the small JSON-RPC surface in-repo. Given "no new dependencies" is preferred and
the surface is tiny, an **in-repo minimal MCP HTTP handler** is the leading option;
revisit if MCP evolves quickly. Either way the REST layer works without MCP.

### 6. Detecting agent clients (`st.context.is_agent`)

`st.context` sources its data from `ClientContext` captured at connect
(`context.py`, `starlette_websocket.py:283`). For agent sessions, the
`HeadlessSessionClient` populates a `ClientContext` flagged as agent-originated (and with
request headers from the REST/MCP call), so a new read-only `ContextProxy.is_agent`
returns `True` and existing `headers`/`cookies`/`url` continue to work. This is the hook
authors use to tailor output.

### 7. Security & operational model

- **Off by default**; enabled only via `st.App(agent=…)` or `[agent] enabled=true`.
- **Behind existing auth/middleware.** Because the routes live under `/_stcore/` and
  Streamlit middleware sits _inside_ user middleware (`starlette_app.py:194` ordering), an
  `st.App` auth middleware rejects unauthenticated agent calls just like app requests.
- **Session isolation & limits:** each agent session is a separate `AppSession` with TTL
  (reuse `MemorySessionStorage`), plus configurable per-client caps on concurrent sessions
  and actions/minute (rate limiting) to bound resource use.
- **No validation bypass:** disabled/enum/range checks are enforced server-side.
- **Hosted platforms opt in** (SiS/Cloud) via `host-config`, mirroring how other
  capabilities are gated.
- **Data exposure** (`expose_data`) is a separate opt-in and respects
  `client.disableDataExport`.

### Testing strategy

- Python unit tests for `ContentSerializer`, `ActionSchemaBuilder`, and `ActionApplier`
  over crafted element trees (mirroring `element_tree` tests).
- Integration tests driving a real `Runtime`/`AppSession` through
  `AgentSessionManager` (create → view → act → view) for representative apps (widgets,
  forms, dataframes, charts, multipage, fragments).
- REST + MCP endpoint tests via Starlette's test client.
- E2E: an `@pytest.mark.external_test`-style test that exercises the mounted routes on a
  running server (see `assessing-external-test-risk`).

## Alternatives Considered

**A. Headless browser (Playwright) + DOM/text extraction.** Rejected as the _product_:
heavy, brittle, token-expensive, and it's exactly what we're trying to eliminate. (Still
fine as an external QA tool.)

**B. Author-written MCP/REST via `st.App` custom routes (status quo for #11333).**
Rejected as the primary answer: every team re-implements state, caching, auth, and
serialization; doesn't scale to existing apps. Our design _uses_ `st.App` but makes the
bridge built-in. Custom routes remain available for bespoke needs.

**C. Frontend-driven "export as Markdown."** Have the React app serialize the current DOM
to text on request. Rejected: still requires a browser/session in a browser, can't be
driven programmatically at scale, and duplicates serialization logic in TypeScript.

**D. Dynamic per-widget MCP tools as the v1 default** (regenerate the whole tool list each
rerun). Rejected for v1: MCP hosts commonly cache tool lists and per-rerun `list_changed`
churn is fragile and chatty. We keep tools stable and put the dynamic schema in results;
typed tools become an opt-in Phase 2 enhancement (best for stable forms).

**E. Reuse the WebSocket/`BackMsg` protocol directly for agents.** Rejected: it's a
binary, low-level, stateful protocol; agents want request/response JSON and a schema. The
`BackendOperationDispatcher` (`backend_operation_handler.py:176`) RPC pattern is a useful
_template_ but is websocket-bound and rerun-averse.

**F. New parallel "agent runtime" instead of reusing `AppSession`.** Rejected: would
duplicate rerun/state/cache/fragment semantics and inevitably drift from browser behavior.
Reusing `AppSession` with a new `SessionClient` is the whole point — it guarantees agents
and humans see the same app.

## Open Questions

- **MCP implementation**: bundle an MCP SDK vs. minimal in-repo JSON-RPC handler
  (leaning in-repo to honor "no new dependencies").
- **Concurrency for a single agent session**: serialize actions per session (a session is
  single-threaded like a tab) — confirm this matches MCP client expectations.
- **Streaming** (`st.write_stream`, long runs): Phase 1 waits for `script_finished`;
  incremental/streamed views are a Phase 3 item (MCP progress notifications).
- **Multipage entry semantics**: how `open_page`/resources interact with
  `st.navigation` dynamic page sets and access control.
- **Identity/telemetry**: how agent sessions surface in existing per-session metrics and
  `PageProfile` without polluting human-usage stats.
