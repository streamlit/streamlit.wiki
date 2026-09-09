# Hide stale dialogs at full-app run start (issue #9405)

## Summary

`st.dialog` stays visible after `st.rerun()` until the next script run finishes, because stale nodes are only pruned on `FINISHED_SUCCESSFULLY`. A leftover dialog overlay covering a blocking operation (`time.sleep`, model call, etc.) is a bug.

Fix: hide a dialog as soon as a **full-app** run starts if that dialog node still belongs to a previous `scriptRunId`. Do not hide during fragment reruns or `RERUN_REQUESTED`. Do not go through dismiss/`on_dismiss`.

Treat as a **bugfix**, not a new API (`dialog.close()` / `st.close_dialog()` is out of scope).

## Requirements (from #9405)

- After submit + `st.rerun()` inside a dialog, the modal must disappear immediately even if the following full-app run blocks.
- Dialogs opened in the **current** run must stay open (including sleep after `dialog.open()` in that run).
- Widget interactions inside the dialog (fragment reruns) must not close it.

## Approach

Frontend-only. Add `shouldHideStaleDialog` next to `isElementStale` and use it in `BlockNodeRenderer` before mounting `Dialog`.

Hide when all of:

1. `fragmentIdsThisRun` is empty (full-app run)
2. `scriptRunState` is `RUNNING` or `STOP_REQUESTED` (not `RERUN_REQUESTED`, not idle)
3. `node.scriptRunId !== scriptRunId`

Unmounting the dialog must not call `handleClose` (would fire `on_dismiss`).

Do **not** change global `clearStaleNodes` timing (that would flicker normal widgets).

## Files

- `frontend/lib/src/components/core/Block/utils.ts` — predicate
- `frontend/lib/src/components/core/Block/utils.test.ts` — predicate tests
- `frontend/lib/src/components/core/Block/Block.tsx` — apply hide
- `frontend/lib/src/components/core/Block/Block.test.tsx` — render tests
- `e2e_playwright/st_dialog.py` — repro app
- `e2e_playwright/st_dialog_test.py` — assert close before blocking work finishes

## Test strategy

- Unit: hide vs keep for RUNNING mismatch, matching id, fragment run, RERUN_REQUESTED, NOT_RUNNING, STOP_REQUESTED.
- Render: stale dialog unmounts without `setTriggerValue`.
- E2E: submit → dialog gone while "blocking started" is visible and "done" is not yet; then wait for done so later tests are not poisoned.
