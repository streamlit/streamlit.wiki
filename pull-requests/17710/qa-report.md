# QA Report: Agent API PR 6 (protocol description, discovery, and launch)

## Summary
- **Date:** 2026-10-27
- **Branch:** `worktree-zazzy-humming-peacock` (uncommitted changes on `develop` @ `bb4fda3827`)
- **Total automated checks:** 349 (295 pass on first run, 24 flagged, 30 informational probes)
- **After triage:** 337 pass, 12 real failures from **3 distinct issues**, plus 9 lower-priority observations
- **Blocked:** none. Community Cloud (`/~/+/` prefix, stripped `Link`) can't be reached locally, so it was simulated with `urljoin`.

Of the 24 flagged checks, 12 were not product bugs:
- 6 HEAD `Content-Length` mismatches came from gzip in the test harness. `curl -I` shows HEAD and GET agree: 25906 bytes plain, 9141 gzipped.
- 1 timeout check (P16b) polled too few times. Re-tested and passing in `qa_timeout.py`.
- 4 browser console 404s come from the frontend's existing base-path probe (`<page>/_stcore/health` and `host-config`), not from PR 6.
- 1 locale-pattern mismatch is a quirk of Python's `jsonschema`, not of the document. See O8.

## Overall status
**PASS with issues.**

The core contract holds:
- The document is valid OpenAPI 3.1. It passes the official `openapi-spec-validator` and every component schema passes the Draft 2020-12 meta-schema.
- All `$ref`s resolve.
- Enumerations and statuses match the code, and every observed HTTP status matches the documented one.
- Every response from a realistic 4-page app validated against the document's own schemas with zero undocumented keys. That is 105 responses in the conformance run plus the extra runs.
- Every one of 21 `Link` scenarios carries the header, and it resolves to the document.
- No 405 is HTML.
- With the API off, no script runs and no session is created.
- Config visibility and validation work.
- The app loads in Chromium and WebKit with the new `index.html`.

Each testable prose claim was tried, and each behaved as described. The issues below are about discovery from page URLs, interoperability, and one validator leniency.

## Issues found (ranked by severity)

### Issue 1 (Medium): the text hint, followed from a page URL, leads to the app's HTML with `200`
- **Test IDs:** A1-naive (`/forms`, `/a/b/chat`), S7 (`/forms/_stcore/agent/openapi.json`, `/x/y/_stcore/agent/openapi.json`)
- **Description:** The `<noscript>` hint spells out the path for text-only readers: "Start at _stcore/agent/openapi.json under this app's URL". Many HTML-to-text extractors drop the `href`; that's why the path is spelled out. Users share page URLs of multipage apps, such as `https://host/forms`.
  - An agent that appends the spelled-out path to the URL it was given requests `/forms/_stcore/agent/openapi.json`.
  - In production that path falls through to the static SPA fallback. It returns `index.html`, the same empty shell, with `200 text/html` and no `Link`.
  - This is exactly the "failure that reads as success" the spec's Discovery section says the always-registered route exists to prevent.
  - The `<link rel="service-desc">` (resolved as a URL) and the `<a href>` both work. Only the textual instruction misleads.
  - Under `make debug` the same URL is a `404 text/plain`, because Vite proxies `.*/_stcore/.*`. So this only shows in production.
- **Steps to reproduce:**
  1. `streamlit run work-tmp/pr6-qa/app.py --global.developmentMode=false --server.headless=true --server.port=8911 --server.enableAgentApi=true`
  2. `curl -s http://localhost:8911/forms | grep "Start at"` shows the hint.
  3. `curl -s -o /dev/null -w '%{http_code} %{content_type}\n' http://localhost:8911/forms/_stcore/agent/openapi.json`
- **Expected:** A JSON document, a redirect to it, or at least a non-2xx that doesn't look like success.
- **Actual:** `200 text/html; charset=utf-8`, the app shell again. The same happens under a base path: `/a/b/chat/_stcore/agent/openapi.json` → `200 text/html`.
- **Evidence:** `work-tmp/pr6-qa/logs/agent-transcript.txt`, `results-agent.json`, `results-routes.json` (S7).
- **Notes:**
  - `starlette_static_routes._RESERVED_STATIC_PATH_SUFFIXES` already reserves `_stcore/health` and `_stcore/host-config`, so `/x/_stcore/health` is a 404. The frontend's base-path probe relies on that.
  - Adding `_stcore/agent/openapi.json` (and `_stcore/agent/interact`) there makes the page-prefixed form a 404. A 308 to the root document would be friendlier.
  - Alternatively, reword the hint: "at the app's root URL, for example `<root>/_stcore/agent/openapi.json`", not "under this app's URL".

### Issue 2 (Low-Medium): literal OpenAPI server+path joining gets `400 Bad Request`, even with no base path
- **Test IDs:** S6a-literal through S6f-literal (all 6 server configs)
- **Description:** OAS 3.1 says a path "is appended (no relative URL resolution) to the expanded URL" of the server.
  - The relative server `../..` resolves to a URL ending in `/` (`http://h/`). So a client that follows the spec literally builds `http://h//_stcore/agent/interact`.
  - The static handler's double-slash guard answers that with `400 Bad Request` (`text/plain`, no `Link`). With `baseUrlPath=a/b` the URL becomes `http://h//a/b/_stcore/agent/interact` and gets the same 400.
  - The `servers[0].description` tells readers to strip the leading `/`, and models that read it cope (the agent walkthrough passed).
  - Generic tooling depends on the client:
    - `swagger-client` 3.35.6 (behind Swagger UI) strips the trailing slash and succeeds (200, with and without a base path).
    - `openapi-client-axios` 7.6.0 doesn't resolve the relative server at all (`TypeError: Invalid URL`).
  - This is the plan's open question 3. It's logged here with evidence that the literal form fails on every configuration.
- **Steps to reproduce:**
  1. Start the server from Issue 1.
  2. `curl -s -X POST http://localhost:8911//_stcore/agent/interact -d '{}' -w ' %{http_code}\n'`
- **Expected (strict OAS reading):** the operation is reached.
- **Actual:** `Bad Request 400`.
- **Evidence:** `results-routes.json` (S6*-literal); `work-tmp/pr6-qa/oas_clients.mjs` output in this report's Notes.

### Issue 3 (Low): `{"session_id": null}` silently creates a new session; the document types `session_id` as a string
- **Test ID:** N1 (conformance)
- **Description:** The validator treats an explicit `null` as "absent" for every optional field (`interaction.py`: `session_id is not None and not isinstance(...)`, and `trigger` "present means not None").
  - So `{"session_id": null}` is a creating call. It returns `200` with a brand-new `session_id`.
  - The document says `session_id` is `type: string`, and that "An unknown or expired handle is an error, never a silent fresh start."
  - A client that lost its handle and serializes `None` gets exactly that silent fresh start. Its later `widget_state` calls then hit a session that has none of its state.
  - `null` for `trigger`, `widget_state`, `page`, `query_params` and `context` is also accepted (N2), which the documented types also forbid. That one is harmless.
  - The leniency was there before PR 6, but the new document now contradicts it.
- **Steps to reproduce:** `curl -s -X POST http://localhost:8911/_stcore/agent/interact -H 'Content-Type: application/json' -d '{"session_id": null}' | head -c 120`
- **Expected:** `400 invalid_request` (or `unknown_session`), as the document's type and prose imply.
- **Actual:** `200`, with `"session_id":"s_..."` for a new session.
- **Evidence:** `results-conformance.json` (N1, N2).

## Lower-priority observations (Low / informational)

| ID | Observation | Evidence |
|----|-------------|----------|
| O1 | **Config validation prints a 43-line Python traceback** before its clear last line, e.g. `RuntimeError: Invalid value for config option server.agentWaitTimeout: 0. It must be a whole number greater than zero.` Click-level errors (`2.5`, `abc`, `true` via CLI or env) get a clean 3-line `Error: Invalid value for '--server.agentWaitTimeout' ... is not a valid integer.` The existing `_check_metrics_user_attributes` behaves the same way, so the pattern isn't new. `streamlit config show` also crashes with that traceback when `config.toml` has a bad limit, so a user can't even inspect their config. | `logs/cli-server.agentWaitTimeout-0.txt`, C3b |
| O2 | **The config descriptions don't state the new minimums.** `streamlit config show` and the generated docs reference say nothing about "whole number ≥ 1" for `agentWaitTimeout`, `agentSessionTTL` and `agentMaxSessions`. | `logs/config-show.txt` lines 476-502 |
| O3 | **The document gives no effective limit values, but runtime messages do.** The 202 says "did not finish within 1 second", and `unknown_session` says "sessions end after 15 minutes". An agent that wants to set its HTTP timeout above `agentWaitTimeout` can't learn the value before its first timeout. This is plan open question 6. The document is built per process, so the configured values could be embedded. | P16a, L1-session |
| O4 | **Wording:** the `unknown_page` catalog line says "The response's `pages` lists the available ones", but the field is `error.pages`. The schema and the runtime message both say `error.pages`. | doc-on.json, P11a |
| O5 | **Undocumented runtime behavior:** a bound query parameter its widget can't take (`{"query_params": {"region": ["Mars"]}}`) is silently dropped. The response is 200, the widget keeps its value and `query_params` comes back `{}`. The prose doesn't mention it; the plan listed it as optional. | P12e |
| O6 | **Unknown `/_stcore/...` paths** such as `/_stcore/agent/openapi` (no `.json`) or `/_stcore/foo` get the app HTML with 200. This predates PR 6 and is listed for completeness next to Issue 1. | S7 |
| O7 | **The document sends no CORS headers,** so web-hosted OpenAPI viewers (for example Swagger Editor) can't load it cross-origin. This is by design (the spec says the routes send none). | design |
| O8 | **Python `jsonschema` accepts `"de-DE\n"`** for the `context.locale` pattern, because Python's `$` matches before a trailing newline. The server refuses it (`fullmatch`). Under ECMA-262 semantics, which JSON Schema mandates, the document's pattern is correct. This only matters for Python-side tests that check the pattern. | P13d |
| O9 | **`openapi-client-axios` can't use a relative `servers` URL.** It passes `../..` as axios `baseURL` and fails with `TypeError: Invalid URL`. This is that client's limitation; `swagger-client` works. Relevant to Issue 2. | oas_clients.mjs output |

## Test results

### Passed tests (grouped)
| Area | IDs | Notes |
|------|-----|-------|
| Document with API on/off, base `""`, `base`, `a/b` | S1, S2, S5a-d | 200, `application/json`, `Cache-Control: no-cache`, `Link`. On: `x-streamlit-agent-api: available`, `x-streamlit-version: 1.66.1`, 8 schemas, responses `200/202/default`, 25.9 KB. Off: `disabled`, no version (the version string appears nowhere in the disabled document), schemas `Error` and `Page` only, interact documents only `403`, 6.2 KB. |
| HEAD | S*-HEAD | 200, empty body, headers equal GET's (verified with curl: plain 25906 / gzip 9141) |
| Other methods on the document | S*-POST/PUT/PATCH/DELETE/OPTIONS (30 checks) | Empty 405, `Allow: GET, HEAD`, `Link`, never HTML. Also correct in dev mode (no static mount) and with `st.App` under uvicorn with the production static mount. |
| servers + paths resolution | S6a-f, BP | `../..`, `../../..`, `../../../..`. Resolving against the document URL and appending the path without its leading `/` reaches interact. Behind a simulated `/~/+/` prefix it gives `https://example.streamlit.app/~/+/base/_stcore/agent/interact`. Also checked for `baseUrlPath` spellings `/a/b/`, `base/`, `a//b` (5 `..`), and `my app`. |
| OpenAPI structure, schemas, refs | D1 (4 docs) + `openapi-spec-validator` (4 docs OK) | `openapi 3.1.0`, `license.identifier`, unique `operationId`s, every response has a description, every media type has a schema |
| Enumerations and examples | D5, D6 | Error enum equals `ERROR_CATALOG` in order, with one `- \`code\` (status)` line each. `support`, `kind`, `unavailable` and `status` equal their `Literal`s. All 4 examples validate. 12 codes observed live, each with its documented status. |
| Link on every response | L1 (21 checks), L2 | Success, 405 for GET/HEAD/PUT/PATCH/DELETE/OPTIONS, `not_available`, `host_not_allowed` (`--server.allowedHosts=localhost` + `Host: evil.example`), `origin_not_allowed`, listed-Origin text/plain, `request_too_large` (Content-Length and chunked), invalid JSON, NaN, array body, unknown field, `unknown_session`, `unknown_key`, `invalid_value`, `unknown_page` (later and creating), `wait_timed_out` 202, `session_busy`, `too_many_sessions` 429, schema GET/405/off, base-path 400. Each `Link` resolves (urljoin) to a 200 document. |
| API off | O1-*, O2, A1-off | POST `{}`, empty body, garbage, `widget_state`, and a 26 MB body all get 403 `not_available`. Run log 0 → 0, so no script ran. Interact GET/PUT give 405 with `Link`. The document reports `disabled` with the operator instructions. |
| Real responses vs document | R1, R-all, R-x | Dashboard (11 widgets, 409-row dataframe, line chart, plotly, map, expander, tabs, columns, metrics, table), forms (2 forms, 3 submit buttons), chat (chat_input, file_uploader), misc (dialog, fragment, disabled widget, clearable number_input, download, data_editor, raising button), extra app (time/datetime inputs, shared-label selectbox, color picker, required/validate form, menu button). Every 200 validates against `Snapshot` and every error against `Error`, with no key outside the documented `properties` (Node, ElementData, preview, columns, Action, Page, Error). |
| Prose: null / clearable / [] | P1a-l, P2a-d | `null` resets to the default (slider, selectbox, multiselect, date range); `clearable: true` on `index=None` and `value=None`, where `null` clears; `[]` clears a multiselect and a date range |
| Prose: adjustments | P3a-c, P4, P4b-c, P5a-c, P6, P9a, X13 | 7.9 → 7, 3.7 → 3, 6.0 → 6; reversed range `[80, 20]` kept; `[10.9, 50.2]` → `[10, 50]`; a short range resets; out-of-range number and slider reset; malformed date and color reset; `max_chars` cuts |
| Prose: refusals | P7b-e, P8a-b, P9b-e, P12f-g, P13d-f, P14, P15a-b, P17a/d/e, P20a-f, P22b, X10/X11 offsets, X12b, X15b, P-disabled2, P-chat-novalue, P-dlg-closed | Each refused with the documented code and an actionable message |
| Prose: forms, chat, dialog, fragment | P17b-g, P-chat*, P-dlg*, P10, P10b, P-frag* | Two submit buttons; fields keep their values; `clear_on_submit` not applied; `form_id`; chat value and no `label`; `cross_dialog_batch` for dialog + outside widget or trigger; dialog node fragment `None`, contents carry the dialog's fragment; a fragment key reruns only the fragment (run count unchanged); mixed keys rerun the app |
| Prose: navigation and query params | P11a-b, P12a-d, P12h, X5 | `unknown_page` later call (pages listed); creating call carries `session_id` + `pages`, and that session is usable; bound widget set on a creating call; a default-equal param is ignored; `{}` clears only unbound params; setting a bound widget drops its param |
| Prose: context | P13a-c | `st.context.timezone`, `locale`, `timezone_offset`; held when omitted; `{}` clears both; `"europe/berlin"`, `"Mars/Phobos"` and `"+02:00"` are refused, `"UTC"` is accepted |
| Prose: timeouts | P16a-i, L1-busy, P16d | 202 after 1.01 s with `session_id`; `session_busy` during the timed-out run; only-`session_id` and the same request again both collect it without a second click; once finished, a different request runs as new; after collection, a plain rerun; a creating call that times out is collected by `session_id`; a client disconnect is collected; a second collector gets `session_busy` |
| Prose: errors, password, data | P18, P19a-d, P21a-f, X1, X8, X9, X14 | Password never echoed, not even in the raw body. `data.url` (`application/vnd.apache.arrow.stream`) serves 125 rows = `row_count` = Orders metric. Line chart URL is complete. Plotly `spec_omitted: ["layout.template"]`. Map `spec` complete. Raising app gives 200 `status: error` with an uncaught exception, and the session stays usable. Compile error gives `status: error`, only the exception in `main`, `actions: []`, writes get `not_on_page`, and it recovers after the fix (matches the document). Every reported value sent straight back is accepted. Single-page app has one page, titled after its script. Headers arrive minus Cookie, Authorization and Proxy-Authorization, and cookies are empty. `required`/`validate` not applied. |
| Agent walkthrough | A1-data, A1-form, A1-dialog, A1-off | Knowing only the root URL (and a base path `a/b`), using only the document: set filters, read the metrics, fetch the full table through `data.url` and recompute the revenue exactly (91069), submit the form on another page, run the dialog flow. API off: the agent learns it is disabled. |
| index.html | H1 (8 URLs), H2, H3, H4, IndexHtml.test.ts (6 tests) | Link + noscript present in the built `lib/streamlit/static/index.html`, served at `/`, `/forms`, `/misc`, `/base/`, `/base/forms`, `/a/b/chat`, API on and off; each link resolves to the document. Chromium and WebKit load `/`, `/forms`, `/base/`, `/base/misc` with no console errors other than the existing 404 probe, the document is never fetched by the browser, and noscript isn't visible. Under `make debug` (Vite source index.html) the link is present and the doc is proxied. With JS disabled the hint shows and its link opens the document. |
| Config | C1, C2 (18), C3 (26), C4 (9), C5a-d | `config show` lists `enableAgentApi`, `agentWaitTimeout`, `agentSessionTTL`, `agentMaxSessions`, but not `agentPreviewRows`. 0, -1, 2.5, abc, true, `"10"` are refused through CLI, `config.toml` and env (exit 1 or 2). `STREAMLIT_SERVER_AGENT_WAIT_TIMEOUT=10` with `streamlit run` gives 202 after 10.0 s ("within 10 seconds"). CLI `agentMaxSessions=1` gives 429 and `agentSessionTTL=2` reclaims the session. `config.toml` `agentMaxSessions=1` + `agentPreviewRows=0` (empty preview, `complete: false`, `url` present) both apply. Huge values (1e20) are accepted and work. |
| Existing tests | pytest (359 passed), vitest IndexHtml (6), `make run-e2e-test e2e_playwright/agent_api_interact_test.py` (7 passed) | |

### Failed tests
| ID | Scenario | Issue | Evidence |
|----|----------|-------|----------|
| A1-naive (×2), S7 (×2) | Hint path appended to a page URL or deep URL | Issue 1 | `logs/agent-transcript.txt` |
| S6a-f-literal (×6) | Strict OAS server+path concatenation | Issue 2 | `logs/results-routes.json` |
| N1 | `session_id: null` | Issue 3 | `logs/results-conformance.json` |

### Blocked tests
None. Community Cloud (`/~/+/` prefix, `Link` stripping) can't be reached locally; it was simulated by URL resolution only.

## Recommendations
1. **Issue 1:** Add `_stcore/agent/openapi.json` (and `_stcore/agent/interact`) to `_RESERVED_STATIC_PATH_SUFFIXES`, or better, redirect `<anything>/_stcore/agent/openapi.json` to the real document. Either way, reword the noscript hint so it doesn't tell a text-only reader to append the path to "this app's URL".
2. **Issue 2:** Decide open question 3 explicitly.
   - Keeping `../..` means literal clients get a 400. One option is to have the static handler's `//` guard pass `//<base>/_stcore/agent/...` through to the agent routes rather than return 400.
   - Another is to document the client behavior in the docs-repo page.
3. **Issue 3:** Refuse an explicit `null` `session_id` with `invalid_request` ("omit it to create a session"), or document `null` as equivalent to omission. Prefer refusing, since the document promises "never a silent fresh start".
4. **O1/O2:** Consider catching `RuntimeError` from config-load checks in the CLI and printing just the message, and add "a whole number, at least 1" to the three option descriptions.
5. **O3/O4/O5:** Small prose edits: embed the effective `agentWaitTimeout`/TTL in the interact description, change "The response's `pages`" to "`error.pages`", and add "a value its widget cannot take is dropped" to `query_params`.

## Notes
- **Generic OpenAPI clients** (`node work-tmp/pr6-qa/oas_clients.mjs ...`):
  - swagger-client: root → 200, `a/b` → 200.
  - openapi-client-axios: `TypeError: Invalid URL` for both.
- **Agent ergonomics:** a creating call lands on the default page even when the agent was given `/forms`. The document explains `page`/`url_path`, but it doesn't tell an agent to translate a URL it was given (path + query) into `page` + `query_params`. Worth a sentence.
- **`data.url` is an Arrow IPC stream only;** an agent without `pyarrow` has no fallback. That's PR 5 design and out of scope here.
- **Pre-existing, not PR 6:** loading a page URL in a browser logs two 404 console errors from the base-path probe (`/forms/_stcore/health`, `/forms/_stcore/host-config`). `make debug` logs its known console noise (rerun backMessage, react-map-gl `defaultProps`).
- **`st.App` under bare uvicorn** ignores `STREAMLIT_SERVER_ENABLE_AGENT_API` (env vars are a CLI feature). With `config.toml` the routes behave as under `streamlit run`.
- **Servers:** every server started for QA was stopped: ports 8901-8993, 9001-9004, 3001/8501 (`make debug`) and the uvicorn ones. No product code was modified and nothing was committed.

## Artifacts
All under `work-tmp/pr6-qa/`:
- **Plan:** `test-plan.md`
- **Apps:** `app.py` (realistic multipage), `slow_app.py`, `extra_app.py`, `asgi_app.py`
- **Scripts:**
  - `qa_lib.py`
  - `qa_routes.py`, `qa_conformance.py`, `qa_timeout.py`, `qa_config.py`
  - `qa_agent.py` (`uv run --with beautifulsoup4 --with html2text`)
  - `qa_browser.py`, `qa_browser_404.py`, `qa_browser_vite.py`
  - `qa_extra.py`, `qa_extra2.py`, `qa_basepaths.py`
  - `oas_clients.mjs`
- **Logs** (`logs/`):
  - Results: `results-*.json`
  - Rendered documents: `doc-on.json`, `doc-off.json`, `doc-on_base.json`, `doc-on_ab.json`, `doc-off_base.json`, `doc-off_ab.json`, `doc-stapp.json`
  - Agent run: `agent-transcript.txt`
  - Config: `config-show.txt`, `cli-*.txt`, `toml-*.txt`, `env-*.txt`
  - Tests and servers: `e2e-agent-api.log`, server logs
- **Screenshots** (`shots/`): `chromium-*.png`, `webkit-*.png`, `vite-root.png`, `noscript.png`
