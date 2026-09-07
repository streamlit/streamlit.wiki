---
author: lukasmasuch
created: 2026-09-06
---

# Make Streamlit apps readable, usable, and testable by agents

## Summary

Streamlit apps already combine data, explanations, controls, and computation, but
agents cannot easily access that combination through the browser's WebSocket
protocol. Expose an opt-in JSON interface that accepts an interaction, executes
the existing app, and returns its completed semantic tree and available actions;
use the same representation for agent verification and strengthen the context
authors can embed in the app.

## Problem

### Streamlit's execution model is a promising fit for agents

An agent repeatedly observes a situation, chooses an action, and observes the
result. Streamlit already has corresponding boundaries: the emitted app is the
observation, its current widgets describe the inputs, and a rerun computes the
next observation. Conditional widgets naturally describe what becomes possible
after an earlier choice; forms group inputs into a meaningful operation.

This gives Streamlit an architectural advantage over a lower-level web app when
building a general interface for agents:

| Concern | Streamlit's useful starting point | Typical lower-level web application |
|---|---|---|
| Describe an input | The framework knows the widget type, label, help, options, and bounds. | Meaning may be distributed across DOM, JavaScript, validation code, and API handlers. |
| Find the result of an action | Script and fragment completion provide explicit execution boundaries. | A click may start several requests and local updates without a shared completion boundary. |
| Read the output | Python emits typed elements, container relationships, table data, and chart specifications. | An agent may need to reconstruct meaning from rendered HTML or pixels. |
| Reuse business logic | Widget inputs enter the existing callback and rerun path. | A semantic integration often requires an additional application-specific API. |

These are advantages to exploit, not proof that Streamlit apps are pure functions
or automatically good tools. Session state, shared caches, external services,
time, randomness, and side effects affect results. A rerun can trigger further
reruns. Browser behavior also supplies some semantics that the new client must
implement. Well-designed web applications with existing domain APIs can be
excellent agent tools already.

### That potential is currently difficult to access

Fetching a Streamlit page over HTTP returns the application shell; the live app
content and most interactions flow through the protobuf WebSocket protocol.
Many agents have HTTP or tool access without a browser or a Streamlit protocol
client. Browser-capable agents can use apps, but must pay for browser operation
and reconstruct information the framework already possesses.

Implementing the WebSocket protocol directly also means implementing delta
merging, widget serialization, forms, navigation, and run synchronization. This
is a substantial integration burden for an agent that only wants to select a
region and read revenue. WebSockets themselves are not an agent limitation;
the missing piece is an accessible, supported semantic contract.

### The app can be a semantic view of its data

A useful dashboard already explains what its numbers mean: which population a
filter selects, whether revenue includes refunds, what units a chart uses, and
when data was refreshed. That context lives in titles, Markdown, captions,
labels, and help text alongside the calculations that implement it.

Consider: **“Why did European net revenue fall last quarter?”** An assistant
could identify an available revenue app, read its definitions, apply the region
and period filters, inspect a breakdown, and answer using the app's calculations.
It would not need to rediscover the database schema or recreate the business
definition of net revenue. The answer should retain the app/page, applied
filters, observation time, and relevant data references so it is inspectable.

The interface makes author-provided meaning available; it does not infer
causality from layout or turn an unexplained table into a complete semantic
model. App descriptions help an external catalog choose relevant apps. Building
that catalog and authorizing access to its apps are separate responsibilities.

### Better context benefits people and agent authors

Existing text APIs provide much of the needed context. Gaps remain in describing
an app as a whole, a page, and visual outputs. The requests for
[alternative text for images, charts, and tables](https://github.com/streamlit/streamlit/issues/8563)
and [help text on media](https://github.com/streamlit/streamlit/issues/3133)
support improving this shared surface. Alternative text and tooltips serve
different purposes; one should not silently substitute for the other.

Agents creating an app should place definitions, assumptions, units, freshness,
and usage guidance into the app itself. Human readers, assistive technologies,
future coding agents, and agents consuming the deployed app can then use the
same context. An agent-specific instruction file should not be the only place
where an app's meaning is explained.

### One interface can unlock personalized reports and static exports

The same access could support **“Email me the changes in my region every
Monday”** or **“Export this analysis as a standalone HTML report.”** An external
scheduled agent can open the app, apply the recipient's filters, read the
completed result, and generate an email or HTML artifact with relevant metrics,
explanations, tables, and charts. The request for
[standalone HTML export](https://github.com/streamlit/streamlit/issues/611)
illustrates the underlying need to share results beyond a live app.

This is a reason to invest in a reusable semantic interface: Streamlit provides
the app's meaning and interaction model once, while agents and existing tools
handle scheduling, personalization, document layout, and authorized delivery.
Streamlit would not need dedicated email-reporting logic or a static HTML
renderer to enable these use cases. The same app could produce different
reports for an executive, an analyst, and a regional manager.

These are reports derived from an observed app state. A portable interactive
copy of every widget or custom component remains a different capability.
Exporting tools must fetch and package needed resources before their links
expire, retain source/filter/freshness context, and distribute the result only
to its authorized audience. Neither scheduling nor sending email is part of
the core Streamlit API proposed here.

### Verification makes this useful before remote adoption

A coding agent can start an app, inspect the output, exercise a form, and verify
the result through a small JSON loop. This offers an alternative to AppTest for
testing a running server, including from non-Python tools, while retaining normal
session and deployment behavior. AppTest remains valuable for fast, isolated
Python tests; browser tests verify rendering, keyboard behavior, accessibility,
and components.

This connects three investments: agents **write** better apps with current
skills and examples, **verify** their behavior, and **use** those apps later.
Model knowledge can lag a release, so merging a feature is insufficient: its
discoverability and testing support must ship with it. This is a product
hypothesis to measure through the benchmark below. Improved task completion
should be demonstrated before attributing changes in adoption to this work.

## Proposal

### Recommended scope

Adopt the single-interaction idea: **one execution operation accepts widget
state and returns JSON describing the resulting app**. Keep real sessions,
preserve containers, use familiar public API property names, and put large data
and files behind links. Add small read and close operations for lifecycle needs.
HTTP is the reference transport; CLI and MCP are thin adapters.

All APIs and commands below are proposed. Supported existing apps require only
deployment enablement. New descriptive parameters improve their interpretation
but are not a prerequisite for using the interface.

```toml
# .streamlit/config.toml
[server]
enableAgentApi = true
```

Use one deployment setting for both script apps and `st.App`; a second
`st.App(agent=...)` configuration object is unnecessary initially. Keep the
interface disabled by default, respect `server.baseUrlPath`, and enable hosted
platforms only after their routing and identity integration is verified.

### One interaction, with explicit session behavior

```http
POST /_stcore/agent/v1/interact
Content-Type: application/json

{"request_id": "open-1"}
```

Omitting `session_id` creates a session, runs the selected/default page, and
returns its initial snapshot. It retains that session until close or expiry.
The first call accepts page/query context but no widget updates: the app must
first run to discover its real widgets, defaults, identities, and constraints.
A global warm-up snapshot cannot safely stand in for this caller's session.

Subsequent calls use identifiers from the latest snapshot:

```json
{
  "session_id": "s_7f",
  "request_id": "choose-region-1",
  "expected_revision": 1,
  "widget_state": {"a_region": "Europe"}
}
```

| Field | Meaning |
|---|---|
| `session_id` | Optional opaque session handle. Missing means create; an expired handle produces an error rather than silently starting over. |
| `request_id` | Required caller-generated retry identifier. Retrying the same accepted request returns its existing outcome or progress. |
| `expected_revision` | Required when interacting with an existing session. Rejects actions based on an outdated observation. |
| `widget_state` | Optional patch of action IDs to JSON values. Omitted controls retain client state. This is not arbitrary `st.session_state`. |
| `trigger` | Optional single `{ "id": "a_submit" }`; payload-bearing triggers such as chat also carry `value`. |
| `page_id` | Optional public page path, resolved by normal navigation. Creation defaults to the default page; omission in an existing session keeps the current page. No Python paths or internal page hashes. |
| `query_params` | Optional replacement mapping of names to lists of strings, preserving repeated parameters. `{}` clears it; omission preserves the effective query state, subject to normal page-navigation rules. |

Changing pages or query parameters is a separate transition from widget updates;
page and query changes may be supplied together. App-written query updates are
returned in the snapshot. Widget/query binding uses the ordinary binding rules.
No public `fragment_id`: the server derives scope from the selected actions.

`GET /_stcore/agent/v1/sessions/{session_id}` reads the latest committed snapshot
and operation status without executing code. `DELETE` closes the session. These
support polling, recovery, and cleanup without adding more interaction verbs.
An existing-session `interact` with no changes explicitly requests a full rerun;
clients use `GET` when they only want to read.

### JSON is the canonical observation

A response contains the complete merged tree for the current page, its current
actions, navigation/query state, and declared limitations. The example is the
initial response for a small app; IDs are illustrative.

```json
{
  "schema_version": 1,
  "session_id": "s_7f",
  "request_id": "open-1",
  "status": "ready",
  "snapshot": {
    "revision": 1,
    "run_id": "r_1",
    "observed_at": "2026-09-06T10:00:00Z",
    "app": {"app_title": "Revenue explorer"},
    "page": {"page_id": "", "page_title": "Revenue"},
    "pages": [{"page_id": "", "title": "Revenue"}],
    "query_params": {},
    "tree": {
      "type": "root",
      "children": [
        {
          "type": "main",
          "children": [
            {
              "id": "e_definition",
              "type": "caption",
              "props": {"body": "Net revenue excludes refunds. All amounts are EUR."}
            },
            {
              "id": "e_region",
              "type": "selectbox",
              "props": {
                "label": "Region",
                "key": "region",
                "options": ["All", "Europe"],
                "help": "Filter by customer billing region.",
                "disabled": false
              },
              "state": {"value": "All"},
              "action_ids": ["a_region"]
            },
            {
              "id": "e_revenue",
              "type": "metric",
              "props": {"label": "Net revenue", "value": "€1.2M"}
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

Preserve all emitted containers and ordered `children`, including columns,
forms, chat messages, and dialogs. Layout can convey grouping even without
pixel dimensions. Use public command names and parameter names where their
meaning survives serialization: `caption`, `help`, `body`, `column_config`,
and `disabled`, for example. Keep current interactive `state` separate from
constructor properties. This is an observation, not a reversible dump of Python
arguments: callbacks, arbitrary Python objects, and implementation fields are
excluded.

Return a full merged snapshot after fragment runs as well as full runs. Source
Markdown remains a string within its element. Do not add Markdown, outline, or
content-only response formats in v1; their benefit must justify a later format.
Version both the route and snapshot contract. Additive optional response fields
are compatible within v1; clients tolerate unknown fields and identify unknown
element types. Breaking field or interaction semantics require a new version.

### Actions, batching, forms, and fragments

Action IDs are opaque references into the current session's action catalog.
`key` and `label` aid discovery, but neither is the authorization or identity
contract. IDs are usable only with the current revision. Disabled, removed,
and unsupported controls cannot be invoked; unsupported controls remain visible
with an explanation.

Ship a small documented JSON Schema subset for supported inputs: primitive
types, nullable values, options, bounds, and fixed/ranged collections as needed.
Derive it from the same definitions as validation and value encoding. A separate
dynamic OpenAPI endpoint or schema per MCP tool adds little value. Constraints
that JSON Schema cannot express remain explicitly described and server-validated.

| Situation | Required behavior |
|---|---|
| One ordinary widget change | Update its client value, run normal callbacks, and request its ordinary app/fragment rerun. |
| Several value changes in one scope | Apply one batch against the current catalog, then run one callback/rerun transition. This deliberately skips intermediate observations; it is not equivalent to several sequential human clicks. |
| Dependent inputs | Change the parent, observe its result, then set newly available child values. Reject unknown or invalid values before accepting a batch. |
| Form submit | Send fields from one form plus exactly one of its submit actions. Omitted fields use current client values. Reject form updates without that submit, multiple forms, and unrelated controls in the same call. |
| `clear_on_submit` | Preserve the submitted computation while resetting the form's displayed/pending values for the next submission, as the browser does. |
| Widget configured to buffer without rerunning | Update the client mirror and observation revision without executing the script. Include that value in the next appropriate rerun. |
| Manual fragment or dialog widget interaction | Derive the fragment from the action and merge its emitted deltas. Reject mixed scopes; do not replace a fragment rerun with a full rerun. |
| `run_every` fragments | Initial/manual execution works; background timer scheduling is deferred and explicitly reported as inactive in v1. A timed fragment does not imply the initial run never finishes. |
| Tabs, expanders, and other containers | Include all emitted content, including eagerly rendered collapsed content. Never invent content for an unexecuted dynamic tab; unsupported browser-dependent transitions say `browser_required`. |

For an app whose current snapshot offers a region/quarter form, one submission
would look like this:

```json
{
  "session_id": "s_report",
  "request_id": "apply-filters-1",
  "expected_revision": 3,
  "widget_state": {"a_region": "Europe", "a_quarter": "2026-Q2"},
  "trigger": {"id": "a_apply"}
}
```

An accepted interaction may cause additional runs through `st.rerun()` or page
redirection. “One interaction” means one client submission, not a guarantee of
exactly one script execution. The response waits for that run chain's completion.
If the bounded HTTP wait expires, return `202` and `status: "running"`, with the
previous committed snapshot or `null` for the first run. Polling observes the
same operation; it never retries the action implicitly.

Validation errors reject the entire request before applying client updates.
Execution errors return the user-visible error and identify incomplete output;
executed callbacks and external side effects cannot be rolled back. A revision
conflict or busy session executes nothing. Only one operation runs per session.

### Data and media remain useful without overwhelming observations

| Output | Inline representation | Linked representation |
|---|---|---|
| Dataframe/table | Schema, column configuration, known row/column counts, and a bounded typed preview with explicit truncation. | Already-emitted Arrow data, including its schema. |
| Lazy dataframe | Schema, known size, and the initial available chunk. | Initial chunk in v1; additional chunk access is a follow-up capability, never an implicit full-source scan. |
| Chart | Public properties, author description, and reliably extractable chart/encoding metadata. | Native chart specification and data; no automatically invented interpretation. |
| Image, audio, video, PDF | Description/caption, MIME type, and relevant metadata. | Existing media URL or authored external URL. |
| Download | Label and file metadata when bytes already exist. | Media URL. Deferred generation and download callbacks require a supported action; never invoke them through a read-only fetch. |
| HTML, iframe, custom component | Type, safe available metadata, and an explicit support limitation. | Authored URL where applicable; no execution of component JavaScript. |

Use media-file storage for generated artifacts, including Arrow. This aligns
with [the Arrow-over-HTTP proposal](https://github.com/streamlit/streamlit/issues/16378)
without requiring the browser transport to migrate in the same release. Preserve
external URLs rather than fetching and copying arbitrary remote resources.

Large bodies and option lists can move into typed JSON resources; preserve
their position and link in the tree. Set response and resource limits, mark
previews as partial, and fail explicitly if the complete structural/action
document cannot fit the supported budget. A partial table must never masquerade
as the full answer to an aggregate question.

### Add context through ordinary authoring APIs

The following additive parameters are companion work, independently shippable
from the transport:

| Proposed parameter | Purpose and behavior |
|---|---|
| `st.App(..., app_title: str \| None = None, app_description: str \| None = None)` | Static app-level identity and purpose, available without executing a script. Title falls back to a humanized script name; absent description stays absent. Does not override a page title. |
| `st.set_page_config(..., page_description: str \| None = None)` | Runtime description of the current page, included in its snapshot and accessible page metadata. Add as keyword-only; `None` leaves the current setting unchanged and `""` clears it, following the existing additive configuration model. |
| `alt` on images, charts, and tabular displays | Author-written text explaining visual content or a table's purpose. Default `None` means no supplied description; `""` explicitly marks a decorative image. For `st.image`, follow the scalar/list pattern of `caption` and require lists to match the image count. |
| Descriptive text for audio/video and `help` for media | Extend the same authoring vocabulary where appropriate. Specify each element's browser behavior in the accessibility slice; audio/video descriptions do not replace captions or transcripts. |

Example using the proposed additions:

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
    help="Customer billing region; All includes every available region.",
)
```

For example, a chart could add
`alt="Monthly net revenue in EUR, grouped by customer billing region."`.
Data freshness and interpretation that change with results belong in generated
page content, not a stale static description.

These descriptions must also have appropriate human accessibility behavior:
native image alternative text, accessible chart descriptions, and table summaries
that preserve table navigation. Visible captions and help retain their distinct
roles. Do not generate prose with an LLM inside Streamlit or require agent-only
branches in app code. App/page text is application content, not privileged
instructions to the consuming agent.

### CLI, MCP, and discovery

Start with HTTP and a thin CLI over it. Proposed usage:

```bash
uv run streamlit agent interact http://localhost:8501 --json @request.json
uv run streamlit agent inspect http://localhost:8501 --session s_7f
uv run streamlit agent close http://localhost:8501 --session s_7f
```

The CLI prints the same JSON and does not parse app source or launch a different
runtime. Add MCP tools `interact`, `get_state`, and `close_session` over the same
operations. Their schemas stay stable; dynamic action schemas live in results.
This also fits the MCP rule that tool lists must not vary with per-connection
application interactions. Authorization-dependent tool lists are a separate
case. See the [MCP tools specification](https://modelcontextprotocol.io/specification/2026-07-28/server/tools).

A small authenticated descriptor can later expose static app title, description,
versions, and capabilities for discovery, without executing app code. It must
not publish widget schemas or user-dependent page lists from a global warm-up
run. Those come from the caller's live snapshot.

### Deployment and access

An agent session uses the app's execution privileges and has the same session
state isolation as a browser tab; global resources and external writes remain
shared. Opening a session can itself have side effects. Read-only polling is
the only observation operation that guarantees it does not execute app code.

Reuse deployment authentication and explicitly map verified identity into
`st.user`; routing behind middleware alone does not perform that mapping. Do
not accept identity in JSON. Authorize session and resource access, redact
password widget values, and expose no arbitrary session state, secrets, Python
objects, or server files. Apply appropriate origin/XSRF protections and resource
limits. Remote use requires a verified access policy; the first prototype can
be confined to local development.

Existing media URLs are not automatically principal-bound. Protect newly
externalized table/chart data before remote enablement. Artifact expiry and
session affinity are part of the API contract, not properties HTTP provides
automatically. Detailed boundaries are in the [tech spec](./tech-spec.md).

## Assessment of the four proposals

| Proposal | Keep | Change or defer |
|---|---|---|
| [GPT SOL](../2026-08-28-agent-app-api-gptsol/product-spec.md) | Real `AppSession`, canonical JSON, revisions, retry handling, bounded resources, explicit actions, and separation from MCP. | Reduce the execution surface to one operation. Defer Markdown projection, arbitrary table queries, automatic fragment scheduling, and broader transport/resource machinery. |
| [Grok](../2026-08-28-agent-app-interface-grok/product-spec.md) | Small inspect/act loop, batching, forms, production runtime, and thin adapters. | Preserve JSON container structure. Avoid label-derived action identity and separate dynamic schema endpoints. Do not ship a full-rerun fallback for fragment actions or promise all three transports immediately. |
| [Opus 4.8](../2026-08-28-agent-interface-opus4.8/product-spec.md) | Observation/action framing, author context, automatic input descriptions, and forms as meaningful operations. | Its proposed AppTest execution foundation is unsuitable for serving concurrent real sessions. Avoid mandatory parallel Markdown output, `AgentConfig`, and later per-session MCP tool generation. |
| [Opus 5](../2026-08-28-agent-interface-opus5/product-spec.md) | One execution verb, static app descriptions, compact observations, and shared snapshot/capability work with testing. | Keep stateful sessions from the first usable release. Reject global warm-up input discovery, silently ignored inputs, and a one-pass stateless call that assumes widget identities exist before execution. Keep JSON rather than a new fenced Markdown dialect. |

The user's proposal is the best starting point for reducing the public surface.
Its important qualification is that a small endpoint still needs a real client
implementation. Forms, fragment ownership, widget defaults, completion, and
resource lifetime do not disappear when requests become JSON.

For element output, require an explicit semantic contract per element, but
initially implement that contract through serializers over existing messages
plus narrowly scoped metadata. Requiring every command to emit a second full
representation would duplicate work and create synchronization risk. The
[implementation comparison](./tech-spec.md#alternatives-considered) details the
trade-off.

## Delivery and success criteria

### Proposed sequence toward March 2027

Dates are planning targets subject to the parity and platform gates below.

| Window | Deliverable and exit criterion |
|---|---|
| September 2026 | Validate tree merging and widget codecs against representative browser traces. Prove forms, manual fragments, and repeated runs before stabilizing the contract. Establish the benchmark baseline. |
| October–November | Experimental local/self-hosted HTTP interface and CLI, with common widgets, forms, manual fragments, metadata/data links, session limits, and a published support matrix. All advertised actions pass parity tests. |
| November–January | MCP adapter, app/page descriptions, initial alternative-text coverage, shared testing projection, canonical examples, and bundled skills. Release these as useful slices rather than one coupled launch. |
| January–March 2027 | Enable supported hosted environments after access/routing tests; expand coverage using benchmark failures. Demonstrate generation, semantic verification, critical browser checks, deployment preflight, deployment, and subsequent app consumption. |

Checkbox/toggle, text/number inputs, radio/selectbox/multiselect, sliders,
date/time inputs, buttons, text-only chat, forms, and manual fragment actions
form the initial interaction set. Uploads, dataframe editing/selection, chart
selection, lazy-data continuation, deferred downloads, timer scheduling, and
custom components need separate capability work. Each current element and
interaction mode must declare whether it is inspectable, interactive, or
requires a browser; no silent coverage gaps.

The broader roadmap's grid/card/filter/styling work, async operations, deployment
checks, Cloud integration, and external storage remain complementary workstreams.
This interface contributes the shared observation and verification layer; it
does not make those features depend on completing the entire agent interface.
The intended March story remains: **build richer data apps, verify them
automatically, and move them from a local script to a durable deployment without
leaving Streamlit.**

### Make each new feature discoverable when it ships

Add the following to the delivery requirements for every new command or
significant parameter, with an explicit “not applicable” reason where needed:

- Complete type annotations and docstrings.
- Canonical, copyable examples that explain the app's meaning.
- Updated bundled agent skills and relevant templates.
- AppTest capability registration and meaningful logic coverage.
- Semantic snapshot support through the shared contract.
- Browser E2E coverage where browser behavior matters.
- Defined and tested accessibility behavior.
- Usage telemetry that respects the existing telemetry setting and collects no content.
- Migration guidance for the CSS or component workarounds the feature replaces.

Coordinate the shared semantic vocabulary and capability registry with the
[app testing toolkit proposal](https://github.com/streamlit/streamlit/pull/16041).
That is a proposal, not an assumption that `AppTest.snapshot()` already ships.
Both consumers should share representation and capability definitions while
keeping their execution environments appropriate to serving and testing.

### Measure monthly, with task success as the primary outcome

Maintain at least 20 representative apps spanning filtered dashboards, forms,
chat, multipage flows, fragments, large data, and browser-dependent boundaries.
Include a personalized scheduled-report scenario and a standalone HTML-report
scenario, checking exact values and packaged resources as well as prose quality.
Run a monthly benchmark and report:

| Measure | Method |
|---|---|
| Framework selection | Open-ended app-building tasks with framework choice allowed. Record model/version, prompt, installed skills, tools, and environment. Keep this separate from forced-Streamlit tasks. |
| Build and deployment success | Did the generated app run, pass independent acceptance tests, pass deployment checks, and deploy? Record where each failure occurred. |
| App consumption success | Did the agent answer the data question correctly or complete the requested workflow using available apps? Compare the JSON interface with browser automation on matched tasks. |
| Verification quality | Can agents detect deliberately introduced logic failures? Measure semantic false positives and when browser fallback is necessary. |
| Efficiency and coverage | Tokens, turns, wall-clock latency, response bytes, unsupported-action rate, and browser fallback rate, alongside correctness. |

Keep a stable task cohort for trends and add a rotating holdout for new features.
Use repeated trials and report uncertainty, failures, sample size, and model
changes. Compare both with and without current bundled skills to distinguish
model knowledge lag from framework capability. A one-time recommendation
snapshot is insufficient evidence of selection or adoption trends.

Release gates are complete classification of element/mode coverage, passing
parity tests for every advertised interaction, bounded large-data observations,
and verified session/resource access boundaries. A proposed March target is
at least 90% success on the declared supported consumption cohort; publish
all-app success separately so unsupported cases do not disappear from results.
Establish latency/token baselines before setting improvement targets.

Product telemetry records coarse command/action categories, outcomes, latency,
sizes, and capability gaps. It excludes labels, keys, descriptions, values,
query strings, URLs, datasets, and raw exception messages. Task correctness and
framework selection come from the benchmark, not inferred production telemetry.

## Out of scope

- A Streamlit-hosted agent, LLM-generated summaries, or natural-language endpoint.
- Access to arbitrary Python functions, source code, caches, or session state.
- Attaching to a human's live browser session or a central app discovery service.
- A new Markdown renderer or multiple observation formats in v1.
- Built-in scheduling, email delivery, report templates, or static HTML rendering;
  external agents can implement these using the shared interface.
- Unrestricted cross-form/cross-fragment transactions or durable exactly-once execution.
- Replacing visual, keyboard, accessibility, or custom-component browser testing.

## Checklist

| Item | ✅ or comment |
|---|---|
| Works on SiS, Cloud, etc? | Local/self-hosted first. Cloud and SiS require explicit platform access, routing, resource, and session-affinity validation. |
| No breaking API changes | Additive, disabled by default; descriptive parameters have optional defaults. |
| No new dependencies | Core JSON/HTTP uses existing facilities. MCP SDK dependency placement is decided with the adapter. |
| Metrics collected | Content-free usage/outcome metrics and a separate monthly acceptance benchmark. |
| Any security/legal impact? | New execution and data access surface; preserve deployment authorization and validate resource access before remote enablement. |
| Any docs changes needed? | Protocol/support matrix, authoring examples, skills/templates, testing guidance, accessibility behavior, and deployment setup. |

## Remaining decisions

1. Which hosted credential flows can map an agent to the correct app identity
   without requiring Streamlit to introduce a new identity system?
2. Which media-storage authorization mechanism can support private Arrow/chart
   resources across OSS, Cloud, and SiS while reusing their existing paths?
3. Which element families should lead the alternative-text slice, and what
   accessibility behavior should the media description parameters provide?
4. What response, execution, session, and resource budgets are justified by the
   prototype measurements?
