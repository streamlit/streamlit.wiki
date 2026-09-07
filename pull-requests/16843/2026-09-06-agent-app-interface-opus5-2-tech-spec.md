---
author: lukasmasuch
created: 2026-09-06
---

# Agent app interface: a second client for the existing runtime

## Summary

Implement the [product proposal](./product-spec.md) as a new `SessionClient` on the
normal Streamlit runtime: a server-side tree reducer that reproduces the browser's merge
and cleanup rules, a validated widget-state mirror, and a registry of per-element
serializers that project already-emitted messages into public-API-shaped JSON.

The endpoint is easy. The risk is reproducing enough browser client behavior to produce
correct observations without building a second script runner or refactoring the
frontend. This spec locates that risk in three places — merge correctness, client-state
parity, and per-element contracts — and keeps everything else out of v1.

## Problem

### What the runtime already provides

Verified against the current working tree.

| Existing code | What it establishes |
|---|---|
| `SessionClient` Protocol, `lib/streamlit/runtime/session_manager.py:63-81` | A client must implement exactly one method, `write_forward_msg(msg: ForwardMsg)`. `client_context` defaults to `None`. Nothing is WebSocket-specific. |
| `Runtime.connect_session(client, user_info, existing_session_id=None, session_id_override=None)`, `runtime.py:382-388` | Any object satisfying the protocol can own a real `AppSession`. Must be called on the event loop thread (`:420-422`). |
| `Runtime.handle_backmsg(session_id, msg, *, client=None)`, `runtime.py:519-554` | Routing is `session_id` → `SessionManager.get_active_session_info` → `AppSession.handle_backmsg`. The `client=` guard already discards stale-client messages. |
| `WebsocketSessionManager`, `websocket_session_manager.py:129-236` | Despite the name it has no WebSocket dependency — "active" just means "has a client". It also enforces `AppSession.matches_user_info` on reconnect (`:149`, `:186-188`). |
| `ClientState.proto:21-42` | `query_string`, `widget_states`, `page_script_hash`, `page_name`, `fragment_id`, `is_auto_rerun`, `cached_message_hashes`, `context_info`. Everything an interaction needs already enters one rerun path. |
| `create_streamlit_routes(runtime)`, `starlette_app.py:131-191` | A single shared route factory used by both `create_starlette_app` (`:275`, the `streamlit run` path) and `App._build_starlette_app` (`:799`). A new route lands in both for free, with `server.baseUrlPath` handling included. |
| `_RESERVED_ROUTE_PREFIXES`, `starlette_app.py:86-91`; `_validate_routes`, `:494-504` | `/_stcore/` is already reserved, so an agent route cannot be shadowed by `st.App(routes=...)`. |
| `_create_option`, `config.py:262-332`; `server.enableStaticServing`, `:1230-1238`; route gating at `starlette_app.py:176-185` | The "boolean server option gates a route group" pattern exists verbatim. |
| `connection_locality(session_id)`, `backend_operation_handler.py:123-141` | A tested, deliberately conservative loopback classifier already gating a filesystem-writing backend operation (`:318`, `:405`; `app_session.py:946`, `:956`). Reuse it for the v1 access gate. |
| `Dataframe.proto:85-118`, `ArrowData.proto:21-43` | Eager Arrow bytes and a lazy `initial_chunk` with schema and `row_count` already exist on the wire, so v1 previews need no new data path. |

### What the browser client does that a new client must reproduce

This is where the work actually is. Four behaviors live partly or wholly in the frontend.

**Run-chain completion is not one message.** `ScriptFinishedStatus`
(`ForwardMsg.proto:46-58`) has four values, and `FINISHED_EARLY_FOR_RERUN` explicitly
means *another run is coming* — `App.tsx:1989-2008` documents why it skips stale-node
cleanup in that case. The frontend's "settled" predicate composes `script_finished`,
`SessionStatus.script_is_running`, and `NewSession.fragment_ids_this_run`
(`isAppInReadyState`, `App.tsx:2296-2303`).

**Tree merging has non-obvious retention rules.** `AppRoot` (`AppRoot.ts:185-225`) has
exactly four root children — `main`, `sidebar`, `event`, `bottom` — and its constructor
throws otherwise. `applyDelta` (`:238-301`) branches on `newElement` / `addBlock` /
`newTransient`, where `addBlock` **inherits the existing block's children** when the type
matches (`:462-483`) — that is what preserves widget state across reruns.
`SetNodeByDeltaPathVisitor` stamps the current `scriptRunId` on every block along the
rebuilt spine (`:160-167`), which is the entire basis of staleness. `TransientNode` does
not consume a delta-path index (`:61-83`). `ClearStaleNodeVisitor` (`:40-195`) threads a
`fragmentIdOfBlock` parameter down the recursion so a fragment run only sweeps nodes it
owns, and `toast` elements are never stale (`:127-139`).

**Forms are a frontend feature.** Buffering, submission validation, and `clear_on_submit`
reset live in `WidgetStateManager`. Reusing the backend alone does not implement them.

**Fragment output is not a self-contained subtree.** A fragment may write into containers
outside its own body, and those deltas must land at their real paths while cleanup still
respects fragment ownership. This is the main reason fragment-*scoped reruns* are a
follow-up rather than part of v1 — but the reducer must still merge fragment deltas
correctly, because an app can run a fragment for reasons unrelated to agent input.

Two more constraints worth stating up front:

- `RerunData` (`script_requests.py:45-66`) has `fragment_id_queue` and
  `is_fragment_scoped_rerun` with **no `ClientState` counterpart** — they are set
  internally. An external client can only supply a single `fragment_id`, and
  `AppSession.request_rerun` **silently returns** if that fragment is unknown
  (`app_session.py:469-475`). Scope must be resolved and verified server-side. The
  identity is free when the follow-up needs it: `Delta.fragment_id`
  (`Delta.proto:36`) tags every emitted delta with its owning fragment, so the reducer
  knows a widget's fragment without inspecting enclosing blocks.
- `AppTest` is not a serving foundation, though the
  [app testing toolkit proposal](https://github.com/streamlit/streamlit/pull/16041) would
  give it a semantic snapshot and capability registry that should share this registry:
  it assigns
  `Runtime._instance = MagicMock(spec=Runtime)` with four real attributes wired up
  (`app_test.py:366-380`) and clears it afterwards (`:419-421`). Its parser seeds only
  three of the four roots (`element_tree.py:2545-2550`), skips every non-delta message
  (`:2552-2554`), sends 24 of 55 element types to `UnknownElement` (`:2662-2663`), and
  raises `ValueError` on an unrecognized heading tag (`:2614-2615`) or Markdown type
  (`:2629-2632`). Reuse its fixtures and value codecs; do not reuse its runner.

## Proposal

### Components

```mermaid
flowchart TD
    HTTP[POST /_stcore/agent/v1/interact] --> Controller[Agent session controller]
    Controller -->|validated ClientState| Runtime[Runtime / AppSession]
    Runtime --> Script[existing ScriptRunner and app script]
    Script -->|ForwardMsg| Client[AgentSessionClient]
    Client --> Reducer[tree + client-state reducer]
    Reducer --> Registry[element serializer registry]
    Registry --> Snapshot[committed JSON snapshot]
    Snapshot --> Controller
    AppTest[AppTest.snapshot, later] --> Registry
```

Suggested boundaries:

- `lib/streamlit/semantic/` — transport-neutral node types, the per-element serializer
  registry, value codecs, and capability declarations. No dependency on `testing`, HTTP,
  or MCP.
- `lib/streamlit/runtime/agent_session.py` — the client, session records, request
  validation, lifecycle, and execution coordination.
- `lib/streamlit/web/server/starlette/starlette_agent_routes.py` — request and response
  schemas, the access gate, and HTTP status mapping. Mounted through
  `create_streamlit_routes`.

The controller is transport-neutral so the follow-up CLI and MCP adapters cannot develop
different app semantics.

A session record maps an opaque public handle to its `AppSession`, the attached client,
the reducer state, retained widget values, pending form values, the live element index,
and an idle deadline. **The client stays connected between HTTP calls**, so
`disconnectedSessionTTL` does not apply and the record needs its own idle TTL.

### Receiving output and establishing completion

`AgentSessionClient.write_forward_msg` is called from the runtime's flush loop
(`runtime.py:711-734`, `:779-805`). Keep it non-blocking with a bounded backlog: Arrow
decoding and serialization must never delay delivery to other sessions. Queue messages and
process them in order on the event loop.

Agent sessions advertise no `cached_message_hashes`, so no message-hash cache is needed.
Do not round-trip messages through a WebSocket or expose protobuf JSON as the public
response.

The reducer keeps a mutable working tree plus an immutable published snapshot, addresses
nodes by `ForwardMsgMetadata.delta_path` (field 2) with `active_script_hash` (field 4)
(`ForwardMsg.proto:191-205`), and applies the frontend rules above. It also tracks the
non-delta messages the `AppTest` parser drops: `new_session`, `page_config_changed`,
`page_info_changed`, `pages_changed`, `session_status_changed`, and `script_finished`.

| Lifecycle event | Behavior |
|---|---|
| `NewSession` | Associate subsequent messages with the new `scriptRunId` and `fragment_ids_this_run`. |
| `FINISHED_EARLY_FOR_RERUN` | The interaction continues through the chain. Do not sweep, do not respond. |
| `FINISHED_SUCCESSFULLY` | Full-run stale sweep, reconcile widget state, publish, respond. |
| `FINISHED_FRAGMENT_RUN_SUCCESSFULLY` | Sweep only the executed fragment set, publish the complete merged tree. |
| `FINISHED_WITH_COMPILE_ERROR` | Terminal but failed. No sweep. Surface the permitted error and invalidate the element index. The error detail is queued *after* the finish marker, so drain the lifecycle batch before responding. |
| Uncaught app exception | Reported as `FINISHED_SUCCESSFULLY`, so the finish marker does **not** prove the app succeeded. Publish the truncated tree and set the error status from the run-success flag, not from the deltas. |
| `st.stop()` | Ordinary early completion with whatever was emitted. Not a failure. |

Track completion from the run lifecycle plus outstanding immediate-rerun work — a quiet
queue is not sufficient, and page redirects continue the accepted interaction. If message
ordering cannot prove completion, add a small lifecycle hook on `AppSession`; avoiding all
runtime changes is not a design goal. Browser-scheduled `auto_rerun` messages are recorded
as an unsupported background capability: not scheduled, and never used to hold the request
open.

Under `runner.fastReruns` a non-fragment rerun **stops the current ScriptRunner and starts
a new one** (`app_session.py:494-516`). With one interaction in flight per session this
should not be reachable from the agent path, but the reducer must handle the resulting
`FINISHED_EARLY_FOR_RERUN` regardless.

### Detecting an uncaught app exception

This deserves its own note because the obvious signals are both wrong.
`ScriptRunner` selects its finish event without consulting the exception:
`SCRIPT_STOPPED_FOR_RERUN` if a rerun was requested, `FRAGMENT_STOPPED_WITH_SUCCESS` for a
fragment run, and otherwise `SCRIPT_STOPPED_WITH_SUCCESS`
(`scriptrunner/script_runner.py:853-860`). An app that raised therefore emits
`FINISHED_SUCCESSFULLY` like any other completed run. Inferring failure from the presence
of an exception delta is also unreliable, because `invoke_script_error_handler`
(`error_util.py:130-146`) lets an `st.App(on_script_error=...)` handler suppress the
default display.

The primary signal is the flag the runner already maintains:
`exec_func_with_error_handling` returns `run_without_errors`, which is written to session
state under `SCRIPT_RUN_WITHOUT_ERRORS_KEY` (`script_runner.py:851`, and `:656` for the
compile-error path). There is precedent for a non-browser consumer reading it — the
script health check does exactly that at `runtime.py:647-655`. Widget callbacks are
covered: `on_script_will_rerun` runs inside `code_to_exec` (`script_runner.py:699-703`),
so a raising callback also clears the flag.

The flag is necessary but not sufficient. During a fragment-scoped run, `ScriptRunner`
**swallows** a fragment's exception so sibling fragments still execute, on the grounds
that "the error itself is already rendered within the wrapped fragment"
(`script_runner.py:766-775`) — leaving `run_without_errors` true with an error element in
the tree. v1 never requests a fragment-scoped rerun, but an app can still cause one via
`st.rerun(scope="fragment")` or `run_every`, so the controller must report failure when
**either** the flag is false or an exception element was emitted during the run.

Two placement details for the serializer: `show_uncaught_app_exception`
(`error_util.py:82-85`) writes through `get_dg_singleton_instance().main_dg`, so the
exception element lands in the **main** container rather than the block that was
executing; and `apply_show_error_details=True` means the body already honors
`client.showErrorDetails`, so the serializer must pass it through unchanged rather than
applying its own redaction. `SCRIPT_RUN_WITHOUT_ERRORS_KEY` is an internal session-state
key and must stay out of the snapshot, like every other internal key.

### Element serialization: a registry, not a second emit path

Each of the 55 `Element.proto` and 12 `Block.proto` variants gets one capability entry
owning four things:

1. Its public type name and an **allowlisted** property projection.
2. Its bounded preview behavior.
3. Its coverage tier: inspectable, interactive, or browser-required.
4. Its value codec and validation when interactive.

Naming is a contract, not a preference: the projected `type` must be the public command
name and every `props` key must be the public parameter name, because the whole reason
this representation needs no schema documentation is that models already know that
namespace. Enforce it in CI against the public API rather than by review. Derived
additions with no public counterpart (Arrow column schema, row counts, truncation flags)
live on a documented allowlist so they cannot be mistaken for real parameters.

Serializers read the merged messages plus a small semantic context. They never copy
`__dict__`, constructor arguments, or protobuf fields wholesale. Current widget values
come from reconciled client state — proto defaults stop being accurate after the first
interaction or programmatic update. A CI test asserts every variant has an entry,
including explicitly-unsupported ones, so no element can silently degrade to a
placeholder. `st.container` needs special handling: it is an `add_block` delta with the
`oneof` **unset** (the case `element_tree.py:2012-2020` already handles).

Projections carry *effective* values, not just authored ones: resolve backend-known
defaults so `disabled`, `required`, `expanded`, button `type`, `label_visibility`, and
selection mode are present rather than implied, and leave genuinely absent optional content (`help`,
`icon`, `caption` unset) out instead of emitting nulls. A consumer should never need a
per-command, per-version defaults table to read a snapshot.

The allowlist filters implementation detail, **not** anything that looks visual.
`format` in particular is semantic: `st.column_config.NumberColumn(format="$%.2f")`
states a currency, `st.number_input(format="%.2f")` states a precision, and
`st.date_input(format=...)` states how to read a date. Dropping those as "presentation"
would silently discard the units the motivating use case depends on. Sizing and layout
properties are the ones to omit.

Most projections are mechanical because the proto already discriminates:
`Checkbox.StyleType` separates `st.toggle` from `st.checkbox`; `Heading.tag` carries
`h1`/`h2`/`h3`; `Markdown.Type` separates `CAPTION`, `LATEX`, and `DIVIDER`;
`ButtonGroup.Style` separates pills from segmented control; `Dataframe.editing_mode`
separates `st.data_editor` from `st.dataframe`.

Six places genuinely lost public meaning, and they are the argument for *selective* proto
additions rather than a parallel payload:

| Loss | Current state | Fix |
|---|---|---|
| All six Vega chart commands collapse into `VegaLiteChart` with no command field | `built_in_chart_utils.py:55-68` defines `ChartType` with a `"command"` key, but only `["mark_type"]` is ever read (`:206`) — the command name is **dead metadata** | Add one optional field to `VegaLiteChart.proto`, populated from the value that already exists. Effectively free. |
| `st.badge` is indistinguishable from `st.markdown` | Both set `element_type = NATIVE` (`markdown.py:55`, `:575`) | Add a `BADGE` value to `Markdown.Type`. |
| `column_config` is an opaque JSON string | `Dataframe.proto:28-29`, marshalled at `column_config_utils.py:698-712` | Re-parse in the serializer. No proto change; just do not leak the raw string. |
| `Checkbox.StyleType.DEFAULT = 0` and `ButtonGroup.Style.SEGMENTED_CONTROL = 0` | The proto3 default is indistinguishable from an explicit value | Harmless today because both defaults are the correct command; document the assumption so a third style does not break it. |
| `st.table` has no `id` | `Table.proto:22` | No stable node identity. Use path-derived identity and declare it non-addressable. |
| `Markdown.Type.CODE` is never assigned | `st.code` uses `Code.proto`; the `AppTest` parser raises `ValueError` on it (`element_tree.py:2629-2632`) | Do not raise. Unknown enum values degrade to an unsupported node. |

The registry earns its place beyond renaming: it is where `st.dataframe` gains an
Arrow-derived `data` object — column schema with logical types plus row and column
counts — and where a
chart gains extractable encoding metadata. Existing descriptive fields to surface rather
than reinvent: `Metric.delta_description` (`Metric.proto:57`) and
`ArrowData.PandasStyler.caption` (`ArrowData.proto:34-35`, from `Styler.set_caption`).

Serialization runs **only for semantic consumers**. Most built-in commands need no change
to their body. New commands must supply a capability entry — that is the enforceable
contract — but that is not the same as eagerly emitting a second payload on every browser
rerun. Test that serialization survives placeholder replacement, fragment writes, and
stale cleanup.

### Resolving identity and validating input

The public addressing field is `key`: the author's `key` when set, else the raw element ID
(`$$ID-<hash>-None`). It is named `key` rather than `id` on purpose — it is keyed the way
`st.session_state` is keyed, and Streamlit's vocabulary reserves `key` for exactly this
role. This is the rule `SessionState.filtered_state` already applies
(`session_state.py:710-729`), and it needs no new machinery: the element ID is already
unique, already registered by `_register_element_id`
(`elements/lib/utils.py:113-146`), and already the identity carried on `WidgetState.id`.

The union is unambiguous by construction: `require_valid_user_key`
(`state/common.py:289-298`) rejects any key beginning with `$$ID`, so a supplied ID is a
user key exactly when `is_element_id` is false. Resolution therefore needs two existing
helpers — `KeyIdMapper.get_id_from_key` (`session_state.py:394-395`) for the key form,
and a direct lookup for the raw form — plus `is_keyed_element_id` /
`user_key_from_element_id` (`state/common.py:265-286`) for the reverse direction. The key
mapping is populated as widgets register during a run, which is why `widget_state` is not
accepted on a creating call.

Callers must treat IDs as opaque. A raw element ID changes whenever its hash inputs
change — the element type, the key, and the active script hash, plus other construction
arguments for widgets whose `key_as_main_identity` is `False` or a restricted set
(`elements/lib/utils.py:230-262`). That is acceptable because every response is a fresh
snapshot, so a client acts on IDs it just read; but it means an ID must never be parsed,
persisted across releases, or treated as a stable name. Document `key=` as the way to get
a stable, readable one.

Pages use `AppPage.url_pathname` (`AppPage.proto:26`), surfaced as `url_path` to match
`st.Page(url_path=...)` (`navigation/page.py:405`). `page_script_hash` stays internal and
is resolved server-side from the supplied path via the session's current page map.

Validation runs against the session's live element index **before** touching the widget
mirror or calling `handle_backmsg`. Validate identifiers, coverage tier, enabled state,
types, bounds, option membership, lengths, and form membership. Reject unknown fields, and
reject an invalid batch as a unit before any callback runs.

Reuse the existing widget serdes *after* semantic validation. Serdes are not validators:
`SelectboxSerde` will happily deserialize an arbitrary string even when the widget
disallows new options. The agent boundary must enforce that explicitly.
[#16203](https://github.com/streamlit/streamlit/issues/16203) (general server-side
validation of client-enforced constraints) should land with or before this.

Codec rules for v1, kept small:

- Use displayed option values where the widget protocol supports them. For index-based or
  object-valued choices, advertise explicit references rather than serializing Python
  objects. Where the protocol cannot distinguish duplicate labels, declare that mode
  unsupported rather than pretending.
- Preserve nullability, scalar versus range inputs, date and time formats, and integer
  precision limits.
- Derive the validator from the same definition the serializer uses. Numeric step
  validation must respect its origin and precision.
- Exclude callables. Password inputs are write-only.

The controller then merges the validated patch into retained widget state, sets at most
one trigger, and constructs `ClientState` with a server-resolved `page_script_hash` and no
`fragment_id`. Unmentioned values persist; removed widgets are cleaned up after the
completed run; trigger values reset and never become persistent `true`. Note that
`request_rerun(None)` reuses the previous client state (`app_session.py:441-444`) —
convenient for an explicit full rerun, wrong as a default.

Several controls may be set in one request; their callbacks observe the batched values in
the runtime's normal ordering, and JSON property order does not define callback order.

The rule that keeps this honest: **the controller must not build a second callback or
state-reconciliation system.** Its whole job is to validate the patch atomically, merge
it into the session's widget state, and hand the result to the same `ClientState` path
the browser uses. Deciding which values changed, which callbacks fire, and in what order
stays with the runtime. Anything that starts to look like reimplementing that logic is a
sign the patch should have been rejected instead.

Forms need a small deliberate client implementation:

- The element index relates each field to its form and each submit trigger to those
  fields. Fields are not independently settable.
- A submission combines supplied and retained form values, validates the form, and sends
  exactly one submit trigger. Multiple submit buttons stay distinct.
- `clear_on_submit` discards the form's mirrored values after submission, so the next
  snapshot falls back to declared defaults. Exhaustive parity with the frontend's
  precedence rules against programmatic value updates is follow-up work.

v1 constructs `ClientState` with `fragment_id` unset, so every interaction is a full
rerun — including a widget inside a fragment, which stays interactive. Report the widened
scope in the response. Two consequences to declare rather than paper over: work the
author scoped into a fragment re-executes, and content emitted only because a trigger
fired during the previous run is not re-emitted.

The second consequence is why **`st.dialog` contents are non-interactive in v1**. The
dialog block is emitted with `is_open` set at emit time (`elements/lib/dialog.py:184-197`)
only when the code path calls the decorated function, which the canonical pattern gates
on a button. With the trigger reset, a full rerun does not re-emit the block, stale
cleanup removes it, and the dialog closes.

`on_change="ignore"` needs **no** special handling, so those widgets stay interactive.
The mode is expressed as `ignore_rerun` on the widget proto (for example
`TextInput.proto:66`, `Slider.proto:68`) and is set but never read by the backend — the
buffering is entirely a frontend behavior, and nothing in the runtime branches on it. A
value arriving in `WidgetStates` is indistinguishable from any other, so the controller
applies it and reruns. No buffered mirror is required, and an agent that wants the
browser's deferral simply batches the value with the trigger that should cause the rerun.

### Session lifecycle

Creating a session runs the app before accepting widget state, and may accept a public
page `url_path` and `query_params` as initial navigation context. Never load a Python file
named by the caller. In an existing session, resolve navigation through the current
available-page map and honor normal query clearing and `bind="query-params"` behavior
(`runtime/state/widgets.py:61`, `:113`).

One interaction in flight per session; a concurrent request is rejected rather than
queued behind state it has not observed. The request blocks until the run chain settles or
`server.agentRunTimeout` expires, in which case it returns a terminal `run_timed_out`
error. There is no `202`, no polling, and no operation handle in v1, which is what lets
retry keys and revision checks stay out of the contract: the client never has an ambiguous
"did it happen?" state except on a transport failure.

Sessions expire on an idle deadline refreshed by each interaction, and expiry shuts down
the normal `AppSession`. Stopping is cooperative — a blocked native call cannot be safely
hard-killed from an HTTP handler — so keep still-running work charged against limits until
it actually exits. Apply limits on concurrent sessions, request and response bytes,
preview size, run time, and request rate.

Expose expired-session, busy-session, invalid-input, unsupported-interaction, and
run-error outcomes as distinct machine-readable classes.
`BackendOperationResponse.error_reason` (`ForwardMsg.proto:123-128`) is a good precedent
for bounded failure classification. After an execution error, the response marks output
incomplete and advertises no actions.

### Data and media in v1

Derived dataset facts go in the node's `data` object, never in `props`, so `props` stays a
faithful projection of public parameters. Decode already-emitted Arrow bytes to produce
the column schema, logical types, and counts, preserving decimals, timestamps, nulls, and
large integers with explicit JSON-safe encodings, and keep a typed bounded `preview`
inline. Counts may be unknown; never trigger a full scan to enrich a snapshot. For lazy
dataframes, project `initial_chunk` as the preview with `complete: false` and the known
`row_count`.

Media elements pass through the `/media/...` URL the app already emitted. Arrow bytes and
oversized chart specifications are registered in the same storage and served from the
same route, which needs four concrete pieces of work in v1:

1. **An explicit-owner registration API.** `MediaFileManager.add` resolves the session
   through `_get_session_id()` (`media_file_manager.py:48-60`), which reads
   `get_script_run_ctx()` and **falls back to the literal string `"dontcare"`** when there
   is none. The serializer runs outside script context, so every artifact would otherwise
   be attributed to one shared pseudo-session. Add an internal registration path that
   takes the validated owning session; do not impersonate script context.
2. **A lease that outlives the response.** References are keyed by session and
   coordinates, `clear_session_refs` runs when a ScriptRunner completes, and
   `remove_orphaned_files` then deletes anything no active session references
   (`media_file_manager.py:121-157`, `:190-204`). Without a lease, the file behind a URL
   just returned can be collected by the next interaction. Pin whatever the published
   snapshot references until the following interaction completes or the lease expires.
3. **An Arrow mimetype-to-extension entry.** `get_url` appends an extension derived from
   the mimetype (`memory_media_file_storage.py:187-193`) via
   `get_extension_for_mimetype`, which falls back to a small hand-maintained map exactly
   because `mimetypes.guess_extension` has gaps (`:49-53`, `:104-112`). Add the Arrow
   media type there rather than letting the URL get a wrong or empty suffix.
4. **A size cap.** `MemoryMediaFileStorage` holds bytes in a process dictionary
   (`:128-168`) and reports through `StatsProvider`, so an externalized dataset is a
   second retained copy alongside the emitted message. Cap what gets registered and
   report an oversized artifact as a limitation instead.

One thing is explicitly *not* solved in v1: **per-caller authorization.** `starlette_routes.py:678-684` is the entire media check:
look up `file_id`, 404 if absent. No session check, no XSRF. `file_id` is a content hash
(`memory_media_file_storage.py:59-101`), so identical bytes deduplicate to one URL
(`:160-170`) — which means a shared URL implies identical content and is therefore not a
confidentiality hole between sessions of one app, but also that the URL is an unexpiring
bearer token whose lifetime no single caller controls. That is tolerable for a
loopback-only v1 whose clients are told not to persist URLs, and it must be replaced
with principal-scoped or expiring links before remote enablement. The upload route shows
the pattern to copy — it validates the session (`:829-838`) and enforces XSRF
(`:787-799`).

The exposure boundary is content already emitted to this session's client, not everything
Python can reach. Note the corollary: previews follow display configuration, and hiding a
column in `column_config` is presentation, not server-side access control, for data
already transmitted.

### Routes and access

One route, mounted through `create_streamlit_routes` so both server paths and
`server.baseUrlPath` work, gated on `server.enableAgentApi` following
`starlette_app.py:176-185` **and** on `connection_locality(...) == "loopback"`.

Identity comes from verified request context, reusing the WebSocket/auth integration
(`starlette_websocket.py:432-599` is the working reference). `st.App` middleware runs
before internal middleware, but that ordering does not itself map identity into
`user_info` — which is why remote enablement is gated on doing that explicitly. The
request body can never override a principal or inject trusted headers. Document
deterministic `context_info` defaults (timezone, locale, `color_scheme`) and which of the
nine `st.context` properties (`context.py:137-441`) are unavailable to an agent session.

Keep content out of diagnostics and telemetry, honor the existing error-display policy,
and document app text as untrusted content for consuming agents.

### What the follow-ups need from v1

The v1 design deliberately leaves room for each follow-up without a breaking change:

| Follow-up | v1 provision |
|---|---|
| Fragment-scoped interaction | The reducer already merges fragment deltas and tracks ownership; only scope derivation and the coverage tier change. |
| Long-run handling (`202`, `GET`, `DELETE`, `request_id`, `expected_revision`) | The published snapshot is already immutable and separate from the working tree, so an operation record and a monotonic revision are additive. |
| Authorized data resources | Registration, leases, and link emission already exist, so remote enablement swaps the URL mechanism without changing the snapshot shape. |
| CLI and MCP | The controller is transport-neutral and returns the same versioned result object. |
| Authored descriptions | Serializers read authored text from protos, so new proto fields flow through without touching the reducer. |

## Alternatives Considered

### How elements produce JSON

| Approach | Strength | Cost | Recommendation |
|---|---|---|---|
| Generic protobuf-to-JSON export | Smallest prototype; covers all fields automatically | Publishes internal names, binary encodings, and proto3 defaults; cannot become a stable public schema; `Dataframe.columns` stays a JSON string inside JSON | Diagnostics only |
| Every command emits a full JSON payload beside its proto | Exact public names, and access to the author's actual arguments | Touches ~55 command implementations; double serialization on every browser rerun for a capability most sessions never use; two paths that drift; placeholder replacement, fragments, and stale cleanup must be mirrored in both; tempting to leak Python objects | Reject as the mechanism, adopt as the goal |
| **Serializer registry over emitted messages, plus selective proto additions** | Same public vocabulary and explicit allowlist; runs only for semantic consumers; one place to add derived metadata; shareable with `AppTest`; CI-checkable completeness | Per-element maintenance remains; a handful of small proto additions | **Preferred** |

The registry gets explicit control over property names and room for derived metadata
without paying for it on the browser hot path. The Vega chart case shows how cheap the
selective additions are: the command name is already computed and thrown away.

### Other decisions

| Approach | Strength | Cost | Recommendation |
|---|---|---|---|
| Wrap `AppTest` as a service | Fastest local demo; existing interaction helpers | A mocked process-wide runtime and frontend-simulation gaps are wrong for serving; 24 of 55 element types unhandled | Reuse fixtures and codecs, not the runner |
| A full rerun for every action, including fragment widgets | Ships fragment coverage in v1 with no scoping or scoped-cleanup work; works with existing fragments | Re-executes work the author scoped away, and drops content that only exists because a trigger fired — which closes an open `st.dialog` | **Adopted for v1**, with the widened scope reported and dialog contents declared non-interactive. Derive scope in the follow-up |
| Declare every fragment widget non-interactive in v1 | Strict browser parity for everything advertised | Kills interaction for apps that scope filters into fragments for performance, which is the common reason to use one | Reject as too restrictive; the full-rerun result is coherent, just more expensive |
| Markdown (or a fenced dialect) as the observation | Compact and human-inspectable | A typed action contract must ride alongside it anyway, so it adds a second long-lived format rather than replacing JSON | Reject |
| Required retry keys and revision checks in v1 | Strongest safety story | Friction on every call for a problem that only exists once responses can be partial; blocking-until-settled removes the ambiguity | Defer with the long-run slice |
| Per-widget MCP tools, or a generated OpenAPI document per session | Looks like a native typed API | Tool-list churn per rerun, cache-hostile, and contrary to MCP's `tools/list` determinism rule | Reject; dynamic actions live in the result |
| Expose the existing protobuf WebSocket protocol as public API | Least backend work | Makes an internal browser protocol a compatibility contract and duplicates frontend state logic in every client | Reject as public API; keep using it internally |

## Validation and implementation slices

1. **Reducer and codec spike.** Replay recorded frontend traces covering full runs,
   placeholder replacement, streaming output, fragment writes outside their container,
   forms with several submit buttons, `clear_on_submit`, navigation, programmatic widget
   updates, and compile and runtime errors. Verify structure and current values against
   the browser. Resolve duplicate-label and typed-choice cases before freezing any JSON
   example.
2. **Vertical slice.** Client, controller, and the single route behind both gates, with a
   filtered dashboard driven end to end: text, layout, metrics, one selectbox, one button.
   Cover run-chain completion, error, timeout, expiry, and concurrency behavior.
3. **Coverage.** The declared v1 widget matrix, forms, navigation and query transitions,
   bounded previews, and a CI check that every element and block variant has a capability
   entry with an explicit tier.
4. **Parity and security tests.** Every advertised interaction compared against an
   equivalent browser session on callback order, resulting value, and emitted
   output. Adversarial tests for stale and forged IDs, disabled widgets, out-of-range
   values, cross-form requests, and oversized payloads.

Unit-test the reducer and codec boundaries; integration-test the real runtime and
lifecycle. Parity tests compare values, callbacks, scope, and output rather than volatile
IDs. `AppTest` is an additional comparison where supported, not the sole oracle. Benchmark
the complete observe/act loop so a smaller snapshot does not hide wrong answers.

No new script execution engine, browser rendering system, data-query service, or
wholesale `AppTest` refactor is required.
