# Cancellable cache waits implementation plan

## Scope and requirements

The authoritative design is `specs/2026-10-07-cancellable-cache-wait/tech-spec.md`.
This change is internal and has no public API, protobuf, frontend, or dependency
changes.

Required behavior:

- Keep cache hits and uncontended synchronous misses on their current fast paths.
- Keep the first caller for a key (the compute owner) running to completion and
  storing its result.
- Keep waiters belonging to live runs blocked until the owner stores the result.
- Make a synchronous cache waiter belonging to an abandoned run call that run's
  existing execution-control yield check at most every 100 ms, allowing the
  check to raise the appropriate `StopException` or `RerunException`.
- Resolve the yield check from the waiting thread's `ScriptRunContext`, not from
  the lock owner.
- Do not interrupt a wait reached from inside another cached function. Such a
  waiter owns an outer cache computation, so abandoning it would discard useful
  shared work.
- Preserve current behavior for threads without a `ScriptRunContext`, background
  refresh, and async cached functions.
- Preserve the existing `BaseException` behavior of script-control exceptions:
  `except Exception` remains unaffected, while code explicitly catching
  `BaseException` can observe that a blocked cached call is now a yield point.

## Existing patterns and relevant architecture

### Run-scoped execution control

- `ScriptRunner._enqueue_forward_msg()` calls
  `_maybe_handle_execution_control_request()`, making most `st.*` calls yield
  points.
- On the script thread, `_maybe_handle_execution_control_request()` consumes the
  pending `ScriptRequests` entry and raises its `RerunException` or
  `StopException`.
- On a parallel-fragment worker, the same callback does not consume script-level
  requests. It checks `ctx.parallel_coordinator.should_stop()` and raises
  `StopException`, which is the correct worker cancellation behavior.
- `ScriptRunner._run_script()` already passes this bound callback to
  `ScriptRunContext.reset(yield_check=...)`.
- `ScriptRunContext.reset()` currently forwards the callback only to the new
  per-run `ParallelFragmentCoordinator`; it does not retain the callback on the
  context.
- `ParallelFragmentCoordinator.submit()` captures `ContextVar` state and uses
  `_scoped_ctx_attach()` to attach the submitting run's `ScriptRunContext` to the
  pool worker. Therefore, resolving the callback from the current thread gives a
  waiting fragment worker its own run's callback.
- `ParallelFragmentCoordinator.join()` already uses 100 ms polling as a bounded
  execution-control yield mechanism. `drain()` sets the run's stop event before
  synchronously shutting down the pool, so a cache waiter that invokes the same
  yield callback can let `drain()` finish promptly.
- `AppSession.request_rerun()` already distinguishes the two rerun modes:
  `runner.fastReruns=true` stops the old runner and starts a new one, while
  `runner.fastReruns=false` sends `request_rerun()` to the current runner. No
  `AppSession` change is needed.

### Cache locking

- `Cache.compute_value_lock(value_key)` returns a per-function, per-value-key
  `threading.Lock`.
- `CachedFunc._handle_cache_miss()` uses double-checked locking: it acquires the
  per-key lock, re-reads the cache, and computes only if the key is still absent.
- `CachedMessageReplayContext.calling_cached_function()` sets the
  `in_cached_function` `ContextVar` only while user cached-function code runs.
  This identifies both compute owners and outer cached functions entering nested
  cached calls.
- `_maybe_trigger_background_refresh()` intentionally performs a non-blocking
  acquire and transfers the acquired lock to a pool worker. It must continue to
  use the raw lock and must not use the new waiting context manager.
- Async cached functions use `Future` ownership and `asyncio.wrap_future()`
  rather than `compute_value_lock`; they are outside this change.

### Test and release-note conventions

- `common_cache_test.py` parameterizes shared behavior over `cache_data` and
  `cache_resource`, and its threading tests already use `threading.Event` and a
  shared in-memory cache manager.
- `script_runner_test.py` uses `TestScriptRunner`, real script threads, event
  recording, and small scripts under `scriptrunner/test_data/`.
- `parallel_fragment_coordinator_test.py` uses events and short poll intervals
  for deterministic worker shutdown tests.
- `st_fragment_parallel.py` selects isolated scenarios through the `test` query
  parameter; its E2E tests navigate directly to those modes.
- This repository does not keep per-PR changelog fragments or a main-package
  release-notes file. Release changelogs are generated from PR metadata and
  labels. The spec's release-note line should therefore be included in the PR
  description (and reflected in its user-impacting title/labels), not added as a
  repository file.

## Files to modify or create

### Production code

- Modify
  `lib/streamlit/runtime/scriptrunner_utils/script_run_context.py`
  - Retain the active run's yield callback on `ScriptRunContext`.
  - Add `get_run_yield_check()`.
- Modify `lib/streamlit/runtime/caching/cache_utils.py`
  - Add the 100 ms poll constant and `_hold_compute_lock()`.
  - Use the helper for synchronous cache misses only.

### Python tests

- Modify
  `lib/tests/streamlit/runtime/scriptrunner_utils/script_run_context_test.py`.
- Modify `lib/tests/streamlit/runtime/caching/common_cache_test.py`.
- Modify
  `lib/tests/streamlit/runtime/scriptrunner/script_runner_test.py`.
- Create
  `lib/tests/streamlit/runtime/scriptrunner/test_data/cancellable_cache_wait.py`.
- Modify
  `lib/tests/streamlit/runtime/parallel_fragment_coordinator_test.py`.

### E2E tests

- Modify `e2e_playwright/st_fragment_parallel.py`.
- Modify `e2e_playwright/st_fragment_parallel_test.py`.

No frontend, protobuf, dependency, configuration, public documentation, or
checked-in release-note file is required.

## Ordered implementation steps

### 1. Expose the yield check on the run context

In `script_run_context.py`:

1. Add a `yield_check: Callable[[], None]` field to `ScriptRunContext` with a
   no-op default, preserving direct construction in existing tests and helpers.
2. In `reset()`, assign the supplied callback to `self.yield_check` before
   constructing `ParallelFragmentCoordinator`, and continue passing the same
   callback to the coordinator.
3. Add `get_run_yield_check() -> Callable[[], None] | None` next to
   `get_script_run_ctx()`. It should call
   `get_script_run_ctx(suppress_warning=True)` and return the current thread's
   `ctx.yield_check`, or `None` when no context is attached.
4. In `script_run_context_test.py`, add coverage that:
   - attaching a context and resetting it twice makes the helper return the
     callback from the most recent reset; and
   - a fresh unattached thread receives `None` without logging a missing-context
     warning.

Do not move cache-specific state into `ScriptRunContext`; the context only owns
the generic run callback.

### 2. Make the synchronous compute-lock wait cancellable

In `cache_utils.py`:

1. Add `_COMPUTE_LOCK_POLL_SECONDS: Final = 0.1`.
2. Add a typed `_hold_compute_lock(lock)` context manager:
   - attempt `lock.acquire(blocking=False)` first;
   - only after that attempt fails, resolve the callback once;
   - use `None` when `in_cached_function.get()` is true, otherwise call
     `get_run_yield_check()`;
   - repeatedly call `lock.acquire(timeout=_COMPUTE_LOCK_POLL_SECONDS)`;
   - after each timed-out acquire, invoke the callback when one exists;
   - yield only after the lock is owned and release it in `finally`.
3. Replace the bare `with cache.compute_value_lock(value_key):` in
   `_handle_cache_miss()` with `_hold_compute_lock(...)`.
4. Leave the double-check, computation, result storage, async miss path, and
   `_maybe_trigger_background_refresh()` unchanged.

This ordering is important: a hit never enters `_handle_cache_miss`; an
uncontended miss does one non-blocking acquire and does not look up context; and
an exception raised while polling occurs before ownership, so the waiter must
not release the owner's lock.

### 3. Add synchronous cache-wait unit tests

Add event-driven tests to `CommonCacheThreadingTest` in
`common_cache_test.py`, parameterized over `cache_data` and `cache_resource`.
Use a compute-owner thread blocked on a `threading.Event`, a second caller for
the same key, explicit context attachment for tests that need a yield callback,
and `try/finally` cleanup so a failed assertion cannot strand the owner.
Worker targets that expect script-control exceptions must catch
`BaseException`, because those exceptions intentionally do not inherit from
`Exception`.

Cover:

1. A waiting caller whose callback raises exits before the owner is released.
   Use a short patched poll interval and scheduling tolerance rather than a
   brittle exact wall-clock assertion. Then release the owner, verify it stores
   the value, and verify a later call is a hit without recomputation.
2. A no-op callback is observed while contended, and the waiter returns the
   owner's value after release.
3. A cached outer function waiting on an already-owned inner cached key does not
   invoke a raising callback; it stays blocked until the inner owner is
   released, then completes normally.
4. An uncontended cold miss never calls or resolves the yield callback.
5. A waiter on a thread without `ScriptRunContext` remains blocked across
   multiple poll intervals and returns normally after the owner releases.

These tests jointly pin owner survival, live-waiter behavior, the nested-cache
guard, the uncontended fast path, and bare/background-thread compatibility.

### 4. Add ScriptRunner integration tests

Create `test_data/cancellable_cache_wait.py` with one `@st.cache_data`
function. The function should signal a `compute_started` event stored in
`st.session_state`, wait on a test-owned `release_compute` event, and return a
stable value that the script writes.

In `script_runner_test.py`, use two `TestScriptRunner` instances executing this
same script against the shared test cache:

1. Start an owner runner and wait for `compute_started`, so it holds the key's
   lock inside the cached function.
2. Start a second runner, which becomes the cache waiter.
3. Stop case: call `request_stop()` on the waiter and join its underlying script
   thread with a bounded timeout. Assert it exits before `release_compute` is
   set. Then release and join the owner, and verify no unexpected script-thread
   exceptions.
4. Slow-rerun case: model the `runner.fastReruns=false` path by calling
   `request_rerun()` on the waiting runner. Poll recorded events until a second
   `SCRIPT_STARTED` proves the rerun was serviced before releasing the owner.
   Release the owner, join both runners, and assert the restarted run renders
   the cached value.

The existing `app_session_test.py` coverage already proves that
`runner.fastReruns=false` routes a rerun to the active `ScriptRunner`; the new
test should focus on the downstream blocked-cache behavior rather than duplicate
that routing test.

### 5. Add coordinator/drain integration coverage

In `parallel_fragment_coordinator_test.py`, add a deterministic test with:

- a lock held by the test thread;
- a submitted worker whose attached mock context exposes a yield callback that
  raises `StopException` once that coordinator's `should_stop()` is true; and
- the worker entering `_hold_compute_lock()` on the held lock.

After confirming the worker is waiting, call `drain()` without releasing the
lock. Assert `drain()` returns within a bounded timeout, the worker never
acquires/releases the owner's lock, and cleanup can then release the test
thread's lock. This directly verifies the production interaction between
`drain()`'s stop flag, worker context propagation, and the cancellable compute
lock, without relying on long sleeps.

### 6. Extend the parallel-fragment E2E scenario

In `st_fragment_parallel.py`, add a `test=cache_wait_rerun` mode:

1. Render a full-app rerun button before dispatching fragments.
2. Define a shared cold `@st.cache_data` function that takes a few seconds and
   returns a stable value.
3. Dispatch multiple `@st.fragment(parallel=True)` fragments that each announce
   they have started, call the same cached function/key, and render an
   individually identifiable final value.

In `st_fragment_parallel_test.py`:

1. Navigate directly to the new mode without first waiting for the initial run
   to finish.
2. Wait for a marker proving the cold computation is in flight.
3. Click the full-app rerun button while the key is still computing.
4. Wait for the rerun to complete and assert every fragment renders the shared
   value, with no second click or other interaction.

This exercises the default fast-rerun shape: the abandoned run's waiting
workers exit, its owner continues computing, and all waiters in the new live run
receive the stored value.

### 8. Add the release note

There is no checked-in release-note target in this repository. When creating
the PR, include this exact user-facing line in its description:

> Abandoned runs no longer hold threads while waiting for a cached value that
> another run is computing.

Use user-impacting bug-fix metadata so the generated changelog includes the PR.

## Key decisions and trade-offs

- **Polling rather than notification registration:** A 100 ms timed acquire is
  small, local, and follows the coordinator's existing polling precedent.
  Replacing locks with conditions and run-stop registrations would add
  lifecycle complexity for negligible user-visible benefit.
- **Delegate rather than synthesize exceptions:** Cache code invokes the
  run-owned callback. This preserves `RerunException` and its `RerunData` on the
  script thread while ensuring workers only raise `StopException`.
- **Resolve once per contested wait:** The waiting thread's context is stable
  for that call. Re-fetching every poll adds work and could accidentally couple
  one wait to later context mutation.
- **Guard all nested cache waits:** `in_cached_function` prevents abandoning an
  outer cache owner. This deliberately means an abandoned nested owner can
  remain until the inner owner finishes, matching the spec's useful-work
  preservation rule.
- **Do not wake or cancel owners:** The new helper changes only lock acquisition.
  Once the lock is acquired, existing computation and storage semantics remain
  intact.
- **Do not reuse the helper for background refresh:** Refresh uses ownership
  transfer after a non-blocking acquire; wrapping that path would change who
  releases the lock.
- **No async change:** Async functions already deduplicate through a shared
  future and do not sleep in the synchronous compute lock.
- **Event-driven tests over sleeps:** Events establish owner/waiter ordering;
  short sleeps or monotonic deadlines are used only where the behavior under
  test is the poll interval itself.

## Test strategy

Run focused Python tests:

```bash
uv run pytest \
  lib/tests/streamlit/runtime/scriptrunner_utils/script_run_context_test.py \
  lib/tests/streamlit/runtime/caching/common_cache_test.py \
  lib/tests/streamlit/runtime/scriptrunner/script_runner_test.py \
  lib/tests/streamlit/runtime/parallel_fragment_coordinator_test.py
```

Run the changed E2E suite through the repository target:

```bash
make run-e2e-test st_fragment_parallel_test.py
```

Run changed-file formatting, linting, types, and tests:

```bash
make check E2E_CHECK=true
```

For spec step 7, manually run the uncommitted 4-session × 5-click measurement
for both the main-script and parallel-fragment apps before and after the change.
Record peak thread counts in the PR description. The expected result is that
abandoned waiters disappear within the 100 ms polling window, so the peak scales
with concurrent sessions and in-flight owners rather than accumulated clicks.

## Spec gaps or contradictions

No contradiction blocks implementation.

The only repository-convention gap is step 8's phrase “release note”: this repo
has no package changelog fragment location and generates release notes from PR
metadata. Treating the specified sentence as PR release-note text is consistent
with the existing release process and requires no source file.
