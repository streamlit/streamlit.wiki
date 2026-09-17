# QA Report: Callable autocomplete for `st.text_input`

## Summary

- **Date:** 2026-09-17
- **Branch:** `feature/text-input-suggestions`
- **App URL:** `http://localhost:3003` (`make debug work-tmp/qa-text-input-suggestions/test_app.py`)
- **Debug session:** `work-tmp/debug/20260917-161045-test_app.py-41530/`
- **Total tests:** 26
- **Passed:** 23
- **Failed:** 3
- **Blocked:** 0

## Overall status

**FAIL** — core typeahead/commit behavior works, but two P1 defects make the dropdown unreliable and leave `Esc` trapped after the list closes inside `st.dialog`. No P0.

## What was tested

Playwright against a live `make debug` server, exercising the feature as a user would (click, type, arrow keys, Enter, Tab, hover, click suggestions, forms, fragments, dialogs). Sources: product/tech specs, implementation plan, spec divergences, `st.text_input` docstring, and `e2e_playwright/st_text_input_suggestions*`.

Artifacts: `work-tmp/qa-text-input-suggestions/` (plan, app, runner, screenshots, `results.json`).

## Test results

### Passed tests

| ID | Scenario | Notes |
|----|----------|-------|
| F1 | Type + debounce, no script rerun | List absent ~180ms after focus; present after ~300ms. Typing `"ap"` filters to apple/apricot without incrementing `run count`. |
| F2 | Empty results | `"zzz"` closes the list; no "No results" row; `role="status"` has "No suggestions". |
| F3 | Keyboard ArrowDown + Enter | Open list has nothing armed; ArrowDown sets `data-focused` + `aria-activedescendant`; Enter commits `apple` once. |
| F4 | Mouse click | Clicking `apricot` commits that value. |
| F5 | Tab when armed | ArrowDown then Tab fills `apple` and moves focus to the next field. |
| F6 | Free text | `"custom-xyz"` + Enter commits the unlisted value. |
| F7 | String `autocomplete="email"` | Native token `email`; not a combobox; no Streamlit dropdown. |
| F8 | Empty-focus defaults | Source returning defaults for `""` opens apple/banana on focus. |
| F9 | Autofill suppression | Callable field `autocomplete="st-suggestions"`. |
| F10 | `on_change="ignore"` | Select fills the input, `run count` unchanged, script sees the value only after another widget rerun. |
| E1 | Hover does not arm | After a correctly positioned list, hovering apple leaves `aria-activedescendant` unset; Enter commits typed `"ap"`, not `"apple"`. Initial runner failure was an over-strict `data-hovered` assertion. |
| E2 | Enter with nothing armed | Open list + Enter commits typed `"ap"`. |
| E3 | Esc closes list, not dialog | First Esc hides suggestions; `st.dialog` stays open. (See Issue 2 for the next Esc.) |
| E4 | Form select does not submit | Click fills the field; `form submitted: False` until Submit; then value is `apple`. |
| E5 | Fragment isolation | Selecting `banana` updates fragment markdown; page `body token` and `run count` stay at the initial full-run values. |
| E6 | `live=True` one extra commit | Clicking apple went `run_count` 2→3 with no follow-up rerun 800ms later. |
| E7 | `max_chars=5` | `apricot`/`avocado` absent (not truncated to `apric`/`avoca`); `apple` kept. |
| E8 | Disabled | Field disabled; no list. |
| E9 | Failing source | No exception UI; no dropdown; free text `"still works"` still commits. |
| E10 | `type="password"` + callable | `StreamlitIncompatibleParametersError`: `autocomplete=<callable>` and `type='password'` cannot be used together. |
| E11 | Blur closes list | Clicking the header hides the dropdown. |
| E12 | Busy spinner | Slow source: `aria-busy`, `stTextInputSuggestionsSpinner`, and "Loading suggestions" all observed. |
| I1 | Combobox ARIA | `role="combobox"`, `aria-autocomplete="list"`, `aria-expanded="true"` while open. |
| I2 | Empty-completion announcement | "No suggestions" on empty/failing lookups. |
| I3 | Loading announcement | "Loading suggestions" during the slow lookup. |
| I4 | Cmd+A | With the list open, Mod+A selects the typed text. |

### Failed tests

| ID | Scenario | Issue | Screenshot |
|----|----------|-------|------------|
| V1 | Dropdown anchored to the field | Intermittent: list renders at the viewport origin (~69×82px) instead of under the input. 1/5 fresh loads in a positioning loop. | `work-tmp/qa-text-input-suggestions/pos_run_0.png` |
| V3 | Hover highlight without arming | Hover does not set `data-hovered`; the highlight pill never appears (styles key off `[data-hovered]` only, unlike selectbox `:hover`). Arming contract still holds (E1). | `work-tmp/qa-text-input-suggestions/e1_aligned_hover.png` |
| E3b | Next Esc after the list closes | While the field stays focused, a second Esc does not dismiss `st.dialog` because suggestion items stay mounted and the capture-phase handler still swallows Escape. | `work-tmp/qa-text-input-suggestions/e3_dialog_still_open.png` |

### Blocked tests

None of the requested scenarios were blocked. IME composition and mobile keyboard behavior were out of this Playwright desktop pass (see Gaps).

## Issues found

### Issue 1: Suggestion list sometimes pins to the viewport origin

- **Severity:** P1
- **Test ID:** V1
- **Description:** The popover is `position: fixed` with CSS `top/left: 0 !important` and relies on Floating UI `transform: translate(x,y)` plus `matchTriggerWidth`. When the transform is identity, the list is a ~69px-wide box in the top-left corner instead of matching the field (~704px, directly below). Reproduced on 1/5 cold loads (`click` + `fill("ap")` + wait until visible). Happy-path screenshots from the main suite (`v1_open_dropdown.png`, `f1_dropdown_ap.png`) show the anchored placement, so this is a race, not a 100% miss.
- **Steps to reproduce:**
  1. Load an app with `st.text_input(..., autocomplete=suggest_fn)`.
  2. Click the field and type a matching prefix before any previous list has been positioned.
  3. Observe whether the list appears under the field or in the top-left of the viewport.
- **Expected:** Popover anchored below the input, width matched to the trigger (product spec Design / tech spec §6).
- **Actual:** Intermittently `getBoundingClientRect()` is `{x:0,y:0,w:69}`; computed `transform` is `matrix(1,0,0,1,0,0)`.
- **Screenshot:** `work-tmp/qa-text-input-suggestions/pos_run_0.png` (bad) vs `pos_run_1.png` (good).
- **Likely cause:** Autocomplete popover reuses selectbox CSS that pins `top/left: 0 !important` for RAC Popover, while this list is a portaled `div`. Floating UI `open` starts false (`display: none`) and `autoUpdate` can miss the first real layout. Existing e2e only asserts visibility, so it would not catch a 69px overlay at (0,0).

### Issue 2: After Esc closes the list, Esc still does not dismiss `st.dialog`

- **Severity:** P1
- **Test ID:** E3b
- **Description:** The required contract is met: the first Esc closes the list and does **not** dismiss the dialog. After that, with the field still focused, a second Esc is also swallowed. The popover stays in the DOM (`hidden`, `count=1`) with items still loaded, and the capture-phase handler treats `listAvailable` as true whenever `items.length > 0`. Blurring the field (click the dialog heading) restores normal Esc-to-dismiss. Esc before the list appears also dismisses the dialog.
- **Steps to reproduce:**
  1. Open the suggestions dialog and type `"ap"` until the list is visible.
  2. Press Esc → list gone, dialog still open (correct).
  3. Press Esc again without clicking away → dialog stays open (incorrect).
- **Expected:** Esc closes only the topmost overlay. Once the list is gone, the next Esc should dismiss the dialog (same as a dialog whose list never opened).
- **Actual:** Dialog remains; Close/X still works.
- **Screenshot:** `work-tmp/qa-text-input-suggestions/e3_dialog_still_open.png`

### Issue 3: Hover does not visually highlight a row

- **Severity:** P2
- **Test ID:** V3
- **Description:** Product spec: hovering highlights visually via `[data-hovered]` but does not arm. On an aligned list, moving the pointer over apple leaves `data-hovered` unset and no highlight pill. Enter still commits `"ap"` (E1 pass). Selectbox item styles also use `&:hover`; autocomplete `dropdownStyles` only use `[data-hovered]` / `[data-focused]`. `hoverProps` are spread before `optionProps`, so react-aria option handlers can overwrite `useHover`.
- **Steps to reproduce:** Open a positioned list, move the pointer over a row, look for the rounded highlight pill.
- **Expected:** Hovered row looks highlighted; it is not armed.
- **Actual:** No highlight; not armed (arming is correct).
- **Screenshot:** `work-tmp/qa-text-input-suggestions/e1_aligned_hover.png`

## Gaps vs spec

| Spec item | QA result |
|-----------|-----------|
| 300ms debounce, independent of `live` | Covered (F1, E6). |
| Fetch on focus, including empty text | Covered (F8; empty `startswith("")` sources return all fruits — app-level, not a Streamlit bug). |
| IME: no request while composing | **Not tested** (desktop Playwright). Relies on unit tests. |
| Empty results close list; no "No results" | Covered (F2). |
| No chevron | Covered (no `stSelectbox` chrome). |
| Hover does not arm; only ↑/↓ arms; pointer = click | Arming covered (E1, F3, F4). Visual hover highlight missing (Issue 3). |
| Selection commits once (not synthetic Enter) | Covered for click, Enter, Tab, live, form, ignore. |
| Esc closes list only, must not dismiss dialog | First Esc covered (E3). Follow-up Esc trapped (Issue 2). |
| Fail closed, no user-facing error | Covered (E9). **Server-side warning was not observed** in `backend.log` despite `_LOGGER.warning` in the handler (debug log is otherwise noisy at DEBUG). |
| `type="password"` + callable raises | Covered (E10). |
| `disabled` / `max_chars` drop-not-shorten | Covered (E8, E7). |
| Busy spinner + a11y status | Covered (E12, I2, I3). |
| Browser autofill suppressed with `st-suggestions` | Covered (F9). |
| Dropdown placement/sizing like selectbox | **Flaky** (Issue 1). |
| No virtualizer (accepted divergence, cap 50) | Not stressed with 50 items in this pass. |
| Mobile: do not apply selectbox `inputReadOnly` | **Not tested**. |
| String/None autocomplete unchanged | String covered (F7). `None`/type-default token not separately asserted. |

## Recommendations

1. **Fix positioning (P1) before merge.** Ensure the floating reference is set before the first open, and/or do not apply RAC `top/left: 0 !important` on a non-RAC popover. Add an e2e (or QA) assertion that the list’s box is near the input (`width` ≈ trigger, `y` below the field), not merely `to_be_visible()`.
2. **Clear suggestions (or `listAvailable`) on Esc** so a later Esc can reach `st.dialog`. Keep the first Esc from bubbling.
3. **Restore hover highlight** (`:hover` and/or stop `optionProps` from clobbering `hoverProps`) without setting `armedKey`.
4. Confirm failing-source warnings actually reach the server log at default log levels.

## Notes

- No library code was changed; this pass is report-only.
- Main suite: 21/23 on the first run; E1 was a false fail (`data-hovered`), E3 failed on an extra second-Esc assertion that then proved a real follow-up bug.
- Password error was gated behind a checkbox so it did not block the rest of the app.
- Debug backend/frontend logs had no user-facing exception noise on the happy path.
