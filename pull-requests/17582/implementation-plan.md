# PR 3 implementation plan: agent sessions and the `interact` route

Branch: `feature/agent-sessions-interact` (develop with PR 1, element descriptions, and PR 2,
the snapshot builder #17527, merged).

Inputs: `specs/2026-08-28-agent-app-interface/product-spec.md`, the stack plan
(`implementation-plan.md`, "PR 3"), and the prototype (`origin/feature/agent-api-prototype`,
extracted under `work-tmp/prototype/`, plus its `work-tmp/verify_*.py` checks in the
`agent-api-prototype` workspace).

## 1. Scope

The first PR an agent can use, behind a hidden flag. With `server.enableAgentApi` on, a
program can `POST /_stcore/agent/interact` to create an isolated session, read any page
(tree, widget values, `actions`), rerun, navigate, and run a parameterized report in one
call (`page` + `query_params` seeding `bind="query-params"` widgets). Nothing can be set:
`widget_state` and `trigger` stay unknown request fields until PR 4.

No proto or frontend changes. `ContextInfo` fields are already proto3 `optional`
(`proto/streamlit/proto/ClientState.proto`), and the frontend already sends every field
(`frontend/app/src/App.tsx`, `contextInfo` in `sendRerunBackMsg`).

## 2. Requirements

### From the product spec

- **One executing route** (`v1 is one operation`). Request fields in PR 3: `session_id`,
  `page`, `query_params`, `context`. Omitting `session_id` creates a session and runs the
  app. An unknown or expired handle is `unknown_session`, never a silent fresh start.
- **The request blocks until the app settles** and returns the end state of the whole run
  chain (callbacks, `st.rerun()`, `st.switch_page`, queued fragment reruns). Mid-run output
  (spinners, streaming chunks) never appears.
- **A slow run is collected, not restarted.** Past `server.agentRunTimeout` the answer is
  `202` + `run_timed_out` + `session_id`, and the run keeps going. State table:

  | Session state | Retry (only `session_id`, or the same request) | Different request |
  | --- | --- | --- |
  | Idle | Runs | Runs |
  | Serving a request | `session_busy` | `session_busy` |
  | Running a timed-out interaction | Waits for it, returns its result | `session_busy` |
  | Holding a timed-out interaction's result | Returns it at once | Discards it, runs |

  A result is collected once. A client that disconnects while waiting, or while its
  snapshot is being built, counts as timed out, and its retry collects.
- **No read route, no delete route.** An `interact` with no changes is an explicit rerun.
  Sessions are reclaimed after `server.agentSessionTTL` of inactivity.
- **An agent session is an ordinary session with a different client.** Caches are shared;
  session state and query string are its own. An edit takes effect on the next interaction
  with state kept; `runOnSave` never applies.
- **`st.context`:** headers are the request's minus `Cookie`, `Authorization`,
  `Proxy-Authorization`, set by the request that started the run. Cookies empty. URL,
  theme, and embedding fields `None`; timezone and locale `None` unless stated in
  `context`; the offset derived from the timezone. `st.user` only from trusted headers.
- **`page`:** resolved by the runtime on a creating call (no page list exists before the
  first run), checked against the page list after the run, and the error then carries the
  new `session_id`. On later calls an unknown page is refused before anything runs. Both
  list `pages` as data. A page that exists is never an error, even if the app redirects.
- **`query_params`:** replacement mapping, omission preserves; the browser's page-change
  rule (keep embed and widget-bound parameters, drop the rest), and every widget's state
  listed on a page change.
- **Outcomes table** (rows PR 3 can produce): invalid request before execution, unknown
  session, refused before read (`host_not_allowed`, `origin_not_allowed`,
  `request_too_large`), `too_many_sessions` only on creating calls, unknown page, app
  raised (200 + `status: "error"`, PR 2), compile error (200 + `status: "error"`, PR 2),
  `session_busy`, `run_timed_out`.
- **Limits:** `agentRunTimeout` 30 s, `agentSessionTTL` 900 s, `agentMaxSessions` 100,
  one interaction in flight per session, body bounded by `server.maxWidgetStateSize`
  (25 MB). Each limit must be a whole number greater than zero.
- **Security:** served wherever the app is; WebSocket Host allow-list and identity mapping;
  any `Origin` not in `server.corsAllowedOrigins` refused; no cookie read; no CORS headers;
  a session only answers the identity that created it.
- **Relative URLs:** media URLs relative to the request (`../../media/<id>`), which also
  works behind `server.baseUrlPath` and path-stripping proxies.

### From the stack plan

- First commit: settle on the script runner's shutdown, replacing
  `_RUN_CHAIN_SETTLE_SECONDS` and `_FINISH_GRACE_SECONDS`, with its own unit test.
- Snapshot built in a worker thread with a stand-in script context; JSON encoding moved
  into that worker too. The session stays claimed until the worker finishes.
- Error catalog in `runtime/agent/errors.py` with only the codes PR 3 can produce; routes
  read statuses from it.
- Config options hidden until PR 6.
- Public hooks instead of the prototype's private access.

## 3. What exists today (facts the design relies on)

- **Run chains live in one `ScriptRunner`.** `_run_script_thread` loops while
  `ScriptRequests.on_scriptrunner_ready()` returns `RERUN`; with nothing queued it switches
  to `STOP` atomically under the lock and the thread emits `ScriptRunnerEvent.SHUTDOWN`
  once, in a `finally`. After `STOP`, `request_rerun` returns `False` and `AppSession`
  creates a new runner. `st.rerun()`, `st.switch_page`, and fragment reruns queued during a
  run all stay inside the same runner.
- **Event ordering.** Every runner event, including each `ENQUEUE_FORWARD_MSG`, goes
  through `call_soon_threadsafe` to `_handle_scriptrunner_event_on_event_loop`, FIFO. So
  when `SHUTDOWN` is handled, every message of the chain (deltas, `script_finished`, the
  compile-error `session_event`, `session_status_changed`) is already in the browser queue
  or flushed. Events from a non-current runner are ignored. `SHUTDOWN` sets
  `self._scriptrunner = None` in a `finally`.
- **Delivery.** `Runtime._loop_coroutine` is the only caller of `flush_browser_queue()`.
  Per cycle it flushes each active session and sends that list message by message with
  `await asyncio.sleep(0)` in between, then sleeps `MESSAGE_FLUSH_INTERVAL_SECS` (5 ms)
  and waits for `need_send_data`. A session's next flush therefore proves its previous
  batch was handed to the client. `message_enqueued_callback` (`_enqueued_some_message`)
  sets `need_send_data`; it is `None` in `app_session_test.py`'s `_create_test_session`.
- **`handle_backmsg_exception`** emits stop/start/stop events with `sender =
  self._scriptrunner` (possibly `None`) and enqueues an exception message in a later
  callback, without creating a runner.
- **`AppSession` private state the prototype reads:** `_client_state.page_script_hash`,
  `_pages_manager.get_pages()` (`dict[PageHash, PageInfo]`; before `st.navigation` runs it
  returns one default entry with no `url_pathname`), `_run_on_save`, `_fragment_storage`,
  `_uploaded_file_mgr`, `_script_data.main_script_path`, `_user_info`.
  `_handle_set_run_on_save_request(new_value)` sets the flag and enqueues
  `session_status_changed`.
- **`ScriptRunContext.__init__`** required fields match the prototype's `_script_context`:
  `session_id, _enqueue, query_string, session_state (SafeSessionState),
  uploaded_file_mgr, main_script_path, user_info, fragment_storage, pages_manager`, plus
  `context_info`. `script_requests=None` makes `st.rerun()` a no-op. `enqueue_message`
  calls `ThreadState.get()`, which raises if `ThreadState` was never initialized on the
  thread's context. `SafeSessionState(state, yield_callback)` creates its own `RLock` per
  wrapper, so a second wrapper does not exclude the runner's.
- **Public `SessionState` API used:** `query_params` (dataclass field; `is_bound`,
  `get_binding_for_widget`), `get_widget_states()`. `EMBED_QUERY_PARAMS_KEYS` in
  `state/query_params.py`.
- **`Runtime`:** `connect_session(client, user_info, ...)`, `close_session(id)`,
  `handle_backmsg(id, msg, *, client=None)`, `get_client(id)`, `is_active_session(id)`.
  No public way to get an `AppSession`.
- **PR 2 surface is what the prototype expects.** `build_snapshot(*, session_id,
  messages, session_state, query_params) -> Snapshot(document, element_states)`;
  `document["pages"]` entries are `{"url_path", "title", "icon"?}`; nodes use `type`,
  `props`, `children`. Not on this branch: `rebase_media_urls`, `_map_media_urls`,
  `media_file_ids`. The `build_snapshot` docstring says to call it on the script thread
  or hold `SafeSessionState`'s lock; the agent path does neither (see 4.6).
- **Media URLs** are `/media/<id><ext>` (`MemoryMediaFileStorage(f"/{BASE_ROUTE_MEDIA}")`).
  PR 1 descriptions carry them in `props.url` (image, audio, video, pyplot, eager
  download), `props.src` (iframe), and `props.avatar` (chat message).
- **Starlette:** `create_streamlit_routes(runtime)` reads config at route creation (also
  for `st.App`, whose routes are built on first call). The static mount is an SPA
  fallback, so an unregistered GET returns the app's HTML with 200. `make_url_path` /
  `_with_base` prefix `server.baseUrlPath`. `/_stcore/` is already a reserved prefix for
  `st.App` user routes. `_gather_user_info(headers)` and `_is_host_allowed(host)` are
  private in `starlette_websocket.py`; `is_allowed_origin(origin)` is public in
  `server_util.py`; `get_max_widget_state_size_bytes()` caches its value module-globally.
- **Config:** options via `_create_option(..., visibility="hidden", type_=int)`. Hidden
  options are still CLI flags (only `sensitive` ones are blocked). Validation pattern:
  functions registered with `on_config_parsed(...)` raising `RuntimeError` (for example
  `_check_metrics_user_attributes`). `config_test.py::test_config_option_keys` lists every
  option, hidden ones included.
- **Test infrastructure:** no `pytest-asyncio`; the anyio pytest plugin is pinned to
  asyncio by `lib/tests/conftest.py::anyio_backend`, so `@pytest.mark.anyio async def
  test_...` works; `IsolatedAsyncioTestCase` is used widely. `RuntimeTestCase` +
  `MockSessionManager` give a real loop with real `AppSession`s and a mocked runner.
  `runtime_test.py::ScriptCheckTest` already starts a real `Runtime` on a temp script.
  Route tests use `TestClient(Starlette(routes=...))`; `starlette_app_test.py` builds the
  full app with a `_DummyRuntime`.
- **E2E harness:** the server runs `streamlit run <module>.py --server.fileWatcherType
  none ...` with `app_server_extra_args` appended (module scope), and polls
  `/_stcore/health` at the root, so a module cannot simply set `server.baseUrlPath`. The
  autouse `playwright_profiling` fixture already opens a `page` for every test, so
  `page.request` is free. Checked locally: neither `page.request` nor
  `playwright.request.new_context()` sends an `Origin` header
  (`work-tmp/check_playwright_origin.py`), and `page.request` shares the browser
  context's cookies. `external_test` only accepts `upload_test_assets`.

## 4. Design

### 4.1 Settle signal on `AppSession` (first commit)

Your proposed design holds up against the code. I'd keep it, with three refinements:
call it "settled" rather than "idle", loop in the waiter, and also handle
`handle_backmsg_exception`.

**Meaning.** A session is settled when no `ScriptRunner` exists or is queued to run, and
every message the last run chain enqueued has been handed to the session's client.

**API:**

```python
class AppSession:
    @property
    def is_settled(self) -> bool: ...

    async def wait_until_settled(self) -> None: ...
```

Callers bound the wait with `asyncio.timeout(...)`. "Idle" is avoided because the agent
registry already uses "idle" for the TTL, and `AppSessionState.APP_NOT_RUNNING` already
means something weaker (true between chained runs).

**State:** `_settled: asyncio.Event` (set initially; creating it outside a running loop is
fine on Python 3.11+) and `_flushes_until_settled: int | None`.

**Transitions:**

- `_create_scriptrunner`: discard any countdown, clear `_settled`. This covers the first
  run, fastReruns replacing a runner, and a rerun arriving after the old runner chose
  `STOP`.
- `SHUTDOWN` from the current runner, unless `_state == SHUTDOWN_REQUESTED`: arm the
  countdown after `self._scriptrunner = None` (inside the existing `finally`): `1` if the
  browser queue `is_empty()` (the next flush proves the in-flight batch went out), else
  `2` (the next flush hands out the trailing messages, the one after proves they went
  out). Then call `message_enqueued_callback` so a flush cycle runs.
- `flush_browser_queue`: after flushing, if armed, decrement; at zero set `_settled`,
  otherwise request another cycle.
- `shutdown()`: set `_settled` and disarm, so nothing waits on a closed session.
- `handle_backmsg_exception` with no current runner: clear `_settled` synchronously and
  arm the countdown (queue non-empty, so `2`) in the same deferred callback that enqueues
  the exception message. Without this, a waiter would wake before the error messages
  arrive and report the previous page as `ready`. With a runner, its own `SHUTDOWN`
  settles as usual.

```python
async def wait_until_settled(self) -> None:
    while not self._settled.is_set():
        await self._settled.wait()
```

The loop guards against `set()` followed by `clear()` (a new runner) before the waiter
resumes.

**Edge cases, all leaving the right state without extra code:**

- `request_rerun` dropped (after shutdown, or a fragment the storage no longer holds):
  no runner is created, so a settled session stays settled and the wait returns at once.
- `request_rerun` handed to a running runner: still unsettled until that runner shuts
  down.
- `SHUTDOWN` from a replaced runner: ignored by the existing sender check.
- `message_enqueued_callback=None` (unit tests): the poke is skipped; tests call
  `flush_browser_queue()` themselves.
- Browser sessions pay one `Event.set()/clear()` per runner and one `None` check per
  flush. Nothing waits on them.

**Constraint to document in `flush_browser_queue`'s docstring:** the delivery proof
holds only because the Runtime loop is the sole caller and finishes sending a session's
batch before flushing it again.

**Alternatives rejected:**

- Detect settle from the message stream: impossible without a protocol change, since
  `script_finished` + `session_status_changed(false)` also appear between chained runs.
- Flush the agent's queue from the agent layer: reorders messages against a batch the
  Runtime loop may still be sending.
- Count enqueued vs. received messages: the queue coalesces deltas and clears on
  `SCRIPT_STARTED`, so the counts never match.

### 4.2 Other public hooks

```python
# lib/streamlit/runtime/runtime.py
class Runtime:
    def get_app_session(self, session_id: str) -> AppSession | None:
        """Threading: SAFE, with the same caveat as get_client."""

# lib/streamlit/runtime/app_session.py
class AppSession:
    def set_run_on_save(self, enabled: bool) -> None: ...  # BackMsg handler delegates
    @property
    def page_script_hash(self) -> PageHash: ...             # _client_state.page_script_hash
    def get_pages(self) -> dict[PageHash, PageInfo]: ...     # _pages_manager.get_pages()
    def create_detached_script_run_ctx(
        self, *, query_string: str, context_info: ContextInfo | None
    ) -> ScriptRunContext: ...
```

`create_detached_script_run_ctx` builds a context for reading this session's state
outside a run: its `_enqueue` drops messages, `session_state` is a fresh
`SafeSessionState` over the session's `SessionState` with a no-op yield callback,
`script_requests` is `None`, and the user info, fragment storage, pages manager, upload
manager, and main script path are the session's. It never attaches itself to a thread.

"Whether a fragment is still held" is not added: PR 3 sends no fragment-scoped reruns,
and fragment pruning in the client works from `new_session.fragment_ids_this_run`. It
lands in PR 4 with `resolve_fragment`.

**WebSocket helpers.** Move `_gather_user_info` and `_is_host_allowed` from
`starlette_websocket.py` to `starlette_app_utils.py` as public `gather_user_info(headers)`
and `is_host_allowed(host)`. The WebSocket handler and `_is_origin_allowed` import them
from there, and their tests move to `starlette_app_utils_test.py`. Both route modules then
share one implementation without the agent routes importing the WebSocket handler. If
reviewers prefer less churn, the fallback is dropping the underscores in place.

### 4.3 `AgentSessionClient` (`runtime/agent/interaction.py`)

Port the prototype's buffer: deltas tagged with the producing run's `script_run_id`; an
element rewritten at the same `delta_path` replaces its earlier write; a block at a path
invalidates the in-place index at and below it (container rebuild); latest non-delta
message kept per type; prune on `FINISHED_SUCCESSFULLY`,
`FINISHED_FRAGMENT_RUN_SUCCESSFULLY`, `FINISHED_WITH_COMPILE_ERROR`, scoped to the run's
`fragment_ids_this_run`. `write_forward_msg` catches everything and logs.

Changes from the prototype:

- No `asyncio.Event`, `wait_until_settled`, or `run_finished`. Settling belongs to
  `AppSession`, so the client is a plain synchronous buffer.
- `session_event` messages are kept per event kind (`session_event.WhichOneof("type")`),
  so a `script_changed_on_disk` arriving between a compile error and the build cannot
  evict `script_compilation_exception`, which PR 2's `_compilation_exception` needs.
- Kept: `finished_at` (set on a settling `script_finished`, feeds the TTL),
  `query_string_update` (from `page_info_changed`), `request_context`, `messages`,
  `begin_interaction()` (clears `query_string_update`).

`_RequestContext(headers)` drops `cookie`, `authorization`, `proxy-authorization`
(case-insensitive); `cookies` is `{}`; `remote_ip` is `None`.

### 4.4 `AgentSessionRegistry`

```python
class AgentSessionRegistry:
    def __init__(self, runtime: Runtime) -> None: ...
    def create(self, user_info: UserInfoType) -> AgentSession: ...   # too_many_sessions
    def get(self, handle: str, user_info: UserInfoType) -> AgentSession: ...  # unknown_session
    def app_session(self, session: AgentSession) -> AppSession: ...  # unknown_session if gone
    def close(self, handle: str) -> None: ...
```

- `create`: reclaim idle sessions, check `agentMaxSessions`, `runtime.connect_session`,
  `agent_spec.register_agent_session`, `secrets.token_hex(16)` handle `s_<hex>`,
  `app_session.set_run_on_save(False)`, start the sweeper task if none is running.
- `get`: reclaim, then look up. A missing handle or a different `user_info` gets
  `unknown_session`, with the TTL in minutes in the message.
- `close`: `forget_agent_session`, `runtime.close_session`.
- Idle since `max(last_used, client.finished_at)`. Never reclaimed while `busy`, or while
  a timed-out run is still going (`timed_out is not None and not app_session.is_settled`).
- Sweeper: sleeps `min(ttl, _SWEEP_SECONDS)` (60 s), reclaims, and exits when no sessions
  remain or the runtime is stopping or stopped. The prototype kept looping after a stop.
- Limits are read per request: `float(...)` for timeout and TTL, so tests can patch
  sub-second values (validation runs only at parse); `int(...)` for the cap.
- `AgentSession` fields: `handle, session_id, client, query_string, context_info,
  user_info, last_used, pages, busy, released, timed_out`. No `element_states` (PR 4) or
  `media_ids` (MCP).

### 4.5 `interact`

```python
async def interact(
    runtime: Runtime,
    registry: AgentSessionRegistry,
    request: dict[str, Any],
    *,
    user_info: UserInfoType,
    headers: Iterable[tuple[str, str]],
    encode: Callable[[dict[str, Any]], bytes],
) -> bytes: ...
```

Flow, following the prototype:

1. `_validate_request_shape`: refuse invalid Unicode anywhere (iterative walk over keys
   and values); refuse unknown fields, so `widget_state` and `trigger` are refused here;
   type-check `page`; parse `query_params` and `context` (the timezone must be an IANA
   name from `zoneinfo.available_timezones()`, case-exact; the locale must be a BCP 47
   shape, at most 64 characters). All of this happens before a session is allocated.
2. Creating call: `registry.create`. Otherwise `session_id` must be a string, then
   `registry.get`.
3. If busy and the request collects (client gone during the build), wait for `released`
   up to the run timeout. Still busy: `session_busy`. Check and claim with no `await` in
   between.
4. `_run_interaction`. Collect a pending timed-out interaction (only `session_id`, or the
   same action fields); `session_busy` for a different request while it is unsettled;
   otherwise build `BackMsg.rerun_script` from `app_session.page_script_hash`,
   `session.query_string`, and the stored or new `context_info`; resolve `page` with
   `_resolve_page(app_session.get_pages(), page, can_defer=is_new_session,
   listed=session.pages)` (refactored to take the page dict so it is testable without a
   session); apply the page-change rule and list every widget state on a page change;
   replace `query_params` if given; set `request_context` and `begin_interaction()`, then
   `runtime.handle_backmsg`.
5. `_settle`, then `_wait_and_build`. Wait with `async with asyncio.timeout(remaining):
   await app_session.wait_until_settled()`. On `TimeoutError`, keep the interaction as
   `timed_out` and raise `run_timed_out` (202, `session_id`, elapsed seconds) unless
   `app_session.is_settled` turned true in the meantime. This replaces `_no_run_coming`
   and `_app_is_running`. On `CancelledError`, mark `timed_out` and re-raise.
6. Build and encode in the worker (4.6), shielded. If cancelled during the build, keep
   the session claimed until the worker finishes, store the result on the interaction for
   the retry, and re-raise.
7. Store `session.pages`, `last_used`, and the query string (the run's
   `page_info_changed`, else what was sent). Check a deferred page against `pages`
   (`unknown_page` with `details={"pages": ...}` and `session_id`). Return the body bytes.
8. Error handling: an `AgentRequestError` on a creating call gets the new handle
   attached. Any other exception on a creating call closes the session. `finally`
   releases the claim.

### 4.6 Snapshot build and encoding off the loop

```python
@dataclass
class _Built:
    snapshot: Snapshot
    body: bytes


def _build_in_worker(
    ctx: ScriptRunContext, encode: Callable[[dict[str, Any]], bytes], **build_kwargs: Any
) -> _Built: ...
```

- Messages are copied on the loop (`client.messages`), then the worker runs under
  `asyncio.to_thread`, which copies the contextvars context.
- In the worker: `setattr(thread, SCRIPT_RUN_CONTEXT_ATTR_NAME, ctx)` and
  `ThreadState.initialize(active_script_hash=ctx.pages_manager.main_script_hash)`; build;
  `encode(snapshot.document)`; clear the thread attribute in `finally` (executor threads
  are reused). `ThreadState` goes into the copied context, so it never leaks. Seeding it
  means a `format_func` that calls an `st.*` command is silently dropped instead of
  raising and reporting `null`.
- The route supplies `encode`: `snapshot.rebase_media_urls(document,
  media_path="/media", prefix="../..")` plus Starlette's exact JSON rendering
  (`json.dumps(..., ensure_ascii=False, allow_nan=False, indent=None,
  separators=(",", ":")).encode("utf-8")`). URL policy stays in the web layer;
  `interaction.py` stays HTTP-agnostic and still runs encoding off the loop. A later MCP
  endpoint can pass its own `encode`.
- A NaN or lone surrogate in app output raises in the worker and becomes
  `internal_error`; a creating call then closes its session (consistent with 4.5.8).
- Concurrency invariant, written into `build_snapshot`'s docstring (a PR 2 file): session
  state is read without a lock, which is safe on the script thread or while no run can
  start. The agent path relies on the session being claimed and settled, `runOnSave` off,
  and no other client.

### 4.7 `st.context` for agent sessions

- `runtime/context.py`: add `_context_info_field(name)` with overloads (`str | None`,
  `int | None`, `bool | None`); return `None` when `ctx.context_info` is `None` or
  `not HasField(name)`. Use it for `timezone`, `timezone_offset`, `locale`, `url` (then
  the existing trim), `is_embedded`, and `theme` (`color_scheme`).
- `app_session.py::request_rerun`: `context_info=client_state.context_info if
  client_state.HasField("context_info") else None`.
- Browsers send every field, so their behavior is unchanged. Existing `context_test.py`
  tests use `MagicMock` context info, whose `HasField` is truthy, so they keep passing.
  New tests use real protos.

### 4.8 Routes (`web/server/starlette/starlette_agent_routes.py`)

```python
def create_agent_routes(runtime: Runtime, base_url: str | None) -> list[BaseRoute]: ...
```

- One `Route(make_url_path(base_url or "", "_stcore/agent/interact"), ...,
  methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])`. Any method other than
  POST gets `405` with `Allow: POST`; this checks first, even with the API off, so no
  method falls through to the SPA's HTML.
- Registered from `create_streamlit_routes` after the auth routes and before the static
  routes, always. With `server.enableAgentApi` off (read at route creation, like
  `enableStaticServing`) a POST answers `403 not_available` and no registry exists.
- POST order: `not_available`, then `host_not_allowed` (`is_host_allowed`), then
  `origin_not_allowed` (any `Origin` not in `server.corsAllowedOrigins`, including
  same-origin), then the body: refused early via `Content-Length` and while streaming
  past `get_max_widget_state_size_bytes()` with `request_too_large`. Strict JSON: no
  NaN/Infinity, and invalid UTF-8, deep nesting, and oversized integer strings all map to
  `invalid_request`. An empty body means `{}`; a non-object is `invalid_request`.
- Never reads `request.cookies` or `request.session`. `user_info=gather_user_info(
  request.headers)`; `headers=request.headers.items()`.
- `_unless_disconnected(request, work)` polls `request.is_disconnected()` every second
  and cancels on disconnect; the response is `202 run_timed_out`, which nobody reads.
- Success: `Response(body, media_type="application/json")`. Errors: `JSONResponse` with
  `{"error": {"code", "message", **details}, "session_id"?}` and the status from
  `errors.error_status(code)`. `internal_error` logs with `_LOGGER.exception` and names
  no cause. A refused Host or Origin logs at debug level only.
- Not in PR 3: the schema route, the MCP route, the `Link` header, `_log_interaction`.

### 4.9 Errors (`runtime/agent/errors.py`)

```python
AgentErrorCode: TypeAlias = Literal[
    "invalid_request", "request_too_large", "unknown_session", "unknown_page",
    "session_busy", "run_timed_out", "internal_error", "not_available",
    "host_not_allowed", "origin_not_allowed", "too_many_sessions",
]
ERROR_CATALOG: Final[dict[AgentErrorCode, tuple[int, str]]]  # 400 413 404 404 409 202 500 403 403 403 429
def error_status(code: AgentErrorCode) -> int: ...  # KeyError on an unknown code


class AgentRequestError(Exception):
    def __init__(
        self,
        code: AgentErrorCode,
        message: str,
        *,
        session_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None: ...
```

The one-line meanings are ported from the prototype's `protocol.py`, reworded where they
mention codes or features PR 3 lacks (navigation combined with widget changes, writes).
The `Literal` makes a typo a type error; a test pins the catalog to the alias.

### 4.10 Config (`lib/streamlit/config.py`)

Four `_create_option` calls after `server.disconnectedSessionTTL`, all
`visibility="hidden"`:

| Option | Default | `type_` |
| --- | --- | --- |
| `server.enableAgentApi` | `False` | `bool` |
| `server.agentRunTimeout` | `30` | `int` |
| `server.agentSessionTTL` | `900` | `int` |
| `server.agentMaxSessions` | `100` | `int` |

Descriptions come from the prototype, minus MCP mentions. Validation lives in a new
`_check_agent_api_limits()` registered with `on_config_parsed(...)`, following
`_check_metrics_user_attributes`, rather than inside `_check_conflicts`. It refuses
`bool`, non-numbers, non-finite, fractional, and values `<= 0`, raising `RuntimeError`.
Whole floats such as `30.0` pass. TOML is the only source that can supply bool,
fractions, NaN, or infinity; click's `int` type rejects them on the CLI. No
`server.agentPreviewRows` (PR 5).

## 5. Files

**Create**

- `lib/streamlit/runtime/agent/errors.py`
- `lib/streamlit/runtime/agent/interaction.py`
- `lib/streamlit/web/server/starlette/starlette_agent_routes.py`
- `lib/tests/streamlit/runtime/agent/errors_test.py`
- `lib/tests/streamlit/runtime/agent/interaction_test.py` (pure unit)
- `lib/tests/streamlit/runtime/agent/interaction_integration_test.py` (real `Runtime`)
- `lib/tests/streamlit/runtime/agent/run_gate.py` (test helper: `threading.Event`s a
  temp script imports, to hold a run deterministically)
- `lib/tests/streamlit/web/server/starlette/starlette_agent_routes_test.py`
- `e2e_playwright/agent_api_interact.py`, `e2e_playwright/agent_api_interact_test.py`

**Modify**

- `lib/streamlit/runtime/app_session.py`: settle signal, hooks, `context_info` `None`
- `lib/streamlit/runtime/runtime.py`: `get_app_session`
- `lib/streamlit/runtime/context.py`: `_context_info_field`
- `lib/streamlit/config.py`: four options, `_check_agent_api_limits`
- `lib/streamlit/runtime/agent/snapshot.py`: `rebase_media_urls`, `_map_media_urls`, the
  `build_snapshot` docstring's locking note
- `lib/streamlit/runtime/agent/__init__.py`: docstring lists `interaction` and `errors`
- `lib/streamlit/web/server/starlette/starlette_app.py`: register `create_agent_routes`
- `lib/streamlit/web/server/starlette/starlette_app_utils.py`: `is_host_allowed`,
  `gather_user_info`
- `lib/streamlit/web/server/starlette/starlette_websocket.py`: use the moved helpers
- Tests: `app_session_test.py`, `runtime_test.py`, `context_test.py`, `config_test.py`,
  `agent/snapshot_test.py`, `starlette_websocket_test.py` (imports and moved cases),
  `starlette_app_utils_test.py`, `starlette_app_test.py`
- `e2e_playwright/auth_test.py`: add `--server.enableAgentApi=true` and one test
- `.claude/skills/understanding-streamlit-architecture/references/backend.md`: the
  settle signal under AppSession; agent sessions and `/_stcore/agent/interact` (hidden
  flag) under Web server

**Not touched:** protos, frontend, `pyproject.toml`/`uv.lock` (stdlib `json` and
`zoneinfo`; `tzdata` already arrives through pandas), typing tests and AppTest (no
public `st.*` change).

## 6. Commits, in order

1. **Settle on the script runner's shutdown.** `AppSession.is_settled`,
   `wait_until_settled`, and the transitions in 4.1, with tests in `app_session_test.py`
   and `runtime_test.py`. No agent code.
2. **Public hooks.** `Runtime.get_app_session`; `AppSession.set_run_on_save`,
   `page_script_hash`, `get_pages`, `create_detached_script_run_ctx`; move
   `is_host_allowed` and `gather_user_info`. Tests.
3. **`st.context` reads unset browser fields as `None`.** `context.py`,
   `app_session.py`, real-protobuf tests.
4. **Config options and validation.** `config.py`, `config_test.py`.
5. **Error catalog and media URL rebasing.** `errors.py`, `snapshot.rebase_media_urls`,
   the `build_snapshot` docstring, tests.
6. **`AgentSessionClient`.** Plus `interaction_test.py` client cases.
7. **Registry and `interact`.** Plus the remaining unit tests and
   `interaction_integration_test.py`.
8. **Routes.** `starlette_agent_routes.py`, registration in `starlette_app.py`, route
   tests, `starlette_app_test.py` cases.
9. **E2E.** `agent_api_interact*`, `auth_test.py`.
10. **Docs.** Architecture reference and the `agent/__init__.py` docstring.

Run `make check` at the end; run the new E2E modules with `make run-e2e-test`.

## 7. Divergences from the prototype

| Prototype | PR 3 | Why |
| --- | --- | --- |
| 50 ms chain grace, 1 s finish grace, `_no_run_coming`, `_app_is_running`, client `_run_finished` | `AppSession` settle signal | Exact under load; no fixed latency (stack plan) |
| JSON encoded on the loop by `JSONResponse` | Encoded, with media URLs rebased, in the build worker; `interact` returns bytes | Stack plan: nothing heavy on the loop |
| `ERROR_CATALOG` in `protocol.py`, `error_status` defaults to 400 | `errors.py`, PR 3 codes only, `Literal` codes, `KeyError` on unknown | Catalog grows per PR; typos caught |
| `widget_state` / `trigger` in `REQUEST_FIELDS`, `widget_patch`, navigation + writes check, fragment-held check, `element_states` | Absent; the fields are unknown | PR 4 |
| `media_ids`, `media_file_ids`, MCP route, schema route, `Link` header, `_log_interaction`, `session_digest` | Absent; the reclaim debug log names the internal session id, which `AppSession` already logs | MCP follow-up, PR 6, audit-log follow-up |
| Private access: `runtime._session_mgr`, `_run_on_save = False`, `_client_state`, `_pages_manager`, `_script_context` reading five privates | Public hooks (4.2) | Stack plan |
| Imports `_gather_user_info`, `_is_host_allowed` from the WebSocket module | Public in `starlette_app_utils.py` | Shared helper module |
| `enableAgentApi`, limits visible; `agentPreviewRows` | All hidden; no preview rows | Stack plan; PR 5 |
| Limit validation loop in `_check_conflicts` | Own `on_config_parsed` check | Existing pattern, testable alone |
| Stand-in context without `ThreadState` | `ThreadState` seeded in the worker's copied context | `st.*` calls in a `format_func` no longer null the value |
| `session_event` kept as one latest entry | Kept per event kind | A disk-change event cannot evict a compile error |
| Sweeper loops until no sessions | Also stops when the runtime stops | No orphan task at shutdown |
| `handle_backmsg_exception` invisible to settle | Re-arms settle when no runner | The error reaches the snapshot |
| `_resolve_page(app_session, ...)` | `_resolve_page(pages, ...)` | Unit-testable |

## 8. Left for later PRs

- **PR 4:** `widget_state`, `trigger`, `widget_patch.py`, `ElementState` storage and
  checks, `resolve_fragment` plus the fragment-held hook, the navigation-with-writes
  refusal, setting a bound widget dropping its parameter, `SessionState` hooks for widget
  metadata and key-to-ID mapping. Note for PR 4: trigger payloads are reset in
  `on_script_finished`, before a post-settle build reads them (PR 2's `build_snapshot`
  docstring).
- **PR 5:** the `data` block, `data.url`, `server.agentPreviewRows`, data offload.
- **PR 6:** OpenAPI document and schema route, `Link: rel="service-desc"`, `index.html`
  hint, making the flag visible (and the three limits public, per the spec), user docs.
- **Follow-ups:** MCP endpoint, audit log, usage metrics.

## 9. Test strategy

### Unit tests

**`runtime/app_session_test.py` (commit 1)**
- A new session is settled.
- Creating a runner unsettles it.
- `SHUTDOWN` with an empty queue settles after one flush and pokes the callback.
- `SHUTDOWN` with queued messages stays unsettled after the flush that returns them, and
  settles on the next.
- `SHUTDOWN` from a replaced runner is ignored.
- A runner created mid-countdown discards it; its own `SHUTDOWN` re-arms.
- `wait_until_settled` returns at once when settled, wakes on settle, and keeps waiting
  through a set-then-clear.
- `shutdown()` releases a waiter, and `SHUTDOWN` during `SHUTDOWN_REQUESTED` arms
  nothing.
- A dropped rerun (missing fragment) leaves the session settled.
- `handle_backmsg_exception` with no runner settles only after its messages are flushed
  twice.
- No error when `message_enqueued_callback` is `None`.

**`runtime/app_session_test.py` (later commits)**
- `set_run_on_save` updates the flag, and the BackMsg handler still notifies.
- `page_script_hash` follows `SCRIPT_STARTED`.
- `get_pages` returns the manager's copy.
- `create_detached_script_run_ctx` drops enqueued messages and carries the session's
  state, user info, query string, and context info.
- A `ClientState` without `context_info` yields `RerunData.context_info is None`; with
  it, the value is kept.

**`runtime/runtime_test.py`**
- `get_app_session` returns the session; `None` for unknown and closed ids.
- With a real Runtime loop (`RuntimeTestCase`), a recording client, and a mocked runner's
  `SHUTDOWN`: `wait_until_settled` returns only after the client has received the
  trailing message enqueued just before `SHUTDOWN`.

**`runtime/context_test.py`**
- With a real `ContextInfo`: unset fields read `None` (timezone, offset, locale, url,
  is_embedded, theme type).
- An explicit `timezone_offset=0` and `is_embedded=False` are kept.
- URL trimming still applies to a set URL.

**`config_test.py`**
- Option list updated.
- Defaults and hidden visibility.
- `_check_agent_api_limits` refuses `True`, `1.5`, `nan`, `inf`, `0`, `-1`, `"30"` per
  option, and accepts `1` and `30.0`.

**`agent/errors_test.py`**
- The catalog's keys equal the `AgentErrorCode` literals, which equal the PR 3 list.
- Each status, including `run_timed_out` as 202.
- `error_status` raises on an unknown code.

**`agent/snapshot_test.py`**
- `rebase_media_urls` rewrites `/media/...` in `url`, `src`, `avatar`, including lists
  and nested children.
- It leaves external links (for example a link button's `https://...`) and other props
  untouched.

**`agent/interaction_test.py` (no runtime)**
- Client: accumulation; an in-place rewrite at a path; a cleared and rebuilt container
  keeps only the new child (port of `verify_container_rebuild`); a full run prunes older
  runs.
- Client: a fragment run prunes only its fragment's deltas; a full run interrupted by
  `st.rerun(scope="fragment")` from a callback keeps the app (recorded sequence:
  `FINISHED_EARLY_FOR_RERUN`, then a fragment run).
- Client: a compile error prunes; the latest message is kept per type and the latest
  `session_event` per kind; `query_string_update` comes from `page_info_changed`;
  `finished_at` advances only on settling statuses.
- Client: `write_forward_msg` swallows and logs an internal failure.
- Request shape: unknown fields including `widget_state` and `trigger`; type errors; lone
  surrogates in nested keys and values.
- `query_params`: non-dict values, non-list values, non-string items; blank values kept.
- `context`: unknown keys; `europe/berlin` refused; offsets for `+05:30` and `-03:30`;
  locale shape and length.
- `_resolve_page`: hit by `url_path`; `""` for the default page; slashes stripped;
  deferral only on a creating call with only the default page known; the refusal lists
  `listed` pages or ones derived from the page dict.
- Page-change rule: embed keys case-insensitive, bound keys kept, others dropped.
- `_collects` and `_idle_since` against the state table.

**`agent/interaction_integration_test.py`** (real `Runtime` + `WebsocketSessionManager`
on temp scripts, `server.fileWatcherType=none`, `@pytest.mark.anyio`; reset
`Runtime._instance` on teardown; a `run_gate` module holds runs open deterministically)

- **Creating and rerunning:** the call returns a snapshot whose `session_id` matches
  `^s_[0-9a-f]{32}$`; elements are described, which proves the session is recording; a
  rerun keeps session state.
- **Settle under load (port of `verify_settle`):** a script that queues a rerun after its
  last yield point, so the run finishes successfully and `on_scriptrunner_ready` picks up
  the rerun, with `ScriptRunner._run_script` patched to sleep 200 ms before each later
  run. The response shows the third run, never an intermediate one.
- **Timeout state table (port of `verify_timeout`)**, with the gate:
  - The creating call times out with 202, `session_id`, and the remedy text.
  - Only `session_id` collects; so does the same request.
  - A different request meanwhile is `session_busy`.
  - A finished, held result is returned at once; it is collected once.
  - A different request after the finish discards it and runs.
  - A run longer than two timeouts finishes on the third call, as one run.
- **Disconnect (ports of `verify_disconnect`, `verify_build_reuse`):**
  - Cancelling during the wait: the retry collects, and the run happened once.
  - Cancelling during a slowed build: the session stays busy until the build ends; the
    retry waits and returns the same bytes without building again; a different request
    meanwhile is `session_busy`.
- **Concurrency:** two requests on one session via `asyncio.gather`; exactly one runs.
- **Pages (ports of `verify_qp_nav`, `verify_params`), on an `st.navigation` app:**
  - A creating call lands on the named page.
  - An unknown page on a creating call gives `unknown_page` with `session_id` and
    `error.pages` after one run.
  - An unknown page later is refused before running (a run counter does not move).
  - Following a `page_link`'s `page` and `query_params` works.
  - On a page change, a shared sidebar widget bound to query params keeps its value and
    parameter, an unbound parameter is dropped, and embed parameters are kept.
  - A bound widget takes its value from `query_params` on a creating call.
- **Context and headers (port of `verify_headers`):**
  - Timezone and locale reach `st.context`; omission preserves; a new one replaces.
  - `url`, `is_embedded`, and `theme.type` are `None`; cookies are empty.
  - Each request's headers reach `st.context.headers`; `Cookie`, `Authorization`, and
    `Proxy-Authorization` are withheld.
  - A refused request does not change the headers of a timed-out run it cannot start.
- **Edits (port of `verify_run_on_save`):** with `server.runOnSave=True` patched, the
  script is rewritten and the watcher simulated via `app_session._on_source_file_changed(
  path)`. No run starts (still settled, only `script_changed_on_disk` buffered), and the
  next interaction shows the new script with session state kept. An edit into a syntax
  error gives `status: "error"` with the compile exception, which a following disk-change
  event does not hide.
- **Stand-in context:** a `format_func` reading `st.session_state` and
  `st.context.timezone` reports the label the run showed; one that calls `st.write` still
  reports its value.
- **Failures:** a creating call whose build raises closes its session (registry empty,
  runtime has no session, `agent_spec` forgot it); invalid Unicode never calls
  `connect_session`.
- **Registry, together:** cap 1, TTL patched small, `_SWEEP_SECONDS` patched,
  `time.monotonic` controlled.
  - A timed-out run still going is not reclaimed, and a second creating call gets
    `too_many_sessions`.
  - After the run finishes and the TTL passes, the timer reclaims it with no request, and
    a creating call succeeds.
  - A request carrying a different identity gets `unknown_session`, as does a reclaimed
    handle.

**`web/server/starlette/starlette_agent_routes_test.py`**

With a `MagicMock` runtime, asserting that nothing executes (`connect_session` not
called):
- `405` with `Allow: POST` for GET, HEAD, PUT, PATCH, DELETE, and OPTIONS, with the API
  on and off.
- `403 not_available` when off.
- `host_not_allowed` with `server.allowedHosts` set.
- `origin_not_allowed`, accepted when the origin is listed.
- `request_too_large` by `Content-Length` and by a streamed body without one (reset the
  `runtime_util` cache).
- Invalid JSON variants; a non-object body; error body shape; statuses taken from the
  catalog.
- `internal_error` hides the cause.
- `_unless_disconnected` cancels the work and answers 202.

With a real runtime behind a Starlette lifespan (agent and media routes,
`TestClient`):
- 200, 202, 404, 409, and 429 end to end.
- With `server.baseUrlPath="base"`, the route lives at `/base/_stcore/agent/interact`,
  and `urljoin(request_url, image_url)` serves the image from `/base/media/...` (port of
  `verify_unversioned_routes`; local coverage for the base path).
- A `_streamlit_user` cookie leaves `st.user` anonymous and `st.context.cookies` empty.

**`starlette_app_test.py`**
- With defaults, `POST /_stcore/agent/interact` is `403 not_available` and GET is `405`,
  not the SPA's `index.html`.

**`starlette_app_utils_test.py`**
- Moved `is_host_allowed` and `gather_user_info` cases.

### E2E

**`e2e_playwright/agent_api_interact.py`**: `st.navigation` with pages:

- `home` (default): an `st.image` of a NumPy array, so no uploaded asset is needed, and
  `st.text` lines for `timezone=`, `locale=`, `url=`, `token=present|absent` (from
  `Sf-Context-Current-User-Token`), `user=` (`st.user.get("email")`),
  `logged_in=`, and `cookies=<count>`.
- `report`: `st.selectbox("Quarter", ..., key="quarter", bind="query-params")`.
- `slow`: increments `starts`, sleeps 3 s, increments `done`.
- A sidebar `st.selectbox("Region", ..., key="region", bind="query-params")` and a
  `runs=` counter, shared by every page.

**`e2e_playwright/agent_api_interact_test.py`**: `app_server_extra_args =
["--server.enableAgentApi=true", "--server.agentRunTimeout=2"]`. All calls use
`page.request` against `build_app_url(app_base_url, path="/_stcore/agent/interact")`.

| Test | External | Covers |
| --- | --- | --- |
| `test_create_rerun_navigate_and_refuse_unknown_page` | no | create (handle shape, status, pages, actions), rerun, navigate, later unknown page refused with nothing run |
| `test_parameterized_report_in_one_creating_call` | no | `page` + `query_params` seed bound widgets; page change drops `utm`, keeps `region`; creating-call unknown page answers with `session_id` and `pages`, and that session continues |
| `test_slow_run_times_out_and_is_collected` | no | 202 + `session_id`; different request `session_busy`; retry `{session_id}` in a bounded loop until 200 with `starts=1 done=1` |
| `test_snapshot_urls_context_and_headers_follow_the_request` | yes | image URL starts with `../../media/` and resolves with `urljoin` (through `server.baseUrlPath` or a path-stripping proxy when the external URL has a prefix); `context` timezone and locale reach the app; the caller's-rights token header is present on every interaction (SiS injects it; locally the test sends it) |
| `test_refuses_web_pages_and_ignores_client_identity` | yes | `Origin` refused (403 `origin_not_allowed`); GET and PUT get 405, not HTML; identity headers carrying a sentinel value (`X-Forwarded-Email`, `X-Forwarded-User`, `X-Auth-Request-Email`, `Remote-User`) never reach `st.user`; context cookies, including a forged `_streamlit_user` and any real login cookies from `--browser-state-path`, give `logged_in=False` and `cookies=0` |

**`e2e_playwright/auth_test.py`**: add the flag to `app_server_extra_args` and
`test_login_cookie_does_not_authenticate_agent_api`. Log in through the fake OIDC
server, then `app.request.post(...)` (sharing the login cookies). The snapshot contains
"NOT LOGGED IN" and not "YOU ARE LOGGED IN". Local only: it depends on the mock OIDC
server.

**Not in E2E, and why:**

- **An edit applying on the next interaction:** the harness runs with
  `--server.fileWatcherType none` from the repo copy of the script, and editing it would
  race xdist workers and dirty the checkout. The integration test covers it
  deterministically.
- **A local `server.baseUrlPath` module:** the harness polls `/_stcore/health` at the
  root. The route test covers it.
- **A real path-stripping proxy and a real SiS token:** these exist only in external
  runs. Those runs must deploy `agent_api_interact.py` with
  `server.enableAgentApi=true`.

## 10. Risks and open questions

1. **The settle proof depends on the Runtime loop being the only flusher**, finishing a
   session's batch before flushing it again. It is documented on `flush_browser_queue`
   and pinned by the `runtime_test.py` case. A future concurrent flusher breaks it.
2. **A run that never finishes pins its session forever.** While a timed-out run is
   still going, it is exempt from the TTL (spec'd), so a hung app can exhaust
   `agentMaxSessions`. Raise this in the security review; stopping such runs after a TTL
   would be a follow-up.
3. **WebSocket reconnect could take over an agent session.** A WebSocket client that
   names an agent session's internal `AppSession` id as `existing_session_id` (with
   matching, often anonymous, `user_info`) would take it over. The id never leaves the
   server except in debug logs, the same exposure as browser sessions. Consider marking
   agent sessions non-resumable (a small new hook; `clear_user_info` is wrong because it
   wipes `st.user`). Decide in review.
4. **The lock-free snapshot read rests on four invariants:** claimed, settled,
   `runOnSave` off, one client. PR 4's writes must keep them.
5. **Request parsing runs on the event loop.** JSON parsing and the Unicode walk of up to
   25 MB happen on the loop, as WebSocket frames are parsed today.
6. **Snapshots and fired triggers (PR 4).** Building after settle never sees a fired
   `chat_input` or `menu_button` payload, because payloads are reset in
   `on_script_finished`.
7. **E2E timing.** The timeout test relies on 2 s versus 3 s; the bounded retry loop
   absorbs CI jitter.
8. **Open naming and placement choices:** `is_settled`/`wait_until_settled`;
   `create_detached_script_run_ctx`; helpers in `starlette_app_utils.py` versus in place;
   whether the `handle_backmsg_exception` re-arm stays in commit 1 or is cut as too rare.
