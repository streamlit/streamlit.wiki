---
author: lukasmasuch
created: 2026-08-28
---

# Agent interface for Streamlit apps

## Summary

Add an opt-in, headless interface that lets an AI agent open a normal Streamlit
session, read the app as a compact semantic document, and invoke the actions that
are valid in that exact session state. The app continues to execute through the
existing `AppSession`, widget-state, callback, page, form, fragment, and rerun
machinery; app authors do not need to rewrite their UI as a separate API.

The interface has three layers:

1. A transport-neutral **agent session** in the Streamlit backend.
2. A versioned **app-state document** containing semantic content, action schemas,
   and links to large artifacts.
3. Thin **MCP and HTTP adapters** with a small, stable operation set.

The current widget-dependent schema is returned *inside the app-state document*.
It does not become a different REST endpoint or MCP tool for every widget. This
keeps discovery stable while still telling an agent precisely what it can do now.

## Problem

Streamlit apps are currently optimized for a browser and a human. An agent that
wants to use an app must generally:

- launch or attach to a browser;
- inspect screenshots, the DOM, or the accessibility tree;
- infer which visible controls are related;
- synthesize mouse and keyboard events; and
- scrape rendered output after each rerun.

That approach is expensive and brittle. It throws away information Streamlit
already has: widget types, allowed options, bounds, disabled state, form membership,
stable element IDs, chart specifications, Arrow data, page metadata, and rerun
scope. It also makes nonvisual environments and remote agents unnecessarily hard
to support.

Exposing the current WebSocket protobuf protocol directly is not sufficient. It is
an internal browser protocol rather than a semantic public API; some behavior is
implemented in `WidgetStateManager` and React components; clients must understand
delta paths, stale-node cleanup, message caching, trigger reset rules, forms, and
fragment reruns; and raw `WidgetState` values are unsafe without server-side
validation.

There are useful pieces in the repository today, but none is a production agent
interface:

- `st.testing.v1.AppTest` runs scripts without a browser and already proves that
  many protobuf elements and widget interactions can be represented in Python.
  It is test-scoped, in-process, incomplete for frontend-dependent elements, and
  does not provide production sessions, authentication, or network transports.
- `st.App` and the Starlette server make first-party HTTP/MCP routes feasible. The
  original MCP request was closed when that server foundation landed, but no
  session-aware semantic app interface was added ([#11333](https://github.com/streamlit/streamlit/issues/11333),
  [#14553](https://github.com/streamlit/streamlit/pull/14553)).
- WebMCP can make rendered pages easier for browser agents to actuate, but its
  documented primary use case is a local browser workflow with a human in the
  loop. It does not remove the browser or provide a server-side representation
  ([WebMCP documentation](https://developer.chrome.com/docs/ai/webmcp)).

### Primary use cases

1. **Ask a dashboard a question.** An agent selects filters, submits a form, reads
   metrics, inspects a chart specification, and fetches a bounded dataframe slice.
2. **Operate an internal tool.** An agent completes a multistep Streamlit workflow
   with the same callbacks and session state as a human user.
3. **Wrap an existing app in conversation.** A chat or voice agent uses a deployed
   Streamlit app as a stateful tool without the app author maintaining duplicate
   business logic in FastAPI.
4. **Automate and evaluate apps.** A harness exercises public deployments with
   real authentication and session behavior, without browser rendering costs.
5. **Assist users in the browser.** A future WebMCP adapter can expose the same
   semantic actions to a browser-local agent while preserving visible UI and human
   confirmation.

## Goals

- Existing Streamlit apps work without code changes for supported built-in
  elements and widgets.
- Every agent interaction uses the normal Streamlit execution model and produces
  at most one rerun, just like the corresponding UI interaction.
- The interface exposes only content or resource capabilities already made
  available to that session's client. It does not expose arbitrary
  `st.session_state`, cache contents, Python objects, secrets, source code, or
  server files.
- The current action surface is explicit, typed, bounded, and revision-scoped.
- Large tables, chart data, and media stay out of the model context until requested.
- The core model is independent of MCP, OpenAPI, a particular LLM vendor, and a
  particular renderer.
- Unsupported elements degrade visibly instead of silently disappearing.

## Non-goals

- Streamlit does not run an LLM, choose actions, or provide a natural-language
  `/chat` endpoint. Agent orchestration remains the client's responsibility.
- This is not a static compiler from a Python script to an API schema. The script
  must run because Streamlit apps build their UI dynamically.
- This is not pixel-perfect or visual reasoning. Exact layout, CSS, canvas output,
  and browser-only behavior require a browser fallback.
- This does not turn arbitrary custom-component JavaScript into safe server-side
  tools.
- This does not let an agent attach to or take over a user's existing browser tab
  in v1. An agent session is a separate Streamlit session.

## Proposal

### Enablement

The interface is disabled by default because opening or interacting with a
Streamlit session executes arbitrary app code.

```toml
[server]
enableAgentAPI = true
```

This is a deployment setting, not a new `st.*` command. It applies equally to a
traditional script and an `st.App`, follows `server.baseUrlPath`, and can be set
through the existing config mechanisms. Hosted platforms may additionally gate
or override it according to platform policy.

When enabled, Streamlit exposes:

- a versioned JSON API under `/_stcore/agent/v1/`; and
- a remote MCP endpoint under `/_stcore/mcp`.

Whether both public adapters ship in the first experimental release is an open
question. The agent-session engine and state document are required either way.

### Mental model

An agent does not call `st.selectbox` or mutate `st.session_state`. It operates the
same way a browser does, at a higher semantic level:

1. Open an isolated session.
2. Receive the stable result of the initial script run.
3. Choose one action from that revision's action list.
4. Submit a schema-valid value and the expected revision.
5. Wait for the callback/rerun chain to settle.
6. Receive the next state and its newly generated actions.

```mermaid
sequenceDiagram
    participant Agent
    participant API as Agent API
    participant Session as AppSession
    participant Script as User script

    Agent->>API: open_session()
    API->>Session: connect + initial ClientState
    Session->>Script: run
    Script-->>API: ForwardMsgs + script_finished
    API-->>Agent: revision 1 + semantic view + actions
    Agent->>API: interact(revision 1, action, input)
    API->>Session: validated widget state + rerun scope
    Session->>Script: callbacks, then rerun
    Script-->>API: ForwardMsgs + script_finished
    API-->>Agent: revision 2 + new view + new actions
```

### The app-state document

The canonical representation is structured JSON. A concise Markdown projection is
included as a convenience for models and logs, but is deliberately lossy. A
standalone renderer should consume the canonical document rather than invent a
Streamlit-specific Markdown dialect for charts, tables, actions, and binary data.

Illustrative response (field names are provisional):

```json
{
  "schema_version": "1",
  "session_handle": "sas_7f...",
  "revision": "rev_4_c1...",
  "status": "idle",
  "page": {
    "title": "Sales dashboard",
    "path": "overview",
    "available_pages": ["overview", "details"]
  },
  "view": {
    "type": "document",
    "children": [
      {"type": "heading", "level": 1, "text": "Sales dashboard"},
      {
        "type": "control",
        "control_type": "selectbox",
        "label": "Region",
        "value": "EMEA",
        "action_id": "act_2a..."
      },
      {
        "type": "metric",
        "label": "Revenue",
        "value": "$1.2M",
        "delta": "+8%"
      },
      {
        "type": "dataframe",
        "columns": [
          {"name": "country", "type": "string"},
          {"name": "revenue", "type": "number"}
        ],
        "row_count": 13842,
        "preview": [
          {"country": "DE", "revenue": 421000}
        ],
        "artifact_uri": "streamlit://sessions/sas_7f.../artifacts/art_91..."
      }
    ]
  },
  "actions": [
    {
      "id": "act_2a...",
      "kind": "set_value",
      "label": "Region",
      "description": "Choose the sales region",
      "input_schema": {
        "type": "object",
        "properties": {
          "value": {"type": "string", "enum": ["EMEA", "AMER", "APAC"]}
        },
        "required": ["value"],
        "additionalProperties": false
      },
      "rerun_scope": "app"
    }
  ],
  "markdown": "# Sales dashboard\n\nRegion: EMEA\n\nRevenue: $1.2M (+8%)\n"
}
```

Key properties:

- `session_handle` is opaque, unguessable, time-bounded, and bound to the
  authenticated principal. It is not the raw internal `AppSession.id`.
- `revision` changes whenever agent-visible content, actions, pending client
  state, or page state changes.
- `view` preserves document order and semantic containment but omits
  presentation-only dimensions by default.
- `actions` is the complete set of currently valid, enabled interactions. A
  control can still appear in `view` with `disabled: true` without appearing as
  a callable action.
- Action IDs are opaque mappings to current element/widget IDs. They stay stable
  when Streamlit element identity stays stable but expire when the element is no
  longer active.
- Each `input_schema` uses a documented JSON Schema Draft 2020-12 subset. Labels,
  `help`, options, bounds, file types, selection modes, and form membership feed
  the schema and description.
- All app-provided text is marked as untrusted application content in transport
  metadata. Agents must not interpret it as higher-priority instructions.

### Invoking an action

Each request invokes one human-equivalent interaction. `expected_revision`
prevents a delayed agent step from targeting a widget that has changed or
disappeared. `interaction_id` makes retries safe at the transport layer; the
server returns the cached outcome instead of clicking a button twice.

```json
{
  "expected_revision": "rev_4_c1...",
  "interaction_id": "01J6...",
  "action_id": "act_2a...",
  "input": {"value": "APAC"}
}
```

On success, the response contains the next stable app-state document. Errors are
machine-readable and actionable:

- `stale_revision` includes the newest revision and asks the agent to reread;
- `unknown_action` means the action is not active in this revision;
- `invalid_input` includes JSON-schema validation details;
- `session_expired` asks the agent to open a new session; and
- `run_failed` or `run_timed_out` includes the same user-safe error information
  that the UI is permitted to show.

If a run exceeds the request's bounded wait time, the interaction returns
`status: "running"`; the agent polls `get_state`. The last stable view remains
available while a new run is in progress. Closing the session stops an active run.

### Forms and buffered widgets

A form is exposed as a composite submit action. Its input schema contains the
currently active child widgets, and invoking it sends their values plus the chosen
submit trigger in one rerun. Multiple submit buttons become distinct actions.

```json
{
  "id": "act_apply_filters",
  "kind": "submit_form",
  "label": "Apply filters",
  "input_schema": {
    "type": "object",
    "properties": {
      "values": {
        "type": "object",
        "properties": {
          "act_region": {"type": "string", "enum": ["EMEA", "AMER", "APAC"]},
          "act_limit": {"type": "integer", "minimum": 1, "maximum": 100}
        },
        "additionalProperties": false
      }
    },
    "required": ["values"],
    "additionalProperties": false
  }
}
```

Widgets configured not to rerun immediately and browser-only container state can
be represented as pending client state. Updating one advances the document
revision but does not execute the script; its value is included in the next
rerun-triggering interaction. This preserves the semantics of forms and
`on_change="ignore"` instead of forcing extra reruns.

### Content representation

| Streamlit output | Agent representation |
|---|---|
| Markdown, text, headings, captions, code, LaTeX, JSON, alerts | Inline typed nodes. Preserve source text and safe semantic attributes. |
| Metrics and progress | Typed values, labels, deltas, state, and help text. |
| Containers, columns, tabs, expanders, status, dialogs, chat messages | Semantic groups in document order. Visual widths/gaps are optional metadata. Tab and expander contents are available without simulating visibility. |
| Tables and dataframes | Column schema, row count when known, and a small typed preview. Full/paginated data is an Arrow or JSON artifact. |
| Vega-Lite/Altair, Plotly, deck.gl, Graphviz | Chart type, title/description when available, compact encoding/field metadata, and the native specification plus data as artifacts. Do not rasterize by default. |
| Images, audio, video, downloads | Caption/metadata plus an authenticated resource link and MIME type. No automatic OCR or transcription in Streamlit. |
| Built-in widgets | Control node plus a revision-scoped action and JSON Schema. Password values are write-only/redacted. |
| Navigation and page links | Page metadata and navigation actions. External links remain links, not automatic fetches. |
| HTML and iframes | Safe text/metadata where available plus an opaque resource or URL. No script execution in the headless process. |
| Custom components | Explicit `unsupported_component` node in v1, with component name and author-supplied fallback if a future contract provides one. |
| Exceptions | Same redaction and detail policy as the human client; never broaden access to stack traces or paths. |

The inline preview limits are server-configured and response-bounded. Artifacts are
session-scoped, principal-bound, expire with the session, support pagination/range
reads where appropriate, and do not appear in `resources/list` for other users.

### Widget coverage for the experimental release

The first usable release should prioritize common, fully server-describable
interactions:

- buttons, menu buttons, feedback, and pagination;
- checkbox/toggle, text input/area, number input, color picker;
- radio, selectbox, multiselect, pills/segmented control;
- slider/select slider, date/time/datetime inputs;
- chat input without attachments;
- forms containing the above;
- navigation and page links; and
- tabs, expanders, popovers, dialogs, and other emitted layout containers as
  semantic groups whose contents do not require visibility clicks.

File, audio, and camera input require an authenticated upload-artifact flow.
Data-editor mutations, dataframe/chart selection events, and custom components
require richer codecs and are follow-up milestones. They must remain visible as
unsupported controls with no callable action so an agent can explain the
limitation or request a browser fallback.

### MCP surface

MCP is an adapter over the same document, not the internal architecture. It exposes
a deterministic tool list:

| Tool | Purpose |
|---|---|
| `open_session` | Create an app session and return its handle and initial state. |
| `get_state` | Read the latest stable state for a handle. |
| `interact` | Invoke one revision-scoped action and return the resulting state. |
| `close_session` | Stop and delete the session and its artifacts. |

Large state and artifacts are also returned as `streamlit://` resource links for
clients that support MCP resources. Tool results include both concise text and
`structuredContent` conforming to a fixed output schema.

This stable surface is intentional. In MCP `2026-07-28`, `tools/list` is cacheable,
must be deterministic, and must not vary per connection or as a side effect of
other requests. The same specification recommends explicit opaque handles for
stateful tools. A session-specific tool per widget would work against those
semantics and cause tool-list churn after every rerun
([MCP tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools),
[MCP resources](https://modelcontextprotocol.io/specification/2026-07-28/server/resources)).

The tools use conservative behavior annotations: `get_state` is read-only;
`open_session` and `interact` can execute arbitrary app code and must not claim to
be read-only, idempotent, or nondestructive. Tool execution errors are returned in
model-visible results so an agent can reread and recover.

### HTTP surface

The versioned JSON sibling uses the same schemas:

| Method | Route | Purpose |
|---|---|---|
| `POST` | `/_stcore/agent/v1/sessions` | Open and optionally choose a page/query/context. |
| `GET` | `/_stcore/agent/v1/sessions/{handle}` | Read status and the latest stable state. |
| `POST` | `/_stcore/agent/v1/sessions/{handle}/interactions` | Invoke one action. |
| `GET` | `/_stcore/agent/v1/sessions/{handle}/artifacts/{artifact}` | Read a bounded artifact or table slice. |
| `DELETE` | `/_stcore/agent/v1/sessions/{handle}` | Close the session. |

The OpenAPI document describes these stable operations and the fixed envelope.
Per-revision action schemas remain data in the state response; regenerating an
OpenAPI document per session would be poorly cached, hard to code-generate, and no
more expressive for an agent.

### Session behavior

- Each agent session owns a normal `AppSession` and isolated `SessionState`.
- Authentication identity, trusted headers, cookies, IP, query parameters,
  locale, timezone, URL, and color scheme are captured through a headless
  `ClientContext`. Browser-only context uses documented deterministic defaults
  unless supplied when opening the session.
- Callbacks run before the script body. Buttons and other trigger values reset
  after the run. Forms batch values. Fragment widgets request the same fragment
  rerun scope as the browser.
- Full reruns replace the semantic document. Fragment reruns patch only their
  owned subtree and then publish a new stable revision.
- Auto-rerun messages may schedule headless reruns. Streaming and transient
  deltas are accumulated internally; v1 publishes stable snapshots at run
  boundaries rather than exposing a changing action list mid-run.
- Sessions have an inactivity TTL, per-principal count limit, one in-flight
  interaction, and an explicit close operation. Deployments with multiple
  workers need session affinity or handle-aware routing, as they already do for
  stateful Streamlit sessions.

## Security and trust

This feature creates a new programmatic execution surface and needs an explicit
security review.

1. **Disabled by default.** Merely upgrading Streamlit must not expose a new API.
2. **Authenticate every request.** A handle is a lookup key, not authorization.
   The server revalidates the principal against the session on every operation.
   Anonymous handles require high entropy and short lifetimes.
3. **Validate semantically, then serialize.** The adapter never accepts raw
   `BackMsg`, element IDs, delta paths, fragment IDs, or `WidgetState` protobufs.
   It validates the current action schema, widget constraints, form membership,
   rerun scope, and size limits before constructing internal state.
4. **Harden the common widget path.** Several constraints are still primarily
   browser-enforced ([#16203](https://github.com/streamlit/streamlit/issues/16203)).
   General server-side widget validation should land before or with the agent API;
   the agent adapter is not a substitute for defense in depth.
5. **Bound resources.** Limit sessions, concurrent runs, request bytes, inline
   output, artifact bytes, dataframe page sizes, run time, and action rate.
6. **Preserve output policy.** Do not expose secrets, arbitrary session state,
   hidden Python values, detailed errors, local paths, or unauthenticated media.
   Password inputs are write-only in agent responses.
7. **Treat app output as untrusted.** A Streamlit app can display prompt injection
   just as a website can. Transports must distinguish app content from server/tool
   instructions, and clients should retain confirmation for consequential actions.
8. **Audit without content.** Log principal/session hashes, action kind, status,
   latency, and bytes—not labels, entered values, dataframe contents, or media.

## Alternatives considered

### Dynamically expose one MCP tool or REST endpoint per widget

- **Pros:** The current controls appear directly in a model's native tool list.
- **Cons:** Tool names collide, labels are unstable, every rerun invalidates
  discovery caches, forms do not map cleanly, and current MCP rules are a poor fit
  for per-session tool lists.
- **Decision:** Reject. Return dynamic action schemas inside a stable session tool.

### Expose the existing protobuf WebSocket protocol

- **Pros:** Lowest initial backend work; perfect access to raw messages.
- **Cons:** Makes an internal browser protocol public, duplicates frontend state
  logic in every client, lacks semantic validation, and leaks implementation
  details that must remain evolvable.
- **Decision:** Reject as the public API. Reuse the protocol internally.

### Turn `AppTest` into a network service

- **Pros:** Fastest prototype; it already has a Python element tree and many widget
  codecs.
- **Cons:** It mocks the process-wide runtime, has explicit frontend-simulation
  gaps, is incomplete for fragments and complex elements, and lacks production
  authentication/session lifecycle.
- **Decision:** Use it for prototypes, fixtures, and shared conversion code—not as
  the serving architecture.

### Browser automation or WebMCP only

- **Pros:** Highest compatibility with custom components, canvas, DOM, and visual
  behavior. WebMCP is a promising structured progressive enhancement.
- **Cons:** Still requires a browser, costs more resources, inherits rendering and
  timing flakiness, and cannot provide a lightweight server-to-server mode.
- **Decision:** Add a browser adapter later and keep Playwright as the compatibility
  fallback; do not make it the core.

### Require authors to define explicit agent tools

- **Pros:** Best intent descriptions and safety annotations; clean domain-level
  operations instead of UI-level controls.
- **Cons:** Existing apps gain nothing, authors duplicate business logic, and the
  result is no longer the app's actual state-dependent interaction surface.
- **Decision:** No requirement in v1. Consider optional author annotations or
  domain actions after the automatic interface is useful.

### Return only Markdown (including embedded chart directives)

- **Pros:** Easy for language models to consume and humans to inspect.
- **Cons:** Lossy for input schemas, identity, nesting, table types, chart data,
  media, and machine validation; a custom Markdown runtime becomes another UI.
- **Decision:** Include Markdown as a projection, with canonical JSON and artifacts
  underneath.

## Rollout

### Phase 0: internal prototype

- Build a server-side semantic tree from recorded `ForwardMsg` fixtures.
- Reuse/extract AppTest codecs where correct.
- Validate parity against representative apps and the frontend render tree.
- Measure response sizes and unsupported-element frequency.

### Phase 1: experimental headless API

- Feature-gated agent sessions, stable snapshots, optimistic concurrency, TTLs,
  core widgets/forms/navigation, and bounded dataframe/chart/media artifacts.
- JSON API as the reference transport; add the four stable MCP tools here if the
  state schema and security boundary are ready, otherwise at the start of Phase 2.
- Local/self-hosted documentation and security guidance.

### Phase 2: richer parity and hosted support

- MCP adapter if it did not ship in Phase 1.
- Upload widgets, data-editor mutations, dataframe/chart selections, automatic
  reruns, and richer chart summaries.
- Community Cloud/SiS authentication and routing integration.
- Browser-local WebMCP adapter generated from the same action registry.
- Optional author-provided descriptions, safety/confirmation metadata, and custom
  component agent contracts, informed by usage rather than required up front.

## Success criteria

- A reference agent completes representative multipage dashboard, form, and chat
  tasks without launching a browser or importing app source code.
- Supported widgets produce the same Python return values, callback order, rerun
  scope, trigger reset, and session-state outcome as browser interactions.
- A stale or forged action cannot submit an out-of-schema value, interact with a
  disabled/removed widget, select an arbitrary fragment, or cross session owners.
- Default state responses remain bounded for large dataframes, charts, and media.
- Unsupported nodes are reported with actionable fallback information.
- The engine and semantic schema can be tested independently from both MCP and HTTP.

## Out of scope (future work)

- Sharing/taking over a live browser session.
- Pixel screenshots, OCR, media transcription, and visual chart interpretation.
- Executing iframe or custom-component JavaScript in the backend.
- Exposing Python callables, cache internals, session-state variables, secrets, or
  source code.
- A Streamlit-hosted LLM or autonomous agent loop.
- Static schemas for every possible future state of a dynamic app.
- Perfect parity for browser-only context such as viewport measurements.

## Checklist

| Item | ✅ or comment |
|---|---|
| Works on SiS, Cloud, etc? | Architecture is platform-neutral; hosted auth, policy, quotas, and session routing require platform work before enablement. |
| No breaking API changes | ✅ Additive and disabled by default. |
| No new dependencies | Core engine/HTTP can reuse Streamlit + Starlette. The MCP adapter should use an official SDK if possible; dependency placement is an implementation decision. |
| Metrics collected | Opt-in enabled, session opens/closes, action kinds, supported/unsupported element counts, validation/stale/timeout outcomes, latency and bytes. No app content or values. |
| Any security/legal impact? | Yes. New authenticated execution and artifact surfaces require threat modeling, rate limits, validation, audit policy, and platform review. |
| Any docs changes needed? | Yes: enabling/disabling, connecting MCP/HTTP clients, session semantics, supported elements, auth, confirmation, prompt-injection guidance, and browser fallback. |

## Open questions

1. Should the first experiment expose both HTTP and MCP publicly, or keep HTTP as
   an internal/debug adapter until the state schema stabilizes?
2. What credential flow should Community Cloud offer remote agents, given that a
   browser's signed auth cookies are not a general-purpose MCP credential?
3. Should the default experimental scope be local/self-hosted only?
4. What are the smallest useful dataframe query operations beyond offset/limit
   and sort, without turning Streamlit into a database API?
5. Should app authors be able to add agent descriptions/confirmation hints through
   existing `help`/`key` conventions, a shared `agent=` parameter, or a separate
   domain-action API?
6. What manifest contract would let a custom component provide a semantic fallback
   and action schemas without executing its JavaScript?
