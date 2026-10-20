# QA report: agent API `POST /_stcore/agent/interact` (PR 3)

Branch: `feature/agent-sessions-interact` (HEAD `e2422c7f51`). Date: 2026-10-20.
Library code was not modified; every script, app, and log is under `work-tmp/qa-agent-interact/`.

## QA plan

All checks are black-box HTTP calls (`httpx` via `uv run python`) against real servers
started with `uv run streamlit run <app> --server.headless true --global.developmentMode false
--server.port <free> ...`, plus one Playwright browser run. Each suite starts its own server
with the config it needs. Every app appends one line per script run to a run log, which is how
"nothing ran" is proven.

| Suite | Server config | Checks |
| --- | --- | --- |
| A. Off by default | API flag unset | A1 POST -> 403 `not_available`; A2 GET/PUT/PATCH/DELETE/OPTIONS/HEAD -> 405 + `Allow: POST`, never HTML; A3 nothing ran (run log empty); A4 refusal order with `Origin`/bad JSON still `not_available` |
| B. Core flow (`st.navigation` app) | API on | B1 create: envelope, `s_<32 hex>`, `status`, `pages`, `tree` roots, `actions`; B2 rerun; B3 navigate; B4 unknown page on later call refused before run (no `session_id`, `error.pages`); B5 unknown page on creating call: after run, `session_id` + `error.pages`, session usable; B6 `widget_state`/`trigger` -> 400 on creating and later calls, nothing ran; B7 wrong field types -> 400; B8 unknown/guessed/internal session ids -> 404; B9 parameterized report in one call; B10 page-change rule (unbound dropped, bound kept, embed kept); B11 query string kept across interactions; B12 `query_params: {}` clears only unbound; B13 a page that redirects via `st.switch_page` is not an error |
| C. `pages/` directory app | API on | C1 pages listed; C2 navigate; C3 unknown page on creating/later call; C4 shape of `error.pages` vs snapshot `pages` |
| D. Run chains | API on | D1 `st.rerun()` chain (4 runs per interaction) shows final state only; D2 `st.switch_page` lands on the target; D3 spinner never appears, `st.write_stream` finished text only, toast appears; D4 fragment that calls `st.rerun()` and one that calls `st.rerun(scope="fragment")`; D5 chain under CPU load (all cores busy) |
| E. Timeouts | `agentRunTimeout=1` / `10` | E1 202 `run_timed_out` + `session_id`; E2 retry with only `session_id` waits/collects; E3 same request again collects; E4 different request while running -> 409; E5 held result returned once, at once; E6 after collection the same request is a new interaction; E7 held result + different request discards and runs; E8 client disconnect mid-wait, retry collects the same run (counted once); E9 disconnect during the snapshot build, retry collects the built result (built once); E10 concurrent requests on one session: exactly one runs |
| F. Limits | `agentMaxSessions=2`, `agentSessionTTL=2` | F1 429 only on creating calls; F2 TTL reclaim -> `unknown_session`, slot freed; F3 sweeper reclaims without requests; F4 invalid config values (0, -1, 1.5, true, nan, inf, string) in `config.toml` and CLI refused at startup; whole float `30.0` accepted |
| G. Security | `allowedHosts`, `corsAllowedOrigins`, `maxWidgetStateSize=1`, `trustedUserHeaders` | G1 Host allow-list; G2 Origin (same-origin, foreign, listed, `null`), no CORS headers; G3 body > limit (Content-Length and chunked) -> 413; G4 invalid JSON / NaN / Infinity / non-object / lone surrogate / invalid UTF-8 / deep nesting / huge int -> 400; empty body = `{}`; G5 no cookies, forged auth cookie ignored; G6 `st.context.headers` minus Cookie/Authorization/Proxy-Authorization, updated per interaction; G7 `st.user` only from trusted headers, other identity -> `unknown_session`; G8 handles opaque and unique; G9 `internal_error` leaks no cause |
| H. `st.context` | API on | H1 url/theme/is_embedded/timezone/locale/ip None by default; H2 stated values reach app (+ derived offset); H3 omitted persists; H4 sent again replaces whole context; H5 invalid timezone/locale refused |
| I. Script edits | `runOnSave=true` | I1 edit does not start a run; I2 next interaction runs new code with session state kept; I3 syntax error -> 200 `status: "error"` with compile error, no actions; I4 uncaught exception -> 200 `status: "error"`; I5 fix -> `ready` |
| J. Media | default and `baseUrlPath=base` | J1 `st.image`/`st.audio` URLs `../../media/...` resolve to 200 via `urljoin(request_url, url)`; J2 same behind `baseUrlPath`; J3 external image URL not rewritten |
| K. Browser coexistence | API on | K1 browser renders while agent sessions exist; K2 widget interaction works; K3 browser WebSocket frames carry no `agent_props`; K4 agent session state isolated from the browser's |

Out of scope (not reported as bugs): OpenAPI/schema route, `Link` header, MCP, `widget_state`/`trigger`
semantics, the `data` block, `server.agentPreviewRows`, audit logging.

A suite L was added during execution for edges the plan missed: query params the app sets itself, a
held result collected by only `session_id`, and an unknown page on a creating call whose run times out.

## Summary

- **Result: PASS with one low-severity deviation.** 227 automated checks: 226 passed, 1 failed (E8b),
  plus 41 informational notes. Nothing blocked the QA.
- The failure: if a client times out and retries immediately, the retry is refused with `409 session_busy`
  for up to about 1 s, instead of waiting for the run and collecting it. A retry after that window
  collects the same run, and the run is never started twice.
- Everything else in the brief behaved as the spec says, including all four rows of the collect state
  table, the session cap and TTL, Host/Origin checks, strict JSON, cookies, identity binding,
  `st.context`, script edits, relative media URLs (also under `baseUrlPath`), and browser coexistence.

| Suite | Passed | Failed | Notes |
| --- | --- | --- | --- |
| A. Off by default | 10 | 0 | 3 |
| B. Core flow | 41 | 0 | 7 |
| C. `pages/` app | 9 | 0 | 1 |
| D. Run chains | 11 | 0 | 2 |
| E. Timeouts | 15 | **1** | 4 |
| F. Limits | 29 | 0 | 3 |
| G. Security | 51 | 0 | 11 |
| H. `st.context` + `internal_error` | 28 | 0 | 1 |
| I. Script edits | 8 | 0 | 1 |
| J. Media | 11 | 0 | 5 |
| K. Browser | 6 | 0 | 2 |
| L. Extra edges | 7 | 0 | 1 |

Machine-readable results with full evidence: `results/<suite>.json`. Console output: `logs/<suite>.out`.
Server logs: `logs/<server-name>.log`.

## Issues found

### Issue 1: an immediate retry after a client disconnect gets `session_busy` (E8b)

- **Severity:** Low. Recoverable: the 409 message says to send only `session_id` "in a moment", and a
  later retry collects the same run. Clients with a retry-on-timeout policy and no backoff will see one
  spurious 409.
- **Spec:** "A client that disconnects while waiting, even while its snapshot is being built, is treated as
  timed out, so its retry waits for the run and collects it too."
- **Steps to reproduce** (`probe_disconnect.py`):
  1. Start with `--server.enableAgentApi true --server.agentRunTimeout 10` and a page that sleeps 4 s.
  2. `POST {}` and keep `session_id`.
  3. `POST {"session_id": S, "page": "slow"}` with a 0.5 s client timeout, so the client gives up.
  4. Right away (t = 0.6 s) `POST {"session_id": S}`.
- **Expected:** the retry waits for the run and returns its snapshot.
- **Actual:** `409 {"error":{"code":"session_busy","message":"This session already has an interaction in
  flight. If it is one whose response you lost, send only `session_id` in a moment to collect it."}}`.
  A retry at t = 1.3 s returns 200 with `starts=1`. With a 1.5 s client timeout, a retry at t = 1.56 s
  gets 409 and one at t = 2.11 s collects. In every case the run started once.
- **Likely responsible:** `starlette_agent_routes._unless_disconnected` only checks
  `request.is_disconnected()` every `_DISCONNECT_POLL_SECONDS = 1.0`. Until that check cancels the wait,
  `interaction.interact` sees `session.busy` with `session.timed_out` still `None`, so `_collects()` is
  false and the request is refused. Possible fixes: when the session is busy and the request carries only
  `session_id`, wait up to one poll interval for the claim to turn collectable or be released; or poll
  more often.

## Deviations and ambiguities (not counted as failures)

1. **`query_params: {}` removes a bound widget's parameter from the reported `query_params` (B12b).**
   The widget keeps its value (`region=AMER`), as the spec requires, but `query_params` comes back `{}`.
   The spec says `{}` "clears only unbound parameters", which could mean the bound one should stay in
   the reported URL. As it is, replaying a snapshot's `query_params` would not reproduce the widget's
   state. The same happens when a bound parameter equal to the widget's default is sent (B12c): it is
   ignored, as the spec says, and also dropped from `query_params`. This comes from the runtime's
   binding logic (`SessionState`, which restores a bound parameter only on page change); worth
   confirming with the spec owner. Severity: low, documentation or spec clarification.
2. **Message wording (cosmetic).** `run_timed_out` reads "did not finish within 1 seconds, and is still
   running, 1 seconds after…" (`interaction._wait_and_build`). With a TTL under a minute,
   `unknown_session` reads "sessions end after 0.0333333 minutes" (`AgentSessionRegistry.get`). The
   default TTL reads "15 minutes", which is fine.
3. **Invalid limits print a full Python traceback** before the clear last line, for example
   `RuntimeError: Invalid value for config option server.agentRunTimeout: 0. It must be a whole number
   greater than 0.` (`config._check_agent_api_limits`). This matches other `on_config_parsed` checks.
   Cosmetic.
4. **POST with a trailing slash** (`/_stcore/agent/interact/`) gets a `301` to the path without the
   slash (Starlette's `redirect_slashes`). Clients that follow a 301 switch POST to GET and then see a
   405. Informational.

## Test results

Evidence is abbreviated. Full request and response excerpts are in `results/*.json`.

### A. Off by default (flag unset)

| ID | Check | Result | Evidence |
| --- | --- | --- | --- |
| A1 | POST -> 403 `not_available`, JSON, names the flag | PASS | `POST {} -> 403 {"error":{"code":"not_available","message":"This app does not serve the agent API. Its operator can turn it on with `server.enableAgentApi`."}}` |
| A1b | POST with fields -> `not_available` | PASS | `{"session_id": "s_000…", "page": "report"} -> 403 not_available` |
| A2 | GET/PUT/PATCH/DELETE/OPTIONS/HEAD -> 405, `Allow: POST`, empty body, not HTML | PASS (6) | for example `GET -> 405 allow='POST' ctype='' body=''` |
| A3 | Nothing ran | PASS | run log empty after all requests |
| A4 | Bad JSON plus a foreign `Origin` still -> `not_available` (the off check comes first) | PASS | `403 not_available` |
| A5 | With the API on, GET/PUT/OPTIONS -> 405 `Allow: POST` | PASS (3) | `GET -> 405 allow=POST` |
| note | `GET /_stcore/agent/openapi.json` | info | `200 text/html` (single-page-app fallback; the schema route is out of scope) |

### B. Core flow (`st.navigation` app)

| ID | Check | Result | Evidence |
| --- | --- | --- | --- |
| B1 | Create: envelope, `s_<32 hex>`, `status: ready`, `schema_version: 1`, roots `main/sidebar/event/bottom`, `actions` | PASS | `session_id=s_fe5e0b97…`, `actions=[{key: region, kind: value, type: selectbox, label: Region}]` |
| B1b | First run counted once | PASS | `runs=1` |
| B2 | Rerun with only `session_id` | PASS | `runs=2`, same `session_id`, page `""` |
| B3 | `page: "report"` navigates | PASS | `page.url_path=report`, `quarter=Q1`, `runs=3` |
| B3c | `page: ""` goes to the default page | PASS | `page.url_path=""` |
| B4 | Unknown page on a later call: 404, `error.pages` equal to the snapshot's, no `session_id`, nothing ran | PASS | `404 unknown_page "No page with url_path 'nope'…"`, `runs_delta=0` |
| B5 | Unknown page on a creating call: 404 after the run, with `session_id` and `error.pages` | PASS | `404 "…the app ran its default page instead…"`, new `s_…`, one run |
| B5b | That session is usable | PASS | next call 200, `runs=2`, default page |
| B6 | `widget_state` / `trigger` / unknown field -> 400 `invalid_request` on creating and later calls | PASS (5) | `"Unknown request fields: widget_state."` |
| B6z/y | Refused writes ran nothing; region unchanged | PASS | `runs_delta=0`, `region=EMEA` |
| B7 | Wrong types (`page: 1`, `page: [...]`, `query_params: [...]`, `{a: "x"}`, `{a: [1]}`, `context: "…"`, unknown context field, `session_id: 123`, `page: {...}`) -> 400 | PASS (9) | for example `"Query parameter 'a' must be a list of strings, such as [\"2001\"]."` |
| B7z | Wrong-type requests ran nothing | PASS | `runs_delta=0` |
| B8 | `session_id` of all zeros, `"nope"`, `""`, the internal UUID, or the uppercased handle -> 404 `unknown_session` | PASS (5) | the internal `AppSession` id printed by the app is refused |
| B9 | Parameterized report in one creating call (`page: report` with `region`, `quarter`, `utm`, `embed`) | PASS | `region=APAC`, `quarter=Q2`, `runs=1` |
| B9b | `query_params` reports all four | PASS | `{'region':['APAC'],'quarter':['Q2'],'utm':['ad'],'embed':['true']}` |
| B11 | Rerun keeps the query string | PASS | unchanged after a rerun |
| B10 | Page change: `utm` (unbound) and `quarter` (bound on the page left) dropped; `region` (shared bound) and `embed` kept | PASS | `query_params={'region':['APAC'],'embed':['true']}` |
| B10b | Dropped params stay dropped | PASS | same after another rerun |
| B12a | Later `query_params` moves the bound widget and sets unbound params | PASS | `region=AMER`, `qp={'utm':['x'],'region':['AMER']}` |
| B12b | `query_params: {}` clears unbound; bound widget keeps its value | PASS (see deviation 1) | `region=AMER`, `qp={}` |
| B13 | Creating call with `page: jump` (page calls `st.switch_page`) is not an error | PASS | 200, `page.url_path=report` |
| notes | `"/report/"` resolves to `report`; `"Report"` -> `unknown_page`; `session_id: null` creates a session; null fields are treated as omitted; `on_change` does not fire when `query_params` moves a bound widget (as in a browser) | info | |

### C. `pages/` directory app

| ID | Check | Result | Evidence |
| --- | --- | --- | --- |
| C1 | All pages listed | PASS | `["", "Second_Page", "Third" (icon emoji:📈)]` |
| C2/C2b | Navigate to `Second_Page` and to `Third` (file name with an emoji) | PASS | `page=second`, `page=third` |
| C3a | Unknown page on a later call refused before running | PASS | 404, `error.pages` equal to the snapshot's, `runs_delta=0` |
| C3b/C4 | Unknown page on a creating call: 404 with `session_id`; `error.pages` has the snapshot's shape | PASS | the app ran its default page once, then the error |
| C3d | That session is usable | PASS | 200 |
| C5 | Parameterized creating call seeds a bound `number_input` | PASS | `amount=7` |
| C5b | Page change drops `amount` (bound on the page left) and `color` (never bound in this session) | PASS | `qp={}`, `color=red` |

### D. Run chains

| ID | Check | Result | Evidence |
| --- | --- | --- | --- |
| D1 | `st.rerun()` chain of 4 runs: only the final run's output, no intermediate lines, buttons, or actions | PASS | texts `chain_step=4, chain_runs_total=4, step_line_4, chain_done`; `actions` holds only `region` |
| D1b | Next interaction runs the chain again | PASS | `total=8` |
| D2 | `st.switch_page` lands on the target; the redirecting page's output is gone | PASS | `page=report` |
| D3a | Spinner never appears | PASS | no `spinner` node or text |
| D3b | `st.write_stream` reports only the finished text | PASS | one markdown node `chunk0 … chunk7` |
| D3c | Toast appears (in `event`) | PASS | `{type: toast, props: {body: "QA toast", duration: "short"}}` |
| D3d | Placeholder rewritten in a loop shows its last value only | PASS | `['progress=4']` |
| D4a | Fragment calling `st.rerun()` (app scope): final state | PASS | `frag_phase=second`, `after_fragment=yes` |
| D4b | `st.rerun(scope="fragment")` during a full run: 200 `status: error`, as in a browser | PASS | `'scope="fragment" can only be specified from @st.fragment-decorated functions during fragment reruns.'` |
| D5 | Under CPU load (20 busy processes on 10 cores), 5 chain and 5 stream interactions | PASS | every one `(200, ready, step 4 / toast, no spinner)`, 0.2 to 1.6 s each |

PR 3 has no `widget_state` or `trigger`, so a fragment-scoped run and a widget callback chain cannot be
started over HTTP. Those paths are unit-tested only.

### E. Timeouts and the collect state table

| ID | Check | Result | Evidence |
| --- | --- | --- | --- |
| E1 | Creating call past `agentRunTimeout=1` -> 202 `run_timed_out` with `session_id` | PASS | `202 (1.01s) … "session_id":"s_7cf2…"` |
| E2 | Running timed-out interaction + only `session_id`: waits, collects that run | PASS | `202, 202, 202, 200`; `starts=1 done=1`; one start in the log |
| E4 | Running + a different request (`query_params`, `page: ""`) -> 409 `session_busy` | PASS | `"This session is still running an interaction that timed out. Send only session_id…"` |
| E3a/E3b | Running + the same request again: waits (202 again), then collected as the one run | PASS | `new_slow_starts=1` |
| E5 | Holding a result + the same request: returned at once, no new run | PASS | `200 in 0.01s`, `new_runs=0` |
| E5b | Holding a result + only `session_id`: returned once; the next only-`session_id` reruns | PASS | `rc1=200 0.01s`, `rc2=202` |
| E6 | After collection, the same request is a new interaction | PASS | `new_slow_starts=2` |
| E7 | Holding a result + a different request: discards it and runs | PASS | `page: ""` -> 200 home; the next call is home too |
| E-other | Other sessions and creating calls are unaffected meanwhile | PASS | create 200 in 0.12 s |
| E8a | Disconnect mid-wait, retry after 1.5 s: collects the same run, counted once | PASS | `ReadTimeout`, then `200` at 4.04 s, `starts=1 done=1` |
| **E8b** | **Disconnect mid-wait, immediate retry: collects** | **FAIL** | **`409 session_busy`** (Issue 1) |
| E9 | Disconnect during the snapshot build (a `format_func` that sleeps 3 s in the worker), retry collects the built result | PASS | `200 in 0.53s`, `buildslow_runs=1`, format calls `1` (baseline 1), so built once |
| E10a | Two identical concurrent requests on one session: one 200, one 409 | PASS | `[(409, 0.0s), (200, 1.57s)]`, one run |
| E10b | Four concurrent mixed requests: one 200, three 409 | PASS | one run |
| E10c | Two sessions run in parallel | PASS | wall time 1.58 s for two 1.5 s runs |

### F. Limits

| ID | Check | Result | Evidence |
| --- | --- | --- | --- |
| F1a | Third creating call at `agentMaxSessions=2` -> 429, nothing ran (also for a creating call with an unknown page) | PASS | `"This server already holds 2 agent sessions…"` |
| F1b | Existing sessions, including a retry collecting a timed-out run, are not refused at the cap | PASS | `a=200`, `b=202 run_timed_out` |
| F2a | Idle past `agentSessionTTL=2` -> 404 `unknown_session` | PASS | (see deviation 2 for wording) |
| F2b | Reclaimed sessions free their slots | PASS | 2 new creates -> 200, 200 |
| F2c | A session whose timed-out run is still going is not reclaimed | PASS | collected 200 |
| F2d | A finished timed-out run gets a full TTL from its finish | PASS | collected 1 s after finishing, 5 s after the last request |
| F3 | Sweeper reclaims with no requests arriving | PASS | debug-log reclaim lines 2 -> 4 during 6 s of silence |
| F4 | `config.toml`: `agentRunTimeout` = 0, -1, 1.5, true, nan, inf, "30"; `agentSessionTTL` and `agentMaxSessions` = 0, -5, 2.5, false, nan: each refused at startup (exit 1) | PASS (17) | `RuntimeError: Invalid value for config option server.agentRunTimeout: nan. It must be a whole number greater than 0.` |
| F4-whole-float | `30.0` and `7.0` accepted | PASS | server started |
| F4-CLI/env | `--server.agentMaxSessions 0`, `--server.agentSessionTTL -3`, and `STREAMLIT_SERVER_AGENT_MAX_SESSIONS=0` refused (exit 1); `--server.agentRunTimeout 1.5` refused by click (exit 2) | PASS (4) | `'1.5' is not a valid integer.` |
| note | `agentMaxSessions = 0` is refused even with the API off | info | exit 1 |

### G. Security

Config: `allowedHosts = ["good.example", "127.0.0.1"]`, `corsAllowedOrigins = ["https://ok.example"]`,
`maxWidgetStateSize = 1`, a known `cookieSecret`, `trustedUserHeaders = {X-Qa-Email = "email"}`.

| ID | Check | Result | Evidence |
| --- | --- | --- | --- |
| G1 | Host `evil.example[:port]` and `user@good.example` -> 403 `host_not_allowed`; `good.example[:port]`, `GOOD.example.`, `127.0.0.1:port` -> 200 | PASS (7) | |
| G2 | `Origin`: none -> 200; same-origin `http://127.0.0.1:port`, `https://evil.example`, `null`, `https://ok.example/`, `""` -> 403 `origin_not_allowed`; `https://ok.example` -> 200 | PASS (7) | no `Access-Control-*` header on any response |
| G2-preflight | CORS preflight from a foreign origin | PASS | `OPTIONS -> 405`, only `allow: POST` |
| G3a | 1.2 MB body (Content-Length) -> 413 `request_too_large` | PASS | `"The request body exceeds 1000000 bytes."` |
| G3b | Chunked 1.3 MB body -> 413 | PASS | 0.00 s |
| G3c | Declared `Content-Length: 5000000` with a 2-byte body -> 413 at once (body never read) | PASS | `HTTP/1.1 413 Content Too Large in 0.00s` |
| G3d | 0.9 MB whitespace-padded `{}` -> 200 | PASS | |
| G4 | Truncated JSON, `NaN`, `Infinity`, `-Infinity`, array, string, number, `null`, lone surrogate (value, key, query param, high surrogate in context), invalid UTF-8, truncated UTF-8, 100k-deep nesting, 5000-digit integer -> 400 `invalid_request` | PASS (17) | for example `"The request contains text that is not valid Unicode, such as a lone surrogate escape like \\ud800."` |
| G4-pair | A valid surrogate pair (emoji) is accepted | PASS | reaches page resolution (`unknown_page '😀x'`) |
| G4-empty/ws | Empty or whitespace-only body means `{}` | PASS | 200 |
| G5 | Validly signed `_streamlit_user` cookie (`is_logged_in: true`) plus other cookies: `st.context.cookies` empty, not logged in, no `Cookie` header | PASS | `cookies=0 logged_in=None email=None hdr_cookie=False` |
| G6a | `st.context.headers` minus `Cookie`, `Authorization`, `Proxy-Authorization`; the token never echoed | PASS | names `[Accept, …, Host, User-Agent, X-Qa]` |
| G6b/G6c | Headers follow each interaction (`X-Qa` one -> two -> absent) | PASS | |
| G7a | `st.user` from `trustedUserHeaders` only (`X-Forwarded-Email` ignored) | PASS | `user_dict={'email': 'alice@qa.invalid'}` |
| G7b-d | Alice's session addressed as bob, with no header, or as `ALICE@…` -> 404; as Alice -> 200; an anonymous session addressed with an identity -> 404 | PASS (5) | |
| G8 | 15 handles: all `s_<32 hex>`, unique | PASS | |
| G9 | `internal_error` (snapshot builder made to raise via the `launch_patched.py` monkeypatch): 500, generic message, no cause, no `session_id`; a creating call's session is closed; the session recovers after a later-call failure; the cause is logged | PASS (5) | `500 {"error":{"code":"internal_error","message":"The interaction could not be completed."}}` |
| notes | NaN in `st.json` and `st.metric` reported as `null`; a `format_func` that raises or returns a lone surrogate in the worker falls back to the option label (no 500); `st.text("x\ud800y")` is an uncaught app error (200 `status: error`, as in a browser); `text/plain` and UTF-16 bodies accepted; duplicate keys: last wins; a 20-digit `Content-Length` is rejected by uvicorn (plain-text 400) before the route | info | |

### H. `st.context`

| ID | Check | Result | Evidence |
| --- | --- | --- | --- |
| H1 | Nothing stated: timezone, offset, locale, url, theme, is_embedded, and ip are `None`; cookies empty | PASS | all `None` |
| H2 | Stated `Europe/Berlin` / `de-DE` reach the app; offset derived | PASS | `timezone_offset=-120` (CEST) |
| H2b | Context on a creating call reaches the first run | PASS | `America/New_York`, offset `240`, `en-US` |
| H3/H3b | Omitted context persists, including across navigation | PASS | |
| H4 | Sending context again replaces all of it | PASS | only timezone sent: `Asia/Kolkata`, `-330`, locale `None` |
| H5 | `europe/berlin`, `Mars/Base`, `UTC+2`, `5`, `""`, `en_US.UTF-8`, 100-character locale, `""`, `de DE`, `["de-DE"]`, `"de-DE\n"` -> 400 | PASS (11) | `"context.timezone must be an IANA name such as 'Europe/Berlin', not 'europe/berlin'."` |
| H5z | Refusals ran nothing and kept the stated context | PASS | |
| H6 | `Etc/GMT+5`, `UTC`, `zh-Hans-CN`, `sr-Latn-RS`, `en` accepted | PASS (5) | |
| note | `context: {}` clears both | info | |

### I. Script edits (`--server.runOnSave true`)

| ID | Check | Result | Evidence |
| --- | --- | --- | --- |
| I1 | An edit does not start an agent run by itself | PASS | run log unchanged 4 s after the edit |
| I2 | Next interaction runs the new code, session state kept | PASS | `version=2 count=2` |
| I3 | Syntax error -> 200 `status: error`, compile error as the only uncaught `exception` in `main`, `actions: []` | PASS | `SyntaxError: '(' was never closed` |
| I3b | The compile error prunes the previous page | PASS | tree: `main > exception` only |
| I4 | Uncaught exception -> 200 `status: error`, truncated at the raise, `uncaught: true` | PASS | `version=4`, no `never` |
| I5/I5b | After the fix: `ready`; a caught `st.exception` has `uncaught: false` and does not flip `status`; actions back | PASS | `count=4` |
| note | `fileWatcherType=none`: the old script keeps running, as the spec says | info | `version=1` |

### J. Media URLs

| ID | Check | Result | Evidence |
| --- | --- | --- | --- |
| J1 | Image, image list, audio, and `chat_message` avatar URLs are `../../media/<id>` | PASS (root, `base`, `a/b`) | `('audio','url','../../media/91f8….wav')` |
| J2 | `urljoin(request_url, url)` -> 200 with an `image/*` or `audio/*` type | PASS (3) | resolves to `<base>/media/…` under every `baseUrlPath` |
| J3 | External `https://example.com/external.png` not rewritten | PASS (3) | |
| J6 | The route lives under the base path (prefixed GET -> 405; unprefixed POST -> 404) | PASS (2) | |

### K. Browser coexistence (Playwright, Chromium)

| ID | Check | Result | Evidence |
| --- | --- | --- | --- |
| K1 | Browser renders with two agent sessions alive; browser `st.context` fully populated | PASS | `timezone=Europe/Berlin`, `url=http://127.0.0.1:…`, `theme=light` (`k_browser_final.png`) |
| K2 | Sidebar selectbox -> AMER reruns (`runs=2`) and sets `?region=AMER` | PASS | |
| K2b | Browser navigation to Report | PASS | `/report?region=AMER` |
| K4 | Agent sessions keep their own state (EMEA / APAC, home) | PASS | |
| K1b | Browser still works after more agent calls | PASS | |
| K3 | No `ForwardMsg` the browser received carries `metadata.agent_props` | PASS | 91 frames decoded, 71 deltas, 0 with `agent_props`; no console errors |

### L. Extra edges

| ID | Check | Result | Evidence |
| --- | --- | --- | --- |
| L1 | Success is `application/json`; params the app sets via `st.query_params` are reported, kept on rerun, dropped on page change | PASS (3) | `qp={'keep':['1'],'tab':['x']}`, then `{}` after navigating |
| L2 | Held result of `{page, query_params}` collected by only `session_id`, at once, with its query string | PASS | `200 in 0.01s`, `qp={'q':['1']}` |
| L4 | Creating call with an unknown page whose run times out: 202 with `session_id`, then collecting returns `unknown_page` with `session_id` and `error.pages`; the session is usable | PASS (3) | `[(202), (202), (404 unknown_page)]` |

## Not covered

- A browser WebSocket trying to take over an agent session (`mark_session_nonresumable`) was not tested
  over the wire.
- `internal_error` could not be triggered by app output, because the snapshot sanitizes NaN and lone
  surrogates. It was reached with a runtime monkeypatch of `snapshot.build_snapshot` (no library file
  changed).

## Artifacts

- Apps: `app_main.py` (st.navigation, 14 pages), `mpa_dir/` (`pages/` app), `edit_app.py` (rewritten by
  suite I).
- Harness and suites: `harness.py`, `suite_a_off.py` through `suite_l_extra.py`, `probe_disconnect.py`,
  `probe_badout.py`, `launch_patched.py`.
- Screenshots: `k_browser_initial.png`, `k_browser_report.png`, `k_browser_final.png`.
