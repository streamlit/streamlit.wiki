---
author: lukasmasuch
created: 2026-08-28
---

# Agent interface for Streamlit apps — technical design

## Summary

Implement the [agent interface product proposal](./product-spec.md) as a second
client of the existing Streamlit runtime, not as a second way to execute an app.
An in-process `AgentSessionClient` receives the same `ForwardMsg` stream as the
browser, a semantic view builder reduces that stream into stable app revisions,
and a validated action registry turns agent operations back into ordinary
`ClientState`/`BackMsg` reruns.

The canonical contract is a versioned JSON state document plus session-scoped
artifacts. A small HTTP API and four stable MCP tools adapt that contract without
exposing protobufs, raw widget IDs, delta paths, or `st.session_state`.

This document is deliberately a high-level design. Exact public field names and
module boundaries should be prototyped before the experimental API is declared
stable, but the execution, state, security, and transport boundaries below are
requirements rather than implementation suggestions.

## Problem

The runtime already knows nearly everything an agent needs, but that information
is split across layers:

- the backend emits typed elements and blocks as protobuf deltas;
- the frontend applies those deltas to four root containers and removes stale
  nodes at full- or fragment-run boundaries;
- `WidgetStateManager` retains client-side values and encodes a complete widget
  state set for a rerun;
- individual React widgets decide how a UI event maps to a protobuf value and
  whether it causes an app rerun, fragment rerun, or no immediate rerun; and
- media, charts, and dataframes are rendered from formats that are useful but too
  large or low-level to place directly in an agent prompt.

A public client built directly on the WebSocket protocol would need to duplicate
all of that behavior and would turn an internal browser protocol into a contract.
A service built from `st.testing.v1.AppTest` would avoid the wire format but use a
test-only runner that mocks the process-wide runtime and intentionally implements
only a subset of frontend semantics.

The missing production abstraction is a semantic client inside the server: one
that shares normal session execution, represents only client-visible state, and
accepts only validated, currently available actions.

### Requirements derived from the execution model

1. Opening an agent session creates an ordinary `AppSession` and triggers its
   initial run by sending a normal rerun request. `AppSession` itself does not run
   merely because it was connected.
2. Every rerunning interaction submits a complete client widget-state snapshot,
   page identity, query string, context, and—when appropriate—fragment identity.
3. Callback order, trigger reset, forms, `st.rerun`, page navigation, fragments,
   dialogs, and auto-reruns must remain backend behavior. The adapter must not
   emulate them by calling app functions.
4. A revision is publishable only after a stable run boundary. Deltas from a run
   interrupted by `st.rerun` must not briefly expose actions that immediately
   disappear.
5. The semantic tree must implement the same delta-path and stale-node behavior
   as the frontend, including fragment-owned nodes and all root containers.
6. Agent inputs must be validated against the current widget definition before
   they are serialized. A client cannot supply its own element ID, form ID,
   fragment ID, delta path, page hash, or protobuf field.
7. Large and binary outputs must be bounded and fetched lazily.

## Design space

| Approach | Runtime parity | Existing apps | Browser required | Public-contract risk | Decision |
|---|---:|---:|---:|---:|---|
| Expose the protobuf WebSocket | High initially | Yes | No | Very high | Reject as public API |
| Run `AppTest` behind an endpoint | Partial | Mostly | No | Medium | Prototype/fixture source only |
| Automate the browser | Highest, including components | Yes | Yes | Low | Compatibility fallback |
| Require author-defined tools | Author-dependent | No | No | Low | Optional future extension |
| Headless client of `AppSession` | High for built-ins | Yes | No | Low | **Proposed** |

The proposed approach adds no new script execution model. It creates a normal
runtime session with a different implementation of the existing
[`SessionClient`](../../lib/streamlit/runtime/session_manager.py) protocol. This
is feasible because that protocol is intentionally small:
`write_forward_msg(ForwardMsg)` plus an optional `ClientContext`.

## Proposal

### Architecture

```mermaid
flowchart LR
    A[Agent or automation] --> H[JSON HTTP adapter]
    A --> M[MCP adapter]
    H --> S[AgentSessionService]
    M --> S
    S --> G[AgentSession record]
    G --> C[AgentSessionClient]
    G --> V[SemanticViewBuilder]
    G --> R[ActionRegistry and codecs]
    G --> T[ArtifactStore]
    C <--> RT[Runtime and AppSession]
    RT --> SR[Normal ScriptRunner]
    V --> D[Versioned state document]
    R --> D
    T --> D
```

The layers have intentionally narrow responsibilities:

- **`AgentSessionService`** owns authenticated handles, lifecycle, revisions,
  concurrency, idempotency, limits, and transport-neutral operations.
- **`AgentSessionClient`** implements `SessionClient` and receives `ForwardMsg`s
  from the normal runtime flush loop without a network socket.
- **`SemanticViewBuilder`** applies messages to a working tree and converts the
  resulting client-visible state into public nodes.
- **`ActionRegistry`** owns opaque action handles, JSON Schemas, current widget
  metadata, form composition, and protobuf codecs.
- **`ArtifactStore`** owns large or binary values referenced by the document.
- **HTTP and MCP adapters** authenticate requests, map envelopes/errors, and call
  the service. They contain no widget-specific behavior.

The first prototype can keep these classes in fewer modules. The interfaces are
more important than the file count.

### Agent session lifecycle

An agent session record contains at least:

```text
external handle -> principal identity
                -> internal AppSession id and AgentSessionClient
                -> last stable semantic tree and revision
                -> in-progress tree/run metadata
                -> client-side widget-state mirror
                -> current ActionRegistry
                -> ArtifactStore
                -> bounded idempotency cache
                -> created/last-used/expires timestamps
```

The external handle is a cryptographically random capability-sized lookup key,
but is not authorization. Every lookup also compares the authenticated principal
and deployment/application identity. The raw `AppSession.id` is never returned.

Suggested states are:

```text
OPENING -> RUNNING -> IDLE -> RUNNING -> IDLE
                     |          |
                     +--------> FAILED
all nonterminal states --------------------> CLOSING -> CLOSED
```

`FAILED` means the last attempted run reached a stable error result; it does not
necessarily destroy the session. An infrastructure failure, expiry, or explicit
close is terminal.

#### Opening a session

1. Authenticate the HTTP/MCP request and derive the same trusted `user_info` and
   request context that a WebSocket connection would receive. Do not trust an
   arbitrary caller-supplied `email`, token, or trusted-header map.
2. Validate the requested page, query parameters, locale/timezone, and supported
   headless context fields against allowlists and size limits.
3. On the runtime event loop, call
   [`Runtime.connect_session`](../../lib/streamlit/runtime/runtime.py) with a new
   `AgentSessionClient`. Store the internal ID only in the session record.
4. Send `BackMsg.rerun_script` through `Runtime.handle_backmsg`, containing an
   initial `ClientState`, just as the browser does after connecting.
5. Accumulate messages until a stable `script_finished` boundary, then publish
   revision 1. If the configured synchronous wait expires first, return a
   `running` envelope and let the caller poll.

The headless `ClientContext` is immutable for the lifetime of the connection and
contains only headers/cookies/IP selected by the server integration. Script-visible
`ContextInfo` is also retained and resent on reruns. Browser-only values receive
documented defaults; the API may accept a small explicit set such as locale,
timezone, color scheme, and URL, but never a general context protobuf.

#### Closing and expiry

Closing marks the record unavailable before calling `Runtime.close_session` on
the event loop. It then releases uploads, artifacts, pending waiters, action maps,
and cached idempotency results. The operation is idempotent.

An inactivity reaper performs the same operation after the configured TTL.
Running sessions may receive a bounded grace period, after which their script is
stopped. Process shutdown closes all records. An external handle is never reused.

### Receiving `ForwardMsg`s

`AgentSessionClient.write_forward_msg` must remain fast and nonblocking because it
runs in the runtime's message-flush loop. It places the message, or an immutable
copy, on a bounded per-session queue and wakes the session reducer. Expensive
protobuf conversion, Arrow decoding, chart summarization, and JSON serialization
happen outside `write_forward_msg`.

Backpressure is explicit:

- cap queued message count and aggregate bytes;
- coalesce compatible transient deltas only with the same rules as
  `ForwardMsgQueue`;
- stop the session with a bounded `output_limit_exceeded` result rather than
  allowing unbounded memory growth; and
- expose only safe aggregate diagnostics to the caller.

The agent client always sends an empty `ClientState.cached_message_hashes` set.
`ScriptRunContext.enqueue` therefore sends complete cacheable messages rather
than `ref_hash` messages. This avoids implementing the browser message cache and
does not change the app-visible result. The reducer should still reject an
unexpected unresolved `ref_hash` as an internal error rather than silently omit
content.

### Building stable semantic revisions

The reducer maintains two trees:

- `stable_tree`, returned by `get_state`; and
- `working_tree`, mutated by the current run.

The tree has the protocol's main, sidebar, event, and bottom roots. It processes
at least `new_session`, `delta`, `navigation`, page config/info, logo, session
status, auto-rerun control, auth redirect, file/backend-operation responses, and
`script_finished`. Unknown future message types are recorded as bounded
`unsupported_message` diagnostics, not ignored invisibly.

Delta application must support `new_element`, `add_block`, `add_rows`, and
`arrow_add_rows` at the addressed path. Each internal node retains the data
needed for correct cleanup and conversion:

- protobuf element/block type and payload;
- delta path and root container;
- stable element ID, when present;
- active script/page hash;
- script run ID that created or updated it;
- fragment ownership; and
- artifact references.

The browser's immutable
[`AppNode`](../../frontend/lib/src/AppNode.ts) implementation is the behavioral
reference. [`st.testing.v1.element_tree`](../../lib/streamlit/testing/v1/element_tree.py)
can contribute element wrappers and codecs, but its three-root parser and
unsupported-node behavior are not sufficient as the production reducer.

#### Run boundaries

The reducer handles `ForwardMsg.script_finished` as follows:

| Status | Tree behavior | Publish? |
|---|---|---:|
| `FINISHED_SUCCESSFULLY` | Apply full-run stale cleanup across roots, finalize action/artifact registry | Yes |
| `FINISHED_FRAGMENT_RUN_SUCCESSFULLY` | Remove stale nodes owned by the executed fragment set, preserve all other subtrees | Yes |
| `FINISHED_WITH_COMPILE_ERROR` | Preserve prior nodes, incorporate the client-visible compile error, and do not perform successful-run stale cleanup | Yes, with error status |
| `FINISHED_EARLY_FOR_RERUN` | Retain the working tree as the next run's base, perform no stale cleanup, and wait for the queued run | No |

This behavior needs golden tests against the frontend for nested fragments,
dialogs, writes outside fragment containers, multipage navigation, disappearing
widgets, and an `st.rerun()` raised from a callback.

Only after cleanup does the service:

1. convert the internal tree to semantic nodes;
2. rebuild the active action registry;
3. finalize or invalidate artifacts;
4. compute the Markdown projection and capability summary; and
5. atomically publish a new monotonically increasing revision.

Readers continue to receive the previous stable revision while a run is active.
Before the initial run completes, the state contains `status: "running"` and no
fabricated view. Optionally, a future streaming API can expose provisional output,
but provisional actions must never be callable.

#### Revision identity

The public revision can be an opaque token containing a sequence and state hash,
for example `rev_17_<digest>`. Its required property is exact comparison within a
session, not global uniqueness. It changes when any caller-observable state
changes, including:

- the stable semantic view or action set;
- page/navigation metadata;
- client-buffered values changed by a non-rerunning action;
- support/limit diagnostics; or
- terminal run/session status.

It does not change for heartbeat acknowledgements, internal metrics, log output,
or a run's unexposed intermediate deltas.

### Semantic document conversion

Conversion is registry-based by protobuf element/block type. Each converter
returns a bounded public node and zero or more artifact descriptors and action
candidates. It must never fall back to `MessageToDict` for an unknown protobuf:
that could expose internal fields accidentally and create an implicit public
contract.

The public node model should keep a small common envelope:

```json
{
  "id": "node_...",
  "type": "metric",
  "label": "Revenue",
  "content": {"value": "$1.2M", "delta": "+8%"},
  "children": [],
  "presentation": {"container": "main"},
  "trust": "untrusted_app_content"
}
```

Node IDs are opaque session-local references useful for correlation; they are not
widget IDs and cannot be submitted. Common fields are separated from type-specific
`content` so the envelope can evolve without flattening every protobuf field into
the public schema.

Converters follow these rules:

- preserve document order and semantic containment;
- retain source text for Markdown/code/LaTeX rather than rendered HTML alone;
- preserve typed metric/progress/JSON values where the protocol does;
- report unsupported or truncated content explicitly;
- include presentation metadata only when it helps interpretation;
- never execute HTML, iframe, or component JavaScript;
- apply the same error-detail redaction policy as the human client; and
- mark all app-authored labels, help, text, URLs, specs, and data as untrusted.

#### Markdown projection

Markdown is generated *from* the semantic document after bounds are applied. It
is optimized for quick model context and human debugging: headings, text, metrics,
control labels/current values, table previews, and artifact references. It is not
round-trippable and does not carry authoritative action schemas.

Chart directives, interactive widgets, and executable HTML are not added to a
custom Markdown dialect. A future standalone visualizer reads the JSON document
and artifacts, which preserves types and keeps rendering concerns out of the API.

### Action registry

Every action in a published revision corresponds to a server-side registry entry:

```text
opaque action id
  -> internal element/widget id
  -> widget/action kind and protobuf value field
  -> source revision and active/disabled status
  -> JSON input schema and semantic constraints
  -> form membership and submitter, if any
  -> rerun scope and server-owned fragment id
  -> serializer/validator codec
```

Action IDs are random opaque values maintained in the registry. They can remain
stable while the same logical element/action remains active, but the
`expected_revision` check is always required. Removed entries are tombstoned for
a short diagnostic window and are never reassigned. The API never derives or
accepts a widget key from a label.

The registry is built from protobufs plus run metadata, not from Python source or
private `st.session_state`. Action inputs use a documented JSON Schema Draft
2020-12 subset. Useful schema inputs include:

- widget type, label, help, placeholder, and disabled state;
- options and formatted option labels;
- numeric/date/time bounds, step, maximum characters, and allowed file types;
- single/multiple selection and selection mode;
- current serialized client value;
- form membership and submit behavior; and
- fragment ownership/rerun scope.

Descriptions remain app-authored, untrusted metadata. `help` improves an action
description but cannot supply server policy or override a schema constraint.

#### Codec interface

Each supported widget has a codec conceptually shaped like:

```python
class AgentActionCodec(Protocol):
    def schema(self, element: Message, current: WidgetState) -> JsonSchema: ...
    def public_value(self, state: WidgetState) -> JsonValue: ...
    def validate(self, value: JsonValue, element: Message) -> ValidatedValue: ...
    def serialize(self, value: ValidatedValue, widget_id: str) -> WidgetState: ...
```

The concrete API need not use this exact signature. The important property is
that schema generation, validation, and serialization share one implementation,
so a schema cannot advertise values that the serializer interprets differently.

Where possible, extract conversion logic now duplicated between
[`WidgetStateManager`](../../frontend/lib/src/WidgetStateManager.ts), frontend
widget code, and AppTest into fixture-tested backend codecs. Browser wire
behavior—not an intuitively nicer JSON representation—is the compatibility
oracle. Dates, datetimes, numeric precision, option indexes, nullable values,
triggers, and chat-input payloads require explicit round-trip tests.

### Applying an interaction

`interact` is serialized per session. The service performs these checks in order:

1. authenticate and resolve the external session handle;
2. reject expired/closed sessions and a conflicting in-flight interaction;
3. resolve `interaction_id` in the idempotency cache;
4. compare `expected_revision` with the current revision;
5. look up the opaque action in that revision's registry;
6. verify that it is active, enabled, and supported;
7. validate request size, JSON Schema, and semantic constraints;
8. construct new client widget state through the action codec; and
9. use only server-owned page, form, and fragment metadata to request the rerun.

For a rerunning action, the service starts with its full client-state mirror,
updates the target state, and emits an ordinary `BackMsg.rerun_script` through
`Runtime.handle_backmsg`. An `AppSession` helper should export registered widget
states in their client serialization rather than forcing the service to reach
into private `SessionState`. The headless mirror retains client-buffered values
that the backend has not yet observed.

The `ClientState` also includes the current query string, page script hash/page
name, context info, and an empty cache-hash list. A fragment ID is copied from the
registry entry; callers cannot request arbitrary fragment execution. Normal
`SessionState` processing then invokes callbacks before the script, resets trigger
values, and performs stale-widget cleanup.

#### Idempotency and concurrency

`interaction_id` is unique within an agent session. Cache entries include a hash
of the complete request:

- same ID and same request returns the original running or terminal result;
- same ID and different request returns `idempotency_conflict`; and
- entries expire from a bounded LRU after a deployment-configured interval.

Only one interaction may be in flight per session in v1. A second distinct
interaction receives `session_busy`, rather than being implicitly ordered behind
a state it has not read. Auto-reruns and `st.rerun` chains remain internal work for
the current interaction until the next stable revision.

#### Forms

Form child controls appear as fields associated with each submit action, not as
independent rerunning actions. Each form-submit codec:

- identifies the current active form children from the tree;
- exposes their current/default values in a nested object schema;
- applies supplied field values and preserves omitted values;
- sets exactly one server-owned submit-button trigger; and
- sends all form widget states in one rerun.

Multiple submit buttons create separate action IDs with the same field schema.
`clear_on_submit`, callbacks, and validation then run through existing Streamlit
behavior. A field removed by a later revision cannot be supplied through an old
schema because the revision and registry checks fail first.

#### Non-rerunning client state

For a widget mode that deliberately buffers a value without a rerun, its action
updates the headless client-state mirror, regenerates the view/current value, and
publishes a new revision without calling the script. The buffered value is sent
with the next rerunning action. This is required for frontend-equivalent behavior;
turning every edit into a rerun would change callback and app semantics.

#### Automatic reruns

`auto_rerun` and `stop_auto_rerun` messages are instructions to the client, so a
headless client must implement them rather than waiting for `AppSession` to do so.
The session keeps a server-originated schedule keyed by fragment ID and interval.
At a due time it sends a normal rerun with the current full client state,
`is_auto_rerun`, and only the stored fragment ID. A stop message cancels the
matching schedule.

Timers are serialized with explicit interactions, missed ticks are coalesced, and
deployment minimum intervals/quotas still apply. A successful automatic run
publishes a revision normally; an agent trying to use an earlier revision then
receives `stale_revision` and rereads. The caller cannot create a timer or choose
its fragment through the public action input.

### Shared server-side widget validation

The agent adapter is not a safe boundary if the normal WebSocket path still
accepts forged values outside browser-enforced constraints. Before broad release,
introduce common backend validation after `WidgetStates` deserialization and
before callback execution. The action codecs call the same validators before
serialization.

Validation should cover, where applicable:

- active widget registration and protobuf value type;
- disabled/read-only state;
- option membership and maximum selections;
- numeric/date/time range and step semantics;
- text length and payload byte limits;
- file count/type/size and upload ownership;
- form membership and valid submit trigger;
- dataframe/chart selection mode and referenced rows/columns; and
- fragment/page ownership.

Invalid browser messages should fail closed with a bounded client-visible error
and server diagnostic, not reach user callbacks. Compatibility testing against
all official widgets is required because strengthening this path affects existing
browser clients as well as the new API. This work also addresses the class of
issues tracked in [#16203](https://github.com/streamlit/streamlit/issues/16203).

### Data, charts, and artifacts

The state document is size-bounded independently of total app output. Converters
put only a small preview and semantic summary inline; the artifact store retains
the source representation or a lazily generated derivative.

| Content | Inline | Artifact representation |
|---|---|---|
| Dataframe/table | Column names/types, shape when known, bounded typed rows | Arrow stream/file; optional bounded JSON page |
| Vega-Lite/Altair | Mark/encoding summary, title/description | Native spec and referenced data |
| Plotly | Trace types, axes/title summary | Plotly JSON plus data |
| deck.gl/Graphviz | Layer/graph summary | Native JSON/DOT and referenced data |
| Image/audio/video | MIME, dimensions/duration when already known, caption | Original client-visible bytes or authenticated proxy |
| Download | Filename, MIME, size when known | Existing download content behind authenticated artifact URI |
| Very large text/JSON/code | Truncated preview and byte/line count | UTF-8 source artifact |

No default server-side rasterization, OCR, transcription, dataframe analysis, or
chart interpretation is performed. Those are expensive, subjective model tasks
and can be layered on by a client.

Artifact IDs are random and scoped to one agent session. Reads reauthenticate the
principal, enforce byte/page/range limits, and return accurate MIME and cache
headers. A resource URI does not reveal a local file path, media-file ID, internal
session ID, or unsigned backend URL.

The store can initially hold references to immutable protobuf bytes and lazily
materialize derivatives. It tracks which stable nodes reference each artifact;
unreferenced data is released after a short grace period, and everything expires
with the session. Deployment-wide and per-session byte caps prevent an app from
using the API as object storage.

Lazy dataframe sources and backend operations need a separate capability design.
V1 should expose a bounded preview and `unsupported_artifact_operation` rather
than accidentally making an unbounded query interface. Data-editor mutations and
dataframe/chart selections are later action codecs, not generic artifact writes.

### Unsupported and browser-only elements

Every known unsupported element produces a public node with:

- a stable semantic type where known;
- an `unsupported_reason` machine code;
- safe label/name/fallback text;
- whether a browser fallback may work; and
- no callable action.

Custom components are the main v1 example. Their iframe/JavaScript is not executed
inside the backend, and arbitrary component messages are not exposed as actions.
A future component manifest may declare a static semantic fallback and typed
action codecs, but it must be an explicit contract that Streamlit can validate.

Raw HTML, canvas-only charts, and host-provided embedded behavior follow the same
rule. The interface should be honest about reduced fidelity instead of inventing
content or silently dropping a consequential control.

An `auth_redirect` is never followed automatically. It becomes a bounded
`authentication_required` state with a safe user-facing URL when policy permits,
so the agent can request human authorization or obtain a proper platform
credential. Host `parent_message` behavior is likewise reported as unsupported
unless the hosting integration provides a headless equivalent.

## Transport adapters

### Versioned HTTP API

The HTTP adapter is the reference/debuggable transport:

| Method | Route | Service operation |
|---|---|---|
| `POST` | `/_stcore/agent/v1/sessions` | `open_session` |
| `GET` | `/_stcore/agent/v1/sessions/{handle}` | `get_state` |
| `POST` | `/_stcore/agent/v1/sessions/{handle}/interactions` | `interact` |
| `GET` | `/_stcore/agent/v1/sessions/{handle}/artifacts/{artifact}` | `read_artifact` |
| `DELETE` | `/_stcore/agent/v1/sessions/{handle}` | `close_session` |

Routes are installed by the Starlette server only when the feature flag is on and
respect `server.baseUrlPath`. They use the common request-size, timeout, trusted
header, auth, and error-redaction facilities. Internal `/_stcore` paths remain
reserved even when an `st.App` adds custom routes.

Suggested status mapping:

| Condition | HTTP status |
|---|---:|
| Opened/completed interaction | `201` / `200` |
| Long-running accepted operation | `202` |
| Invalid JSON/schema/semantic input | `400` or `422` |
| Missing/invalid credentials | `401` |
| Principal cannot access handle/artifact | `404` to avoid enumeration |
| Stale revision/idempotency conflict/session busy | `409` |
| Expired session | `410` when safe to distinguish |
| Rate or resource limit | `429` / `413` |
| Bounded run failure | `200` state with `status: "error"`; infrastructure failure `5xx` |

Responses have a fixed versioned envelope. OpenAPI describes the stable operations
and envelope, while the current action JSON Schemas remain data inside a revision.
ETag/`If-None-Match` can use the revision for efficient polling.

Authentication is deployment-specific but authorization semantics are not. Local
self-hosted deployments can inherit reverse-proxy identity; hosted platforms may
provide OAuth or scoped tokens. Browser auth cookies must not become undocumented
bearer credentials for remote agents.

### MCP adapter

MCP uses the protocol's standard remote HTTP transport at `/_stcore/mcp` and
exposes a deterministic set of four tools:

```text
open_session
get_state
interact
close_session
```

The tools have fixed input/output envelopes and return the state document in
`structuredContent`, plus a concise text projection. `get_state` is marked
read-only. The other tools are conservatively annotated because opening or
interacting with an app can run arbitrary user code and cause external effects.

Dynamic controls are not registered as per-widget MCP tools. MCP `2026-07-28`
requires `tools/list` to be deterministic and not vary by connection or as a side
effect; it recommends explicit opaque handles for stateful tools. The revision's
action list supplies the dynamic JSON Schemas instead
([MCP tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)).

Artifact results can include `streamlit://sessions/{handle}/artifacts/{id}`
resource links. They do not need to be globally discoverable in `resources/list`,
and every `resources/read` repeats the same principal/session authorization
([MCP resources](https://modelcontextprotocol.io/specification/2026-07-28/server/resources)).
Resource subscriptions are optional follow-up work; state polling is sufficient
for v1.

MCP protocol/session state and Streamlit app-session state are separate. A single
MCP connection may hold multiple Streamlit handles, and a handle can survive a
transport reconnect until its TTL expires. No process-global “current app
session” is inferred from the MCP connection.

### Future WebMCP adapter

A browser-local adapter can generate WebMCP tools from the same semantic/action
registry and use the visible tab's `WidgetStateManager`. That would enable human
confirmation and custom-component/browser fallback. It is complementary to this
server design and must not become a third schema/codec implementation
([WebMCP documentation](https://developer.chrome.com/docs/ai/webmcp)).

## Security and privacy

The feature is disabled by default through `server.enableAgentAPI`. Enabling it is
equivalent to exposing an authenticated programmatic way to execute the app and
must be visible in startup logs and deployment metadata.

### Trust boundaries

```text
untrusted caller input
    -> transport bounds/authentication
    -> handle ownership + revision check
    -> generated schema + semantic validator
    -> trusted internal WidgetState/ClientState construction
    -> untrusted app execution
    -> normal client-visible output policy
    -> bounded semantic conversion/artifact proxy
    -> untrusted app content returned to caller
```

The system must not collapse any of these boundaries. In particular:

- a session handle is not sufficient proof of identity;
- app-authored text is never tool/server instruction;
- valid widget input is not necessarily a safe real-world action;
- output sent to the agent is no more privileged than output sent to that
  authenticated app client; and
- internal protobuf validity is weaker than semantic widget validity.

### Required controls

- Authenticate every session, interaction, poll, close, and artifact read.
- Bind handles to principal, app/deployment, worker generation, and TTL.
- Enforce per-principal session, run, action-rate, input-byte, output-byte,
  artifact, and wall-clock limits.
- Use constant-time comparison where signed identifiers are introduced and avoid
  existence leaks across principals.
- Make password controls write-only: expose constraints and whether a value is
  present, never its current value or logs.
- Do not expose `st.session_state`, cached Python objects, secrets, source code,
  local paths, auth tokens, trusted headers, or detailed exceptions beyond the
  existing client policy.
- Proxy media/downloads through the authenticated artifact layer when their
  existing URL does not provide equivalent authorization.
- Require explicit client confirmation policy for actions with external effects;
  Streamlit cannot infer safety merely from a button label.
- Record content-free audit telemetry: hashed principal/session, app identity,
  action kind, result code, latency, and byte counts. Do not log action values,
  labels, state documents, data previews, or artifacts.

Prompt injection is not solved by the transport. The structured response marks
app content as untrusted and keeps server-generated operation descriptions
separate, but consuming agents must preserve their own instruction hierarchy and
approval policy.

## Scale and deployment behavior

An agent session consumes essentially the same Python session resources as a
browser session plus a semantic tree and artifacts. It therefore participates in
normal session limits rather than forming an unlimited automation pool.

For multi-worker deployments, all requests for a handle must reach the worker
that owns its `AppSession`, or a coordinator must proxy them there. Persisting
only the semantic document is insufficient because callbacks, `SessionState`,
fragments, uploads, and the Python process remain stateful. The first release
should use existing session affinity and encode an unforgeable routing hint only
if the platform requires it.

The service exposes metrics for:

- enabled deployments and open/expired/closed sessions;
- open and interaction latency, including script wait time;
- action kinds and supported/unsupported element counts;
- validation, stale revision, busy, timeout, and run failures;
- semantic response and artifact bytes; and
- queue/output-limit termination.

Labels must be cardinality-bounded and contain no app content, raw handle,
principal identifier, widget ID, or action ID.

## Compatibility and versioning

The protobuf protocol remains internal and can evolve independently. Public JSON
uses an explicit `schema_version`; MCP and HTTP return the same underlying model.

Within a major experimental schema version:

- new optional node fields, node types, action kinds, and capability codes may be
  added;
- existing meanings and JSON types do not change;
- unknown nodes/actions remain inspectable and safely non-callable; and
- a client advertises supported schema versions when opening a session.

Breaking changes require a new API/schema version. Action and node IDs are
session-local and explicitly excluded from persistence across a closed/reopened
session or server restart.

No app-facing `st.*` API is required for v1. Later author annotations must be
optional and must enhance, not replace, the automatic interface.

## Implementation outline

Exact names are provisional, but ownership should resemble:

| Area | Likely location/responsibility |
|---|---|
| Session service/client | `lib/streamlit/runtime/agent_session.py` |
| Delta reduction and public nodes | `lib/streamlit/runtime/agent_view.py` |
| Action schemas/codecs/validation | `lib/streamlit/runtime/agent_actions.py` plus shared widget validation |
| Artifacts | `lib/streamlit/runtime/agent_artifacts.py` |
| HTTP routes | Starlette server agent-route module |
| MCP adapter | Small web/server MCP package using the official SDK if dependency review approves it |
| Public schemas | Versioned TypedDict/dataclass/Pydantic-free internal model plus checked JSON schema artifacts |
| Tests | Mirrored runtime/web test modules and representative app fixtures |

Avoid adding a schema/runtime dependency to the published `streamlit` package
until the standard library/current dependencies are shown insufficient. JSON
Schema validation can start with a narrow generated subset or an existing
transitive dependency only after ownership and package-size review. The MCP SDK
is transport-specific and should not leak into the core agent-session modules.

### Delivery phases

#### Phase 0 — reducer and codec prototype

- Record representative `ForwardMsg` sequences from the real runtime.
- Build the four-root reducer and semantic converters offline.
- Extract/reuse correct AppTest codecs and compare against frontend fixtures.
- Establish inline/artifact bounds and measure coverage/response size.
- Prototype a local `AgentSessionClient` behind a private test helper.

Exit criterion: stable full and fragment snapshots match expected frontend state
for a representative corpus; unsupported nodes are explicit.

#### Phase 1 — internal HTTP experiment

- Add opt-in session service, lifecycle, revisions, validation, idempotency, and
  artifact proxy.
- Support common scalar/selection widgets, forms, navigation, text/layout,
  metrics, dataframe previews, core charts, and media.
- Keep routes experimental and local/self-hosted while threat modeling and common
  widget-state validation land.

Exit criterion: reference tasks complete without a browser and parity/security
tests pass for the supported matrix.

#### Phase 2 — MCP and platform integration

- Add the four fixed MCP tools and resource reads over the proven state model.
- Integrate hosted authentication, quotas, routing/affinity, audit policy, and
  deployment enablement.
- Publish client guidance for untrusted content and confirmation.

Exit criterion: an external reference MCP client operates representative deployed
apps without private protocol knowledge.

#### Phase 3 — richer interactions

- Authenticated uploads and chat attachments.
- Data-editor mutations and dataframe/chart selection events.
- Lazy data-source operations with explicit bounds.
- Optional WebMCP and component/author semantic contracts.

## Testing strategy

### Unit tests

- Every converter has known, unknown-field, truncation, redaction, and artifact
  cases.
- Every action codec tests schema/validator/serializer agreement, boundary values,
  nullability, precision, option formatting, and malicious payloads.
- Reducer tests cover all delta types, four roots, full cleanup, fragment cleanup,
  `FINISHED_EARLY_FOR_RERUN`, compile errors, and unexpected `ref_hash`.
- Lifecycle tests cover TTL, close during run, queue/output limits, handle owner
  mismatch, idempotency, stale revisions, and concurrent interactions.
- Artifact tests cover cross-session reads, expired references, ranges/pages,
  MIME, byte caps, and path/URL leakage.

### Cross-client parity tests

Use the same app fixtures to produce interactions through:

1. browser `WidgetStateManager`/Playwright;
2. the headless action codec and real `AppSession`; and
3. AppTest where it supports the element.

Assert the Python widget return value, callback order, session-state result, rerun
scope, final semantic content, and trigger reset. The browser is authoritative
when AppTest differs.

The matrix must include forms with multiple submitters, fragments/dialogs,
outside-container writes, multipage navigation, `st.rerun` in callbacks,
auto-reruns, disabled widgets, disappearing widgets, duplicate labels with keys,
and browser-buffered values.

### Security and fuzz tests

- Submit arbitrary/raw widget and fragment IDs, wrong protobuf-equivalent types,
  disabled/removed actions, stale revisions, and values just outside every bound.
- Cross principals, sessions, apps, worker generations, and artifact IDs.
- Fuzz nested JSON depth, collection length, Unicode, numbers, dates, Arrow/chart
  metadata, and idempotency reuse.
- Verify all `client.showErrorDetails` modes and hosted redaction behavior.
- Verify app text cannot alter MCP tool metadata or server-generated schemas.

### End-to-end and external tests

Add focused Streamlit E2E apps for the browser/headless parity matrix and run them
through repository `make run-e2e-test` targets. Hosted/external tests are required
before platform enablement because auth, base paths, proxies, media URLs,
streaming HTTP, session affinity, and timeouts are precisely the behavior most
likely to differ from local execution.

## Alternatives considered

### A separate headless script runner

This could skip `ForwardMsg` reduction and capture calls at `DeltaGenerator`.
However, it would miss behavior below/above that layer, diverge from the runtime,
and require every future element to support two execution paths. It also cannot
faithfully reproduce client state, fragments, navigation, or frontend-only
buffering. Reject.

### Make the semantic document a new protobuf protocol

Protobuf would be efficient internally but would create another generated public
surface for MCP/HTTP clients and make flexible typed content awkward. Keep current
protos internal; use typed Python models and versioned JSON at the boundary. If
reducer throughput later needs an internal semantic proto, it remains an
implementation detail.

### One dynamic route/tool per widget

This makes a single screen look convenient but causes discovery churn on every
rerun, clashes with stateful forms, produces unstable names, and conflicts with
MCP deterministic tool-list semantics. A stable `interact` operation with dynamic
schemas in the state revision is simpler and safer. Reject.

### One action call containing an arbitrary transaction

Allowing several unrelated actions before one rerun would be efficient but would
not match human/client callback order and could create states the UI cannot
produce. V1 accepts one human-equivalent action; forms are the deliberate existing
batching primitive. Reject for v1.

### Reuse a user's live browser session

This would let an agent and human collaborate on one state, but it introduces
ownership, conflict, visibility, confirmation, and reconnect races. Separate
sessions are predictable and fit the current lifecycle. Defer to a future
browser-local/WebMCP design.

### Only MCP, or only HTTP

MCP is the best direct model integration; HTTP is easier for testing, automation,
debugging, and clients without MCP. Both are cheap only if the shared core is
genuinely transport-neutral. Start internally with HTTP and add MCP once schemas
settle, while keeping both as thin adapters.

## Open questions

1. Should the first public experimental release include HTTP, MCP, or both, after
   the HTTP reference implementation has validated the core?
2. Which subset of `ContextInfo` may a caller choose, and which fields must always
   come from the deployment proxy?
3. What default TTL, concurrent-session limit, synchronous wait, inline document
   size, preview rows, and artifact quota are appropriate for local versus hosted
   deployments?
4. Should non-rerunning controls expose explicit pending-value actions in v1, or
   initially appear only inside composite form submissions?
5. Can frontend/AppTest widget codecs be generated from a shared declarative
   description, or is a backend codec registry with parity fixtures the safer
   incremental route?
6. What is the minimum safe query contract for lazy dataframes, and should it wait
   until the current backend data-source protocol is public enough to reuse?
7. Which hosted credential mechanism gives agents scoped access without treating
   browser cookies as bearer tokens?
8. Should a future author API annotate automatic UI actions or define separate
   domain-level actions with explicit safety/confirmation metadata?
