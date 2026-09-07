---
author: lukasmasuch
created: 2026-08-28
---

# Agent interface for Streamlit apps ("talk to your app")

## Summary

Streamlit apps can only be consumed through a browser today, so an AI agent that wants to
use one has to drive a real browser and read pixels or private DOM. This spec proposes a
first-party, opt-in **agent interface**: a headless HTTP surface (plus an optional MCP
adapter) that lets an agent read a Streamlit app's current output as a compact Markdown
document and drive it by assigning values to the app's named inputs — no browser, no DOM,
no second app to build.

The core observation is that **Streamlit already sends everything an agent needs.** Every
widget delta carries its label, `key`, options, bounds, and disabled state; every display
delta carries its content. The browser is a lossy renderer of an already-semantic stream.
Agents need a different renderer of the same stream, not a different app.

## Problem

### Agents cannot use Streamlit apps

Streamlit's public interface is a React app. An agent that needs something from a
Streamlit app has three bad options:

1. **Drive a browser** (e.g. [Playwright MCP](https://playwright.dev/mcp/introduction)).
   Requires a browser install and a rendered page per turn, cannot complete Streamlit's
   cookie-based OIDC login flow, and depends on Streamlit's DOM and `st*` test IDs — which
   are explicitly *not* a compatibility contract (see the
   [app testing toolkit spec](https://github.com/streamlit/streamlit/pull/16041)). It also
   pays for a large generic tool surface on every model call: Playwright MCP exposes 40+
   tools, whose schemas are re-sent with each request whether or not the agent uses them.
2. **Build a parallel API.** `st.App(routes=...)` lets authors mount custom HTTP or MCP
   endpoints, and this is how [#11333](https://github.com/streamlit/streamlit/issues/11333)
   was closed. It works, but the agent then talks to a *second* app that the author has to
   write, document, secure, and keep in sync with the UI. The app's own logic, filters, and
   state remain unreachable.
3. **Give up** and re-implement the analysis in the agent.

None of these make an *existing* app agent-consumable, which is the interesting case:
organizations already have thousands of internal Streamlit dashboards and chat apps that
encode exactly the knowledge an agent is asked about.

### Evidence

| Source | Signal |
|---|---|
| [#11333](https://github.com/streamlit/streamlit/issues/11333) — MCP server for Streamlit | 8 👍; closed with a "mount your own MCP server" answer |
| [#1135](https://github.com/streamlit/streamlit/issues/1135), [#439](https://github.com/streamlit/streamlit/issues/439) | Long-standing "call my app programmatically" requests |
| [#13635](https://github.com/streamlit/streamlit/issues/13635) | Agents acting on the Streamlit ecosystem (deploying apps) — the authoring half of the same expectation |
| [VISION.md](https://github.com/streamlit/streamlit/pull/14255) | "Be agent-native: make Streamlit a top target for AI-generated, AI-maintained apps." |
| [App testing toolkit spec](https://github.com/streamlit/streamlit/pull/16041) | Already proposes a semantic text snapshot "as a low-token observation format for AI agents" |
| [AI legibility spec](https://github.com/streamlit/streamlit/pull/13579) (closed) | Tried to solve this at the DOM layer; asked "should there be an API for AI tools to request a source map?" |

Note the direction of the VISION.md mandate: it is about apps being *authored* by agents.
This spec extends it to apps being *consumed* by agents, which is the half nobody owns.

### Use cases

1. **Talk to your app.** An internal support app built with `st.chat_input` becomes
   callable by another agent, a Slack bot, or Claude — the app's retrieval, prompts, and
   guardrails are reused rather than reimplemented.
2. **Read the dashboard.** "What was Q3 revenue in Japan?" is answered by the dashboard
   that already computes it, at the current numbers, with the app's own access controls.
3. **Run a parameterized report.** Set the filters, get the result: a Streamlit app
   becomes a callable tool whose parameters are the widgets its author already wrote.
4. **Publish an app as a tool.** An author exposes a deployed app to Claude, ChatGPT, or
   Cursor without writing an MCP server.
5. **Agent self-verification.** An agent that just edited an app checks the rendered
   result cheaply. (Overlaps with app testing — see [Relationship to app testing](#relationship-to-app-testing).)

## Goals

- Make an **existing, unmodified** app usable by an agent. Zero code changes for the
  common case; `key=` improves the experience but is not required.
- One low-token observation per turn, with the app's content and its available inputs in
  one document that preserves reading order.
- A tiny, stable tool surface: an agent should not need to learn 25 verbs to use an app.
- Full-fidelity execution: the agent sees what a browser session would see, including
  fragments, dialogs, forms, and multipage navigation.
- Secure by default: off unless explicitly enabled, with an explicit auth story and
  documented prompt-injection risk.
- Reuse Streamlit's existing vocabulary (`key`, `label`, element types, pages) rather than
  inventing an agent-only naming scheme.

## Non-goals

- Reproducing rendering, CSS, layout, animation, or custom-component JavaScript. Anything
  that only exists in the browser stays in the browser.
- Replacing browser automation for testing. Playwright remains the source of truth for
  user-visible behavior.
- Making Streamlit an agent framework, an LLM gateway, or an MCP client.
- Turning every app into a good tool automatically. A confusing app makes a confusing
  tool; this spec makes apps *reachable*, not *well-designed*.
- Shipping our own agent authorization scheme. Auth composes with `st.App` middleware.

## Key framing: an app is a function of its inputs

Streamlit's execution model is already a pure-ish function: given a set of widget values,
the script runs top to bottom and produces a document. Everything an agent wants to do
reduces to **assign values to named inputs, run, read the result**:

| User action in the browser | Agent action |
|---|---|
| Pick "Japan" in a selectbox | `inputs={"country": "Japan"}` |
| Click "Refresh" | `inputs={"refresh": true}` |
| Type a chat message | `inputs={"chat": "how did APAC do?"}` |
| Switch to the Reports page | `page="Reports"` |

There is exactly one verb. This is not a simplification of Streamlit's model — it *is*
Streamlit's model (`WidgetStates` → rerun → deltas), which is why the surface can stay
this small while remaining general.

## Proposal

### Overview

Four pieces, each independently useful:

| # | Piece | What it is |
|---|---|---|
| 1 | **App document** | A compact Markdown rendering of an app's current output, including its available inputs |
| 2 | **Agent HTTP API** | `GET /_stcore/agent/app` (manifest) and `POST /_stcore/agent/query` (observe + act) |
| 3 | **MCP adapter** | Two MCP tools over the same API, so any MCP client can use the app |
| 4 | **`st.context.client`** | Lets an app notice it is being read by an agent and adapt |

Enabling it is one setting, off by default:

```python
import streamlit as st

app = st.App("dashboard.py", agent_interface=True)
```

```toml
# .streamlit/config.toml
[server]
enableAgentInterface = true
```

### 1. The app document

One artifact serves both "read the app" and "act on the app", because position carries
meaning: an agent needs to know that the selectbox sits *above* the chart it filters.

Content renders as ordinary Markdown. Anything that is not text renders as a fenced block
with a `st:` info string, which keeps the document valid Markdown (a human or a Markdown
viewer sees a labeled code block) while staying unambiguous to parse and cheap to strip.

````markdown
# Sales Dashboard
page: Overview (of Overview, Reports, Settings) · status: ready

## Filters

```st:inputs
selectbox   key=country  label="Country"    value="Japan"  options=["Japan", "United States", "Germany"]
date_input  key=range    label="Date range" value=["2026-01-01", "2026-06-30"]
button      key=refresh  label="Refresh data"
```

## Revenue

Revenue grew **12%** year over year, driven by APAC.

```st:metric
label="Revenue"  value="¥12.4M"  delta="+12%"
```

```st:chart key=revenue-chart type=vega-lite
mark=line  x=month (temporal)  y=revenue (quantitative)  color=region (nominal)
series=["APAC", "EMEA", "AMER"]  points=72  x-range=2026-01..2026-06  y-range=0.8M..2.4M
spec=/_stcore/agent/resource/ab12cd
```

```st:dataframe key=top-accounts
columns=[account (str), region (str), revenue (int)]  rows=1240  showing=5
| account | region | revenue |
| ------- | ------ | ------- |
| Acme    | APAC   |  412000 |
| Globex  | APAC   |  388000 |
data=/_stcore/agent/resource/ef34gh
```
````

Design decisions worth reviewing:

- **Contiguous widgets collapse into one `st:inputs` block.** This preserves their
  position relative to the surrounding prose while avoiding one fence per widget.
- **Charts are summarized, not dumped.** A Vega-Lite or Plotly spec with inline data can
  be hundreds of kilobytes. The document gives the chart's *meaning* (mark, encodings,
  series, ranges) plus a resource URL for the full spec and the underlying data.
  `st.mermaid_chart` is the happy exception — it already emits a Markdown ` ```mermaid `
  fence, so it passes through untouched and renders in any Markdown viewer.
- **Dataframes give schema, shape, and a head.** Full data is a resource fetch. This
  reuses the existing lazy-dataframe machinery rather than inventing a second path.
- **Unlabeled layout containers are flattened.** Columns and flex containers rarely change
  an agent's understanding and cost tokens; labeled or `key`ed containers (expander, tab,
  chat message, dialog, sidebar, form) are kept and annotated.
- **Collapsed content is included.** An expander's children exist in the protocol whether
  or not a human has clicked it. Hiding them would be a browser fiction.

Two other views are available for cost control, both derived from the same renderer:

| `format` | Contents | Use |
|---|---|---|
| `markdown` (default) | The document above | Reading and acting |
| `content` | Same, with `st:inputs` blocks stripped | Read-only consumption, crawlers, RAG |
| `outline` | Indented type/label/key tree, no content | Cheap orientation in a large app |

The `outline` view is intentionally the same format as `AppTest.snapshot()` (see
[Relationship to app testing](#relationship-to-app-testing)).

Markdown is not the only defensible choice here; a pure-JSON tree and a
Playwright-style indented tree were both considered and are weighed in
[`tech-spec.md`](./tech-spec.md#return-json-instead-of-markdown).

### 2. The agent HTTP API

**`GET /_stcore/agent/app`** — a manifest describing the app, for tool discovery and
caching. This is available *before* any script has run for the caller.

```jsonc
{
  "name": "Sales Dashboard",
  "description": "Revenue and pipeline metrics by region, refreshed nightly.",
  "pages": [{ "title": "Overview", "path": "/" }, { "title": "Reports", "path": "/reports" }],
  "inputs": [
    { "name": "country", "type": "selectbox", "label": "Country",
      "schema": { "type": "string", "enum": ["Japan", "United States", "Germany"] } },
    { "name": "refresh", "type": "button", "label": "Refresh data",
      "schema": { "type": "boolean" }, "destructive": false }
  ],
  "inputs_are_complete": false,
  "streamlit_version": "1.63.0",
  "document_format_version": 1
}
```

`name` and `description` come from new optional `st.App` parameters:

```python
app = st.App(
    "dashboard.py",
    agent_interface=True,
    name="Sales Dashboard",
    description="Revenue and pipeline metrics by region, refreshed nightly.",
)
```

They deliberately do *not* come from `st.set_page_config`. A manifest — and an MCP
`tools/list` response — must be answerable before any script has run, and
`set_page_config` only executes mid-script. `st.App` is where static, server-level metadata
belongs. Without them, `name` falls back to the script filename and `description` is
omitted, which produces a working but poorly-described tool. Docs should treat writing a
`description` as the single highest-leverage thing an author does for agent consumers.

`inputs` is derived from a cached warm-up run in the app's default state, and
`inputs_are_complete: false` says so honestly: an app with conditional widgets has inputs
that only appear after another input is set. **The observation, not the manifest, is
authoritative** about what is currently settable.

**`POST /_stcore/agent/query`** — the single action. Assign inputs, run, observe.

```jsonc
// → request
{
  "inputs": { "country": "Japan" },
  "page": "Overview",              // optional
  "session": "ags_7f3a…",          // optional; omit for a one-shot stateless call
  "format": "markdown"             // optional
}

// ← response
{
  "session": "ags_7f3a…",
  "page": "Overview",
  "status": "ready",               // ready | running | error | stopped
  "document": "# Sales Dashboard\n…",
  "inputs": [ /* currently settable inputs, same shape as the manifest */ ],
  "events": [
    { "type": "toast", "body": "Data refreshed" },
    { "type": "exception", "body": "KeyError: 'region'" }
  ],
  "unset": ["region"]              // requested names that no longer exist
}
```

Behavior:

- **Stateless by default.** With no `session`, the call creates a session, applies the
  inputs, runs once, returns, and discards the session. This is the cheapest and safest
  mode, works behind a load balancer without sticky sessions, and covers most read-and-
  filter use cases in one round trip.
- **Stateful when a handle is passed.** Multi-step flows (chat, wizards, anything using
  `st.session_state` or a login step) reuse a session. Handles are opaque and expire after
  an idle timeout.
- **Unknown input names are reported, not fatal.** A conditional widget may not exist yet;
  `unset` tells the agent instead of failing the call.
- **Rejected interactions raise.** Setting a disabled widget or an out-of-range value
  fails with an actionable error, matching the server-side enforcement a browser session
  already gets.
- **Forms work in one call.** Assigning the form's widgets and its submit button together
  (`{"threshold": 0.8, "apply": true}`) is the agent equivalent of filling a form and
  clicking submit, and produces one rerun.
- **Chat requires session mode.** `st.chat_input` is a trigger widget whose value clears
  after the run, and the conversation history lives in `st.session_state`. A stateless call
  can send one message but cannot hold a conversation.
- **Apps that never settle return early.** A `run_every` fragment or an `st.rerun()` loop
  never reaches a quiet state, so the call returns the current document with
  `status: "running"` after `agentRunTimeout` rather than erroring.

### Input naming

An input's name is, in priority order:

1. the widget's `key`, when the author set one — stable, explicit, already the identity
   primitive across Streamlit;
2. a slug derived from the widget's `label` (`"Date range"` → `range`), marked as
   `derived: true` in the manifest so an agent knows it can move if the label changes;
3. an observation-scoped `ref` (`e7`) for widgets with neither, valid only against the
   observation that produced it.

Documentation should tell authors that `key=` is what makes an app a good tool. This is
the same guidance the app testing spec gives, for the same reason, which is a point in
favor of both.

### Example: an agent answering a question

An agent is asked "how did APAC revenue trend in H1?" against a deployed dashboard:

1. `GET /_stcore/agent/app` — reads the manifest, learns the app covers revenue by region
   and that `country` is a `selectbox`. Cached; not repeated on later questions.
2. `POST /_stcore/agent/query` with `{"inputs": {"country": "Japan"}}` — gets back the
   document shown above. The `st:chart` summary (`series`, `points`, `x-range`, `y-range`)
   plus the `st:metric` block already answer the shape of the question.
3. Optionally `GET /_stcore/agent/resource/ab12cd` — fetches the full Vega-Lite spec for
   exact monthly values.

One or two round trips, no browser, and the app's own filtering logic and access controls
did the work. Over MCP this is one `describe_app` call (cached) plus one `query_app` call.

### 3. MCP adapter

The MCP adapter exposes exactly **two tools**, mirroring the HTTP surface:

| Tool | Annotations | Maps to |
|---|---|---|
| `describe_app` | `readOnlyHint: true` | `GET /_stcore/agent/app` |
| `query_app` | — | `POST /_stcore/agent/query` |

```jsonc
{ "mcpServers": { "sales-dashboard": { "url": "https://dashboard.example.com/_stcore/agent/mcp" } } }
```

Two tools with small schemas is a deliberate contrast with the 40+ generic tools a
browser-automation server carries. Since tool schemas are re-sent on every model call, a
small, app-specific surface is a recurring saving, not a one-time one.

> [!IMPORTANT]
> The obvious design — generate one MCP tool per widget in the current session — is not
> permitted by the MCP specification. `tools/list` "**MUST NOT** vary per-connection or as
> a side effect of other requests on the connection"
> ([2026-07-28](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)).
> A per-session, widget-derived tool list violates both clauses. The spec's own guidance
> for this situation is the **stateful tools** pattern: return an opaque handle from a
> creation call and accept it as an argument later — which is precisely the `session`
> field above. So the dynamism lives in the *tool result*, not the *tool list*. This is
> also what makes the two-tool design compatible with client-side tool caching.

### 4. Letting apps notice agents

An app that knows an agent is reading it can do better: skip an expensive map, emit the
number as text next to the chart, or shorten a walkthrough.

```python
if st.context.client == "agent":
    st.dataframe(df)  # tabular, cheap to read
else:
    st.map(df)
```

`st.context.client` returns `"browser"`, `"agent"`, or `None` when unknown. It is derived
from which transport created the session, not from a spoofable header, following the
precedent set by `connection_locality()` in the skills nudge.

This is deliberately one coarse signal rather than a per-element `agent_only=` parameter.
Per-element control is a much larger API commitment and should wait for evidence that the
coarse signal is insufficient.

## Options considered

### Option 1: Documentation only (status quo)

Tell authors to mount their own MCP server with `st.App(routes=...)`.

- **Pros:** Zero new API; maximum flexibility; already shipped.
- **Cons:** Every author writes, secures, and maintains a second app; the agent gets a
  parallel API rather than the app; existing apps stay unreachable; no shared conventions
  for agents to rely on across apps.

### Option 2: Browser automation

Publish guidance and a Streamlit-aware Playwright MCP configuration.

- **Pros:** No Streamlit work; already possible; full fidelity by construction.
- **Cons:** Browser install per consumer; a rendered page and a large generic tool surface
  per turn; cannot complete the cookie-based OIDC login flow; couples agents to Streamlit's
  private DOM; impractical at request-per-second scale. Good for testing, wrong for
  consumption.

### Option 3: Author-declared tools (the Gradio model)

Add `@st.tool` so authors mark functions as agent-callable; expose them as MCP tools.

```python
@st.tool
def revenue(country: str) -> float:
    """Total revenue for a country."""
```

- **Pros:** Precise, cheap, safe, statically listable, trivially MCP-compliant; Gradio's
  `mcp_server=True` shows the ergonomics land well when the framework is function-shaped.
- **Cons:** Streamlit is script-shaped, not function-shaped — there is no natural set of
  functions to lift. It requires code changes, so no existing app benefits, and it creates
  the same UI/API drift as Option 1 with extra API surface. Valuable as a *later refinement*
  for authors who want to curate; wrong as the foundation.

### Option 4: First-party headless agent interface ✅ PREFERRED

Ship the app document, the HTTP API, and the MCP adapter as described above.

- **Pros:** Existing apps work unmodified; one verb and two tools; full-fidelity execution
  through the real runtime; the observation format is shared with app testing, so one
  renderer serves diagnostics, snapshot tests, and agents; Streamlit owns the compatibility
  contract instead of leaking its DOM.
- **Cons:** A genuinely new public surface to version and support; a new security boundary
  that must be off by default; per-element coverage work across ~55 element types; the
  document format will need to evolve.

### Option 5: Read-only content export only

Ship the renderer and a single read-only endpoint (the `content` format, no `inputs`, no
sessions) and stop there.

- **Pros:** Smallest possible change; no session model; immediately useful for crawlers,
  RAG, and static dashboards.
- **Cons:** Only serves apps with no meaningful inputs. "Talk to your app" is exactly the
  part it does not do.

This is not a competing option so much as **Phase 1 of Option 4**, and it is sequenced
that way below.

## Relationship to app testing

The [app testing toolkit spec](https://github.com/streamlit/streamlit/pull/16041) already
proposes `AppTest.snapshot()` — a compact semantic tree justified in part as "a low-token
observation format for AI agents" — plus a generated capability registry classifying every
`Element.proto` and `Block.proto` variant as interactive, inspectable, or browser-only.

These two specs should share exactly two things and nothing else:

| Shared | Why |
|---|---|
| **The document/snapshot renderer** | Two formats for "describe an app as text" would diverge immediately. `AppTest.snapshot()` becomes the `outline` view of the same renderer. |
| **The capability registry** | Both need a per-element answer to "can this be read? can this be set?". Maintaining two lists guarantees they disagree. |

They should *not* share a session or interaction implementation: `AppTest` optimizes for
in-process test isolation with a mocked runtime, while this spec requires a real runtime
over HTTP. The boundary is: **AppTest tests an app; the agent interface serves an app.**

If the app testing spec lands first, this spec consumes its renderer and registry. If this
one lands first, the reverse. Either way, one of them owns the renderer and the other
imports it.

## Rollout

| Phase | Scope | Status marker |
|---|---|---|
| **1** | Document renderer + capability registry; `st.App(name=, description=)`; `GET /_stcore/agent/app` and stateless `POST /_stcore/agent/query`; `content`/`markdown`/`outline` formats; config off by default | Experimental |
| **2** | Sessions with idle TTL, `events`, resource URLs for chart specs and full dataframes, concurrency and rate limits | Experimental |
| **3** | MCP adapter behind a `streamlit[mcp]` extra; `st.context.client`; bundled agent-skill guidance; docs | Preview |
| **4** | Author curation (`@st.tool` or per-element hints) driven by observed gaps; MCP Apps UI resource so a host can render the real app inline | Follow-up specs |

Phase 1 is independently shippable and independently valuable — it makes every read-only
dashboard agent-readable and LLM-crawlable, and it is the cheapest way to validate the
document format before committing to a session model.

## Success criteria

- Every `Element.proto` and `Block.proto` variant has a declared coverage tier, checked in
  CI. No element silently degrades to an unusable placeholder.
- In a maintained benchmark of at least 20 representative apps (a filtered dashboard, a
  chat app, a multipage report, a form-driven tool, an app using fragments and dialogs), an
  agent answers the task question correctly, and does so with fewer tokens and fewer turns
  than the same task via browser automation. The token comparison should be measured, not
  assumed — this spec deliberately makes no numeric claim before then.
- A stateless `query` against a warm app completes in one HTTP round trip.
- Values an agent reads back match what an equivalent browser session would produce, for
  every element in the settable and readable tiers. Reuse the parity scenarios the app
  testing spec establishes rather than writing a second set.
- The document format has a version field and a written stability policy from its first
  release, and one renderer serves the agent interface, `AppTest.snapshot()`, and query
  failure diagnostics.
- Nothing is reachable by default: with `enableAgentInterface` unset, no new route responds.

## Out of scope (future work)

- **A hosted agent gateway or Streamlit-run MCP registry.** Deployment concern.
- **Per-element agent hints** (`agent_only=`, `agent_description=`). Revisit after Phase 3
  shows where the coarse `st.context.client` signal is not enough.
- **Writing files or uploading to an app.** `st.file_uploader` and `st.camera_input` are
  browser-shaped; an agent-facing upload path is a separate design.
- **Streaming observations.** `st.write_stream` and long-running apps would benefit from
  SSE, but the request/response shape should be validated first.
- **Agent authentication as a Streamlit feature.** Composes with `st.App` middleware; the
  spec defines the boundary and the defaults, not a new credential scheme.
- **`llms.txt` / crawler manifest generation.** Natural follow-on to Phase 1's `content`
  format, but a separate discussion about SEO and indexing policy.
- **Rendering the document back into a browser.** Interesting for accessibility; unrelated
  to this problem.

## Checklist

| Item | ✅ or comment |
|------|---------------|
| Works on SiS, Cloud, etc? | ⚠️ Needs per-platform decisions. Local: on when enabled. Community Cloud / SiS: the endpoint must stay disabled unless the platform opts in, because it is a new unauthenticated-by-default path into app execution. Multi-replica deployments work in stateless mode; the `session` handle needs sticky sessions, same as `st.file_uploader` today. |
| No breaking API changes | ✅ Entirely additive: one config option, two `st.App` parameters, one `st.context` property, new routes under `/_stcore/agent/`. |
| No new dependencies | ✅ for Phases 1–2 (Starlette only). Phase 3's MCP adapter needs the `mcp` SDK behind a `streamlit[mcp]` extra — MCP's protocol revisions are frequent enough that vendoring a hand-rolled implementation is the worse trade. |
| Metrics collected | Track: interface enabled, requests by mode (stateless/session), format used, MCP vs HTTP, elements hit that the registry marks browser-only (this drives coverage work), and rejected-interaction rate. No app content in telemetry. |
| Any security/legal impact? | ⚠️ Significant — the main review risk. (1) The endpoint executes app code on request, so it is **off by default** and, when enabled without an explicit token, bound to loopback. (2) No `st.user` identity: agent sessions are anonymous unless a deployment maps a credential to identity, and the docs must say that an agent therefore acts with the *app's* privileges. (3) **Prompt injection**: app content and its data sources are untrusted input to the calling agent; the document format must clearly delimit app content, and MCP tool annotations must mark non-read-only calls. (4) Resource exhaustion: each session is a real script thread, so concurrent-session and rate limits are required, not optional. (5) Resource URLs for chart specs and dataframes must be session-scoped and unguessable. See the tech spec for the full model. |
| Any docs changes needed? | New "Agent interface" concept page, the document format reference (versioned), an authoring guide ("make your app a good tool": use `key=`, write a `description`, mark destructive actions), a security/deployment page, and bundled agent-skill routing. |
| Any other risks? | The document format is a new long-lived compatibility surface; it needs an explicit version field and a stated stability policy from day one. Adoption risk: if it stays experimental too long, the ecosystem standardizes on browser automation instead. |
