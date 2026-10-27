# PR 6: Protocol description, discovery, and launch — implementation plan

Branch base: `develop` at `bb4fda3827` (PRs 1–5 merged). Prototype reference: PR #16930
(`FETCH_HEAD` = `5d24fb3554`), extracted to `work-tmp/proto/`.

## 1. What PR 6 must deliver

From `work-tmp/agent-impl-plan.md` (PR 6) and the product spec (Discovery and URLs, Success
criteria, Limits and configuration, Enablement):

1. **The OpenAPI 3.1 document** in `lib/streamlit/runtime/agent/protocol.py`: envelope,
   snapshot, the tree node as an open object (no `oneOf` per element type), `actions`,
   `value_schema`, the `data` contract, and every error code with its status. Prose ported
   from the prototype (written for a model to read). Error list and request fields derived
   from `errors.ERROR_CATALOG` and the validator, so they cannot drift. `servers` is relative:
   `../..`, plus one `..` per segment of `server.baseUrlPath`. The documented paths include
   that base path.
2. **`GET /_stcore/agent/openapi.json`**, registered even with the API off. It reports
   `available` or `disabled`, and the disabled document leaves out the exact Streamlit
   version. **`Link: <openapi.json>; rel="service-desc"`** on every agent response.
3. **`frontend/app/index.html`**: `<link rel="service-desc">` and the `<noscript>` hint, served
   whether or not the API is on. The hint's wording needs product sign-off. Leave out the
   prototype's MCP sentence.
4. **Launch**: make `server.enableAgentApi`, `agentWaitTimeout`, `agentSessionTTL`, and
   `agentMaxSessions` visible. `agentPreviewRows` stays hidden (spec, Limits and
   configuration). Update the user-facing docs: in this repo, what lives here; the rest in
   the docs.streamlit.io repo.
5. **Tests**: the document validates as OpenAPI; every catalog code is documented with its
   status; documented request fields and enumerations match the validator's; the schema route
   answers with the API on and off; and, marked `@pytest.mark.external_test`, the app shell
   still loads with the new link under a host CSP.

Success criterion closed by this PR: *"With `enableAgentApi` unset, no agent route executes
anything, and the schema route only reports that the API is disabled."*

Leave behind (MCP follow-up and operations): `mcp.py`, `data_access.py`, `_MCP_PATH_ITEM`, the
`mcp_path` parameter, `unknown_file` and `result_too_large`, the MCP sentences in the HTML and
the API description, `_log_interaction`, and usage metrics.

## 2. Existing patterns found

- **Route module** `lib/streamlit/web/server/starlette/starlette_agent_routes.py`: one `Route`
  for `_stcore/agent/interact`, registered for `GET, POST, PUT, PATCH, DELETE, OPTIONS` (HEAD
  added by Starlette), so every method is answered there rather than by the static mount.
  `error_response` builds `JSONResponse` bodies from `errors.error_status`. The success
  response is `Response(body, media_type="application/json")`. Other bare responses: the 405
  (`Allow: POST`) and the `ClientDisconnect` 400. `_APP_ROOT_FROM_ROUTE = "../.."` is built
  from `_ROUTE_AGENT_INTERACT.count("/")`. `_render_json` matches `JSONResponse` encoding.
  Registered in `starlette_app.py:189-195`. `/_stcore/` is already in
  `_RESERVED_ROUTE_PREFIXES`, so `st.App(routes=...)` cannot shadow the new route.
- **Why every method needs registering** (checked against Starlette 1.10 source): a `Route`
  whose methods do not match returns `Match.PARTIAL`, and the static `Mount` (FULL for any path
  in production) wins. For a GET-only schema route, a POST would therefore be answered by
  `StaticFiles` (`405`, `Allow: GET, HEAD`, plain text, no `Link`). In dev mode or when mounted
  in FastAPI, there is no static mount and the route's own 405 answers. Registering every
  method, as `interact` does, makes the answer the same everywhere and lets it carry `Link`.
- **index.html serving**: `starlette_static_routes._StreamlitStaticFiles` serves the built
  `index.html` verbatim through `FileResponse`, with `Cache-Control: no-cache` and as the SPA
  fallback for unknown paths. There is no rewriting, nonce, or injected `<base>`. Vite builds
  with `base: "./"`. Vite only processes `<link href>` for asset rels (stylesheet, icon,
  preload, manifest…), so `rel="service-desc"` passes through unchanged. Verify in
  `lib/streamlit/static/index.html` after `make frontend-fast`. The Vite dev server proxies
  `^.*/_stcore/.*`, so the link also works under `make debug`. oxfmt only formats
  `{src,vite-plugins}/**`, so `index.html` is not linted or formatted. Keep its two-space
  style by hand.
- **Relative URL resolution of `./_stcore/agent/openapi.json`** follows the same rule as the
  existing `./static/...` preload. `st.Page` URL paths are a single segment, so it holds from
  `/`, `/page2`, `/base/`, `/base/page2`, and `/~/+/base/page2`. `/base` without a slash is
  redirected to `/base/` by the router's `redirect_slashes`, because the static `Mount` regex
  is `^/base/…`. A trailing-slash page URL gets a 301 from the static handler.
- **Frontend test that reads index.html**: `frontend/app/src/FontPreload.test.tsx` loads the
  file into jsdom. Use the same pattern.
- **Config visibility**: `config_util.show_config` lists only `visibility == "visible"`
  options (`config_util.py:150`), which is what `streamlit config show` prints and what the
  docs config reference is generated from. The only test that pins visibility is
  `config_test.py::test_agent_api_options_are_hidden_with_their_defaults` (line 1188). The
  big option-name list at `config_test.py:841-852` ignores visibility. There is **no
  validation** today that these options are positive integers, although the PR 3 plan says
  there should be (see Open questions).
- **Generated rule copies**: `.cursor/rules/python_lib.mdc` and
  `.github/instructions/python_lib.instructions.md` are generated from `lib/streamlit/AGENTS.md`
  by `scripts/generate_agent_rules.py`. A pre-commit hook regenerates them
  (`.pre-commit-config.yaml:83`). To run it by hand: `uv run python scripts/generate_agent_rules.py`.
- **External tests**: `e2e_playwright/agent_api_interact_test.py` has two
  `@pytest.mark.external_test` tests using the `app_page` fixture (`app_target.page` after
  load), `page.request` (no `Origin`), `build_app_url(app_base_url, ...)`, `max_redirects=0`,
  and a tolerance for headers a host adds. `app_target.locator(...)` works for both top-level
  and iframe-hosted apps. Host CSP: the local `iframed_app` fixture (`conftest.py:888`)
  serves `index.html` under a strict `default-src 'none'` CSP via request interception, which
  is local-only. `mega_tester_app_test.py::test_mega_tester_app_in_iframe` already loads the
  shell under that CSP and fails on any unexpected console error, so it covers the new link
  locally for free. In external host mode (SiS), the host's own CSP applies to any external
  test.
- **Route test harness**: `starlette_agent_routes_test.py` has `_client(runtime, enabled=...)`
  for a mocked `interact`, and `_served_app(tmp_path, script, overrides, base_url=...)` for a
  real `Runtime` behind the agent, media, and static routes. `starlette_app_test.py::
  test_agent_api_route_answers_instead_of_the_app_html` (line 1366) checks the full app,
  production static mount included.
- **JSON Schema tooling**: `jsonschema` 4.26 (with `referencing`) is always installed, because
  `altair>=5` (a hard Streamlit dependency) requires `jsonschema>=3.0`. No test imports it yet.
  `openapi-spec-validator` is not available, and the OAS 3.1 meta-schema is not bundled.
  **Verified in `work-tmp/pr6-scratch/check_validation.py`**: every prototype component schema
  passes `Draft202012Validator.check_schema`; `referencing.Registry` with the whole document
  as a `DRAFT202012` resource resolves every `#/components/schemas/...` ref; and validating a
  develop-shaped error with code `wait_timed_out` against the prototype's `Error` schema fails,
  which shows the conformance test catches drift.

## 3. Files to create or modify

### Backend (production)

| File | Change |
| --- | --- |
| `lib/streamlit/runtime/agent/protocol.py` | **New** (~850 lines, mostly prose). The port; see §5. |
| `lib/streamlit/web/server/starlette/starlette_agent_routes.py` | Schema route; `Link` on every response; relative `servers` URL; module and `create_agent_routes` docstrings. |
| `lib/streamlit/runtime/agent/interaction.py` | Make the request-shape constants public and use them in the validator: `REQUEST_FIELDS` (ordered tuple `("session_id", *_ACTION_FIELDS)`), `TRIGGER_FIELDS = ("key", "value")` (replacing the literal in `_refuse_malformed_writes`), `CONTEXT_FIELDS = ("timezone", "locale")` (replacing the literal and the hard-coded "Supported:" list in `_parse_context`), `MAX_LOCALE_LENGTH`, `LANGUAGE_TAG`. |
| `lib/streamlit/runtime/agent/snapshot.py` | Add `SnapshotStatus: TypeAlias = Literal["ready", "error"]` and annotate the `status` expression with it, so the `status` enum is derived. |
| `lib/streamlit/runtime/agent/__init__.py` | Docstring: "``protocol`` builds the OpenAPI document served at ``/_stcore/agent/openapi.json``." |
| `lib/streamlit/web/server/starlette/starlette_app.py` | Comment at line 189: "routes", both of which answer when the API is off. |
| `lib/streamlit/config.py` | Remove `visibility="hidden"` from `server.enableAgentApi`, `agentWaitTimeout`, `agentSessionTTL`, `agentMaxSessions`. Expand the `enableAgentApi` description (§6.4). `agentPreviewRows` stays hidden. |

### Frontend

| File | Change |
| --- | --- |
| `frontend/app/index.html` | `<link rel="service-desc" href="./_stcore/agent/openapi.json" />` in `<head>`, with a short comment; the expanded `<noscript>` without MCP (§6.3). |
| `frontend/app/src/IndexHtml.test.ts` | **New**. Vitest in the `FontPreload.test.tsx` style (§7.3). |

### Tests

| File | Change |
| --- | --- |
| `lib/tests/streamlit/runtime/agent/openapi_validation.py` | **New** test helper (not collected, like `run_gate.py`): `schema_validator(document, name)` and `iter_refs(document)`. |
| `lib/tests/streamlit/runtime/agent/protocol_test.py` | **New**: document-level tests (§7.1). |
| `lib/tests/streamlit/web/server/starlette/starlette_agent_routes_test.py` | Schema route, `Link`, the relative-server resolution, and the conformance test (§7.2). |
| `lib/tests/streamlit/web/server/starlette/starlette_app_test.py` | Extend line 1366's test: `openapi.json` answers through the full app with the API off, and a POST to it is a 405 that is not HTML. |
| `lib/tests/streamlit/config_test.py` | Replace `test_agent_api_options_are_hidden_with_their_defaults` with a test that checks the four options are visible, `agentPreviewRows` is hidden, and all defaults are unchanged. |
| `e2e_playwright/agent_api_interact_test.py` | One new `@pytest.mark.external_test` test (§7.4); module docstring mentions the description. |

### Docs in this repo

| File | Change |
| --- | --- |
| `lib/streamlit/AGENTS.md` | "Agent API element descriptions": drop "(a hidden option)"; mention `GET /_stcore/agent/openapi.json`. Regenerate the `.cursor`/`.github` copies (the pre-commit hook does it). |
| `.claude/skills/understanding-streamlit-architecture/references/backend.md` | Line 192: add `/_stcore/agent/openapi.json` (GET, always answers) and drop "hidden". Line 204: mention the `Link` header and the schema route. |
| `lib/streamlit/.agents/skills/developing-with-streamlit/references/testing.md` | *Recommended, reviewer's call*: a ≤10-line subsection after "What AppTest can and cannot do", titled "Checking a running app without a browser" (§6.5). The file is 332 lines, so it stays under the 500-line limit. No new reference page and no `SKILL.md` routing change. |

### Docs repo (docs.streamlit.io, separate PR, not here)

Protocol reference (link to the served `openapi.json`, and render it); coverage matrix (from
the spec's "Data, charts, and media in v1" and "What v1 does not support" tables); authoring
guide ("write `key=`, explain the app in the app"); verification guidance next to AppTest and
Playwright; a deployment and security page (enabling the API means applying the
identity-header policy to `/_stcore/agent/` too, sticky sessions behind replicas, Community
Cloud discovery caveat). The config reference regenerates from `config.py`, so the four
options appear there once visible.

## 4. Ordered implementation steps

1. **Public validator constants** (`interaction.py`) and `SnapshotStatus` (`snapshot.py`). No
   behavior change. Run `uv run pytest lib/tests/streamlit/runtime/agent`.
2. **Port `protocol.py`** per §5. Keep only `build_openapi_document` public. Everything else
   is used only inside the module, so it gets a `_` prefix (lib/AGENTS.md). The MCP follow-up
   can make `_schemas()` and the descriptions public when it needs them.
3. **Route changes** (§6.1, §6.2): the schema route, the `Link` wrapper, the server URL, the
   docstrings. Update the `starlette_app.py` comment.
4. **Unit tests**: the `openapi_validation.py` helper, `protocol_test.py`, the route tests, the
   app test.
5. **Config visibility and descriptions**, and the `config_test.py` update.
6. **`index.html` and `IndexHtml.test.ts`**. Run `make frontend-fast` and check the built
   `lib/streamlit/static/index.html` keeps the link and the hint verbatim.
7. **In-repo docs**: `lib/streamlit/AGENTS.md` (then regenerate), `backend.md`, the package
   docstring, and the optional skill subsection.
8. **E2E**: the new external test. Run `make run-e2e-test e2e_playwright/agent_api_interact_test.py`
   and `make run-e2e-test e2e_playwright/mega_tester_app_test.py` (the CSP iframe test).
9. `make check`. Merge `origin/develop` first (CI lints the PR merged with develop).
10. **Product review package**: the `<noscript>` text, the ported prose (render the document
    and paste the descriptions), and the disabled-document shape. Before merge, rerun the
    prototype's QA plan and an agent trial against the head of the stack (impl plan,
    Mechanics).
11. Docs-repo PR (separate).

## 5. Port map: prototype `protocol.py` → develop

General rule: **delete `ERROR_CATALOG` and `error_status`**, since they live in `errors.py`.
Every enumeration is built by iterating the source `Literal` or catalog, with prose looked up
per value, so a new value without prose raises `KeyError` while the document is built (any
test that builds it fails). Stale prose entries are caught by `protocol_test.py`.

Imports, following lib/AGENTS.md's prefer-module-imports rule:

```python
from typing import Any, Final, get_args
from streamlit import version
from streamlit.elements.lib import agent_data, agent_spec
from streamlit.runtime.agent import errors, interaction, snapshot
from streamlit.runtime.state import query_params as query_params_state
```

`agent_spec.ActionKind`, `agent_spec.SupportReason`, `agent_data.UnavailableReason`, and
`errors.AgentErrorCode` are runtime `Literal` objects, so `get_args` works. All of these
modules are already imported by the route module, so nothing new joins `import streamlit`.

| Prototype constant / part | Develop change |
| --- | --- |
| Module docstring | Drop "its error catalog and". Keep the rationale paragraphs (envelope only, the snapshot is the schema). Rewrite the last paragraph to list what is derived: `ERROR_CATALOG`, `interaction.REQUEST_FIELDS`/`TRIGGER_FIELDS`/`CONTEXT_FIELDS`/`MAX_LOCALE_LENGTH`/`LANGUAGE_TAG`, `SupportReason`, `ActionKind`, `UnavailableReason`, `SnapshotStatus`, `SCHEMA_VERSION`, and the query-string limits. |
| `_NODE_DESCRIPTION` | Keep. Append: "URLs in `props`, such as an image's `url`, are relative to the request, like `data.url`." (Develop's `rebase_media_urls` covers `/media` and `/app/static`, tested by `test_media_urls_resolve_against_the_request_under_a_base_path`.) |
| `_KEY_DESCRIPTION` | Keep. Append, from develop's `not_on_page` message in `widget_writes._require_actionable`: "A generated key changes when the widget's parameters do, such as a slider's bounds, so after such a change find the element again by its `label` in `actions`." |
| `_REQUEST_EXAMPLES` | Keep. A test validates every example against `InteractRequest`. |
| `build_openapi_document(...)` | Signature `(*, interact_path, schema_path, server_url, enabled: bool)`. Drop `mcp_path`, the MCP description suffix, `_UNAVAILABLE_NOTICES` (one entry, so a bool is enough), and `_MCP_PATH_ITEM`. `x-streamlit-agent-api: "available" \| "disabled"`. `x-streamlit-version` from `version.STREAMLIT_VERSION_STRING`, enabled only. The `202` response says `wait_timed_out`. Disabled shape: §6.6. `servers[0].description` rewritten (§6.1). |
| `_MCP_PATH_ITEM` | Delete. |
| `_DISABLED_NOTICE` | Keep. Write the CLI flag as `--server.enableAgentApi=true`, consistent with the e2e modules and AGENTS.md. "`POST` to the interact path returns `403 not_available`" still holds (`interact_endpoint`). |
| `API_DESCRIPTION` | Keep verbatim. It never contained the MCP text, which was appended in `build`. |
| `INTERACT_DESCRIPTION` | `server.agentRunTimeout` → `server.agentWaitTimeout`, `run_timed_out` → `wait_timed_out`. Replace "Any other request gets `session_busy` until then." with "Any other request gets `session_busy` while that run is still going; once it has finished, another request runs instead, and the timed-out run's result is not returned." (`_run_interaction`: `pending` with `not app_session.is_settled` → `session_busy`; settled → `session.timed_out = None`.) The rest holds: the collecting retry (`_is_collecting_retry`), "the same request again" (`_action_key` digest), the creating-call caveat, a disconnect counting as timed out, identity binding, and `st.login` signed out. *Optional addition*: "The app reads each request's headers as `st.context.headers`, minus `Cookie`, `Authorization`, and `Proxy-Authorization`." (`_WITHHELD_HEADERS`) |
| `_ERROR_RESPONSE_DESCRIPTION` | Keep. |
| `schemas()` | Rename to `_schemas()`. Per schema below. |
| → `InteractRequest.properties` | Build in `interaction.REQUEST_FIELDS` order from a prose dict. Keep `additionalProperties: False`. |
| → `session_id` | Keep. |
| → `widget_state` | Keep the structure. Develop deltas, each backed by `widget_writes.py`: (a) `null` inside a list is refused (`_check_json_type`); (b) a label several options share is refused with `invalid_value` (`_validate_options`; also in the spec's "What v1 does not support"); (c) `st.datetime_input`/`st.time_input` take any ISO 8601 layout and refuse text that is not ISO (`_iso_text_to_wire`); (d) generalize the `null` sentence to the develop flag: "`null` resets a widget to its default, unless its node has `clearable: true`: a browser user can empty it, and `null` does. `[]` clears a list."; (e) "Checks only a browser runs, `required` and `validate`, are not applied." (spec's unsupported table); (f) optional: sending one widget under both its key and its element ID is `invalid_request`. Before porting each "applied as the app applies it" claim (an out-of-range number, a malformed `st.date_input` date or color, a short slider range resets; a fraction to an integer `st.number_input`/slider truncates, which `widget_writes_test.py:411` confirms, while `pagination` refuses at `:419`; `max_chars` cut; a reversed range kept), find the test that pins it in `widget_writes_test.py` or `interaction_integration_test.py`, and drop any claim no test backs. "Keys in an open `st.dialog` go on their own" stays. |
| → `trigger` | Keep ("Omit the field to fire nothing; `{}` is malformed" matches `require_trigger_key`). |
| → `page` | Keep. Append: "An unknown one is refused with `unknown_page` before anything runs, except on a creating call: there the app first runs its default page, and the error carries the `session_id` to continue with." (`_resolve_page` / `_verify_page_exists`) |
| → `query_params` | Keep (the default-equal-ignored rule holds: `session_state._seed_widget_from_url` clears a parameter equal to the default). Append derived limits: `f"At most {query_params_state.CLIENT_STATE_QUERY_STRING_MAX_FIELDS} values and {...MAX_LENGTH} characters once encoded."` (`_encode_query_params`). Optionally: "one its widget cannot take is dropped." |
| → `context` | Properties in `interaction.CONTEXT_FIELDS` order. `locale`: `maxLength: interaction.MAX_LOCALE_LENGTH`, `pattern: f"^(?:{interaction.LANGUAGE_TAG.pattern})$"` (an ECMA-262-compatible anchored form; Python's `fullmatch` is anchored, and JSON Schema patterns are not), and drop `minLength: 1`, which the pattern implies. Description: add "and `st.context.timezone_offset`, derived from the timezone", plus "`{}` clears both". The rest holds (`session.context_info if parsed.context is None else parsed.context`). |
| → `Trigger` | `properties` from `interaction.TRIGGER_FIELDS`. `required: ["key"]`. Prose holds (chat input text; menu-button option; buttons and a dialog's dismiss take none, per `_encode_trigger`). |
| → `Snapshot.required` | Keep; it matches `build_snapshot`'s keys. |
| → `Snapshot.status` | `enum: list(get_args(snapshot.SnapshotStatus))`. Append: "A script that failed to compile leaves the previous page in the tree with the error, and `actions` empty until it compiles." (`build_snapshot` compile-error branch) |
| → `Snapshot.actions` | Replace the last sentence: "An element that is disabled, has a `support` reason, or is in a closed dialog is in the tree but not here." (`_record_element_state` → `actionable`) |
| → `Snapshot.undescribed_types` | Add the example: "such as an element replayed from an `st.cache_data` entry a browser session filled". |
| → `Snapshot.observed_at`, `page`, `pages`, `query_params`, `tree` | Keep (verified against `build_snapshot` and `_pages`; the default page's `url_path` is `""`, from `StreamlitPage.url_path`). |
| → `Node.type` | "…or one of the root container names …; or, for an element listed in `undescribed_types`, its payload name." |
| → `Node.props` | Append: "A widget bound to the URL reports `bind`, and its key names the `query_params` entry that sets it." (`_note_bind`) |
| → `Node.value` | Append: "A trigger with a payload reports it only in the snapshot of the run it fired." (`_attach_value`) |
| → `Node.support` | `enum` from `get_args(agent_spec.SupportReason)` (already so). **Rewrite** `read_only_in_v1` → `action_unsupported`, in the spec's wording: "`action_unsupported`: a browser user can act on the element, and this interface only reports that: data editor edits, uploads and recordings, deferred downloads, and dataframe and chart selections and dataframe button columns where the app enabled them." Add: "A container's reason applies to everything inside it." Build the bullets from a `dict[str, str]` keyed by reason, iterating `get_args`. |
| → `Node.clearable` | **New property**: `{"type": "boolean", "description": "`true` when a browser user can empty the widget, such as an `st.selectbox` with `index=None`: `null` then clears it rather than resetting it to its default. Absent otherwise."}` (`_base`) |
| → `Node.form_id` | Keep. |
| → `Node.fragment` | Rewrite the cross-region sentence for develop's refusal (`widget_writes.resolve_fragment`): "Keys all in one fragment rerun only it, leaving the rest of the page as it was; keys across regions rerun the whole app. An open dialog's keys go on their own, apart from keys outside it and keys in a fragment inside it, since a whole-app rerun would close the dialog and discard what was sent to it: such a request is refused with `cross_dialog_batch`. A dialog node carries the fragment of the code that opened it, and its contents the dialog's." |
| → `ElementData.columns` | "A pandas index the data carries is a column, an unnamed one as `__index_level_0__`, even when `hide_index` hides it; a default range index is not." (`snapshot_data_test.py:197-216`) |
| → `ElementData.row_count` | Add: "Absent for a lazily loaded table whose source does not know its size." (`arrow._lazy_dataframe_data`) |
| → `ElementData.unavailable` | `enum: list(get_args(agent_data.UnavailableReason))`, with the bullet prose per reason from a dict. `lazy_loading`: "`row_count` is the full table's when its source knows it". The other bullets hold. |
| → `ElementData.spec` | **Rewrite**; the prototype's "Absent for `map`, whose data is the table it plots" is wrong on develop (`map.py:323` passes `raw_spec(map_proto.json)`, and `test_a_map_reports_the_deck_gl_spec_its_browser_renders`). New: "A chart's or map's own specification: the Vega-Lite spec of Altair and the built-in charts, the Plotly figure, the ECharts option, or the Deck.gl spec of `pydeck_chart` and `map`. A figure, option, or Deck.gl spec holds the plotted values itself, with Plotly's base64 typed arrays expanded into numbers, so its block is `complete`; a Deck.gl layer can still name a URL its browser fetches, which is not fetched here. A Vega-Lite chart's table is in `columns`, `preview`, and `url` instead." |
| → `ElementData.spec_omitted`, `preview`, `url`, `complete` | Keep (`plotly_chart._plotly_data`; `../../media/<id>` matches `_encode_snapshot`). |
| → `Action` | `kind` enum from `get_args(agent_spec.ActionKind)`. `label`: add "An element without one, such as `st.feedback` or `st.chat_input`, has no `label`." |
| → `Page` | Keep. |
| → `Error` | Description: `run_timed_out` → `wait_timed_out`. `code.enum`: `list(errors.ERROR_CATALOG)`, in catalog order (grouped by meaning; the prototype sorted alphabetically). `code.description`: one line per code in the same order, `- \`{code}\` ({status}): {meaning}`. `pages` holds (`error_response` merges `details` into `error`). `session_id` holds: it appears on `wait_timed_out` and on errors from a creating call after its session exists (`interact`'s `except AgentRequestError`). |

Develop names the prose must not reintroduce: `run_timed_out`, `agentRunTimeout`,
`read_only_in_v1`, `unknown_file`, `result_too_large`, `mcp`. `protocol_test.py` checks that the
rendered document contains none of them.

## 6. Key decisions and trade-offs

### 6.1 Relative `servers` URL and paths (follows the spec)

- `interact_path = make_url_path(base_url or "", _ROUTE_AGENT_INTERACT)` and
  `schema_path = make_url_path(base_url or "", "_stcore/agent/openapi.json")` are the `paths`
  keys, base path included.
- `server_url = "/".join([".."] * (_ROUTE_AGENT_INTERACT.count("/") + _base_segments(base_url)))`.
  Count segments the way `make_url_path` builds the path: `len(b.strip("/").split("/")) if
  b.strip("/") else 0`. This counts an empty inner segment (`a//b` → 3), which URL resolution
  also counts. The prototype's `if segment` filter would miss it. Results: `""` → `../..`,
  `"base"`/`"/base/"` → `../../..`, `"a/b"` → `../../../..`. Comment why it climbs past the app
  root: the documented paths include the base path.
- Resolution (checked with `urljoin`): from `https://h/~/+/base/_stcore/agent/openapi.json`,
  `../../..` → `https://h/~/+/`. **Caveat**: the resolved server always ends in `/`, and
  OpenAPI joins paths by plain concatenation, so a strictly literal client builds
  `https://h/~/+//base/_stcore/agent/interact`. Streamlit refuses that path (400 from the static
  handler's `//` guard, or 404 in dev). Common clients strip the trailing slash first
  (swagger-client's base-URL builder; httpx's `base_url` merge), and the trials' agents managed.
  Keep the spec's form, and make the `servers` description say how to join: "Relative to this
  document's URL. Resolve it against the URL you fetched this document from, which gives the
  URL the documented paths sit under, ending in `/`, then append each path without its leading
  `/`. Resolving the paths against the origin instead skips any prefix a proxy strips, such
  as a hosting platform's, and reaches the platform rather than the app." The route test pins
  this resolution (§7.2). See Open question 3.

### 6.2 The schema route and `Link`

- `Route(schema_path, schema_endpoint, methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])`,
  with HEAD added by Starlette. A method other than GET or HEAD gets
  `Response(status_code=405, headers={"Allow": "GET, HEAD"})`, so the answer never depends on
  the static mount (§2).
- Body: `_render_json(document)`, built and rendered **once, lazily on the first request**,
  and cached in the closure. The document is ~40 KB, fixed per process (`enabled` is already
  read once at route creation), so there is no per-request encoding and no startup cost for
  apps nobody queries. Headers: `Content-Type: application/json` (what web-fetch tools expect)
  and `Cache-Control: no-cache` (prototype), because the document changes when the API is
  turned on and with each release.
- No Host allow-list or `Origin` check on the schema route: it is documentation, and the app's
  own `index.html` is served without those checks. No CORS headers (spec: the routes send
  none).
- **`Link: <openapi.json>; rel="service-desc"` on every response from both routes**,
  through one wrapper rather than per branch. Rename the current `interact_endpoint` body to
  `answer_interact(request)`, and have the registered endpoint do
  `response = await answer_interact(request); response.headers["Link"] = _SERVICE_DESC_LINK;
  return response`. This covers 405, the disconnect 400, `not_available`, every catalog error,
  and success. The prototype missed the 405. Apply the same wrapper to the schema route, so the
  invariant "every `/_stcore/agent/` response links the description" is one rule and one test.
  On the document itself the link points at itself, which is harmless. RFC 8288 resolves the
  relative target against the request URL, so `<openapi.json>` from
  `…/_stcore/agent/interact` reaches the document behind any prefix. Hosts may strip the header
  (Community Cloud does), which is why the document and the HTML are self-describing. E2E
  therefore does not assert it.

### 6.3 `index.html`

- `<head>`: `<link rel="service-desc" href="./_stcore/agent/openapi.json" />`, after the font
  preload, with a 3-line comment (RFC 8631, always present, relative like the assets). Browsers
  do not fetch unknown rels, so no CSP directive is involved.
- `<noscript>`: keep the spec-quoted first sentence verbatim, then the prototype's text minus
  MCP. **Proposed wording, for product sign-off**:

  ```html
  <noscript>
    <p>You need to enable JavaScript to run this app.</p>
    <p>
      Reading this without a browser? Streamlit apps can also be read and operated
      as JSON over HTTP. That interface is built for AI agents and other programmatic
      callers, and it is the recommended way to use a Streamlit app without a browser:
      it returns the app's current contents as structured data, along with the
      interactions available next.
    </p>
    <p>
      Prefer it over browser automation, and do not scrape this page: the HTML you are
      reading is an empty application shell that carries none of the app's content.
    </p>
    <p>
      Start at <a href="./_stcore/agent/openapi.json">_stcore/agent/openapi.json</a>
      under this app's URL, which describes the protocol, or reports that this app
      does not offer it.
    </p>
  </noscript>
  ```

  The path is spelled out in the text because many HTML-to-text extractors drop `href`s.
  Points for the reviewer: (a) the text claims a capability that is off by default; the last
  sentence hedges, but "can also be" could become "may also be"; (b) search engines that fail
  to render JavaScript may use `<noscript>` text as the snippet, so this paragraph could show
  up in search results for Streamlit apps where today the JavaScript sentence does.

### 6.4 Config visibility and descriptions

- Make `server.enableAgentApi`, `server.agentWaitTimeout`, `server.agentSessionTTL`, and
  `server.agentMaxSessions` visible (spec, Limits and configuration). Keep `agentPreviewRows`
  hidden. `server.trustedUserHeaders` stays hidden, as it is today; it is not part of this
  feature's launch.
- `enableAgentApi` description: add that `/_stcore/agent/openapi.json` describes the protocol
  and reports whether the API is on, and add the deployment note from the spec's Enablement
  section: "A proxy that strips client-supplied identity headers must also strip them from
  requests to `/_stcore/agent/`, not only from the WebSocket." Keep the "experimental" note.
  These descriptions are user-facing docs (`streamlit config show`, the generated config
  reference).

### 6.5 What docs land in this repo

Only what ships with the library or guides contributors: the config descriptions (§6.4), the
served document itself (the protocol reference agents read), `lib/streamlit/AGENTS.md` and its
generated copies, the architecture skill's `backend.md`, docstrings, and (recommended) a short
embedded-skill subsection in `testing.md`:

> **Checking a running app without a browser.** With `server.enableAgentApi` on, `POST {}` to
> `/_stcore/agent/interact` runs the app and returns what it renders as JSON, including widget
> values and the actions available; `GET /_stcore/agent/openapi.json` describes the protocol.
> Use it to confirm what a running app shows after a change; keep AppTest for automated tests.

Everything else goes to the docs repo (§3). This repo has no user-facing docs pages.

### 6.6 The disabled document (recommend a minimal one; product to confirm)

The prototype serves the **full** document with only the description swapped and the version
removed. Its notice nonetheless says "request this document again afterwards and it will
describe the whole protocol", and the success criterion says the route "only reports that the
API is disabled". Recommendation: the disabled document keeps `openapi`, `info` (with the
notice as its description and `x-streamlit-agent-api: disabled`, no `x-streamlit-version`),
`servers`, and both paths, but the interact operation documents only its `403` (`Error`), and
`components.schemas` holds only `Error` and `Page` (which `Error` references). It stays valid
OpenAPI, is a fraction of the size served by every app that never opted in, and keeps the
fingerprint small. Cost: about 15 lines more than the prototype. If product prefers the
prototype's form, drop the branch.

### 6.7 Deriving request fields without reaching into private names

`protocol.py` iterates the now-public `interaction.REQUEST_FIELDS`, `TRIGGER_FIELDS`, and
`CONTEXT_FIELDS` tuples (in validator order) to build `properties`, and reads
`MAX_LOCALE_LENGTH` and `LANGUAGE_TAG` for the locale constraints. These names are used outside
`interaction.py`, so making them public follows lib/AGENTS.md. The validator uses the same
tuples (`set(request) - set(REQUEST_FIELDS)`, …). A field added to the validator without prose
raises `KeyError` in every test that builds the document. `protocol_test.py` compares the
documented property sets against the tuples, and the route conformance test checks behavior:
an unknown field is refused by both the schema and the route.

### 6.8 Validation approach (no new dependencies)

`jsonschema` and `referencing` are guaranteed through `altair`. They give:
(1) structural OpenAPI 3.1 checks, hand-written; (2) `Draft202012Validator.check_schema` on
every component schema; (3) every `$ref` resolving through a `referencing.Registry` that holds
the document; (4) the strongest check, **real responses from a real runtime validated against
the served document's own schemas**, with every key a response carries required to be a
documented property. Alternative: vendor the official OAS 3.1 meta-schema
(`spec.openapis.org/oas/3.1/schema/2022-10-07`, Apache-2.0, ~1,400 lines of JSON) as a test
fixture (Open question 8).

## 7. Test strategy

### 7.1 `lib/tests/streamlit/runtime/agent/protocol_test.py` (new, plain pytest functions)

Build both documents through `protocol.build_openapi_document(...)`, parametrized
`enabled ∈ {True, False}`.

- `test_the_document_is_valid_openapi`: `openapi == "3.1.0"`; `info.title`/`version` are
  non-empty strings; `license.identifier == "Apache-2.0"` and no `url` (3.1 rule); `servers`
  has one relative URL (no scheme, does not start with `/`); every path starts with `/` and has
  no template; every operation has a unique `operationId` and non-empty `responses`, whose keys
  are `default` or 3-digit codes, each with a `description`; every media type has a `schema`;
  every component schema passes `Draft202012Validator.check_schema`; every `$ref` resolves.
- `test_every_catalog_code_is_documented_with_its_status`: `Error.code.enum ==
  list(errors.ERROR_CATALOG)`, and its description has a line `` - `code` (status): meaning ``
  for each. The `202` response exists, and `error_status("wait_timed_out") == 202`.
- `test_documented_request_fields_match_the_validator`: `InteractRequest`, `Trigger`, and
  `context` property names equal `REQUEST_FIELDS`, `TRIGGER_FIELDS`, and `CONTEXT_FIELDS`; all
  three have `additionalProperties: False`; locale `maxLength == MAX_LOCALE_LENGTH`; the
  `pattern` accepts `de-DE` and `zh-Hans-CN` and refuses `en_US.UTF-8` (the cases from the
  `LANGUAGE_TAG` comment), checked by validating against the schema; the `query_params` limit
  numbers appear in its description.
- `test_documented_enumerations_match_their_sources`: `support`, `kind`, `unavailable`, and
  `status` enums equal `get_args` of their Literals, and each prose dict has exactly those keys
  (no stale prose).
- `test_examples_match_the_request_schema`: each `examples[*].value` validates against
  `InteractRequest`.
- `test_the_disabled_document_only_reports_that`: no `x-streamlit-version`; `x-streamlit-agent-api
  == "disabled"`; the description is the notice and names `server.enableAgentApi`; the interact
  operation documents `403` and no `200`; there is no `Snapshot` component. Negative: the
  enabled document has `x-streamlit-version == version.STREAMLIT_VERSION_STRING`.
- `test_no_prototype_names_remain`: the rendered JSON contains none of `run_timed_out`,
  `agentRunTimeout`, `read_only_in_v1`, `unknown_file`, `result_too_large`, `mcp`.

### 7.2 `starlette_agent_routes_test.py` (extend)

- `test_the_schema_route_answers_with_the_api_on_and_off` (parametrize `enabled`): GET → 200,
  `application/json`, `Cache-Control: no-cache`, `x-streamlit-agent-api` per `enabled`; HEAD →
  200; `interact` mock not awaited, and `runtime.connect_session` not called with the API off.
- `test_other_methods_on_the_schema_route_are_not_allowed` (parametrize POST/PUT/PATCH/DELETE/
  OPTIONS): 405, `Allow: GET, HEAD`, not HTML.
- `test_every_agent_response_links_the_description`: one request per branch (interact 405,
  `not_available`, `host_not_allowed`, `origin_not_allowed`, `request_too_large`, invalid JSON,
  a mocked success, an `AgentRequestError`, `internal_error`, schema GET, schema 405). Each has
  `Link == '<openapi.json>; rel="service-desc"'`, and `urljoin(str(response.url), "openapi.json")`
  GETs a 200 document.
- `test_the_documented_server_and_paths_reach_the_routes` (parametrize `base_url ∈ {"", "base",
  "a/b"}`): GET the document under the base path. For the fetched URL and for the same URL
  behind a fake stripped prefix (`https://h/~/+/…`, a pure `urljoin`), `urljoin(doc_url,
  servers[0].url) + interact_path.lstrip("/")` equals the route URL. POSTing to the
  computed local URL reaches the mocked `interact`. Negative: resolving `interact_path` against
  the origin loses the prefix.
- `test_responses_match_the_served_openapi_document` (real runtime, `_served_app`): a script
  with a keyed selectbox, a slider range, a form with a submit button, `st.text_input(type=
  "password")`, a `st.file_uploader` (support), a dataframe over the preview limit, a line
  chart, a Plotly figure with a template (`spec_omitted`), `st.chat_input`, and
  `st.selectbox(index=None)` (`clearable`). GET the document, then validate a creating call
  (200 → `Snapshot`), a write (200), and refusals (`invalid_value`, `unknown_key`,
  `invalid_request` for an unknown field, `wait_timed_out` 202 via `run_gate`, `unknown_page`
  on a creating call with `session_id` and `error.pages`) against `Snapshot`/`Error`. Walk the
  tree and assert each node's keys ⊆ `Node.properties`, each `data` block's keys ⊆
  `ElementData.properties`, and each error body's keys ⊆ the documented ones. Use
  `openapi_validation.schema_validator`. This is the test that proves the document matches
  behavior, and it would have caught `clearable` and the map `spec`.

### 7.3 Frontend: `frontend/app/src/IndexHtml.test.ts` (new)

Read `../index.html` as `FontPreload.test.tsx` does:

- exactly one `link[rel='service-desc']`, whose `getAttribute("href")` is
  `./_stcore/agent/openapi.json` (relative; the regression to catch is someone making it
  absolute, as `/favicon.png` is);
- `new URL(href, base)` for `https://h/`, `https://h/page2`, `https://h/~/+/base/`, and
  `https://h/~/+/base/page2` resolves to `<root>/_stcore/agent/openapi.json`;
- the `<noscript>` text contains "You need to enable JavaScript to run this app.", the path
  `_stcore/agent/openapi.json`, and not `mcp`.

### 7.4 E2E: `e2e_playwright/agent_api_interact_test.py` (one new external test)

`@pytest.mark.external_test` `test_the_app_links_a_description_that_reaches_the_api(app_target, app_base_url)`:

1. The shell has loaded, which `app_target` guarantees. In external host mode it loaded under
   the host page's CSP, which is the "host CSP" case. Locally, the strict-CSP iframe case is
   already covered by `mega_tester_app_test.py::test_mega_tester_app_in_iframe` (console
   errors fail it).
2. `expect(app_target.locator("link[rel='service-desc']")).to_have_attribute("href",
   "./_stcore/agent/openapi.json")`, and the `<noscript>` contains the path.
3. `app_target.page.request.get(build_app_url(app_base_url, path="/_stcore/agent/openapi.json"))`
   → 200 JSON, `x-streamlit-agent-api == "available"`, `openapi` starts with `3.1`.
4. Resolve `servers[0].url` against that URL, append the `post` path without its leading `/`,
   POST `{}` with `max_redirects=0` → 200 snapshot. This proves the relative server URL works
   through the host's prefix and `server.baseUrlPath`. Negative: the response is not HTML.
   Do not assert `Link` (hosts strip it).

`assessing-external-test-risk` verdict: **Yes**. Triggered categories: 1 (new route,
`baseUrlPath`-relative URLs), 8 (resource discovery in the served HTML), and 11 (HTML under a
host CSP). With the API off, nothing more is needed in e2e: `starlette_app_test.py` exercises
the production static mount. An optional cheap check in `web_server_test.py` (local server, API
off) could GET the document and assert `disabled`, but it duplicates the unit test.

### 7.5 Commands

`uv run pytest lib/tests/streamlit/runtime/agent/protocol_test.py
lib/tests/streamlit/web/server/starlette/starlette_agent_routes_test.py
lib/tests/streamlit/web/server/starlette/starlette_app_test.py lib/tests/streamlit/config_test.py`;
`cd frontend/app && yarn test src/IndexHtml.test.ts` (or `make frontend-tests`);
`make frontend-fast`; `make run-e2e-test e2e_playwright/agent_api_interact_test.py`;
`make run-e2e-test e2e_playwright/mega_tester_app_test.py`; `make check`.

## 8. Open questions

1. **`<noscript>` wording** (§6.3), including "can" vs "may", and the search-snippet risk.
   Needs product sign-off.
2. **Disabled document shape** (§6.6): minimal (recommended) or the prototype's full
   document.
3. **`servers` and literal concatenation** (§6.1): keep the spec's `../..` with the
   paths including the base path, plus the clearer join instruction (recommended), or switch to
   a form that also survives literal concatenation (`servers: "../agent"` with paths
   `/interact` and `/openapi.json`; independent of the base path, but the paths stop showing the
   full URL, and that is a spec change).
4. **Validating the newly public limits**: the PR 3 plan says each option refuses anything but
   a whole number greater than zero. Develop has no such check, and `agentMaxSessions=0` or
   `agentWaitTimeout=0` silently breaks the API. Add a `_check_agent_api_limits()` beside
   `_check_conflicts` in this PR (~20 lines and a test), or as a follow-up?
5. **Embedded skill mention** (§6.5): include the short `testing.md` subsection now, or wait
   until the docs page exists?
6. **Effective limits in the prose**: state the configured `agentWaitTimeout` and TTL ("currently
   30 seconds") so an agent can set its client timeout? Recommendation: no for PR 6; port the
   prose with names only.
7. **`Link` on the schema route itself** (§6.2): recommended, for one uniform rule.
8. **Vendored OAS 3.1 meta-schema** (§6.8): structural checks plus behavior conformance
   (recommended), or also vendor the official schema as a test fixture.

## 9. Considered and not done

- A helpful body on the interact 405 for GET-only web tools: `Link` already points there, and
  it is not in the spec.
- CORS or Host checks on the schema route (§6.2).
- Building the document per request (§6.2).
- `application/openapi+json` as the content type: `application/json` is what fetch tools
  handle.
