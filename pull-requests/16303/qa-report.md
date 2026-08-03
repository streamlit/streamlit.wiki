# QA Report: Server-side (callable) validation for `st.text_input`

## Summary

- **Date:** 2026-08-03
- **Branch:** `lukasmasuch/perth-v6` (base `develop`)
- **Feature:** `validate` callable (server-side) for `st.text_input`
- **Test apps:** `e2e_playwright/st_text_input.py` (primary, instant validator) +
  `work-tmp/qa-perth-v6/test_app.py` (slow validator, for spinner/concurrency)
- **Method:** `make debug` + headless Playwright (Chromium) against the live app
- **Total checks:** 11
- **Passed:** 11
- **Failed:** 0
- **Blocked / not exercised:** 1 (10s timeout path — verified by code inspection only)

## Overall status: PASS

The server-side callable validation feature works as specified. Every behavior
in the "What to verify" list was confirmed against a running app: valid commits,
custom-message rejection, exception→generic-error with no leak, the in-flight
spinner, empty-value bypass, concurrent-edit cancellation, form gating, and
error-state accessibility. No bugs were found.

## Test results

### Passed tests
| ID | Scenario | Notes |
|----|----------|-------|
| F1 | Valid value commits (non-form) | Typing "alice" + Enter commits; `server-side value: alice`; no error icon. |
| F2 | Invalid value w/ custom message + no rerun | "taken" → red error state, tooltip "Username already taken. Try another one."; `server-side value:` stays empty; `Validation rerun counter` unchanged (no rerun). |
| F3 | Exception → generic error, no leak | "boom" → tooltip shows exactly "Invalid input."; "intentional validator failure" NOT shown; value not committed. |
| V4 | Spinner during in-flight validation | Spinner (`stTextInputSpinner`) visible during the ~1.2s round-trip on non-form commit; disappears on resolve, then commits. |
| V4b | Spinner during form-submit validation | Spinner visible while the async form-submit gate awaits the server; form submits after it passes. |
| E5 | Empty value bypasses validation | Clearing the field and pressing Enter commits empty with no error / no validation. |
| E6 | Concurrent edit cancels stale validation | Submitting "taken" (slow) then editing to "alice" mid-flight: stale rejection is ignored (no error icon, old value never committed); the edited value validates cleanly on next commit. |
| E9 | Error clears on edit; valid recovers | After a "taken" error, typing clears the error immediately; "alice" + Enter then commits. |
| F7 | Form: invalid blocks submit, valid submits | "taken" + submit → field error, `server-side form value:` empty, `submitted: False`; correcting to "alice" + submit → value committed, `submitted: True`, single rerun. |
| A8 | Error-state accessibility | Input gets `aria-invalid="true"` and `aria-describedby` pointing at a `role="alert"` node whose text matches the error message. |
| N2 | Exception detail never in DOM | Full page body contains neither "intentional validator failure" nor "Traceback" after a "boom" rejection. |

### Backend logging verification (N3)
The raising validator ("boom") logs the full traceback to the **backend** console
only:

```
ERROR streamlit.runtime.widget_validator_manager: Error while running server-side validation callable for widget
Traceback (most recent call last):
  File ".../lib/streamlit/runtime/widget_validator_manager.py", line 179, in run_validation
    raise ValueError("intentional validator failure for testing")
ValueError: intentional validator failure for testing
```

Confirmed present in `backend.log` and **absent** from the browser DOM (N2).
No unexpected errors/warnings appeared in either backend log during testing
(only the standard debug-mode `server.enableCORS=false` warning).

### Not exercised
| ID | Scenario | Reason |
|----|----------|--------|
| T-timeout | >10s callable → timeout message | Not run via E2E (would require an ~11s+ wait). Verified by code inspection: backend enforces a 10s timeout in `widget_validation_handler.py` and returns "Validation timed out. Please try again."; the client timeout is 15s (`WIDGET_VALIDATION_REQUEST_TIMEOUT_MS`), intentionally larger so the server's timeout/message wins the race. |

## Screenshots

| State | File |
|-------|------|
| Valid commit | `f1_valid_commit.png` |
| Custom-error + tooltip | `custom_error_tooltip_clear.png`, `f2_custom_error.png` |
| Exception → generic error + tooltip | `generic_error_tooltip_clear.png` |
| In-flight spinner | `v4_spinner.png` |
| Form submission blocked | `f7_form_blocked.png` |

## Issues found

None.

## Observations (non-blocking)

- The generic message for `False`, raised exceptions, and unexpected return
  types is uniformly "Invalid input." (matches spec `INVALID_TEXT_INPUT_MESSAGE`).
- The timeout path uses a distinct message ("Validation timed out. Please try
  again.") rather than the generic one — this is a reasonable, more specific UX
  choice, consistent with the implementation plan.
- Client-side regex and server-side callable validation are mutually exclusive
  per the backend parser (`_parse_text_input_validate`); the docstring documents
  the callable contract, loading indicator, security note, and the
  exception/unexpected-type/10s-timeout → generic-error + server-log behavior.
- The public docstring correctly warns that client-side regex can be bypassed
  and recommends callables for security-relevant validation.

## Recommendations

- Consider adding one E2E test for the 10s timeout path (with a short,
  temporarily-lowered timeout or a dedicated slow app) so the timeout message and
  fail-closed behavior are covered by CI, not just by unit tests. Optional /
  low priority given the cost of an 11s+ test.

## How to reproduce

```bash
# Primary app (instant validator)
make debug e2e_playwright/st_text_input.py
STREAMLIT_APP_URL=http://localhost:3001 PYTHONPATH=. \
  uv run python work-tmp/qa-perth-v6/qa_test.py

# Slow-validator app (spinner + concurrency)
make debug work-tmp/qa-perth-v6/test_app.py
STREAMLIT_APP_URL=http://localhost:3002 PYTHONPATH=. \
  uv run python work-tmp/qa-perth-v6/qa_test_slow.py
```
