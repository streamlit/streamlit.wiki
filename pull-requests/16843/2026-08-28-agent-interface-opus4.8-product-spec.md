---
author: lukasmasuch
created: 2026-08-28
---

# Agent interface — talk to your Streamlit app (`st.App(agent=...)`)

## Summary

Streamlit apps are built to be seen and clicked by humans in a browser. This proposal
adds a **headless agent interface** so an AI agent can consume and drive a Streamlit app
_without a browser and without parsing HTML_: it reads the app's content as clean text
(Markdown + structured data blocks) and interacts by calling actions whose schema is
**derived automatically from the widgets present in the current app state**.

The key insight is that Streamlit's rerun loop is _already_ an
observation→action→observation state machine that maps almost 1:1 onto how agents work:
the rendered elements are the observation, the widgets are the action space, and a rerun
is the transition. We expose that loop over **MCP** (primary) and a **REST/JSON** API
(the substrate MCP is built on), reusing the same headless execution path that powers
`AppTest` today. Any existing app becomes agent-accessible with one line
(`st.App("app.py", agent=True)`); authors can then progressively refine what agents see
and can do.

> [!NOTE]
> This is a follow-up to [`st.App`](../2025-12-23-st-app/product-spec.md) (ASGI entry
> point) and [`App.run()`](../2026-06-14-app-run-method/product-spec.md). `st.App`
> already lists [#11333 — MCP server for Streamlit](https://github.com/streamlit/streamlit/issues/11333)
> as a motivating use case and gives us the place to mount agent endpoints.

## Problem

Agents (Claude, Cursor, ChatGPT, internal copilots, LangGraph/CrewAI pipelines, …) are
becoming first-class "users" of software, but a Streamlit app is one of the hardest
surfaces for them to use:

- **The only client↔app channel today is the `/_stcore/stream` WebSocket** carrying
  protobuf `ForwardMsg`/`BackMsg`. There is no HTTP/structured way to read app content or
  submit input (confirmed across `lib/streamlit/web/server/starlette/`). An agent must
  therefore either drive a real headless browser (Playwright) or reverse-engineer the
  protobuf protocol — both brittle and expensive.
- **Content is only available as rendered React/HTML.** Charts, dataframes, and layout
  become DOM soup. Agents burn tokens scraping pixels/markup and still misread tables and
  charts.
- **The action space is implicit.** To act, an agent must locate a DOM node, guess the
  widget type, synthesize a realistic interaction, and hope the resulting `BackMsg` is
  well-formed. There is no machine-readable description of "what inputs does this app
  accept right now?".
- **Every author reinvents the wheel.** With `st.App` custom routes (the answer to
  #11333 today), each team hand-writes an MCP/REST server that calls into their app
  logic, duplicating state, caching, and auth. This fragments the ecosystem and doesn't
  scale to the ~thousands of existing apps.

### Use cases

1. **"Talk to your dashboard."** An analyst asks their assistant "what were East-region
   sales last quarter?" The agent opens the app, sets the region selectbox and date
   slider, and reads back the metric and table — no screenshots, no clicking.
2. **Agent-operated internal tools.** A Streamlit ops tool (retry a job, approve a
   request) becomes callable by an agent as a typed action, reusing the app's existing
   auth, validation, and business logic.
3. **App-as-a-tool via MCP.** A user adds a deployed Streamlit app to Claude/Cursor as an
   MCP server and the assistant can query and operate it in-conversation.
4. **Automated QA / evals.** Test and eval harnesses drive apps through realistic
   multi-step flows against a stable, typed interface instead of screenshot diffing.
5. **Accessibility fallback.** A clean text rendering of any app is independently useful
   for screen-reader-style consumption and text-only clients.

## Proposal

### Mental model: the rerun loop _is_ an agent loop

```mermaid
flowchart LR
    A["Agent"] -->|1: view / open_page| V["View<br/>(content + available actions)"]
    V --> A
    A -->|2: act<br/>set widget values / press button| R["Rerun<br/>(headless session)"]
    R -->|3: new deltas| V2["Updated view<br/>(new content + new actions)"]
    V2 --> A
```

An agent session behaves like a browser tab: it owns a server-side `AppSession`, so
`st.session_state`, caching, and multi-step flows work exactly as they do for humans. The
only difference is the _client_: instead of React rendering protobufs to the DOM and a
human clicking widgets, a headless client serializes protobufs to text and the agent
"clicks" widgets by name.

### 1. Enabling it (author-facing API)

Enable on `st.App` (recommended — it already owns routing/middleware/lifespan):

```python
import streamlit as st

# Simplest: expose the app to agents over MCP + REST, using defaults.
app = st.App("dashboard.py", agent=True)
```

`agent=` accepts a bool or an `st.AgentConfig` for progressive control:

```python
app = st.App(
    "dashboard.py",
    agent=st.AgentConfig(
        name="Sales dashboard",          # tool/server name shown to the agent
        instructions="Query regional sales. Use `region` and `period` to filter.",
        transports=["mcp", "rest"],       # default: both
        expose_data=True,                 # allow fetching full dataframe/chart data
        require_auth=True,                # reuse st.App auth/middleware (default True)
    ),
)
```

For traditional (non-`st.App`) apps and hosted platforms, the same behavior is available
via config so no code change is required:

```toml
# .streamlit/config.toml
[agent]
enabled = true
```

**Defaults & safety:** the agent interface is **off by default**. When enabled it mounts
under the reserved `/_stcore/agent/*` prefix and `/_stcore/mcp`, sits _behind_ any
user/`st.App` middleware (so existing auth applies), and is disabled on hosted platforms
unless the platform opts in.

### 2. What the agent sees (content serialization)

Content is serialized to **GitHub-flavored Markdown plus a small set of fenced,
typed data blocks**. This is human-readable, token-efficient, and losslessly re-renderable
by a downstream Markdown processor. The serializer reuses the existing
`ForwardMsg → element tree` transform behind `AppTest`
(`lib/streamlit/testing/v1/element_tree.py:parse_tree_from_messages`), extended with a
Markdown/structured writer.

Element → representation mapping:

| Element(s) | Serialized as |
|---|---|
| `markdown`, `title`/`header`/`subheader`, `text`, `caption`, `code`, `latex`, `divider` | Markdown (headings, code fences, `---`, `$$…$$`) |
| `metric` | `**Label**: value (delta)` |
| `alert` (`success`/`info`/`warning`/`error`), `exception`, `toast` | Blockquote with a leading tag, e.g. `> [!WARNING] …` |
| `dataframe`, `table`, `json`, `st.data_editor` | Truncated Markdown table inline + an element id to fetch full data (see §4). `json` → fenced ```json``` |
| `vega_lite_chart`, `plotly_chart`, `graphviz_chart`, `deck_gl_json_chart`, `st.map` | Fenced spec block, e.g. ` ```vega-lite ` / ` ```plotly ` / ` ```graphviz `, plus a one-line natural-language summary and (optionally) the underlying data by id |
| `image`, `audio`, `video`, `pdf` | Markdown link/`![alt](url)` with caption/alt text; media stays fetchable over the existing `/media/*` route |
| `pyplot`, `st.image(fig)` | Rendered to PNG and linked like other media |
| Layout blocks (`columns`, `tabs`, `expander`, `container`, `st.form`, `chat_message`) | Structure-preserving Markdown (tabs/expanders as headings; forms as a labeled group) |
| Widgets (see §3) | Inline placeholder referencing an action id, e.g. `[selectbox action=region] Region: North` |
| `component_instance`, `bidi_component`, `iframe`, `html` | Best-effort: exposed as an opaque block with any provided text/props; noted as "not agent-controllable" |

Every element also carries a stable **element id** and its **delta path**, so an agent can
reference a specific table/chart ("read row 5 of the sales table") and so placement is
unambiguous.

Design choice — Markdown-first (matches the request):

- Charts embed their **spec** (Vega-Lite/Plotly/GraphViz JSON) in a fenced block, exactly
  like GitHub renders Mermaid/GeoJSON. Agents can reason about the encoding directly, and
  a Markdown processor with a chart plugin can render it. We add a **short caption summary**
  so weaker agents don't have to parse specs.
- Dataframes render as compact Markdown tables (first N rows/cols) with a pointer to full
  data, avoiding token blowups while staying faithful.

### 3. What the agent can do (auto-generated action schema)

After each run, the widgets present in the current render define the **action schema** —
the machine-readable description of accepted inputs. Each widget maps to a JSON-Schema
property keyed by its `key` (or a stable generated id), using the widget's existing
metadata (label→`title`, `help`→`description`, options→`enum`, min/max/step→bounds):

| Widget | Action schema |
|---|---|
| `text_input`, `text_area`, `chat_input` | `{"type": "string"}` (+ `maxLength`, `format` for `type="email"/…`) |
| `number_input`, `slider` | `{"type": "number", "minimum", "maximum", "multipleOf": step}` |
| `checkbox`, `toggle` | `{"type": "boolean"}` |
| `selectbox`, `radio`, `select_slider`, `pills`/`segmented_control` (single) | `{"enum": [...]}` |
| `multiselect`, `pills`/`segmented_control` (multi) | `{"type": "array", "items": {"enum": [...]}}` |
| `date_input`/`time_input`/`datetime_input` | `{"type": "string", "format": "date"/"time"/"date-time"}` |
| `color_picker` | `{"type": "string", "pattern": "^#…$"}` |
| `feedback` | `{"enum": [...]}` |
| `button`, `download_button`, `link_button`, `form_submit_button`, `menu_button` | An **action** (trigger), not a value parameter |
| `file_uploader`, `camera_input`, `audio_input` | Marked **unsupported for agents** in v1 (documented, not silently dropped) |

An agent submits values by key and (optionally) triggers a button:

```jsonc
// POST /_stcore/agent/sessions/{id}/act
{
  "values": { "region": "East", "period": 3 },
  "trigger": "export_report"        // optional: presses a button after applying values
}
```

The server applies these exactly like a browser would — it builds the same
`WidgetStates` proto that `AppTest`'s widget wrappers build
(`lib/streamlit/testing/v1/element_tree.py`), triggers a rerun, waits for the script to
finish, and returns the new view. **Server-side validation** rejects unknown keys, wrong
types, out-of-range values, disabled widgets, and options not in the current `enum` (the
same guarantees the frontend enforces), with clear error messages.

**Forms and buttons are natural tools.** A `st.form` groups several widgets behind one
submit — i.e. a single typed action with multiple parameters. A standalone `st.button` is
a zero-argument action. This lets authors design clean agent tools using primitives they
already know, with no new API (see §5).

### 4. Fetching full data (`expose_data`)

Truncated tables/charts are fine for reasoning but agents sometimes need the real data.
When `expose_data=True`, the view lists a `data` reference per data/chart element, fetched
on demand and format-negotiated:

```
GET /_stcore/agent/sessions/{id}/data/{element_id}?format=csv   # or json | arrow | markdown
```

This reuses the Arrow bytes already in the `Dataframe`/`VegaLiteChart` protos (decoded the
same way `element_tree.Dataframe.value` does), so no extra serialization is invented.

### 5. Progressive refinement (opt-in, later phases)

Zero-config exposure works for any app, but authors will want cleaner tools. These are
_additive_ and reuse existing Streamlit idioms:

- **Detect agent access** via `st.context` so an app can tailor output (skip decorative
  elements, add explanations). Reuses the existing `st.context` pattern
  (`lib/streamlit/runtime/context.py`):

  ```python
  if st.context.is_agent:            # new, read-only
      st.caption("Tip: set `region` then press `Run`.")
  ```

- **Richer descriptions for free.** Existing `label`, `help`, and captions become the
  tool/parameter `title`/`description` — "Leverage Markdown everywhere" pays off directly.
- **Forms as named tools.** A form with `key="filter"` surfaces as an MCP tool
  `filter(region, period)`; its widgets' `help` text becomes parameter docs.
- **Hiding content from agents.** A future `st.container(agent="hidden")` (or similar) lets
  authors keep purely decorative UI out of the agent view. Deferred until we see real
  patterns (see Out of Scope).

### 6. Transports

**MCP (primary — "talk to your app").** A built-in [Model Context Protocol](https://modelcontextprotocol.io)
server is mounted at `/_stcore/mcp` (streamable HTTP). Mapping:

- **Resources**: each app page is an MCP _resource_ whose contents are the serialized
  Markdown view (agents/hosts can list pages and read them).
- **Tools** (v1, generic and robust to per-rerun dynamism):
  - `view()` → current page content + `available_actions` (the JSON schema from §3).
  - `act(values, trigger)` → apply inputs, rerun, return the updated view + actions.
  - `open_page(page)` → navigate multipage apps (from `st.navigation`).
  - `get_data(element_id, format)` → full data (when `expose_data`).
- The dynamic per-state schema is returned _inside_ each tool result (as structured
  content), so the agent always knows the current action space even though the MCP tool
  list stays stable. **Opt-in typed tools** (each form/button as its own MCP tool with a
  typed input schema, refreshed via `tools/list_changed`) are a Phase 2 enhancement for
  authors who want first-class tool ergonomics.

**REST/JSON (substrate + direct use).** The same capability as plain HTTP under
`/_stcore/agent/*`, which MCP is layered on and which non-MCP clients can call directly:

| Method & path | Purpose |
|---|---|
| `POST /_stcore/agent/sessions` | Create an agent session; returns id + initial view + actions + page list |
| `GET  /_stcore/agent/sessions/{id}` | Current view + actions |
| `POST /_stcore/agent/sessions/{id}/act` | Apply values / trigger, rerun, return new view |
| `POST /_stcore/agent/sessions/{id}/page` | Switch page |
| `GET  /_stcore/agent/sessions/{id}/data/{element_id}` | Full element data |
| `DELETE /_stcore/agent/sessions/{id}` | Close session |
| `GET  /_stcore/agent/schema` | Static app-level descriptor (name, instructions, pages) |

### End-to-end example

```python
# dashboard.py
import streamlit as st

st.title("Sales dashboard")
region = st.selectbox("Region", ["North", "South", "East", "West"], help="Sales region")
period = st.slider("Months", 1, 12, 6, help="Trailing months to include")
data = load_sales(region, period)
st.metric("Revenue", f"${data.revenue:,.0f}", f"{data.growth:+.0%}")
st.dataframe(data.by_month)
st.line_chart(data.by_month, x="month", y="revenue")
if st.button("Export report", key="export"):
    st.success("Report exported ✅")
```

Agent calls `view()` and receives:

````markdown
# Sales dashboard

[selectbox action=region] Region: **North** — Sales region (options: North, South, East, West)
[slider action=period] Months: **6** — Trailing months to include (1–12)

**Revenue**: $1,240,000 (+8%)

| month | revenue |
|-------|---------|
| Jan   | 190,000 |
| Feb   | 205,000 |
| … (6 rows, id=e_tbl_1 — fetch full data)

```vega-lite
{"mark": "line", "encoding": {"x": {"field": "month"}, "y": {"field": "revenue"}}, …}
```
_Line chart of revenue by month (id=e_chart_1)._

[button action=export] Export report
````

with `available_actions`:

```json
{
  "region": {"type": "string", "enum": ["North","South","East","West"], "title": "Region", "description": "Sales region"},
  "period": {"type": "integer", "minimum": 1, "maximum": 12, "title": "Months", "description": "Trailing months to include"},
  "export": {"type": "action", "title": "Export report"}
}
```

The agent then calls `act({"values": {"region": "East", "period": 3}})`, the app reruns
headlessly, and the updated metric/table/chart come back — same content contract, new
values.

### Phasing

- **Phase 1 (MVP):** `st.App(agent=True)` + `[agent]` config; headless agent sessions;
  Markdown/structured serializer; auto action schema; REST API; MCP with generic
  `view`/`act`/`open_page` tools + page resources. Off by default, behind auth.
- **Phase 2:** `st.context.is_agent`; `get_data`/`expose_data`; forms/buttons as typed MCP
  tools; app-level `name`/`instructions`.
- **Phase 3:** Author controls to hide/annotate content for agents; streaming
  (`st.write_stream`) as incremental view updates; richer media handling.

## Out of Scope (Future Work)

- **Driving `file_uploader`, `camera_input`, `audio_input`, and custom components** —
  represented as "not agent-controllable" in v1; revisit (e.g. accept base64/URLs for
  uploads) based on demand.
- **Pixel-perfect layout fidelity** — the agent view is semantic, not visual.
- **A standalone `st.tool` decorator** — forms already give a clean tool boundary; only
  add a bespoke decorator if forms prove insufficient (Extend Before Inventing).
- **Fine-grained per-element visibility controls** (`agent="hidden"`) — deferred to
  Phase 3 pending real usage patterns.
- **Human + agent on the same session simultaneously** — v1 gives agents their own
  isolated sessions; shared/observable sessions are a later question.

## Checklist

| Item | ✅ or comment |
|------|---------------|
| Works on SiS, Cloud, etc? | ⚠️ Off by default and gated behind auth/middleware; hosted platforms must opt in. Reuses `AppSession`/`SessionManager`, so it degrades to "disabled" where not supported. Needs platform review. |
| No breaking API changes | ✅ Additive: new `agent=` param on `st.App`, new `[agent]` config, new `/_stcore/agent/*` + `/_stcore/mcp` routes, new read-only `st.context.is_agent`. |
| No new dependencies | ⚠️ REST/session reuse the existing Starlette/uvicorn stack (no new deps). The built-in MCP server may add a lightweight MCP SDK dependency (or a minimal in-repo implementation) — to be decided in the tech spec. |
| Metrics collected | Track `agent.enabled`, transport used (mcp/rest), sessions created, actions/run counts, and unsupported-widget encounters. |
| Any security/legal impact? | ⚠️ Significant: lets non-browser clients execute app logic and read data. Mitigations: off by default, behind `st.App`/user middleware & auth, reserved-prefix isolation, per-session sandboxing/TTL, rate limiting, no bypass of `disabled`/validation, hosted opt-in. Detailed in the tech spec. |
| Any docs changes needed? | New "Agent interface / MCP" section under "Advanced Deployment with `st.App`", plus a page in the bundled agent skills. |
| Any other risks? | MCP's static-tool model vs. per-rerun dynamism (mitigated by generic tools + dynamic schema in results); token cost of large tables/charts (mitigated by truncation + on-demand data); non-deterministic apps confusing agents (mitigated by clear errors + `st.context.is_agent`). |
