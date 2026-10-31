# QA Report: Agent API usage metrics

## Summary
- **Date:** 2026-10-31
- **Branch:** `feature/agent-api-usage-metrics`, uncommitted changes on top of `6992808841`. No commits, no production code changed.
- **Scenario checks (end-to-end harness):** 46. 44 passed, 2 failed. Both failures are a reconnect flake that is not part of this branch (see Issue 1). Both checks passed in the first full run.
- **Per-request response checks:** 54 (API on) + 25 (API off) + 13 (stats off / toggle). All matched once one test expectation was corrected (see Note A).
- **Extra probes:**
  - Response A/B against nightly: 48 requests.
  - Header fuzz: 1,250 requests.
  - URL variants: 10.
  - `fork` instance-id probe.
  - Long/int64 type probe.
  - Restart probe: 6 iterations.
- **Unit tests:**
  - Requested set: `usage_test.py` + `starlette_agent_routes_test.py` **93 passed**.
  - Related: `interaction_test.py` + `interaction_integration_test.py` + `metrics_util_test.py` 311 passed, 2 skipped.
  - Vitest: `MetricsManager.test.ts` 28 passed.

## Overall status
**PASS.** I found no defects in the feature. All counting rules hold end to end:
- per request type;
- with the API on and off;
- with usage stats on, off, and toggled at runtime;
- across restarts, tabs and fragment runs.

Agent route responses are byte-identical to the nightly the branch is based on, except for the version string.

## How it was observed
- **Servers** were started the way `make debug` starts them, with only the flags under test changed. The harness is `work-tmp/qa/agent-api-usage-metrics/qa_lib.py`.
  - Backend: `uv run streamlit run <app> --server.headless=true --server.runOnSave=true --global.developmentMode=true <flags>`.
  - Vite: `DEBUG_TO_CONSOLE=1 DEV_SERVER_BACKEND_URL=... VITE_PORT=... yarn start -- --strictPort`.
  - The exact commands are in `runs/<run>/backend.cmd`.
- **Three channels:**
  1. **Browser** (Playwright Chromium on Vite): the `[Dev mode] Not tracking stat datapoint: pageProfile` event. It is read with `JSON.stringify(event)`, the same as the metrics POST body, and it is also in `frontend.log`. An init script sets localStorage `loglevel` and `loglevel:MetricsManager` to `DEBUG`, and seeds `stMetricsConfig` so the external metrics-config fetch is skipped. Metric lines never went missing.
  2. **Raw WebSocket client** on `/_stcore/stream`, using `websockets` and the Streamlit protos. It sends `rerun_script` and decodes the `PageProfile` ForwardMsg (`HasField("agent_api_usage")`), plus `NewSession.config.gather_usage_stats`. This is how "no page profile is built" and the exact backend counts were checked.
  3. **HTTP** (httpx and raw sockets): status, error code and headers.
- **Server flags:** `--server.allowedHosts=localhost --server.allowedHosts=127.0.0.1 --server.corsAllowedOrigins=https://good.example --server.maxWidgetStateSize=1` (1 MB, so an oversized body is cheap). The API-on run also had `--server.agentMaxSessions=11 --server.agentWaitTimeout=3`.
- **Log line format:** every quoted `frontend.log` line has the form `» "[Dev mode] Not tracking stat datapoint: " "pageProfile" {"event":"pageProfile",…}`. Below I quote the relevant tail of each line. Unset counts are omitted from the JSON (proto3), so `mcpInteractions` never appears.

## Results per scenario

### S1: API on, usage stats on, requests that reach `interact()`
**Expected:** `httpInteractions` counts every call that reaches `interact()`, `sessions` counts only created sessions, and `instanceId` is stable.

| Step (request) | Response | http | sessions |
|---|---|---|---|
| 3 creating POSTs `{}` | 200 ×3 | 3 | 3 |
| `{"session_id": s1}`, `+widget_state {"name":"Ann"}`, `+trigger {"key":"rerun_btn"}` | 200 ×3 | 6 | 3 |
| `{"session_id": "s_000…"}` | 404 `unknown_session` | 7 | 3 |
| `{"bogus":1}`, `{"session_id":123}`, `{"session_id": s1, "trigger":"rerun_btn"}` | 400 `invalid_request` ×3 | 10 | 3 |
| `{"session_id": s1, "widget_state": {"nope":1}}` | 404 `unknown_key` | 11 | 3 |

**Observed:** matches. WS PageProfile: `{'instance_id': 'd47baeab6d2b425d9504311cc43090ca', 'http_interactions': 11, 'mcp_interactions': 0, 'sessions': 3}`. Browser (`runs/api-on/frontend.log`):
```
"agentApiUsage":{"instanceId":"d47baeab6d2b425d9504311cc43090ca","httpInteractions":"3","sessions":"3"}
"agentApiUsage":{"instanceId":"d47baeab6d2b425d9504311cc43090ca","httpInteractions":"11","sessions":"3"}
```

### S1b (added): timeouts, busy sessions, a client leaving, the cap, concurrency
| Step | Response | Counted |
|---|---|---|
| Creating call with `query_params: {"slow": ["5"]}`, wait timeout 3 s | 202 `wait_timed_out` + `session_id` | http+1, sessions+1 |
| Collecting retry `{"session_id": <that>}` | 200 | http+1 |
| Slow request on s1 plus a second request on s1 while it runs | 200 and 409 `session_busy` | http+2 |
| Creating call; client times out after 1 s (session then closed by server) | client-side timeout | http+1, **sessions+1** (create() had returned) |
| Creating calls until the cap: `['200 ready', '200 ready', '429 too_many_sessions']` | | http+3, sessions+2 |
| 40 concurrent `unknown_session` requests | all 404 `unknown_session` | http+40 |

**Observed:** exact at every checkpoint. The final WS PageProfile was `http_interactions: 66, sessions: 12`. Browser:
```
"isFragmentRun":false … "agentApiUsage":{"instanceId":"d47baeab6d2b425d9504311cc43090ca","httpInteractions":"66","sessions":"12"}
```
No lost increments under 40-way concurrency.

### S2: API on, requests the route refuses, not counted
**Expected:** none counted.

**Observed:** counts unchanged across all of these:

| Request | Response |
|---|---|
| Origin `https://evil.example` | 403 `origin_not_allowed` |
| Allowed Origin + `text/plain` / no Content-Type / form encoding | 400 `invalid_request` |
| Host `evil.example` (± evil Origin) | 403 `host_not_allowed` |
| Invalid JSON `{` | 400 `invalid_request` |
| Non-object JSON `[]`, `[{}]`, `"x"`, `null`, `42`, `true` | 400 `invalid_request` |
| 1.5 MB body | 413 `request_too_large` |
| Client disconnects mid-upload (5 of 5000 declared bytes) | none (client gone) |
| GET / HEAD / PUT / PATCH / DELETE / OPTIONS (incl. CORS preflight) on interact | 405 |
| GET / HEAD openapi.json | 200 |
| POST openapi.json | 405 |

The WS check after these showed exactly the expected tally, and the browser check matched it (`"httpInteractions":"14","sessions":"6"`; that tally includes the three empty-body creating calls, see Note A).

Backend debug lines (`runs/api-on/backend.log`):
```
DEBUG   streamlit.web.server.starlette.starlette_agent_routes: Refusing agent API request from Origin 'https://evil.example'
DEBUG   streamlit.web.server.starlette.starlette_agent_routes: Refusing agent API request with disallowed Host: 'evil.example'
```

### S2b (added): API on, odd-looking requests that do reach `interact()`
| Request | Response | Counted |
|---|---|---|
| No Origin + `Content-Type: text/plain`, body `{}` | 200 (session created) | yes |
| Allowed Origin + `application/json`, unknown session | 404 `unknown_session` | yes |
| Allowed Origin + `Application/JSON; charset=utf-8`, `{"bogus":1}` | 400 `invalid_request` | yes |

**Observed:** matches the expected `http 17 / sessions 7`. The content-type rule only applies with an `Origin` header, as documented.

### S3: API off (default), POSTs that pass the header checks, counted
**Expected:** each is counted and answered 403 `not_available`, whatever the body.

**Observed:** all 9 were answered 403 `not_available` and counted:
- `{}`, malformed `{`, empty body, `[]`;
- 1.5 MB body;
- no-Origin `text/plain`;
- allowed Origin + JSON;
- `{"session_id": …}`;
- a client that disconnects mid-upload (the body is never read).

WS: `{'instance_id': '72f12bf1f4bb4eebaa461f8859521b32', 'http_interactions': 9, 'mcp_interactions': 0, 'sessions': 0}`. Browser (`runs/api-off/frontend.log`), with no `sessions` key because it is zero:
```
"agentApiUsage":{"instanceId":"72f12bf1f4bb4eebaa461f8859521b32","httpInteractions":"9"}
```

### S3b: API off, not counted
**Expected:** not counted. POSTs are still answered `not_available`.

**Observed:** none of these were counted (WS and browser still `httpInteractions: "9"`):

| Request | Response |
|---|---|
| Disallowed Origin; allowed Origin + `text/plain` / no CT / form; Host `evil.example` | 403 `not_available` |
| GET / HEAD / PUT / PATCH / DELETE / OPTIONS on interact | 405 |
| GET / HEAD openapi.json | 200 |
| POST openapi.json | 405 |

The page profile `config` does not list `server.enableAgentApi`:
```
"config":["browser.gatherUsageStats:default","server.runOnSave","server.allowedHosts","server.headless","server.maxWidgetStateSize","server.corsAllowedOrigins","global.developmentMode"]
```

**Header fuzz (added, `runs/header-fuzz.json`):** 625 combinations of 13 Host × 8 Origin × 6 Content-Type values, plus a request with no Host. The Host values included `[`, `[::1`, `localhost:99999`, `localhost:abc`, `user@localhost`, latin-1 bytes, 4000 chars and an empty value.
- API off: 625 × 403 `not_available`, 0 5xx, 0 tracebacks, **18 counted**.
- API on: the same set gave **exactly 18** requests that reached `interact()` (404 `unknown_session`), and 18 counted. The rest were 528 `host_not_allowed`, 72 `origin_not_allowed` and 6 `invalid_request`.

So the off-path rule ("counted iff it would pass the API-on header checks") matches exactly, and the new header parsing on the off path is robust.

### S4: usage stats off (`--browser.gatherUsageStats=false`)
**Expected:** no counts, and no page profile is built.

**Observed:** 2 creating calls, 1 `unknown_session` and 1 `invalid_request` were all answered normally. The raw WS session got `gather_usage_stats False`, **0 PageProfile messages**, then `script_finished`. `frontend.log` has 0 `Not tracking` lines, and:
```
» "Gather usage stats: " false
```

### S4b: usage stats toggled at runtime through script-level `toggle/.streamlit/config.toml`
**Expected:** counts from the opt-out period are never reported.

**Observed:**
1. **Off at start:** gus False, no profiles. During opt-out: 3 creating calls, 1 unknown and 1 invalid.
2. **Switched to `true`:** the reload was seen after 0.8 s. The first WS page profile is present, with `agent_api_usage` **unset**, so the opt-out counts were never reported.
3. **Then 1 creating call + 1 unknown:** WS `{'instance_id': 'a5cb68da708d4fbdb8d6d00ce069e33c', 'http_interactions': 2, 'mcp_interactions': 0, 'sessions': 1}`. A fresh tab shows:
   ```
   "agentApiUsage":{"instanceId":"a5cb68da708d4fbdb8d6d00ce069e33c","httpInteractions":"2","sessions":"1"}
   ```
4. **Off again:** 1 create + 1 unknown, then on again. WS unchanged at `2 / 1`, same `instance_id`. The two reruns that the config edits caused show the gate working (`runs/toggle/frontend.log` lines 229-240): the opt-out reruns logged `updateReport` with no pageProfile, and the opt-in reruns logged pageProfile with the unchanged `"httpInteractions":"2","sessions":"1"`.

### S5: no agent activity
**Expected:** no `agentApiUsage` key.

**Observed:**
- API on: WS `HasField("agent_api_usage") == False`. Browser line tail: `…"isWebdriver":true,"serverMode":"starlette-managed","installedAgents":["claude","codex","copilot","cortex","cursor","gemini"]}` with no `agentApiUsage`.
- API off: the same.
- After a restart, before any request: `HasField == False`, and the open tab's rerun had no key (session `14193fdd`).

### S6: restart
**Expected:** a new `instanceId`, and the counts start over.

**Observed:**
- Before the restart: `d47baeab6d2b425d9504311cc43090ca` with 66/12. After it: unset, until 1 create + 1 unknown, then `2843eb529c9c4c2f92a03929df1d6916` with 2/1 (32 hex chars, different id).
- A new tab after the restart shows `"agentApiUsage":{"instanceId":"2843eb529c9c4c2f92a03929df1d6916","httpInteractions":"2","sessions":"1"}`.
- A tab kept open across the restart reported the new process, both in run 1 (S6.2 and S6.5 passed) and in 5 of 6 restart-probe iterations. Every event that arrived carried the new id and fresh counts.
- Run 2's S6.2/S6.5 failed because the click's BackMsg was dropped. That is Issue 1, which has nothing to do with metrics.

### S7: regression
- **Browser:** with the API on, the page renders. Typing `Zed` + Enter shows `Hello, Zed!` (`s7_render_on.png`). The API-off render is `s3_render_off.png`. No errors or tracebacks in non-debug backend logs, in any run.
- **`POST {}` snapshot works:** 200, `status: ready`, the title and the `name` widget are present, and `Link: <openapi.json>; rel="service-desc"` is set (`s7_snapshot_branch_dev.json`).
- **Response A/B** against `streamlit-nightly==1.66.2.dev20261029` (`runs/ab/`): both servers ran in production mode with the same flags and the same 24-request matrix.
  - API off: **24/24 identical**.
  - API on: **23/24 identical**. That includes the full normalized `POST {}` snapshot body, every error code and message, and the `Link`, `Allow` and `Cache-Control` headers.
  - The single diff is the OpenAPI document length (27022 vs 27034 bytes). A direct diff of the generated documents shows the only difference is `"x-streamlit-version": "1.66.2.dev20261029"` vs `"1.66.1"`.

### S8 (added): fragment run and a second tab
- A fragment rerun carries the counts: `"isFragmentRun":true … "agentApiUsage":{"instanceId":"d47baeab…","httpInteractions":"66","sessions":"12"}`.
- A second tab's first run shows the same id and counts.

### Other added checks
- **Fork (`fork_probe.py`):** a parent that never counted forks 2 children. Each child counts and gets its own id (`a65fd1d9…`, `8b229ff4…`). This confirms the lazy id for `gunicorn --preload`. A parent that counts before forking passes its id and counts on to every child, as expected. A preload master never serves requests, so this is theoretical.
- **URL variants (`runs/url-variants.json`):**
  - `?x=1` is counted.
  - The trailing slash gets a 307 to the canonical path and is not counted until it is followed.
  - `/page/_stcore/agent/interact` gets a 404 and `//_stcore/agent/interact` a 400; neither is counted.
  - Results are the same with the API on and off.
- **Import cost:** `streamlit.runtime.agent.usage` adds 167 µs to `import streamlit` (`-X importtime`).

## Issues found

### Issue 1: First click in a tab kept open across a backend restart is sometimes lost (pre-existing, outside this branch)
- **Severity:** Low. It is not a defect of this feature: the branch changes no frontend, connection or session-manager code.
- **Test ID:** S6.2 and S6.5 (run 2), `restart_probe.py`.
- **Description:** after the backend restarts on the same port behind Vite, the first "Rerun" click in an open tab sometimes produces no script run. The next click works. This happened 1 of 6 times in the probe (with 2 tabs open), and in 1 of 2 full runs.
  - Run 2's backend log shows a session takeover, then the dropped BackMsg (`runs/api-on/backend-restart.log`):
    ```
    WARNING streamlit.runtime.websocket_session_manager: Session with id 14193fdd-2c55-4a9b-b044-d0505e6b7a4e is already connected! Reconnecting to existing session.
    DEBUG   streamlit.runtime.runtime: Discarding BackMsg for session with stale client (id=14193fdd-2c55-4a9b-b044-d0505e6b7a4e)
    ```
  - In the probe failure, 2 tabs created 5 sessions within 1.5 s of the restart, and the first click never reached the server.
- **Steps to reproduce:**
  1. Run `work-tmp/qa/agent-api-usage-metrics/restart_probe.py`. Alternatively: open 2 tabs on a Vite dev server, restart the backend on the same port, wait for `stStatusWidget` to detach plus 1 s, then click a button.
  2. Repeat a few times.
- **Expected:** the first click reruns the script.
- **Actual:** occasionally no rerun until a second click.
- **Note:** I could not A/B this on the nightly with the same dev-server setup. Treat "pre-existing" as established by the diff scope, not by a nightly reproduction.

No defects were found in the feature itself.

## Notes and observations for the PR / data team
- **A. Empty body with the API on is a creating call.** `_parse_body` documents that an empty or whitespace-only body means `{}`. So with the API on, an empty POST is counted **and creates a session**. My first run assumed otherwise, and that is what caused its cascade of mismatches. Only invalid JSON and non-object JSON are refused before `interact()`. With the API off, an empty body is counted as the brief says.
- **B. `sessions` counts sessions that `create()` returned, including ones closed right away** because the client left mid-run (measured in S1b). That matches the spec ("returns a session"), but it inflates "requests per session" slightly.
- **C. A 307 trailing-slash redirect or a page-prefixed URL is invisible to the counters** until the agent reaches the canonical path. That's fine for "is it used", but it may undercount unmet demand.
- **D. Wire shapes:**
  - JSON pipeline: counts are decimal strings, and zero counts are omitted. `mcpInteractions` is always absent until MCP lands, so treat a missing count as 0, as the spec says.
  - postMessage hosts: they get the MetricsEvent instance, so counts arrive as protobufjs `Long` objects, `{"low":2,"high":0,"unsigned":false}`. That is the same as the existing `execTime` (`types_probe.py`), so there is no new shape for hosts.
- **E. A tab opened during an opt-out stays silent after opt-in until it reloads**, because MetricsManager keeps its first `gatherUsageStats`. That is pre-existing, and no counts leak. New tabs report correctly.
- **F. With `server.runOnSave=true`, editing config.toml reruns every connected session.** That is pre-existing (`app_session.py` registers `_on_source_file_changed` with `on_config_parsed`) and harmless here.
- **G. Environment:** a non-Playwright browser tab (`"isWebdriver":false`, sessions `01e77624` and `ab75776d`) reconnected to my Vite servers on :3001, probably a tab left over from the implementation run. It reran only at startup, before any agent activity, and no assertion depends on it.
- **H. MCP:** there is no MCP route on develop, so `mcp_interactions` could only be checked at the unit level (`record_interaction("mcp")` in `usage_test.py`).

## Unit tests
- `uv run pytest lib/tests/streamlit/runtime/agent/usage_test.py lib/tests/streamlit/web/server/starlette/starlette_agent_routes_test.py -q`: **93 passed**, 5 pandas deprecation warnings unrelated to the feature.
- Also run: `interaction_test.py`, `interaction_integration_test.py`, `metrics_util_test.py`: 311 passed, 2 skipped.
- `cd frontend && yarn test app/src/MetricsManager.test.ts`: 28 passed.

## Artifacts (`work-tmp/qa/agent-api-usage-metrics/`)
- `test-plan.md`, `app.py`, `qa_lib.py`, `qa_test.py` (main harness), `results.json` (run 1), `results-on.json` (API-on rerun), `qa_test.out`, `qa_test_on.out`
- `runs/{api-on,api-off,stats-off,toggle}/`: `backend*.log`, `frontend.log`, `backend.cmd`, `requests*.txt`, per-tab `*-events.json` / `*-console.txt`
- `ab_responses.py`, `runs/ab/` (branch and nightly responses, `summary.json`, OpenAPI dumps), `dump_openapi.py`
- `header_fuzz.py` + `runs/header-fuzz.json`; `url_variants.py` + `runs/url-variants.json`; `restart_probe.py` + `restart_probe.out`; `fork_probe.py`; `types_probe.py`
- Screenshots: `s5_on_no_activity.png`, `s7_render_on.png`, `s3_render_off.png`

All servers started during QA were stopped.
