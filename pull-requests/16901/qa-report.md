# QA report: hide stale dialogs on full-app run (#9405)

## Setup

- Debug server: `make debug work-tmp/debug/test_dialog_close.py`
- App URL: `http://localhost:3004`
- Scripts: `work-tmp/debug/verify_dialog_close.py`, `work-tmp/debug/qa_dialog_close.py`

## Results

| Case | Result |
|---|---|
| Type in dialog text input (fragment rerun) | PASS — dialog stays open |
| Submit → `st.rerun()` → `time.sleep(8)` | PASS — dialog gone in ~0.08s while "Blocking operation started" is visible and the vote result is not |

## Notes

- Did not fire `on_dismiss` in these paths (submit uses `st.rerun()`, not the X button).
- Same-run "open dialog then sleep" was not exercised in the debug app; unit tests cover "matching `scriptRunId` while RUNNING".
- No frontend console errors related to the hide path in the QA runs.
