# QA report: hide clicked retained elements (#18066)

## Summary
- **Date:** 2026-11-17
- **Branch:** `fix/hide-clicked-retained-elements` (uncommitted changes)
- **Browsers:** Chromium, WebKit, Firefox (headless Playwright, `make debug`)
- **Result:** PASS for the reported issue and all retention regression checks; results were identical in all three browsers.
- **Gap (not a regression):** mouse-clicked `st.checkbox`, `st.radio`, and `st.slider` still stay visible (faded) during the run. React Aria moves focus to their hidden native `<input>` with a script call after the press, and browsers treat that focus as `:focus-visible`.

## Results (all three browsers behaved the same)

| ID | Scenario | Visible during run | Script runs | After run |
|----|----------|--------------------|-------------|-----------|
| R1 | Issue repro `direct` (pill in `st.empty`) | Hidden | n/a | Removed |
| R1 | Issue repro `container` | Hidden | n/a | Removed |
| R1 | Issue repro `replace` (no `st.empty`) | Hidden | n/a | Removed |
| M | button (click) | Hidden | 2 | Removed |
| M | checkbox (click) | **Visible, faded** | 2 | Removed |
| M | toggle (click) | Hidden | 2 | Removed |
| M | radio (click option) | **Visible, faded** | 2 | Removed |
| M | segmented_control (click) | Hidden | 2 | Removed |
| M | pills (click) | Hidden | 2 | Removed |
| M | selectbox (open + pick option) | Visible, faded (combobox text input, expected) | 2 | Removed |
| M | slider (drag thumb) | **Visible, faded** | 2 | Removed |
| M | feedback (click thumb) | Hidden | 2 | Removed |
| M | text_input (type + Enter) | Visible, faded (expected) | 2 | Removed |
| M | number_input (step + click) | Hidden | 2 | Removed |
| M | date_input (calendar pick) | Visible, faded (focus returns to date segment spinbutton, text-like, expected) | 2 | Removed |
| K1 | button (keyboard Enter) | Visible, faded (intended) | 2 | Removed |
| K2 / G3 | pill (keyboard Space) | Visible, faded (intended) | 2 | Removed |
| G1 | Typing while a `run_every` fragment inserts lines above a keyed text input (6 fragment runs) | Never hidden, never lost focus | n/a | Typed value intact |
| G2 | Keyed text input refilled into the same `st.empty` slot | n/a | n/a | DOM node kept |
| C1 | Console errors | One `Cannot send rerun backMessage when disconnected from server.` per page load, which also appears on a plain load with no interaction (dev-mode startup, unrelated to the change). No backend errors. | | |

No duplicate or extra reruns were seen anywhere. The counter always ended at 2, also after waiting 1.5 s past the end of the run. Hiding a focused element did not cause a blur commit or a second rerun.

## Issues found

### Issue 1: clicked checkbox, radio, and slider stay visible during the run
- **Severity:** Low to medium. This is incomplete coverage of the issue's bug class, not a regression: these widgets behaved the same before the fix (`:focus-within`).
- **Repro:** `test_app.py?mode=checkbox` (or `radio`, `slider`). Click the widget. The rerun writes "Replaced content" into the slot and sleeps for 2 s. The checkbox stays rendered below it at 0.33 opacity and is still interactive until the run ends (`chromium-checkbox-during.png`).
- **Root cause:** React Aria `Checkbox`, `Radio`, and `Slider` call `focus()` on their hidden native `<input>` after a pointer press. Browsers mark this script-driven focus as `:focus-visible` in Chromium, WebKit, and Firefox (`diag.py`). Natively, mouse-clicked checkbox, radio, and range inputs do *not* match (`focus_visible_probe.py`).
- **Possible refinement:** React Aria sets `data-focus-visible` only for keyboard modality. `diag2.py` measured mouse `{native: true, data-focus-visible: false}` versus keyboard `{native: true, data-focus-visible: true}` for all three widgets. A selector like
  `&:not(:has(:focus-visible:not(input[type="checkbox"], input[type="radio"], input[type="range"]), [data-focus-visible]))`
  would hide mouse-clicked React Aria controls and keep keyboard-focused ones visible. Whether this extra complexity is worth it is a judgment call for the PR. Documenting the remaining gap is the lighter alternative.

## Notes
- Text-like controls (text_input, selectbox combobox, date_input segments) stay visible and faded while displaced. This is the intended trade-off that avoids blur commits.
- After a mouse click, hidden retained copies lose focus (focus moves to body or `main`). Nothing is committed, and no extra rerun follows.

## Artifacts (kept locally; only `test_app.py` and `chromium-checkbox-during.png` are uploaded)
- `test-plan.md`, `test_app.py`, `qa_test.py`, `results.json` (raw samples)
- `diag.py`, `diag2.py`, `focus_visible_probe.py` (root-cause probes for Issue 1)
- Screenshots: `probe-{direct,container,replace}.png` (issue repro, Chromium), `<browser>-<widget>[-kbd]-during.png` (every case that stayed visible)
