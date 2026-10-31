# Agent API usage metrics: implementation plan

Spec: `work-tmp/agent-api-usage-metrics-tech-spec.md`, a copy of
`specs/2026-10-28-agent-api-usage-metrics/tech-spec.md` from the open spec PR #17743.
Branch: `feature/agent-api-usage-metrics`, branched from `origin/develop` at `6992808841`.

## 1. Requirements (from the spec)

- New module `lib/streamlit/runtime/agent/usage.py` holds three counters for each process:
  `http_interactions`, `mcp_interactions` and `sessions`. It also holds an `instance_id`,
  a random `uuid4().hex` created on the **first count**, not at import, so each
  worker of `gunicorn --preload` gets its own. Counts are cumulative and never reset.
- One `threading.Lock` guards the increments, which run on the event loop, and the copy,
  which runs on a script thread.
- `record()` does nothing while `browser.gatherUsageStats` is off. It reads the option on
  every call, so counts from an opt-out period are never reported later.
- Proto: `PageProfile.agent_api_usage = 15` holds a new top-level message `AgentApiUsage`
  (`instance_id = 1`, `http_interactions = 2`, `mcp_interactions = 3`,
  `sessions = 4`, all counts `int64`). The field stays **unset while every count is zero**.
  `MetricsEvent.agent_api_usage = 49` mirrors it, and the "Next ID" comment becomes 50.
- `create_page_profile_message` calls `agent_usage.fill_page_profile(page_profile)`.
  Reporting keeps the existing gate: `ScriptRunContext.gather_usage_stats` is read when
  the script thread starts.
- Frontend: no code change. `App.handlePageProfileMsg` already spreads
  `PageProfile.toObject(...)` into the event.

**Counting rules (exact):**

| Counter | +1 when |
| --- | --- |
| `<transport>_interactions` | Each call of `interaction.interact(..., transport=...)`, **whatever its outcome**: success, any `AgentRequestError` (`invalid_request`, `unknown_session`, `too_many_sessions`, `session_busy`, `wait_timed_out`), an unexpected error, or a retry that collects a run. |
| `http_interactions` (API off) | A `POST` to the interact route while `server.enableAgentApi` is off, **only if** the Host, Origin and page content-type checks pass. The body is not read, so the body does not matter. The response is `not_available` whether or not the request was counted. |
| `sessions` | `AgentSessionRegistry.create()` returns a session. Not counted when it raises `too_many_sessions` or fails during setup. |

**Not counted:**
- Any method other than POST (405).
- With the API on, anything the route refuses before `interact()`: a refused Host or
  Origin, a page request without JSON, an oversized body, a client that disconnects
  while sending the body, invalid JSON, or a body that is not an object.
- `GET openapi.json`.
- Anything while `browser.gatherUsageStats` is off.

## 2. Findings in the existing code

### Backend

- `lib/streamlit/runtime/metrics_util.py:758-821` `create_page_profile_message`: fills
  commands, times, `headless`, `server_mode` (772-776), manually set `config` (778-791),
  attributions, `uncaught_exception`, `is_fragment_run`, then lazily imports
  `streamlit.web.skills` for `installed_skills`/`installed_agents` (813-819). The module
  already imports `threading`, `uuid` and `config`.
- `lib/streamlit/runtime/scriptrunner/script_runner.py:420` reads
  `gather_usage_stats` once per script thread. Lines 961-980 build the page profile only
  `if ctx.gather_usage_stats`, inside a `try/except` that logs at debug, so a bug in
  `fill_page_profile` can never break a run.
- `lib/streamlit/runtime/agent/interaction.py`
  - Imports at 42-50 (`from streamlit.runtime.agent import snapshot, widget_writes`).
  - `AgentSessionRegistry.create()` at 415-468: `_reclaim_idle`, then the
    `too_many_sessions` raise (424-432), connect, then a `try/except` that closes the
    session and re-raises on a setup failure (448-464), then the sweeper start and
    `return session` (466-468).
  - `interact()` at 570-686: the first statement is
    `await asyncio.to_thread(_validate_request_shape, request)` (614), which raises
    `invalid_request`. Then come `create()`/`get()` (617-622), the busy checks, and
    `_run_interaction`.
- `lib/streamlit/web/server/starlette/starlette_agent_routes.py`
  - Imports at 41: `errors, interaction, protocol, snapshot`.
  - Checks: `_refused_host` (161-173), `_refused_origin` (176-195),
    `_page_request_without_json` (198-211). Each one only reads headers.
  - `run_interaction` (377-419) is the **only production caller** of
    `interaction.interact(` (391-397).
  - `answer_interact` (443-483) runs its checks in this order: method → **`registry is None` →
    `not_available` (450-451)** → Host (452) → Origin (454) → content-type (456) → body size
    (461-471) → JSON (472-479) → object (480-481) → `run_interaction`. So the spec is right that
    the off branch returns before the three checks.
- **No MCP route exists on develop.** A grep for `mcp` in `lib/streamlit/`, `proto/` and the
  frontend sources finds nothing. #17510 is still an open *spec* PR. So only the `http`
  transport gets wired up now, and `"mcp"` is in the `Literal` for the MCP PR.
- `lib/streamlit/runtime/agent/__init__.py`: its docstring lists every module and needs
  a sentence about `usage`.

### Protos

- `proto/streamlit/proto/PageProfile.proto`: fields 1-3 and 5-14 are used, and 15 is free.
  The file has no "Next ID" comment.
- `proto/streamlit/proto/MetricsEvent.proto`: already
  `import "streamlit/proto/PageProfile.proto"` (line 19). The page profile fields are at
  59-82, with `BrowserInfo browser_info = 40` as the nested-message precedent, and
  `// Next ID: 49`.
- The generated `lib/streamlit/proto/*_pb2.py` and `frontend/protobuf/proto.js` are gitignored
  (`.gitignore:105,107`). This fresh worktree has neither, so they must be generated before
  any test runs. `make protobuf-lint` runs `buf format` and `buf lint` (STANDARD).

### Frontend

- `frontend/app/src/App.tsx:1347-1362` `handlePageProfileMsg`:
  `{...PageProfile.toObject(pageProfile), isFragmentRun, numPages, ..., browserInfo}`.
- `frontend/app/src/MetricsManager.ts`
  - 186-188: a schema change needs the data team's approval.
  - 213-224: `track` POSTs `JSON.stringify(data.toJSON())`.
  - 227-233: postMessage sends the instance.
  - 266-270: `buildEventProto` for `pageProfile` returns
    `new MetricsEvent({...eventProperties, ...data})`.
- To check protobufjs 8.8.1, I generated the static module into `/tmp` (since deleted):
  - The constructor copies each non-null key as is.
  - `MetricsEvent.toObject` (which `toJSON()` calls with `toJSONOptions`, where
    `longs: String`) calls `$root.BrowserInfo.toObject(message.browserInfo, options)`
    when `message.browserInfo != null && hasOwnProperty`.
  - Nested `toObject` reads own properties, so a **plain object from
    `PageProfile.toObject` works**. `commands` (a repeated `Command` with nested
    `Argument`) already takes exactly this path today.
  - `int64` comes out as a string (`String(n)` or `Long#toString`).
  - Fields absent on the wire are omitted, because `toJSONOptions` has no `defaults`.
  - So `agentApiUsage` will appear as `{instanceId, httpInteractions: "3", ...}`, with
    zero counts left out, and will be missing entirely when unset.
- No frontend test calls `toJSON()` on a metrics event today. `MetricsManager.test.ts:240-293`
  checks the fields of the `buildEventProto("pageProfile", PAGE_PROFILE_DATA)` instance.
  `App.test.tsx` has no pageProfile test. Its `sendForwardMessage` (454-469) and the
  `ForwardMsgType` union (437-452) do not include `PageProfile`.

### Test patterns

- **Unit tests run with `browser.gatherUsageStats = false`** (`lib/tests/conftest.py:50-57`).
  Existing tests therefore never count, and every new counting test must turn the option
  on with `patch_config_options` (`lib/streamlit/testing/v1/util.py:27-48`, re-exported as
  `tests.testutil.patch_config_options`). It patches `config.get_option`, so
  `usage.record` must read the option through `config.get_option`.
- Module-level state is reset by saving and restoring the private attribute directly:
  - `starlette_agent_routes_test.py:563,600` saves `agent_spec._agent_session_ids` and
    restores it in `finally`.
  - `interaction_test.py:859-878` calls `register_agent_session` / `forget_agent_session`
    and inspects `agent_spec._agent_session_ids`.
- Shared helper modules for agent tests live next to the tests:
  `lib/tests/streamlit/runtime/agent/run_gate.py` (a lock-guarded `Counter`) and
  `openapi_validation.py`. The routes test imports both.
- Route tests:
  - `starlette_agent_routes_test.py:74-82`: the `interact` AsyncMock fixture patches
    `starlette_agent_routes.interaction.interact`.
  - `_client(runtime, enabled=..., **overrides)` at 85-94.
  - `test_off_answers_not_available` at 111-119.
  - The kwargs check `test_interact_gets_the_request_headers_and_trusted_identity` at 320-330.
- Integration tests:
  - `interaction_integration_test.py:201-211`: the `options` fixture is read at every
    lookup, so a test can set `options["browser.gatherUsageStats"] = True`.
  - `_App.call` (237-256) is the **only test caller** of `interaction.interact(`.
  - The cap test is at 974-1019.
- Page profile tests in `metrics_util_test.py:1353-1367` and 1677-1690 are module-level
  pytest functions.
- Async tests use `@pytest.mark.anyio` (backend pinned in `lib/tests/conftest.py:151-157`).

### Lock precedents

- `lib/streamlit/runtime/websocket_session_manager.py:110-114,228-229` has "Session event
  counters for metrics": `_stats_lock` plus `+= 1` under the lock. This is the closest
  precedent.
- `lib/streamlit/runtime/pages_manager.py:44,115-136` (the precedent the spec cites): a lock
  "for free-threaded Python (PEP 703)", and a copy taken under the lock.
- `lib/streamlit/elements/lib/agent_spec.py:153-170`: module-level agent state with
  `global ... # noqa: PLW0603`. `usage.record` needs the same `noqa`.
- `lib/streamlit/runtime/agent/errors.py:21,51`: `AgentErrorCode: TypeAlias = Literal[...]`
  and `ERROR_CATALOG: Final[dict[AgentErrorCode, ...]]`, the style to follow for the
  counter aliases.

### Field enumerations and docs

- No test, snapshot or e2e test lists the PageProfile or MetricsEvent fields.
  `script_runner_test.py:1278` patches `create_page_profile_message`. The e2e tests check only
  `not_available` with defaults (`starlette_app_test.py:1382`), and that response does not
  change.
- No doc or skill describes page profile telemetry. `lib/streamlit/AGENTS.md`'s "Agent API
  element descriptions" section is about element descriptions, so it needs no change.
  `.claude/skills/understanding-streamlit-architecture/references/backend.md:205`
  describes the agent routes and can take one sentence about the counts (optional).

## 3. Files

| File | Change |
| --- | --- |
| `lib/streamlit/runtime/agent/usage.py` | **New**: the counters, `record`, `record_interaction`, `fill_page_profile`. |
| `lib/streamlit/runtime/agent/__init__.py` | Docstring: one sentence for `usage`. |
| `lib/streamlit/runtime/agent/interaction.py` | `interact(..., transport)` counts first; `create()` counts `sessions` on success. |
| `lib/streamlit/web/server/starlette/starlette_agent_routes.py` | Pass `transport="http"`; move the three header checks ahead of the off branch and count there. |
| `lib/streamlit/runtime/metrics_util.py` | Call `agent_usage.fill_page_profile(page_profile)`. |
| `proto/streamlit/proto/PageProfile.proto` | `AgentApiUsage` message and `agent_api_usage = 15`. |
| `proto/streamlit/proto/MetricsEvent.proto` | `AgentApiUsage agent_api_usage = 49;` and `// Next ID: 50`. |
| `lib/tests/streamlit/runtime/agent/usage_counts.py` | **New** test helper: zeroed counters and what they would report. |
| `lib/tests/streamlit/runtime/agent/usage_test.py` | **New**. |
| `lib/tests/streamlit/runtime/agent/interaction_test.py` | Refused call counts on its transport; refused `create()` counts no session. |
| `lib/tests/streamlit/runtime/agent/interaction_integration_test.py` | `_App.call` passes `transport="http"`; one end-to-end counting test. |
| `lib/tests/streamlit/web/server/starlette/starlette_agent_routes_test.py` | Off-route counting tests; `transport="http"` check. |
| `lib/tests/streamlit/runtime/metrics_util_test.py` | Page profile carries or omits the field. |
| `frontend/app/src/MetricsManager.test.ts` | `toJSON()` forwards or omits `agentApiUsage`. |
| `.claude/skills/understanding-streamlit-architecture/references/backend.md` | Optional: one sentence at line 205. |

No production frontend change.

## 4. Implementation steps

### Step 0: environment (fresh worktree)

```bash
WT=<worktree>
export PATH=<node-24-bin>:<uv-bin>:$WT/.venv/bin:$PATH
```

`frontend/node_modules` exists. Before running `make frontend-types` or `make frontend-lint`,
run `yarn build` in `frontend/utils` and `frontend/component-v2-lib`. If a failed lint left
`frontend/*/.eslintcache` files behind, delete them.

### Step 1: protos

`PageProfile.proto`: append the field after `installed_agents = 14`, and add the message after
`PageProfile`, using the spec's wording:

```proto
  // Agent API activity in this server process. Unset while every count is zero.
  AgentApiUsage agent_api_usage = 15;
}

// Agent API activity in one server process. Cumulative since this process
// started, so a later page profile still includes activity from when no
// browser was connected.
message AgentApiUsage {
  // Random id of the server process, so that counts from different processes
  // (restarts, replicas) are never mixed.
  string instance_id = 1;
  int64 http_interactions = 2;
  int64 mcp_interactions = 3;
  int64 sessions = 4;
}
```

`MetricsEvent.proto`: in the "Addtl for page profile metrics" block, after
`installed_agents = 47`:

```proto
  // Same as PageProfile.agent_api_usage.
  AgentApiUsage agent_api_usage = 49;

  // Next ID: 50
```

Regenerate the protos:

```bash
make protobuf
# Homebrew protoc 35.1 writes gencode that the locked protobuf runtime rejects
# (VersionError on `import streamlit`). If so, regenerate the Python side with:
uv run --no-project --with grpcio-tools==1.78.0 python -m grpc_tools.protoc \
  --proto_path=proto --python_out=lib \
  --plugin=protoc-gen-mypy=$WT/.venv/bin/protoc-gen-mypy --mypy_out=lib \
  proto/streamlit/proto/*.proto
# Frontend (needs node 24 on PATH):
cd frontend && yarn workspace @streamlit/protobuf run generate-protobuf
```

Then run `uv run python -c "import streamlit"` and `make protobuf-lint`.

### Step 2: `lib/streamlit/runtime/agent/usage.py` (new)

```python
"""Count agent API activity in this server process for the page profile.

Browsers are the only telemetry sender, so the counts ride on the page profile
each browser session reports after a run. They are cumulative and carry a
random id of the process, so reports from restarts and replicas add up.
"""

from __future__ import annotations

import threading
import uuid
from typing import TYPE_CHECKING, Final, Literal, TypeAlias, get_args

from streamlit import config

if TYPE_CHECKING:
    from streamlit.proto.PageProfile_pb2 import PageProfile

Transport: TypeAlias = Literal["http", "mcp"]
UsageCounter: TypeAlias = Literal["http_interactions", "mcp_interactions", "sessions"]

_INTERACTION_COUNTERS: Final[dict[Transport, UsageCounter]] = {
    "http": "http_interactions",
    "mcp": "mcp_interactions",
}

# Incremented on the event loop and copied on script threads.
_lock: Final = threading.Lock()
_counts: Final[dict[UsageCounter, int]] = dict.fromkeys(get_args(UsageCounter), 0)
# Created on the first count rather than at import, so a server that forks its
# workers after importing Streamlit gives each worker its own.
_instance_id: str | None = None


def record(counter: UsageCounter) -> None:
    """Count one event, unless usage stats are off."""
    global _instance_id  # noqa: PLW0603
    # Read on every call: `config.toml` is reloaded while the server runs, and
    # counts kept during an opt-out would be reported once it is turned on.
    if not config.get_option("browser.gatherUsageStats"):
        return
    with _lock:
        if _instance_id is None:
            _instance_id = uuid.uuid4().hex
        _counts[counter] += 1


def record_interaction(transport: Transport) -> None:
    """Count one agent request that arrived over ``transport``."""
    record(_INTERACTION_COUNTERS[transport])


def fill_page_profile(page_profile: PageProfile) -> None:
    """Copy the counts onto ``page_profile``, unless every count is zero."""
    with _lock:
        counts = dict(_counts)
        instance_id = _instance_id
    if instance_id is None or not any(counts.values()):
        return
    page_profile.agent_api_usage.instance_id = instance_id
    for name, value in counts.items():
        setattr(page_profile.agent_api_usage, name, value)
```

The ruff hook strips imports that aren't used yet, so write the code that uses an import
before adding the import.

### Step 3: `interaction.py`

- Import: `from streamlit.runtime.agent import snapshot, usage, widget_writes`.
- `interact(registry, request, *, transport: usage.Transport, user_info, headers, encode)`.
  Add `transport : "http" or "mcp"` to the docstring: "The route the request arrived on,
  whose counter this call increments once, whatever its outcome."
- Make it the first statement, before the `asyncio.to_thread(_validate_request_shape, ...)`
  at 614:

  ```python
  # Before anything that can refuse the request: a refused request is still
  # an agent using the API.
  usage.record_interaction(transport)
  ```

- `create()`: just before `return session` at 468, after the setup `try/except`, so a
  refusal or a failed setup counts nothing:

  ```python
  usage.record("sessions")
  ```

### Step 4: `starlette_agent_routes.py`

- Import `usage` alongside the other agent modules (line 41).
- Add `transport="http"` to the `interaction.interact(...)` call (391-397).
- Add a module-level helper next to the check functions, and reorder `answer_interact`:

  ```python
  def _refusal_before_body(request: Request) -> tuple[errors.AgentErrorCode, str] | None:
      """The code and message the route refuses ``request`` with before reading it.

      Checked with the API off too, so only a request the route would serve
      counts as an attempt: a web page or a refused Host is not an agent.
      """
      if _refused_host(request):
          return "host_not_allowed", _HOST_MESSAGE
      if _refused_origin(request):
          return "origin_not_allowed", _ORIGIN_MESSAGE
      if _page_request_without_json(request):
          return "invalid_request", _PAGE_CONTENT_TYPE_MESSAGE
      return None

  # in answer_interact, after the 405 branch:
      refusal = _refusal_before_body(request)
      if registry is None:
          # Answered the same either way; only a caller that passed the checks
          # is counted as an attempt.
          if refusal is None:
              usage.record_interaction("http")
          return error_response("not_available", _DISABLED_MESSAGE)
      if refusal is not None:
          return error_response(*refusal)
  ```
- The response order with the API on is unchanged. With the API off, the response is
  unchanged. The only new behavior is the debug log lines from `_refused_host` and
  `_refused_origin`.

### Step 5: `metrics_util.py`

- Top-level import: `from streamlit.runtime.agent import usage as agent_usage`. This is
  cheap, because the `agent` package `__init__` holds only a docstring, and `usage` imports
  only stdlib and `config`, which are already loaded.
- In `create_page_profile_message`, after the `server_mode` block (776), add
  `agent_usage.fill_page_profile(page_profile)`. Placement does not matter. Keep it out of
  the lazy-import block.

### Step 6: docs

- `runtime/agent/__init__.py` docstring: add a sentence like "``usage`` counts agent
  requests and sessions in this process for the page profile that browser sessions report."
- Optional, `backend.md:205`: "Each request that reaches `interact()`, and each POST
  refused because the API is off, is counted in `runtime/agent/usage.py` and reported on
  the next browser page profile while `browser.gatherUsageStats` is on."

### Step 7: tests (section 6), then checks

Run `make check`, `make protobuf-lint`, `make python-types` and `make frontend-types`, plus the
targeted pytest and vitest files.

## 5. Decisions, trade-offs, and spec/code mismatches

1. **Make `transport` required, with no default.** There is one production caller
   (`starlette_agent_routes.py:391`) and one test caller (`interaction_integration_test.py:248`,
   the `_App.call` helper that every integration test goes through). Making it required
   costs two edits. A default of `"http"` would let a future MCP route that forgets the
   argument count as HTTP without anyone noticing. The spec says "each route passes its own
   value, so no route can skip the count", and with a required argument mypy, ty, and a
   runtime `TypeError` all enforce that.
2. **Add `record_interaction(transport)` next to the spec's `record(counter)`.**
   `record(f"{transport}_interactions")` doesn't type-check against the `Literal`, so the
   transport has to be mapped to its counter in one place. `interact()` and the off
   branches (HTTP now, MCP in the next PR) use the same word, `transport`. Alternative: keep
   only `record()` and put the mapping in `interaction.py`. Then the off branch calls
   `record("http_interactions")` directly. That is equally valid, just more verbose at the
   call sites.
3. **Count first in `interact()`, before the first `await`.** This satisfies "whatever its
   outcome", including `invalid_request` from `_validate_request_shape`. One edge case:
   `_unless_disconnected` wraps the coroutine in a task. If the client disconnects before
   that task's first step, the task is cancelled before its body runs, so that request is
   not counted. That is negligible for telemetry.
4. **Count `sessions` after the setup `try/except`.** A creating call whose run fails
   later (`wait_timed_out`, or an unexpected error that closes the session) still counted
   its session, because `create()` returned one. That matches the spec's "returns a
   session".
5. **Off branch.** The spec is right about the code: today `not_available` is answered
   before the Host, Origin and content-type checks (lines 450-457). Factoring the three
   checks into one helper keeps their order identical for both states. Things to know:
   - With the API off, a page on a listed origin that POSTs `text/plain` is not counted.
   - With the API off, a bad or oversized body *is* counted, because the body is never
     read. With the API on, the same body is not counted. The spec accepts this asymmetry.
6. **The spec's "not counted" list is incomplete, though consistent with its own rule.** A
   non-object JSON body, a listed page's request without JSON, and a client that
   disconnects mid-upload are also refused before `interact()`, so none of them count.
   Tell the data team that `invalid_request` from the route is not counted, while
   `invalid_request` from `interact()` is.
7. **MCP: there is nothing to wire up.** No MCP endpoint exists on develop (#17510 is
   still an open spec PR). `Transport` includes `"mcp"`, so the MCP PR only needs to pass
   `transport="mcp"` and call `usage.record_interaction("mcp")` in its off branch, behind
   the same header checks.
8. **Precedent: `commands` fits better than `browser_info`.** The spec cites `browser_info`
   as the precedent for a nested MetricsEvent message. But `browserInfo` is built in
   `App.tsx`, not copied from `PageProfile.toObject`. `commands` is the existing field that
   travels the same way `agentApiUsage` will: a nested message from `PageProfile.toObject`,
   through the constructor, to `toJSON`. The generated code confirms that path works. No
   frontend change is needed.
9. **`fill_page_profile` checks both `instance_id is None` and `any(counts)`.** Since the
   id is set on the first count and counts never go down, `instance_id is None` alone
   would do. I keep both, as the spec does, because the check then states the "unset at
   zero" rule directly, and a test that zeroes only `_counts` can't produce an empty
   message.
10. **Agent sessions' own page profiles now carry the counts too.** With usage stats on, an
    agent session's run also builds a page profile, which `AgentSessionClient` keeps in
    `_lifecycle` and never sends. The counts add a few bytes to it and change nothing
    else. That is out of scope per the spec.
11. **The tests' global opt-out.** `gatherUsageStats = false` in the test config means no
    existing test can pollute the counters. Every counting test must turn the option on
    *and* zero the counters (see `usage_counts.fresh()`), so counts can't leak between
    tests.
12. **Rollout.** A MetricsEvent schema change needs data-team sign-off before merge
    (`MetricsManager.ts:186-188`). Link spec PR #17743 in the PR description. This is not
    a public `st.*` API, so it needs no typing tests or AppTest changes.

## 6. Test strategy

### Shared helper `lib/tests/streamlit/runtime/agent/usage_counts.py` (follows `run_gate.py`)

```python
@contextmanager
def fresh() -> Iterator[None]:
    """Zero the process's agent API counters, and forget its instance id."""
    with (
        patch.object(usage, "_counts", dict.fromkeys(usage._counts, 0)),
        patch.object(usage, "_instance_id", None),
    ):
        yield


def reported() -> dict[str, int]:
    """The counts a page profile would carry now, or {} when it would carry none."""
    profile = PageProfile()
    usage.fill_page_profile(profile)
    if not profile.HasField("agent_api_usage"):
        return {}
    return {name: getattr(profile.agent_api_usage, name) for name in get_args(usage.UsageCounter)}
```

`patch.object` restores `_instance_id` even though `record` rebinds it through `global`.
Wrap each counting test in
`fresh()` + `patch_config_options({"browser.gatherUsageStats": True})`.

### Python

`usage_test.py` (new):
1. `test_record_counts_each_counter_under_one_instance_id`: record HTTP twice, MCP once,
   and sessions once. `reported()` gives `{2, 1, 1}`. The `instance_id` matches
   `[0-9a-f]{32}` and is the same in a second fill.
2. `test_instance_id_is_created_on_the_first_count`: before any record, `_instance_id is None`
   and the field is unset (`HasField` is false). After one record, both are set.
3. `test_nothing_is_counted_while_usage_stats_are_off`: with the option off, record →
   `reported() == {}` and `_instance_id is None`. Then turn it on and record once →
   exactly 1. This checks that nothing from the opt-out period is reported.
4. `test_record_interaction_counts_its_transport` (parametrize `http`/`mcp`): only that
   transport's counter is 1.

`metrics_util_test.py`:
5. `test_create_page_profile_message_reports_agent_api_usage`: with no counts,
   `not msg.page_profile.HasField("agent_api_usage")`. After `record_interaction("http")`
   and `record("sessions")`, a new message has `http_interactions == 1`, `sessions == 1`,
   `mcp_interactions == 0`, and a non-empty `instance_id`.

`interaction_test.py`:
6. `test_interact_counts_a_refused_call_on_its_own_transport` (`@pytest.mark.anyio`,
   parametrize `http`/`mcp`): `interact(MagicMock(), {"bogus": 1}, transport=t, ...)` raises
   `invalid_request`, the `registry.create` mock is not called, and `reported()` has 1 for `t`
   and 0 for the others.
7. `test_a_refused_create_counts_no_session`: `AgentSessionRegistry(MagicMock())` with
   `server.agentMaxSessions = 0` raises `too_many_sessions`. `reported() == {}`.

`interaction_integration_test.py`:
- Update `_App.call` to pass `transport="http"`.
8. `test_usage_counts_every_interaction_and_each_session_created`: set
   `options["browser.gatherUsageStats"] = True` and `options["server.agentMaxSessions"] = 1`,
   inside `fresh()`, using `_COUNTER_SCRIPT`. Make four calls:
   - a creating call;
   - a rerun on that session;
   - a second creating call → `too_many_sessions`;
   - `{"session_id": "s_" + "0" * 32}` → `unknown_session`.

   Assert `reported() == {"http_interactions": 4, "mcp_interactions": 0, "sessions": 1}`.
   With the option on, agent runs also build page profiles, which is harmless because it is
   the production default.

`starlette_agent_routes_test.py`:
9. Extend `test_interact_gets_the_request_headers_and_trusted_identity` with
   `interact.await_args.kwargs["transport"] == "http"`.
10. `test_off_counts_a_post_whatever_its_body` (parametrize `b"{}"`, `b"{"`, `b"[]"`, `b""`):
    with `enabled=False` and the option on, every case gets 403 `not_available`,
    `reported() == {"http_interactions": 1, "mcp_interactions": 0, "sessions": 0}`, and
    `interact` is not awaited.
11. `test_off_counts_nothing_the_route_would_refuse`. Parametrize over:
    - Host `evil.example` with `allowedHosts=["app.example"]`;
    - Origin `https://evil.example`;
    - listed Origin with `text/plain`.

    Each gets 403 with code `not_available` (unchanged), and `reported() == {}`.
12. `test_on_the_route_leaves_counting_to_interact`: with the API on and the option on, a
    passing POST (mocked `interact`) plus a Host-refused POST give `reported() == {}`, which
    proves there is no double count. Fold this into 10 or 11 if it reads better.

Command:
`uv run pytest lib/tests/streamlit/runtime/agent/usage_test.py lib/tests/streamlit/runtime/agent/interaction_test.py lib/tests/streamlit/runtime/agent/interaction_integration_test.py lib/tests/streamlit/web/server/starlette/starlette_agent_routes_test.py lib/tests/streamlit/runtime/metrics_util_test.py lib/tests/streamlit/web/server/starlette/starlette_app_test.py`.

### Frontend, `frontend/app/src/MetricsManager.test.ts`

Use the same `toObject` call as `handlePageProfileMsg`, applied to a *decoded* message, so
that the wire presence and the int64 handling are both real:

```ts
import { PageProfile } from "@streamlit/protobuf"

const decodedPageProfile = (props: PageProfile.$Properties) =>
  PageProfile.toObject(
    PageProfile.decode(PageProfile.encode(PageProfile.create(props)).finish())
  )

it("buildEventProto forwards agentApiUsage through toJSON - pageProfile", async () => {
  const mm = getMetricsManager()
  await mm.initialize({ gatherUsageStats: true })

  const withUsage = mm.buildEventProto("pageProfile", decodedPageProfile({
    agentApiUsage: { instanceId: "0123abcd", httpInteractions: 3, sessions: 1 },
  })).toJSON()
  const withoutUsage = mm.buildEventProto("pageProfile", decodedPageProfile({ execTime: 5 })).toJSON()

  expect(withUsage.agentApiUsage).toStrictEqual({
    instanceId: "0123abcd", httpInteractions: "3", sessions: "1",
  })
  expect(withoutUsage).not.toHaveProperty("agentApiUsage")
})
```

The assertions:
- The nested message is kept.
- The `int64` counts serialize as decimal strings, as `execTime` does.
- A zero count (`mcpInteractions`) is omitted. `toStrictEqual` catches an extra key.
- The field is missing entirely when unset.

Run it with `cd frontend && yarn test app/src/MetricsManager.test.ts`.

Optional: an `App.test.tsx` test that sends `sendForwardMessage("pageProfile", { agentApiUsage: {...} })`
and expects `metricsManager.enqueue` to be called with
`("pageProfile", expect.objectContaining({ agentApiUsage: ... }))`. It guards the spread in
`handlePageProfileMsg` directly, but it needs `PageProfile.$Properties` added to the
`ForwardMsgType` union (437-452). The MetricsManager test already mirrors that call, so
this one is optional.

### No e2e test

As the spec says, the field adds no UI. The unit tests cover every link in the chain:

- counter → `fill_page_profile` → `create_page_profile_message` on the backend;
- `PageProfile.toObject` → `MetricsEvent` → `toJSON()` on the frontend.

An e2e test would have to intercept the metrics POST, which only happens outside dev mode
and with a metrics URL configured. It would add cost and flakiness without covering any
new path.
