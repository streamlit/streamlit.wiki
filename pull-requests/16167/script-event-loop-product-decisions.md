---
author: sfc-gh-lwilby-1
created: 2026-09-03
---

# Script-thread event-loop product decisions

## Summary

PR [#16167](https://github.com/streamlit/streamlit/pull/16167) fixes
[#744](https://github.com/streamlit/streamlit/issues/744) by giving each
Streamlit session a stable current asyncio event loop on its script thread.
This lets synchronous libraries call `asyncio.get_event_loop()` and explicitly
drive that loop with `run_until_complete()` instead of failing because
`ScriptRunner.scriptThread` has no current loop.

The feature is deliberately narrower than "native async Streamlit." Streamlit
installs a loop but does not run it continuously, does not add top-level
`await`, and does not take ownership of arbitrary async resources created by
application or library code.

This retrospective log records the product and behavioral decisions that
survived into the merged implementation. It draws from the original issue,
the prototype notes, the PR history, review discussions, the final code, and
the tests.

## Accepted decisions

### 1. Solve synchronous-library compatibility, not general async execution

The supported problem is code that expects a current loop on the script
thread, especially code shaped like:

```python
loop = asyncio.get_event_loop()
result = loop.run_until_complete(load_data())
```

Streamlit provides a current loop so that pattern can work. It does not keep
the loop running in the background, schedule application coroutines
automatically, or turn a Streamlit script into an async entry point.
Creating a task on this loop does not by itself make the task progress; the
loop must be driven explicitly. The fix ships as an internal compatibility
change with no new `st.*` command, protocol change, or config option.

User needs for background work that outlives a single script run are tracked
in [#6687](https://github.com/streamlit/streamlit/issues/6687). Work on that
capability is the appropriate place to define task lifetime, result delivery,
rerun integration, cancellation, and cleanup semantics.

Keeping the loop non-running avoids introducing a nested-running-loop conflict
and preserves existing `asyncio.run()` behavior. This was the smallest change
that addressed the failure reported in
[#744](https://github.com/streamlit/streamlit/issues/744).

Streamlit does plan to support long-running background work through the
background-task API tracked in
[#6687](https://github.com/streamlit/streamlit/issues/6687). That API will
define a Streamlit-owned task lifecycle rather than making this compatibility
loop run continuously.

### 2. There is one script loop per `AppSession`

Each `AppSession` creates one non-running script event loop. Different browser
sessions receive different loops.

The session, rather than an individual script run, is the relevant lifetime
because users can retain loop-bound clients in session state across reruns.
A process-global loop would create cross-session ownership and concurrency
problems, while one loop per run would immediately invalidate retained
resources.

### 3. The loop survives reruns, runner replacement, and transient reconnects

The same loop is passed to sequential `ScriptRunner` instances for the life of
the session. A routine script stop, fast-rerun runner churn, or transient
WebSocket reconnect does not close it.

This makes loop-bound resources viable when they are retained in:

- `st.session_state`;
- `@st.cache_resource(scope="session")`.

The loop is a session resource, not a `ScriptRunner` resource.

### 4. `AppSession` owns the production loop; `ScriptRunner` only borrows it

The initial implementation allowed `ScriptRunner` to create a fallback loop.
The final design rejected that mixed ownership model.

Production `ScriptRunner` now requires a caller-supplied loop. It may install,
reinstall, and detach that loop, but it never closes or silently replaces it.
`AppSession` decides when a production loop is created, replaced, and closed.

Making ownership explicit prevents unreachable fallback loops, double-close
risks, and callers silently diverging on lifecycle semantics. It also lets the
session reason about resources that outlive one runner.

### 5. Streamlit reinstalls the loop at every run boundary

`ScriptRunner` installs the session loop before script execution and
reinstalls it at the start of every subsequent run handled by that runner.

This is needed because `asyncio.run()` creates and closes its own temporary
loop, then clears the thread's current-loop reference. Reinstallation restores
the same session loop on the next run without changing how `asyncio.run()`
itself works.

### 6. `asyncio.run()` remains supported, with an accepted same-run gap

An app may continue to call `asyncio.run()`. It uses a temporary loop and does
not close the AppSession-owned loop.

However, after `asyncio.run()` returns, `asyncio.get_event_loop()` may fail for
the remainder of that same script run because Python has cleared the current
loop. Streamlit restores the session loop at the next run boundary, not
immediately after an arbitrary library call to `asyncio.run()`.

The team accepted this gap because Streamlit cannot intercept every operation
that changes thread-local asyncio state. The target failure occurs during
import or object construction before such a call in the common case.

### 7. `asyncio.get_running_loop()` remains unavailable unless user code drives the loop

Installing a current loop is not the same as running it. A bare
`asyncio.get_running_loop()` therefore continues to raise on the script
thread.

When app or library code explicitly drives the session loop with
`run_until_complete()`, code executing inside that coroutine can observe it as
the running loop for that period. Streamlit does not otherwise run it.

Supporting an always-running script loop would require a broader execution,
threading, cancellation, and rerun design and was not included in this fix.
Broader native-async script support is tracked in
[#8488](https://github.com/streamlit/streamlit/issues/8488).

### 8. Applications may drive the loop, but they own their tasks and resources

The session loop is intentionally usable by synchronous libraries through
`run_until_complete()`. That compatibility does not transfer ownership of
tasks, clients, async generators, executors, or cleanup callbacks to
Streamlit.

Applications and libraries must:

- finish or cancel work they create;
- release loop-bound resources before session teardown;
- configure their own timeout and cancellation behavior;
- never close the shared session loop themselves.

This boundary avoids promising generic asynchronous finalization that
Streamlit cannot safely provide for arbitrary third-party code.

### 9. Closing the shared loop is unsupported, but the next runner recovers visibly

If user or library code closes the session-owned loop, it violates the
ownership contract and may invalidate every object bound to that loop.

Rather than leaving the session permanently broken, `AppSession` detects the
closed loop before creating the next runner, logs a warning, and creates a
replacement. The warning explicitly states that objects bound to the previous
loop may no longer work and that application code must not close the
session-owned loop.

Recovery is best-effort. It does not make previously bound resources portable
to the replacement loop and does not guarantee that a concurrent rerun cannot
observe the closed loop.

### 10. The loop closes only on true session shutdown

`request_script_stop()` asks the current runner to stop but does not close the
session loop. This preserves the loop across ordinary rerun and reconnect
lifecycle events.

On full session shutdown:

- if no runner is active, `AppSession` closes the loop immediately;
- if a runner is active, closure waits for that runner's terminal `SHUTDOWN`
  event.

The deferred path avoids closing the loop while current user code is still
driving it.

### 11. Detach-before-notify is the shutdown ordering contract

Before emitting its terminal `SHUTDOWN` event, `ScriptRunner`:

1. lets script execution unwind, or records that setup failed;
2. removes the current-loop association from the script thread;
3. releases its reference to the borrowed loop;
4. emits exactly one terminal notification;
5. exits its script thread.

Only after that notification may `AppSession` close the session-owned loop.
This ordering is part of the lifecycle contract, not merely cleanup
implementation detail.

The terminal notification is attempted even when runner setup or processing
fails. In that case `client_state` may be `None`; lack of a final state
snapshot must not prevent session resource cleanup.

### 12. Session teardown is deliberately best-effort

Streamlit cancels known pending tasks and performs the fuller
`asyncio.run()`-style drain only when Python permits the script loop to be
driven safely on the current thread.

Normal session teardown runs on Streamlit's already-running runtime event-loop
thread. Python does not permit `run_until_complete()` on another loop from
that context, so Streamlit does not promise to await arbitrary task,
async-generator, or default-executor cleanup there.

If the script loop is running on another thread, or starts running during
closure, Streamlit logs a warning and leaves it open rather than inspecting,
cancelling, or closing it cross-thread. Session lifecycle bookkeeping still
completes.

This choice favors runtime safety and preservation of the primary application
failure over a stronger but unreliable cleanup promise.

### 13. Do not add a partial fix for the cross-thread teardown race

There is no atomic asyncio operation that verifies a loop is stopped and
claims exclusive ownership before another thread can start it. Review
identified a time-of-check/time-of-use race even in the fuller drain path.

The team rejected a narrow `RuntimeError` catch or a combined cleanup
coroutine as a complete fix. Either can leave newly created coroutine objects
unawaited or scheduled cleanup with ambiguous ownership if another thread
starts the loop at the wrong moment.

The accepted behavior is guarded, best-effort closure plus a warning. Correct
elimination of this race requires coordination with all loop holders, which
belongs to the broader runner/session coordination work.

### 14. Fast-rerun overlap is an accepted compatibility boundary

With `runner.fastReruns=true`, a replacement runner can start before a
superseded runner has completely exited. Both can temporarily hold the same
session loop, and application code can attempt to drive it concurrently.

The PR does not claim this is safe. Applications that explicitly drive the
current loop and encounter overlap should set:

```toml
[runner]
fastReruns = false
```

This mitigates ordinary fast-rerun overlap but is not a guarantee against
every replacement path.

The limitation belongs in the feature's compatibility notes, not in the
general `runner.fastReruns` configuration help. The team removed a detailed
asyncio-specific warning from that config description because the edge case is
too narrow to define the setting for all users.

The team considered tracking every live runner in `AppSession`, but rejected
an ad hoc strong-reference registry. Correct ownership crosses runner
generations, failed starts, reconnects, dropped terminal callbacks, hung
runners, and session retention. A generation-scoped lease/refcount or the
session-owned rerun coordinator is the more appropriate future design.

### 15. Loop-bound resources are session-scoped, not globally portable

Resources bound to the session loop can be retained in session state or a
session-scoped resource cache. A loop-bound resource in the default global
cache is not supported across sessions because another session has a
different loop.

This is the feature's central scope tradeoff: it supports caller-driven loop
execution and isolates sessions from one another, but does not make one
loop-bound resource portable across those isolated sessions.

The PR intentionally did not make global cache entries loop-aware, proxy work
onto an owning loop, or introduce a process-wide async-resource loop. Those
are separate cache and lifecycle problems.

### 16. AppTest favors deterministic cleanup over production-equivalent persistence

`LocalScriptRunner` creates and owns a fresh event loop for each explicit
`AppTest.run()`, then closes it after the script thread exits. Consecutive
AppTest runs therefore use different loops.

This intentionally differs from production, where one `AppSession` loop
survives reruns. The testing choice prevents leaked loops and gives each run a
deterministic cleanup point, but AppTest does not currently guarantee that
loop-bound objects retained in session state stay usable across separate
`run()` calls.

Moving AppTest to session-level ownership was deferred until there is a clear,
deterministic signal for the end of the simulated session.

### 17. Control-flow exceptions keep normal propagation semantics

Cleanup guards use `Exception` rather than broadly consuming
`BaseException`. `SystemExit`, `KeyboardInterrupt`, `GeneratorExit`, and other
control-flow exceptions are not converted into ordinary cleanup failures.

When a normal secondary terminal-event receiver exception occurs while the
runner is already unwinding a primary failure, Streamlit logs the secondary
failure so it does not replace the original cause. If there is no primary
failure, the receiver exception propagates.

The test-only worker-thread helper still records `BaseException` so tests can
surface `SystemExit` and `KeyboardInterrupt` that Python's threading machinery
would otherwise ignore or only print.

### 18. Accept one loop's per-session capacity cost for the initial release

A real asyncio event loop consumes operating-system resources. On common Linux
selector-loop implementations, that can include several file descriptors for
I/O polling and wakeups. The exact count and process limit depend on the OS,
loop policy, container configuration, and hosting platform.

The PR still creates the loop for every `AppSession` because the compatibility
guarantee and session-scoped lifetime depend on it. These resources are
released when the session shuts down and the loop closes; there is no separate
periodic event-loop cleanup job.

The initial feature ships without a config flag to disable loop creation.
An opt-out for high-concurrency deployments that do not need this
compatibility was identified as a follow-up to evaluate, not a requirement for
this PR. Likewise, SiS and Community Cloud capacity should be assessed through
their actual process file-descriptor limits, session density, and churn
behavior rather than a browser external test, since their asyncio code path is
the same.

## Rejected alternatives

### Run a permanent background loop on the script thread

Rejected because it would expand the feature into async scheduling,
cancellation, rerun coordination, and nested-loop compatibility. It was not
needed to fix `get_event_loop()` consumers.

### Use one process-global loop

Rejected because it would mix unrelated sessions and make loop-bound
resources and concurrent loop driving unsafe across sessions.

### Create and close a loop for each `ScriptRunner`

The first prototype put more ownership in `ScriptRunner`. It was replaced by
AppSession ownership because fast reruns and reconnects replace runners while
session-scoped resources are expected to remain valid.

### Let `ScriptRunner` create a fallback loop

Rejected in the final design. Optional fallback creation made ownership
ambiguous and previously leaked a loop when the runner released its last
reference. All production and test callers now supply a loop with an explicit
owner.

### Automatically reassert the loop immediately after every `asyncio.run()`

Rejected as impractical because `asyncio.run()` may be called inside arbitrary
application or third-party code. Streamlit restores its loop at boundaries it
owns: script runs.

### Block the runtime loop for complete async finalization

Rejected because session teardown runs on the server's event loop and
blocking it could stall all sessions. Fire-and-forget cleanup threads or
executor tasks were also rejected because they introduce unowned work,
session-retention races, and weak error handling.

### Keep a simple registry of all old and current runners

Rejected as insufficient for correct loop ownership. A safe solution must
account for loop generations, creation on watcher threads, failed starts,
reconnects, dropped callbacks during runtime shutdown, hung runners, and
strong-reference retention.

### Make global resource caching work for loop-bound clients

Rejected from this PR because a resource created on one session's loop cannot
be assumed usable on another session's loop. Async-aware cache behavior and
long-lived client ownership require a separate design.

### Apply `nest_asyncio` automatically

Rejected because the reported failure was the absence of a current loop, not
an already-running-loop error. Installing a non-running loop resolves that
class of failure without globally patching asyncio behavior.

## Out of scope

- Top-level `await` and broader native-async script execution
  ([#8488](https://github.com/streamlit/streamlit/issues/8488)).
- Continuously running a session loop or general background task scheduling;
  tasks that outlive one script run are tracked in
  [#6687](https://github.com/streamlit/streamlit/issues/6687).
- Making `asyncio.get_running_loop()` succeed outside caller-driven execution.
- Async-aware `st.cache_data` or `st.cache_resource` decorators.
- Cross-session use of globally cached loop-bound clients.
- Event loops for parallel-fragment worker threads.
- A public helper for obtaining the session loop from user-created threads.
- Automatic `nest_asyncio` integration.
- A complete lifecycle solution for superseded or hung `ScriptRunner`
  instances.
- Generic guarantees that arbitrary third-party async resources finish
  cleanup during session teardown.

## Sources

- [PR #16167](https://github.com/streamlit/streamlit/pull/16167)
- [Issue #744](https://github.com/streamlit/streamlit/issues/744)
- [Background execution issue #6687](https://github.com/streamlit/streamlit/issues/6687)
- [Native async support issue #8488](https://github.com/streamlit/streamlit/issues/8488)
- [Move loop ownership to AppSession](https://github.com/streamlit/streamlit/commit/b663c3a844163c3c1894a63d8e1780e4f3e4c842)
- [Make loop ownership explicit](https://github.com/streamlit/streamlit/commit/68b2ea730e724f83acbb5bf5fe2944cdb08b78ee)
- [Defer close until runner shutdown](https://github.com/streamlit/streamlit/commit/d7920063269a6162606de98ed3f632863e9a46b9)
- [Always finalize runner shutdown](https://github.com/streamlit/streamlit/commit/669c4ab186099bf4d8efcd9255b78ae9b7dcfd73)
- [Harden running-loop teardown](https://github.com/streamlit/streamlit/commit/53a9af864fe12b4adf7444b9ec8a7b20b6c9fd0e)
- [Warn when replacing a closed loop](https://github.com/streamlit/streamlit/commit/a818e8aa6512a4e11d4faccc0c30b4ba70d5016a)
- [Fast-rerun overlap decision](https://github.com/streamlit/streamlit/pull/16167#discussion_r3906405530)
- [Best-effort resource-finalization decision](https://github.com/streamlit/streamlit/pull/16167#discussion_r3906915200)
- [Running-loop teardown behavior](https://github.com/streamlit/streamlit/pull/16167#discussion_r3907495553)
- [AppTest lifecycle difference](https://github.com/streamlit/streamlit/pull/16167#discussion_r3907629436)
- [Hosted capacity question](https://github.com/streamlit/streamlit/pull/16167#discussion_r3907313850)
- [Cross-thread cleanup race decision](https://github.com/streamlit/streamlit/pull/16167#discussion_r3916016034)
