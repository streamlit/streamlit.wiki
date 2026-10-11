# QA Report: st.time_input required

## Summary

- **Date:** 2026-10-12
- **Branch:** `feature/add-required-to-time-input`
- **Change set:** uncommitted working tree (`git log origin/develop..HEAD` is empty)
- **App:** `work-tmp/qa-add-required-to-time-input/test_app.py` via `make debug` at `http://localhost:3001`
- **Session logs:** `work-tmp/debug/20261012-003217-test_app.py-44773/`
- **Total tests:** 14
- **Passed:** 14
- **Failed:** 0
- **Blocked:** 0

## Overall status

PASS

No product bugs found. Each case was exercised by clicking, typing, or blurring against the debug app. Assertions checked the alert text, run counter, session values, clear button, and accessibility attributes. Screenshots are evidence, not the only check.

## Test results

### Passed tests

| ID | Scenario | Notes |
|----|----------|-------|
| F1 | Empty required fields in a form with `clear_on_submit=True`, then fill and submit | Submit on two empty fields showed `This field is required.` on both. No rerun (`QA_RUNS` unchanged). Submit stayed enabled. Callback count stayed 0. A checked checkbox stayed checked. After filling only the start field (`09:30`), submit kept that time on screen, errored only the end field, and still did not rerun. Filling the end field (`10:15`) and submitting reran once: `form submitted: True`, `form start: 09:30:00`, `form end: 10:15:00`, callback count 1. |
| F2 | Outside a form, empty required field | Initial empty: placeholders `HH:mm`, no error. Focus then blur: no error, no rerun, value stayed `None`. Typed `07:00` (one rerun). Clear button count stayed 0. Backspace on both segments, then click outside: field stayed empty, alert appeared, no rerun, Python value stayed `07:00:00`. |
| F3 | `00:00` after a required error | After a blocked clear of `01:15`, typing `00:00` reran once, stored `00:00:00`, and removed the error chrome. |
| F4 | Label marker and `aria-required` | Visible label and an empty label string both show `(required)` as the marker. The empty label's only visible label text is `(required)`. Hidden and collapsed labels omit the marker and still set `aria-required="true"` on the group. `required=False` has no marker and no `aria-required`. |
| F5 | `required=True` without `value=None` | Widget value and segments matched the script's current minute (`00:35:00` on the passing run). No error. No clear button. |
| F6 | `on_change="ignore"` plus required | Typed `11:22` with no rerun (server still `None`), then a read button flushed `11:22:00`. Typed `16:45` with no rerun (server still `11:22:00`). Backspace-clear and blur showed the error, did not rerun, and left the server value at `11:22:00`. The next read returned `16:45:00`, not `None` and not `11:22:00`. Clear button stayed hidden. |
| F7 | `disabled=True` and `required=True` | No exception. Value is `None`. Segments are disabled. Marker and `aria-required` remain. No error on first paint. `Page still works` reran the app. Content after the widget rendered. |
| E1 | Error hidden during Backspace | After both segments were cleared and before blur, the alert was absent and the run counter did not change. |
| E2 | Later rerun does not snap the display back | With the standalone field empty and showing the error, `Probe rerun` reran once. Segments stayed `HH:mm`, the error stayed, and Python stayed `07:00:00`. |
| E3 | In-form blur does not show the error yet | Typed `12:00`, cleared it, and blurred inside the form. No alert and no rerun. Submit then showed the error and still did not rerun. |
| E4 | `required=False` can still clear | After `06:30`, the Clear time button was visible. Clicking it committed `None` and did not show a required error. |
| E5 | Disabled required field inside a form | Submit showed the error, did not rerun, and left the submit button enabled. `Page still works` still reran afterward (`alive clicks: 1` to `alive clicks: 2`). |
| E6 | Enter after Backspace | After committing `04:15`, clearing both segments and pressing Enter showed the error, did not rerun, and kept `04:15:00`. |
| V1 | Error chrome | Alert text is exactly `This field is required.` with no `Error:` prefix. The group has `aria-invalid="true"` and `aria-describedby` pointing at that alert. The error icon is visible. Hovering it shows a tooltip whose text is `This field is required.` |

### Failed tests

None.

### Blocked tests

None.

## Issues found

No product bugs.

The first F1 attempt timed out while Playwright tried to `check()` the checkbox input. The React Aria label and the sticky app header sat on top of the input, so the click never reached the control. The retest clicked the visible label. That failure is in `F1_failure.png` and is not a Streamlit bug. The passing form evidence is `tooltip_hover.png` and `f1_both_errors.png`.

## Recommendations

None for this change. The required behavior for `st.time_input` matched the time-input parts of the spec in the browser.

## Notes

- Return-type narrowing was not exercised here. The public signature still returns `datetime.time` when a time is provided and `datetime.time | None` when `value=None`, including `required=True`. That is a typing contract, not a browser behavior.
- `st.time_input("", required=True)` logs the existing empty-label accessibility warning. The widget still renders, and `(required)` is the visible label. No traceback and no frontend uncaught error showed up in the debug logs.
- `00:00` is treated as a real time. The required check did not treat it as empty.
- A time input that starts at `"now"` or at a concrete time still cannot be emptied with Backspace, with or without `required`. The empty-commit tests used `value=None`, which is the path that allows keyboard clearing.
- Screenshots: `f2_error.png`, `e2_after_rerun.png`, `f3_midnight.png`, `f6_error_before_read.png`, `f6_after_read.png`, `f1_both_errors.png`, `e5_disabled_form_error.png`, `tooltip_hover.png`, `initial.png`, `final.png`.
