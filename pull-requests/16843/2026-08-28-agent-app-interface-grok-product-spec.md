---
author: lukasmasuch
created: 2026-08-28
---

# Agent interface for Streamlit apps ("talk to your app")

## Summary

Give AI agents a first-class way to **read** and **drive** a running Streamlit app
without opening a browser, parsing HTML, or clicking DOM widgets. After each
script rerun, Streamlit already knows the current page: a tree of display
elements plus the widgets that may be sent back on the next `rerun_script`
BackMsg. This spec turns that tree into an agent-readable document and an
action catalog, served over a small session protocol (REST as the core,
MCP as an adapter).

Existing apps work with no code changes. Authors who set `key=` and `help=`
get a better agent experience for free. This is **not** a replacement for
writing a real FastAPI — it is how an agent uses the app the user already
built.

> **Naming.** We avoid "headless mode": `server.headless` already means
> "don't open a browser on startup." The interesting product is an
> **agent surface on a real session**, which can later be shared with a
> human looking at the same UI.

## Problem

Streamlit is built to be consumed by humans through a website. That is still
the primary product. Agents are now a second class of user, and they are
forced to use the human interface:

| Workaround today | What goes wrong |
|------------------|-----------------|
| Browser automation / computer-use (Playwright, screenshots) | Slow, expensive vision tokens, brittle selectors, virtualized dataframes and charts are pixels not data |
| `st.testing.v1.AppTest` | Built for pytest, incomplete element coverage (charts fall through to `UnknownElement`), no media URLs, no production sessions/auth/TTL, cannot share a session with a live UI |
| Community `streamlit-mcp` (AppTest over stdio) | Proves demand; inherits AppTest limits; not an official protocol |
| Custom FastAPI / MCP mounted via `st.App` ([#439](https://github.com/streamlit/streamlit/issues/439), [#11333](https://github.com/streamlit/streamlit/issues/11333)) | Excellent when the author *wants* a separate API; every widget path must be duplicated; existing apps get nothing |
| Query params / `st.session_state` hacks | Only covers a slice of widgets; no buttons, uploads, chat, or validation |

Related requests: [#1135](https://github.com/streamlit/streamlit/issues/1135)
(REST access to a running app), [#439](https://github.com/streamlit/streamlit/issues/439)
(custom HTTP beside Streamlit). [#11333](https://github.com/streamlit/streamlit/issues/11333)
is **closed** because authors can *host* an MCP server next to an app — it does
not expose the app itself as an agent-consumable surface.

Streamlit already ships the other half of the agent story: skills that help
coding agents **write** Streamlit apps. This spec is the missing half: agents
that **use** Streamlit apps.

### Why this is a Streamlit-shaped problem (not a Gradio clone)

Gradio can flip `mcp_server=True` because a Gradio app *is* a typed Python
function. Each endpoint becomes a stable MCP tool with a static JSON Schema.

A Streamlit app is a **rerun-driven state machine**:

```
widget values + session_state  →  script run  →  new element tree
                                      ↓
                         widgets in that tree = next legal inputs
```

The supported input schema **changes after every rerun** (pages, `if
st.button`, forms, fragments, `st.navigation`). Copying Gradio's "one
function = one tool" model would fight Streamlit's execution model and
produce a worse agent experience.

The opportunity: the backend already emits a *semantic* tree (protobuf
deltas), not pixels. Agents should consume that tree. Humans keep consuming
the React UI. Same script, two surfaces.

### Use cases

1. **Talk to a dashboard.** "What was West-region revenue in Q2, and which
   SKUs dropped?" — agent sets filters, reads metrics/dataframes/charts as
   data, answers. No screenshot of a Vega chart.
2. **Operate an internal tool.** Agent fills a Streamlit form (ticket,
   forecast, SQL runner) on behalf of a user, possibly while the user
   watches the same session in the browser.
3. **Chat apps.** Agent sends `st.chat_input` and reads `st.chat_message`
   history as markdown.
4. **Eval / QA.** Drive the app like AppTest, but against the production
   runtime, including charts and media.
5. **Pipelines.** A non-Python job posts inputs and fetches a markdown +
   dataframe snapshot. Today's "please scrape localhost:8501" disappears.

## Recommendation in one paragraph

Do **not** mint a new MCP tool per widget, and do **not** wrap AppTest as
the production runtime. Add an **opt-in Agent Session protocol** on top of
a real `AppSession`: `inspect` returns a linearized document plus the
current action catalog; `act` applies widget updates (batched) and one
optional trigger, reruns, and returns the next inspect payload. REST is
the source of truth (including a *derived* JSON Schema of the current
catalog). MCP exposes a **small stable tool set** whose *results* carry
the dynamic catalog. Zero required app-code changes.

## Approaches considered

### A. Computer-use the existing UI

Agents drive Chromium. Works on any website, including custom components.

- Pros: zero Streamlit work; handles HTML/canvas/custom components.
- Cons: the expensive, lossy path we are trying to avoid; dataframes and
  charts degrade to pixels; fights virtualization and theming.

**Keep as fallback** for opaque elements (custom components, `st.html`,
`st.iframe`). Not the product.

### B. AppTest-as-MCP (community `streamlit-mcp`)

Headless in-process script runs; return the testing element tree.

- Pros: exists today; fast; no browser; good enough for many widgets.
- Cons: testing runtime ≠ production (`AppSession`, media, fragments,
  lazy dataframes, auth, session TTL, websocket-only backend ops);
  charts/maps/components are stubs; cannot share a session with a human
  UI; AppTest API is a pytest convenience, not a network protocol.

**Reject as the official architecture.** Reuse its *tree parser*, not its
runtime. See the [tech spec](./tech-spec.md).

### C. Author-declared tools only (`st.agent.tool` / FastAPI on `st.App`)

Apps expose an explicit MCP/REST API; the UI is unrelated.

- Pros: highest-quality schemas; Gradio-like; already possible with
  `st.App`.
- Cons: does not help the millions of existing apps; duplicates widget
  logic; "talk to *this* app" becomes "please also write an API."

**Keep as complementary.** Developers who want a real service API should
keep using FastAPI. This spec is for using the Streamlit script itself.

### D. Dynamic OpenAPI / MCP tools generated from current widgets ✅ core idea, wrong layer

After each rerun, generate JSON Schema (or MCP tools) from live widgets.
The agent calls `POST /act` with values matching that schema.

- Pros: matches the user's mental model; schema is always honest;
  validation is natural (enum options, min/max).
- Cons if implemented as **MCP tool list changes**: many clients cache
  `list_tools`; `notifications/tools/list_changed` is unevenly supported;
  a page with 40 widgets floods the tool list and burns tokens; widget
  identity is unstable without `key=`.
- Cons if implemented as **the only interface**: MCP and function-calling
  runtimes want stable tools; REST can return a fresh schema every time.

**Adopt the schema; do not adopt per-widget MCP tools.** The catalog (and
an optional `GET …/schema` JSON Schema) is dynamic. The MCP tool list is
not.

### E. Stable inspect / act protocol on a real AppSession ✅ PREFERRED

Four stable operations, dynamic payload:

| Operation | Role |
|-----------|------|
| `open` | Create a session, run the script once, return inspect payload |
| `inspect` | Document + action catalog + resources of the current tree |
| `act` | Apply widget updates and/or one trigger; rerun; return inspect |
| `close` | Tear down the session |

MCP maps these 1:1 to tools. REST maps them to `/_stagent/v1/sessions`.
`GET …/schema` is a JSON Schema *view* of the current catalog for clients
that want generated forms.

- Pros: matches Streamlit's rerun model; production runtime; batching
  (agents can set many widgets per rerun, which humans only get inside
  `st.form`); can later attach a browser to the same session; AppTest
  becomes a client of the same snapshot code.
- Cons: new protocol to design and secure; snapshot quality must cover
  charts/dataframes well enough to beat screenshots; unkeyed widgets need
  a fallback identity story.

**This is the proposal.**

## Proposal

### Product principles

1. **Same script, two surfaces.** Humans get the React app. Agents get a
   document + actions. No second implementation of app logic.
2. **Zero required code changes.** An unmodified app is usable. Keys and
   help text make it *pleasant*.
3. **Stable verbs, dynamic nouns.** Agents learn `inspect` and `act` once.
   What they can *act on* is listed in the last inspect result.
4. **Semantic over visual.** Prefer Vega/Plotly specs and dataframe
   previews over PNGs. Fall back to media only when there is no spec
   (matplotlib, images, audio, video).
5. **Do not dump `st.session_state`.** Widget values already appear in the
   catalog. Raw session state often holds tokens, SQL, or PII. Opt-in
   later if at all.
6. **Opt-in at the server.** Enabling this is equivalent to publishing an
   API of every widget the script can reach. Default off.

### What app authors do

**v1 — config only:**

```toml
# .streamlit/config.toml
[server]
enableAgentApi = true
```

```bash
streamlit run app.py --server.enableAgentApi=true
# REST  http://localhost:8501/_stagent/v1
# MCP   http://localhost:8501/_stagent/mcp   (Streamable HTTP)
```

Local IDE / Claude Desktop / Cursor via stdio (no port):

```bash
streamlit mcp app.py
```

`streamlit mcp` is a thin launcher: starts the app with the agent API
enabled and speaks MCP on stdio. It is the analog of `streamlit run` for
agents.

**No new `st.*` commands in v1.** Reuse what already exists:

| Existing API | Agent meaning |
|--------------|----------------|
| `key=` | Stable action id (strongly recommended) |
| `help=` | Description in the action catalog |
| `label` | Human-readable name |
| `st.form` | Batch boundary (fill many fields, one submit) |
| Widget bounds / `options` | JSON Schema constraints |

Optional later (out of scope for v1): `st.agent.description`, hiding a
widget from the catalog, author-declared extra tools. See
[Out of Scope](#out-of-scope-future-work).

### What agents do

The loop is the Streamlit loop, without a DOM:

```
open → inspect → (reason) → act → inspect → … → close
```

Simplest REST sketch (shape, not a frozen schema):

```http
POST /_stagent/v1/sessions
→ { "session_id": "…", "document": "# Sales\n…", "actions": […], "resources": […] }

POST /_stagent/v1/sessions/{id}/act
{ "set": { "region": "West", "year": 2025 }, "trigger": "run_forecast" }
→ { "document": "…", "actions": […], "resources": […] }
```

Equivalent MCP tools (stable list): `open_session`, `inspect_app`,
`act_on_app`, `get_resource`, `close_session`. Optional sugar:
`list_pages` / `switch_page` can be fields on `act` rather than extra
tools.

Example inspect payload:

```json
{
  "session_id": "abc",
  "page": {"title": "Sales", "path": "/"},
  "document": "# Sales dashboard\n\n**Region:** West\n\n## Revenue\n\n**$1.2M** (+12%)\n\n```vega-lite\n{...}\n```\n\n| month | revenue |\n| --- | --- |\n| Jan | 1.2M |\n\n- [selectbox `region`] Region = West ∈ {East, West, North}\n- [button `run_forecast`] Run forecast\n",
  "actions": [
    {
      "id": "region",
      "kind": "selectbox",
      "label": "Region",
      "help": "Which sales region to view",
      "value": "West",
      "schema": {"type": "string", "enum": ["East", "West", "North"]}
    },
    {
      "id": "run_forecast",
      "kind": "button",
      "label": "Run forecast",
      "trigger": true
    }
  ],
  "resources": [
    {"id": "rev_chart", "kind": "vega-lite", "title": "Revenue"},
    {"id": "rev_table", "kind": "dataframe", "rows": 24, "cols": 4}
  ]
}
```

The agent reasons over `document`, picks ids from `actions`, and calls
`act`. Large payloads (full Arrow, original images, full Plotly JSON)
stay behind `get_resource` so inspect stays small enough for a context
window.

### Dynamic schema: where it lives

**Option 1: One MCP/OpenAPI tool per current widget**
- Pros: looks like a generated API; model fills named arguments.
- Cons: tool list churn; token cost; bad fit for Streamlit branching UIs;
  MCP clients cache schemas. **Rejected for MCP. Optional later as a REST
  view.**

**Option 2: Single `act(set: object, trigger: string)` with a generic object** ✅ PREFERRED
- Pros: stable tools; one rerun per `act`; batching.
- Cons: the model must read ids from the last inspect (prompt the agent
  to do that; include a short catalog in `act`'s error if ids are wrong).

**Option 3: JSON Schema returned from `GET /sessions/{id}/schema`** ✅ as a view
- Regenerated after every rerun. Useful for REST clients, generated
  forms, and eval harnesses. MCP does not need it because inspect already
  carries per-action `schema`.

v1 ships Option 2 + Option 3. The schema is derived from the action
catalog, never the other way around.

Identity for `id` (in order):

1. User `key=` if set — **this is the public agent API of the widget**.
2. Else a stable fallback: `{kind}:{normalized_label}` plus a numeric
   suffix if duplicated on the page (`selectbox:region`, `selectbox:region#2`).
3. The internal protobuf element id is **not** shown; it changes when
   labels/options change and is unreadable.

Unkeyed widgets work, but authors who care about agents should add keys
the same way HTML forms need `name=`. Document this; do not require it.

### Content model (how to show charts, dataframes, everything else)

Goal: an agent can *reason* about the page in one read. A human-facing
agent UI (ChatGPT, Claude, GitHub-flavored markdown) can *optionally*
render the same markdown. We do **not** build a new standalone markdown
processor in v1 — that is a different product. We pick a markdown dialect
that existing renderers already understand where possible.

`document` is a linearized markdown projection of `main`, then `sidebar`,
then `bottom` (skip purely decorative nodes). Layout becomes structure,
not CSS:

| Streamlit | Markdown projection |
|-----------|---------------------|
| `st.title` / `header` / `subheader` | `#` / `##` / `###` |
| `st.markdown`, `st.text`, `st.caption` | As written |
| `st.code` | Fenced code block |
| `st.metric` | `**label:** value (delta)` |
| `st.alert` / exception | Blockquote or `> **Error:** …` |
| `st.chat_message` | `**user:**` / `**assistant:**` blocks |
| expander / tabs / columns / sidebar | Headings or `### Sidebar` sections; tab labels as `### Tab: Foo` |
| form | `### Form: {name}` wrapping fields + submit |
| balloons / snow / toast / spinner / space | Omit |

**Charts — embed the spec, not a screenshot, when we have one.**

| Source | Projection |
|--------|------------|
| `st.line_chart` / `area_chart` / `bar_chart` / `scatter_chart` / `altair_chart` / `vega_lite_chart` | ` ```vega-lite ` fence with the spec; data inlined or referenced as a resource if large |
| `st.plotly_chart` | ` ```json ` (Plotly) or a `plotly` fence; same size rule |
| `st.graphviz_chart` | ` ```dot ` |
| `st.mermaid_chart` | ` ```mermaid ` — this *does* render on GitHub and many agent UIs |
| `st.pydeck_chart` / `st.map` | JSON resource + a short textual summary (center, layers, row count). Deck.gl does not have a standard markdown fence. |
| `st.pyplot` / matplotlib | Image resource. There is no semantic spec. |

This is the right split vs. "always rasterize" (lossy) and vs. "invent a
universal chart markdown" (years of renderer work). Vega-Lite and Mermaid
already render in several markdown hosts; Plotly JSON is for the model
more than for GitHub. Agents that need pixels can `get_resource` an image
later (out of scope for v1 unless cheap).

**Dataframes and tables**

- Small (cap TBD, e.g. ≤30 rows × ≤12 cols, cell strings truncated): GitHub
  markdown table in `document`.
- Larger: schema + row/col counts + first N rows in `document`; full
  content via `get_resource` as CSV or JSON records (Arrow optional).
- Lazy dataframes: never dump the full source on inspect; preview +
  `get_resource` with offset/limit, reusing the existing chunk path.
- `st.data_editor`: v1 is **read-only preview**. Edits are a different
  interaction language (cell patches) and land later.
- Selections (`on_select` on dataframe/chart): v1 **read-only** unless
  cheap to represent as an action (`kind: "dataframe_selection"`). Chart
  lasso/box selection is a poor agent primitive — skip in v1.

**Media**

- Images: markdown `![](…)` pointing at a session-scoped URL or, on MCP,
  an image content block for small assets; large assets as resources.
- Audio / video: resource links, not base64 in the document.
- `st.download_button`: not a trigger in v1; expose as a downloadable
  resource when the bytes are already known. Deferred downloads can use
  the existing backend-operation path later.

**Opaque elements** (`st.html`, `st.iframe`, custom components v1/v2,
Bokeh if still present): one line in the document,
`[unsupported: bidi_component "MyWidget"]`. Do not pretend we can drive
their internal UI. Computer-use remains the escape hatch.

**Widgets in the document** appear twice on purpose: once as current
values in the prose ("Region: West") and once as a compact action list at
the end (or inline as `` [selectbox `region`] ``). Duplication is cheap;
missing an actionable control is expensive.

### Session and rerun semantics

- One agent connection = one `AppSession` = same isolation as one browser
  tab (`st.session_state`, uploaded files, fragment registrations).
- `act` may **batch** any number of value widgets plus **at most one**
  trigger (button, download later, chat_input submit, form submit). This
  matches how `ClientState.widget_states` already works and is *more*
  efficient than one-widget-per-rerun human clicks. Form widgets should
  be sent together with their submit trigger in the same `act` so we do
  not silently bypass form batching.
- Fragment-scoped widgets should produce a fragment rerun when that is
  what the frontend would do. v1 may full-rerun if fragment targeting is
  not ready; document the difference.
- Pages: catalog includes navigable pages; `act` accepts
  `"page": "settings"` (or similar) instead of inventing a new tool.
- Context (`st.context` timezone, locale, theme): agent sessions get
  documented defaults (UTC, `en-US`, light). Optional overrides on
  `open`.
- Timeouts: `act` waits until `script_finished` (with a timeout). Long
  runs can later stream status over SSE; v1 can block.
- Concurrent `act` calls on one session: reject (one rerun at a time),
  same as a single websocket client.

**Shared human + agent session** is the killer follow-up (watch the agent
drive the UI) but is **not v1**. It needs a SessionClient that fans out
deltas to both the websocket and the agent snapshot. v1 sessions are
agent-only.

### Surfaces

| Surface | v1? | Why |
|---------|-----|-----|
| REST `/_stagent/v1` | Yes | Source of truth; easy to test with curl; OpenAPI |
| MCP Streamable HTTP at `/_stagent/mcp` | Yes | How hosted agents connect |
| `streamlit mcp app.py` stdio | Yes | How Cursor / Claude Desktop connect locally |
| SSE streaming of run progress | Later | Nice for long jobs; inspect-after-finish is enough for v1 |
| Python client (`streamlit.agent`) | Later | AppTest remains the in-process client for tests |

REST and MCP are adapters over the same session protocol. Do not fork
behavior.

### Security

Enabling the agent API publishes every widget as an input channel and
every display element as an output channel. That is equivalent to "anyone
who can hit this origin can use the app," which is already true for the
websocket UI — **except** agents will do it faster, in a loop, and will
see dataframes as data rather than as a scrolled viewport.

v1 requirements:

- **Default off** (`server.enableAgentApi`).
- Same origin / CORS / XSRF policy as other mutating HTTP routes. MCP
  Streamable HTTP from a browser tab is a CSRF risk if cookies auth the
  session.
- Auth: v1 local/dev can be open (like `streamlit run` on localhost).
  Deployed: reuse whatever already gates the app (SSO middleware on
  `st.App`, Community Cloud auth). Add a dedicated bearer token only if
  existing gates cannot cover MCP stdio vs HTTP. Do not invent a second
  user model in v1.
- Never include raw `st.session_state` or secrets in inspect.
- Rate-limit `act` per session (config; conservative default).
- File uploads use the existing size cap and upload manager.
- SiS / some embedded runtimes may not expose custom routes — treat as
  **not v1 platforms** until proven. OSS, self-host, and Community Cloud
  are the target.

### Agent-friendly apps (guidance, not API)

Document, don't enforce:

- Give widgets `key=` and `help=`.
- Put multi-field steps in `st.form`.
- Prefer Altair/Vega-Lite or Plotly over matplotlib if agents should
  read the chart.
- Don't hide the only action in a custom component.
- Treat `key=` as a public identifier; renaming it breaks agent scripts
  the way renaming a REST field would.

This belongs in the bundled `developing-with-streamlit` skill when the
feature ships, so coding agents emit agent-friendly apps by default.

### Phased delivery

**v1 — "talk to your app"**

- Opt-in agent sessions on real `AppSession`
- inspect document + action catalog + resources
- `act` for the AppTest-class widget set (text, number, select, slider,
  checkbox/toggle, radio, button, chat_input, date/time, plus form submit)
- Vega-Lite / Plotly / Graphviz / Mermaid / markdown-table projection
- REST + MCP HTTP + `streamlit mcp` stdio
- `GET …/schema` JSON Schema view

**v1.1**

- `file_uploader` / media widgets via upload + resource
- lazy dataframe `get_resource` chunks
- fragment-scoped reruns
- streaming run progress

**v2**

- Shared human+agent session
- dataframe / chart selection as actions
- `st.data_editor` patches
- author annotations (`description`, hide-from-agent)
- optional raster fallback for matplotlib

## Out of Scope (Future Work)

- **Per-widget MCP tools** that appear and disappear with the page.
- **Using AppTest as the hosted runtime.**
- **A standalone markdown renderer / "GitHub charts for Streamlit".**
  Ship a dialect; do not ship a new viewer. MCP Apps / OpenAI Apps SDK
  embedding of the *real* Streamlit frontend is a better "pretty" path
  later than reimplementing the UI in markdown.
- **`st.agent.tool()` / agent-only commands.** Authors who need a real
  API should use FastAPI on `st.App`. Revisit if we see systematic
  "this action shouldn't be a widget" demand.
- **Dumping `st.session_state` to the agent.**
- **Driving custom components, `st.html`, `st.iframe`.**
- **Computer-use inside Streamlit.**
- **SiS / Snowflake-hosted first release.**
- **Changing widget ID generation or requiring `key=`.**
- **Python `App.run(agent=True)` sugar** — config flag is enough.
- **Read-only public "llms.txt" of an app without a session.** Tempting
  for crawlable dashboards; different threat model (no `act`). Revisit.

## Checklist

| Item | ✅ or comment |
|------|----------------|
| Works on SiS, Cloud, etc? | OSS + self-host + Cloud first. SiS / some embeds likely blocked on custom routes — not v1. |
| No breaking API changes | ✅ Opt-in config + new routes. No `st.*` changes in v1. |
| No new dependencies | REST: none. MCP: prefer stdlib/Starlette adapter; add optional `mcp` extra only if we cannot speak Streamable HTTP ourselves. |
| Metrics collected | Count agent sessions, `act` calls, enablement flag (similar to `server_mode`). |
| Any security/legal impact? | Yes — new public surface that serializes app content and accepts widget writes. Default off; no session_state dump; same auth as the app. Legal/privacy review before Cloud default-anything. |
| Any docs changes needed? | New "Talk to your app" page; config option; agent-friendly authoring; MCP client snippets. Update bundled skills when this ships. |
| Any other risks? | Snapshot quality vs. screenshots must be *better* on data apps or agents will ignore it. Unkeyed widget identity will confuse early users — docs + examples with keys. |
