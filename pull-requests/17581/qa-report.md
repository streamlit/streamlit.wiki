# QA Report: help tooltip reopens and sticks after closing the `st.dialog` it opened (#17562)

## Summary
- **Date:** 2026-10-20
- **Branch:** `fix/help-tooltip-sticks-after-dialog-close` (uncommitted working tree; change in `TriggerArea`, `frontend/lib/src/components/shared/Tooltip/Tooltip.tsx`)
- **Environments:**
  - Branch: `make debug work-tmp/qa/17562/test_app.py` (Vite dev build, http://localhost:3001)
  - Baseline A/B: `streamlit-nightly==1.66.1.dev20261019` (develop as of 2026-10-19, before the fix), same app, port 8617
  - Extra reference: `streamlit==1.58.0` (before the BaseWeb tooltip removal in #15310), disabled-button hover check only
  - Playwright headless Chromium, Firefox, WebKit (macOS); `has_touch` contexts at 1280x720; device emulation Pixel 7 (Chromium) and iPhone 14 (WebKit); `color_scheme="dark"`
- **Scenario runs:** 88 Chromium, 85 Firefox, 88 WebKit (main suite), plus 9 exploratory scenarios (Chromium and Firefox), 60 Tab-focus repeats, 24 sequential-Tab repeats. Each was run on both the branch and the baseline.

| Browser | PASS | INFO (record-only) | FAIL caused by the branch | Same result on baseline (pre-existing) |
|---|---|---|---|---|
| Chromium | 82 | 6 | 0 | 0 |
| Firefox | 79 | 6 | 0 | 0 |
| WebKit | 79 | 6 | 0 | 3 (touch tap does not focus in WebKit) |

The counts include reruns for harness problems I fixed during QA; see "Harness notes". Unit tests: `yarn vitest run lib/src/components/shared/Tooltip lib/src/components/shared/TooltipIcon lib/src/components/shared/BaseButton` gave 7 files and 105 tests passed.

## Overall status
**PASS.** I found no regressions caused by the fix. In Chromium and Firefox, every bug path reproduces on the baseline (28 to 32 FAILs) and is fixed on the branch. Keyboard, virtual-focus, hover-timing and touch-tap behavior are unchanged.

## Test results

### 1. Dialog / drawer closed with the mouse (the issue)
| ID | Scenario | Chromium | Firefox | WebKit | Baseline (Chr / FF / WK) |
|---|---|---|---|---|---|
| D_dlg_x / _outside / _inner | Centered dialog: ✕, outside click, inner `st.rerun()` button | PASS | PASS | PASS | FAIL / FAIL / PASS |
| D_rdrawer_x / _outside / _inner | `position="right"` drawer, same three closes | PASS | PASS | PASS | FAIL / FAIL (inner: PASS*) / PASS |
| D_ldrawer_x | `position="left"` drawer, ✕ | PASS | PASS | PASS | FAIL / FAIL / PASS |
| D6_dlg_x_twice, D6_rdrawer_inner_twice | Open and close twice (2nd open from an already focused trigger) | PASS | PASS | PASS | FAIL / FAIL (drawer: PASS*) / PASS |
| D_nohelp_x | Control: trigger without help | PASS | PASS | PASS | PASS |
| D9_sidebar_x (light, dark), D9_dlg_x_dark | Sidebar help button opens dialog, ✕; dark theme | PASS | PASS | PASS | FAIL / FAIL / PASS |
| D10_menu_item_dialog_x | `st.menu_button` item opens dialog, ✕ | PASS | PASS | PASS | PASS |
| (all D) | After close: hover the trigger again shows the tooltip, leaving hides it | PASS | PASS | PASS | hover leave did not hide (stuck) |

\* Firefox baseline sometimes doesn't restore focus after the rerun unmount, so the baseline passes there by accident.

Evidence: on the branch, focus is restored to the trigger in every Chromium and Firefox case (`trigger_focused: true`, `activeElement = BUTTON:Open dialog`), and the rAF sampler recorded **zero** tooltip show events after close. On the baseline, the tooltip appears 22 to 198 ms after close and stays visible after the pointer moves away (e.g. `D_dlg_x` Chromium `shows_after_close_ms: [57]`, Firefox `[87]`; inner rerun `[124]` / `[198]`).
Screenshots: `work-tmp/qa/17562/screens/baseline-chromium-D_dlg_x.png` (tooltip stuck) vs `branch-chromium-D_dlg_x.png` (none). The same pairs exist for every D id and browser.

### 2. Keyboard-modality closes (record-only, matches the design)
| ID | Scenario | Chromium | Firefox | WebKit | Baseline |
|---|---|---|---|---|---|
| K1_dlg_escape, K1_rdrawer_escape | Mouse-open, close with Escape | tooltip shown (focus ring visible) | tooltip shown | not shown (WebKit never focused the trigger, so focus goes to `main`) | identical |
| K2_keyboard_open_escape | Tab + Enter open, Escape | shown | shown | shown | identical |
| K3_dlg_kb_inner / E6 | Mouse-open, Tab to inner `Done` + Enter (`st.rerun()`) | shown when focus is restored; restore is racy (sometimes `BODY`) | shown | not restored | identical race on baseline |
| O1_popover_escape | Popover Escape | not shown (trigger already had focus, so no new focus event) | not shown | shown | identical |
| O2_menu_escape | Menu Escape (focus restored by `restoreFocusFn`) | shown | shown | not shown | identical |

### 3. Keyboard Tab onto help triggers (K4: shows immediately, held through a mouse pass, closed by Escape / Tab away)
Targets: `st.button`, dialog trigger, `st.download_button`, `st.link_button`, `st.page_link`, `st.form_submit_button`, `st.popover`, `st.menu_button`, sidebar button (light and dark), and help icons on text_input, number_input, text_area, slider, checkbox, toggle, radio, metric, markdown, pills, selectbox, multiselect, date_input, color_picker, and the sidebar text_input.
- Main run: 24/24 Chromium, 23/24 Firefox, 22/24 WebKit. A later verification rerun with a pointer-hit check: 23/24, 24/24, 20/24. All non-passes come from one harness artifact (see "Harness notes", item 1). The same artifact hit the baseline (`K4_tab_btn_menu` Chromium, `K4_tab_btn_dialog` / `_popover` WebKit).
- Repeat probe (`qa_tab_repeat.py`, 5 targets x 4 reps x 3 browsers): **60/60 shown within 200 ms** on the branch. Sequential Tab from page start: **24/24**.
- Show latency after Tab is about 60 to 75 ms (one frame plus harness overhead). The tooltip stayed visible after a verified mouse pass over and off the trigger in every case where the pointer actually hit the trigger.
- K7 virtual focus (Playwright `focus()` with no preceding user event, a screen-reader-like path): tooltip shown in all browsers, on both builds.
- O4_toolbar_keyboard: Tab onto the dataframe toolbar "Search" button shows its tooltip and holds it. PASS on both builds.
- Screenshot: `screens/branch-chromium-K4_tab_btn_sidebar.png` (dark theme, sidebar, focus ring and tooltip render correctly).

### 4. Mouse click without an overlay (M1: tooltip follows hover after a click)
| Targets | Branch (Chr / FF / WK) | Baseline (Chr / FF / WK) |
|---|---|---|
| plain button, download_button, link_button, page_link, form submit, help icons (text_input, slider, metric, markdown, selectbox, sidebar text) | PASS / PASS / PASS | FAIL / FAIL / PASS (link_button FAIL in WebKit too) |
| checkbox help icon | PASS | PASS (the icon sits inside the `<label>`, so a click moves focus to the checkbox input and the help trigger never keeps focus) |

Branch evidence: the trigger keeps focus after the click (`focused_after_click: true` in Chromium and Firefox), and the tooltip hides about 320 ms after the pointer leaves (`hide_delay_ms` 318 to 331, matching closeDelay 300). Re-hovering shows it again and leaving hides it. On the baseline the tooltip stays visible after leaving (`hide_delay_ms: null`).
M4 interactive link help (hover or click the icon, move into the tooltip, the link is visible, leave): PASS on both builds and all browsers.

### 5. Hover timing (unchanged)
| ID | Nominal | Branch show / hide (Chr, FF, WK) | Baseline show / hide |
|---|---|---|---|
| H1 help button | 500 / 300 ms | 525/328, 523/325, 549/310 | 523/323, 526/320, 539/317 |
| H2 widget help icon | 200 / 300 ms | 224/326, 220/329, 223/311 | 225/322, 233/325, 258/309 |
| H3 dataframe toolbar | 1000 / 0 ms | 1024/25, 1028/26, 1024/12 | 1021/24, 1039/21, 1054/13 |

### 6. Touch
| ID | Scenario | Chromium | Firefox | WebKit | Baseline |
|---|---|---|---|---|---|
| T1 | Tap widget help icon: shows and stays; tap elsewhere hides | PASS | PASS | FAIL (WebKit tap does not focus) | same (WK FAIL) |
| T2 | Tap help button: shows and stays | PASS | PASS | FAIL (same reason) | same |
| T3 | Tap help button, dialog opens, tap ✕; twice | PASS | PASS | PASS | **FAIL / FAIL** / PASS |
| T4 | Tap drawer trigger, tap outside | PASS | PASS | PASS | **FAIL** / PASS / PASS |
| T5a / T5b | Tap popover and tap outside; tap menu and tap option | PASS | PASS | PASS | PASS |
| E5 | Tap icon A then icon B: A hides, B shows | PASS | PASS | n/a | PASS |
| T6 (Pixel 7 / iPhone 14) | Narrow viewport: icon tap shows; help button has no tooltip (mobile copy, unchanged); dialog ✕ clean | PASS (3/3) | n/a | icon tap FAIL (no focus), others PASS | identical |

The blur reset (`touch_dialog_x_twice`) is verified in real browsers: the second tap hits a trigger that already has focus, and no tooltip appears after either close.

### 7. Other overlays and consumers
| ID | Scenario | Branch | Baseline (Chr / FF / WK) |
|---|---|---|---|
| O1_popover_outside / _retoggle / _inner_then_outside | `st.popover(help)`: while open with the pointer away, the help tooltip is **not** held; nothing after close | PASS x3 browsers | **FAIL / FAIL** / PASS: tooltip held over the open popover |
| O2_menu_select / _outside | `st.menu_button(help)` mouse select / outside click | PASS | PASS (menu doesn't restore focus on mouse close, so it was never affected) |
| O3 selectbox, multiselect, date_input, color_picker (with help) | open/close the dropdown or picker, no stray tooltip | PASS | PASS |
| O4_toolbar_search / _fullscreen | dataframe toolbar: hover shows (about 1 s), click dismisses, nothing stuck after leave | PASS | PASS |
| O5_chat_upload_click | `st.chat_input(accept_file=True)`: upload button click (file chooser intercepted, no file), leave | PASS | **FAIL / FAIL** / PASS |
| O6_window_refocus | Mouse-focused help button, then window blur, element blur, window focus, element focus | PASS | FAIL / FAIL / FAIL |
| E9 | Dialog containing help widgets: no tooltip from dialog autofocus (focus goes to the dialog section); in-dialog help button click and leave hidden; Tab onto in-dialog help icon shows | PASS | FAIL (in-dialog click stuck) |
| E1 / E2 | Keyboard opens the dialog (or Tab then mouse click), mouse ✕ close: hidden | PASS | FAIL |
| E7 | Mouse click help icon (hidden after leave), then keyboard back onto it: shown | PASS | FAIL (stuck after click) |

### 8. Disabled
| ID | Scenario | Branch (all 3) | Baseline |
|---|---|---|---|
| X1_disabled_button / _popover | Hover shows (about 500 ms) and leave hides; click and leave hides | PASS | PASS |
| X1_disabled_text_icon | Disabled text_input help icon: hover shows; **click and leave hides** | PASS | **FAIL / FAIL** / PASS (stuck after click) |

Also verified on `streamlit==1.58.0` with a mini app: disabled help-button hover works there too, so there is no older regression in this area.

### Blocked / partially covered
| ID | Scenario | Reason |
|---|---|---|
| O6 (real tab switch) | Switch browser tabs and return | Headless Playwright emits no blur/focus events on `bring_to_front` (`focus_events: []` on both builds). Only the synthetic sequence was verified. |
| Screen reader | VoiceOver on a help icon | Not automatable. Approximated by virtual-modality focus (K7, passes). |
| Native file picker cancel | Real OS picker window blur and refocus | Approximated with Playwright's file-chooser interception (O5, passes). |
| Real iOS / Android devices | Physical touch devices | Emulation only (T6). |
| E2E suite | `st_dialog_test.py` and related tooltip e2e files | Not run in this QA pass (needs `make frontend-fast` + `make run-e2e-test`). |

## Issues found

No defects introduced by the branch. Findings below are a test-quality note and pre-existing behaviors that are identical on the baseline.

### Issue 1: E2E second iteration may not catch a regression (test robustness)
- **Severity:** Low (test quality)
- **Test ID:** related to D_dlg_inner / D6_rdrawer_inner_twice
- **Description:** In `test_help_tooltip_does_not_reopen_after_dialog_closes`, the inner-`Done` (`st.rerun()`) iteration asserts `expect(tooltip).not_to_be_attached()` without first waiting for focus to return to the trigger. On the baseline I measured the restore plus tooltip open at **102 to 198 ms after the dialog unmounts** (Chromium 102 to 124 ms, Firefox 198 ms). Firefox sometimes doesn't restore focus at all (D_rdrawer_inner baseline: `trigger_focused: false`). So this negative assertion can pass on unfixed code. The ✕ iteration is robust because it waits for `to_be_focused()`.
- **Suggestion:** In the rerun iteration, wait for `expect(trigger).to_be_focused()` on Chromium (skip Firefox and WebKit), or keep the assertion only for Chromium, so the check is meaningful there.

### Issue 2: After Tab focus and Escape, a hover and leave leaves the tooltip stuck (pre-existing)
- **Severity:** Low (pre-existing, same on baseline in Chromium and Firefox)
- **Test ID:** E3
- **Steps:** Tab onto "Help for Text input" (tooltip shows). Press Escape (tooltip closes). Hover the icon (tooltip opens), then move away.
- **Expected:** closes on leave. **Actual:** stays open until focus leaves the trigger. Escape closes the tooltip state but `isHeldOpenByFocusRef` (formerly `hasFocusWithinRef`) stays true.
- **Possible follow-up:** clear the hold flag in the Escape handler. Out of scope for #17562.
- **Screenshot:** `work-tmp/qa/17562/screens/branch-chromium-E3_tab_escape_hover_leave.png`

### Issue 3: A keyboard-held interactive tooltip closes when the mouse passes through the tooltip body (pre-existing)
- **Severity:** Low (pre-existing, identical on baseline)
- **Test ID:** E4
- **Steps:** Tab onto "Help for Text with link help" (tooltip shows). Move the mouse into the tooltip, then out.
- **Actual:** the tooltip closes although focus is still on the trigger. The content wrapper's `onPointerLeave` calls `state.close(...)` unconditionally.
- **Screenshot:** `screens/branch-chromium-E4_tab_mouse_through_tooltip.png`

### Issue 4: Tapping does not open help tooltips in WebKit (pre-existing, platform behavior)
- **Severity:** Low / informational (identical on baseline)
- **Test IDs:** T1, T2, T6 (iPhone 14)
- **Description:** WebKit does not focus a button on tap, so the focus-based tap hold never applies. The hover open from `pointerenter` is cancelled by the touch `pointerleave`. iOS Safari users therefore can't open help tooltips by tapping. The plan accepts this as unchanged; it is related to #12649.
- **Screenshot:** `screens/branch-webkit-T1_tap_help_icon.png`

### Observation 5: The touch-tap hold shows the help tooltip over an open popover (informational)
- Tapping an `st.popover(help=...)` trigger in Chromium or Firefox keeps the help tooltip visible above the popover while it is open, until focus leaves. This is the intended tap-hold behavior and is identical on the baseline. On the branch, mouse users no longer see this (baseline: tooltip held over the open popover even with the pointer away).
- **Screenshot:** `screens/branch-chromium-T5a_tap_popover_open.png`

## Recommendations
- The PR can claim fixes beyond `st.dialog`. These baseline-FAIL to branch-PASS paths were all verified in Chromium and Firefox:
  - help trigger stuck after any mouse click (buttons, download, link_button, page_link, form submit, all widget help icons, metric, markdown, disabled-widget help icon)
  - help tooltip held over an open `st.popover`
  - chat-input upload button after the file picker (only verified with Playwright's file-chooser interception; a real native picker blurs and refocuses the window and may still restore keyboard-like modality, so this is not claimed in the PR)
  - help buttons inside a dialog
  - keyboard-open plus mouse-close dialog
  - touch-tap dialog / drawer close
  - code refocus after window blur
- Do **not** claim `st.menu_button` mouse closes as fixed: they were never affected, because focus isn't restored on mouse select or outside click. Escape restores focus and shows the tooltip by design.
- Mention in the PR description that Escape, or a keyboard-activated inner button, restores focus with keyboard modality and therefore shows the tooltip. This matches the focus ring and React Aria. Popover Escape doesn't show it in Chromium/Firefox (no new focus event) but does in WebKit; that inconsistency is pre-existing.
- Optionally harden the e2e rerun iteration (Issue 1).
- Track Issues 2 and 3 as small follow-ups to the tooltip hold logic, if desired.

## Notes

### Harness notes
These are QA-environment artifacts, not product issues:
1. **Scroll-to-bottom container.** The app uses `st.chat_input`, so `main` is a stick-to-bottom scroll container. Shortly after load it sometimes smooth-scrolls to the bottom (WebKit, about 400 ms: `scrollTop` 41 → 1700, `qa_scroll_probe.py`). That moves a just-focused trigger out of view, and the Tooltip correctly closes on `referenceHidden`. This caused every intermittent "not shown on Tab" K4 result on both builds. Adding a 300 ms settle wait removed it (60/60).
2. WebKit on macOS only Tabs onto buttons and links with Option+Tab. The driver uses `Alt+Tab` there; React Aria treats Alt as a valid keyboard-modality key on Mac. The first WebKit attempt, with plain Tab, was discarded (`run-branch-webkit-attempt1.log`).
3. `M1_click_btn_dialog` was invalid (the click opens the dialog) and was removed. The D group covers it.
4. The X1 disabled hover initially hit the fixed header (the element had scrolled under it). Rerun with center scrolling (`results-*-x1.json`).
5. In Chromium, the first click on a selectbox sometimes didn't open the dropdown on either build. The driver retries (`open_retry_0`). Unrelated to tooltips.
6. The dark-theme sidebar run (V1) reused the id `K4_tab_btn_sidebar`. Both the light and the dark entries passed on both builds (see the JSON); the screenshot shows the dark one.

### Logs
- Backend log: no errors or tracebacks.
- Frontend log: only "Cannot send rerun backMessage when disconnected" (logged during page loads and context teardown) and React `defaultProps` dev warnings from the color picker's third-party `Chrome` / `Checkboard` components. Both are unrelated and also present outside these scenarios.
- Session logs: `work-tmp/debug/20261020-102630-test_app.py-24109/`.

### Artifacts
All under `work-tmp/qa/17562/` (`work-tmp/` is gitignored):
- `test-plan.md`, `test_app.py` (also copied to `/tmp/qa17562_baseline/` for the nightly)
- `qa_test.py` (main driver; env `STREAMLIT_APP_URL`, `LABEL`, `BROWSERS`, `ONLY`, `GROUPS`, `OUT_SUFFIX`, `CENTER_SCROLL`)
- `qa_extras.py`, `qa_tab_repeat.py`, `qa_scroll_probe.py`, `qa_disabled_old.py`, `summarize.py`, `probe.py`, `probe2.py`
- Results: `results-{branch,baseline}-{chromium,firefox,webkit}.json`, reruns `results-*-o3.json`, `-x1.json`, `-k4.json`, `results-extras-{branch,baseline}.json`, `results-tabrepeat-*.json`, run logs `run-*.log`
- Screenshots: `screens/{branch,baseline}-{browser}-{scenario}.png` (about 500 files), `screens/v1.58.0-*`, `screens/branch-mini-*`, `screens/nightly-mini-*`

All servers started for QA were stopped: `make debug` (3001/8501), nightly (8617), 1.58.0 (8618). No source files were modified.

## Appendix: full branch vs baseline matrix (main run, before reruns)
Rows superseded by reruns: `O3_selectbox`, `O3_multiselect` (rerun PASS on both builds), `X1_disabled_button`, `X1_disabled_popover` (rerun PASS on both), `M1_click_btn_dialog` (invalid test). WebKit `K4_*` FAILs are the scroll-to-bottom artifact.

| ID | chromium branch | chromium baseline | firefox branch | firefox baseline | webkit branch | webkit baseline |
|---|---|---|---|---|---|---|
| D_dlg_x | PASS | FAIL | PASS | FAIL | PASS | PASS |
| D_dlg_outside | PASS | FAIL | PASS | FAIL | PASS | PASS |
| D_dlg_inner | PASS | FAIL | PASS | FAIL | PASS | PASS |
| D_rdrawer_x | PASS | FAIL | PASS | FAIL | PASS | PASS |
| D_rdrawer_outside | PASS | FAIL | PASS | FAIL | PASS | PASS |
| D_rdrawer_inner | PASS | FAIL | PASS | PASS | PASS | PASS |
| D_ldrawer_x | PASS | FAIL | PASS | FAIL | PASS | PASS |
| D_sidebar_x | PASS | FAIL | PASS | FAIL | PASS | PASS |
| D_nohelp_x | PASS | PASS | PASS | PASS | PASS | PASS |
| D6_dlg_x_twice | PASS | FAIL | PASS | FAIL | PASS | PASS |
| D6_rdrawer_inner_twice | PASS | FAIL | PASS | PASS | PASS | PASS |
| D10_menu_item_dialog_x | PASS | PASS | PASS | PASS | PASS | PASS |
| D9_sidebar_x_dark | PASS | FAIL | PASS | FAIL | PASS | PASS |
| D9_dlg_x_dark | PASS | FAIL | PASS | FAIL | PASS | PASS |
| K1_dlg_escape | INFO | INFO | INFO | INFO | INFO | INFO |
| K1_rdrawer_escape | INFO | INFO | INFO | INFO | INFO | INFO |
| K2_keyboard_open_escape | INFO | INFO | INFO | INFO | INFO | INFO |
| K3_dlg_kb_inner | INFO | INFO | INFO | INFO | INFO | INFO |
| K4_tab_btn_plain | PASS | PASS | PASS | PASS | PASS | PASS |
| K4_tab_btn_dialog | PASS | PASS | PASS | PASS | PASS | FAIL |
| K4_tab_btn_download | PASS | PASS | PASS | PASS | PASS | PASS |
| K4_tab_btn_link | PASS | PASS | PASS | PASS | FAIL | PASS |
| K4_tab_btn_page_link | PASS | PASS | PASS | PASS | PASS | PASS |
| K4_tab_btn_form_submit | PASS | PASS | PASS | PASS | PASS | PASS |
| K4_tab_btn_popover | PASS | PASS | PASS | PASS | FAIL | FAIL |
| K4_tab_btn_menu | PASS | FAIL | PASS | PASS | PASS | PASS |
| K4_tab_btn_sidebar | PASS | PASS | PASS | PASS | PASS | PASS |
| K4_tab_icon_text_input | PASS | PASS | PASS | PASS | PASS | PASS |
| K4_tab_icon_number_input | PASS | PASS | PASS | PASS | PASS | PASS |
| K4_tab_icon_text_area | PASS | PASS | PASS | PASS | PASS | PASS |
| K4_tab_icon_slider | PASS | PASS | PASS | PASS | PASS | PASS |
| K4_tab_icon_checkbox | PASS | PASS | PASS | PASS | PASS | PASS |
| K4_tab_icon_toggle | PASS | PASS | PASS | PASS | PASS | PASS |
| K4_tab_icon_radio | PASS | PASS | PASS | PASS | PASS | PASS |
| K4_tab_icon_metric | PASS | PASS | PASS | PASS | PASS | PASS |
| K4_tab_icon_markdown | PASS | PASS | PASS | PASS | PASS | PASS |
| K4_tab_icon_pills | PASS | PASS | PASS | PASS | PASS | PASS |
| K4_tab_icon_selectbox | PASS | PASS | FAIL | PASS | PASS | PASS |
| K4_tab_icon_multiselect | PASS | PASS | PASS | PASS | PASS | PASS |
| K4_tab_icon_date_input | PASS | PASS | PASS | PASS | PASS | PASS |
| K4_tab_icon_color_picker | PASS | PASS | PASS | PASS | PASS | PASS |
| K4_tab_icon_sidebar_text | PASS | PASS | PASS | PASS | PASS | PASS |
| K7_virtual_focus_icon_text_input | PASS | PASS | PASS | PASS | PASS | PASS |
| K7_virtual_focus_btn_plain | PASS | PASS | PASS | PASS | PASS | PASS |
| M1_click_btn_plain | PASS | FAIL | PASS | FAIL | PASS | PASS |
| M1_click_btn_dialog | FAIL | - | FAIL | - | FAIL | - |
| M1_click_btn_download | PASS | FAIL | PASS | FAIL | PASS | PASS |
| M1_click_btn_link | PASS | FAIL | PASS | FAIL | PASS | FAIL |
| M1_click_btn_page_link | PASS | FAIL | PASS | FAIL | PASS | PASS |
| M1_click_btn_form_submit | PASS | FAIL | PASS | FAIL | PASS | PASS |
| M1_click_icon_text_input | PASS | FAIL | PASS | FAIL | PASS | PASS |
| M1_click_icon_slider | PASS | FAIL | PASS | FAIL | PASS | PASS |
| M1_click_icon_checkbox | PASS | PASS | PASS | PASS | PASS | PASS |
| M1_click_icon_metric | PASS | FAIL | PASS | FAIL | PASS | PASS |
| M1_click_icon_markdown | PASS | FAIL | PASS | FAIL | PASS | PASS |
| M1_click_icon_selectbox | PASS | FAIL | PASS | FAIL | PASS | PASS |
| M1_click_icon_sidebar_text | PASS | FAIL | PASS | FAIL | PASS | PASS |
| M4_interactive_link_help | PASS | PASS | PASS | PASS | PASS | PASS |
| H1_hover_help_button | PASS | PASS | PASS | PASS | PASS | PASS |
| H2_hover_help_icon | PASS | PASS | PASS | PASS | PASS | PASS |
| H3_hover_toolbar | PASS | PASS | PASS | PASS | PASS | PASS |
| O1_popover_outside | PASS | FAIL | PASS | FAIL | PASS | PASS |
| O1_popover_escape | INFO | INFO | INFO | INFO | INFO | INFO |
| O1_popover_retoggle | PASS | FAIL | PASS | FAIL | PASS | PASS |
| O1_popover_inner_then_outside | PASS | FAIL | PASS | FAIL | PASS | PASS |
| O2_menu_select | PASS | PASS | PASS | PASS | PASS | PASS |
| O2_menu_escape | INFO | INFO | INFO | INFO | INFO | INFO |
| O2_menu_outside | PASS | PASS | PASS | PASS | PASS | PASS |
| O3_selectbox | ERROR | ERROR | PASS | PASS | PASS | PASS |
| O3_multiselect | ERROR | ERROR | PASS | PASS | PASS | PASS |
| O3_date_input | PASS | PASS | PASS | PASS | PASS | PASS |
| O3_color_picker | PASS | PASS | PASS | PASS | PASS | PASS |
| O4_toolbar_search | PASS | PASS | PASS | PASS | PASS | PASS |
| O4_toolbar_fullscreen | PASS | PASS | PASS | PASS | PASS | PASS |
| O4_toolbar_keyboard | PASS | PASS | PASS | PASS | PASS | PASS |
| O5_chat_upload_click | PASS | FAIL | PASS | FAIL | PASS | PASS |
| O6_window_refocus | PASS | FAIL | PASS | FAIL | PASS | FAIL |
| X1_disabled_button | INFO | INFO | INFO | INFO | INFO | INFO |
| X1_disabled_popover | INFO | INFO | INFO | INFO | INFO | INFO |
| X1_disabled_text_icon | PASS | FAIL | PASS | FAIL | PASS | PASS |
| T1_tap_help_icon | PASS | PASS | PASS | PASS | FAIL | FAIL |
| T2_tap_help_button | PASS | PASS | PASS | PASS | FAIL | FAIL |
| T3_tap_dialog_x_twice | PASS | FAIL | PASS | FAIL | PASS | PASS |
| T4_tap_drawer_outside | PASS | FAIL | PASS | PASS | PASS | PASS |
| T5a_tap_popover_outside | PASS | PASS | PASS | PASS | PASS | PASS |
| T5b_tap_menu_option | PASS | PASS | PASS | PASS | PASS | PASS |
| T6_mobile_T1_tap_help_icon | PASS | PASS | - | - | FAIL | FAIL |
| T6_mobile_T2_tap_help_button | PASS | PASS | - | - | PASS | PASS |
| T6_mobile_T3_tap_dialog_x_twice | PASS | PASS | - | - | PASS | PASS |

branch/chromium: {'PASS': 78, 'INFO': 8, 'FAIL': 1, 'ERROR': 2}
branch/firefox: {'PASS': 76, 'INFO': 8, 'FAIL': 2}
branch/webkit: {'PASS': 75, 'INFO': 8, 'FAIL': 6}
baseline/chromium: {'FAIL': 32, 'PASS': 46, 'INFO': 8, 'ERROR': 2}
baseline/firefox: {'FAIL': 28, 'PASS': 49, 'INFO': 8}
baseline/webkit: {'PASS': 73, 'INFO': 8, 'FAIL': 7}
