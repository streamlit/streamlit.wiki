# QA Report: `st.text_area(required=...)`

## Summary
- **Date:** 2026-10-21
- **Branch:** `feature/text-area-required` (uncommitted changes on develop @ a2da6f5c9c)
- **Scenario runs:** 74 automated (Chromium light 38 + 9 follow-ups, dark 1, 360px viewport 2, classic-scrollbar 1, real-user flows 5, Firefox 9, WebKit 9), plus 2 ad hoc measurement probes
- **Passed:** 74 (one initial failure, V1, was a measurement artifact; the re-measurement V1b passes)
- **Failed (real issues):** 2 Low, both visual edge cases. They do not block the pass/fail checks.
- **Blocked:** 0
- **Unit tests:** vitest (TextArea, TextInput, requiredField) 245/245 passed. pytest `text_area_test.py` + `agent_spec_coverage_test.py` 515/515 passed. The earlier local e2e log (`work-tmp/e2e-text-area.log`) shows 28 functional tests passed. Its 8 errors are missing local snapshots only, which CI generates.

## Overall status
**PASS with 2 Low issues.** Every behavior in the brief works in Chromium, Firefox and WebKit:
- Blocking and no-rerun outside forms
- No snap-back on reruns
- Form gating
- `clear_on_submit` and `enter_to_submit=False`
- Composition with `on_change="ignore"` and `bind="query-params"`
- Repaint after a session_state write
- Error lifetime
- The required marker and ARIA wiring

## Artifacts

These QA artifacts, including the screenshots referenced below, are local to the author's checkout and are not uploaded.

- Test plan: `work-tmp/qa/text-area-required/test-plan.md`
- QA app: `work-tmp/qa/text-area-required/test_app.py`
- Scripts: `work-tmp/qa/text-area-required/qa_test.py` (main suite), `qa_test2.py` (dark, narrow, Firefox/WebKit, follow-ups), `qa_test3.py` (real-user flows), `qa_scroll.py`, `qa_small_focus.py`
- Raw results: `work-tmp/qa/text-area-required/results_*.json`
- Screenshots: `work-tmp/qa/text-area-required/shots/`
- Debug logs: `work-tmp/debug/20261021-002414-test_app.py-59131/` (backend: no errors; frontend: only unrelated warnings, see Notes)

## Test results

### Passed tests: outside forms
| ID | Scenario | Evidence |
|----|----------|----------|
| F1 | Initial render | No error icon or alert on load. `(required)` marker visible. `aria-required="true"` on required fields, absent on non-required ones. `shots/f1_initial_marker.png` |
| F2 | Unedited focus/blur and untouched Ctrl+Enter (empty and non-empty field) | No error, `Runs: 1` unchanged |
| F3 | Clear + blur | Error icon shown. `role="alert"` reads "This field is required.". `aria-invalid="true"`; `aria-describedby` equals the alert id. Root border/bg change from `rgb(248,248,247)` to border `rgb(158,48,59)` / bg `rgb(255,241,242)`, and the border stays red when focused. No rerun. Value stays `'hello'`, `on_change` count 0. `shots/f3_error_light.png` |
| F4 | Clear + Ctrl+Enter, clear + Meta+Enter | Both blocked, no rerun. Plain Enter inserts `\n` and does not commit |
| F5 | `"   "`, `"\n\n\n"`, `"\t \n \xa0"` | All blocked. The raw text stays in the field (not trimmed). Value `'hello'` |
| F6 | Empty default: type `x`, clear, blur | Blocked (required runs before any same-value shortcut) |
| F7 | Rerun from another widget after a block | `Runs` +1. Field stays `""` with the error. Value `'hello'` (no snap-back) |
| F8 | Typing after a block | Error hidden on the first keystroke; no commit or rerun until blur |
| F9 | Non-empty commit after a block | Reruns, value `'W'`, callback count 1, error gone |
| F10 | session_state write of the same value after a block | Field repaints to `hello`, error cleared. rAF frames: `['' err] -> ['hello' no-err]`. A later clear + blur blocks again |
| F11 | session_state write of a different value after a block | rAF frames: `['' err] -> ['Ada' no-err]`, with no stale `hello` frame (same in Firefox and WebKit) |
| F12 | Programmatic `st.session_state.basic = ""` | Field empty, no error, value `''`. Unedited focus/blur: no error. Type + clear + blur: error. A programmatic `""` while blocked clears the error, as the spec says ("error appears on the next user commit") |
| F14 | `required` toggled False on a keyed widget while blocked | Icon, alert, `aria-invalid`, `aria-required` and marker all removed. Field shows `''`, value stays `'k0'` (see Observation O2) |
| F15 | `required` toggled back True | The error does not come back |
| F16 | Unkeyed widget, `required` toggled | Remounts. Field and value reset to default `'u0'`. The keyed widget keeps its value |
| F17 | `on_change="ignore"` | `world` + Ctrl+Enter buffers with no rerun. Clear + blur blocks with no rerun. Clicking "Apply ignore" reruns with value `'world'`; the field stays `""` with the error. Retyping `again` + blur buffers, then Apply gives `'again'` |
| F18 | `bind="query-params"` | URL `qp=hello` after commit. It stays `qp=hello` after the blocked clear and after a rerun. Reload restores `hello` with no error |
| F18b | Load with `?qp=` | Field empty, no error |
| F19 | Regression: non-required text area | Empty blur still commits `''` and reruns |
| F20 | `value=None` + required | Returns `None`. Type + clear + blur is blocked (value stays `None`). After committing `'abc'`, a whitespace commit is blocked and the value stays `'abc'` |
| P1 | Clear, then click another button directly (no explicit blur) | Blocked, rerun, no snap-back. Focusing the blocked field and then clicking "Set basic Ada" repaints to `Ada` |
| P7 | Keyboard only: Meta+A, Backspace, Tab | Blocked, no rerun, focus moves on |
| P10 | Rapid clear/Ctrl+Enter, type/Ctrl+Enter, clear/Ctrl+Enter | Exactly one rerun (`1 -> 2`), value `'abc'`, final error shown |

### Passed tests: forms
| ID | Scenario | Evidence |
|----|----------|----------|
| FM1 | Empty blur in a form | No error, no rerun |
| FM2 | Submit with 2 empty required + 1 optional field | No rerun, `submitted: False`, 2 alerts. Both required fields show the error; the optional field has none. `shots/fm2_two_errors.png` |
| FM3 | Fill one field and submit | The filled field loses its error on typing; the other keeps it; no rerun |
| FM4 | Ctrl+Enter submit once all fields are filled | One rerun. `multi values: ['A1'] ['B1'] ['']`. No errors |
| FM5 | Ctrl+Enter on an untouched empty required field | Blocked; both fields show the error. Meta+Enter submits once filled |
| FM6 | `clear_on_submit=True`, failed submit | No rerun; the edited value `edited` is kept (not cleared) |
| FM7 | `clear_on_submit=True`, successful submit | `clear values: ['x'] ['edited']`. Fields reset to `''` / `keepme` with no error. The next empty submit is blocked again |
| FM8 | `enter_to_submit=False` | Ctrl+Enter only stages (no error, no submit, even when empty). The button submit is gated, then succeeds with `'ok'` |
| FM9 | Submit via Enter in a text_input in the same form | Blocked by the text_area validators |
| FM10 | Conditionally removed required field | Submit blocked while shown. After removal, `cond submitted: True` (validator deregistered) |
| FM11 | session_state fills a form field after a failed submit | Error cleared, including the typed-then-cleared case. The other field's error survives an unrelated rerun (consistent) |
| FM13 | Two forms | Errors only show in the submitted form |
| FM12 | Disabled, required, empty field in a form | Submit blocked; error painted on the disabled field. Same as the `st.text_input` precedent. The spec explicitly leaves this trap out of scope (see O1). `shots/fm12_disabled_form.png` |

### Passed tests: edge cases and visuals
| ID | Scenario | Evidence |
|----|----------|----------|
| E1 | `max_chars=10` | `Press ⌘+Enter to apply • 0/10` sits bottom-right and the icon top-right, with no overlap. Twelve typed spaces are capped at 10 and still blocked. `shots/e1_maxchars_error_focused.png` |
| E2 | `height="content"` | Root height unchanged when the error appears (86 to 86px). Icon centered on the first line (12px from the top in both the empty and 4-newline states). `shots/e2_auto_height_error.png`, `e2_auto_height_newlines_error.png` |
| E3 | `height=68` / `height=300` | Icon inside the root, 13px from the top and 9px from the right in both. `shots/e3_small_h_error.png`, `e3_big_h_error.png`, `e3b_small_h_focused_error.png` |
| E11 | `height="stretch"` in a 300px container | Icon top offset 13px. `shots/light2_e11_stretch_error.png` |
| E4 | `disabled=True` + required | Marker shown (muted, `rgba(47,45,43,0.4)`), `aria-required`, no error, no exception. `shots/e4_disabled_required.png`, `dark_v2_dark_disabled.png` |
| E5 | `label_visibility="collapsed"` / `"hidden"` | No marker, `aria-required` kept, `aria-label` keeps the label, and the error works. `shots/e5_collapsed_error.png`, `e5_hidden_error.png` |
| E6 | Empty label | The visible label is only `(required)`. `shots/e6_empty_label_error.png` |
| E7 | `st.fragment` | A blocked commit does not rerun the app or the fragment. A fragment rerun and a full rerun both keep the field `""` with the error and the value `'f'`. Typing `g` + blur reruns only the fragment |
| E8 | `st.dialog` | Blocked commit works. The error tooltip shows "This field is required." inside the dialog. The dialog's own rerun keeps the error. A required field in a dialog form blocks submit and the dialog stays open. `shots/light2_e8b_dialog_tooltip_settled.png`, `e8_dialog_form_error.png` |
| E10a | `width=200` + long placeholder | `paddingRight` grows to 30px; the icon starts after the content box (463 >= 457). `shots/e10_width200_placeholder_error.png` |
| E10b | 360px viewport | Icon inset 9px. No horizontal page scroll (`scrollWidth == innerWidth == 360`). `shots/narrow_e10b_vp360_basic_error.png` |
| V1/V1b | Chrome parity with `st.text_input` | Light root border/bg identical (`rgb(158,48,59)` / `rgb(255,241,242)`); icon color identical. The first V1 failure came from text_input's 200ms border transition, and it passed after a 600ms wait. `shots/f3_error_light.png` vs `v1_text_input_error_reference.png` |
| V2 | Dark theme | Root `rgb(242,145,154)` / `rgb(65,32,35)`, identical to text_input. Marker, error, tooltip, disabled, and max_chars all readable. `shots/dark_v2_*.png` |
| V3 | Tooltip hover | "This field is required." |
| A11Y | Alert node across a rerun / Tab order | The `role="alert"` node is the same DOM node after a rerun (no re-announcement). The icon is not a tab stop; Tab goes to the next control |
| X-browser | Firefox and WebKit, 9 core scenarios each | All pass: F3, F4 (including Meta+Enter), F7–F9, F11, FM2–FM5, FM8, E2b, E9 |

## Issues found

### Issue 1: In `height="content"`, a wrapped placeholder gets clipped when the error appears
- **Severity:** Low
- **Test ID:** E2b (reproduced in Chromium, Firefox and WebKit)
- **Description:** The error state adds `paddingRight` (12px to 30px) to the textarea so the placeholder stays clear of the icon. In auto-height mode, `useTextInputAutoExpand` only recomputes the height when `element.placeholder` or `uiValue` changes. Adding the padding re-wraps a long placeholder onto another line, but the height is not recomputed, so the last line is cut off. Measured `[scrollHeight, clientHeight]`: before the error `[84, 84]`, with the error `[102, 84]` (Chromium), `[102, 84]` (Firefox), `[90, 84]` (WebKit). The clipping persists after refocus and after an unrelated rerun, and only goes away when the user types.
- **Steps to reproduce:**
  1. `st.text_area("Auto placeholder", value="v", height="content", width=220, required=True, placeholder="Describe the issue in detail including steps to reproduce and expected results so we can help")`
  2. Clear the field and blur.
- **Expected:** The field grows to fit the re-wrapped placeholder, or does not clip it.
- **Actual:** The placeholder's last line ("can help") is cut off.
- **Screenshot:** `shots/e2b_auto_height_placeholder_error.png`, `shots/e2c_auto_placeholder_after_rerun.png`
- **Suggested fix:** Compute `hasError = Boolean(requiredError)` before the `useTextInputAutoExpand` call and add it to the auto-height dependencies, e.g. `dependencies: [element.placeholder, ...(isAutoHeight ? [uiValue, hasError] : [value])]`. Add a vitest or e2e case with a long placeholder in content-height mode.

### Issue 2: The error icon overlaps a classic scrollbar, and the wheel over the icon scrolls the page
- **Severity:** Low (design call; the plan already lists this as an open question)
- **Test ID:** E9 / E9b / `qa_scroll.py`
- **Description:** When whitespace-only content overflows, the textarea shows a vertical scrollbar. With macOS overlay scrollbars (the headless default in all 3 engines) the scrollbar takes no space, so nothing overlaps. With an emulated 11px classic scrollbar (as on Windows/Linux, or macOS with "Always show scrollbars"), the icon spans x 967–983 and the scrollbar x 980–991, a **3px overlap** over the top of the scrollbar thumb. A wider scrollbar would overlap more. Also, because the icon is a sibling of the textarea, a mouse wheel over the icon scrolls the page (`stMain.scrollTop` 2464 to 2614) instead of the textarea. The control case, a wheel over the textarea center, scrolls the textarea (`scrollTop` 0 to 150).
- **Steps to reproduce:**
  1. `st.text_area("Scroll required", value="x", height=100, required=True)`. Use a browser with non-overlay scrollbars.
  2. Fill with 30 newlines and blur.
- **Expected:** The icon is clear of the scrollbar.
- **Actual:** The icon covers the left 3px of the scrollbar at the top. Wheel over the icon scrolls the page.
- **Screenshot:** `shots/e9c_classic_scrollbar_error.png`, `shots/e9c_corner_zoom.png`
- **Suggested fix (optional):** Offset the icon by the textarea's scrollbar width, either measured once with `offsetWidth - clientWidth` while the error shows or through a CSS variable. Alternatively, add `onWheel` forwarding, or accept the overlap as a rare cosmetic case, since the error only shows for whitespace-only content.

## Observations (not bugs, or outside this branch)

- **O1 (spec decision, same as text_input):** A `disabled=True`, `required=True`, empty text area in a form blocks submit permanently and paints the error on a field the user cannot edit (`shots/fm12_disabled_form.png`). `st.text_input` behaves the same. The spec lists "Developer warning / docs callout for disabled + empty + required inside a form" as out of scope and rejects skipping disabled widgets. Consider the docs callout when wave 1 is finished.
- **O2 (parity with text_input):** If `required` flips to False while a keyed field is blocked, the chrome clears but the field still shows `""` while the app value stays `'k0'`, until the next focus + blur commits `''`. `st.text_input` behaves the same (verified side by side: `ti_toggle` field `''`, value `'k0'`). This matches the plan's test 14. Flagging only because the field and the returned value disagree until the next blur.
- **O3 (parity):** While the field is blocked and focused, the instructions still say `Press ⌘+Enter to apply`, even though that action is blocked. text_input says `Press Enter to apply` in the same state. `shots/p3_p5_text_area_blocked_focused.png`, `p3_p5_text_input_blocked_focused.png`
- **O4 (pre-existing on st.text_input, out of scope):** I confirmed the gap noted in the divergences doc. Outside a form, after a blocked empty commit, `st.session_state.ti = "Ada"` leaves the text_input showing `''` with the error while the value is `'Ada'`. TextArea handles this correctly (F10/F11). This branch only moves an import in `TextInput.tsx`, so the gap predates it. Good follow-up: copy TextArea's render-time `element.setValue && dirty && hasRequiredError` branch into TextInput.
- **O5 (pre-existing, shared `WidgetLabel`):** At a 360px viewport, a wrapping markdown label with `help` places `(required)` flush against the help icon with no gap (`(required)?`). `WidgetLabel` is unchanged on this branch, so text_input is affected too. `shots/narrow_e10b_vp360_help_label.png`; for comparison at 1280px: `shots/light2_e12_help_markdown_label_1280.png`
- **O6 (pre-existing):** The text_input root animates its border color (200ms transition); the text_area root does not. This is cosmetic, and both settle on the same red.

## Recommendations
1. Fix Issue 1: add the error state to the auto-height dependencies. It is a one-line change plus a test.
2. Decide on Issue 2 together with the design open question about icon placement. An inset based on scrollbar width fixes the overlap.
3. Follow-up PR for O4 (TextInput repaint after a session_state write while blocked).
4. When wave 1 is complete, consider the disabled+required+form docs callout (O1).

## Notes
- No product code was modified and nothing was committed. All artifacts are under `work-tmp/`.
- The backend log has no errors; the only stack traces are the expected empty-label warning for E6. The frontend log has 76 copies of `Cannot send rerun backMessage when disconnected from server.` at page load, before the websocket connects, and about 1.9k `If you do not provide a visible label...` dev warnings. Their stack points to react-aria `TextField`, which is used by `st.text_input`, not text_area. Both are unrelated to this branch.
- Headless Chromium on macOS uses overlay scrollbars. To measure Issue 2, I launched Chromium without `--hide-scrollbars` and injected CSS that overrides Streamlit's global `scrollbar-width: thin` with an 11px `::-webkit-scrollbar` on textareas.
- The debug server I started (`make debug`, ports 3001/8501) has been stopped.
