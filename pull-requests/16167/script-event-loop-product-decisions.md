---
author: sfc-gh-lwilby-1
created: 2026-09-03
---

# Script-thread event-loop product decisions

## Summary

PR [#16167](https://github.com/streamlit/streamlit/pull/16167) fixes the
long-standing failure in which synchronous libraries could not call
`asyncio.get_event_loop()` from a Streamlit app's script thread
([#744](https://github.com/streamlit/streamlit/issues/744)).

Each Streamlit session now has a stable current asyncio event loop. A library
can retrieve that loop and drive it explicitly:

```python
loop = asyncio.get_event_loop()
result = loop.run_until_complete(load_data())
```

This is a compatibility improvement, not a general async execution API.
Streamlit does not keep the loop running, add top-level `await`, or manage
application-created tasks and async resources. The change is automatic and
adds no new `st.*` command or configuration requirement.

This log is organized around what Streamlit app developers need to know when
using async libraries. A compact technical appendix records the lifecycle
decisions that explain those developer-facing boundaries.

## What app developers need to know

### 1. Existing synchronous libraries can use the current event loop

Libraries that synchronously call `asyncio.get_event_loop()` and then
`run_until_complete()` can now work on Streamlit's script thread without app
changes.

The loop is available but normally stopped. Creating a task on it does not
make the task progress; app or library code must explicitly drive the loop.
Code executing inside `run_until_complete()` can use
`asyncio.get_running_loop()` while the loop is being driven.

### 2. Use `asyncio.run()` for async work contained within one script run

Apps may continue to use `asyncio.run()`. It creates and closes its own
temporary loop without closing Streamlit's session loop.

One Python behavior remains important: after `asyncio.run()` returns,
`asyncio.get_event_loop()` can fail for the rest of that same script run
because `asyncio.run()` clears the thread's current-loop reference. Streamlit
restores its session loop at the next script run.

Code should therefore not assume that `asyncio.get_event_loop()` remains
available later in the same run after a call to `asyncio.run()`. When both
patterns are needed, keep the `asyncio.run()` work self-contained and avoid
calling a loop-dependent synchronous library afterward in the same run.

### 3. Keep loop-bound resources within one Streamlit session

Each browser session has its own event loop, and that loop persists across
normal reruns and transient reconnects. Loop-bound clients and other resources
can therefore be retained across reruns in:

- `st.session_state`
- `@st.cache_resource(scope="session")`

Do not place a loop-bound resource in the default global resource cache for
use across sessions. A resource created on one session's loop cannot be
assumed to work on another session's loop.

This is the central scope tradeoff: the design isolates sessions and supports
resources that survive reruns, but it does not make those resources portable
between sessions.

### 4. Clean up your tasks and async resources, but do not close the session loop

Streamlit owns the session event loop. Apps and libraries own the work and
resources they create on it.

App and library code should:

- finish or cancel tasks it creates;
- close clients and release other loop-bound resources;
- define its own timeout and cancellation behavior; and
- never call `close()` on Streamlit's session loop.

Streamlit cannot guarantee that arbitrary third-party tasks, async generators,
clients, or executors finish asynchronous cleanup during session teardown.
Explicit cleanup is especially important for resources that hold network
connections or other external capacity.

If code closes the session loop, Streamlit logs a warning and replaces it
before the next script runner starts. Objects bound to the closed loop may no
longer work; replacing the loop does not migrate or repair them.

### 5. Use the planned background-task API for work that outlives a script run

The session loop is not a background scheduler. Tasks created on it only make
progress while app or library code is actively driving the loop.

Streamlit plans to support long-running work through the background-task API
tracked in
[#6687](https://github.com/streamlit/streamlit/issues/6687). That API is the
appropriate place to define a Streamlit-owned task lifetime, result delivery,
rerun integration, cancellation, and cleanup.

Until that API exists, this event-loop compatibility change should not be
treated as a supported way to launch work that continues after the current
script run.

### 6. Disable fast reruns if overlapping loop use causes failures

With `runner.fastReruns=true`, a replacement script runner can start before
the previous runner has fully exited. If both runs attempt to drive the same
session loop, they can overlap in an unsupported way.

Apps that explicitly drive the current loop and encounter overlap can use:

```toml
[runner]
fastReruns = false
```

This prevents ordinary fast-rerun overlap. It is a mitigation rather than a
general guarantee against every runner-replacement or shutdown race.

### 7. Do not rely on loop-bound state persisting across `AppTest.run()` calls

Production and `AppTest` intentionally have different loop lifetimes:

- A production session reuses one loop across reruns.
- Each explicit `AppTest.run()` uses a fresh loop and closes it when that run
  finishes.

Tests should not assume that a client or other object bound to one
`AppTest.run()` loop remains usable in a later `run()` call, even if the object
was retained in session state.

### 8. Account for one event loop per concurrent session at deployment scale

Every `AppSession` creates an event loop, even if the app never uses an async
library. Event loops consume operating-system resources; on common Linux
selector implementations, this includes file descriptors for polling and
wakeups.

The exact cost and process limit depend on the operating system, loop policy,
container configuration, session density, and session churn. Streamlit closes
the loop when the session truly ends. The initial release has no option to
disable loop creation, so high-concurrency deployments should include this
per-session cost in capacity testing.

## Capabilities this change does not provide

- Top-level `await` or an ambient, continuously running loop.
- Automatic progress for tasks after the current script run.
- Async-aware `st.cache_data` or `st.cache_resource` decorators.
- Cross-session use of globally cached loop-bound clients.
- Event loops for parallel-fragment worker threads.
- A public helper for obtaining the session loop from user-created threads.
- Automatic `nest_asyncio` integration.
- Guaranteed asynchronous finalization of arbitrary third-party resources at
  session teardown.

## Why it behaves this way

### One loop belongs to each session

`AppSession` creates and owns one non-running loop and supplies it to each
`ScriptRunner` for the session's lifetime. A script runner may install,
reinstall, and detach that loop, but it does not close or replace it.

Session ownership is what lets loop-bound resources survive a rerun without
mixing unrelated browser sessions. A loop per script run would invalidate
retained resources; a process-global loop would introduce cross-session
ownership and concurrent-driving problems.

### Streamlit restores the loop only at boundaries it controls

Streamlit installs the session loop before each script run. This restores the
loop after operations such as `asyncio.run()` clear Python's thread-local
current-loop reference.

Streamlit cannot intercept arbitrary app or third-party calls that change that
reference, so it does not promise immediate restoration within the same run.

### True session shutdown ends the loop's lifetime

A normal script stop, rerun, script-runner replacement, or transient reconnect
does not close the loop. On full session shutdown, Streamlit waits for active
script execution to unwind and detach from the loop before attempting to
close it.

This ordering prevents Streamlit from closing the loop while current app code
is still using it.

### Teardown is intentionally best-effort

Python does not provide an atomic way to verify that a loop is stopped and
claim exclusive ownership before another thread can start it. Normal session
teardown also runs on Streamlit's already-running server loop, where Python
does not permit Streamlit to synchronously drive another loop through a
complete `asyncio.run()`-style drain.

Streamlit cancels and drains known work when it can do so safely. If the script
loop is running on another thread or starts running during closure, Streamlit
warns and leaves it open instead of manipulating it across threads. Session
shutdown still completes.

The alternative—blocking the server loop or launching fire-and-forget cleanup
work—could stall other sessions or introduce work whose lifetime Streamlit
cannot safely own. Eliminating all runner-overlap and cross-thread teardown
races requires broader session/runner coordination rather than a partial
event-loop fix.

## Sources

- [PR #16167](https://github.com/streamlit/streamlit/pull/16167)
- [Issue #744: synchronous libraries cannot get an event loop on the script thread](https://github.com/streamlit/streamlit/issues/744)
- [Issue #6687: background execution that outlives one script run](https://github.com/streamlit/streamlit/issues/6687)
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
