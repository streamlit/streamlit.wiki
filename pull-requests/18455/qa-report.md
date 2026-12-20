# QA Report: st.popover closes on outside React Aria clicks (#17901)

## Summary
- **Date:** 2026-12-19
- **Branch:** `fix/popover-dismiss-on-tab-click` (730cafd989), frontend-only change in `Popover.tsx`
- **Method:** fix = `make debug` (Vite, current source) and the production fix build; develop = production server with Playwright `page.route` serving `work-tmp/bug-17901/static-develop/` (same backend, develop frontend); 1.58.0 via `uvx` for the pre-regression baseline. BackMsgs were decoded from a `WebSocket.prototype.send` wrapper, so every rerun count below is the number of `rerun_script` messages actually sent.
- **Scenarios:** about 110 Chromium cases on each build (fix and develop A/B), 43 cases each in Firefox and WebKit (fix), plus probes for 1.58.0, touch, nested popovers and the out-of-scope programmatic paths.
- **Passed:** every core behavior of the fix (see "Passed")
- **Failed:** 2 regressions versus develop, plus 2 lower-severity gaps
- **Blocked:** 1 (dataframe column menu inside a popover: helper could not open the menu on either build)

## Overall status
PASS with findings. The issue is fixed in all three browsers and with touch input. Inner overlays keep the popover open on mouse and keyboard, and the intended 1.58-style dismissal works. Two side effects of the deferred close are new versus develop: an extra rerun for slider clicks, and dialog teardown on two more interactions.

## Findings (ranked)

### 1. Medium (regression): a tab click or date-calendar click inside a dialog opened from a widget popover tears the dialog down
- **Setup:** `st.popover(..., key=, on_change=cb)` containing `if st.button("Open"): my_dialog()`. The dialog has `st.tabs` and/or `st.date_input`.
- **Steps:** open the popover, click "Open" (the dialog opens and the popover stays open beside it), then click a tab inside the dialog. Alternatively, click the date input's calendar button.
- **Expected:** the dialog stays open, as for checkbox, radio, segmented, button and selectbox-option clicks in the same dialog (all of those give one dialog-fragment rerun).
- **Actual (fix, all 3 browsers):** the popover closes. That close is the only widget update in the batch, so the rerun is full (`fragment_id=''`). The opener `st.button` is now False, and the dialog disappears.
- **Develop:** the same clicks are swallowed by React Aria, so the popover stays open and the dialog survives (0 reruns).
- **Scope:**
  - Only widget popovers (`on_change`/stateful) are affected. A plain popover closes with no rerun, and its dialog survives on both builds.
  - The mechanism is the known pre-existing teardown. On develop, a dialog opened from a widget popover is also torn down by a click on plain text, a click into a text input, opening a selectbox dropdown, opening a menu_button, or an expander header (measured, same on both builds).
  - The fix adds RAC-pressable controls that change no value (tabs, the date calendar button) to that list.
- **Evidence:** `shots/fix-chromium-D-Widget-dialog_tab.png` (dialog gone) vs `shots/dev-chromium-D-Widget-dialog_tab.png` (dialog open with Tab 2 selected). Also `shots/fix-chromium-D-Widget-date_calendar_open.png`. Logs: `run-fix-d.log`, `run-dev-d.log`, `run-fix-xb-firefox.log`, `run-fix-xb-webkit.log`.

### 2. Low-Medium (regression): slider / select_slider click next to an open widget popover sends 2 reruns instead of 1
- **Setup:** a widget popover (`key` + `on_change`) is open, and an outside `st.slider` or `st.select_slider` is on the page.
- **Steps:** click the slider track, or drag the thumb.
- **Fix:** 2 `rerun_script` BackMsgs about 2-4 ms apart. The first carries the slider value with `wp=True`; the second carries `wp=False`. Each callback runs once, and the script runs twice (`runs_delta=2`).
- **Develop:** 1 BackMsg with both updates (`runs_delta=1`). This holds in Chromium, Firefox and WebKit, measured on both builds.
- **Root cause:**
  - The RAC slider commits in `onChangeEnd` on pointerup, which schedules the WidgetStateManager flush timer before the click event.
  - The deferred `scheduleClose()` (a 0 ms `useTimeout`) is queued after that timer, so it lands in a second batch.
  - On develop, the synchronous bubble-phase close joined the pending batch.
  - The plan's assumption ("our timer is scheduled before the flush timer that the widget's handler queues") holds only for widgets that commit inside the click handler.
- **Not affected (1 rerun on the fix):** checkbox, toggle, radio, pills, segmented control, feedback, button, number-input step, keyed expander, time-input segment, selectbox open, text-input focus.
- **Pre-existing double reruns (same on both builds):** dataframe row selection (2 reruns on both). Text-input blur commits are a separate earlier task.
- **Evidence:** `run-fix-c.log` vs `run-dev-c.log` (Chromium), `run-dev-f.log` (develop in Firefox and WebKit = 1), `run-fix-xb-*.log` (fix in Firefox and WebKit = 2).
- **Untested suggestion:** in `handleClick`, close synchronously when `widgetMgr.hasPendingFlush()` is already true, and keep the deferred close otherwise. The close then joins the batch the earlier widget opened, and that widget still decides the fragment scope.

### 3. Low (new behavior, not a regression): stateful tabs plus a widget popover send 2 reruns per tab click
- **Setup:** `st.tabs(..., key=, on_change=...)` with a widget popover inside a tab or elsewhere on the page.
- **Behavior:** clicking another tab gives 2 full reruns. RAC selects the tab on pointerdown, so the tab update flushes in that task; the popover close follows on click. Callbacks each run once. The popover stays closed when you return to the tab, with fast and with 600 ms presses.
- **Develop:** 1 rerun, but the popover never closes: it stays stranded and reopens when you return to its tab.
- **Verdict:** a net improvement. It doesn't meet the "exactly one rerun" goal, but that is inherent to closing on click instead of pointerdown, and the suggestion under finding 2 would not change it.
- **Evidence:** `T6` and `R Widget popover / stateful tab` in `results-*` and `run-fix-xb-*.log`.

### 4. Low (UX gap vs 1.58): while the mouse button is held on another tab, the body jumps to the top-left corner
- **Steps:** open a popover inside tab A, then press the mouse button on tab B and hold it.
- **Fix:** RAC switches the tab on pointerdown, and Floating UI then moves the body to (8,4). It stays there until the button is released. A 100 ms click gives 9 frames in the corner (27-178 ms); a 250 ms hold gives 17-20 frames in all browsers.
- **Develop:** stays in the corner permanently (the bug).
- **1.58.0:** the body is gone in the first frame (28-40 ms) and never moves to the corner.
- **Evidence:** `shots/fixprod-chromium-held-tab-press.png` and `shots/fix-chromium-T5-mid-press-250ms.png` (fix), `shots/v158-chromium-held-tab-press.png` (1.58), `shots/dev-chromium-held-tab-press.png` (develop).
- **Possible mitigation:** hide the body visually from an outside pointerdown until the click closes it. Optional; a reviewer may accept this as-is.

## Passed tests (fix; Chromium unless noted, then Firefox and WebKit too)
| ID | Scenario | Notes |
|----|----------|-------|
| F1/F2 | Tab click closes; returning keeps it closed | All 3 browsers + touch tap. Develop stays stranded (`dev-chromium-T1-after-tab-b.png`) |
| F3 | Uncommitted text_input / text_area / number_input committed on tab click | Values `typed` / `area text` / `7`; 1 rerun; all 3 browsers |
| F4 | Expander header collapse closes | Same as develop |
| F5 | Outside checkbox, toggle, radio (incl. already-selected), pills, segmented, feedback, time segment, stateful tab, keyed expander, button, selectbox, text focus, number step, plain text | All close. With a widget popover: 1 rerun and both callbacks once (except findings 2 and 3) |
| F7 | Popover in `st.fragment` inside a tab; click tab outside the fragment | Closes; 1 fragment-scoped rerun; `cb_fp` +1; main script not rerun. Develop: stays open |
| F8 | Fragment popover + main-area checkbox | Closes; 1 full rerun; main value updated |
| F9 | Main widget popover + checkbox in a fragment | Closes; fragment-scoped rerun carries `mp=False`; `cb_mp` runs once; stays closed after the next full rerun. Same as develop's existing `st.button`-in-fragment path. Logs the existing "Multiple different fragmentIds" warning |
| F10 | Open A, click B trigger; then a plain C trigger; double-click | One rerun with `ma=False, mb=True`. Same as develop |
| E3 | Drag from inside the body to outside | Stays open. Same as develop |
| E4 | Keyboard: Tab to an outside checkbox + Space | Closes. Develop: stays open. Arrow-key tab switching leaves it open on both builds (no click) |
| E5 | Escape closes; focus returns to the trigger | Same as develop |
| O1-O9 | Inner overlays: selectbox (mouse/kbd), multiselect (mouse/kbd), date day (mouse/kbd), prev/next month, month picker, time input (mouse/kbd), color picker, menu_button (mouse/kbd), slider, toggle, checkbox, radio, nested popover, file uploader upload + delete, data_editor cell edit | All stay open. Identical on develop. Core set re-run in Firefox and WebKit |
| O7b | Nested popover open; click outside / Escape | Outside click closes both; Escape closes the nested one only. Same as develop |
| D1/D2 | Dialog from widget/plain popover; first click on checkbox, button, radio, segmented, selectbox option | Popover closes; dialog stays; dialog-fragment rerun. Develop keeps the popover open for the RAC ones |
| D3-D5 | Popover inside dialog: inner selectbox/multiselect/date/checkbox stay open; dialog checkbox, radio, button, tab and text close it with the dialog staying; Escape closes only the popover | All 3 browsers. Develop: dialog checkbox/radio/tab leave it open |
| S1-S5 | Sidebar popover: main text, main checkbox, main menu (opens menu), header blank, main popover trigger, sidebar text all close it; inner selectbox keeps it open; sidebar widget popover + main checkbox gives 1 rerun | Develop: main checkbox leaves it open |

## Blocked tests
| ID | Scenario | Reason |
|----|----------|--------|
| O9b | Dataframe column menu inside a popover | `open_column_menu` helper did not open the menu on either build (harness issue, not product) |

## Notes
- **Out of scope, re-checked and unchanged:** the programmatic tab switch and expander collapse from a button inside the popover leave the body stranded at (8,4) or where the trigger was. The next outside click (the tab back) closes it, as described. Evidence: `shots/repro-fixprod-4-programmatic-tab-switch.png` and `-5-...`.
- **data_editor differs from the brief:** I could not reproduce "editing a data_editor cell inside a popover closes the popover". With the cell scrolled into view first, a double-click plus Enter edits it (`edited_rows {0: {a: 9}}`) and the popover stays open on both builds. The earlier probe probably clicked an off-screen cell: the body is height-clamped and scrolls.
- **Playwright timing artifact:** "click a dialog text input, then type and press Enter" kept the dialog open on the fix. Chromium ran the queued input events before the 0 ms close timer, so the close landed in the Enter batch. A human types later, which gives the teardown that "text input click only" shows (also on develop).
- **Pre-existing on both builds, unchanged by this branch:**
  - Escape discards text typed but not submitted in the popover.
  - A widget popover stays open above a dialog opened from it and can cover dialog widgets (seen with a left-column trigger, `shots/fix-chromium-D_Widget_popover_dialog_checkbox-error.png`).
- **Console:** no new errors. The only new console output is the existing `Multiple different fragmentIds` warning, which now also appears for RAC widgets in fragments (F9). Otherwise only known noise (react-color `defaultProps`, ResizeObserver loop, aria-label warnings).
- **Env note for future A/B runs:** route-fulfilled documents trip Chromium Local Network Access checks on the `ws://localhost` connection. Launch Chromium with `--disable-features=LocalNetworkAccessChecks`.

## Artifacts (all under `work-tmp/bug-17901/qa/`)
- `test-plan.md`, `test_app.py` (sections via `?only=`), `qa_test.py` + `qa_lib.py` (driver, TARGET=fix|dev|fixprod), `run_cross_browser.py`, `summarize.py`
- Probes: `probe_158.py` (held press; 1.58 / develop / fix), `probe_touch.py`, `probe_nested_outside.py`, `app_158/app.py`
- Logs: `run-fix-*.log`, `run-dev-*.log`, `run-fix-xb-{firefox,webkit}.log`, `results-*.jsonl`
- Screenshots: `shots/` (prefix `fix-`, `dev-`, `fixprod-`, `v158-`, `repro-fixprod-`)
