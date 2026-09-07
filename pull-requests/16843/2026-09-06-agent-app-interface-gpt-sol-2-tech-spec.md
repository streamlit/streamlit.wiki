---
author: lukasmasuch
created: 2026-09-06
---

# Agent app interface: a semantic client for the existing runtime

## Summary

Implement the [product proposal](./product-spec.md) as a second client of the
normal Streamlit runtime, not as a second script runner. A persistent
`AgentSessionClient` receives the same `ForwardMsg` stream as the browser; a
fragment-aware reducer and client-state mirror turn that stream into atomic,
versioned semantic snapshots; and explicit capability definitions validate
revision-scoped actions before constructing normal `ClientState` reruns.

The public contract is canonical JSON plus authorized resources. HTTP is the
reference adapter. CLI, MCP, and AppTest consume the same semantic definitions
without owning separate execution, widget, or element behavior.

## Problem

The proposed HTTP endpoint is small. The technical work is reproducing the
parts of a Streamlit client that currently live in the browser:

- merging deltas into a complete four-root tree;
- retaining current widget and frontend-buffered values;
- submitting and clearing forms;
- choosing full versus fragment rerun scope;
- knowing when an immediate rerun chain has actually completed;
- converting internal protos into a stable public vocabulary; and
- retaining large outputs behind authorized resources.

Reusing `AppSession` avoids a new app execution model, but it does not make
these client responsibilities disappear. The implementation should concentrate
complexity in those boundaries instead of spreading a second JSON rendering
path across every `st.*` command.

### Evidence from the current checkout

This design was validated against commit `be9f5917b580`:

| Existing code | What it establishes |
|---|---|
| [`SessionClient`](../../lib/streamlit/runtime/session_manager.py) and [`Runtime.connect_session`](../../lib/streamlit/runtime/runtime.py) | A runtime client only needs `write_forward_msg` plus optional client context. It does not need to be a WebSocket. |
| [`Runtime.handle_backmsg`](../../lib/streamlit/runtime/runtime.py), [`AppSession.request_rerun`](../../lib/streamlit/runtime/app_session.py), and [`ClientState.proto`](../../proto/streamlit/proto/ClientState.proto) | Widget state, page identity, query string, fragment scope, and client context already enter the normal rerun path. |
| [`AppRoot`](../../frontend/lib/src/render-tree/AppRoot.ts), [`ClearStaleNodeVisitor`](../../frontend/lib/src/render-tree/visitors/ClearStaleNodeVisitor.ts), and frontend script-finished handling | The authoritative client tree has main, sidebar, event, and bottom roots. Correct cleanup depends on run identity and fragment ownership. |
| [`WidgetStateManager`](../../frontend/lib/src/WidgetStateManager.ts) | Current values, forms, `clear_on_submit`, client validators, query bindings, triggers, and `on_change="ignore"` buffering contain frontend-owned semantics. |
| [`SessionState.get_widget_states`](../../lib/streamlit/runtime/state/session_state.py) | The backend can serialize registered widget values at stable boundaries without exposing arbitrary session state. |
| [`parse_tree_from_messages`](../../lib/streamlit/testing/v1/element_tree.py) | AppTest contains useful wrappers and codec examples, but its parser creates only three roots and skips every non-delta message. |
| [`AppTest._run`](../../lib/streamlit/testing/v1/app_test.py) | AppTest swaps in a mocked process-wide runtime and is not a concurrent production serving architecture. |
| [`MediaFileManager`](../../lib/streamlit/runtime/media_file_manager.py), [`MemoryMediaFileStorage`](../../lib/streamlit/runtime/memory_media_file_storage.py), and [`create_media_routes`](../../lib/streamlit/web/server/starlette/starlette_routes.py) | Existing media storage can hold bytes and serve ranges, but the current media route looks up a file ID without principal/session authorization. |
| [`ArrowData.proto`](../../proto/streamlit/proto/ArrowData.proto), [`Dataframe.proto`](../../proto/streamlit/proto/Dataframe.proto), and dataframe source handling | Eager Arrow bytes and bounded lazy initial chunks already exist; additional lazy chunks use a separate backend operation. |
| [`st.App`](../../lib/streamlit/web/server/starlette/starlette_app.py) and [`set_page_config`](../../lib/streamlit/commands/page_config.py) | Common Starlette routing/middleware and page configuration exist; the proposed static app metadata and page description are additive APIs. |

Two lifecycle details rule out a simplistic "collect until `script_finished`"
implementation:

- `FINISHED_EARLY_FOR_RERUN` is followed by another run and is not a stable
  observation.
- On a compile error, `AppSession` currently queues the compilation exception
  after the `script_finished` message. Unhandled runtime exceptions can also
  accompany a nominal successful finish marker.

### Technical requirements

1. A new session uses a real `AppSession` and explicitly sends the same initial
   rerun request as a browser client.
2. The client stays connected across HTTP requests so session state, fragments,
   uploads, and resources remain live.
3. A complete, immutable snapshot is published only after an accepted
   interaction's immediate run chain reaches a stable boundary.
4. Full and fragment runs update one persistent tree using browser-equivalent
   replacement and stale-node rules.
5. Current widget values come from reconciled client/backend state, not element
   proto defaults alone.
6. The caller never supplies raw session, widget, page-hash, form, fragment, or
   delta-path identifiers.
7. Schema generation, validation, public value conversion, and wire encoding
   agree for every supported action.
8. Large or binary outputs are bounded, leased, and authorized independently of
   the snapshot.
9. Unknown elements and interaction modes fail visibly and safely.
10. HTTP, CLI, MCP, and tests cannot fork core semantics.

## Proposal

### Architecture

```mermaid
flowchart TD
    Agent[Agent or automation] --> HTTP[Versioned HTTP routes]
    CLI[CLI] --> HTTP
    MCP[MCP adapter] --> Controller[Agent session controller]
    HTTP --> Controller
    Descriptor[Static app descriptor] --> HTTP

    Controller --> Record[Agent session record]
    Record --> Client[AgentSessionClient]
    Record --> Mirror[Client-state mirror]
    Record --> Retry[Revision + retry state]

    Controller -->|Validated ClientState| Runtime[Runtime + AppSession]
    Runtime --> Runner[Existing ScriptRunner]
    Runtime -->|ForwardMsg| Client
    Client --> Reducer[Persistent tree/lifecycle reducer]
    Reducer --> Registry[Semantic capability registry]
    Mirror --> Registry
    Registry --> Snapshot[Committed JSON snapshot]
    Registry --> Resources[Authorized resource broker]

    AppTest[AppTest adapter] --> Registry
```

The recommended internal responsibilities are:

- **`AgentSessionController`**: authenticated public session IDs, creation, lifecycle,
  revisions, one-operation concurrency, retries, limits, and transport-neutral
  `interact`/read/close methods.
- **`AgentSessionClient`**: `SessionClient` implementation that receives
  ordered messages from the normal runtime without a socket.
- **`SemanticTreeReducer`**: persistent working and committed trees, lifecycle,
  full/fragment cleanup, navigation, query, transient event, and limitation
  state.
- **`ClientStateMirror`**: wire-serialized current values, form drafts,
  buffered values, trigger reset, query bindings, and programmatic widget
  updates.
- **`CapabilityRegistry`**: allowlisted public serializers, resources,
  capability classifications, action schemas, validators, and wire codecs.
- **`AgentResourceBroker`**: principal/session ownership, resource leases,
  quotas, URL generation, HTTP byte-range reads, and cleanup over existing
  storage.
- **`RunOutcomeObserver`**: a small internal lifecycle signal when
  `ForwardMsg` ordering alone cannot distinguish success, runtime failure,
  compile failure, continuation, and completion.
- **Adapters**: authentication/context extraction and protocol envelopes only;
  no per-widget behavior.

Suggested code boundaries, subject to prototyping:

```text
lib/streamlit/semantic/
    nodes.py
    registry.py
    serialization.py
    actions.py
lib/streamlit/runtime/agent_session.py
lib/streamlit/runtime/agent_resources.py
lib/streamlit/web/server/starlette/starlette_agent_routes.py
```

The exact file count is not important. The semantic package must not depend on
testing or MCP, and transport modules must not become a second capability
registry.

### End-to-end flow

#### Open

1. Authenticate the request and derive principal, app/deployment identity,
   trusted headers/cookies/IP, and allowed client context.
2. Deduplicate the creation `request_id` for that principal and app.
3. Allocate an opaque public `session_id` and an `AgentSessionClient`.
4. On the runtime event loop, call `Runtime.connect_session`.
5. Send `BackMsg.rerun_script` with an initial `ClientState`, selected public
   page/query context, deterministic headless defaults, and no widget updates.
6. Receive normal new-session, navigation, delta, status, and finish messages.
7. Reduce the entire immediate run chain.
8. Reconcile server widget state, client state, actions, and resources.
9. Atomically publish revision 1 and return it, or return `202 running` if the
   bounded HTTP wait ends first.

#### Interact

1. Reauthenticate and resolve the `session_id` for the same
   principal/app/worker.
2. Resolve `request_id` before stale-revision checks so a legitimate retry can
   retrieve an already accepted result.
3. Require `expected_revision` to equal the latest committed revision.
4. Require exactly one transition shape:
   - one ordinary or buffered value action in `widget_state`;
   - one standalone or payload-bearing `trigger`;
   - fields from exactly one form plus that form's submit trigger;
   - one page/query transition; or
   - no changes, meaning an explicit full rerun.
5. Resolve only opaque public action/field IDs from that revision's registry.
6. Validate enabled state, JSON type, semantic constraints, form membership,
   and rerun scope as one unit.
7. Merge the accepted change into the client mirror; construct a complete normal
   `ClientState` with server-owned internal identifiers.
8. Call `Runtime.handle_backmsg`.
9. Keep serving the previous committed snapshot while the run is active.
10. Publish the next complete revision after the final stable run and return it.

There is no source-code parsing, direct app-function call, assignment into
arbitrary `st.session_state`, or parallel script runner.

### Static descriptor

`GET /_stcore/agent/v1/app` reads only metadata supplied when constructing
`st.App`, plus build/protocol capabilities known without executing user code.
It must not create a session, perform a warm-up run, or cache user-dependent
pages/actions.

The endpoint can initially expose a fallback title and protocol capabilities.
Implementation of explicit author metadata is a companion slice:

- Add optional `app_title` and `app_description` fields to `st.App`.
- Store validated, bounded strings on the ASGI app/runtime configuration.
- Fall back to a humanized script filename for the title when using the normal
  CLI; omit the description when none is statically available.
- Apply the same authentication policy as the agent interface even though the
  route does not execute app code; app existence and descriptions may still be
  sensitive.
- Version the descriptor independently enough that adding a new snapshot
  capability does not require executing the app.

Dynamic pages, controls, user identity, and current values remain available only
after opening a caller-specific session.

### Agent session records and lifecycle

Each record contains at least:

```text
public session_id -> principal + app/deployment + worker generation
              -> internal AppSession id + AgentSessionClient
              -> working reducer state + latest committed snapshot
              -> client-state mirror + current action registry
              -> in-flight operation + bounded retry records
              -> resource leases
              -> created / last-used / absolute-expiry timestamps
```

The public `session_id` is high-entropy and unguessable, but it is not
authorization.
The raw `AppSession.id` is never returned. A record remains connected between
requests; `server.disconnectedSessionTTL` only applies after a normal session is
disconnected and therefore cannot govern an attached headless client.

Apply:

- idle and absolute TTLs;
- per-principal and deployment session limits;
- one distinct operation in flight per session;
- bounded creation and interaction retry caches;
- explicit close and process-shutdown cleanup;
- cooperative stop plus continued accounting for code that does not terminate;
  and
- worker affinity or session-aware routing in multi-worker deployments.

Closing first makes the public record unavailable, then calls
`Runtime.close_session` on the event loop and releases uploads, resources,
waiters, and retry records. Repeated close is idempotent.

### Receiving messages without blocking the runtime

`AgentSessionClient.write_forward_msg` runs in the runtime's flush loop. It must
only enqueue an immutable message/copy and wake the reducer. Arrow decoding,
chart inspection, resource registration, and JSON serialization happen outside
that call.

The client sends an empty `cached_message_hashes` set in every `ClientState`.
`ScriptRunContext.enqueue` then delivers complete cacheable messages instead of
`ref_hash` references. An unexpected unresolved reference is an internal error,
not permission to omit content.

Backpressure is explicit:

- bound message count, nesting, and aggregate estimated bytes per run;
- reuse `ForwardMsgQueue` coalescing only where its exact semantics apply;
- stop accepting output with `output_limit_exceeded` instead of growing memory
  without bound; and
- emit content-free diagnostics and cleanup the session.

The queue is not the render tree. `ForwardMsgQueue` coalesces transport deltas
but does not retain the complete page across runs.

### Persistent four-root tree reducer

Maintain:

- `working_tree`, mutated by an active run or run chain; and
- `committed_tree`, immutable and visible to readers.

Both preserve the protocol's main, sidebar, event, and bottom roots. Internally,
each node retains enough information for correct behavior:

- delta path and root;
- protobuf element/block type and payload;
- active script/page hash;
- script run ID;
- fragment ownership and executed fragment set;
- stable internal element identity when available;
- transient/event classification; and
- resource/semantic metadata references.

The reducer processes:

- `new_session`, navigation, page/config/info changes, query changes, session
  status, auth requirements, and safe host capability messages;
- `new_element`, `add_block`, `add_rows`, `arrow_add_rows`, and
  `new_transient` deltas;
- block child inheritance and placeholder replacement;
- full-run and fragment-owned stale-node cleanup; and
- bounded unknown-message diagnostics.

The frontend's `AppRoot` and visitors are the behavioral reference. AppTest's
parser is useful seed code but is insufficient: it starts from three roots,
ignores non-delta messages, and does not implement the production lifecycle.

#### Fragment merging

A fragment run does not produce a standalone page. It patches the previous tree:

- derive executed fragment IDs from server-owned action metadata;
- apply each delta at its actual path, including writes to containers outside
  the fragment body;
- prune only stale nodes owned by the executed fragment set;
- preserve unrelated roots/subtrees and the current page metadata; and
- publish the complete merged tree.

Never substitute a full rerun for a fragment action. That can change cost,
callbacks, side effects, and dialog behavior. If exact fragment parity is not
ready, advertise the action as `browser_required` instead.

Browser-scheduled `auto_rerun`/`stop_auto_rerun` messages are represented as an
inactive capability in v1. They do not keep the initial request open. Timer
scheduling can be added later using the current client-state mirror and normal
fragment request path.

#### Stable run completion

Publication follows lifecycle semantics:

| Event/outcome | Reducer behavior |
|---|---|
| Run start | Fork/update `working_tree`; keep serving the prior committed revision. |
| `FINISHED_EARLY_FOR_RERUN` | Continue the same accepted operation. Do not publish or perform final stale cleanup. |
| Successful full run | Apply full-run cleanup, reconcile state/actions/resources, then publish. |
| Successful fragment run | Apply cleanup for the executed fragment set, then publish the complete merged tree. |
| `st.stop()` | Publish the ordinary partial output as a successful stopped run. |
| Compile failure | Drain the trailing compilation detail, preserve the prior tree as stale, invalidate actions, and publish a safe error status. |
| Unhandled runtime error | Apply the existing error-detail policy, mark output incomplete, invalidate actions for v1, and publish the safe partial result. |
| Page redirect or immediate `st.rerun()` | Continue the same operation through the next run. |

`script_finished` alone is not a sufficient outcome signal. Add a small internal
observer/hook from `ScriptRunner` or `AppSession` if needed to distinguish an
uncaught runtime exception from success and to know that trailing lifecycle
messages have been drained. Avoiding every runtime change is not a goal when a
small explicit signal is safer than timing inference.

One accepted request may produce several runs. Completion means that immediate
work is settled, not that a queue happened to be quiet. File-watcher reruns and
future timers are background transitions: either serialize them as independent
session operations that publish a new revision or disable them for the initial
experiment. They must not race invisibly with an explicit interaction.

One-shot events such as toasts are recorded in the operation result with event
IDs and production revision rather than treated as indefinitely current tree
content. Identical retries return the same recorded events without executing
them again. The event root is still reduced so frontend parity can be tested.

### Semantic capability registry

Every known `Element` and `Block` variant has one registry entry with:

1. Public semantic type.
2. Allowlisted public property projection.
3. Current-state projection, if applicable.
4. Resource extraction and preview policy.
5. Capability by mode: `inspectable`, `interactive`, `browser_required`, or
   `decorative`.
6. Action schema, semantic validator, and wire codec when interactive.
7. Explicit unsupported reason/fallback guidance for incomplete modes.

A generated CI check compares the registry with current proto oneofs. Adding a
new variant without a capability declaration fails the check. Unknown future
variants serialize as bounded `unknown` nodes and never become callable.

#### Public vocabulary, not protobuf JSON

Do not call `MessageToDict` and publish the result:

- the messages are deltas, not a complete tree;
- bytes become large base64 fields;
- element protos often do not contain current client values;
- internal names, defaults, IDs, hashes, paths, and implementation fields would
  become accidental compatibility contracts; and
- public distinctions can be lost during marshalling.

Explicit serializers use public command/parameter names where accurate:
`caption`, `body`, `help`, `disabled`, `column_config`, and `toggle`, for
example. Constructor-like properties and current `state` remain separate.
Callbacks and arbitrary Python values are never recoverable public properties.
Normalize common envelopes as `app: {title, description}`,
`page: {path, title, description}`, and action `node_id`; reserve "internal
widget ID" for the private protocol identity.

Current widget values are reconciled from the client mirror and the backend's
serialized registered widget state at stable boundaries. A narrow internal
`AppSession`/`SafeSessionState` accessor may expose `get_widget_states()` to the
controller; it must not expose `filtered_state` or arbitrary user keys.

#### Selective semantic metadata instead of a second JSON stream

Requiring every command to build a full JSON object beside its proto would:

- touch every command and hot enqueue path;
- serialize data even when no semantic client exists;
- create two representations that can drift;
- complicate placeholders, fragments, add-rows, and stale cleanup; and
- risk exposing original Python objects that the browser never receives.

The preferred contract is explicit per-element serialization over emitted
messages. Where marshalling irreversibly loses useful public meaning—such as a
convenience chart type, a user key, or a new authored description—attach a small
internal semantic descriptor to the exact enqueued node or add an appropriate
proto field that also benefits the frontend. The descriptor carries only
allowlisted metadata such as public type and authored semantics, not a second
payload.

The prototype should test an in-message internal descriptor versus a
session-side registry. Whichever is chosen must follow placeholder replacement,
page changes, fragments, and stale cleanup by construction. Inferring a public
command from a chart specification or parsing private widget-ID suffixes is not
an acceptable fallback.

New commands must register their semantic capability and any required metadata
at implementation time. They do not need to eagerly emit public JSON during
ordinary browser runs.

#### JSON value rules

The public schema must be loss-aware:

- normal booleans, strings, nulls, arrays, and safe-range integers remain native
  JSON values;
- integers outside interoperable JSON/JavaScript precision retain a decimal
  string plus logical type;
- decimal values retain exact strings and scale/precision metadata;
- dates/times/datetimes use documented ISO 8601 forms with explicit timezone
  semantics;
- NaN and infinities use tagged values rather than invalid JSON tokens;
- binary values are resources, never base64 by default;
- tabular values retain logical Arrow types and nulls; and
- object-valued options may use explicit opaque references only when the
  existing widget wire format maps them unambiguously. Duplicate formatted
  labels remain unsupported until the shared widget protocol can encode option
  identity.

Exact tagged shapes should be frozen only after codec fixtures cover browser,
Python, Arrow, and model-client interoperability.

### Action registry and codecs

Each committed action entry maps:

```text
opaque public action/field ID
    -> source revision
    -> internal widget ID + public semantic node ID
    -> public action kind + current value
    -> enabled/supported state
    -> form membership + submitter
    -> app/fragment rerun scope
    -> JSON input schema + semantic validator
    -> WidgetState wire encoder
```

User `key`, label, and `help` can be returned as descriptive metadata when
available. They do not authorize or address the action. Action IDs may remain
stable while the logical control remains active, but they are valid only when
paired with the exact advertised revision and are never reused for another
control.

Form field IDs are input references, not standalone actions. Each submit button
has a distinct `submit_form` action with the field IDs and schemas accepted for
that submitter:

```json
{
  "id": "act_apply_filters",
  "node_id": "node_filter_form",
  "kind": "submit_form",
  "scope": "app",
  "fields": {
    "field_region": {
      "label": "Region",
      "input_schema": {
        "type": "string",
        "enum": ["All", "Europe"]
      }
    },
    "field_quarter": {
      "label": "Quarter",
      "input_schema": {
        "type": "string",
        "enum": ["2026-Q1", "2026-Q2"]
      }
    }
  }
}
```

A request supplies those field IDs in `widget_state` and this action ID in
`trigger`. A payload-bearing trigger such as chat input carries its typed value
in `trigger.value`.

The codec contract is conceptually:

```python
class SemanticActionCodec(Protocol):
    def schema(self, element: object, current: object) -> JsonObject: ...
    def public_value(self, state: object) -> JsonValue: ...
    def validate(self, value: JsonValue, element: object) -> object: ...
    def to_widget_state(self, value: object, widget_id: str) -> WidgetState: ...
```

Schema, validation, and encoding must share one definition. Existing backend
widget serdes are reused after semantic validation; they are not themselves
sufficient validators. Some serdes coerce, truncate, or accept values that a
browser UI cannot produce.

Validation covers, as applicable:

- active revision and active widget;
- disabled/read-only state;
- JSON and protobuf value type;
- nullability and scalar/range shape;
- option membership, option references, and maximum selections;
- numeric/date/time bounds and step lattice, including offset and precision;
- text and collection length/byte limits;
- file ownership/type/count/size in later phases;
- form membership and submit trigger;
- selection mode and row/column references; and
- server-owned page and fragment scope.

Do not promise Python/JavaScript regular-expression equivalence. A mode that
depends on a frontend-only validator remains unsupported until equivalent
server behavior exists.

Before broad remote release, move generally applicable widget validation into a
shared backend layer used by both browser and agent paths. Otherwise the agent
adapter can reject forged values while the raw WebSocket path still accepts
them, creating two security boundaries and inconsistent semantics.

### Client-state mirror

The mirror stores the complete wire-level client view:

- latest committed widget values;
- values set programmatically by the app/client messages;
- form-local pending values and submit buttons;
- non-rerunning buffered values;
- trigger-like values pending exactly one delivery;
- current page and repeated query parameters;
- query-bound widget behavior; and
- immutable headless context defaults.

At a stable run boundary, reconcile the mirror with active widget definitions
and backend `get_widget_states()`. Remove stale widgets according to the same
full/fragment semantics as the tree. Preserve values buffered only on the
client. Password values may be retained only as protected wire state and are
never serialized into snapshots, logs, errors, or metrics.

For a rerun, start from the complete mirror, apply the one validated transition,
and send the aggregate `WidgetStates` expected by the existing runtime.
Trigger-like values are sent once and cleared after dispatch/reconciliation.
JSON object order never defines callback order.

### Interaction semantics

#### Ordinary controls

V1 changes at most one rerun-triggering ordinary widget per revision. The
controller still sends the complete client state, but exactly one ordinary
value is newly changed. This preserves the closest available human-equivalent
transition and avoids skipping conditional action catalogs.

If later benchmarks justify same-scope batching, define callback ordering
explicitly, reject dependencies that disappear within the batch, and describe
the operation as a coalesced transaction rather than a human click.

#### Triggers

Standalone buttons expose a zero-input trigger. Chat input, menu selections,
and similar payload triggers include their typed payload under the trigger
action. Only one trigger is accepted per interaction. A trigger can carry
previously buffered client values but cannot be combined with a new unrelated
ordinary value.

#### Forms

Each form submit button produces a distinct composite action. Its schema
contains the currently active form fields and values:

- fields are not independently rerunnable;
- submit values belong to exactly one form;
- omitted fields use retained form values;
- exactly one current submit button is set;
- all frontend-equivalent validators must pass;
- the submitted run observes the submitted values; and
- `clear_on_submit` then resets displayed/pending values to widget defaults.

Do not leak unsubmitted form drafts into an unrelated app or fragment rerun.
`enter_to_submit` is keyboard behavior and needs no separate agent action.

#### Non-rerunning values

For supported `on_change="ignore"` controls:

1. validate one action;
2. update the mirror without calling app code;
3. synchronize a bound query parameter when browser behavior requires it;
4. publish a new semantic revision with the pending current value; and
5. include it in the next causal rerun.

Not every browser-local mode is equivalent. Passive tab/expander state,
selection modes that register no backend widget, download/link behavior, and
component state require separate registry entries.

#### Pages and query parameters

- On creation, accept an optional normalized `page_path` supplied out of band
  and resolve it through normal navigation during the initial run.
- On an existing session, require `page_path` to match an internal page in the
  latest snapshot. External URL pages remain untrusted links, not navigation
  transitions.
- Resolve page transitions through the current `Navigation.app_pages` public
  URL path, never caller-supplied Python paths or script hashes.
- Treat hidden pages as UI-hidden only, never as an authorization boundary;
  authorization remains the app/deployment's responsibility.
- Preserve repeated query parameters as `dict[str, list[str]]`.
- Omission preserves the effective query state; `{}` clears it.
- Honor protected embed parameters, sanitization, page-change clearing, and
  existing widget/query binding behavior.
- Do not combine page/query transitions with widget actions in v1.
- Dynamic navigation emitted by the caller's run is authoritative over any
  initial session metadata.

### Revisions, retries, and concurrency

`snapshot.revision` is service-owned and monotonically advances only when a new
snapshot is atomically published. Snapshot-producing changes include:

- committed tree or action catalog;
- current page/navigation/query state;
- buffered non-rerunning value;
- a safe error/partial tree;
- resource/completeness metadata; or
- support limitation.

In-flight operation state is independent. Each operation has a monotonically
increasing `operation.sequence`, which advances when its status or one-shot
events change without invalidating actions from the latest committed snapshot.
Snapshot revision does not advance for heartbeat acknowledgements, internal
logs, HTTP wait expiry, or unpublished intermediate deltas.

`request_id` behavior:

- key creation by `(principal, app, request_id)`;
- key later interactions by `(principal, session, request_id)`;
- store a canonical body hash and running/terminal result;
- same ID and body joins/returns the existing operation;
- same ID and different body returns `request_conflict`; and
- expire records through a bounded LRU/TTL after retaining any referenced
  resources long enough to replay the result.

Deduplication is process- and retention-bounded. It is not durable
exactly-once execution. A client that loses an uncertain response first retries
the same ID or polls; it does not generate a new ID automatically.

Permit one distinct operation in flight per session. Do not rely on
`ScriptRequests` coalescing as HTTP concurrency control: its purpose and
trigger/page precedence do not preserve request boundaries.

### Response envelope and operation state

Every `interact` and get-state JSON response has:

```json
{
  "schema_version": "1",
  "operation": {
    "request_id": "choose-region-1",
    "status": "succeeded",
    "sequence": 2,
    "events": []
  },
  "session": {"id": "ses_7f3a"},
  "snapshot": {
    "revision": "rev_2",
    "complete": true
  },
  "error": null
}
```

The abbreviated `snapshot` above stands for the complete canonical snapshot.
`operation` is nullable when rejection occurs before a request ID is accepted;
`session` and `snapshot` are nullable before a creation request has established
them. `operation.status` is one of `running`, `succeeded`, `failed`, or
`timed_out`. `operation.events` contains bounded one-shot events produced by
that operation; retries return the same events without executing app code.

The static descriptor keeps its separate documented envelope. Successful
resource reads return bytes; failed resource reads return the common JSON error
shape with `operation: null` when no operation/request ID applies.

`snapshot.complete` indicates whether the run/tree result completed. It does
not mean every dataset is inline; nodes and resources have their own
`complete` fields. An app-level failure can publish a safe partial snapshot
with `complete: false` and no actions.

A stale request uses a new request ID and adds:

```json
{
  "error": {
    "code": "stale_revision",
    "message": "The app changed. Read the latest snapshot before acting.",
    "retryable": false,
    "recovery": "read_state_then_submit_new_request",
    "details": {
      "current_revision": "rev_3",
      "state_url": "/_stcore/agent/v1/sessions/ses_7f3a"
    }
  }
}
```

The actual response retains the common envelope around this error. A stale
response includes the latest committed snapshot when it fits the response
budget; otherwise `state_url` is the recovery path.

### Errors, long runs, and recovery

Separate transport rejection from accepted app execution:

- malformed, stale, disabled, unauthorized, unsupported, mixed-scope, or
  oversized input rejects before state mutation and executes no callback;
- accepted callbacks and external side effects cannot be rolled back;
- an execution exception returns the user-safe partial result and invalidates
  actions for v1;
- an explicit no-change rerun, page transition, or close can recover after a
  failed revision; and
- infrastructure failures remain distinct from app-level error states.

Use a bounded HTTP wait that is shorter than the operation/run budget. On wait
expiry, return `202` and let `GET` observe the same in-flight operation and last
committed snapshot. Do not implicitly rerun. A Python/native call that ignores
cooperative cancellation cannot be safely killed by the HTTP handler; it
continues to consume quota until it exits or the worker is terminated.

HTTP wait expiry leaves `operation.status: "running"`. Exhausting the separate
execution budget produces terminal `operation.status: "timed_out"` with
`run_timed_out`, makes the session unavailable for further actions, and begins
cooperative close. Code that does not stop remains charged to deployment limits.

Suggested stable error codes include:

```text
invalid_request
authentication_required
session_not_found
session_expired
session_busy
stale_revision
request_conflict
unknown_action
unsupported_interaction
invalid_input
output_limit_exceeded
resource_expired
run_failed
run_timed_out
```

### Data and resource broker

Keep semantic structure/actions inline and externalize large bodies:

- eager dataframe/table: Arrow schema, logical types, known shape, bounded typed
  preview, `complete` flag, and an Arrow resource;
- lazy dataframe: schema and initial chunk, explicit incompleteness, no v1
  continuation;
- chart: authored description plus only reliably extractable type/encoding
  metadata, with native spec and emitted data as resources;
- media: caption/description/MIME and already-known dimensions or duration, with
  client-visible bytes;
- download: metadata and existing bytes; deferred generation stays an action;
- large text/JSON/code: bounded source preview and full UTF-8 resource.

Do not rasterize charts, run OCR/transcription, infer a chart's conclusion, or
scan an entire lazy source to improve the snapshot.

Reuse existing storage primitives but add an explicit internal registration API
that takes validated session/principal ownership. `MediaFileManager.add`
currently derives ownership from `ScriptRunContext`, while semantic conversion
runs outside user script context. Do not impersonate a script context or
register resources to a dummy session.

Each linked resource has a descriptor:

```json
{
  "id": "res_123",
  "url": "/_stcore/agent/v1/sessions/ses_7f3a/resources/res_123",
  "media_type": "application/vnd.apache.arrow.file",
  "size_bytes": 48120,
  "complete": true,
  "expires_at": "2026-09-06T10:05:00Z",
  "external": false
}
```

`size_bytes` may be absent when not known without materialization. An external
authored URL sets `external: true`, is never proxied automatically, and does not
claim a Streamlit lease.

The broker:

- creates random resource references that reveal no internal media/session ID
  or path;
- reauthenticates every read;
- verifies principal, app, session, worker/storage namespace, lease, and range;
- applies per-resource/session/deployment byte quotas;
- pins bytes referenced by the latest snapshot and retained retry results;
- releases unreferenced resources after a grace period and all resources at
  session close/expiry; and
- marks authored external URLs as external without fetching them.

Every v1 read reauthenticates the caller and verifies principal, app, session,
resource, and lease ownership. Platform-specific signed-URL adapters can be
designed later but are not part of the v1 HTTP contract.

[#16378](https://github.com/streamlit/streamlit/issues/16378) can share the
Arrow-to-media storage and cleanup work, but browser delivery and platform
performance remain a separate rollout. Existing `/media/{file_id}` access is
not by itself an authorization boundary.

Future lazy continuation should call the existing session's bounded backend
dataframe operation and register the returned chunk. It must not become a
general query, filtering, or source-object API.

### Descriptive metadata implementation

Companion slices should reuse one authored value in the frontend and semantic
serializer:

- `app_title`/`app_description`: bounded static fields on `st.App` and the
  descriptor.
- `page_description`: add to page-config protobuf/state, semantic page metadata,
  and explicitly defined browser metadata/accessibility behavior. Following
  additive page config, `None` preserves the previous value and `""` clears it.
- image `alt`: add to the image proto and actual image `alt` behavior, preserving
  `None` versus decorative `""` and list cardinality.
- chart/dataframe `description`: add where the frontend can expose an accessible
  description/summary and the semantic serializer can return the same text.
- media `help`: keep tooltip semantics separate from alternative descriptions,
  captions, and transcripts.

Each slice needs backend validation, proto regeneration where applicable,
frontend rendering, semantic serialization, docstrings/types/examples, and
accessibility tests. The HTTP core does not wait for every description family.

### HTTP adapter

Mount routes through the common Starlette route factory so normal script apps
and `st.App` share base-path, middleware, reserved-path, and shutdown behavior:

| Method | Route | Controller operation |
|---|---|---|
| `GET` | `/_stcore/agent/v1/app` | Read static descriptor without executing code. |
| `POST` | `/_stcore/agent/v1/interact` | Create/rerun/interact/navigate through the one executing operation. |
| `GET` | `/_stcore/agent/v1/sessions/{session_id}` | Read current operation and committed snapshot. |
| `GET` | `/_stcore/agent/v1/sessions/{session_id}/resources/{resource_id}` | Read authorized bytes and HTTP byte ranges. |
| `DELETE` | `/_stcore/agent/v1/sessions/{session_id}` | Close and release the session. |

When `server.enableAgentApi` is false, these routes return 404 and are not
advertised. They respect `server.baseUrlPath`.

Suggested status mapping:

| Condition | HTTP status |
|---|---:|
| Completed creation/interaction | `200` (the envelope distinguishes new/existing session) |
| Accepted operation still running | `202` |
| Malformed JSON/envelope | `400` |
| Invalid transition shape or action value | `422` |
| Missing/invalid credentials | `401` |
| Principal cannot access a session/resource | `404` to avoid enumeration |
| Stale revision, request conflict, or busy session | `409` |
| Expired session/resource | `410` when safe to distinguish |
| Request/resource/rate limit | `413` or `429` |
| App execution error | `200` with typed app status; infrastructure failure uses `5xx` |

OpenAPI describes stable envelopes and error codes. Dynamic action schemas remain
inside each snapshot. Defer `ETag` in v1; snapshot revision alone cannot cover
independent `operation.sequence` changes. A later ETag must cover the complete
GET representation. Conditional requests never execute app code.

The CLI invokes these routes. It must not parse app source, instantiate AppTest,
or maintain its own action codecs.

### MCP adapter

MCP calls the same controller and exposes a fixed set:

```text
describe_app
interact
get_state
close_session
```

Return canonical snapshots through structured content and serialized JSON text
where required by clients. Dynamic action schemas remain in the result; the
tool list must not vary by connection or as a side effect of app-session
interactions. Resource reads reuse the broker through MCP resources or
authenticated links.

`describe_app` and `get_state` are read-only. `interact`, including calls that
create a session, must be conservatively annotated because it can execute
arbitrary code and cause external effects. MCP connection state and Streamlit
app-session state remain separate; a transport reconnect does not silently
create a new app session.

Prefer an official SDK behind an optional adapter if dependency review approves
it. Do not hand-roll an evolving MCP protocol in the runtime or make the SDK a
dependency of semantic/session modules.

### Authentication, authorization, and trust

The transport boundary is:

```text
untrusted caller JSON
    -> request bounds + authentication
    -> principal/app/session authorization
    -> retry + revision + action resolution
    -> semantic validation
    -> trusted internal WidgetState/ClientState construction
    -> untrusted app execution
    -> existing client-visible output/error policy
    -> allowlisted semantic conversion + authorized resources
    -> untrusted application content returned to the caller
```

Required controls:

- disabled by default, with local-only defaults for the first experiment;
- authentication on descriptor, session, interaction, close, and every resource
  read;
- explicit verified-principal mapping into `user_info`/`st.user`; user
  middleware placement alone is not identity mapping;
- no identity, trusted header, internal ID, or arbitrary context override in
  JSON;
- appropriate Origin/XSRF handling for cookie-authenticated mutation; CORS is
  not authorization;
- constant-time comparison for secret credentials where applicable and no
  cross-principal existence leak;
- password write-only handling and existing `client.showErrorDetails`
  redaction;
- no source, local paths, raw protos, auth tokens, secrets, caches, or arbitrary
  session state;
- no server fetch of app-authored URLs;
- prompt-injection/trust markers separate from server-generated tool metadata;
- host confirmation for consequential actions because all side effects are
  unknown by default; and
- request, run, queue, session, action-rate, output, resource, and retention
  limits.

Structured JSON helps distinguish fields; it does not make app text, labels, or
data trustworthy.

### Scale and deployment

An agent session costs roughly one browser session plus a semantic tree, client
mirror, retry cache, and retained resources. It participates in normal
deployment quotas rather than forming an unlimited automation pool.

Multi-worker deployments need sticky routing or a coordinator that routes a
public session ID to its owning Python worker. A persisted JSON snapshot cannot restore
`SessionState`, callbacks, fragment functions, uploads, or Python objects on
another worker. Resource storage must either follow that affinity or be shared
with equivalent authorization.

Hosted rollout is gated per platform on:

- credential-to-principal mapping and `st.user`;
- base paths, reverse proxies, and reserved routes;
- session affinity and worker replacement;
- resource authorization/storage;
- timeouts and streaming proxies;
- quota/accounting;
- embedded/cross-origin behavior; and
- error/audit policy.

### Telemetry and audit

Central product telemetry may record only bounded categories:

- interface enabled;
- transport and operation kind;
- action/element capability category;
- outcome/error class;
- latency and byte buckets;
- supported/unsupported counts; and
- session close/expiry and limit events.

It excludes raw principal/session/action IDs, labels, keys, descriptions,
values, query strings, URLs, data previews, resources, and exception messages.
Respect the existing telemetry setting.

An operator-local audit sink can separately record pseudonymous principal and
session references, revision, authorization result, action category, outcome,
and timing under deployment policy.

## Compatibility and versioning

The protobuf/WebSocket protocol remains internal. Version public concerns
explicitly:

- HTTP route major version;
- snapshot schema version;
- action-schema subset and action-kind semantics;
- resource representations/MIME profiles;
- stable error codes; and
- supported MCP protocol/adapter version.

Within snapshot major version 1:

- add optional fields, node types, action kinds, and limitation codes;
- never change the JSON type or meaning of an existing required field;
- require clients to ignore unknown fields and render unknown nodes as
  non-callable;
- keep node/action/resource IDs session-local and exclude persistence across
  close, restart, or an incompatible revision; and
- require a new major version for breaking interaction or value-encoding
  semantics.

The initial release is experimental, but it still needs a written compatibility
policy. "Experimental" is not permission to expose private protocol fields
without review.

## Validation and implementation slices

### Slice 0 — reducer and codec spike

- Record representative `ForwardMsg` traces from the real runtime/browser.
- Port four-root delta merging, block inheritance, transients, full cleanup,
  fragment cleanup, and lifecycle continuation.
- Build initial semantic registry entries and explicit unknown/unsupported
  nodes.
- Prove current-value reconciliation and codecs for common scalar/selection
  widgets.
- Measure snapshot/resource sizes and establish benchmark baselines.

Exit criterion: normalized reducer state and widget values match browser state
for the representative corpus.

### Slice 1 — real local session and one HTTP operation

- Add `AgentSessionClient`, controller, attached-session TTL, revision,
  creation/interaction retry records, and reliable run outcome.
- Add fallback-title static descriptor, `interact`, `get_state`, and close
  behind the default-off config.
- Support text/layout/metric output plus one ordinary action per revision.
- Cover no-change rerun, long-running `202`, compile/runtime error, stale
  revision, busy session, and cleanup behavior.

Exit criterion: a filtered dashboard can be opened and driven through a real
runtime without a browser.

### Slice 2 — forms, fragments, pages, and resources

- Implement form mirror/submit/clear behavior and frontend validator policy.
- Implement buffered `on_change="ignore"` state.
- Add exact manual fragment and dialog merging.
- Add navigation/query transitions.
- Add owner-aware Arrow/chart/media resources, leases, previews, and limits.
- Complete the declared initial widget and output matrix.

Exit criterion: form, chat, multipage, and fragment fixtures pass browser parity
and adversarial resource tests.

### Slice 3 — ecosystem adapters and author context

- Add CLI over HTTP.
- Share normalized semantic snapshots/capability definitions with AppTest.
- Ship explicit `app_title`/`app_description`, `page_description`, and
  element-family description/accessibility slices independently.
- Update docs, canonical examples, templates, bundled skills, and the feature
  definition of done.
- Add fixed MCP tools after HTTP contract review.

Exit criterion: documented agents can discover, verify, and use representative
apps with equivalent results across adapters.

### Slice 4 — platform and richer interaction gates

- Verify hosted identity, affinity, resources, quotas, and external routes.
- Add uploads/chat attachments, lazy continuation, deferred downloads,
  dataframe/chart selections, editor patches, timers, streaming/cancel, and
  browser handoff as separately bounded capabilities.

## Testing strategy

### Unit and generated coverage

- Registry generation fails when any current element/block variant lacks a
  declared capability.
- Every serializer tests normal, missing, unknown-field, truncation, redaction,
  special-value, and resource cases.
- Every action codec tests schema/validator/encoder agreement, boundaries,
  nullability, precision, duplicate labels, and malicious payloads.
- Reducer tests cover every delta kind, all roots, placeholders, block
  inheritance, transients, full/fragment cleanup, outside-container fragment
  writes, `FINISHED_EARLY_FOR_RERUN`, compile errors, runtime errors, and
  unexpected references.
- Lifecycle tests cover create, retry, stale revision, concurrent calls, `202`
  polling, close during run, idle/absolute expiry, queue/output limits, and
  process shutdown.

Frontend tests for `AppRoot`, stale visitors, and `WidgetStateManager` provide
behavioral fixtures; code need not be mechanically shared across Python and
TypeScript.

### Real-runtime integration

Use in-process Runtime/ASGI integration tests for:

- initial run and dynamic action discovery;
- one ordinary callback and trigger reset;
- `st.rerun()` chains and redirects;
- forms with multiple submitters, validation, and `clear_on_submit`;
- buffered values and query bindings;
- manual/nested fragments, dialogs, and outside-container writes;
- dynamic multipage navigation and repeated query parameters;
- programmatic widget updates;
- runtime/compile errors and recovery; and
- base paths and disabled-route behavior.

The integration path must create a real `AppSession`, not invoke AppTest.

### Cross-client parity

Drive the same fixtures through:

1. the browser/`WidgetStateManager`;
2. the agent API and real `AppSession`; and
3. AppTest where that feature is supported.

Assert:

- Python widget return value;
- callback order and count;
- resulting session-state behavior;
- full versus fragment scope;
- form pending/reset semantics;
- trigger reset;
- active/stale node set;
- page/query result; and
- normalized semantic content.

The browser is authoritative for frontend-owned behavior. AppTest is a useful
comparison, not the sole oracle.

### Security and resource tests

- Attempt raw/guessed internal IDs, wrong types, stale actions, disabled/removed
  controls, cross-form/cross-fragment requests, and values immediately outside
  every bound.
- Verify rejected requests run zero callbacks.
- Cross principals, apps, sessions, worker generations, resource IDs, expired
  links, and retry records.
- Fuzz JSON nesting, arrays, Unicode, dates, large/special numbers,
  chart/Arrow metadata, and request-ID conflicts.
- Verify every error-detail configuration and no path/token/content leakage.
- Verify external URLs are never fetched.
- Test HTTP byte ranges, MIME, quotas, cleanup, and retention for retried
  responses.
- Confirm app content cannot alter MCP tool definitions or server-generated
  action schemas.

### Browser, accessibility, and external tests

Browser E2E remains required for frontend rendering, form validators, keyboard
behavior, media, components, and every new description parameter. Compare
semantic output to browser-visible values rather than volatile internal IDs.

Before enabling a hosted platform, external tests cover credentials, `st.user`,
base paths, proxies, cross-origin policy, session affinity/failover, resource
URLs, storage, and timeout behavior. Local success is not evidence those paths
work on SiS or Community Cloud.

## Alternatives considered

### Publish raw protobuf JSON

- **Strength:** Smallest prototype and automatic field coverage.
- **Problem:** Publishes deltas, internal names/IDs/defaults, and base64 bytes;
  lacks merged state/current values; creates an accidental compatibility and
  security boundary.
- **Decision:** Use only for internal diagnostics, never as the public contract.

### Make every command emit a full second JSON representation

- **Strength:** Exact access to public call-site names and original inputs.
- **Problem:** Broad hot-path changes, duplicate serialization, drift, stale
  cleanup complexity, and unnecessary exposure of Python objects.
- **Decision:** Require an explicit semantic registry and selective metadata,
  not two eager payload streams.

### Serve AppTest over HTTP

- **Strength:** Existing tree wrappers and interaction helpers make a fast demo.
- **Problem:** Mocked process-global runtime, incomplete frontend behavior,
  production lifecycle/resource gaps, and unsafe concurrent serving.
- **Decision:** Reuse fixtures/codecs/semantic adapters; never use its runner as
  the service.

### Use a browser or WebMCP as the core

- **Strength:** Highest fidelity for visual behavior and custom components.
- **Problem:** Requires browser resources and still loses typed data behind
  rendering; less suitable for server-to-server automation.
- **Decision:** Keep as compatibility fallback and future state-preserving
  handoff, not the core.

### Accept arbitrary multi-widget transactions

- **Strength:** Fewer reruns and convenient parameterized reports.
- **Problem:** Can skip conditional states, combine callbacks and side effects
  in a sequence the UI cannot produce, and cross form/fragment boundaries.
- **Decision:** One ordinary action in v1; forms remain the deliberate batch
  primitive. Revisit measured same-scope batching separately.

### Full-rerun every action

- **Strength:** Avoids fragment client work.
- **Problem:** Changes execution scope, cost, callbacks, side effects, and
  dialogs.
- **Decision:** Implement exact supported fragments or mark them
  browser-required.

### Markdown-first observations

- **Strength:** Compact and readable for models/humans.
- **Problem:** Lossy for nesting, identity, typed values, schemas, completeness,
  media, and versioned validation; a custom fenced dialect becomes another UI.
- **Decision:** Canonical JSON only in v1. Derive a bounded Markdown projection
  later if benchmarks justify it.

### Generate a route or MCP tool per widget

- **Strength:** Native-looking typed calls for the current screen.
- **Problem:** Dynamic tool/schema churn, unstable names, form/dependency
  mismatch, prompt-cache cost, and MCP per-session determinism constraints.
- **Decision:** Stable operations with dynamic actions in results.

### Require authors to declare domain tools

- **Strength:** Best intent, schemas, safety descriptions, and long-term API
  stability.
- **Problem:** Existing apps gain nothing and authors duplicate UI logic.
- **Decision:** Keep custom FastAPI/MCP routes today and consider optional domain
  actions later; do not require them for automatic app access.

## Open questions

1. What is the narrowest reliable `RunOutcomeObserver` hook, and how should
   source-file/background reruns be serialized relative to explicit operations?
2. Should selective semantic metadata travel on internal `ForwardMsg` metadata
   or through a session-side registry, and which identity makes cleanup
   unambiguous?
3. Can widget schema, backend validation, and browser/agent codecs share a
   declarative definition incrementally without forcing a frontend rewrite?
4. Which exact value-tag encoding should v1 use for large integers, decimals,
   temporal values, NaN/infinity, and unambiguous object-valued choices?
5. Which platform resource-authorization design works with current media
   storage, ranges, shared storage, and agent-session affinity?
6. What defaults should apply to HTTP wait, run budget, idle/absolute TTL,
   sessions per principal, queued/output bytes, preview size, and resource
   retention?
7. Should runtime-error partial trees expose safe actions after parity evidence,
   or remain actionless until an explicit recovery rerun?
8. When same-scope batching is reconsidered, what callback ordering and
   side-effect model can be documented and tested?
