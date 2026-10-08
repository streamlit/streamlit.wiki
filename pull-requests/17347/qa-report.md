# QA Report: data editor on_change ignore

## Summary

- **Date:** 2026-10-09
- **Branch:** feature/data-editor-on-change-ignore
- **App URL:** http://localhost:3001 (printed by `make debug`)
- **Total tests:** 20
- **Passed:** 19
- **Failed:** 1
- **Blocked:** 0

## Overall status

FAIL

The requested behaviors passed: an ignored edit updates the grid and does not rerun; a later button delivers it in one run; add/delete, default, `"rerun"`, `None`, a callback, `st.form`, and refresh all behaved as specified. One race failed: clicking a button about 30ms after Enter does not include that commit, and `"ignore"` does not schedule a follow-up run when the 150ms debounce fires.

## Test results

### Passed tests

| ID | Scenario | Notes |
|----|----------|-------|
| F1 | Ignore cell commit does not rerun | Runs stayed 1. Python cell stayed `1`. Grid cell was `5`. Session state `edited_rows` stayed `{}`. |
| V1 | Grid shows the new value while Python shows the old one | Editor screenshot `v1_ignore_cell_grid.png` shows `5` in the cell. |
| I1 | Second ignored commit does not rerun | Runs stayed 1. Python stayed `1` / `10`. Grid `b` was `99`. |
| F2 | Apply delivers both buffered cell edits once | Runs `1 -> 2` only. Python became `5` and `99`. State `edited_rows` was `{"0": {"a": 5, "b": 99}}`. |
| F3 | Dynamic add and delete buffer until Apply | Add and delete did not rerun. Python stayed `2\|1,10\|2,20` while the grid's first cell became `2`. Apply did one rerun and Python became `2\|2,20\|,` with `added_rows: [{}]` and `deleted_rows: [0]`. |
| F4 | Default `on_change` reruns on commit | Omitted `on_change`. One rerun. Python became `11`. |
| I2 | Delivered ignore edits survive a later rerun | After the default-editor rerun, the ignore editor was still `5` / `99`. |
| F5 | Explicit `on_change="rerun"` | One rerun. Python became `12`. |
| E1 | `on_change=None` | One rerun. Python became `13`. |
| F6 | Callable `on_change` | One rerun. Callback count went `0 -> 1`. Python became `14`. |
| E2 | Typing does not commit | Open editor showed `9` for 400ms+. Runs stayed put. Escape left the grid and Python on `1`. |
| E3 | Tab commit is ignored for rerun | Grid became `8`. Python stayed `1`. No rerun. |
| E4 | Outside click commits without rerun | Grid became `80`. Python stayed `10`. No rerun. |
| E5 | Paste commits without rerun | Grid became `7`. Python stayed `2`. No rerun. |
| E6 | Clear commits without rerun | Grid cell became empty. Python stayed `20`. No rerun. |
| E7 | Apply delivers tab, blur, paste, and clear | One rerun. Python became `8`, `80`, `7`, and empty. |
| F7 | Form ignore edits until submit | Edit did not rerun. Grid showed `15` while Python stayed `1`. Submit did one rerun and Python became `15`. |
| F8 | Refresh drops the unbound ignored edit | Before refresh: grid `42`, Python `1`, no rerun. After refresh: grid `1`, Python `1`. |
| V2 | Grid shows the original value after refresh | Editor screenshot `v2_after_refresh.png` shows `1`. |

### Failed tests

| ID | Scenario | Issue | Screenshot |
|----|----------|-------|------------|
| E8 | Apply immediately after Enter | Button click 32ms after Enter reran once and Python stayed `1`. A second click delivered `42`. | `e8_failure.png` |

### Blocked tests

| ID | Scenario | Reason |
|----|----------|--------|
| — | — | None |

## Issues found

### Issue 1: A rerun inside the 150ms debounce window misses an ignored commit

- **Severity:** Medium
- **Test ID:** E8
- **Description:** Enter commits the cell in the grid and starts the existing 150ms debounce. `"ignore"` writes that edit with `triggerRerun: false`. If another widget reruns before the debounce fires, that rerun does not include the commit. When the debounce fires afterward, it still does not schedule a run, so Python keeps the old value until some later interaction.
- **Steps to reproduce:**
  1. Run `work-tmp/qa-data-editor-on-change-ignore/test_app.py`.
  2. On the "Fast apply" editor (`on_change="ignore"`, initial `a` is `1`), double-click the first data cell, type `42`, and press Enter.
  3. Immediately click "Apply fast" (this run clicked 32ms after Enter).
  4. Observe the run counter and the Python marker under the editor.
  5. Click "Apply fast" again.
- **Expected:** The first button click is the next rerun after the commit, so Python shows `42` and the run counter increases by one.
- **Actual:** The first click reran once and Python stayed `1`. The edit was still in the browser. The second click reran once and Python became `42`. Backend log showed two separate "Running script" lines (`00:57:12` and `00:57:13`), not a debounce-triggered extra run.
- **Screenshot:** `e8_failure.png` (taken after the second click, so the marker already shows the recovered value).

Waiting out the debounce still works. F2 clicked Apply after the no-rerun window and both cells arrived in a single run.

## Recommendations

- Flush a pending data-editor edit before another widget's rerun is sent, or flush when focus leaves the grid even after Enter has already closed the cell editor. `"ignore"` should not drop a commit that the user can already see just because the 150ms timer has not fired.
- The required scenarios do not need a product change. F1–F7, the commit paths, and refresh matched the spec and the docstring.

## Notes

- No pull request and no agent-wiki docs for this branch. Scenarios came from the product spec, the implementation plan, and the `data_editor` docstring.
- `st.data_editor` has no `bind`. URL behavior was not tested.
- Backend log for the passing run had no tracebacks. Each expected rerun was one "Running script" line, and the ignore-only steps (cell edits, typing, Tab, blur, paste, clear, add row, delete row) produced none.
- Browser console messages were `Cannot send rerun backMessage when disconnected from server` around reload, plus a Vite proxy `ECONNRESET` from the earlier browser closing. They did not correlate with a missed or extra run.
- Debug session logs: `work-tmp/debug/20261009-004008-test_app.py-29127/`.
