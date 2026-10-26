# QA Report: `required` on `st.selectbox`

## Summary
- **Date:** 2026-10-26
- **Branch:** `feature/selectbox-required` (changes on top of `ee8fd5867a`)
- **Scenarios:** 46 (43 Playwright scenarios + mobile, AppTest, and a11y probes)
- **Runs:** Chromium light, Chromium dark, Firefox light, and WebKit light (full suite each), plus race probes on all 3 engines and a mobile run (WebKit, iPhone 13).
- **Passed:** 46 / 46. One WebKit failure (F8b) was a page-load timeout while two browsers ran in parallel. It passes when run alone.
- **Failed:** 0 functional failures
- **Blocked:** 0
- **Other checks:**
  - `pytest` selectbox, agent snapshot, and agent-spec coverage tests: 642 passed.
  - `vitest` widgets/Selectbox and shared/Dropdown: 106 passed.
  - `make run-e2e-test e2e_playwright/st_selectbox_test.py` after a fresh `make frontend-fast`: 40 passed.

## Overall status
**PASS.** No functional bugs found. All the requested behavior matches the brief and spec, and the visuals match `st.text_input`, `st.number_input`, and `st.time_input`. The findings below are low-severity follow-ups, product questions, and one CI step.

Artifacts (kept locally in `work-tmp/qa/`, not uploaded): this holds `test-plan.md`, `test_app.py` (`?only=<section>`), `qa_test.py`, the probes, the run logs, and screenshots under `shots/`. Screenshots are named `<engine>-<scheme>-<name>.png`.

## Issues found

### Issue 1: A whitespace-only new option counts as a valid required value
- **Severity:** Low (product question; the implementation plan already flags it)
- **Test ID:** E9 (all 4 runs)
- **Steps:** `st.selectbox("WS", opts, index=None, required=True, accept_new_options=True)`. Type three spaces. An `Add:` row appears. Press Enter.
- **Expected:** Up to product. The spec says selectbox is empty only when `None`. Text widgets treat whitespace-only as empty.
- **Actual:** `"   "` is committed and passes the required check, including inside a form. The text widgets do not accept this.
- **Suggestion:** Make a product call. Either strip whitespace for new options when `required=True` (or always), or document that only `None` is empty.

### Issue 2: Forms that can never be submitted (`disabled` or `options=[]`)
- **Severity:** Low (the spec defers this; behavior matches the other required widgets)
- **Test IDs:** E7, E7b, E8
- **Steps:** In a form, add `st.selectbox(..., index=None, required=True, disabled=True)` or `st.selectbox("x", [], required=True)`. Click submit.
- **Actual:** The submit is blocked every time. The disabled field shows the red error chrome, but the user cannot fix it. `st.text_input` and `st.number_input` behave the same way when disabled and required (E7b). Screenshots: `chromium-light-e7_disabled_error.png`, `chromium-light-e7b_ref.png`, `chromium-light-e8_noopt.png`.
- **Suggestion:** Follow-up for all widgets: a docstring caveat, or a dev-mode warning for `disabled + required + empty default` and for `required` with no options.

### Issue 3 (cosmetic): The error icon sits slightly closer to the clipped text than in other widgets
- **Severity:** Very low
- **Test IDs:** V5, V5b
- **Details:** Narrow field (`width=200`) with a long placeholder, measured in all engines:

  | Widget | Gap between the input box and the error icon | Gap between the visible text and the icon (incl. 8px input padding) |
  |---|---|---|
  | selectbox | 0px | 8px |
  | `st.text_input` | 6px | 14px |
  | `st.number_input` | 4px | 12px |

  The implementation plan proposed `paddingLeft: theme.spacing.twoXS` on `StyledErrorIcon`, but it is not in the diff. At normal width it looks fine (`light-zoom-v_sb.png`). At narrow width the placeholder clips close to the icon (`light-zoom-v_narrow.png` vs `light-zoom-v_narrow_ti.png`).

### Issue 4 (process): Linux snapshots for the new e2e tests are missing
- **Severity:** Process
- **Details:** `st_selectbox-required_marker` and `st_selectbox-required_error` have no files in `e2e_playwright/__snapshots__/linux/st_selectbox_test/`. Local runs pass only because of local darwin baselines. Add the `update-snapshots` label on the PR.

## Test results

### Passed tests
| ID | Scenario | Evidence / notes |
|----|----------|------------------|
| F1 | `required=True` with the default index | Starts on `alpha`. Shows the marker and `aria-required="true"`. No X, no `aria-invalid`. |
| F2 | `index=None` + required outside a form | Empty with the placeholder "Choose an option". Returns `None`. Focus + Tab shows no error and causes no rerun. |
| F2b | Outside a form, the selection cannot be cleared | No X after selecting. Escape (dropdown closed or open), select-all + Backspace + Tab: value kept, run count unchanged (1 rerun total). Select-all + Delete + Enter commits the first option, never `None` (existing Enter behavior). |
| F11 | Non-required `index=None` (regression) | X shown. Escape and X both clear to `None`. No marker, no `aria-required`. |
| E12 | Visible empty label | The label shows only `(required)`. `aria-label=""` was already empty before this change, and Streamlit already warns about empty labels. |
| E13 | `hidden` / `collapsed` label | No visible marker. `aria-required="true"`. |
| V1 | Marker style vs `st.text_input` | Color, font-size, weight, margin, and line-height are identical. Works with `help`. |
| F9 | `accept_new_options` + required | A custom value ("purple") survives Escape (closed, open, and while filtering) and Backspace + blur. No rerun. Can be replaced by a listed option. |
| F9b | `filter_mode=None` + required | Backspace and Escape do not clear. No X. |
| F3 | Empty form submit is blocked | No rerun. Errors on both selectboxes and the required `st.text_input`; none on the optional or pre-filled fields. Submit button stays enabled. `aria-invalid="true"`, and `aria-describedby` points to a 1x1 `role="alert"` with "This field is required.". Tooltip text matches. Height unchanged (68 -> 68px). Focus stays on the submit button. |
| V3 | Error border while focused or open | Stays `rgb(158,48,59)`, same as `st.text_input`. Dark: `rgb(242,145,154)`. |
| E14 | Typed but uncommitted filter text, then submit | Still blocked. The input resets to "" on blur. |
| F5 | Selecting one field clears only that error | City error stays. Submit still blocked. No rerun from selections inside the form. |
| F6 | All fields filled | Exactly 1 rerun with `('Germany','Berlin','Ann',None,'d1')`. `clear_on_submit` resets the fields with no stale error, also checked 500ms later. |
| F7 | Submit again after the reset | Blocked again with errors. |
| F8 | Enter-to-submit from an `st.text_input` | Blocked with the selectbox error. Goes through once filled. |
| F8b | Enter in the empty selectbox with the dropdown closed | No submit, no error, no value. |
| E1/E2 | `st.session_state` fill and empty | A fill clears the error. Setting `None` programmatically does not bring it back, even after another rerun. The next submit shows it again. |
| E4 | Rerun from another widget while the error shows | Error stays (field still required and empty). |
| E3 / E3b | Keyed `required` True -> False -> True | The error and marker go away. A non-required empty submit goes through. Turning `required` back on does not bring the error back. The validator works again on the next submit. |
| E5/E6 | Widget identity | Unkeyed: remounts and resets to `alpha`. Keyed: keeps `gamma` (AppTest confirms the id changes only without a key). |
| E10 | `on_change="ignore"` | Selecting causes no rerun. No X. Escape does nothing. The value applies on the next rerun. |
| E11 | `bind="query-params"` | `?qpreq=gamma` seeds the value. Selecting writes `qpreq=beta`. Escape leaves the URL alone. `?qpreq=` gives an empty field. An invalid value is dropped (existing behavior). |
| E7 / E7b / E8 | `disabled` / no options | No exception. See Issue 2. |
| E15 | Two forms | A required field in form A does not block form B. A's error survives B's rerun. |
| E16 | Conditional unmount | Once the selectbox unmounts it no longer blocks the submit (its validator is removed). On remount there is no stale error, and it blocks again. |
| E17 | In-form `accept_new_options` + `bind` | A new option ("zzz") clears the error. The URL takes `c_qp=beta` on selection, before submit. That is the documented spec caveat. The submit goes through once the text field is filled. |
| V8a/b/c | Sidebar, fragment, dialog | All blocked with errors and tooltips. The fragment submit reruns only the fragment (full-app run count unchanged). The dialog submit closes the dialog with `beta`. |
| I3 | Escape in a dialog | Closes the dialog for both required and non-required valued selectboxes. This code path is unchanged by the diff, so it is existing behavior. |
| V2 | Error chrome vs other widgets | Border, background, icon color, size (16px), centering, and field height (40px) are identical across selectbox, `st.text_input`, `st.number_input`, and `st.time_input`, in light and dark. The icon sits right before the chevron. |
| V5/V5b | Narrow width | No overlap. See Issue 3 for spacing. |
| V6 | Columns form | Error only in its own form. |
| V9 | Tooltip | Same text and color as `st.text_input`. |
| R1/R2 | Race: select then submit immediately (click, or Enter from a text input) | 5/5 per engine in Chromium, Firefox, and WebKit. The submit always went through and no false error appeared, so the validator never read a stale value. |
| I5 | Attributes / UX | No native `required` attribute on the input. Clicking the error icon neither focuses nor opens the field, same as `st.text_input`. The error stays while the user types a filter; `st.text_input` hides its error while typing. That is a deliberate choice in the plan (decision 5). |
| M1 | Mobile (WebKit, iPhone 13) | The `readonly` input path works: blocked, tap-select clears the error, no X, then the submit goes through. `mobile-form-error.png` |
| P1 | AppTest / Python | `at.selectbox(...).required` is `True`. AppTest can still set `None` (check runs only in the browser, as documented). The parameter is keyword-only and comes right after `disabled`. |
| I4 | Logs | The backend log has no exceptions except one from a typo in my own QA app (`filter_mode="none"`, fixed). Console noise is only the known "Cannot send rerun backMessage" and the React Aria visible-label warning. That warning appears only in sections with an `st.text_input`; sections with only selectboxes have zero. |

### Failed tests
None.

### Blocked tests
None.

## Shared limitations (not regressions, same as `st.text_input`)
- A second failed submit does not announce the error again: the `role="alert"` node is reused and its text does not change. A MutationObserver saw no change for either widget.
- The error tooltip appears only on hover, so touch and keyboard users cannot open it. Screen readers get the hidden alert.
- `required=None` or `required="yes"` raises an unclear `TypeError` ("'NoneType' object cannot be interpreted as an integer"). `st.text_input` does the same.

## Recommendations
1. Make a product decision on whitespace-only new options (Issue 1).
2. Optionally add `paddingLeft: theme.spacing.twoXS` to `StyledErrorIcon` to match the `st.text_input` spacing (Issue 3).
3. Add the `update-snapshots` label on the PR (Issue 4).
4. Consider a cross-widget follow-up for forms that can never be submitted (Issue 2).

## Notes
- The implementer's earlier `work-tmp/e2e-selectbox.log` (20:44) showed a failure in `test_handles_callback_on_change_correctly` (dropdown not visible). After rebuilding with the current sources, all 40 e2e tests pass. That failure was likely a flake or a stale build.
- No product code was changed and nothing was committed. The debug server was stopped and ports 3001 and 8501 are free.
