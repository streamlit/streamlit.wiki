---
author: lukasmasuch
created: 2026-09-06
---

# Agent app interface: a semantic client of the existing rerun path

## Summary

Implement the [product spec](./product-spec.md) as a new `SessionClient` on the
real `Runtime` / `AppSession` path. One `interact` operation validates a JSON
patch, builds the same `ClientState` the browser would send, waits for a
stable run boundary, and projects the merged delta tree into public-API JSON.

Keep the public surface small. Put complexity in four server-side places:
tree merge, client-state parity (especially forms), per-element serializers,
and artifact access. Do not add a second script runner, a Markdown renderer,
or a dual JSON payload on the browser enqueue path.

## Problem

The product endpoint looks like “POST widget state, get JSON.” The technical
work is reproducing enough of the browser client to make that true.

Facts from the current codebase:

| Existing piece | Implication |
|---|---|
| [`SessionClient`](../../lib/streamlit/runtime/session_manager.py) is `write_forward_msg` plus optional `client_context` | The transport need not be a WebSocket. `StarletteSessionClient` is one implementation, not the runtime. |
| [`Runtime.connect_session`](../../lib/streamlit/runtime/runtime.py) / [`handle_backmsg`](../../lib/streamlit/runtime/runtime.py) | A headless client can attach to a normal session and submit `BackMsg.rerun_script`. Connecting does not start a run; the first `ClientState` does. |
| [`ClientState.proto`](../../proto/streamlit/proto/ClientState.proto) | Widget states, page, query, fragment id, and context already enter one rerun request. The agent API should fill this after validation, not invent a parallel runner. |
| [`AppRoot`](../../frontend/lib/src/render-tree/AppRoot.ts) | The backend does not keep a render tree. Deltas, stale-node cleanup, and fragment ownership live in the frontend. The agent client must merge the same way. |
| [`WidgetStateManager`](../../frontend/lib/src/WidgetStateManager.ts) | Form buffering, submit, and `clear_on_submit` are client behavior. Backend `AppSession` will not do this for free. |
| [`AppTest`](../../lib/streamlit/testing/v1/app_test.py) / [`parse_tree_from_messages`](../../lib/streamlit/testing/v1/element_tree.py) | Useful codecs and a partial tree parser. The runner mocks process-wide `Runtime`, skips many element types, and is the wrong serving architecture. |
| [`MediaFileManager`](../../lib/streamlit/runtime/media_file_manager.py) | Bytes and `/media/{id}` already exist. Registration currently infers the session from script context, and the media route is not a principal check. |

Exposing the WebSocket protobufs would freeze an internal browser protocol.
Wrapping AppTest would fork production behavior. The missing abstraction is
an in-process semantic client.

## Proposal

### Architecture

```
Agent / CLI / MCP
        │
        ▼
HTTP routes  (/_stcore/agent/v1/interact, GET, DELETE)
        │
        ▼
Agent session controller
  - auth, TTL, one in-flight op, retries, expected_revision
  - action catalog validation
        │
        ├─► Runtime.connect_session / handle_backmsg
        │         │
        │         ▼
        │   AppSession + ScriptRunner  (unchanged execution)
        │         │
        │         ▼
        │   AgentSessionClient.write_forward_msg
        │
        ▼
Tree reducer  (AppRoot rules: paths, fragments, four roots)
        │
        ▼
Element serializers + action registry  →  committed JSON snapshot
        │
        ▼
Media storage (Arrow, specs, files) with explicit session lease
```

Suggested modules (names can move; boundaries should not):

- `lib/streamlit/semantic/` — nodes, serializers, codecs, capability
  registry. No HTTP, MCP, or testing imports.
- `lib/streamlit/runtime/agent_session.py` — client, controller, lifecycle.
- `lib/streamlit/web/server/starlette/starlette_agent_routes.py` — HTTP
  envelope, auth, errors.

AppTest should consume the semantic projection later. Do not refactor its
query API as a v1 requirement.

Keep the `AgentSessionClient` connected between HTTP calls.
`disconnectedSessionTTL` is for websocket reconnects; a connected agent
session needs its own idle TTL.

### Interact is ClientState, not a new runner

`POST /interact` maps to one accepted operation:

1. Authorize the handle (or create a session and request the initial run).
2. If this is a retry of an already accepted `request_id`, return the
   cached outcome or in-flight status. Do not run again.
3. Validate `expected_revision` and the patch against that revision’s
   action catalog (ids, enabled, types, bounds, options, form membership,
   single trigger, single scope).
4. Merge the patch into the retained client widget mirror. Unmentioned
   values persist. Resolve page path → `page_script_hash` from the current
   navigation map. Derive `fragment_id` from the selected actions, or leave
   it empty for a full rerun.
5. `handle_backmsg(session_id, BackMsg(rerun_script=ClientState(...)))`.
6. Wait until the run *chain* is complete (`script_finished` success or
   fragment success, including `FINISHED_EARLY_FOR_RERUN` continuations and
   page redirects), or until the HTTP wait budget expires.
7. Publish an immutable snapshot from the reduced tree.

Creation accepts page and query as initial navigation context only. It
does not accept widget state. Do not load a Python file named by the
caller.

Advertise no browser `cached_message_hashes`. Keep in-memory protos; do
not serialize to protobuf JSON as the public response.

Completion is lifecycle, not “the queue went quiet”:

| Event | Publish? |
|---|---|
| Run starts | Keep the previous snapshot readable. |
| `FINISHED_EARLY_FOR_RERUN` | Continue the same operation. |
| `FINISHED_SUCCESSFULLY` | Full-run stale cleanup, reconcile widget mirror, publish. |
| `FINISHED_FRAGMENT_RUN_SUCCESSFULLY` | Fragment cleanup, publish the **full** merged tree. |
| Compile failure | Prior snapshot stale; expose the permitted error; no actions. Drain the lifecycle batch — compile detail is queued after finish today. |
| Runtime exception | Honor the app’s error-display policy; mark output incomplete. A finish marker can accompany an exception delta. |
| `st.stop()` | Successful early completion with emitted content. Not an execution failure. |
| `run_every` / `auto_rerun` | Do not schedule in v1. Record as a limitation. Do not hold the initial request open for timers. |

`write_forward_msg` stays non-blocking on the event loop. Decode Arrow and
build snapshots off the hot append path, with a bounded backlog.

### JSON serializers: contract yes, dual enqueue payload no

The product goal is that snapshot properties match public API names
(`label`, `help`, `options`, `column_config`, `body`) and can carry extras
the proto currently buries (dataframe schema, row counts, chart command
identity).

**Option A — every command also emits a JSON blob beside its proto**
(the idea under discussion).

- Pros: exact constructor names; easy to add extras; no proto→public
  mapping table.
- Cons: every `st.*` call on the browser path pays a second serialization;
  two sources of truth will drift; easy to leak Python objects and
  callbacks; placeholder replacement, fragments, and stale cleanup now
  have two payloads to keep in sync; the hottest enqueue path is the wrong
  place to grow.

**Option B — protobuf JSON as the observation**

- Pros: almost no new code.
- Cons: internal field names, binary encodings, defaults, and
  implementation wrappers (`checkbox` vs `toggle`, encoded dataframe
  columns). Models know the public API, not `Element.proto`.

**Option C — explicit serializer contract, snapshot-time projection** ✅

Each capability entry owns:

1. Public `type` and an allowlisted property map from the merged node.
2. Bounded preview + resource extraction.
3. Inspectable / interactive / browser-required classification.
4. If interactive: input schema, validation, and serde wiring.

Serializers run when publishing a snapshot, only for agent (and later
AppTest snapshot) consumers. Browser sessions do not build JSON.

Where marshalling already destroys meaning that agents and accessibility
both need — `alt`, `page_description`, maybe a stable chart-kind hint —
add it to the proto and the frontend. That is a small, shared field, not a
parallel document.

Where the data already exists at snapshot time — Arrow schema, row/column
counts, Vega encodings — compute it in the serializer. Do not store a
second copy at enqueue.

New commands must register a capability entry in the same change that
adds the element. Missing registration fails CI, it does not silently
become an empty node.

This is the user’s “explicit JSON representation” intent, implemented as a
contract rather than a second wire format.

### Validation and widget values

Do not assign `st.session_state` and hope. After semantic validation, use
existing widget serdes to build `WidgetState` protobufs. Serdes are not
complete validators: e.g. selectbox can deserialize a string that is not
in `options` when `accept_new_options` is false. The agent boundary must
enforce the catalog.

- Action IDs are opaque and revision-scoped. Surface `key` and `label` on
  the element for discovery.
- Displayed option values when the protocol supports them. Object-valued /
  index-based widgets need explicit references; duplicate labels may be
  unsupported until a shared fix exists.
- Password inputs are write-only in snapshots.
- JSON object order is not callback order. Callbacks follow normal runtime
  ordering over the batched values.
- Reject unknown action IDs. Do not ignore them (Opus 5’s `unset` list is
  too easy to miss for a trigger).

### Forms and fragments without extra public verbs

Forms:

- Fields are not independently rerunning actions. The catalog ties them to
  their form and to each submit button.
- A valid interact sends that form’s values (supplied ∪ retained) plus
  exactly one submit trigger.
- Implement `clear_on_submit` in the client mirror, then reconcile any
  server-issued widget updates.
- Do not leak unsubmitted form values into unrelated reruns.

Fragments:

- No public `fragment_id`.
- If all selected actions belong to one fragment, set `ClientState.fragment_id`
  to that fragment. If they belong to the app, send a full rerun. Mixed
  scopes fail.
- Merge fragment deltas onto the existing tree using frontend ownership
  rules, including writes that land outside the fragment’s container.
- Do not “fix” fragment actions by running the whole script.

Buffered widgets outside forms update the mirror and bump revision without
calling `handle_backmsg` until a rerunning action arrives.

### Sessions, retries, errors

- Opaque public handle ≠ internal `AppSession.id`.
- One operation in flight. Concurrent interact → busy.
- Check auth and `request_id` before stale-revision, so a legitimate retry
  of an in-flight call can read progress.
- HTTP wait budget ≠ run budget. `202 running` leaves the last committed
  snapshot in place (`null` before the first publish).
- Retries are best-effort within process lifetime. They are not
  exactly-once across a crash. Clients must not invent a new `request_id`
  to “try again” after uncertainty on a trigger.
- Distinct errors: expired session, stale revision, busy, invalid input,
  unsupported interaction, conflicted `request_id`, run error,
  resource expired.
- Idle TTL, max sessions, body/run/memory limits. Close/expiry shut down
  the `AppSession` and drop artifact leases. Cooperative stop only: a
  blocked native call cannot be hard-killed from the HTTP handler.
- Multi-worker deployments need the same session affinity they already
  need for uploads. An opaque handle does not teleport Python state.

### Media and Arrow

At snapshot time, register already-emitted Arrow, chart JSON, and oversized
text in media storage. Return URL, MIME type, size if known, and expiry.

Reuse [#16378](https://github.com/streamlit/streamlit/issues/16378) storage
work for agent sessions even if the websocket dataframe path stays as-is.

Two required changes vs naive reuse:

1. **Explicit session on register.** Snapshot code does not run in script
   context. `MediaFileManager.add` must take the validated owning session
   instead of `get_script_run_ctx()`.
2. **Authorize GETs of newly exposed data.** File-id lookup is not an ACL.
   Bind Arrow/chart URLs to the session/principal (signed capability or
   session-qualified route). Existing public images that the app already
   placed on `/media` can keep today’s behavior until a broader media
   auth design lands; do not silently widen table/chart data.

Pin artifacts for the published snapshot and retained retry responses for
a bounded lease so ordinary rerun cleanup does not expire the URL just
returned. Expired links fail explicitly.

Lazy dataframes: first chunk only in v1, marked incomplete. Later range
reads must use the session’s existing lazy backend operations, not a new
query engine.

### Authoring fields and transports

- `app_title` / `app_description` live on `st.App` and are readable without
  executing a page. Include them on snapshots and on a later descriptor
  route.
- `page_description` is a page-config proto field, additive like
  `page_title`. Surface it in the snapshot and in whatever accessible
  page metadata the frontend already has.
- `alt` (and media description/help where specified) belong on the relevant
  element protos **and** in real accessibility behavior, then in the
  serializer. Do not add JSON-only fields that the browser ignores.

Mount agent routes through the common route factory so script apps and
`st.App` share `baseUrlPath` and middleware order. User middleware still
does not magically populate `st.user`; map identity like the websocket
path does.

CLI: HTTP client, same JSON.

MCP: same controller, structured content = the versioned snapshot. Prefer
an official SDK behind an extra over a hand-rolled protocol core.

Deterministic defaults for missing browser context (timezone UTC, `en-US`,
light). Document them. JSON cannot override trusted headers.

## Alternatives considered

| Approach | Why not for v1 |
|---|---|
| Public WebSocket / raw protobuf JSON | Freezes the browser protocol; every client reimplements merge and validation. |
| AppTest as a network service | Mocked runtime, incomplete elements, no production media/auth/TTL. Reuse codecs, not the runner. |
| Markdown (or `st:` fences) as the canonical document | Lossy for identity, schema, nesting, and validation. A dialect becomes a second UI. Optional later projection. |
| One MCP/OpenAPI tool per live widget | Violates MCP tool-list stability; token-heavy; bad fit for branching UIs. |
| Author-only `@st.tool` / FastAPI | Best for curated domain APIs; does not make existing apps reachable. Complementary. |
| Stateless one-shot `query` that sets widgets before first run | Widget ids and constraints do not exist yet. Hidden warm-up is still a session. |
| Full rerun for every fragment action | Changes cost and side effects; breaks dialogs. Mark unsupported modes instead. |
| Dual JSON payload on every enqueue | Hot-path cost and dual-source drift. Use snapshot-time serializers plus a few shared proto fields. |
| `st.context.is_agent` in v1 | Encourages a second app surface. Prefer context humans also see. |

## Implementation slices

1. **Reducer spike.** Replay recorded frontend traces: full runs,
   placeholders, fragment writes outside the fragment container, forms,
   `clear_on_submit`, navigation, programmatic widget updates,
   compile/runtime errors. Compare structure and current values to the
   browser. Freeze JSON examples only after this.
2. **Local session.** `AgentSessionClient` + controller + `interact` /
   GET / DELETE. Prove a filter dashboard, a form with two submit buttons,
   chat, and a manual fragment. Tests for stale revision, retry, busy,
   timeout, expiry.
3. **Serializers and resources.** Core widget/element coverage, Arrow
   registration, leases, size limits. CI check that every proto variant
   has a capability row.
4. **Authoring + adapters.** `app_title` / `page_description` / `alt`
   slices with accessibility tests; CLI; AppTest projection; then MCP.
   Update skills and examples with each shipped capability.
5. **Platform gates.** Identity mapping, cross-session denial, expired
   artifacts, base paths, multi-worker affinity. Enable each host only for
   verified capabilities.

Unit-test reducers and codecs. Integration-test the real runtime.
Browser parity compares values, callbacks, rerun scope, and query updates
— not volatile IDs. AppTest is an extra comparison where it already
supports the element, not the oracle.

The complexity budget is merge correctness, client-state parity, explicit
element contracts, and resource lifetime. That is enough. It is also
unavoidable: a single JSON endpoint does not make those problems
disappear; it just keeps them off the public API.
