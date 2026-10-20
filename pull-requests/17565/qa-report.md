# QA Report: `st.datetime_input(required=...)`

## Summary
- **Date:** 2026-10-19
- **Branch:** `feature/datetime-input-required`
- **Environment:** `make debug` (Vite dev server + backend), headless Chromium via Playwright, Node 24.18, locally regenerated `_pb2` files (protobuf not rebuilt)
- **Playwright QA scenarios:** 49 run, 48 passed, 1 failed (the documented D8 edge case), 0 blocked
- **Automated suites:**
  - Python unit tests (`lib/tests/streamlit/elements/datetime_input_test.py`): 63/63 passed
  - Frontend unit tests (`DateTimeInput/`): 225/226 passed. The 1 failure is the known pre-existing local timeout flake `Popover TimeField > calendar selection keeps popover open for time editing`.
  - E2E (`make run-e2e-test st_datetime_input_test.py`, after `make frontend-fast`): 26/26 passed on Chromium, including both new `required` tests and the light/dark snapshots (darwin snapshots are gitignored).
  - Typing (`lib/tests/streamlit/typing/datetime_input_types.py`): mypy and ty both clean.
  - Python API / AppTest checks: passed (see "Python-level checks").

## Overall status
**PASS.** No high- or medium-severity issues. Every behavior in the brief works as described and matches `st.date_input` (#17165) where the two can be compared. The only failing scenario is the D8 Enter edge case already listed in the implementation notes. The other findings are low severity: three are pre-existing, and the rest are also present in `st.date_input`.

## Issues found (ranked by severity)

### Issue 1 (Low, known risk D8): first Enter after an inline date + popover time does not submit the form
> **Update:** fixed after this QA run. Enter-to-submit now gates on the commit result (see D8 in `implementation-notes.md`).

- **Test ID:** D8
- **Description:** In a form, while the required error is showing, the user completes the value by typing the date inline and the time in the popover TimeField, then presses Enter in the inline field. The first Enter commits the value and clears the error but does not submit. A second Enter is needed. Without a prior required error, a single Enter submits.
- **Cause (from notes and code):** neither half reports `onEdit` (the inline field is incomplete, and a popover time with no date is a display buffer), so `hasRequiredError` is still true. The Enter handler then checks the stale `error` (`if (valid && !error) formSubmit?.()`).
- **Steps to reproduce:**
  1. Form with `st.datetime_input("A", value=None, required=True)` plus another filled required field, `enter_to_submit=True` (default).
  2. Click the submit button while A is empty: `This field is required.` appears.
  3. Type `2025/12/24` into A's date segments (the popover opens) and type `12:30` into the popover "Time" field.
  4. Click an inline date segment and press Enter.
- **Expected:** the form submits.
- **Actual:** the field commits `2025/12/24, 12:30` and the error clears, but nothing is submitted. A second Enter submits `2025-12-24 12:30:00`.
- **Note:** this path is narrow and recoverable. Optional fix: base the Enter-to-submit guard on the result of the commit rather than on the `error` prop from the render before it (the stale prop can also be the range error).

### Issue 2 (Low, pre-existing, not specific to `required`): Enter inside the popover TimeField does nothing
- **Test ID:** D8 investigation
- **Description:** With focus in the popover "Time" field, Enter neither commits nor submits. The Enter commit lives in the inline wrapper's capture-phase `onKeyDown`, and the popover renders in a `FloatingPortal` outside that wrapper. `handlePopoverTimeKeyDown` only snaps to `step`.
- **Steps to reproduce:** in a form, type a date inline, click the popover hour segment, type `1230`, press Enter (twice).
- **Expected:** Enter commits (and submits with `enter_to_submit`), as it does from the inline field.
- **Actual:** no commit, no submit, no rerun; focus stays in the popover minute segment.
- **Note:** this diff does not touch that code path. It is reported because it makes the D8 flow more confusing.

### Issue 3 (Low, same in `st.date_input`, design consequence): turning `required` off after a blocked clear leaves an "empty-looking" field that an unedited blur then commits
- **Test IDs:** F18/F20/F21, T-blur
- **Description:** A keyed required field is committed, then cleared (blocked, error shown, display empty, app value kept). When the app toggles `required=False`, the error clears as specified and the value is kept, but the field still shows empty placeholders while the app holds `2025-11-19 10:15:00`. A later focus and blur with no edit then commits `None` (the app reruns and the value becomes `None`).
- **Steps to reproduce:**
  1. `req = st.toggle("Make required", True)` and `st.datetime_input("X", value=None, key="x", required=req)`.
  2. Type a value and commit it, then clear all segments and press Escape (error shown).
  3. Turn the toggle off: the error disappears, the field still looks empty, and the app value is the old datetime.
  4. Click into the field and click outside without typing: the app reruns with `None`.
- **Expected (arguably):** either repaint the held value when the error clears, or keep the empty edit as the user's intent. The spec only requires that leftover chrome clears.
- **Actual:** the display and the app value disagree until the next interaction.
- **Parity:** `st.date_input(required=...)` behaves identically, so a fix (if any) belongs to both.

### Issue 4 (Low, pre-existing, documented): range error flashes while backspacing the year
- **Test ID:** probe7
- **Description:** Backspacing a filled year passes through `202`, `20`, `2`. These are complete but out-of-range years under the default 2015–2035 bounds, so `Error: Date and time set outside allowed range…` appears mid-clear and disappears once the segment is empty. This happens with or without `required` and is listed in the implementation notes as unrelated.

### Issue 5 (Low, sibling gap in `st.date_input`, not in this feature)
- **Test ID:** probe6
- **Description:** After `st.session_state[key] = None` on a required widget with a non-empty default:
  - `st.datetime_input`: typing and then fully clearing shows `This field is required.` (spec: "the error appears on the next user commit"). The backend already sends an empty `default` when session state is `None` (`default_value_for_proto`), so `allowEmptyCommit` is true.
  - `st.date_input`: the same flow reverts silently with no required error outside a form, because its proto `default` stays non-empty.
- **Note:** the datetime behavior is the spec-aligned one. Recorded only as a parity divergence for a possible `st.date_input` follow-up.

### Issue 6 (Cosmetic, shared `WidgetLabel`): marker and help icon touch at narrow widths
- **Test ID:** V3
- **Description:** With `help=` and `width=250`, the label wraps and `(required)` sits flush against the help icon (`(required)?`, no gap). `st.date_input` renders identically, so this is not specific to datetime.

## Test results

### Passed tests
| ID | Scenario | Notes |
|----|----------|-------|
| F1 | Initial render | `(required)` marker (`stWidgetLabelRequired`, `aria-hidden`), `aria-required="true"` on `stDateTimeInputField` and the segment group, no error. The optional widget has neither. |
| F2 | Unedited focus + blur | No error and no rerun for outside click, Escape, Tab-through and Enter. |
| F3/F4/F6 | Commit, then blocked clear (Escape), then recommit | Blocked clear: no rerun, value kept, field empty with `This field is required.` (role=alert), segment `aria-invalid="true"`, `aria-describedby` points at the alert id. Recommit clears the error and reruns once. |
| F5 | Blocked clear via Tab-out, outside click, Enter | Same as F4 for each exit path. |
| F7 | Non-empty default fully cleared | Reverts to `2025/01/01 10:00`, no error, no rerun. Matches `st.date_input`. |
| F8 / F8b | Clear X | Hidden for required `value=None`. The optional widget still shows X, and both X and keyboard clear commit `None`. |
| F9/F10 | Form submit while empty | Both required fields show the error, no rerun, `submitted` stays False. |
| F11 | Empty blur inside a form | Stages without error; submit then errors. |
| F12 | Enter-to-submit while empty | Aborts, with errors on both failing fields. |
| F13 / F13b / F-click | Enter or click submit with a typed, uncommitted value | Submits that value in one action, including right after a failed submit. |
| F14/F15 | Partial submit failure, then success | Only the failing field errors; other values (text + datetime) are kept and `clear_on_submit` does not run. The successful submit clears all fields; an immediate resubmit is blocked again. |
| F16 / F16b / F16c | Type, clear, then submit via Escape+button, button directly, or Enter | Blocked on the cleared field only. |
| F23 / F23b | Incomplete (date only) in a form | Closes without error (display keeps the inline draft); submit fails while committed value is `None`. |
| F2-form | Form, non-empty default cleared, then submit | Reverts and submits the default (`2025-06-01 12:00:00`). |
| F17a / F17b | `on_change="ignore"` | A blocked empty never replaces the held value, flushed or unflushed; the next rerun returns the typed value. |
| F18/F20/F21 | Toggle `required` | Keyed: error clears, value kept, marker removed. Unkeyed: remounts to `None`. Matches `st.date_input`. (See Issue 3.) |
| F19/F29 | `session_state` fill / programmatic `None` | Fill clears the error and repaints, including a same-value fill (D6 resync). Programmatic `None` shows no error; a later unedited blur shows none either. |
| F19b | Type one digit, delete it, Escape | No error (value never changed). Same in `st.date_input`. |
| F22 / F22b | Incomplete outside a form | Date-only on an empty field: no error, no rerun. Clearing one segment of a value reverts. After a blocked clear, a date-only edit reverts to the last accepted value without error. |
| F24 / F-cal | Calendar pick | Commits the date with time `00:00` (pre-existing behavior); in a form the pick clears a leftover required error. |
| F24b / D2 | Popover TimeField | No `aria-required` on the popover time group; a popover-only time on an empty field gives no value, no error, no rerun. |
| F25 | Paste after the required error | Commits and clears the error. |
| F26 | Range vs required | The live range copy shows on an empty field and also replaces a leftover required error (not hidden behind it). Escape reverts an out-of-range value. |
| F27 | Fragment | A blocked clear does not rerun the fragment or the app. |
| F28 / F28b | `bind="query-params"` | A blocked clear leaves the URL (`?qp=2025-11-19T10%3A15`) unchanged; loading `?qp=` yields `None` without error. |
| E1–E3 | Labels | Disabled shows the marker and no X. Hidden/collapsed labels: no marker, `aria-required` kept. Empty label `""`: only `(required)` visible. |
| SB | Sidebar | Blocked clear works. |
| D5 | Unrelated rerun after a blocked clear | Field stays empty with the error (no snap-back). Matches `st.date_input`. |
| D-retype / D-reblur | Retype the same value / refocus after a blocked clear | Retyping the same value clears the error (no extra rerun); refocus + blur keeps the error, no rerun. |
| D6-every | Session state assigned every rerun | After a blocked clear, an unrelated rerun repaints the assigned value and clears the error. |
| T-blur | Toggle off, then unedited blur | Commits `None` (Issue 3; matches `st.date_input`). |
| V2 / V4 | Error chrome (light/dark) | Identical copy, red field, error icon and tooltip, same as `st.date_input`. |
| V3 | Mobile 390px | Renders fine. |

### Failed tests
| ID | Scenario | Issue |
|----|----------|-------|
| D8 | Required error + inline date + popover time + one Enter | Needs a second Enter to submit (Issue 1) |

### Blocked tests
None. Firefox and WebKit were not exercised manually; CI E2E covers them.

## Python-level checks
- `required` is `KEYWORD_ONLY`, default `False`, placed after `disabled` (matches `st.date_input`). Too many positional arguments raise `TypeError` as before.
- Two unkeyed `st.datetime_input("Same", value=None, ...)` calls that differ only in `required` do not raise `DuplicateWidgetID`, so `required` is part of unkeyed identity.
- AppTest: `at.datetime_input[i].required` reflects the flag; `proto.required` is set. AppTest can still set `None` on a required `value=None` widget. Setting `None` on a non-empty default falls back to the default, which is pre-existing serde behavior.
- Docstring: the `required` section is word-for-word the same as `st.date_input` apart from the datetime default sentence and the removed range-mode text. It includes the client-side bypass note.
- Embedded skill docs (`performance.md`, `session-state.md`) list `st.datetime_input` correctly.

## Recommendations
1. (Optional, Issue 1) Base Enter-to-submit on the commit result instead of the `error` prop from the previous render, or call `onEdit` when `completeFromVisibleParts` builds a value. Either removes the double Enter. If left as is, keep it in the PR's "known limitations".
2. (Follow-up, Issues 3 and 5) Decide, for both date widgets, what the field should show when the required error clears without a new value (toggle off). Consider aligning `st.date_input`'s proto `default` with datetime's `session_state is None` handling.
3. (Follow-up, Issue 2) Handle Enter inside the popover TimeField, independent of `required`.
4. Generate the Linux snapshots in CI and pull them with `make update-snapshots`, as listed in the notes.

## Notes
- Several harmless log lines showed up. `Cannot send rerun backMessage when disconnected` appears when a Playwright context closes while a field still has focus. A `flushSync` warning coincided with the HMR burst from `make frontend-fast`. The React Aria "no visible label" warning comes from the empty-label test widget and is pre-existing. None are related to the feature.
- The non-empty-default revert-without-error behavior (F7) follows `st.date_input`. The brief's "field shows This field is required." applies to empty-default fields only.
