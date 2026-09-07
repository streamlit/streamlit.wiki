---
author: lukasmasuch
created: 2026-09-06
---

# Make Streamlit apps semantic tools for agents

## Summary

Add an opt-in, versioned interface that lets an agent open a normal Streamlit
session, submit one state-valid interaction, and receive the completed app as a
bounded semantic JSON tree with its currently available actions and resources.
The interface reuses Streamlit's existing callback, form, fragment, navigation,
session-state, and rerun machinery; HTTP is the reference transport, with CLI,
MCP, and semantic test snapshots as adapters over the same contract.

Pair the interface with app- and element-description APIs and an
agent-discoverability definition of done. The goal is not merely for agents to
generate Streamlit code, but for them to understand, verify, and use the apps
that code produces.

## Problem

### Streamlit's execution model is unusually promising for agents

An agent repeatedly observes a state, chooses an available action, and observes
the result. Streamlit already has useful corresponding boundaries:

```text
widget and client state
          ↓
callbacks + script or fragment execution
          ↓
ordered tree of typed elements + next available controls
```

This is an architectural advantage over many lower-level web applications. It
does not make Streamlit apps pure functions, but it means the framework owns
more of the semantic loop:

| Concern | Streamlit's useful starting point | Typical lower-level web application |
|---|---|---|
| Describe an input | Streamlit knows the widget type, label, help, options, bounds, disabled state, form, and rerun scope. | Meaning may be split across HTML, JavaScript state, client validation, API handlers, and design conventions. |
| Know when work completed | Script and fragment lifecycle events provide explicit execution boundaries. | One click can start several requests, background tasks, and local updates without one shared completion signal. |
| Read output | The app emits typed text, metrics, tables, chart specifications, media, and container relationships before they become pixels. | Meaning often has to be reconstructed from a DOM, accessibility tree, canvas, or screenshot. |
| Reuse application logic | A validated interaction can enter the same callbacks and rerun path as the browser. | A semantic integration often requires a separate domain API that can drift from the UI. |
| Discover conditional actions | The controls emitted by the current run describe what is possible next. | Valid next actions may only be knowable from distributed frontend and backend state. |

The qualification matters. Streamlit results can depend on `st.session_state`,
shared caches, time, randomness, external services, and side effects. One
submitted interaction can cause several script executions through callbacks,
redirects, or `st.rerun()`. Browser-only behavior and custom components still
need a browser fallback. A lower-level application with a well-designed domain
API may already be an excellent agent tool.

Streamlit's opportunity is narrower and more defensible: expose semantic
boundaries the framework already owns instead of forcing every agent to
reconstruct them.

### The useful semantics are currently behind a browser protocol

Fetching a Streamlit URL over ordinary HTTP returns the app shell. Live output
and most interactions travel through `/_stcore/stream` as protobuf
`ForwardMsg` and `BackMsg` messages over a WebSocket. WebSockets are not
inherently inaccessible to agents; the missing piece is a supported,
high-level semantic contract.

A non-browser client currently has to implement:

- binary protobuf handling and message-cache references;
- delta-path merging, block replacement, and stale-node cleanup across four
  root containers;
- widget value codecs, trigger reset, and programmatic value updates;
- form buffering, validation, and `clear_on_submit`;
- full and fragment reruns, dialogs, navigation, and query parameters;
- uploads, media, deferred downloads, and lazy dataframe operations; and
- run-chain synchronization and user-safe error handling.

Many agent hosts can call HTTP or MCP tools but do not provide a browser or a
Streamlit protocol client. Browser automation works, but pays to render and then
reverse-engineer information that Streamlit already has. It is slower and more
brittle for data-heavy apps: a dataframe becomes a virtualized viewport and a
chart becomes pixels or a large DOM rather than typed data and a specification.

Existing alternatives each leave a gap:

- `st.testing.v1.AppTest` is a fast in-process testing tool, not a production
  session server. It uses a mocked runtime and intentionally has frontend and
  element-coverage gaps.
- `st.App` custom routes let an author build a separate FastAPI or MCP surface,
  which is the right choice for a curated domain API. Existing apps gain
  nothing, and authors must duplicate logic and keep two interfaces aligned.
- Playwright, computer use, and future WebMCP can cover visual and custom
  component behavior, but they still require a browser.

Related requests establish demand for programmatic access and custom routes,
although they do not by themselves validate automatic semantic exposure:
[#1135](https://github.com/streamlit/streamlit/issues/1135),
[#439](https://github.com/streamlit/streamlit/issues/439), and
[#11333](https://github.com/streamlit/streamlit/issues/11333).

### A well-explained app is an executable semantic view over data

A useful data app contains more than a result table. It often explains:

- the business definition of a metric;
- which population a filter selects;
- units, time zones, and aggregation windows;
- assumptions and known limitations;
- data source and freshness; and
- which operations are currently valid.

That context lives next to the computation in titles, Markdown, captions,
labels, help text, charts, and tables. Together, the app is an executable
semantic view over data and domain logic.

For example, an assistant asked, **"Why did European net revenue fall last
quarter?"** could discover a relevant app, read how net revenue is defined,
apply region and period controls, inspect the resulting breakdown, and answer
using the app's existing calculations and access controls. It would not need to
rediscover database schemas or recreate the organization's definition of net
revenue.

The interface only exposes authored meaning; it does not guarantee that the
meaning is complete or correct. A chart does not establish causality, a preview
cannot answer every aggregate question, and observation time is not the same as
data freshness. An answer should retain app/page identity, applied inputs,
observation time, declared freshness, completeness limitations, and relevant
resource references.

This also makes self-explanatory app authoring more important. Definitions and
usage guidance should live in the app itself rather than only in source
comments, an agent instruction file, or a separate API description. Human
readers, assistive technologies, coding agents, and agents consuming the
deployed app can then benefit from the same context.

### The same contract closes the generate–verify–use loop

Streamlit already invests in helping agents write apps. A semantic interface
adds two missing steps:

1. A coding agent can run the real app, inspect its completed output, exercise a
   form, and verify values through a small JSON loop.
2. A deployed agent can later use the same app as a stateful tool.

This is complementary to existing test layers:

- **Semantic HTTP snapshots** exercise a real runtime, session, network route,
  and deployment context without rendering a browser.
- **AppTest** remains the fast, isolated Python logic-testing layer.
- **Browser E2E tests** remain authoritative for rendering, keyboard behavior,
  accessibility, frontend validation, and custom components.

The semantic vocabulary and capability registry should be shared; the execution
engines should not be.

### Primary use cases

1. **Ask a dashboard a question.** Select filters, read metrics, inspect a
   bounded table or chart resource, and answer with the app's definitions.
2. **Operate an internal tool.** Complete a form or multistep workflow through
   the same callbacks and session state as a human client.
3. **Use an app from another agent surface.** Connect a deployed app to an
   assistant, Slack bot, voice client, or orchestration system without
   reimplementing the app's logic.
4. **Verify an app after editing it.** Exercise a running app cheaply from any
   language or CI system, including behavior AppTest does not model.
5. **Generate personalized reports.** An external agent applies authorized
   filters, fetches the needed resources, and packages an email or standalone
   report. Scheduling, rendering, and delivery remain outside Streamlit.
6. **Fall back deliberately.** Detect a browser-only component and hand the
   task to browser automation instead of silently returning incomplete output.

## Goals

- Existing apps work without code changes for supported built-in elements.
- The agent uses a real, isolated `AppSession`; app code follows its normal
  callbacks and execution path.
- One stable executing operation supports open, rerun, widget, form, page, and
  query transitions without exposing raw protocol fields.
- Every successful completed run publishes a complete, merged, versioned
  semantic JSON snapshot with a current action catalog, explicit truncation,
  and explicit limitations. In-progress creation can return `snapshot: null`;
  failed execution can publish a safe snapshot marked incomplete.
- Action inputs are validated against the exact revision that advertised them.
- Large tables, chart data/specifications, media, and downloads remain behind
  authorized, expiring resource links until requested.
- The core is independent of MCP, a specific model vendor, and a Markdown
  renderer.
- Every element and interaction mode declares whether it is inspectable,
  interactive, browser-required, or intentionally decorative.
- New descriptive APIs improve both human and agent understanding and have
  defined accessibility behavior.
- The interface provides a reusable semantic contract for agent verification
  without replacing AppTest or browser tests.

## Non-goals

- Streamlit does not run an LLM, choose actions, or expose a natural-language
  `/chat` endpoint.
- This is not a static compiler from source code to an API. The app must run
  before its dynamic controls are known.
- This is not a general API for Python functions, `st.session_state`, caches,
  source code, secrets, or server files.
- This does not make every UI action safe. Any interaction can execute arbitrary
  app code and cause external side effects.
- This does not reproduce CSS, pixels, canvas behavior, iframe JavaScript, or
  arbitrary custom components.
- This does not replace a curated FastAPI/MCP domain API when an author needs a
  stable service contract independent of the UI.
- This does not attach to a user's live browser session in v1.
- This does not provide built-in scheduling, email delivery, or static HTML
  rendering.

## Recommendation

The proposed **single interaction + completed JSON tree** direction is the best
foundation among the reviewed options. It fits Streamlit's execution model,
keeps the public surface small, and avoids a second app runtime.

Four qualifications keep that simplicity honest:

1. **One executing operation does not mean one HTTP route for everything.**
   `interact` is the only operation that executes app code. Conventional `GET`
   state, `DELETE` close, static descriptor, and resource reads are needed for
   recovery, cleanup, discovery, and bounded data access without accidental
   reruns.
2. **Observe before acting.** A new session must run once before it accepts
   widget actions. A global warm-up snapshot cannot safely predict
   user-dependent pages, controls, defaults, identity, or side effects.
3. **Accept a constrained state patch, not an arbitrary transaction.** V1
   accepts one ordinary rerun-triggering control, one form submission, one
   trigger, or one navigation/query transition. Arbitrary multi-widget batches
   can skip conditional states and callback/side-effect boundaries that a human
   would encounter.
4. **Require an explicit semantic contract per element, not a second eager
   output stream from every command.** Central serializers should project the
   merged existing messages using public vocabulary. Add narrowly scoped
   semantic metadata only where marshalling loses important meaning.

HTTP and canonical JSON should prove the contract first. CLI and MCP then stay
thin enough that they cannot develop different app semantics.

## Proposal

### Product principles

1. **Same app, two clients.** Humans receive the React UI; agents receive a
   semantic tree and action catalog.
2. **Real execution, explicit translation.** Reuse `AppSession`, but do not
   publish internal protobufs or pretend browser client behavior is free.
3. **One executing verb.** Stable lifecycle operations surround one
   state-dependent `interact` operation.
4. **JSON is canonical.** Prose or Markdown projections can be derived later;
   they do not define identity, actions, or correctness.
5. **The latest observation is authoritative.** Dynamic actions live in the
   snapshot, not in a static OpenAPI document or changing MCP tool list.
6. **Bounded by default.** Structural and action metadata stay inline; large
   content is explicitly partial and linked.
7. **No silent gaps.** Unsupported output and interactions remain visible with
   a machine-readable reason.
8. **Descriptions are application content.** They improve understanding but
   cannot override validation, authorization, or an agent's instruction
   hierarchy.

### Enablement

The interface is disabled by default because opening a session executes
arbitrary app code:

```toml
# .streamlit/config.toml
[server]
enableAgentApi = true
```

One deployment setting applies to traditional script apps and `st.App`,
respects `server.baseUrlPath`, and can be overridden by hosted platform policy.
Remote enablement additionally requires a verified authentication, identity,
routing, and resource-access integration. An initial experiment can be limited
to loopback/local development.

### Static app descriptor

If agents are expected to choose among available apps, they need a safe way to
learn an app's purpose without opening every app and executing its code:

```http
GET /_stcore/agent/v1/app
```

```json
{
  "schema_version": "1",
  "app": {
    "title": "Revenue explorer",
    "description": "Explore net revenue by billing region and quarter, in EUR."
  },
  "capabilities": {
    "interact": true,
    "semantic_snapshot": true,
    "resources": true
  }
}
```

The initial descriptor can ship with a fallback title and protocol
capabilities. The title and description come from static `st.App` metadata when
the companion authoring slice is available:

```python
app = st.App(
    "dashboard.py",
    app_title="Revenue explorer",
    app_description="Explore net revenue by billing region and quarter, in EUR.",
)
```

For a traditional script app, `title` falls back to a humanized script name and
`description` is omitted. The descriptor does not perform a warm-up run and
does not claim to list dynamic pages or widgets. The caller's live snapshot is
authoritative for those.

### One executing interaction

The sole operation that executes app code is:

```http
POST /_stcore/agent/v1/interact
Content-Type: application/json
```

Omitting `session_id` creates an isolated session and runs the selected/default
page. The initial request accepts navigation and bounded client-context fields,
but not widget updates because no action catalog exists yet:

```json
{
  "request_id": "open-1",
  "page_path": "",
  "query_params": {"region": ["Europe"]}
}
```

A later request uses opaque action IDs from the latest snapshot:

```json
{
  "session_id": "ses_7f3a",
  "request_id": "choose-region-1",
  "expected_revision": "rev_1",
  "widget_state": {"act_region": "Europe"}
}
```

A form submission can supply several fields because the form is Streamlit's
existing batch boundary:

```json
{
  "session_id": "ses_7f3a",
  "request_id": "apply-filters-1",
  "expected_revision": "rev_4",
  "widget_state": {
    "field_region": "Europe",
    "field_quarter": "2026-Q2"
  },
  "trigger": {"id": "act_apply_filters"}
}
```

An existing-session request encodes exactly one transition:

- one ordinary value action in `widget_state`;
- one standalone or payload-bearing `trigger`;
- fields from exactly one form in `widget_state` plus that form's submit
  trigger;
- one page/query transition; or
- no changes, meaning an explicit full rerun.

Form field IDs are not independently callable actions. Each `submit_form`
action lists the field IDs and schemas valid with that submitter.
Payload-bearing triggers, such as chat input, put their value in
`trigger.value`.

The matching excerpt from the revision-4 action catalog is:

```json
{
  "id": "act_apply_filters",
  "node_id": "node_filter_form",
  "kind": "submit_form",
  "effect": "rerun",
  "scope": "app",
  "side_effects": "unknown",
  "fields": {
    "field_region": {
      "label": "Region",
      "input_schema": {"type": "string", "enum": ["All", "Europe"]}
    },
    "field_quarter": {
      "label": "Quarter",
      "input_schema": {"type": "string", "enum": ["2026-Q1", "2026-Q2"]}
    }
  }
}
```

| Field | Behavior |
|---|---|
| `session_id` | Optional opaque handle. Omission creates a session. An expired or unknown supplied handle never silently creates a replacement. |
| `request_id` | Required caller-generated retry key. The same principal, session, ID, and body returns or joins the existing outcome within the retention window. |
| `expected_revision` | Required for an existing session. A mismatch executes nothing and returns the current revision. |
| `widget_state` | Optional patch using IDs from the current action catalog. It is not arbitrary `st.session_state`. V1 permits one ordinary action or fields belonging to one submitted form. |
| `trigger` | Optional single trigger advertised by the current snapshot. Form fields require their form's submit trigger; payload triggers use `value`. |
| `page_path` | Optional normalized public URL path. On creation it is resolved by normal navigation during the initial run; on an existing session it must appear in the latest snapshot. Callers never supply Python paths or internal hashes. |
| `query_params` | Optional replacement mapping from names to lists of strings. `{}` clears; omission preserves. Repeated values remain representable. |
| `context` | Creation-only allowlist such as locale, timezone, and color scheme. Identity, trusted headers, and permissions are always server-derived. |

Page/query transitions cannot be mixed with widget actions in v1. An existing
session request with no state, trigger, page, or query change explicitly asks
for a full rerun. Clients use `GET` when they only want to observe.

The supporting non-executing routes are:

| Method | Route | Purpose |
|---|---|---|
| `GET` | `/_stcore/agent/v1/sessions/{session_id}` | Read operation status and the latest committed snapshot without executing code. |
| `DELETE` | `/_stcore/agent/v1/sessions/{session_id}` | Close the session and release resources. |
| `GET` | `/_stcore/agent/v1/sessions/{session_id}/resources/{resource_id}` | Read an authorized, bounded resource or range. |

### Canonical semantic snapshot

Every `interact` and get-state JSON response uses one envelope:
`schema_version`, nullable `operation`, optional `session`, nullable `snapshot`,
and optional `error`. `operation` is null when rejection occurs before a
request ID is accepted. Its status is `running`, `succeeded`, `failed`, or
`timed_out`; its monotonic `sequence` changes independently from the committed
snapshot. One-shot events belong to the operation rather than remaining
indefinitely current app content.

The static descriptor uses its documented descriptor envelope. Successful
resource reads return bytes; failed resource reads use the common error shape.

A successful response contains the latest complete merged tree, supported
element actions, page and query state, resources, and limitations. Field names
below are illustrative but show the required separation between operation
state, committed snapshot identity, constructor properties, current state, and
callable actions:

```json
{
  "schema_version": "1",
  "operation": {
    "request_id": "choose-region-1",
    "status": "succeeded",
    "sequence": 2,
    "events": []
  },
  "session": {
    "id": "ses_7f3a"
  },
  "snapshot": {
    "revision": "rev_2",
    "complete": true,
    "run_id": "run_2",
    "observed_at": "2026-09-06T10:00:00Z",
    "app": {
      "title": "Revenue explorer",
      "description": "Explore net revenue by billing region and quarter, in EUR."
    },
    "page": {
      "path": "",
      "title": "Regional revenue",
      "description": "Compare net revenue and refunds by billing region."
    },
    "pages": [
      {"path": "", "title": "Regional revenue", "description": "Compare net revenue and refunds by billing region."}
    ],
    "query_params": {"region": ["Europe"]},
    "content_trust": "untrusted_app_content",
    "tree": {
      "type": "root",
      "children": [
        {
          "type": "main",
          "children": [
            {
              "id": "node_definition",
              "type": "caption",
              "props": {
                "body": "Net revenue excludes refunds. Periods use UTC."
              }
            },
            {
              "id": "node_region",
              "type": "selectbox",
              "props": {
                "label": "Region",
                "key": "region",
                "help": "Customer billing region.",
                "options": ["All", "Europe"],
                "disabled": false
              },
              "state": {"value": "Europe"},
              "action_ids": ["act_region"]
            },
            {
              "id": "node_revenue",
              "type": "metric",
              "props": {
                "label": "Net revenue",
                "value": "€1.2M",
                "delta": "-4%"
              }
            },
            {
              "id": "node_breakdown",
              "type": "dataframe",
              "props": {
                "description": "Net revenue by country.",
                "columns": [
                  {"name": "country", "logical_type": "string"},
                  {"name": "net_revenue", "logical_type": "decimal"}
                ],
                "row_count": 42,
                "preview": [
                  {"country": "DE", "net_revenue": "421000.00"}
                ],
                "complete": false
              },
              "resource_id": "res_breakdown"
            }
          ]
        },
        {"type": "sidebar", "children": []},
        {"type": "event", "children": []},
        {"type": "bottom", "children": []}
      ]
    },
    "actions": [
      {
        "id": "act_region",
        "node_id": "node_region",
        "kind": "set_value",
        "effect": "rerun",
        "scope": "app",
        "side_effects": "unknown",
        "input_schema": {
          "type": "string",
          "enum": ["All", "Europe"]
        }
      }
    ],
    "resources": [
      {
        "id": "res_breakdown",
        "url": "/_stcore/agent/v1/sessions/ses_7f3a/resources/res_breakdown",
        "media_type": "application/vnd.apache.arrow.file",
        "size_bytes": 48120,
        "complete": true,
        "expires_at": "2026-09-06T10:05:00Z",
        "external": false
      }
    ],
    "limitations": []
  }
}
```

The common rejection envelope is:

```json
{
  "schema_version": "1",
  "operation": {
    "request_id": "choose-region-2",
    "status": "failed",
    "sequence": 3,
    "events": []
  },
  "session": {"id": "ses_7f3a"},
  "snapshot": null,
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

A stale response can include the current committed snapshot when it fits the
response budget; otherwise `state_url` gives the non-executing recovery path.
Use `400` for a malformed envelope, `422` for an invalid transition or action
value, `409` for stale/busy/request conflicts, `202` while accepted execution
continues, `200` for a completed app-level failure, and `5xx` only for
infrastructure failures. `run_timed_out` means the execution budget was
exhausted and is terminal; it is distinct from an HTTP wait that returned
`202`.

Required properties:

- `session.id`, node IDs, and action IDs are opaque public references, not raw
  `AppSession`, widget, fragment, page-hash, or delta-path identifiers.
- `snapshot.revision` identifies one atomically committed tree and action
  catalog. It changes only when a new snapshot is published. In-flight
  `operation.status` changes through `operation.sequence` without invalidating
  actions.
- `snapshot.complete` describes whether the run/tree result itself completed.
  Per-node/resource `complete` fields separately describe whether data is fully
  inline. A structurally complete snapshot can contain a truncated dataframe
  preview.
- The tree preserves emitted order and every root/container, including columns,
  forms, chat messages, dialogs, tabs, expanders, sidebar, event, and bottom.
- `props` uses public `st.*` command and parameter vocabulary where that meaning
  survives serialization. Current interactive `state` remains separate.
- This is an observation, not a reversible dump of Python arguments. Callbacks,
  arbitrary Python objects, internal protocol fields, and implementation-only
  defaults are omitted.
- Source Markdown, code, and LaTeX remain source strings. Streamlit does not
  convert the canonical tree into a new Markdown dialect in v1.
- `content_trust` applies to app-authored tree/resource content, including text,
  descriptions, labels, URLs, chart specs, and data. Server-generated action
  schemas and operation metadata remain a separate trust domain.
- Unknown future node types remain inspectable and non-callable. Known
  unsupported elements include a machine-readable reason and browser-fallback
  hint instead of disappearing.

### Actions and side effects

The `actions` list is the complete set of currently valid, supported element
interactions. Navigation targets live in `snapshot.pages`; query replacement
and an explicit full rerun are session transitions rather than action entries.
Page visibility is not authorization; every navigation transition still runs
under the deployment and app's access policy.

- An action is usable only with the revision that advertised it.
- The server resolves internal widget, form, page, and fragment identifiers.
- Schema generation, semantic validation, and protobuf encoding share one
  capability definition.
- Disabled, removed, stale, browser-only, or out-of-schema interactions are
  rejected before any callback runs.
- Password inputs are write-only. A snapshot can report that a value is present
  but never return it.
- Every executable action defaults to `side_effects: "unknown"`. A selectbox can
  trigger database writes just as a button can. Streamlit cannot infer real-world
  safety from widget type or label.
- Agent hosts retain their own confirmation policy for consequential actions.
  Optional author safety annotations are follow-up work and are themselves
  untrusted app metadata, not authorization.

`request_id` protects transport retries within a bounded retention and process
lifetime. It does not provide durable exactly-once external effects across a
server crash. If an outcome is uncertain, a client must inspect/recover rather
than submit a new ID automatically.

Only one distinct interaction is active per session. An identical retry joins
it; a different request receives `session_busy` rather than being queued behind
state it has not observed.

### Forms, buffered widgets, and fragments

Forms and fragments are core semantics, not edge cases that a small endpoint can
ignore:

| Situation | V1 behavior |
|---|---|
| Ordinary widget | Accept one currently advertised value action, preserve the full client-state mirror, run its normal callback, and use its advertised app or fragment scope. |
| Form | Expose child fields as inputs to each submit action. Submit values from exactly one form with exactly one of its submit buttons. Preserve omitted current values and implement `clear_on_submit`. |
| Buffered `on_change="ignore"` widget | Update the client mirror and publish a new revision without running the script. Deliver the pending value with the next causal rerun. |
| Manual fragment/dialog action | Derive the fragment from the action, run that fragment, merge deltas into the previous full tree, and return a complete snapshot. |
| Mixed app/fragment or cross-fragment request | Reject atomically. Never silently widen a fragment interaction to a full rerun. |
| `run_every` fragment | Initial and explicit manual execution work. Browser-scheduled background timers are declared inactive in v1. |
| Eager tabs/expanders | Include emitted children even when visually collapsed. Browser-only visibility state is not required to read them. |

One interaction means one accepted client request, not exactly one script
execution. `st.rerun()`, callbacks, or navigation can create an immediate run
chain. The response waits for the chain's stable end.

If the HTTP wait expires, return `202` with `status: "running"` and the previous
committed snapshot, or `null` before the first snapshot. Polling observes the
same operation and never retries the action. Accepted callbacks and external
side effects cannot be rolled back if later execution fails.

### Data, charts, media, and completeness

Keep observations useful without placing entire datasets in model context:

| Output | Inline semantic representation | Linked representation |
|---|---|---|
| Dataframe/table | Column schema/configuration, known shape, bounded typed preview, and `complete` flag. | Already-emitted Arrow data with MIME, size, and expiry metadata. |
| Lazy dataframe | Schema, known size, and available initial chunk with `complete: false`. | No additional query in v1; bounded continuation is a later capability. |
| Vega-Lite/Plotly/deck.gl/Graphviz chart | Public properties, authored description, and reliably extractable encoding/type metadata. | Native specification and already-emitted data. |
| Image/audio/video/PDF | Authored description/caption, MIME type, and already-known dimensions/duration. | Client-visible bytes through an authorized resource URL. |
| Download | Label and known file metadata. | Existing bytes when already materialized; deferred generation remains an action. |
| Large Markdown/code/JSON | Truncated source with byte/line counts. | Full emitted source. |
| HTML/iframe/custom component | Safe available metadata and explicit `browser_required` limitation. | Authored external URL when applicable; Streamlit does not execute its JavaScript headlessly. |

All truncation is explicit. A preview must never masquerade as complete data for
an aggregate question. Counts may be unknown; the interface must not scan a lazy
source just to enrich metadata.

Use media-file storage for newly externalized Arrow, chart, and text artifacts,
aligning with [#16378](https://github.com/streamlit/streamlit/issues/16378).
That issue motivates shared storage and HTTP delivery, but it does not solve
authorization. Every v1 resource read reauthenticates the caller and verifies
principal, app, session, resource, and lease ownership. Platform-specific
signed URLs can be a later equivalent adapter; current raw media IDs are not
sufficient.

Preserve authored external URLs as explicitly external references. Do not fetch
and copy them automatically, which would create SSRF risk. Resource links expire
with a documented lease, and report/export clients must package fetched bytes
rather than preserve expiring URLs.

### Add meaning through ordinary app APIs

The transport works without app-code changes, but authors need better ways to
embed context. These additions are independently shippable companion slices:

| Proposed API | Purpose |
|---|---|
| `st.App(..., app_title: str \| None = None, app_description: str \| None = None)` | Static app identity, scope, and purpose for non-executing discovery. It must not contain current results or freshness. |
| `st.set_page_config(..., page_description: str \| None = None)` | Stable purpose of the current page, included in page metadata and semantic snapshots. Following additive page config, `None` preserves the previous value and `""` clears it. Dynamic definitions and freshness remain visible page content. |
| `alt` for `st.image` | Authored image alternative text. `None` means not supplied; `""` explicitly marks a decorative image; lists follow `caption` cardinality. |
| `description` for charts | Authored purpose or takeaway available to the semantic tree and the chart's accessible frontend. It does not replace access to values or keyboard-operable chart behavior. |
| `description` for dataframes/tables | Authored table purpose/summary while retaining headers, cell relationships, navigation, and typed data. |
| `description` plus media-specific caption/transcript work for audio/video | Distinguish a general description from captions, transcripts, and audio description. |
| `help` on media | Supplemental tooltip guidance requested in [#3133](https://github.com/streamlit/streamlit/issues/3133); it is not a substitute for alternative text. |

A universal `alt=` parameter for images, charts, tables, audio, and video is
attractive for consistency but collapses different accessibility semantics.
Element-appropriate public names are preferred, while the semantic JSON can
normalize authored explanatory text into a common `description` field.

[#8563](https://github.com/streamlit/streamlit/issues/8563) supports this
accessibility work, but agent usefulness is not evidence of accessibility
compliance. Each parameter needs defined browser behavior and frontend
accessibility tests. A page description in metadata does not replace a visible
introduction, and an image caption is not automatically alternative text.

Example:

```python
# serve.py
import streamlit as st

app = st.App(
    "dashboard.py",
    app_title="Revenue explorer",
    app_description="Explore net revenue by billing region and quarter, in EUR.",
)
```

```python
# dashboard.py
import streamlit as st

st.set_page_config(
    page_title="Regional revenue",
    page_description="Compare net revenue and refunds by billing region.",
)
st.title("Regional revenue")
st.caption(
    "Net revenue excludes refunds. Periods use UTC. "
    "Source: finance ledger; refreshed nightly."
)
region = st.selectbox(
    "Region",
    ["All", "Europe"],
    key="region",
    help="Customer billing region; All includes every available region.",
)
st.line_chart(
    revenue,
    x="month",
    y="net_revenue",
    description="Monthly net revenue in EUR, grouped by billing region.",
)
```

Labels, `help`, captions, and authored descriptions improve action discovery,
but they do not become privileged instructions. The server never generates
semantic prose with an LLM.

### CLI and MCP adapters

The CLI sends HTTP requests and prints the same JSON:

```bash
streamlit agent interact http://localhost:8501 --json @request.json
streamlit agent get-state http://localhost:8501 --session ses_7f3a
streamlit agent close http://localhost:8501 --session ses_7f3a
```

The MCP adapter exposes a small fixed tool set:

- `describe_app`
- `interact`
- `get_state`
- `close_session`

Current controls and their JSON Schemas remain data in the returned snapshot.
Do not generate one MCP tool per widget: the tool list must not vary by
connection or as a side effect of session interactions. Per-widget tools would
also create discovery churn. Resource links can use MCP resources where
supported while retaining the same authorization checks.

HTTP ships first. CLI follows as a debugging and verification client. MCP ships
after the snapshot, lifecycle, and security contract is proven. An official MCP
SDK should be isolated behind the adapter if dependency review approves it; MCP
protocol logic does not belong in the core session implementation.

### Relationship to AppTest and semantic snapshots

The open [app testing toolkit
proposal](https://github.com/streamlit/streamlit/pull/16041) proposes a semantic
snapshot and generated capability registry. These efforts should share:

- public semantic element names and property conventions;
- element/interaction capability classifications;
- value codecs and normalization fixtures where behavior is identical; and
- serializers that convert a completed tree into a stable test projection.

They should not share execution:

- AppTest keeps its isolated, in-process runner.
- The agent interface keeps a real runtime and network session.
- Browser tests remain the parity oracle for frontend-owned behavior.

AppTest snapshots normalize volatile IDs, timestamps, and resource URLs. Runtime
snapshots retain real revision and resource identities. The shared contract must
not require a wholesale AppTest refactor before the HTTP experiment can begin.

### Make every new feature agent-discoverable when it ships

Model knowledge lags releases, so a feature is not complete merely when its code
merges. Every new user-facing command or significant parameter must ship with
the following, or an explicit `not applicable` reason:

- complete type annotations and user-focused docstrings;
- canonical, copyable examples that explain the app's meaning;
- updated bundled agent skills and relevant templates;
- AppTest capability registration and meaningful logic coverage;
- semantic capability classification and snapshot serialization;
- an action codec/schema and browser parity tests when interactive;
- browser E2E coverage where rendering or browser behavior matters;
- defined and tested accessibility behavior;
- content-free telemetry mapping; and
- migration guidance for common CSS, HTML, or component workarounds the feature
  replaces.

Every current and future `Element`/`Block` variant must be classified in CI as
`inspectable`, `interactive`, `browser_required`, or `decorative`. Browser-only
is acceptable. Silent omission is not.

## Assessment of the reviewed proposals

| Proposal | Keep | Change or defer |
|---|---|---|
| [GPT SOL](../2026-08-28-agent-app-api-gptsol/product-spec.md) | Real `AppSession`, canonical JSON, opaque/revision-scoped actions, idempotency, bounded artifacts, security boundaries, and stable MCP tools. | Reduce the v1 surface: one executing operation, no Markdown projection, no timer scheduling, no rich dataframe query API, and HTTP before MCP. |
| [Grok](../2026-08-28-agent-app-interface-grok/product-spec.md) | "Stable verbs, dynamic nouns," real runtime, form-aware interactions, resource links, and thin adapters. | Reject Markdown-first output, label-derived public identity, a separate dynamic schema endpoint, full-rerun fragment fallback, and three transports in the first release. |
| [Opus 4.8](../2026-08-28-agent-interface-opus4.8/product-spec.md) | Observation/action framing, author-provided context, explicit unsupported controls, and generic MCP tools. | Reject AppTest as a serving foundation and defer `AgentConfig`, `st.context.is_agent`, per-session MCP tools, and mandatory Markdown/structured dual output. |
| [Opus 5](../2026-08-28-agent-interface-opus5/product-spec.md) | One execution verb, static app descriptions, shared testing vocabulary, versioning, benchmark design, and feature discoverability requirements. | Reject global warm-up input discovery, stateless-first action calls, silently ignored inputs, inferred chart prose, and a custom `st:` Markdown dialect. |
| [September 6 synthesis](../2026-09-06-agent-app-interface/product-spec.md) | One `interact` operation, stateful initial run, complete JSON tree, exact forms/fragments, resource links, descriptive APIs, testing integration, and monthly measurement. | Tighten arbitrary batching, make side effects explicit, add non-executing discovery to support app selection, and keep author/accessibility slices from blocking the HTTP core. |

The combined recommendation is therefore not a compromise between five equal
designs. The stateful JSON approach is the coherent center; lifecycle,
security, testing, and authoring ideas are included only where they reinforce
that center.

## Security, privacy, and trust

This feature creates a new programmatic execution and data-access surface and
requires explicit security review.

1. **Disabled by default.** Enabling it is visible in startup logs and
   deployment metadata.
2. **Authenticate and authorize every operation.** A handle is a lookup key,
   not authorization. Bind sessions and resources to a verified principal,
   app/deployment, worker generation, and expiry.
3. **Map identity explicitly.** Middleware placement alone does not populate
   `st.user`. Identity and trusted context are server-derived and cannot be
   supplied in request JSON.
4. **Validate before execution.** Reject stale, disabled, removed,
   out-of-schema, cross-form, cross-scope, and oversized actions atomically
   before callbacks run.
5. **Treat all execution as potentially consequential.** Opening a session and
   changing any widget can cause external effects. MCP and clients must not mark
   `interact` read-only or harmless.
6. **Preserve the existing output boundary.** Expose only content/resources
   already made available to the authenticated app client, with the same error
   redaction. Never expose arbitrary session state, secrets, source, paths,
   tokens, or password values.
7. **Protect resources separately.** Existing media URLs are not automatically
   principal-bound. V1 agent data requires an authenticated read that verifies
   principal, app, session, resource, and lease, plus quotas and cleanup.
8. **Keep browser protections correct.** CORS is not authentication.
   Cookie-authenticated mutation needs appropriate Origin/XSRF handling; remote
   agents need a documented credential flow rather than undocumented cookie
   reuse.
9. **Do not fetch app-authored URLs.** Return them as untrusted external
   references to avoid SSRF.
10. **Bound resources.** Limit request bytes/depth, sessions, action rate,
    concurrent runs, execution time, queued messages, inline output, resource
    bytes, and retention.
11. **Mark prompt-injection boundaries.** Structured JSON does not make app
    text or underlying data trustworthy. Consuming agents retain instruction
    hierarchy and confirmation policy.
12. **Collect no content centrally.** Product telemetry records bounded action
    categories, outcomes, latency, sizes, and capability gaps—not labels, keys,
    descriptions, values, query strings, URLs, datasets, or exception text.

An optional operator-local audit log can include pseudonymous principal/session
references, revision, action category, authorization outcome, and timing. Its
policy is separate from Streamlit product telemetry.

## Delivery plan

### Phase 0 — contract and parity spike (September 2026)

- Replay real runtime/browser traces for full runs, placeholders, rerun chains,
  compile/runtime errors, forms, manual/nested fragments, dialogs, pages, query
  binding, buffered widgets, and programmatic value updates.
- Prove four-root merging and current-value reconciliation.
- Build the initial capability registry and explicit unsupported behavior.
- Establish the monthly benchmark baseline before choosing efficiency targets.

Exit criterion: the reducer and common widget codecs match browser state for the
representative corpus, and no known element silently disappears.

### Phase 1 — narrow local JSON vertical slice (October 2026)

- `server.enableAgentApi`, fallback-title descriptor, `interact`, `get_state`,
  and close.
- Stateful sessions, revisions, bounded retry recovery, TTLs, concurrency and
  output limits.
- Text/layout/metrics plus one selectbox and button action path.
- Full run-chain, stale/retry, timeout, error, and cleanup behavior.

Exit criterion: one filtered dashboard runs end to end against a real
`AppSession`, with browser parity for advertised behavior and no private
protocol exposed.

### Phase 1 parity — forms, fragments, and resources (November 2026–January 2027)

- Expand the declared widget matrix to checkbox/toggle, text/number,
  radio/selectbox/multiselect, sliders, date/time, buttons, and text-only chat.
- Add forms, buffered values, exact manual fragments/dialogs, navigation, and
  query transitions.
- Add authenticated Arrow/chart/media resources, explicit completeness, and a
  published support matrix.
- Ship the thin CLI over HTTP.

Exit criterion: every advertised action passes parity/security tests and
representative dashboard, form, chat, page, and fragment tasks complete without
a browser.

### Phase 1.1 — authoring, testing, and MCP (January–February 2027)

- Shared normalized AppTest semantic snapshots and capability definitions.
- Explicit `app_title`/`app_description`, page descriptions, and the first
  element-family accessibility slices. Until then, the descriptor uses its
  fallback title and protocol capabilities.
- Canonical examples, templates, bundled skills, migration guidance, and the
  new feature definition of done.
- Fixed MCP tools over the proven controller and resource contract.

Exit criterion: agents can discover, verify, and use representative local and
self-hosted apps through documented clients.

### Phase 2 — hosted and richer capabilities (February–March 2027)

- Per-platform identity, routing/affinity, quota, audit, and artifact
  authorization validation before enablement.
- Authenticated uploads/chat attachments, lazy dataframe continuation, deferred
  downloads, editor/selection actions, timer fragments, and progress/cancel
  semantics as separately reviewed slices.
- Coverage expansion driven by benchmark failures rather than nominal proto
  counts alone.

Exit criterion: supported hosted environments pass external access tests and the
supported benchmark cohort meets the success target below.

### Later

- Shared human/agent sessions and visible confirmation.
- WebMCP/browser handoff that preserves state.
- Custom-component semantic contracts.
- Optional author domain actions and safety metadata.
- Markdown/diff projections and report-oriented tooling.

## Measurement and success criteria

Run an agent benchmark monthly. A one-time framework recommendation snapshot is
not evidence of adoption or sustained task success.

Report these tracks separately:

| Track | Primary question |
|---|---|
| Framework selection | Given an open-ended app brief where several frameworks are viable, which framework does the agent choose? |
| Forced-Streamlit build/deploy | Does generated Streamlit code run, pass independent acceptance and deployment checks, and deploy? |
| App discovery | Can the agent select the right app from authenticated static titles/descriptions without executing every candidate? |
| App consumption | Can the agent answer the exact data question or complete the requested workflow through JSON? Compare with matched browser automation. |
| Verification | Can the agent detect deliberately introduced logic failures through semantic snapshots, and does it know when browser fallback is required? |

Use at least 20 representative apps spanning filtered dashboards, forms, chat,
multipage flows, manual fragments, large data, browser-only boundaries,
personalized reporting, and deployment differences. Maintain a stable cohort for
trend lines and rotating holdouts for new features. Record model/version,
prompt, installed Streamlit version, skills, tools, platform, and environment;
run repeated trials with skills both enabled and disabled.

Score exact values and final workflow state before prose quality. Compare token,
turn, latency, and resource efficiency only among successful trials. Report
sample size, uncertainty, failure categories, unsupported cases, and model
changes. Framework selection is a strategic KPI, not a release gate.

Proposed release gates:

- 100% of current element/block variants classified in CI.
- 100% parity pass for every advertised action codec and mode.
- Zero callbacks for rejected, stale, disabled, or unauthorized requests.
- Zero cross-principal session/resource access in adversarial tests.
- Same `request_id` produces at most one accepted operation within its documented
  retention window.
- Every truncated observation and resource explicitly reports completeness.
- No centrally collected content fields.
- Phase 0 sets the supported-cohort correctness threshold after repeated-trial
  variance is known; 90% by March 2027 is the planning candidate, not a
  pre-baseline release promise. Publish all-app success separately so
  unsupported cases remain visible.
- Set a material token/latency improvement target only after the Phase 0
  baseline proves where browser comparison is fair.

The broader March 2027 story remains:

```text
Describe a data or AI application
          ↓
Generate compact Streamlit code
          ↓
Use grid, card, filters, tables, validation, and styling
          ↓
Run async data/model operations correctly
          ↓
Verify logic through AppTest and semantic snapshots
          ↓
Verify critical flows in a real browser
          ↓
Catch deployment problems locally
          ↓
Deploy to Community Cloud or a standard self-hosted environment
          ↓
Use external cache and object storage when needed
```

This interface supplies the shared semantic observation and verification layer;
it does not make grids, async work, deployment preflight, or external storage
depend on the full agent API. The six-month message is:

> Build richer data apps, verify them automatically, and move them from a local
> script to a durable deployment without leaving Streamlit.

## Out of scope

- A Streamlit-hosted autonomous agent or LLM-generated summaries.
- A global app catalog, agent authorization product, or hosted MCP registry.
- Static widget discovery through a shared warm-up run.
- Arbitrary cross-widget, cross-form, cross-fragment, or page+widget
  transactions.
- Raw protobuf/DOM exposure or arbitrary access to Python values.
- A canonical Markdown response or standalone semantic renderer in v1.
- Background timer fragments, streaming provisional actions, or durable
  exactly-once execution in v1.
- Uploads, dataframe editing/selection, chart selection, lazy continuation,
  deferred downloads, and custom-component actions in the first slice.
- Sharing or taking over a live browser session.
- Replacing visual, keyboard, accessibility, or component browser testing.
- Built-in scheduling, report templates, email delivery, or standalone HTML
  export.

## Checklist

| Item | ✅ or comment |
|---|---|
| Works on SiS, Cloud, etc? | Local/self-hosted first. Each hosted platform requires explicit identity, routing/affinity, resource, base-path, proxy, and quota validation before enablement. |
| No breaking API changes | ✅ Additive, experimental, and disabled by default. Descriptive parameters have optional defaults. |
| No new dependencies | Core JSON/HTTP can use current facilities. The MCP SDK, if used, stays in an optional adapter and receives separate dependency review. |
| Metrics collected | Content-free usage/outcome/size metrics plus a separate reproducible monthly benchmark. |
| Any security/legal impact? | Yes. This is a new authenticated execution and data surface requiring threat modeling, resource authorization, side-effect guidance, and platform/privacy review. |
| Any docs changes needed? | Protocol/versioning reference, support matrix, authoring and accessibility guidance, security/deployment setup, examples, bundled skills/templates, and testing guidance. |

## Open questions

1. Which credential flows can map remote agents to the correct `st.user`
   identity on OSS, Community Cloud, and SiS without inventing a second user
   system?
2. Which principal/session resource authorization mechanism can reuse media
   storage across platforms without making resource URLs durable bearer tokens?
3. Should the first public experiment allow one ordinary action only, or a
   same-scope multi-value batch after callback-order parity is proven?
4. Which exact JSON encodings should be standardized for large integers,
   decimals, timestamps, NaN/infinity, binary values, and unambiguous
   object-valued option references?
5. Which element family should lead the descriptive/accessibility work, and
   what browser behavior belongs to `description` for charts and tables?
6. What default run, HTTP wait, session, inline response, queue, and resource
   budgets are justified by Phase 0 measurements?
7. What is the minimum useful hosted confirmation model while every automatic
   UI action has unknown real-world side effects?
