# QA Test Plan: `st.App` callable entrypoint

## Feature summary

`st.App` accepts a synchronous, zero-argument, filesystem-backed callable as
its app body. The same single-file module should work through both
`streamlit run app.py` and `uv run app.py`; the callable should execute on each
full rerun without re-entering the guarded `app.run()` block under
`streamlit run`.

## Source documentation

- Implementation plan: `work-tmp/st-app-function-entrypoint-implementation-plan.md`
- Related product specs:
  - `specs/2025-12-23-st-app/product-spec.md`
  - `specs/2026-06-14-app-run-method/product-spec.md`
- Agent-wiki docs: none (there is no PR for this branch)
- API docstrings: `lib/streamlit/web/server/starlette/starlette_app.py`
- Related E2E fixture: `e2e_playwright/st_app_callable.py`
- Related E2E test: `e2e_playwright/st_app_callable_test.py`

## Test scenarios

### Functional tests

| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| F1 | Launch the single-file callable app through `streamlit run` (`make debug`) | The page loads and the callable renders its title and initial call count | High |
| F2 | Launch the same file directly through `uv run app.py` | `App.run()` starts a reachable server and the callable renders normally | High |
| F3 | Run the repository's focused E2E test | The committed callable fixture passes under the standard Streamlit E2E harness | High |

### Edge cases

| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| E1 | Guarded `app.run()` while launched through `streamlit run` | The module is imported with `__name__ != "__main__"`; the guard marker is not created and no second server starts | High |
| E2 | Guarded `app.run()` while launched directly | The guard is entered exactly once and the marker records one direct launch | High |
| E3 | Backend/frontend log inspection after interactions | No uncaught traceback, runtime-already-exists error, or browser console error is produced | High |
| E4 | Change callable source while the process is alive | Not tested as reload is explicitly documented as requiring process restart | Low |

### Visual/UI tests

| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| V1 | Initial and post-rerun callable output | Title, launch-mode text, button, and call count render using normal Streamlit elements | Medium |

### Interaction tests

| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| I1 | Click the callable's button under `streamlit run` | A full rerun occurs and the per-session call count changes from 1 to 2 | High |
| I2 | Click the callable's button under direct `uv run` | A full rerun occurs and the per-session call count changes from 1 to 2 | High |

## Execution notes

- Use `work-tmp/qa-st-app-function-entrypoint/` for fixtures and evidence.
- Start each server in a dedicated process and record its stable debug log
  directory or redirected process log.
- Stop every server after its launch-mode checks complete.

