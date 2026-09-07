---
author: lukasmasuch
created: 2026-09-06
---

# Make Streamlit apps a semantic surface for agents

## Summary

Give agents a first-class way to **read** and **drive** a running Streamlit app
without a browser, a WebSocket client, or a second API. One opt-in HTTP
operation accepts widget state (plus optional session, page, and query
context), runs the existing app, and returns a JSON snapshot of the merged
element tree plus the actions that are legal in that state.

This is not a new execution model. It is a second client of the model Streamlit
already has: observe the page, submit inputs, rerun, observe the next page.
Existing apps work without code changes. Better labels, help, captions, alt
text, and app/page descriptions make the same surface clearer for humans,
assistive technology, and agents.

## Problem

### Why this is strategically important

Agents are becoming a second class of user for internal tools and data
products. They answer questions, fill forms, check whether generated code
works, and later operate the deployed app. Streamlit already occupies the
place those agents want to be: a Python script that turns data into an
explained, interactive view.

If that view stays reachable only through a browser WebSocket, Streamlit
becomes something agents *write* and then abandon for FastAPI, SQL, or
screenshots when they need to *use* or *verify* it. The cost is not only a
missing endpoint. It is a break in the product loop:

```
describe a data question
        ↓
generate a Streamlit app
        ↓
verify the app's logic
        ↓
deploy it
        ↓
ask the deployed app a question
```

The middle and last steps are weak today. AppTest is Python-only and
in-process. Browser automation is expensive and lossy. Deployed apps have no
supported semantic contract. Agents that cannot complete this loop have a
reason to leave Streamlit after the first draft.

The six-month product message this spec supports is:

> Build richer data apps, verify them automatically, and move them from a
> local script to a durable deployment without leaving Streamlit.

This interface is the shared observation and interaction layer for that
story. It does not replace grid, async, storage, or Cloud work. It is what
lets an agent use those features once they exist.

### Streamlit's execution model is already agent-shaped

An agent loop is observe → choose an action → observe the result. Streamlit
already has corresponding boundaries:

```
widget values + page + query
        ↓  rerun (or fragment rerun)
typed element tree + the widgets that tree just emitted
```

That is closer to how agents work than a typical lower-level web app:

| Concern | Streamlit | Typical lower-level web app |
|---|---|---|
| What can I do now? | The current widgets *are* the action space: type, label, help, options, bounds, disabled, form membership. | Meaning is split across DOM, client JS, validation, and a separate API. |
| When is an action done? | Script and fragment completion are explicit. | A click may start several requests and local updates with no shared completion boundary. |
| What did I get back? | Python already emitted markdown, metrics, tables, chart specs, and layout containers. | The agent reconstructs meaning from HTML, pixels, or an unrelated JSON API. |
| Where is the business logic? | In the script the human already wrote. | Often duplicated into a second service so an agent can call it. |

This is an architectural advantage, not a claim that Streamlit apps are pure
functions. Session state, caches, time, randomness, and external writes still
matter. A rerun can trigger further reruns. Some semantics still live in the
browser (forms, `on_change="ignore"`, fragment ownership). Those are
implementation constraints, not reasons to invent a different product.

Gradio can expose `mcp_server=True` because a Gradio app *is* a typed
function. Copying that model would fight Streamlit. The supported inputs
change after every rerun (`if st.button`, pages, forms, fragments). The
right interface is the rerun loop itself, published as JSON.

### That advantage is currently hard to reach

The public client contract is a React app over `/_stcore/stream`. Fetching
the HTTP page returns the shell. Live content and almost all interaction
travel as protobuf `ForwardMsg` / `BackMsg` on a WebSocket.

Many agents have HTTP or MCP. Few have a Streamlit protocol client. Driving
the WebSocket directly means reimplementing delta merge, stale-node cleanup,
widget serdes, forms, fragments, navigation, and run completion. Browser
automation works, but it pays for a browser and then throws away information
the backend already has: options, bounds, Arrow data, Vega specs, and
container structure.

Useful pieces exist and are not enough:

- [`st.testing.v1.AppTest`](../../lib/streamlit/testing/v1/) proves that
  widgets and many elements can be driven without a browser. It mocks the
  process-wide runtime, skips charts and media URLs, and is a pytest helper,
  not a production session.
- `st.App` can mount custom HTTP or MCP routes. That closed
  [#11333](https://github.com/streamlit/streamlit/issues/11333) by letting
  *authors* host a second API. Existing apps gain nothing unless they
  duplicate their logic.
- Long-standing requests for programmatic access remain open in spirit:
  [#1135](https://github.com/streamlit/streamlit/issues/1135),
  [#439](https://github.com/streamlit/streamlit/issues/439).

WebSockets are not the conceptual problem. The missing piece is a supported
semantic contract that does not require implementing Streamlit's browser
protocol.

### A well-written app is already a semantic view of its data

The interesting product is not “remote-control the DOM.” It is this:

> If an app explains itself — titles, markdown, captions, labels, help,
> units, freshness, filter meaning — then the rendered app *is* a semantic
> view over the underlying data. An agent can be asked a data question and
> use available apps to answer it, instead of rediscovering the warehouse
> schema or reimplementing “net revenue.”

Example: **“Why did European net revenue fall last quarter?”** An assistant
finds a revenue app, reads that net revenue excludes refunds and is in EUR,
sets region and period, inspects the breakdown, and answers with the app’s
numbers. The answer can cite the app, page, applied filters, and observation
time.

That only works if the context lives *in the app*, not in a parallel
`AGENTS.md` that humans never see. Agents that *create* apps should embed
definitions, assumptions, and usage guidance in the same parameters people
already read. Gaps in that vocabulary should be filled:

- app-level title and description on `st.App`
  ([static identity before a script runs](#authoring-apis-for-embedded-context))
- `page_description` on `st.set_page_config`
- `alt` / descriptive text for images, charts, and tabular displays
  ([#8563](https://github.com/streamlit/streamlit/issues/8563),
  [#3133](https://github.com/streamlit/streamlit/issues/3133))

Promote those parameters in docstrings, examples, templates, and bundled
skills. Do not add an agent-only instruction channel as the primary way to
explain an app.

This interface makes author-provided meaning reachable. It does not infer
causality from layout, invent chart interpretations, or operate a catalog of
apps. Discovery and authorization of *which* apps an agent may call are
separate problems.

The same snapshot also unlocks derived workflows Streamlit should not
special-case: a scheduled agent that emails a regional digest, or a tool
that packages a completed view as standalone HTML
([#611](https://github.com/streamlit/streamlit/issues/611)). Streamlit
provides the semantic view once; agents handle schedule, layout, and
delivery.

### Verification is a first-class use case, not a side effect

A coding agent that just wrote an app needs a cheap way to ask: did the
filters actually change the metric? Did submit run the callback? Did the
page show the empty state?

Today the options are AppTest (fast, Python, incomplete vs production) or
Playwright (real browser, slow, visual). An HTTP/CLI/MCP loop against a
real `AppSession` is a third path: same runtime as `streamlit run`, usable
from non-Python tools, without claiming to replace keyboard, layout, or
custom-component tests.

That is why this work belongs next to AppTest rather than inside it. Share
the semantic vocabulary and capability registry. Keep the runners different.

### A feature is not done when the code merges

Model knowledge lags releases. Every new command or significant parameter
should ship with the artifacts agents need to discover and use it:

- complete type annotations and docstrings
- canonical, copyable examples that explain meaning, not just syntax
- updated bundled skills and relevant templates
- AppTest capability registration
- semantic snapshot support
- E2E coverage where browser behavior matters
- defined accessibility behavior
- telemetry that records use without collecting content
- migration guidance for the CSS or component workarounds it replaces

A one-time “agents recommend Streamlit” snapshot is not evidence. Run an
agent benchmark monthly. Measure **selection** (which framework the agent
chose) and **task success** (did the app run, pass acceptance tests, and
deploy?). Task success is the metric Streamlit can most directly improve.

## Goals

- Existing apps are usable with only a deployment flag.
- One interaction uses the real runtime and produces the same callbacks,
  widget values, trigger reset, form batching, and rerun scope as the
  equivalent browser session, for every advertised capability.
- The observation is JSON: containers with ordered children, leaf elements
  named like the public `st.*` API, plus an explicit action list.
- Large tables, chart specs, and files stay behind media URLs.
- Authors can embed meaning in ordinary APIs (`help`, captions, `alt`,
  app/page descriptions) rather than a parallel agent schema.
- HTTP is the source of truth. CLI and MCP are thin adapters.
- Disabled by default. No secrets, raw `st.session_state`, source, or
  cache dump.

## Non-goals

- Streamlit does not run an LLM, host a `/chat` endpoint, or choose actions.
- Pixel, CSS, canvas, and custom-component JavaScript stay in the browser.
- Author-declared `@st.tool` APIs are complementary, not required.
- Shared human+agent control of one browser tab is a later product.
- A new Markdown dialect or standalone Markdown renderer is not v1.

## Recommendation: validate the simple interact loop

Five earlier drafts agree on the core idea — a headless client of a real
session — and disagree on surface area, observation format, and how much
browser behavior to reconstruct. The user proposal is the right
simplification:

> One `/interact` (or `/rerun` / `/act`) that takes JSON widget state,
> optional session/page/query, runs the app, and returns the merged tree
> plus available actions. Keep it close to the existing rerun request.
> Prefer JSON over Markdown. Do not refactor the stack.

That is the recommended product. The important qualification: **a small
endpoint is not a small client.** Forms, fragment ownership, widget
validation, completion, and media lifetime still have to be implemented
once, on the server. They should not appear as extra public verbs.

### What to keep from each draft

| Draft | Keep | Do not take as v1 |
|---|---|---|
| [GPT SOL](../2026-08-28-agent-app-api-gptsol/product-spec.md) | Real `AppSession`; canonical JSON; revision + retry; explicit actions; security/resource bounds; MCP as adapter not architecture | Large REST surface; Markdown as a first-class projection; table query language; timer-driven fragments |
| [Grok, Aug 28](../2026-08-28-agent-app-interface-grok/product-spec.md) | inspect/act loop; batching; production runtime; `streamlit mcp` as later sugar; zero required `st.*` commands | Markdown document as the observation; label-derived public action IDs; shipping REST+MCP+stdio together; full-rerun fallback for fragments |
| [Opus 4.8](../2026-08-28-agent-interface-opus4.8/product-spec.md) | Rerun loop = agent loop; forms as meaningful operations; reuse of `label`/`help` | AppTest as the serving runtime; `st.App(agent=AgentConfig(...))`; Markdown-first serialization; per-session MCP tool minting |
| [Opus 5](../2026-08-28-agent-interface-opus5/product-spec.md) | One execution verb; static `name`/`description`; compact observations; share snapshot work with AppTest | Stateless one-shot that applies widgets before the first run; global warm-up input manifests; `st:` Markdown dialect; silently ignored unknown inputs |
| [GPT 6 Astra](../2026-09-06-agent-app-interface/product-spec.md) | Session-first interact; JSON tree with public names; derived fragment scope; authoring APIs; verification + monthly benchmark | Treat `st.context.is_agent` as part of the v1 story; extra observation formats |

### Decisions this spec is willing to make

1. **JSON is the observation.** Models already know `st.metric`,
   `st.selectbox`, `help`, `options`. A Markdown dialect is a second UI
   that loses identity, schema, and nesting. Clients that want prose can
   flatten JSON themselves later.
2. **One execution verb, plus read and close.** Polling a long run must not
   click again. Closing must not look like an interaction.
3. **Sessions from the first useful release.** Widget identity, defaults,
   and constraints exist only after a run. A stateless “set these widgets
   in one shot” either lies or secretly warms up a session.
4. **Opaque action IDs, not keys as authorization.** `key` and `label` are
   discovery hints. Identity for invocation is revision-scoped.
5. **Do not expose `fragment_id`.** The server derives scope from the
   chosen actions, matching the browser.
6. **Do not add agent-only app branches in v1.** `st.context.is_agent`
   recreates a dual surface. Prefer context that humans also see. Revisit
   only if expensive visualizations prove they need a coarse client signal.
7. **Per-action JSON Schema: yes, small, in the snapshot.** Not a dynamic
   OpenAPI document and not one MCP tool per widget.
8. **Explicit element JSON as a contract, not a second enqueue payload.**
   See the [tech spec](./tech-spec.md).

Per-widget MCP tools are incompatible with MCP’s rule that `tools/list`
must not vary per connection or as a side effect of other requests
([MCP tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)).
Dynamic schemas belong in the tool *result*.

## Proposal

### Enablement

Disabled by default. Same flag for script apps and `st.App`:

```toml
# .streamlit/config.toml
[server]
enableAgentApi = true
```

```bash
streamlit run dashboard.py --server.enableAgentApi=true
```

No `st.App(agent=...)` configuration object in v1. Hosted platforms enable
this only after identity, routing, and artifact access are verified. Honor
`server.baseUrlPath`.

### The loop

```
POST interact  →  session + snapshot + actions
        ↓
reason over JSON
        ↓
POST interact(session, revision, widget_state, trigger?)
        ↓
next snapshot
```

```http
POST /_stcore/agent/v1/interact
Content-Type: application/json

{"request_id": "open-1"}
```

Omitting `session_id` creates a session, runs the default page (or the
supplied page/query), and returns the first snapshot. The first call does
not accept widget updates: the app must run before its real widgets,
defaults, and constraints exist.

```json
{
  "session_id": "s_7f",
  "request_id": "set-region-1",
  "expected_revision": 1,
  "widget_state": {"a_region": "Europe"},
  "trigger": {"id": "a_apply"}
}
```

| Field | Role |
|---|---|
| `session_id` | Optional opaque handle. Missing creates; expired fails rather than silently starting over. |
| `request_id` | Required caller-generated retry key. A retry of an accepted request returns the same outcome or progress; it does not click twice. |
| `expected_revision` | Required after the first snapshot. Rejects actions from a stale observation. |
| `widget_state` | Optional patch of action ID → JSON value. Omitted controls keep current client state. Not `st.session_state`. |
| `trigger` | Optional single trigger (`button`, form submit, `chat_input`, …). Payload-bearing triggers also send `value`. |
| `page_id` | Optional public page path. Creation defaults to the app default; omission later keeps the current page. No Python paths or internal hashes. |
| `query_params` | Optional replacement map of name → list of strings. `{}` clears; omission preserves current query, subject to navigation rules. |

Page/query changes are a navigation transition, not mixed with widget
updates in the same call. The public API never takes a fragment id.

Lifecycle, without extra interaction verbs:

| Method | Route | Purpose |
|---|---|---|
| `POST` | `/_stcore/agent/v1/interact` | Create or act; wait for a stable snapshot |
| `GET` | `/_stcore/agent/v1/sessions/{session_id}` | Latest committed snapshot and run status; no script execution |
| `DELETE` | `/_stcore/agent/v1/sessions/{session_id}` | Close session and release artifacts |

An existing-session `interact` with no widget/page/query changes is an
explicit full rerun. Use `GET` to poll.

If the bounded HTTP wait expires, return `202` and `status: "running"`.
The previous snapshot remains until the operation commits. `GET` observes
that operation; it never retries it.

### The snapshot

Canonical observation is a versioned JSON document: merged tree for the
current page, actions, navigation/query, and explicit limitations.

```json
{
  "schema_version": 1,
  "session_id": "s_7f",
  "request_id": "open-1",
  "status": "ready",
  "snapshot": {
    "revision": 1,
    "observed_at": "2026-09-06T10:00:00Z",
    "app": {
      "app_title": "Revenue explorer",
      "app_description": "Net revenue by billing region and quarter, in EUR."
    },
    "page": {
      "page_id": "",
      "page_title": "Regional revenue",
      "page_description": "Compare net revenue and refunds by billing region."
    },
    "pages": [{"page_id": "", "title": "Regional revenue"}],
    "query_params": {},
    "tree": {
      "type": "root",
      "children": [
        {
          "type": "main",
          "children": [
            {
              "id": "e_caption",
              "type": "caption",
              "props": {
                "body": "Net revenue excludes refunds. Amounts are EUR. Source: finance ledger."
              }
            },
            {
              "id": "e_region",
              "type": "selectbox",
              "props": {
                "label": "Region",
                "key": "region",
                "options": ["All", "Europe"],
                "help": "Customer billing region.",
                "disabled": false
              },
              "state": {"value": "All"},
              "action_ids": ["a_region"]
            },
            {
              "id": "e_revenue",
              "type": "metric",
              "props": {"label": "Net revenue", "value": "€1.2M", "delta": "-4%"}
            },
            {
              "id": "e_table",
              "type": "dataframe",
              "props": {
                "alt": "Monthly net revenue by billing region, EUR.",
                "column_config": {"month": {"label": "Month"}},
                "row_count": 24,
                "column_count": 3
              },
              "preview": {
                "truncated": true,
                "rows": [{"month": "2026-01", "region": "Europe", "revenue": 120000}]
              },
              "data_url": "/media/arrow-…"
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
        "id": "a_region",
        "element_id": "e_region",
        "kind": "set_value",
        "effect": "rerun",
        "scope": "app",
        "input_schema": {"type": "string", "enum": ["All", "Europe"]}
      }
    ],
    "limitations": []
  }
}
```

Rules:

- Preserve all emitted containers and ordered `children` (columns, forms,
  chat messages, dialogs, tabs, expanders). Include eagerly rendered
  collapsed content. Do not invent content for unexecuted dynamic tabs.
- Use public command and parameter names where the meaning survives
  (`caption`/`body`, `help`, `column_config`, `disabled`). Keep current
  interactive `state` separate from constructor `props`.
- Markdown source stays a string on its element. Do not add `markdown` /
  `outline` response formats in v1.
- Unknown element types are visible, not omitted. Unsupported interactions
  appear in `limitations` or on the node, with no callable action.
- Password values are write-only. Nothing dumps `st.session_state`.

`input_schema` uses a documented JSON Schema subset (types, enums, bounds,
nullability, fixed/ranged collections). Constraints the subset cannot
express are still server-validated. Do not ship a per-session OpenAPI
document.

### Actions, forms, and fragments

| Situation | Behavior |
|---|---|
| One value widget | Update client state, run callbacks, request the same app/fragment rerun the browser would. |
| Several value widgets in one scope | One batch, one transition. Dependent widgets need a second round trip after the parent rerun. |
| Form | Send that form’s fields plus exactly one of its submit actions. Omitted fields keep current client values. Reject missing submit, multiple forms, or unrelated controls. |
| `clear_on_submit` | Computation sees submitted values; pending/displayed form values reset as in the browser. |
| Buffered widget (`on_change="ignore"` or equivalent) | Update the client mirror and revision; do not run the script until a later rerunning action. |
| Fragment widget | Infer fragment from the action. Merge fragment deltas into the full tree. Reject mixed scopes. Do not silently upgrade to a full rerun. |
| `run_every` | Initial/manual runs work; background timers are inactive in v1 and reported as a limitation. |
| Triggers | At most one per call. They reset and never persist as `true`. |

“One interaction” means one client submission. `st.rerun()` and page
redirects may continue the same accepted operation until the chain
settles. Validation errors reject the whole request before applying
updates. Execution errors return the user-visible error; side effects are
not rolled back. One in-flight operation per session.

### Data and media

| Output | Inline | Linked |
|---|---|---|
| Dataframe / table | Schema, `column_config`, known counts, bounded typed preview, truncation flag | Arrow bytes already emitted by the app |
| Lazy dataframe | Schema, known size, first chunk, `complete: false` | First chunk in v1; extra ranges are follow-up work |
| Chart | Public props, author `alt`/caption, extractable encoding metadata | Native spec and data; no invented interpretation |
| Image / audio / video / PDF | Description, MIME type, metadata | Existing `/media` URL or authored external URL |
| Download | Label and file metadata when bytes already exist | Media URL. Do not invoke deferred generators on GET |
| HTML / iframe / custom component | Type, safe metadata, explicit limitation | Authored URL if any; no component JS execution |

Register Arrow and oversized payloads in media-file storage. That makes
[#16378](https://github.com/streamlit/streamlit/issues/16378) useful for
this client even if the browser transport does not migrate in the same
release. Preserve external URLs; do not fetch arbitrary remote resources
into Streamlit storage.

Previews must never look like a complete aggregate. If the structural
document cannot fit the size budget, fail explicitly.

### Authoring APIs for embedded context

These are independently shippable companion parameters. They help humans
and accessibility even if the agent API is off.

| Parameter | Purpose |
|---|---|
| `st.App(..., app_title: str \| None = None, app_description: str \| None = None)` | Static identity, available without running a page script. Title falls back to a humanized script name; missing description stays missing. Does not override a page title. |
| `st.set_page_config(..., page_description: str \| None = None)` | Keyword-only. `None` leaves the current value; `""` clears it (same additive model as today’s page config). |
| `alt` on images, charts, and tabular displays | Author-written description of visual or tabular content. `None` means unspecified; `""` marks a decorative image. For `st.image`, follow the scalar/list pattern of `caption`. |
| Media `help` / descriptive text | Extend the existing vocabulary where it fits. Captions, transcripts, and `alt` stay distinct. |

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
st.caption("Net revenue excludes refunds. Periods use UTC.")
region = st.selectbox(
    "Region",
    ["All", "Europe"],
    key="region",
    help="Customer billing region. All includes every available region.",
)
st.bar_chart(
    df,
    x="month",
    y="revenue",
    color="region",
    alt="Monthly net revenue in EUR, grouped by billing region.",
)
```

Do not generate `alt` with an LLM inside Streamlit. App text is untrusted
application content to the consuming agent, not tool instructions.

Update docstrings, canonical examples, templates, and
`developing-with-streamlit` so coding agents write this context by default.

### CLI and MCP

HTTP is the reference. A thin CLI is the fastest way for coding agents to
verify a running app:

```bash
uv run streamlit agent interact http://localhost:8501 --json @request.json
uv run streamlit agent inspect http://localhost:8501 --session s_7f
uv run streamlit agent close http://localhost:8501 --session s_7f
```

The CLI does not parse app source or start a different runtime.

MCP, after the JSON contract is usable locally:

| Tool | Maps to |
|---|---|
| `interact` | `POST .../interact` |
| `get_state` | `GET .../sessions/{id}` |
| `close_session` | `DELETE .../sessions/{id}` |

Tool schemas stay stable. Dynamic actions live in results.
`get_state` is read-only. `interact` executes app code and must not be
annotated as harmless.

A later authenticated descriptor may expose static title, description, and
protocol version without running the script. It must not publish widget
schemas from a global warm-up run.

### Security

Enabling this API lets a non-browser client execute the app and read
client-visible data, faster than a human. Treat it as a new execution
surface.

- Default off. Local/self-hosted first.
- Authenticate every request. A session handle is a lookup key, not
  authorization. Map verified identity into `st.user`; do not accept
  identity in JSON.
- Validate against the current revision’s action catalog before building
  `ClientState`. Never accept raw `BackMsg`, element IDs, delta paths, or
  fragment IDs from the client.
- Bound sessions, concurrency, request size, run time, preview size, and
  artifact bytes.
- Protect newly exposed Arrow/chart URLs before remote enablement. Today’s
  media route is not a principal check.
- Audit action kind, status, latency, and sizes — not labels, values, or
  datasets.
- Document prompt injection: app markdown can instruct the calling agent.

## Delivery

### v1 interaction set

Inspectable and interactive: checkbox/toggle, text/number, radio/selectbox/
multiselect, sliders, date/time, buttons, text-only chat, forms, page
navigation, manual fragment widgets, and ordinary layout containers.

Explicitly later: uploads, `st.data_editor` mutations, dataframe/chart
selection, lazy continuation, deferred downloads, `run_every`, custom
components.

Every `Element` / `Block` variant declares inspectable, interactive, or
browser-required. No silent gaps.

### Sequence toward March 2027

Planning targets, gated on parity and platform checks:

| Window | Exit criterion |
|---|---|
| Sep 2026 | Tree merge and widget codecs match representative browser traces for forms, manual fragments, and repeated runs. Benchmark baseline exists. |
| Oct–Nov | Experimental local HTTP + CLI. Advertised actions pass parity tests. Support matrix published. |
| Nov–Jan | MCP adapter; app/page descriptions and first `alt` slice; shared AppTest projection; skills/examples updated. Ship as slices, not one coupled launch. |
| Jan–Mar 2027 | Enable supported hosted environments after access/routing tests. Demonstrate generate → semantic verify → critical browser checks → deploy → ask the app a question. |

Complementary workstreams (grid, async, Cloud, storage) stay independent.
This spec supplies the observation layer they can plug into.

By March 2027, Streamlit should be able to show:

```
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

That addresses the three reasons an app leaves Streamlit: missing ordinary
UI, runtime/data complexity, and failure to become a durable application.

### Monthly benchmark

Keep at least 20 representative apps (filtered dashboards, forms, chat,
multipage, fragments, large data, browser-only boundaries), plus a
personalized-report scenario that checks exact values and packaged
resources.

| Measure | Method |
|---|---|
| Framework selection | Open-ended build tasks. Record model, prompt, skills, tools, environment. Separate from forced-Streamlit tasks. |
| Build and deploy success | Did it run, pass independent tests, pass deploy checks, and deploy? Record the failure stage. |
| App consumption success | Did the agent answer the question or complete the workflow? Compare JSON interface vs browser automation on matched tasks. |
| Verification quality | Can agents detect seeded logic bugs? Track semantic false positives and necessary browser fallback. |
| Efficiency | Tokens, turns, latency, bytes, unsupported-action rate, fallback rate — alongside correctness. |

Stable cohort for trends; rotating holdout for new features. Repeated
trials, uncertainty, sample size, and model version in every report. Run
with and without current bundled skills so knowledge lag is not confused
with framework capability.

Release gates: complete coverage classification, parity for every
advertised interaction, bounded large-data snapshots, verified
session/resource access. Publish success on the supported cohort and on
the full set separately.

## Out of scope

- A Streamlit-hosted agent or natural-language endpoint
- Arbitrary Python, source, caches, or session-state access
- Attaching to a live human browser tab
- Built-in email, schedulers, or HTML export (external agents may use this API)
- Unrestricted cross-form / cross-fragment transactions
- Replacing visual, keyboard, accessibility, or custom-component E2E tests

## Checklist

| Item | ✅ or comment |
|---|---|
| Works on SiS, Cloud, etc? | Local/self-hosted first. Cloud and SiS need explicit platform work for identity, routing, artifacts, and session affinity. |
| No breaking API changes | Additive; disabled by default; new parameters optional. |
| No new dependencies | Core HTTP/JSON uses existing Starlette. MCP SDK placement decided with the adapter. |
| Metrics collected | Content-free usage/outcome metrics plus a separate monthly benchmark. |
| Any security/legal impact? | Yes — new execution and data surface. Default off; no content in telemetry; resource access before remote enablement. |
| Any docs changes needed? | Protocol, support matrix, authoring for agents, skills/templates, testing vs AppTest vs Playwright, deployment. |

## Remaining decisions

1. Which hosted credential flows can map an agent to `st.user` without a
   new Streamlit identity system?
2. How should private Arrow/chart media URLs be authorized across OSS,
   Cloud, and SiS while reusing existing media storage?
3. Which element families lead the `alt` / accessibility slice, and what
   browser behavior does each parameter require?
4. What session, run, and payload budgets does the prototype justify?
