# QA report: issue #12065 sidebar state on page navigation

## Verdict

No blocking correctness or backwards-compatibility issue was found in the
current patch.

The implementation is narrowly scoped to a real, same-app, full-run page
transition and keeps the existing initial-load/reload rule: a saved user
preference continues to win on mount. The matching destination page config is
applied only in memory and does not rewrite localStorage. The focused unit
tests, frontend static checks/typecheck, and the new Chromium E2E pass.

## Findings by severity

### Blocking/high/medium

None.

### Low: pending destination is page-hash scoped, not run scoped

References:

- `frontend/app/src/App.tsx:318`
- `frontend/app/src/App.tsx:1510`
- `frontend/app/src/App.tsx:1817`

`pendingSidebarPageScriptHash` records only the destination hash. Any later
successful or compile-error full-run finish clears it; the finish is not tied
to the destination run ID. Initialization/reconnection also does not explicitly
clear the field before classifying a changed page hash.

I do not consider this blocking. Script lifecycle messages are ordered, queued
finishes overtaken by another full run are rewritten to
`FINISHED_EARLY_FOR_RERUN`, that status does not clear the pending value, and
fragment-success finishes are also excluded. I could not reproduce a stale
finish failure. A targeted unit test for `newSession(destination) -> stale
terminal finish -> destination pageConfig` and a reconnect-with-changed-page
test would still make this invariant explicit.

### Low: responsive page-entry behavior is principally verified by shared logic

References:

- `frontend/app/src/components/AppView/AppView.tsx:338`
- `frontend/app/src/components/AppView/AppView.tsx:364`
- `frontend/app/src/components/AppView/AppView.test.tsx:1547`

The active page-entry override calls the existing `shouldCollapse` function,
so code inspection confirms that `AUTO` recomputes at the breakpoint and
`LOCKED` remains open on desktop while degrading to AUTO on mobile. Existing
tests cover `shouldCollapse` and static LOCKED behavior, but there is no focused
AppView transition test for AUTO/LOCKED across the breakpoint. This is a test
coverage gap, not a detected implementation bug.

### Low: E2E covers one persistence direction

References:

- `e2e_playwright/st_sidebar_page_navigation_test.py:24`
- `e2e_playwright/st_sidebar_page_navigation_test.py:51`

The E2E covers stored expanded -> explicitly collapsed destination, same-page
rerun, desktop resize, reload, user expansion, and an unconfigured destination.
It now waits for the post-reload app load before asserting, avoiding a transient
early pass. The symmetric stored-collapsed -> explicitly-expanded transition is
not covered end to end, but the implementation is symmetric and unit coverage
exercises both saved boolean values on initial render.

## Compatibility and correctness matrix

| Scenario | Result | Evidence |
| --- | --- | --- |
| Initial load / direct reload | Correct: no pending page entry is created when `appHash` changes or the previous page hash is empty; the unchanged state initializer reads localStorage first. | `App.tsx:1510`, `AppView.tsx:300`; App unit test and E2E reload path |
| Actual in-app page transition | Correct: non-fragment, same-app, nonempty differing page hashes create the pending destination; only matching explicit page config bumps the sequence. | `App.tsx:1510`, `App.tsx:1151`; App unit test and E2E |
| Same-page full rerun | Correct: equal hashes do not create a new event; an active entry override remains in the ref. | `App.tsx:1515`, `AppView.tsx:364`; E2E rerun |
| Fragment rerun | Correct by code path: fragment `newSession` cannot create pending state and fragment-success finish cannot clear it. | `App.tsx:1511`, `App.tsx:1819` |
| Viewport resize | Correct: active AUTO/LOCKED state is recomputed with `shouldCollapse`; expanded/collapsed remain stable. User-owned state falls back to storage. | `AppView.tsx:364`; E2E desktop resize |
| User toggle after navigation | Correct: a persistent user action clears the entry override before saving. | `AppView.tsx:401`; E2E expand then unconfigured page |
| No sidebar content during config | Correct: the explicit event is consumed before the `showSidebar` guard and retained until content appears. | `AppView.tsx:338`; AppView unit test |
| `SIDEBAR_UNSET` / omitted config | Correct: it cannot bump the sequence; a page hash change clears the prior override and uses the existing stored/default logic. | `App.tsx:1151`, `AppView.tsx:351`; E2E unconfigured page |
| Same enum on adjacent pages | Correct: the monotonic sequence, rather than enum inequality, drives the event. | `App.tsx:1156`; App unit test uses COLLAPSED on source and destination |
| MPA v2 common-script config | Correct: common/main active hash cannot match the pending destination hash. | `App.tsx:1152`; App unit test |
| Legacy `pages/` MPA | Correct by backend inspection: `_mpa_v1` delegates to `_navigation` and `page.run()`, which scopes `active_script_hash` to the destination page hash. | `lib/streamlit/runtime/scriptrunner/script_runner.py:131`, `lib/streamlit/navigation/page.py:484` |
| `LOCKED` | Correct by code path: desktop lock remains authoritative; mobile behavior is delegated to the unchanged `shouldCollapse`. | `AppView.tsx:235`, `AppView.tsx:359` |
| `AUTO` | Correct per the implementation contract: an explicit destination AUTO is active for that page entry and recomputes responsively; omitted config is UNSET and does not create an override. | `AppView.tsx:364` |

## Test review

The added tests are meaningful rather than value-only false positives:

- The App same-enum case first establishes COLLAPSED in App state and then sends
  COLLAPSED for the destination, so the observed collapse requires the sequence
  bump rather than enum inequality.
- The common-script case has an expanded saved preference. An erroneous page
  entry bump would bypass that preference and collapse the sidebar, so the
  assertion detects the important failure.
- The no-sidebar-content AppView test delivers the event while the sidebar is
  absent and only then adds content, covering the issue's reported edge case.
- The E2E calls `wait_for_app_loaded(app)` after `app.reload()` before asserting
  the compatibility behavior, so the assertion cannot pass merely on transient
  pre-config UI.

## Validation performed

- `yarn vitest run app/src/App.test.tsx app/src/components/AppView/AppView.test.tsx`
  - 2 files passed, 316 tests passed.
- Targeted Oxfmt, Oxlint, and ESLint checks on the four changed frontend files:
  passed.
- `yarn workspace @streamlit/app typecheck`: passed.
- Targeted Ruff format and lint checks on the two new E2E files: passed.
- `make run-e2e-test st_sidebar_page_navigation_test.py` after the reload-wait
  hardening: 1 Chromium test passed.
- `git diff --check`: passed.
- Parent agent reports full `make check` green.

## Residual risk

The remaining risk is low and concentrated in lifecycle ordering not directly
unit-tested and responsive AUTO/LOCKED page-entry combinations. Neither code
inspection nor the executed tests found a functional regression. The patch
does not change the Python API, protobuf schema/enums, localStorage key, or
direct-load precedence.
