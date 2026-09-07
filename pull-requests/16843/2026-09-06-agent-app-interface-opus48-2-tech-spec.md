---
author: lukasmasuch
created: 2026-09-06
---

# Agent app interface: a semantic client on the real runtime

## Summary

Implement the [product proposal](./product-spec.md) as a **new client of the
normal Streamlit runtime** — not a new script engine and not an AppTest service.
A headless `AgentSessionClient` receives the same `ForwardMsg` stream the browser
gets; a reducer merges it into a working tree; per-element **serializers** project
that tree into the public JSON contract; and one `interact` operation validates a
widget patch, drives one rerun chain, and publishes an immutable snapshot. HTTP,
CLI, and MCP are thin adapters over the same controller and the same versioned
JSON. Large data and files are registered in existing media storage and returned
as links.

The endpoint is simple. The engineering is concentrated in four places:
**merge correctness, client-state parity, explicit per-element contracts, and
resource access/lifetime.** Everything else reuses what already exists.

## Problem

The product spec's single `POST /interact` hides real complexity: Streamlit's
"current observation" and "legal next inputs" are produced by a *browser* today,
and some behavior (delta merging, stale cleanup, form buffering, `clear_on_submit`,
fragment ownership, completion detection) lives partly in the frontend. The risk is
reimplementing that behavior badly or, worse, forking the script runner.

### What this checkout already gives us

Verified against the working tree (paths below), so the plan reuses real seams
rather than assumed ones.

| Existing code | What it establishes |
|---|---|
| [`SessionClient`](../../lib/streamlit/runtime/session_manager.py), [`Runtime.connect_session`](../../lib/streamlit/runtime/runtime.py) | The runtime connects any client implementing `write_forward_msg` + client context. The transport need not be a WebSocket. |
| [`AppSession.request_rerun`](../../lib/streamlit/runtime/app_session.py), [`ClientState.proto`](../../proto/streamlit/proto/ClientState.proto) | Widget state, page, query string, fragment scope, and context already enter one rerun path. |
| [`AppRoot`](../../frontend/lib/src/render-tree/AppRoot.ts), [`App.tsx`](../../frontend/app/src/App.tsx) | Tree merging and stale-node cleanup depend on run status and fragment ownership — completion is more than "last delta seen". |
| [`WidgetStateManager`](../../frontend/lib/src/WidgetStateManager.ts) | Form buffering, submit validation, and `clear_on_submit` reset include frontend behavior we must replicate server-side. |
| [`AppTest._run`](../../lib/streamlit/testing/v1/app_test.py), [`parse_tree_from_messages`](../../lib/streamlit/testing/v1/element_tree.py) | A reusable tree parser and widget codecs — but AppTest mocks the process-wide runtime and skips non-delta messages, so it is a *source of codecs*, not the serving runtime. |
| [`Dataframe.proto`](../../proto/streamlit/proto/Dataframe.proto), [`ArrowData.proto`](../../proto/streamlit/proto/ArrowData.proto) | Eager Arrow bytes and lazy initial chunks/schema already exist. |
| [`MediaFileManager`](../../lib/streamlit/runtime/media_file_manager.py), [`create_media_routes`](../../lib/streamlit/web/server/starlette/starlette_routes.py) | Storage and serving can be reused, but session-reference tracking is *not* per-request authorization. |
| [`st.App`](../../lib/streamlit/web/server/starlette/starlette_app.py), [`set_page_config`](../../lib/streamlit/commands/page_config.py) | ASGI routes/middleware exist; the new `app_title`/`app_description`/`page_description` are additive signature changes. |

## Proposal

### Components and boundaries

```mermaid
flowchart TD
    HTTP[HTTP routes] --> Controller[Agent session controller]
    CLI[CLI] --> HTTP
    MCP[MCP adapter] --> Controller
    Controller -->|Validated ClientState| Runtime[Runtime + AppSession]
    Runtime --> Script[Existing ScriptRunner + app]
    Script -->|ForwardMsg| Client[AgentSessionClient]
    Client --> Reducer[Tree + client-state reducer]
    Reducer --> Serializers[Per-element serializers + action registry]
    Serializers --> Snapshot[Immutable JSON snapshot]
    Snapshot --> Controller
    Serializers --> Media[Media storage w/ explicit resource ownership]
    AppTest[AppTest adapter] -.reuses.-> Serializers
```

Suggested code layout (locations, not frozen interfaces):

- `lib/streamlit/semantic/` — transport-neutral nodes, per-element serializers,
  value codecs, and capability definitions. No dependency on testing or MCP.
- `lib/streamlit/runtime/agent_session.py` — the client, session records, request
  validation, lifecycle, and execution coordination.
- `lib/streamlit/web/server/starlette/starlette_agent_routes.py` — route schemas,
  auth/context adaptation, HTTP responses; mounted via the common route factory so
  script apps and `st.App` share behavior and base-path support.
- An **AppTest adapter** that consumes the shared semantic contract without
  refactoring AppTest's test runner.

An agent-session record maps an opaque public handle to a normal `AppSession`,
its attached client, the principal, the committed snapshot, retained client widget
values, pending form/buffered values, the action map, retry records, and expiry.
Keep the client connected *between* HTTP calls; `disconnectedSessionTTL` alone must
not expire a connected agent session.

### 1. Receiving output and detecting completion (merge correctness)

`AgentSessionClient.write_forward_msg` enqueues messages for ordered processing on
the event loop. Keep it non-blocking and bound its backlog — Arrow decoding and
large-resource serialization must not stall delivery to other sessions. Agent
sessions advertise **no** message-cache hashes, so we skip the browser hash-cache
initially. Do not round-trip through a WebSocket or expose protobuf-JSON as the
public response.

The reducer keeps a mutable working tree plus an immutable published snapshot,
addressing nodes by delta path with run ID, active script hash, and fragment
ownership. It preserves all four root containers and applies `new_element`,
`add_block`, `new_transient` with the frontend's replacement/retention rules, and
also tracks non-delta page, query, navigation, config, exception, and lifecycle
messages.

Publication is driven by run lifecycle, not a quiet queue:

| Lifecycle event ([`ForwardMsg.proto`](../../proto/streamlit/proto/ForwardMsg.proto)) | Behavior |
|---|---|
| Run starts | Associate messages with the new run + executed fragment set; keep the prior snapshot readable. |
| `FINISHED_EARLY_FOR_RERUN` | Continue the *same* interaction through the rerun chain; do not publish or clean up as a completed full run. |
| `FINISHED_SUCCESSFULLY` | Apply full-run stale-node cleanup, reconcile client widget state, publish. |
| `FINISHED_FRAGMENT_RUN_SUCCESSFULLY` | Apply cleanup for the executed fragment set; publish the complete merged tree. |
| Compile failure | Keep the prior snapshot as stale, expose the permitted compile error, invalidate actions. (The error detail is queued *after* the finish marker in `AppSession`; drain the lifecycle batch before responding.) |
| Runtime exception | Respect the app's error-display policy and mark output incomplete. An exception delta can accompany a success marker; the marker alone does not prove success. |

Two subtleties to copy from the frontend, with parity fixtures:

- **Fragments are not always self-contained subtrees.** A fragment can write to
  containers outside its body; those deltas must update their real paths, and
  unaffected content must be preserved. An incremental snapshot cannot be rebuilt
  solely from the last request's messages.
- **Completion needs the lifecycle, plus outstanding immediate-rerun work.** Handle
  page redirects as continuation. If message ordering cannot prove completion, add
  a small runtime lifecycle hook — avoiding *all* runtime changes is not a goal.
  `st.stop()` is ordinary early completion (emit what exists); browser-scheduled
  `auto_rerun` is recorded as an unsupported background capability, never used to
  hold the initial request open.

### 2. Explicit per-element serializers with selective metadata (the contract)

This answers the product question "should every element emit this JSON explicitly?"
— **yes to an explicit contract, no to a second eager output stream.**

Each element/block capability entry owns:

1. its public type and **allowlisted** property projection (public names);
2. resource extraction + bounded preview behavior;
3. its inspectable / interactive / `browser_required` modes;
4. its input description, validation, and wire encoding when interactive.

Serializers run over the *merged messages* plus a small semantic context. They do
**not** copy arbitrary `__dict__`, constructor args, or raw proto fields. Current
values come from reconciled client state, not proto defaults. Prefer public
vocabulary (`column_config`, not the dataframe proto's JSON-encoded `columns`;
`toggle`/`caption`, not internal wrapper names).

Where marshalling loses public meaning (convenience charts share a low-level
proto; Python objects/callables can't be recovered), add a *small* semantic
descriptor at the command's existing enqueue boundary, tied to the exact node and
run — or, if it also helps browser accessibility, carry it in the proto. Do not
guess a command name from a chart spec or expose Python arguments for provenance.

Consequences:

- Most built-in serializers need **no change to the command body**; JSON is built
  only for semantic consumers, on demand.
- **New** commands must ship a capability/serialization contract (this is the
  hook into "make every feature agent-discoverable"), but this does not mean every
  command eagerly emits parallel JSON on every browser run.
- Tests must assert that semantic metadata survives placeholder replacement,
  fragments, and stale cleanup. For snapshot tests, normalize volatile handles,
  timestamps, and resource URLs in the *test adapter* only; runtime snapshots keep
  real identities and observation times.

### 3. Validating inputs and preserving client behavior (client-state parity)

Validate against the action registry of `expected_revision`, **before** touching
the client mirror or calling `handle_backmsg`: identifiers, enabled state, types,
bounds, option membership, lengths, form membership, and scope. Reject unknown
fields and reject an invalid batch as a unit.

Reuse existing widget serdes *after* semantic validation — serdes are not full
validators. Example: [`SelectboxSerde`](../../lib/streamlit/elements/widgets/selectbox.py)
will happily deserialize a string the control shouldn't accept; the agent boundary
enforces that constraint explicitly. Keep the codec contract small and precise:

- Use displayed option values where the protocol supports them. For
  object-valued/index-based choices, advertise explicit references, not serialized
  Python objects; where the protocol can't distinguish duplicate labels, report
  that mode unsupported rather than pretending.
- Preserve nullable inputs, scalar-vs-range, date/time formats, integer precision,
  and widget-specific selection constraints.
- Derive schema and validator from one definition. Numeric step validation must
  respect its origin/precision (`multipleOf: step` is wrong for an offset lattice).
  Don't promise Python/JS regex equivalence.
- Exclude callback objects; treat password inputs as write-only; don't redact
  author-visible output differently from the browser.

The controller merges a valid patch into retained client state, sets **at most one**
trigger, and builds the existing `ClientState`/`BackMsg` with server-resolved page
and fragment IDs. Unmentioned values persist; removed widgets are cleaned up after
the completed run; trigger values reset (never become persistent `true`).

Batching and forms:

- Several controls in one scope share one callback/rerun transition using normal
  runtime ordering (JSON key order is not callback order). This skips intermediate
  runs, so dependent choices need separate requests. Reject cross-fragment batches
  and page/query changes combined with widget actions; never silently split or
  upgrade to a full rerun.
- Forms need a small client: the action list relates each field to its form and
  each submit to those fields (fields are not independently rerunnable). A
  submission combines supplied + retained form values, validates, and sends exactly
  one submit trigger. Implement `clear_on_submit` in the mirror (compute with
  submitted values; reset displayed/pending after). Don't leak unsubmitted form
  changes into unrelated reruns. v1 clients submit whole-form interactions.
- Fragment scope is derived from the chosen action (there is no `fragment_id`
  request field). Merge the fragment's emitted deltas; reject mixed scopes.

### 4. Session lifecycle, retries, and errors

- **Creation runs the app before accepting widget state.** It may accept an initial
  public page path and query params; dynamic page availability resolves through
  normal navigation. Never load a caller-named Python file.
- **One operation in flight per session.** Check authorization and retry identity
  *before* stale-revision validation, so a legitimate retry of an accepted
  operation can retrieve its outcome. An identical in-flight retry returns progress;
  reusing an ID with different content is an error. Scope retry records to
  principal + session (with a creation-request scope before a handle exists).
- **Bounded HTTP wait, distinct from the run budget.** Exceeding it returns
  `202 running` with the committed snapshot unchanged; `GET` reports the same
  operation and snapshot so a disconnected caller recovers without re-clicking. The
  response always contains `snapshot` (`null` before first publication, otherwise
  identifying its own run).
- **Distinct, machine-readable outcomes:** expired-session, request-conflict,
  stale-revision, busy, invalid-input, unsupported-interaction, run-error,
  resource-expired. After an execution error, only an explicit rerun/navigation or
  close recovers; do not advertise actions from an incomplete/stale view.
- **Limits:** idle TTL, absolute session/run caps, request/body caps, memory/
  resource budgets. Close/expiry shut down the `AppSession` and release leases.
  Streamlit stop is cooperative — a blocked native call can't be hard-killed by an
  HTTP handler; keep it charged against limits until it exits. Multi-worker
  deployments need session-aware routing; an opaque handle does not move Python
  session state between workers.

### 5. Data and media storage (resource access/lifetime)

Register already-emitted Arrow bytes, native chart JSON, and oversized text props
in the existing storage abstraction, returning media URLs with MIME type, size
(where known), and expiry. Keep typed, bounded previews inline; preserve logical
column types (decimals, timestamps, nulls, big integers) with explicit JSON-safe
encodings; counts may be unknown; never full-scan just to enrich a snapshot. For
lazy dataframes, expose the initial chunk + schema with `complete: false`, known
total rows, and `continuation_supported: false` in v1.

This is where [#16378](https://github.com/streamlit/streamlit/issues/16378) lands
for agents first: the shared work is storage, URLs, limits, and cleanup — browser
delivery migrates on its own schedule. Two things block naive reuse:

- `MediaFileManager.add` discovers the session from *script context*; the snapshot
  consumer runs outside it. Add an explicit internal registration/lease API that
  takes the validated owning session — don't impersonate script context.
- Existing media registration tracks session references, but the media route only
  looks up a file ID — that is **not** an authorization check. For newly exposed
  data, add either a validated session/principal resource reference or an expiring
  signed capability under the media path; unprotected alternate URLs must not
  bypass it. Remote rollout depends on verifying this.

Pin artifacts needed by the current snapshot and retained retry responses for a
bounded lease so ordinary rerun cleanup can't invalidate a response just returned.
Expired links fail explicitly. Don't retain past session expiry, copy arbitrary
remote URLs into storage, or auto-generate deferred downloads on GET. The exposure
boundary is content already emitted to the authorized client — hiding a column in
client `column_config` is display config, not server-side access control.

### 6. Descriptive metadata and adapters

- Add static `app_title`/`app_description` to the app object; expose them to the
  session descriptor (readable without running a script). Add `page_description` to
  page-config messages and the frontend's accessible metadata. New `alt`/media
  descriptions go in element protos and *real* accessible frontend rendering, so
  the serializer reads the same authored text. All are bounded backend/proto/
  frontend changes with their own accessibility tests.
- **CLI** calls the HTTP routes and prints the same JSON; it does not parse app
  source or launch a different runtime.
- **MCP** uses the same controller and serializes the same versioned result as
  structured content (plus text for text-only clients). Stable tool list
  (`interact`/`get_state`/`close_session`); dynamic schemas live in results;
  `interact` is not labeled read-only. Prefer an SDK-backed optional adapter over a
  hand-rolled protocol in core.
- Use verified request context; reuse identity handling from the existing
  WebSocket/auth integration and map it into `user_info`. The JSON body cannot
  override a principal or inject trusted headers. Apply Origin/XSRF checks to
  cookie-authenticated mutation routes. Keep content out of diagnostics/telemetry.

## Alternatives considered

| Approach | Strength | Cost / limitation | Verdict |
|---|---|---|---|
| Raw protobuf→JSON export | Smallest prototype; covers fields automatically. | Publishes internal names, binary encodings, defaults; no stable public schema. | Diagnostics only. |
| Every command emits full JSON beside its proto | Exact public names; access to author inputs. | Broad command changes, duplicate serialization, sync/cleanup hazards, over-exposure risk. | Reject; require the explicit contract instead. |
| **Explicit per-element projection + selective metadata** | Stable allowlist, public vocabulary, reuses emitted data, shared with tests. | Some metadata additions + per-element maintenance. | **Preferred.** |
| Wrap AppTest as a service | Quick demo; existing interaction helpers. | Mocked runtime + frontend-simulation gaps unfit for concurrent serving. | Reuse codecs, not the runner. |
| Full rerun for every action | Avoids fragment scheduling/ownership work. | Changes scope, cost, side effects; breaks dialogs. | Reject; mark unsupported fragment modes explicitly. |
| Per-widget MCP tools / parallel domain API | Typed domain functions can be excellent when authored. | Dynamic tool churn violates MCP caching; domain APIs need separate author work and miss existing UI flows. | Keep custom APIs complementary, not required. |
| Stateless-first one-shot call (Opus 5) | No session model; cheap reads. | Assumes widget identities exist before the app runs; breaks conditional widgets/chat. | Keep sessions from day one; `session_id` optional. |

One execution operation is sufficient; making create/poll/close/resource-read all
execute the same POST would conflate lifecycle and side effects, so a small
`GET`/`DELETE` surface is a deliberate, useful concession to reliable HTTP.

## Validation and implementation slices

1. **Reducer + codec spike.** Replay recorded frontend traces: full runs,
   placeholders, streaming output, fragment writes outside containers, forms,
   navigation, programmatic widget changes, compile/runtime errors. Verify
   structure and current state against the browser; include form reset and
   duplicate/typed-choice cases before freezing JSON examples.
2. **Real local session.** Add client + controller + one `interact` route with
   `GET`/`DELETE`. Demonstrate a filtered dashboard, a multi-submit form, a chat
   flow, and a manually rerun fragment. Add concurrency, expiry, retry, timeout,
   and stale-input integration tests.
3. **Representation + resources.** Complete declared core coverage, Arrow/chart
   references, leases, size limits, and semantic error behavior. Assert every
   element/block variant has a capability entry (including unsupported modes).
4. **Authoring + adapters.** Ship metadata/accessibility slices, CLI, the shared
   AppTest projection, then MCP. Validate equivalent results across adapters;
   update examples, skills, and templates with each shipped capability.
5. **Remote/platform gates.** Test identity mapping, cross-session denial, artifact
   access, expired links, base paths, reverse proxies, multiple workers, and
   externally hosted/embedded deployments. Enable each platform only for verified
   capabilities.

Unit-test reducer/codec boundaries; integration-test the real runtime and
lifecycle; browser parity tests compare values, callbacks, run scope, query
changes, and output — not volatile IDs. AppTest is an additional oracle where
supported, not the sole one. Benchmark the full observe/act loop *including*
resource fetches, so smaller JSON doesn't hide extra round trips or wrong answers.

The complexity budget stays in four places — merge correctness, client-state
parity, explicit element contracts, and resource access/lifetime. No new script
engine, browser renderer, general data-query service, or AppTest refactor is
required.
