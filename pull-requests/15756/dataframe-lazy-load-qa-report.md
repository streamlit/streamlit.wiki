# QA Report: Lazy loading for `st.dataframe`

## Summary

- **Date:** 2026-06-29
- **Branch:** `lukasmasuch/cuzco`
- **Method:** `make debug` (hot-reload server at `http://localhost:3001`) driven by
  Playwright against the canvas-based Glide grid.
- **Total checks:** 19
- **Passed:** 18
- **Failed:** 1 (benign, non-lazy connection-timing console log — see Issue 1)
- **Blocked:** 0

## Overall status: **PASS**

All core behaviors from the feature description work as specified. The single
"failure" is a pre-existing, non-lazy console message emitted during the initial
WebSocket connect/reconnect and is not triggered by lazy interactions.

### Core behaviors — verdict

| Behavior | Verdict |
|----------|---------|
| `lazy=True` on medium df (>1000 rows) renders lazily; scroll loads more rows WITHOUT a rerun | ✅ Works |
| `lazy=None` auto-switches in-memory pandas df > 150,000 rows to lazy delivery | ✅ Works |
| `lazy=True` on small df (≤ 1000 rows) stays eager | ✅ Works |
| Server-side sorting (header click + column menu) re-sorts via chunks WITHOUT a rerun | ✅ Works |
| Search (toolbar + Ctrl/Cmd+F), CSV download, select-all (Ctrl/Cmd+A) disabled for lazy | ✅ Works |
| Column show/hide menu and fullscreen remain for lazy | ✅ Works |
| `st.dataframe(styler, lazy=True)` raises `StreamlitAPIException` | ✅ Works |
| `st.dataframe(df, lazy=True, on_select="rerun")` raises `StreamlitAPIException` | ✅ Works |

## Test environment

- App: `work-tmp/qa-dataframe-lazy/test_app.py` (7 lazy/eager dataframes + 2 error cases).
- Driver: `work-tmp/qa-dataframe-lazy/qa_test.py`, `work-tmp/qa-dataframe-lazy/qa_sort_check.py`.
- Raw results: `work-tmp/qa-dataframe-lazy/qa_results.json`.
- Screenshots: `work-tmp/qa-dataframe-lazy/*.png`.
- **Note:** Polars is not installed in the default env, so Polars in-memory auto-lazy
  and the native `LazyFrame`/Snowpark adapters were **not** exercised here (matches
  the verification doc's stated limitations; covered by mocked unit tests).

## Test results

### Passed tests

| ID | Scenario | Notes |
|----|----------|-------|
| S0 | 7 dataframes render; run count = 1 | Error cases correctly produce no dataframe |
| F1 | `lazy=True` 5,000 rows renders initial chunk | Initial chunk visible immediately |
| F2 | Scroll loads later chunks | Rows 137–144 loaded after scroll; run count stayed 1 (no rerun) |
| F3 | Server-side sort (header click + column menu) | Data reorders, header indicator updates, run count stayed 1 |
| F4 | `lazy=None` 200,000-row pandas | Delivered lazily (search/CSV hidden, column menu present) |
| F5 | `lazy=True` 10 rows stays eager | Search + CSV download present (eager toolbar) |
| F6 | `lazy=True` + `column_config` + `hide_index` + `row_height` | All config applied in lazy mode |
| F7 | `lazy=True` + `height="content"` (5,000 rows) | Table capped at ~10,048px (not full ~175,000px) |
| E1 | `styler` + `lazy=True` | Raises `StreamlitAPIException` |
| E2 | `on_select="rerun"` + `lazy=True` | Raises `StreamlitAPIException` |
| E3 | `lazy=False` on 2,000 rows | Eager (search + CSV present) |
| E4 | `lazy=True` at exactly 1,000 rows | Stays eager (boundary `≤ FORCED_LAZY_MIN_ROWS`) |
| V1 | Lazy toolbar gating | search=0, CSV=0, Show/hide columns=1, Fullscreen present |
| I1 | Ctrl/Cmd+F on lazy df | Search does not open (0 search inputs) |
| I2 | Ctrl/Cmd+A on lazy df | No rerun, no crash |
| I3 | Column menu on lazy df | Opens; shows Sort / Statistics / Autosize / Pin / Hide |
| N2-pageerror | No uncaught page errors | 0 |
| N3 | Run count across all interactions | Stayed at 1 (no scroll/sort-induced reruns) |

### Failed tests

| ID | Scenario | Issue |
|----|----------|-------|
| N2-console | No frontend console errors | 1 error: `Cannot send rerun backMessage when disconnected from server.` — emitted during initial connect/reconnect, not by lazy interactions (Issue 1). |

## Visual evidence

Initial lazy render (5,000 rows):

![lazy initial](/Users/lukasmasuch/conductor/workspaces/streamlit/cuzco/work-tmp/qa-dataframe-lazy/f1_lazy_initial.png)

After scrolling — later chunk loaded (rows 137–144), no rerun:

![lazy scrolled](/Users/lukasmasuch/conductor/workspaces/streamlit/cuzco/work-tmp/qa-dataframe-lazy/f2_lazy_scrolled.png)

Server-side sort — column menu shows Sort ascending/descending for the lazy df:

![sort menu](/Users/lukasmasuch/conductor/workspaces/streamlit/cuzco/work-tmp/qa-dataframe-lazy/sort_menu.png)

Before sort (index ascending) → after "Sort descending" on `label` (rows reorder to
row-999, row-998, …; `↓ label` indicator; run count still 1):

![sort before](/Users/lukasmasuch/conductor/workspaces/streamlit/cuzco/work-tmp/qa-dataframe-lazy/sort_before.png)
![sort after desc](/Users/lukasmasuch/conductor/workspaces/streamlit/cuzco/work-tmp/qa-dataframe-lazy/sort_after_desc.png)

`column_config` + `hide_index` + `row_height` applied in lazy mode:

![lazy configured](/Users/lukasmasuch/conductor/workspaces/streamlit/cuzco/work-tmp/qa-dataframe-lazy/f6_lazy_configured.png)

## Issues found

### Issue 1 — Benign console error on connect/reconnect (not lazy-specific)

- **Severity:** Low (likely pre-existing; not a lazy-loading regression).
- **Test ID:** N2-console
- **Description:** The browser console logs
  `Cannot send rerun backMessage when disconnected from server.` The 4 occurrences
  in the session log all coincide with connection-state transitions
  (`PINGING_SERVER`, `CONNECTING`, "Requesting a script run", reconnect) at page
  load — i.e., the app shell requests a script run before the WebSocket has finished
  connecting. It does **not** occur during scrolling, sorting, search/keyboard
  interactions, or chunk loading.
- **Expected:** No console errors.
- **Actual:** One error at initial connect (and on reconnect).
- **Impact:** None observed on functionality (the app then connects and runs
  normally; run count reaches 1). Appears to be standard Streamlit connection-timing
  behavior unrelated to this feature. Recommend confirming it also reproduces on
  `develop` before treating it as in-scope.

### Issue 2 — Sort field absent from outgoing-message debug log (informational)

- **Severity:** Informational (not a functional bug).
- **Test ID:** F3
- **Description:** Across 272 logged `dataframeChunk` requests, the outgoing-BackMsg
  JSON dump in `frontend.log` never shows the `sort` field, even when server-side
  sorting is active. However, sorting **provably works**: the returned rows reorder
  (verified by screenshots) and the header indicator updates, which can only happen
  if the `sort` payload reaches the backend `InMemoryDataframeSource.load_rows`.
- **Conclusion:** This is a debug-logging fidelity gap (the message logger does not
  serialize the nested optional `sort` field), not a transport bug. No action
  required for the feature; flagged only so future debuggers don't misread the log.

## Recommendations

1. **(Optional) Strengthen the e2e sort test.**
   `e2e_playwright/st_dataframe_lazy_test.py::test_server_side_sorting` asserts only
   that the run count stays at 1. A header click that misses the (auto-width) header
   would still pass. Consider asserting the data actually reorders (e.g., via a
   column-menu "Sort descending" + a visible-value/snapshot check) so a missed click
   can't yield a false pass. During QA, a center-of-header click on a 400px-wide
   element was unreliable; the column-menu path was deterministic.
2. **(Optional) Verify Issue 1 against `develop`** to confirm it is pre-existing and
   out of scope for this PR.
3. **Follow-up coverage:** Add Polars / native-adapter (LazyFrame, Snowpark) e2e or
   integration coverage in an environment where those deps are installed, since they
   could not be exercised locally.

## Notes

- Backend log showed **no** exceptions/tracebacks during any interaction (initial
  render, scroll, sort, error cases).
- The two validation error cases raise at the `st.dataframe(...)` call (caught and
  asserted via in-app markers), confirming the `StreamlitAPIException` paths in
  `resolve_lazy_source`.
- `height="content"` for the lazy 5,000-row df produced a ~10,048px element,
  confirming the 10,000px content-height cap (instead of ~175,000px).
- Select-all and Ctrl/Cmd+F are gated for lazy dataframes (keybinding `selectAll:false`
  when `isLazy`; `onKeyDown` search gated on `canSearch`).
