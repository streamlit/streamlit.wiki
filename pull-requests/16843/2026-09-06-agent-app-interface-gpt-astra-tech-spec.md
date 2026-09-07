---
author: lukasmasuch
created: 2026-09-06
---

# Agent app interface: reuse execution, add a semantic client

## Summary

Implement the [product proposal](./product-spec.md) as a new client of the normal
Streamlit runtime, with a merged semantic tree, a validated widget-state mirror,
and one interaction operation. Use explicit serializers over existing emitted
messages, adding small amounts of semantic metadata where those messages lose
public API meaning; keep HTTP, CLI, MCP, and AppTest consumers separate from the
shared representation.

## Problem

The endpoint is straightforward. The implementation risk is reproducing enough
browser client behavior to produce correct observations and interactions without
creating a second script runner or requiring a broad frontend refactor.

### Evidence from this checkout

Validated against commit `be9f5917b5` (2026-08-28), rather than assuming every
implementation claim in the earlier proposals is current.

| Existing code | What it establishes |
|---|---|
| [`SessionClient`](../../lib/streamlit/runtime/session_manager.py) and [`Runtime.connect_session`](../../lib/streamlit/runtime/runtime.py) | The runtime can connect a client implementing `write_forward_msg` and client context. The transport need not be a WebSocket. |
| [`AppSession.request_rerun`](../../lib/streamlit/runtime/app_session.py) and [`ClientState.proto`](../../proto/streamlit/proto/ClientState.proto) | Widget state, page, query string, fragment scope, and context already enter one rerun path. |
| [`AppRoot`](../../frontend/lib/src/render-tree/AppRoot.ts) and [`App.handleScriptFinished`](../../frontend/app/src/App.tsx) | Tree merging and stale-node cleanup depend on run status and fragment ownership. Completion is more than collecting the last delta. |
| [`WidgetStateManager.submitForm`](../../frontend/lib/src/WidgetStateManager.ts) | Form buffering, submission validation, and `clear_on_submit` reset include frontend behavior. Reusing the backend alone does not implement all form semantics. |
| [`AppTest._run`](../../lib/streamlit/testing/v1/app_test.py) and [`parse_tree_from_messages`](../../lib/streamlit/testing/v1/element_tree.py) | AppTest replaces the process-wide runtime with a mock. Its parser skips non-delta messages and is not a production snapshot implementation. |
| [`ArrowData.proto`](../../proto/streamlit/proto/ArrowData.proto) and [`Dataframe.proto`](../../proto/streamlit/proto/Dataframe.proto) | Eager Arrow bytes and lazy initial chunks/schema already exist. Later lazy chunks use backend operations. |
| [`MediaFileManager`](../../lib/streamlit/runtime/media_file_manager.py) and [`create_media_routes`](../../lib/streamlit/web/server/starlette/starlette_routes.py) | Storage and media serving can be reused, but session-reference tracking is not per-request resource authorization. |
| [`st.App`](../../lib/streamlit/web/server/starlette/starlette_app.py) and [`set_page_config`](../../lib/streamlit/commands/page_config.py) | ASGI routes/middleware exist. The proposed app/page descriptions are additions to the current signatures. |

## Proposal

### Components and boundaries

```mermaid
flowchart TD
    HTTP[HTTP routes] --> Controller[Agent session controller]
    CLI[CLI client] --> HTTP
    MCP[MCP adapter] --> Controller
    Controller -->|Validated ClientState| Runtime[Runtime and AppSession]
    Runtime --> Script[Existing ScriptRunner and app]
    Script -->|Forward messages| Client[AgentSessionClient]
    Client --> Reducer[Tree and client-state reducer]
    Reducer --> Semantic[Element serializers and action definitions]
    Semantic --> Snapshot[Committed JSON snapshot]
    Snapshot --> Controller
    Semantic --> Media[Existing media storage with explicit resource ownership]
    AppTest[AppTest adapter] --> Semantic
```

Proposed code boundaries:

- `lib/streamlit/semantic/`: transport-neutral nodes, per-element serializers,
  value codecs, and capability definitions. No dependency on testing or MCP.
- `lib/streamlit/runtime/agent_session.py`: client, session records, request
  validation, lifecycle, and execution coordination.
- `lib/streamlit/web/server/starlette/starlette_agent_routes.py`: route schemas,
  authentication/context adaptation, and HTTP responses.
- An AppTest adapter consumes the shared semantic contract without replacing
  AppTest's test runner. Its existing query API need not be refactored for v1.

These are suggested locations, not implemented interfaces. Reuse the existing
session manager; an agent-session record maps an opaque public handle to its
normal `AppSession`, attached client, principal, committed snapshot, client
values, pending form/buffered values, action map, retry records, and expiry.
Keep the client connected between HTTP calls. `disconnectedSessionTTL` alone
does not expire a connected agent session.

### Receiving output and establishing completion

`AgentSessionClient.write_forward_msg` queues messages for ordered processing on
the event loop. Keep it nonblocking and bound its backlog; Arrow decoding and
large resource serialization must not block delivery to other sessions.

The current runtime calls the client's method with a `ForwardMsg` directly.
Agent sessions advertise no browser message-cache hashes, avoiding a separate
hash-cache implementation initially. Do not round-trip messages through a
WebSocket or serialize them to protobuf JSON as the public response.

The reducer maintains a working tree across runs and an immutable published
snapshot. Address nodes by delta path internally, with run ID, active script
hash, and fragment ownership. Preserve all four root containers. Apply
`new_element`, `add_block`, and `new_transient` with the frontend's replacement
and retention rules. Track non-delta page, query, navigation, configuration,
exception, and lifecycle messages as well.

| Lifecycle event | Publication behavior |
|---|---|
| Run starts | Associate incoming messages with the new run and executed fragment set. Keep the previous committed snapshot readable. |
| `FINISHED_EARLY_FOR_RERUN` | Continue the same interaction through the rerun chain. Do not publish it as completed or clean up as a successful full run. |
| `FINISHED_SUCCESSFULLY` | Apply full-run stale-node cleanup, reconcile client widget state, and publish. |
| `FINISHED_FRAGMENT_RUN_SUCCESSFULLY` | Apply cleanup for the executed fragment set and publish the complete merged tree. |
| Compile failure | Preserve the prior snapshot as stale, expose the permitted compilation error, and invalidate actions. The compile-error detail is queued after the finish message in the current `AppSession`; drain the lifecycle batch before responding. |
| Runtime exception | Respect the app's error-display policy and mark the resulting output incomplete. An exception delta can accompany a successful finish marker; that marker alone does not prove app success. |

Fragment output is not always a self-contained subtree: fragments may write to
containers outside their body, and those deltas must update their actual paths.
Copy the frontend's ownership and cleanup behavior, with parity fixtures for
these cases. Preserve unaffected content and do not assume an incremental
snapshot can be rebuilt solely from messages in the last request.

Track request completion using the run lifecycle and outstanding immediate rerun
work. A quiet queue is not sufficient. Handle page redirects as continuation of
the accepted operation. A small lifecycle hook is preferable if message ordering
alone cannot prove completion; avoiding every runtime change is not a design goal.
Browser-scheduled `auto_rerun` messages are recorded as an unsupported background
capability in v1, not scheduled and not used to hold the initial request open.
`st.stop()` is ordinary early completion with the content emitted so far; it
must not be reported as an execution failure.

### Explicit semantic serializers, with selective metadata

Each element/block capability entry owns:

1. Its public type and allowlisted property projection.
2. Its resource extraction and bounded preview behavior.
3. Its inspectable/interactive/browser-required modes.
4. Its input description, validation, and wire encoding when interactive.

Serializers operate on the merged messages plus a small semantic context. They
do not copy arbitrary `__dict__`, constructor arguments, or protobuf fields.
Current values come from reconciled client state; protobuf defaults alone do
not describe a widget after interaction or programmatic updates.

Prefer public vocabulary where it remains accurate. For example, expose
`column_config` rather than the dataframe proto's JSON-encoded `columns`
implementation field. Internal wrapper types must not replace known public
types such as `toggle` or `caption`.

Some high-level information is lost during marshalling: convenience charts
share a lower-level representation, and original Python objects or callables
cannot be recovered. Where the distinction helps interpretation, add a small
semantic descriptor at the command's existing enqueue/marshalling boundary,
tied to the exact node and run. If useful to browser accessibility too, carry
it in the appropriate proto instead. Do not guess a command name from a chart
specification or expose Python arguments to recover provenance.

Generate JSON only for semantic consumers. Most built-in serializers should
need no change to the command body. New commands must provide an explicit
capability/serialization contract; this does not mean every command eagerly
builds and emits a parallel JSON payload on every browser run. Test that
semantic metadata follows placeholder replacement, fragments, and stale cleanup.

For snapshots used in tests, normalize volatile handles, timestamps, and resource
URLs without discarding meaningful content. Keep this normalization in the test
adapter. Runtime snapshots need real identities and observation times.

### Validating inputs and preserving client behavior

Validation happens against the action registry of `expected_revision`, before
changing the client mirror or calling `handle_backmsg`. Validate identifiers,
enabled state, types, bounds, option membership, lengths, form membership, and
scope. Reject unknown fields and all invalid batches as a unit.

Reuse existing widget serdes after semantic validation; serdes are not a
complete validator. For example, the current
[`SelectboxSerde`](../../lib/streamlit/elements/widgets/selectbox.py) can
deserialize an unknown string even though the control may disallow new options.
The agent boundary must enforce that constraint explicitly.

Keep the codec contract small and precise:

- Use displayed option values where the current widget protocol supports them.
  For object-valued/index-based choices, advertise explicit references rather
  than serializing arbitrary Python objects. Where the existing protocol cannot
  distinguish duplicate labels, references cannot magically restore that ability;
  report the affected mode as unsupported until a shared fix is available.
- Preserve nullable inputs, scalar versus range inputs, date/time formats,
  integer precision limits, and widget-specific selection constraints.
- Derive schemas and validators from one definition. Numeric step validation
  must respect its origin and precision; `multipleOf: step` alone is wrong for
  an offset lattice. Do not promise Python/JavaScript regex equivalence.
- Exclude callback function objects and treat password inputs as write-only.
  Do not redact user-authored visible output differently from the browser.

The controller merges a valid patch into retained client widget state, sets at
most one trigger, and constructs the existing `ClientState`/`BackMsg` with
server-resolved page and fragment identifiers. Unmentioned values persist;
removed widgets are cleaned up after the appropriate completed run. Trigger
values reset and never become persistent `true` assignments.

Several ordinary controls may be set in one scope. Their callbacks observe
the batched values and use normal runtime ordering; JSON property order does
not define callback order. This skips intermediate runs, so dependent choices
require separate requests. Reject cross-fragment batches and page/query changes
combined with widget actions. Do not silently split a request or upgrade it to
a full rerun.

Forms need a deliberately small client implementation:

- The action list relates each field to its form and each submit action to those
  fields. Fields are not independently rerunnable actions.
- A submission combines supplied and retained form values, validates the form,
  and sends exactly one submit trigger. Multiple submit buttons remain distinct.
- Implement `clear_on_submit` in the mirror: the computation uses submitted
  values, while displayed/pending controls reset as the browser does. Reconcile
  any explicit server-issued widget updates using the same precedence.
- Do not leak unsubmitted form changes into unrelated reruns. Initial v1 clients
  submit whole form interactions; they need not expose separate “fill field” calls.
- Widgets with non-rerunning modes outside forms can update their buffered
  mirror and revision without running code. Unsupported client validators or
  modes must be declared explicitly instead of silently bypassed.

### Session lifecycle, retries, and errors

Creation runs the app before accepting widget state. It can accept a public
page path and query parameters as initial navigation context; dynamic page
availability is resolved by the app's normal navigation. Do not load a Python
file named by the caller. In existing sessions, resolve navigation through the
current available-page map and honor ordinary query clearing/binding behavior.

Maintain one operation in flight per session. Check authorization and retry
identity before stale-revision validation so a legitimate retry of an already
accepted operation can retrieve its outcome. An identical in-flight retry
returns its progress; reuse of the identifier with different content is an error.
Scope retry records to the principal and session, with a creation-request scope
for calls that do not yet have a session handle.

Use a bounded HTTP wait distinct from the run budget. Exceeding the wait returns
`202 running`; the committed snapshot is unchanged until the operation finishes.
`GET` reports that same operation and snapshot, so a disconnected requester can
recover without clicking again. The response schema always contains `snapshot`,
which is `null` before first publication and otherwise identifies its own run.

Request deduplication is bounded by session/retry retention and process lifetime.
It does not promise exactly-once external effects across a crash. Clients must
not automatically repeat an uncertain operation with a new ID or new session.
Expose expired-session, request-conflict, stale-revision, busy, invalid-input,
unsupported-interaction, run-error, and resource-expired outcomes distinctly.
After an execution error, only an explicit rerun/navigation or close can recover;
do not advertise actions from an incomplete or stale view.

Apply idle TTL, absolute session/run limits, request/body limits, and memory/
resource budgets. Explicit close and expiry shut down the normal session and
release its resource leases. Streamlit stopping is cooperative; a blocked
arbitrary Python/native call cannot be safely hard-killed by an HTTP handler.
Keep still-running work charged against limits until it actually exits.
Multi-worker deployments require session-aware routing and compatible artifact
access. An opaque handle does not transfer Python session state between workers.

### Data and media storage

Register already-emitted Arrow bytes, native chart JSON, and oversized textual
properties in the existing storage abstraction, returning media URLs with MIME
type, size where known, and expiry metadata. Keep typed bounded previews inline.
Preserve logical column types, including decimals, timestamps, nulls, and large
integers; use explicit JSON-safe encodings when needed. Counts may be unknown.
Do not compute full scans merely to enrich a snapshot.

For lazy dataframes, expose the initial chunk and schema with
`complete: false`, known total rows, and `continuation_supported: false` in v1.
Later range reads must reuse the session's existing lazy backend operations,
honor their limits, and register returned chunks as media. Avoid a new query
engine, implicit sort/filter API, or access to undisplayed source objects.

Arrow HTTP storage can land for agent sessions before any browser changes in
[#16378](https://github.com/streamlit/streamlit/issues/16378). The shared useful
work is storage, URLs, limits, and cleanup; migrating browser delivery has its
own platform/performance validation.

Two details prevent naive reuse:

- `MediaFileManager.add` currently discovers the session from script context.
  The snapshot consumer runs outside that context. Add an explicit internal
  registration/lease API that receives the validated owning session; do not
  impersonate script context or register files against a dummy session.
- Existing media registration tracks session references, while the media route
  looks up a file ID. That is not a session authorization check. Reuse storage
  while adding an access mechanism for newly exposed data: either a validated
  session/principal resource reference or an expiring signed capability under
  the existing media path, selected for the deployment. Unprotected alternate
  URLs must not bypass it. Remote rollout depends on verifying this property.

Pin artifacts needed by the current published snapshot and retained retry
responses for a bounded lease. A rerun's ordinary media cleanup must not
immediately invalidate the response just returned to the agent. Expired links
fail explicitly. Do not promise retention after session expiry, copy arbitrary
remote URLs into server storage, or auto-generate deferred downloads on GET.

For email reports and standalone HTML, an external agent/exporter consumes the
same snapshot, fetches the artifacts it needs during that lease, and packages
them into its output. No email-specific endpoint, scheduler, or HTML serializer
is needed in Streamlit. Exporters record the app/page, filters, and observation
time and must not embed expiring session URLs as permanent report assets.
Distribution and recipient authorization belong to that external workflow.

The exposure boundary is content/data already emitted or explicitly available
to the authorized app client, not everything accessible to Python. Table
previews follow display configuration; hiding a column in client configuration
is not server-side access control for data already transmitted to that client.

### Descriptive metadata and transport adapters

Add static `app_title`/`app_description` to the app object and make them available
to the session descriptor. Add `page_description` to page-config messages and
the frontend's corresponding accessible metadata. New `alt`/media descriptions
belong in element protos and actual accessible frontend rendering, allowing the
semantic serializer to read the same authored text. These are bounded
backend/proto/frontend changes with their own accessibility tests.

Initially, snapshots provide discovery after opening. A later descriptor route
may return static identity and protocol/capability versions before execution.
Never run a script to answer an allegedly read-only descriptor request or cache
principal-dependent pages/actions in a shared static manifest.

Mount JSON routes through the common route factory so script apps and `st.App`
share behavior and base-path support. CLI calls those routes. MCP uses the same
controller and serializes the same versioned result as structured content, with
serialized JSON text for clients that require text. It needs no Markdown
projection and no session-dependent tool list. Prefer an SDK-backed optional
adapter over maintaining a new protocol implementation in the core runtime.

Use verified request context and extract/reuse identity handling from the
existing WebSocket/auth integration. `st.App` middleware runs before internal
middleware, but identity still needs explicit mapping into `user_info`.
The JSON body cannot override a principal or inject trusted context headers.
Document deterministic timezone/locale defaults and unknown browser-only
context. An agent requiring interactive login receives an authentication
requirement; the API does not invent a browser login flow.

Every session/artifact request must satisfy the deployment's access policy;
authentication is not supplied by CORS. Apply appropriate Origin and XSRF
checks to cookie-authenticated mutation routes. Keep content out of diagnostics
and telemetry, honor existing error-display policy, and document app text as
untrusted content for consuming agents. Opening and interacting can execute
arbitrary app code, so MCP must not label them read-only or harmless.

## Alternatives Considered

| Approach | Strength | Cost or limitation | Recommendation |
|---|---|---|---|
| Raw protobuf-to-JSON export | Smallest prototype, covers message fields automatically. | Publishes internal names, binary encodings, and defaults; cannot promise a useful stable public schema. | Useful for diagnostics only. |
| Every command emits full JSON beside its proto | Exact public names and access to author inputs. | Broad command changes, duplicate serialization, synchronization/cleanup hazards, and risk of exposing unnecessary Python data. | Require the explicit contract, not two eagerly maintained output streams. |
| Explicit per-element projection plus selective metadata | Stable allowlist and public vocabulary, mostly reusing emitted data; shared with tests. | Some metadata additions and per-element maintenance remain necessary. | **Preferred.** Smallest path that preserves semantic quality. |
| Wrap AppTest as a service | Quick local demonstration and existing interaction helpers. | Test runtime mocking and frontend-simulation gaps are inappropriate for concurrent serving. | Use fixtures/codecs and a semantic adapter, not its runner. |
| A full rerun for every action | Avoids fragment scheduling and ownership work. | Changes execution scope, cost, and side effects; can break dialogs. | Reject; mark unsupported fragment modes explicitly. |
| Per-widget tools or a parallel domain API | Typed domain functions can be excellent when explicitly authored. | Dynamic widget tools complicate clients; domain APIs require separate author work and do not expose existing UI flows automatically. | Keep explicit custom APIs complementary, not required. |

One execution operation is sufficient; making creation, polling, closing, and
resource reads all execute the same POST would conflate lifecycle and side
effects. A small GET/DELETE surface is a useful concession to reliable HTTP
behavior. Likewise, a two-call discover-then-act sequence is preferable to a
“one-shot” request that secretly executes a warm-up run before applying inputs.

## Validation and implementation slices

1. **Reducer and codec spike.** Replay recorded frontend traces for full runs,
   placeholders, streaming output, fragment writes outside containers, forms,
   navigation, programmatic widget changes, and compile/runtime errors. Verify
   structure and current state against the browser. Include form reset and
   duplicate/typed choice cases before freezing JSON examples.
2. **Real local session.** Add the client/controller and one HTTP interaction
   route with read/close. Demonstrate a filtered dashboard, a form with several
   submit buttons, a chat flow, and a manually rerun fragment. Add concurrency,
   expiry, retry, timeout, and stale-input integration tests.
3. **Representation and resources.** Complete declared core coverage, Arrow/chart
   references, leases, size limits, and semantic error behavior. Test all
   element/block variants have a capability entry, including unsupported modes.
4. **Authoring and adapters.** Add metadata/accessibility slices, CLI, shared
   AppTest projection, then MCP. Validate equivalent results across adapters;
   update examples, skills, and templates with each shipped capability.
5. **Remote/platform gates.** Test identity mapping, cross-session denial,
   artifact access, expired links, base paths, reverse proxies, multiple workers,
   and applicable externally hosted/embedded deployments. Enable each platform
   only for its verified capabilities.

Use unit tests for reducer/codec boundaries and integration tests for the real
runtime and lifecycle. Browser parity tests compare values, callbacks, run
scope, query changes, and output rather than arbitrary volatile IDs. AppTest
serves as an additional comparison where supported, not the sole oracle.
Accessibility tests must exercise the actual frontend descriptions and keyboard
behavior. Benchmark the complete observe/act loop, including resource fetches,
so smaller JSON does not conceal additional round trips or wrong answers.

The complexity budget is concentrated in four places: merge correctness,
client-state parity, explicit element contracts, and resource access/lifetime.
No new script execution engine, browser rendering system, general data-query
service, or wholesale AppTest refactor is required.
