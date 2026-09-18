# Implementation plan: server shutdown with hung scripts (#2975)

## Summary of the bug

Ctrl-C / SIGTERM while a user script is in a tight loop with no `st.*` calls
leaves the process in STOPPED but never exiting. SIGKILL is required.

Root cause: Python cannot kill threads. Streamlit only checks stop requests at
`st.*` interrupt points (`_maybe_handle_execution_control_request`). The
`ScriptRunner` thread is non-daemon, so interpreter shutdown waits for it
forever.

Confirmed by issue discussion (tvst, kmcgrady) and current code:

- `ScriptRunner.start()` creates `threading.Thread(...)` without `daemon=True`
- `Runtime.stop()` → session `shutdown()` → `request_stop()` never joins
- `threading._shutdown()` then blocks on the live script thread

## Requirements (from the issue)

- After Ctrl-C / SIGTERM, the Python process must exit and return the shell
- Does not need to interrupt hung scripts for the in-app Stop button (#8182)
- Does not need `PyThreadState_SetAsyncExc` (CPython-only, still fails in C/OS
  calls; that can be a follow-up)

## Chosen approach

Mark the script thread as a daemon thread.

Why this, not the 2021 `PyThreadState_SetAsyncExc` + forced-kill design:

- Directly removes the wait that blocks process exit
- Cooperative stop/rerun is unchanged when the script hits `st.*`
- Daemon teardown at process exit is strictly better than today's SIGKILL
- Matches kmcgrady's 2021 suggestion and draft PR #14928 (still open, stale)

Trade-off: Python threads inherit `daemon`. User threads and
`ThreadPoolExecutor` workers started from the script thread default to
`daemon=True`. That only matters at process exit. Document it.

Out of scope: GUI stop of hung scripts, programmatic `st.stop_server()`,
shutdown hooks (#6611, #7688, #8182).

## Files

- `lib/streamlit/runtime/scriptrunner/script_runner.py` — `daemon=True`; update
  Note [Threading]
- `lib/tests/streamlit/runtime/scriptrunner/script_runner_test.py` — daemon flag
- `lib/tests/streamlit/runtime/scriptrunner/script_thread_shutdown_test.py` —
  subprocess regression: process exits while a tight loop is running
- `lib/tests/streamlit/runtime/scriptrunner/test_data/tight_loop.py` — loop with
  no `st.*` calls

## Test strategy

1. Unit: `ScriptRunner.start()` sets `thread.daemon is True` (no script exec).
2. Subprocess: start a real `ScriptRunner` on `tight_loop.py`, `request_stop()`,
   return from main. Must exit within a bounded timeout. This is the #2975
   failure mode; a flag-only test would miss other non-daemon threads.
3. Existing `infinite_loop.py` tests still pass (`st.empty()` is an interrupt
   point; `join()` works on daemon threads).

No E2E: process-lifecycle / OS signals are not a Playwright concern.

## Manual verify

```python
import time
while True:
    time.sleep(1)
```

`streamlit run app.py`, connect a browser so the script runs, Ctrl-C. Process
must exit without SIGKILL.
