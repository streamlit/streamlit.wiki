# QA Report: `st.App` callable entrypoint

## Summary

- **Date:** 2026-08-05
- **Branch:** `lukasmasuch/st-app-function-entrypoint`
- **Total tests:** 9
- **Passed:** 9
- **Failed:** 0
- **Blocked:** 0

## Overall status

**PASS**

The callable entrypoint worked through both requested launch modes. The
single-file app rendered normally, a widget interaction invoked the callable
again on a full rerun, `streamlit run` did not enter the guarded `app.run()`
block, and direct `uv run app.py` startup worked with the exact guarded syntax.

## Test results

### Passed tests

| ID | Scenario | Notes |
|----|----------|-------|
| F1 | Launch through `streamlit run` | `make debug work-tmp/qa-st-app-function-entrypoint/test_app.py` loaded the callable app at `http://localhost:3003` and rendered the initial state | 
| F2 | Launch directly through `uv run app.py` | `uv run work-tmp/qa-st-app-function-entrypoint/exact_app.py` started at `http://127.0.0.1:8767`; the source uses the exact `if __name__ == "__main__": app.run()` form | 
| F3 | Run focused repository E2E | `make run-e2e-test st_app_callable_test.py` completed with `1 passed in 4.63s` | 
| E1 | No guarded re-entry under `streamlit run` | UI reported `Direct launch: False`, the direct-launch marker remained absent, and no second-runtime error appeared in the backend log | 
| E2 | Guard entered once under direct launch | UI reported `Direct launch: True`; the instrumented direct run wrote marker count `1` | 
| E3 | Inspect logs after interaction | No feature-related backend exception, traceback, or already-running error was present | 
| V1 | Inspect initial/post-rerun UI | Both screenshots show normal Streamlit title, text, and button rendering | 
| I1 | Full widget rerun under `streamlit run` | Browser assertion observed `Main calls: 1` and then `Main calls: 2` after clicking the button | 
| I2 | Full widget rerun under direct `uv run` | Browser assertion observed `Main calls: 1` and then `Main calls: 2` after clicking the button | 

### Failed tests

None.

### Blocked tests

None.

## Issues found

No callable-entrypoint issues were found.

## Evidence

- `streamlit-run-final.png`: post-rerun state through `streamlit run`, showing
  `Main calls: 2` and `Direct launch: False`.
- `exact-direct-final.png`: post-rerun state from exact `app.run()` syntax
  through `uv run`, showing `Main calls: 2` and `Direct launch: True`.
- `direct-final.png`: independently instrumented direct-launch run with the
  same successful rerun result.
- Stable debug logs:
  `work-tmp/debug/20260805-092404-test_app.py-511/backend.log` and
  `work-tmp/debug/20260805-092404-test_app.py-511/frontend.log`.

## Recommendations

- Keep the documented requirement to restart the process after changing the
  callable definition; callable hot replacement is intentionally outside this
  implementation.
- Consider adding a process-level direct `uv run` regression test later if CI
  can allocate a port reliably. The current committed E2E covers the
  `streamlit run` path, while this QA run covered direct startup manually.

## Notes

- The source checkout enables Streamlit development mode, which points direct
  runs at a separate Vite frontend. The exact-syntax QA fixture used only a
  script-local `.streamlit/config.toml` to disable development mode and select
  an isolated port; the application code itself calls `app.run()` without
  arguments.
- The Vite debug log contained transient `Cannot send rerun backMessage when
  disconnected from server` messages during initial dev-client connection.
  They were not accompanied by a backend failure, did not occur as a callable
  execution error, and did not affect either browser assertion.
- Stopping direct Uvicorn processes with the test PTY's forced Ctrl-C produced
  the expected `KeyboardInterrupt` cleanup traceback under this Python 3.14
  environment. No traceback was emitted while the apps were serving or
  rerunning.
- Hot replacement was not exercised because the API docstring explicitly says
  that changing the callable definition requires a process restart.
- All servers started by this QA run were stopped. Ports 3003, 8504, 8765,
  8766, and 8767 were checked after cleanup.

