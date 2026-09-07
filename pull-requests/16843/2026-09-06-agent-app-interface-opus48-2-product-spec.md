---
author: lukasmasuch
created: 2026-09-06
---

# Make Streamlit apps accessible to agents

## Summary

A Streamlit app already bundles the three things an agent needs to answer a data
question: the **data**, the **controls** that select it, and the **explanations**
that give it meaning. Today all of that is locked behind a browser WebSocket, so
an agent can only reach it by driving Chromium and reading pixels.

This spec proposes an opt-in, first-party **agent interface**: a small HTTP
operation that accepts a widget interaction, runs the real app through the normal
Streamlit runtime, and returns the resulting app as a compact **JSON document** —
a merged tree of containers and elements using public API property names, plus a
list of the actions that are valid right now. Files and large data are returned as
links. A CLI and an MCP adapter wrap the same operation, so the interface doubles
as a browser-free way to **verify** app logic.

The interface is paired with additive authoring APIs (`app_title`,
`app_description`, `page_description`, `alt`) so authors — human or agent — can
embed the context an agent needs directly into the app, where it also benefits
screen readers and future readers.

This document also **validates the single-endpoint approach against the five
earlier agent proposals** and recommends a concrete path to build it.

## Problem

### Streamlit's execution model is, in theory, an excellent fit for agents

An agent runs a loop: observe a situation, choose an action, observe the result.
A Streamlit app runs the *same* loop. The rendered elements are the observation,
the widgets in that render describe the legal action space, and a rerun computes
the next observation. Conditional widgets naturally express "what becomes possible
after this choice"; forms group inputs into one meaningful operation; pages
partition the app into tasks.

```
widget values + session_state  →  script run  →  new element tree
                                    ↓
                       widgets in that tree = next legal inputs
```

Crucially, the framework *already knows the semantics* that a general web app
scatters across the stack. This is a real architectural advantage, not a
platitude:

| Concern | Streamlit's starting point | Typical lower-level web app |
|---|---|---|
| **Describe an input** | The framework holds the widget type, `label`, `help`, `options`, and bounds. | Meaning is spread across DOM, JS, validation code, and API handlers. |
| **Know when an action finished** | Script and fragment completion are explicit execution boundaries. | One click may fan out to several requests and local updates with no shared "done". |
| **Read the output** | Python emits *typed* elements, container relationships, table data, and chart specs. | The agent reconstructs meaning from HTML or pixels. |
| **Reuse business logic** | Widget inputs flow into the existing callback/rerun path. | A semantic integration usually needs a separate, hand-written API. |

Because the backend emits a *semantic delta stream* (protobuf), not pixels, an
agent should be able to consume that stream directly. Humans keep the React UI;
agents get a document plus an action list; both come from the same script.

This is a *starting point*, not a guarantee. Session state, shared caches,
external services, time, randomness, and side effects all mean an app is not a
pure function, and a rerun can trigger more reruns. A confusing app makes a
confusing tool. The claim is narrow: Streamlit begins with more machine-readable
structure than a generic web app, and we should stop throwing it away.

### That potential is almost entirely inaccessible today

Fetching a Streamlit page over HTTP returns the app *shell*. All live content and
every interaction travel over the `/_stcore/stream` WebSocket as protobuf
`ForwardMsg`/`BackMsg`. There is no supported HTTP or structured way to read
content or submit input.

So an agent that wants "West-region revenue in Q2" has three bad options:

1. **Drive a browser** (Playwright/computer-use). Slow and token-expensive;
   dataframes and charts degrade to pixels; it depends on Streamlit's private DOM
   and `st-*` test IDs, which are explicitly *not* a compatibility contract; and it
   cannot complete the cookie-based OIDC login flow. A browser-automation MCP also
   re-sends 40+ generic tool schemas on every model call.
2. **Reverse-engineer the protobuf protocol.** The agent must reimplement delta
   merging, stale-node cleanup, message caching, widget serialization, forms,
   fragments, navigation, and run synchronization — a large, unstable integration
   for something that only wanted to set a filter and read a number.
3. **Build a parallel API.** `st.App(routes=...)` lets an author mount a custom
   HTTP/MCP server ([#11333](https://github.com/streamlit/streamlit/issues/11333)
   was closed with this answer). Excellent when the author *wants* a separate
   service, but it duplicates the app's filters, state, and auth, and — critically
   — does nothing for the thousands of *existing* apps.

The WebSocket itself is not the problem; the missing piece is an accessible,
supported *semantic contract*. Exposing the raw protobuf protocol as-is would just
make an internal browser protocol public and freeze implementation details we need
to keep evolving.

Related, long-standing requests confirm the demand:
[#11333](https://github.com/streamlit/streamlit/issues/11333) (MCP server, 8👍,
closed as "host your own"), [#1135](https://github.com/streamlit/streamlit/issues/1135)
(REST access to a running app), and
[#439](https://github.com/streamlit/streamlit/issues/439) (custom HTTP beside
Streamlit). [VISION.md](https://github.com/streamlit/streamlit/pull/14255) commits
to being "agent-native"; so far that has meant apps *authored* by agents. Apps
*consumed* by agents is the half nobody owns.

### An app is a semantic view over its data — if authors say what they mean

A good dashboard already explains itself: which population a filter selects,
whether revenue includes refunds, what a chart's units are, when the data was last
refreshed. That context lives in titles, Markdown, captions, `label`s, and `help`
text right next to the calculations that implement it.

That is the real prize. If an app's surface is self-explanatory, it becomes a
**semantic view over the underlying data**, and an agent can use it to answer
questions without rediscovering the database schema or re-deriving a business
definition:

> **"Why did European net revenue fall last quarter?"**
> An assistant finds a revenue app, reads its definition of "net revenue", applies
> the region and period filters, inspects a breakdown, and answers using the app's
> own calculations — retaining the app/page, the applied filters, and the
> observation time so the answer is inspectable.

The interface exposes author-provided meaning; it does not infer causality from
layout or turn an unexplained table into a semantic model. Building an app
*catalog* and authorizing access to it are separate responsibilities.

### The context that helps agents is the context that helps everyone

Most of the needed context already has an authoring API (`label`, `help`,
`caption`, Markdown). The gaps are in describing **the app as a whole**, **a
page**, and **visual outputs**. The community has asked for exactly these:
[alt text for images, charts, and tables](https://github.com/streamlit/streamlit/issues/8563)
and [help text on media](https://github.com/streamlit/streamlit/issues/3133).

The same alt text that lets an agent read a chart lets a screen reader announce
it, and lets a future coding agent understand the app it is editing. An
*agent-only* instructions file should not become the one place an app's meaning is
written down. So this context should be added through ordinary authoring APIs,
promoted in our docstrings and bundled skills, and emitted for both accessibility
and the agent interface.

### The same interface makes apps cheap to verify

A coding agent that just wrote an app can start it, run the interaction loop, and
check the result over a small JSON contract — from any language, not just Python.
This is a browser-free alternative to `AppTest` for a *running* server, keeping
real session and deployment behavior. `AppTest` stays valuable for fast, isolated,
in-process Python tests; browser tests stay the source of truth for rendering,
keyboard behavior, accessibility, and custom components.

This links three investments into one story: agents **write** apps (skills,
examples), **verify** them (this interface as CLI/MCP), and later **use** them
(this interface remotely). Because model knowledge lags releases, shipping a
feature's code is not enough — its discoverability and verification support must
ship with it (see [Make every new feature agent-discoverable](#make-every-new-feature-agent-discoverable)).

### One interface, more use cases later

The same observed-app-state contract underwrites requests beyond live Q&A —
["email me the changes in my region every Monday"](https://github.com/streamlit/streamlit/issues/611)
or "export this analysis as a standalone HTML report". An external scheduled agent
opens the app, applies a recipient's filters, reads the completed result, and
produces the email or HTML. Streamlit provides the meaning and interaction model
*once*; scheduling, personalization, layout, and authorized delivery stay with the
external tooling. Streamlit does not need built-in email or a static HTML renderer
to unlock these.

### Use cases

1. **Talk to a dashboard.** "What was Q3 revenue in Japan?" — the agent sets the
   filters and reads the metric/table/chart *as data*, using the app's own logic
   and access controls.
2. **Operate an internal tool.** The agent fills a Streamlit form (ticket,
   forecast, SQL runner) on a user's behalf, reusing existing callbacks and auth.
3. **Publish an app as a tool.** An author exposes a deployed app to Claude,
   ChatGPT, or Cursor via MCP without writing an MCP server.
4. **Verify while building.** A coding agent drives its freshly written app through
   the CLI to confirm the logic before opening a PR.
5. **Automate and evaluate.** A harness exercises real deployments with real
   sessions and auth, without browser rendering costs.

## Goals

- Make an **existing, unmodified** app usable by an agent. Zero code changes for
  supported elements; `key`/`help`/`alt` improve the experience, never gate it.
- One low-token observation per turn, in reading order, carrying content *and* the
  currently valid inputs.
- A **tiny, stable** operation surface. Agents learn one verb; the dynamic part
  lives in the *result*, not in a churning tool list.
- Full-fidelity execution through the real runtime (session state, forms,
  fragments, dialogs, multipage nav).
- Reuse Streamlit's existing vocabulary (`key`, `label`, `help`, element/parameter
  names) instead of inventing an agent-only schema.
- Secure by default: off unless enabled, explicit auth story, documented
  prompt-injection risk.

## Non-goals

- Not a renderer of CSS, layout, animation, or custom-component JavaScript.
  Browser-only things stay in the browser (with a browser fallback).
- Not a replacement for browser E2E testing.
- Not an LLM, an agent framework, or an MCP client. Streamlit does not choose
  actions or run a `/chat` endpoint.
- Not a static compiler from script to schema. The script must run, because the
  UI is built dynamically.
- Not a dump of `st.session_state`, secrets, caches, Python objects, or source.

## Proposal

### Enablement (off by default)

Opening or interacting with a session executes arbitrary app code, so the
interface is disabled by default and enabled by deployment config:

```toml
# .streamlit/config.toml
[server]
enableAgentApi = true
```

This one setting covers both a plain `streamlit run app.py` and `st.App`; a
separate `st.App(agent=...)` object is unnecessary for v1. It respects
`server.baseUrlPath`. Hosted platforms (Community Cloud, SiS) stay off until their
routing and identity integration is verified.

When enabled, Streamlit serves a versioned JSON API under `/_stcore/agent/v1/` and
(via an adapter) MCP under `/_stcore/mcp`.

### Mental model: the rerun loop is the agent loop

```mermaid
sequenceDiagram
    participant Agent
    participant API as Agent API
    participant Session as AppSession
    participant Script as User script

    Agent->>API: interact (no session) -> open + run default page
    API->>Session: connect + initial ClientState
    Session->>Script: run
    Script-->>API: ForwardMsgs + script_finished
    API-->>Agent: snapshot (tree + actions) @ revision 1
    Agent->>API: interact(rev 1, widget_state, trigger)
    API->>Session: validated ClientState + rerun
    Session->>Script: callbacks, then rerun
    Script-->>API: ForwardMsgs + script_finished
    API-->>Agent: snapshot @ revision 2
```

An agent session owns a normal `AppSession` and isolated `SessionState`, exactly
like a browser tab. The only difference is the *client*: instead of React
rendering protobufs to a DOM, a headless client serializes them to JSON, and the
agent "clicks" by naming an action.

### One interaction operation

The core is a single operation, mirroring the WebSocket rerun request. This is the
user's proposed shape, and — validated against the alternatives below — it is the
right one:

```http
POST /_stcore/agent/v1/interact
Content-Type: application/json
```

```jsonc
{
  "session_id": "s_7f",          // optional: omit to create a new session
  "request_id": "apply-1",       // required: caller-generated retry key
  "expected_revision": 3,        // required for an existing session
  "page_id": "reports",          // optional: default page if omitted
  "query_params": {"region": ["Europe"]}, // optional
  "widget_state": {"a_region": "Europe", "a_quarter": "2026-Q2"}, // optional
  "trigger": {"id": "a_apply"}   // optional single trigger (button/form submit/chat)
}
```

| Field | Meaning |
|---|---|
| `session_id` | Omit to **create** a session (runs the default/selected page, returns its first snapshot). An expired handle errors rather than silently restarting. |
| `request_id` | Idempotency/retry key. Retrying an accepted request returns its cached outcome or progress; it never double-clicks a button. |
| `expected_revision` | Optimistic concurrency: a stale observation is rejected so a delayed step cannot target a widget that has changed or disappeared. |
| `page_id` | Public page path via normal navigation. Creation defaults to the default page; omission keeps the current page. No Python paths or internal hashes. |
| `query_params` | Replacement mapping of name → list of strings (preserves repeats). `{}` clears; omission preserves current query state. |
| `widget_state` | Patch of **action IDs** → JSON values. Omitted controls keep their current value. This is *not* arbitrary `st.session_state`. |
| `trigger` | At most one `{ "id": ... }`; payload triggers (e.g. chat) also carry `value`. |

Two small lifecycle helpers avoid overloading the one verb with read/cleanup
semantics:

| Method & route | Purpose |
|---|---|
| `GET /_stcore/agent/v1/sessions/{id}` | Read the latest committed snapshot and operation status **without executing code**. For polling and recovery. |
| `DELETE /_stcore/agent/v1/sessions/{id}` | Close the session and release its resources. |

**`fragment_id` is deliberately not a request field** (answering the user's "leave
it out for v1?"): the server derives fragment scope from the chosen action, so a
manual fragment widget interaction produces a fragment rerun automatically. This
avoids exposing an internal identifier and prevents an agent from requesting an
inconsistent scope.

An accepted interaction may cause more than one script run (via `st.rerun()` or a
page redirect). "One interaction" means one client submission, not exactly one
execution. The response waits for the run chain to settle; if a bounded HTTP wait
expires, it returns `202` with `status: "running"` and the previous committed
snapshot (or `null` on the first run), and the agent polls `GET`.

### The canonical observation is JSON

A response contains the complete merged tree for the current page, the current
actions, navigation/query state, and any declared limitations. Property names
follow the **public API** wherever the meaning survives serialization, because
models already understand `label`, `help`, `caption`, `options`, `column_config`,
and `disabled`.

```jsonc
{
  "schema_version": 1,
  "session_id": "s_7f",
  "request_id": "open-1",
  "status": "ready",                     // ready | running | error | stopped
  "snapshot": {
    "revision": 1,
    "run_id": "r_1",
    "observed_at": "2026-09-06T10:00:00Z",
    "app": {"app_title": "Revenue explorer",
            "app_description": "Net revenue by billing region and quarter (EUR)."},
    "page": {"page_id": "", "page_title": "Revenue",
             "page_description": "Compare net revenue and refunds by region."},
    "pages": [{"page_id": "", "title": "Revenue"}, {"page_id": "reports", "title": "Reports"}],
    "query_params": {},
    "tree": {
      "type": "root",
      "children": [
        {
          "type": "main",
          "children": [
            {"id": "e_def", "type": "caption",
             "props": {"body": "Net revenue excludes refunds. Amounts in EUR."}},
            {"id": "e_region", "type": "selectbox",
             "props": {"label": "Region", "key": "region",
                       "options": ["All", "Europe"],
                       "help": "Filter by customer billing region.",
                       "disabled": false},
             "state": {"value": "All"},
             "action_ids": ["a_region"]},
            {"id": "e_rev", "type": "metric",
             "props": {"label": "Net revenue", "value": "€1.2M", "delta": "+8%"}},
            {"id": "e_tbl", "type": "dataframe",
             "props": {"alt": "Net revenue by month, EUR."},
             "schema": [{"name": "month", "type": "string"},
                        {"name": "revenue", "type": "number"}],
             "row_count": 24,
             "preview": [{"month": "Jan", "revenue": 190000}],
             "data_uri": "/_stcore/agent/v1/resource/ab12cd"}
          ]
        },
        {"type": "sidebar", "children": []},
        {"type": "event", "children": []},
        {"type": "bottom", "children": []}
      ]
    },
    "actions": [
      {"id": "a_region", "element_id": "e_region", "kind": "set_value",
       "effect": "rerun", "scope": "app",
       "input_schema": {"type": "string", "enum": ["All", "Europe"]}}
    ],
    "limitations": []
  }
}
```

Key properties:

- **All four root containers and every emitted container are preserved**, in
  document order, with a `children` list — columns, tabs, expanders, forms, chat
  messages, dialogs. Eagerly-rendered collapsed content (an expander's children)
  is included; hiding it would be a browser fiction. Purely decorative,
  unlabeled layout can be flattened.
- **Constructor `props` are kept separate from interactive `state`** (current
  value), because a widget's live value after interaction is not its proto default.
- **`actions` is the complete set of currently valid interactions.** A disabled
  control still appears in the tree with `disabled: true` but produces no action.
  Action IDs are opaque handles into the current revision's catalog; `key`/`label`
  aid discovery but are not the identity or authorization contract.
- **Each `input_schema`** uses a small, documented JSON Schema subset (primitive
  types, nullable, `enum`, bounds, fixed/ranged collections), derived from the
  same definitions as server-side validation. Constraints JSON Schema cannot
  express are described in prose and enforced on the server.
- **App-provided text is untrusted content**, flagged as such in transport
  metadata; agents must not treat it as higher-priority instructions.

**On JSON vs Markdown (answering the user directly): ship JSON only in v1.** A
Markdown projection is lossy for input schemas, identity, nesting, table types,
chart data, and machine validation, and a bespoke Markdown-for-Streamlit dialect
becomes a second UI to maintain. JSON is unambiguous, cheap to validate, and easy
for models to consume. Source Markdown authored via `st.markdown` is preserved
verbatim as a string inside its element. A Markdown/`outline` projection can be
added later behind the same renderer if the benefit is demonstrated.

### Actions, batching, forms, and fragments

This is where "keep it simple" meets Streamlit's real semantics. The endpoint is
simple; the *client behavior* behind it must be faithful.

| Situation | Behavior |
|---|---|
| One widget change | Set its client value, run normal callbacks, request its ordinary app/fragment rerun. |
| Several values in one scope | Apply one validated batch, then one callback/rerun transition. This intentionally skips intermediate observations; it is **not** equivalent to several sequential human clicks. |
| Dependent inputs | Change the parent, observe, then set the newly available child in a *separate* request. |
| Form submit | Send a form's fields plus exactly one of its submit actions. Omitted fields use current values. Reject form updates without a submit, multiple forms, or unrelated controls in one call. |
| `clear_on_submit` | Compute with submitted values, then reset the form's displayed/pending values, as the browser does. |
| Buffered widgets (`on_change` deferred) | Update the client mirror and revision without running the script; include the value in the next rerun-triggering interaction. |
| Manual fragment / dialog widget | Derive the fragment from the action; merge its deltas. Reject mixed scopes; never silently upgrade a fragment rerun to a full rerun. |
| `run_every` fragments | Initial/manual execution works; background timer scheduling is deferred and reported as inactive in v1. |
| Tabs / expanders / containers | Include all emitted content. Never invent content for an unexecuted dynamic tab; unsupported browser-only transitions report `browser_required`. |

Validation runs against the action catalog of `expected_revision` **before** any
client state changes: unknown IDs, disabled controls, wrong types, out-of-range
values, options not in the current `enum`, wrong form membership, and mixed scopes
are all rejected as a unit with actionable errors. Password inputs are write-only.

### Data and media stay out of the context window

| Output | Inline | Linked |
|---|---|---|
| Dataframe/table | Schema, `column_config`, known row/col counts, bounded typed preview marked partial. | Already-emitted Arrow bytes (+ schema). |
| Lazy dataframe | Schema, known size, initial chunk. | Initial chunk in v1; further chunks are follow-up work, never an implicit full scan. |
| Chart (Vega-Lite/Altair, Plotly, Graphviz, deck.gl) | Public props, author `alt`/description, reliably extractable encoding metadata. | Native spec + data. No rasterization by default, no invented interpretation. |
| Image/audio/video/PDF | `alt`/caption, MIME type, metadata. | Existing media URL or authored external URL. |
| Download | Label + file metadata when bytes already exist. | Media URL. Deferred/callback downloads need a supported action, never a read-only GET. |
| HTML/iframe/custom component | Type, safe metadata, explicit support limitation. | Authored URL where applicable; no JS execution. |

Generated artifacts (including Arrow) use the existing **media-file storage**,
which makes [serving Arrow over HTTP (#16378)](https://github.com/streamlit/streamlit/issues/16378)
directly relevant: the shared work is storage, URLs, size limits, and cleanup —
the agent interface can adopt it before the browser transport migrates. Newly
externalized table/chart data must be principal-scoped and time-bounded before any
remote enablement (existing media URLs are not automatically principal-bound).

### Embed context through ordinary authoring APIs

These additive, independently shippable parameters let authors (human or agent)
put an app's meaning *in the app*, benefiting agents, screen readers, and future
editors alike:

| Proposed addition | Purpose |
|---|---|
| `st.App(..., app_title=None, app_description=None)` | Static app identity/purpose, readable **without executing a script** (for discovery and MCP `tools/list`). Title falls back to a humanized filename; description stays absent if unset. Belongs on `st.App`, not `set_page_config`, because a manifest must answer before any run. |
| `st.set_page_config(..., page_description=None)` | Runtime description of the current page, included in its snapshot and accessible page metadata. Keyword-only; `None` leaves it unchanged, `""` clears it. |
| `alt=` on images, charts, and tabular displays | Author text explaining visual content or a table's purpose ([#8563](https://github.com/streamlit/streamlit/issues/8563)). `None` = none supplied; `""` = explicitly decorative. For `st.image`, follow `caption`'s scalar/list rule. Rendered as real accessible alt text, not only exposed to agents. |
| `help=`/description for media | Extend the existing vocabulary to audio/video/media ([#3133](https://github.com/streamlit/streamlit/issues/3133)). Descriptions do not replace captions or transcripts. |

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
st.caption("Net revenue excludes refunds. Periods use UTC. Source: finance ledger.")
region = st.selectbox(
    "Region", ["All", "Europe"], key="region",
    help="Customer billing region; 'All' includes every available region.",
)
st.line_chart(revenue_by_month, x="month", y="revenue",
              alt="Monthly net revenue in EUR, grouped by billing region.")
```

We should **promote these parameters in docstrings, canonical examples, and the
bundled agent skills**, so both people and coding agents write self-explanatory
apps by default. App text is application content, not privileged instructions to
the consuming agent; Streamlit does not synthesize these descriptions with an LLM
or require agent-only branches in app code.

### CLI and MCP adapters

Both are thin wrappers over the same HTTP operation and the same versioned JSON
result — no forked behavior, no Markdown projection:

```bash
# CLI: same JSON in, same JSON out; useful for build-time verification
uv run streamlit agent interact http://localhost:8501 --json @request.json
uv run streamlit agent inspect  http://localhost:8501 --session s_7f
uv run streamlit agent close    http://localhost:8501 --session s_7f
```

MCP exposes a **small, stable** tool set — `interact`, `get_state`, `close_session`
— whose *results* carry the dynamic action catalog. This respects the MCP rule
that `tools/list` must be deterministic and must not vary per connection or as a
side effect of other requests
([MCP 2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/server/tools));
the spec's own guidance for stateful tools is exactly the opaque `session_id`
handle above. `interact` must **not** be annotated read-only or non-destructive —
it can execute arbitrary app code. A per-widget tool list is explicitly rejected
(see [Assessment](#assessment-the-single-endpoint-idea-vs-the-four-proposals)).

### Widget coverage for v1

Common, fully server-describable interactions first: buttons/menu buttons/feedback;
checkbox/toggle; text input/area; number input; color picker; radio/selectbox/
multiselect; pills/segmented control; slider/select slider; date/time/datetime;
text-only chat input; forms of the above; navigation and page links; and layout
containers (tabs, expanders, popovers, dialogs) as semantic groups.

Deferred to follow-ups (kept **visible with no callable action**, so an agent can
explain the gap or fall back to a browser): file/audio/camera upload, data-editor
mutations, dataframe/chart selection events, lazy-data continuation, deferred
downloads, timer scheduling, and custom components. Every element and mode must
declare whether it is inspectable, interactive, or `browser_required` — no silent
gaps.

### Security

A new programmatic execution surface needs an explicit security review.

- **Disabled by default.** Upgrading Streamlit must not open a new API.
- **Authenticate every request.** A `session_id` is a lookup key, not
  authorization; the server revalidates the principal per operation and maps
  verified identity into `st.user`. Identity is never accepted from the JSON body.
- **Validate semantically, then serialize.** Never accept raw `BackMsg`, element
  IDs, delta paths, fragment IDs, or `WidgetState` protobufs. Land general
  server-side widget validation with or before this
  ([#16203](https://github.com/streamlit/streamlit/issues/16203)); the agent
  boundary is not a substitute for defense in depth.
- **Bound everything.** Sessions per principal, one in-flight interaction per
  session, request/body bytes, inline preview size, artifact bytes, dataframe page
  size, run time, and action rate.
- **Preserve output policy.** No secrets, arbitrary session state, hidden Python
  values, detailed errors, local paths, or unauthenticated media. Password inputs
  are write-only.
- **Treat app output as untrusted** (prompt-injection): transports delimit app
  content from tool/server instructions; clients keep confirmation for
  consequential actions.
- **Audit without content.** Log principal/session hashes, action kind, status,
  latency, and bytes — never labels, values, table contents, or media.
- **Same origin/XSRF policy** as other mutating HTTP routes. Remote use requires a
  verified access policy; the first prototype can be local-only.

## Assessment: the single-endpoint idea vs the earlier proposals

The user's instinct — **one interaction operation returning a JSON tree plus an
action list** — is the correct core. Five proposals precede this one:
[GPT SOL](../2026-08-28-agent-app-api-gptsol/product-spec.md),
[Grok](../2026-08-28-agent-app-interface-grok/product-spec.md),
[Opus 4.8](../2026-08-28-agent-interface-opus4.8/product-spec.md),
[Opus 5](../2026-08-28-agent-interface-opus5/product-spec.md), and the
[Astra synthesis](../2026-09-06-agent-app-interface/product-spec.md) (which already
assessed the first four and reached most of the conclusions below). This spec
sharpens that synthesis around the user's single-endpoint emphasis and gives
explicit answers to the two questions the user raised (JSON vs Markdown; per-element
JSON contract).

| Design decision | GPT SOL | Grok | Opus 4.8 | Opus 5 | Astra | **This spec (user's idea)** |
|---|---|---|---|---|---|---|
| Core surface | 4 ops (open/get/interact/close) | 4 ops (open/inspect/act/close) | view/act/open_page/get_data | describe + query | 1 interact + GET/DELETE | **1 `interact` + GET/DELETE** |
| Observation format | JSON + optional Markdown | Markdown document | Markdown + typed blocks | Markdown w/ `st:` fences | JSON only | **JSON only** |
| Runtime | Real `AppSession` | Real `AppSession` | **AppTest-based** | Real (stateless-first) | Real `AppSession` | **Real `AppSession`** |
| Sessions | Stateful | Stateful | Stateful | **Stateless-first** | Stateful | **Stateful, session optional** |
| Input discovery | Live snapshot | Live snapshot | Live snapshot | **Warm-up manifest** | Live snapshot | **Live snapshot** (manifest later, no widgets) |
| Per-widget MCP tools | Rejected | Rejected | Phase-2 opt-in | Rejected | Rejected | **Rejected** |
| Author context APIs | — | `key`/`help` reuse | `AgentConfig` | `name`/`description` on `st.App` | `app_title`/`app_description`/`page_description`/`alt` | **`app_title`/`app_description`/`page_description`/`alt`** |

The Astra synthesis and this spec agree on nearly everything; this document is
effectively **Opus 4.8 v2** — correcting Opus 4.8's AppTest foundation, adopting the
leaner single-verb surface, and adding an opinionated answer to the user's two open
design questions plus tighter motivation around Streamlit-as-a-semantic-view.

**What the user's idea gets right, confirmed across proposals:**

- **One verb, dynamic payload.** Every proposal converges on "stable operations,
  dynamic result" and rejects per-widget MCP tools. Collapsing to a single
  `interact` (plus read/close) is the cleanest expression of that consensus and
  the smallest thing to learn, version, and secure.
- **Real runtime, not AppTest.** Opus 4.8's AppTest-as-service foundation is the
  main outlier; AppTest mocks the process-wide runtime and has explicit
  frontend-simulation gaps, so it is wrong for concurrent serving. Reuse AppTest's
  *tree parser and codecs*, not its runner. The user's "close to our existing
  execution model" maps to a new `SessionClient` on the real runtime.
- **JSON over Markdown.** Three proposals lead with Markdown; it reads nicely but
  is lossy and drifts toward a second renderer. The user's "just JSON is more than
  fine" is right for v1.
- **Media/Arrow via links.** Everyone agrees large data must be linked, which is
  why the user's pointer to [#16378](https://github.com/streamlit/streamlit/issues/16378)
  matters — adopt media-file storage for Arrow now.

**Where the user's idea needs reinforcement (borrowed from the others):**

- **Session lifecycle can't be *only* `/interact`.** Fold in GPT SOL's/Grok's
  read + close so polling, recovery, and cleanup don't overload the one verb or
  execute code just to read.
- **Retry + optimistic concurrency are load-bearing, not optional.** Keep GPT
  SOL's `request_id` and `expected_revision`; without them, a delayed step
  double-clicks or targets a vanished widget.
- **Reject Opus 5's stateless-first + warm-up manifest as the default.** A single
  stateless call assumes widget identities exist before the app runs; conditional
  widgets and chat break that. Keep sessions from day one and make `session_id`
  merely optional (omit = create). A static manifest may later expose title/
  description/versions, but never user-dependent widgets or pages.
- **Fragments and forms are the real complexity, and the endpoint hides it.** The
  simple JSON in/out does not remove form batching, `clear_on_submit`, fragment
  ownership, or completion detection — those live in the client behind the
  endpoint (see the [tech spec](./tech-spec.md)). Leaving `fragment_id` out of the
  request is right; deriving scope from the action is the mechanism.
- **Per-element JSON: contract, not a second eager stream.** The user asked
  whether every element should explicitly emit this JSON. Recommendation: require
  an explicit **per-element capability/serializer contract** (public property
  projection, resource extraction, interaction schema, coverage tier) implemented
  as serializers over the *already-emitted* messages, plus small semantic metadata
  where a proto loses public meaning (e.g. `column_config`, chart provenance).
  Do **not** make every command build and emit a parallel JSON payload on every
  browser run — that is broad, duplicative, and a synchronization hazard. This is
  the middle path between "raw protobuf-to-JSON" (leaks internals) and "second
  full representation per command" (too heavy).

**Recommended approach in one line:** the user's single-endpoint JSON design,
**plus** GPT SOL's session/retry/revision rigor, **on** the real runtime via a new
`SessionClient`, **with** an explicit per-element serializer contract and
media-backed artifacts, **and** the four additive authoring APIs. Details in the
[tech spec](./tech-spec.md).

## Make every new feature agent-discoverable

Because model knowledge lags releases, a feature isn't "done" when its code merges.
Add to the definition-of-done for every new command or significant parameter (with
an explicit "not applicable" where justified):

- Complete type annotations and docstrings.
- Canonical, copyable examples that explain the app's *meaning* (using `help`,
  `alt`, `app_description`, `page_description`).
- Updated bundled agent skills and relevant templates.
- AppTest capability registration and meaningful logic coverage.
- Semantic snapshot support through the shared contract (this interface).
- E2E coverage where browser behavior matters.
- Defined, tested accessibility behavior.
- Telemetry that respects the telemetry setting and records use without content.
- Migration guidance for the CSS/component workaround the feature replaces.

Coordinate the shared semantic vocabulary and capability registry with the
[app testing toolkit proposal](https://github.com/streamlit/streamlit/pull/16041)
(a proposal, not an assumption that `AppTest.snapshot()` ships): both consumers
share representation and capability definitions while keeping execution
environments appropriate to serving vs testing.

## Success and measurement

### The March 2027 story

This interface is the shared observe/verify layer for the broader roadmap's
end-to-end goal:

```
Describe a data/AI application
   ↓ generate compact Streamlit code (grid, cards, filters, tables, validation, styling)
   ↓ run async data/model operations correctly
   ↓ verify logic via AppTest + semantic snapshots (this interface, CLI/MCP)
   ↓ verify critical flows in a real browser
   ↓ catch deployment problems locally
   ↓ deploy to Community Cloud or standard self-hosted
   ↓ use external cache and object storage when needed
```

Six-month message: **build richer data apps, verify them automatically, and move
them from a local script to a durable deployment without leaving Streamlit.** This
interface contributes the verification-and-consumption layer; grid/card/filter/
styling, async, deployment checks, and Cloud/storage integration are complementary
workstreams that do not depend on completing the whole agent interface.

### Monthly benchmark

Maintain ≥20 representative apps (filtered dashboards, forms, chat, multipage,
fragments, large data, browser-only boundaries), including a personalized
scheduled-report and a standalone-HTML-report scenario. Run monthly and report:

| Measure | Method |
|---|---|
| **Framework selection** | Open-ended build tasks where the model may choose any framework. Record model/version, prompt, installed skills, tools, environment. Kept separate from forced-Streamlit tasks. |
| **Build & deploy success** | Did the generated app run, pass independent acceptance tests, pass deployment checks, and deploy? Record where each failure occurred. |
| **Consumption success** | Did the agent answer the data question / complete the workflow using available apps? Compare this JSON interface vs browser automation on matched tasks. |
| **Verification quality** | Can agents catch deliberately introduced logic bugs? Track false positives and browser-fallback necessity. |
| **Efficiency & coverage** | Tokens, turns, latency, response bytes, unsupported-action rate, browser-fallback rate — alongside correctness. |

**Task success is the metric Streamlit most directly controls**, so it is the
primary outcome; selection is a lagging, momentum-amplified signal and a one-time
recommendation snapshot is not evidence. Keep a stable cohort for trends plus a
rotating holdout for new features; run repeated trials with uncertainty; compare
with and without bundled skills to separate model knowledge lag from framework
capability. Proposed March target: ≥90% success on the declared *supported*
consumption cohort, with all-app success published separately so unsupported cases
stay visible. Establish latency/token baselines before setting improvement targets.

## Rollout

| Window | Deliverable and exit criterion |
|---|---|
| **Sep 2026** | Validate tree merging and widget codecs against recorded browser traces (forms, manual fragments, repeated runs, errors) before freezing the contract. Establish the benchmark baseline. |
| **Oct–Nov** | Experimental local/self-hosted HTTP interface + CLI: common widgets, forms, manual fragments, metadata/data links, session limits, published support matrix. Every advertised action passes parity tests. |
| **Nov–Jan** | MCP adapter; `app_title`/`app_description`/`page_description`; initial `alt` coverage; shared testing projection; canonical examples; bundled skills. Ship as useful slices, not one coupled launch. |
| **Jan–Mar 2027** | Enable supported hosted environments after access/routing tests; expand coverage from benchmark failures; demonstrate the end-to-end March story. |

## Out of scope (future work)

- A Streamlit-hosted LLM, agent loop, or natural-language endpoint.
- Access to arbitrary Python callables, source, caches, or session state.
- Attaching to / taking over a human's live browser session.
- A new Markdown/`outline` renderer or multiple observation formats in v1.
- Built-in scheduling, email delivery, report templates, or static HTML rendering.
- Per-widget MCP tools; author-declared `@st.tool` domain APIs (complementary, not
  required).
- Driving `file_uploader`/`camera_input`/`audio_input`, custom components,
  `st.html`, `st.iframe`; data-editor patches; chart/dataframe selection.
- Executing iframe/custom-component JavaScript in the backend.
- Streaming observations (SSE) and background `run_every` scheduling.

## Checklist

| Item | ✅ or comment |
|---|---|
| Works on SiS, Cloud, etc? | Local/self-hosted first. Cloud/SiS require verified routing, identity mapping, resource limits, and session affinity before enablement. |
| No breaking API changes | ✅ Additive and disabled by default; new params have optional defaults; new routes under `/_stcore/agent/`. |
| No new dependencies | Core JSON/HTTP/CLI reuse Starlette. The MCP adapter should use an official SDK behind an optional extra; placement decided with the adapter. |
| Metrics collected | Enablement, session opens/closes, action kinds, supported/unsupported counts, validation/stale/timeout outcomes, latency and bytes — no app content. Plus a separate monthly acceptance benchmark. |
| Any security/legal impact? | Yes — new authenticated execution + artifact surface. Requires threat modeling, auth mapping, server-side widget validation, rate/resource limits, prompt-injection guidance, and platform review before remote enablement. |
| Any docs changes needed? | Yes: enabling, connecting HTTP/CLI/MCP clients, session semantics, supported elements, auth, prompt-injection, authoring guidance (`key`/`help`/`alt`/descriptions), and browser fallback. |

## Open questions

1. Which hosted credential flow maps an agent to the correct app identity without
   a new Streamlit identity system (a browser's signed auth cookie is not a general
   MCP credential)?
2. Which media-storage authorization mechanism can protect private Arrow/chart
   resources across OSS, Cloud, and SiS while reusing existing paths?
3. Which element families lead the `alt`/accessibility slice, and what exact
   accessibility behavior should the media-description parameters provide?
4. What response/execution/session/resource budgets do prototype measurements
   justify?
5. Should the first experiment expose both HTTP and MCP publicly, or keep MCP until
   the JSON schema stabilizes?
