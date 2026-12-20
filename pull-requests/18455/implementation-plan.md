# Implementation plan: #17901 st.popover stays open when its tab is switched

Issue: https://github.com/streamlit/streamlit/issues/17901 (P3, type:regression, confirmed)
Prior attempt: #17477 (stale, do-not-merge). It closed the popover when the trigger became hidden, using a MutationObserver plus `checkVisibility()`. This plan does not use that approach.

> **Final implementation vs. this plan.** QA (`qa-report.md`) and code review led to these changes in PR #18455:
>
> - **Keydown marking left out.** No keyboard path in a browser needed the body's `onKeyDownCapture`.
> - **Pending flush.** When a widget flush is already queued, the close runs immediately. A slider commits on pointerup, so the deferred close otherwise sent a second rerun (QA finding 2).
> - **`hideWhileTriggerHidden` middleware.** It hides the body with `display: none` while the trigger fails `checkVisibility()`. React Aria switches tabs on pointerdown, so without it the body sat in the page corner until the click closed it (QA finding 4). It uses `display` rather than `visibility` because widget labels set `visibility: visible`. It also hides the body in the programmatic tab switch (repro case 4), though not in the expander case.
> - **`onClickCapture` on the body.** It cancels the deferred close for clicks that come without a pointerdown, such as screen-reader clicks on a portaled dropdown option.
>
> Screenshots in this folder: `before-tab-switch.png` / `after-tab-switch.png` (issue repro), `before-programmatic-tab-switch.png` / `after-programmatic-tab-switch.png` (repro case 4), and `held-tab-press-without-middleware.png` / `after-held-tab-press.png` (mouse held on another tab). The repro app is `repro.py`; `?app=overlays` serves `inner_overlays.py`.

## TL;DR

A user's tab click never reaches the popover's outside-click listener. React Aria's `usePress` calls `stopPropagation()` on the click, and the popover listens for `click` on `document` in the bubble phase. The fix is to listen in the capture phase. Two small guards come with it:

1. Defer the close until the click has finished dispatching. The clicked widget's own update then stays first in the widget-state batch, as it is today.
2. Count pointer and key presses that come from the popover body's React subtree as inside. These include dropdowns that React Aria portals to `document.body`.

The whole change is in `Popover.tsx`, about 15 lines of logic. The programmatic path stays out of scope: a button inside the popover switches the tab or collapses the expander through session state. That path is older than the regression, and the maintainer says it behaves the same on 1.58.

## Repro (current develop, 5a04082bab)

- App: `work-tmp/bug-17901/repro.py`. Sections 1–2 are the issue's repro. Section 3 has React Aria widgets outside a popover. Section 4 switches the tab and section 5 collapses a keyed expander, both from a button inside the popover. Section 6 opens a dialog from a widget popover. The app also serves `inner_overlays.py` at `?app=overlays`: a popover holding multiselect, selectbox, date input, menu_button, slider, toggle, a nested popover and data_editor, plus a popover inside a dialog.
- Drivers: `work-tmp/bug-17901/repro_playwright.py`, `run_all_browsers.py` (runs it in chromium, firefox and webkit), `inner_overlays_playwright.py`, `probe_dialog.py`, `probe_geometry.py` and `probe_inner_select.py`.
- To re-run: `make debug work-tmp/bug-17901/repro.py` (see "Setup" for PATH), then `SHOT_PREFIX=x uv run python work-tmp/bug-17901/run_all_browsers.py`.

Results. A document probe recorded the capture and bubble phases of every click.

| Case | develop (all 3 browsers) | Spike (capture + defer + React-tree marking) |
|---|---|---|
| 1 Click tab B while the tab-A popover is open | **Body stays open, pinned at (8,4)**. The click reaches the document capture phase only, never bubble | Closes. Text typed in a `text_input` inside (not submitted) is committed |
| 1 Click tab A again | Body returns to its trigger, still open | Stays closed |
| 2 Click the expander header | Closes (bubble reached) | Closes |
| 3 Click an outside `st.checkbox` / `st.radio` / `st.segmented_control` | **Stays open** (same root cause) | Closes |
| 3 Click an outside `st.selectbox` trigger / `st.button` | Closes | Closes |
| 3b Choose an option in a selectbox inside the popover | Stays open | Stays open |
| Inner overlays: multiselect, selectbox (mouse and keyboard), date day (mouse and keyboard), month picker, menu_button (mouse and keyboard), slider, toggle, nested popover | Stays open | Stays open |
| data_editor cell edit inside the popover | Closes | Closes (unchanged; existing behavior or how the probe clicks, not part of this fix) |
| Popover in dialog: inner checkbox / outside checkbox in the dialog | Stays open / **stays open** (React Aria swallows the click) | Stays open / closes, dialog stays |
| 6 Dialog opened from a widget popover: click a button or checkbox in the dialog | Button: popover closes, dialog stays. Checkbox: popover stays | Both: popover closes, dialog stays |
| 6 Same, but click plain text in the dialog | Popover closes, full rerun, **dialog torn down** | Same (existing behavior, unchanged) |
| 4 Programmatic tab switch | Body pinned at (8,4) | Same (out of scope) |
| 5 Programmatic expander collapse | Body floats where the trigger was | Same (out of scope) |

Screenshots:
- `work-tmp/bug-17901/before-1b-after-tab-switch.png`: the tab case, body in the corner.
- `before-4-programmatic-tab-switch.png` and `before-5-programmatic-expander-collapse.png`: the programmatic cases.
- `before-6a-dialog-open.png`: the dialog case.
- `v2-chromium-*`: the same steps with the spike.

## Root cause

1. **Dismissal listener.** `Popover.tsx` registers the outside-click handler as `document.addEventListener("click", handleClick)`, in the bubble phase. It uses `click` rather than `pointerdown` so a focused input inside the popover blurs and commits before the body unmounts. It records the press origin on `pointerdown` and Enter/Space `keydown` in the capture phase (`interactionInsideRef`).

2. **React Aria swallows the click.** `usePress` (react-aria 3.54.0, `node_modules/react-aria/dist/private/interactions/usePress.mjs`, `onClick` → `if (shouldStopPropagation) e.stopPropagation()`) stops propagation of the synthetic click, and with it the native click at React's root container. It does the same on pointerdown and mousedown. `usePress` drives RAC `Tab`, Checkbox/Switch, Radio, ToggleButton (pills, segmented control), ListBox options and RAC `Button`. A click on any of these never reaches a `document` bubble listener. The probe confirmed it: tab and checkbox clicks show only the `capture` entry.

3. **Why 1.58 worked.** Both sides were BaseWeb. st.tabs moved to RAC in `f47d4bd16c` (#15328) and st.popover dropped BaseWeb in `d65a3aae5e` (#15339), which added the custom bubble `click` listener. Checkbox (#15235) and radio (#15266) moved to RAC in the same window. All of these first shipped in 1.59.0, which matches the maintainer's bisect.

4. **Latent gap behind the obvious fix.** Two types of dropdown inside a popover do not dismiss it today only because React Aria swallows the click:
   - The selectbox and multiselect dropdowns (`shared/Dropdown/Selectbox.tsx`).
   - The date input's RAC `Popover`.

   These portal to `document.body` with no `data-st-overlay-root`. `probe_inner_select.py` shows the option click target is already detached and outside every overlay root. The docstring of the e2e test `test_selectbox_selection_does_not_dismiss_popover` describes exactly this contract. A capture listener on its own therefore closes the popover when an inner selectbox option is chosen; the spike reproduced this.

5. **Ordering dependency.** `WidgetStateManager.scheduleFlush` batches the updates of one macrotask into a single rerun. Its fragment scope comes from `scheduledFragmentId ??= fragmentId`. The popover passes `""` (not in a fragment), and `??=` keeps `""`, so whichever update comes first in the batch decides the scope. With the bubble listener, the clicked widget's handler always runs first. Take a dialog opened from a widget popover: clicking a dialog button gives a dialog-fragment rerun, and the dialog survives. If the popover closes synchronously in the capture phase, its update comes first. The rerun becomes a full app rerun, and the dialog is torn down because the opener `st.button` is now False. The spike reproduced this for both buttons and checkboxes in the dialog; `probe_dialog.py` decodes the BackMsg: `fragment_id=''` versus the dialog fragment id.

## Chosen approach

All changes go in `frontend/lib/src/components/elements/Popover/Popover.tsx`. The validated spike diff is `work-tmp/bug-17901/spike-v2.diff`.

1. **Capture-phase click:** `document.addEventListener("click", handleClick, true)`, and the same for the remove call. The listener now sees clicks that React Aria stops.
2. **Deferred close:** add `const { restart: scheduleClose } = useTimeout(handleClose, 0, { autoStart: false })` (`~lib/hooks/useTimeout`) and call `scheduleClose()` instead of `handleClose()` in `handleClick`.
   - The close runs after the click finishes dispatching, so the clicked widget's own update keeps its place first in the batch, as with the bubble listener (root cause 5).
   - Our timer is scheduled before the flush timer that the widget's handler queues, so the close lands in the same batch.
   - `useTimeout` clears the timer on unmount.
   - Escape keeps closing synchronously.
   - Add `scheduleClose` to the effect deps.
3. **React-tree inside marking:** add a `handle…Capture` callback on `StyledPopoverBody` and wire it to `onPointerDownCapture`. Also wire it to `onKeyDownCapture`, limited to Enter/Space to mirror the native keydown branch; share a small `isActivationKey` helper. The callback sets `interactionInsideRef.current = true`.
   - React synthetic events travel the React tree, so dropdowns, calendars and menus that widgets in the body portal elsewhere (including RAC's `document.body` portals) count as inside.
   - The native `document` capture listener runs first because `document` is above the React containers. It sets the DOM-based value, and the React capture handler then upgrades it to `true` for the popover's own subtree.
   - The keydown wiring was not needed in any probe; keyboard date and menu selection stayed open without it. It is one line, and it covers native buttons inside RAC popovers that are activated with Enter or Space and dispatch a follow-up click. The implementer may drop it if a reviewer objects.
4. **Comments:** rewrite the block comment above the effect. Explain why the listener uses capture (React Aria `usePress` stops click propagation) and why the close waits for the click to finish dispatching (the clicked widget's update stays first in the batch). Keep the existing "click, not pointerdown" rationale. Describe current behavior only, per AGENTS.md.

### Why this and not the alternatives

- **Capture alone (2-line change):** this closes the popover when an inner selectbox option is chosen (root cause 4). It also tears down dialogs opened from widget popovers on the first widget click inside the dialog (root cause 5). Both were reproduced.
- **Floating UI `useDismiss` (`outsidePress`, `capture: true`):** same synchronous-capture ordering problem. It needs a floating context and an `outsidePress` filter for Streamlit overlay roots anyway, so it is more change for the same result. `useDismiss` itself uses the same React-tree capture-marking idea (`insideReactTree`), which supports item 3.
- **Close on `pointerdown` (as `useOverlayDismissal` does):** this breaks the blur-before-unmount commit of a focused text input, the reason `click` was chosen in #15339 and a pitfall seen in #17477. It also has the same ordering problem.
- **Tag RAC popovers (Selectbox, Multiselect, DateInput) with `data-st-overlay-root`:** touches 3+ shared widgets for an element-specific fix. It still misses portals added later, and it does not fix the ordering.
- **Visibility observation (#17477's MutationObserver plus `checkVisibility`):** the long tail of state-changing edge cases. Not needed for the regression.

### Programmatic hide path: deliberately out of scope

A button inside the popover changes `st.session_state` to switch the tab or collapse a keyed expander. Its click is inside the popover, so nothing dismisses it. The maintainer confirmed this also happens on 1.58.0, so it is not part of the regression. Two non-state-changing measures were spiked; both stay out:

- **Floating UI `hide()` middleware (`referenceHidden` → `visibility: hidden`):**
  - It hides the body for the programmatic tab switch.
  - It misses the programmatic expander collapse. In a closed `<details>` the trigger keeps a non-zero rect in all three browsers (`probe_geometry.py`: y=755, h=40), so geometry never reports it hidden.
  - JSDOM reports all-zero rects, so `referenceHidden` is true in every unit test. The spike failed 16 existing `Popover.test.tsx` tests.
  - It also changes the behavior for triggers scrolled out of a scroll container.
- **Custom middleware using `reference.checkVisibility()`:**
  - Safe in JSDOM, and it hides the body for the programmatic tab switch in all three browsers (`check-chromium-4-programmatic-tab-switch.png`).
  - It still misses the expander collapse. The trigger does not resize when `<details>` closes, so `autoUpdate` never runs the middleware again. Catching that needs ancestor observation, which is exactly what made #17477 grow.
  - It leaves an invisible but open popover that still owns Escape.

This partial fix doesn't justify the extra state. A short note in the PR description is enough; a follow-up can revisit it if users report it. After the fix, the next user click outside closes a stranded body, including the tab click back to its tab.

### #17477 pitfalls this avoids

- Mount-time ordering with the Expander ref setting `<details open>`: not touched, no visibility tracking.
- Popovers that start open in an inactive tab or collapsed expander: no state changes without a user click, so no surprise `on_change`.
- Dialog `inert` on the app root mistaken for a hidden trigger: not used.
- `fromUser` semantics for script-driven hides: none. Only user clicks close, already with `fromUser: true`.
- Blur-before-unmount for focused text inputs: unchanged. The close still happens on `click`, after the blur. Covered by repro case 1c and the e2e test below.

## Files to change

- `frontend/lib/src/components/elements/Popover/Popover.tsx`: the three changes above and updated comments.
- `frontend/lib/src/components/elements/Popover/Popover.test.tsx`: new unit tests.
- `e2e_playwright/st_popover.py`: append one tabs scenario at the **end** of the script.
- `e2e_playwright/st_popover_test.py`:
  - Change the count in `test_popover_button_rendering` from 38 to 39.
  - Add the new test.
  - Update the `test_selectbox_selection_does_not_dismiss_popover` docstring: the dropdown stays "inside" through the popover body's React-tree capture handler, no longer through React Aria swallowing the click.

No backend, proto or other component changes.

## Test strategy

### Unit tests (`Popover.test.tsx`)

The draft is `work-tmp/bug-17901/Popover.spike.test.tsx.txt`; move its tests into the existing describe blocks.

1. "closes when a React Aria press target outside is clicked": render a `react-aria-components` `Button` outside the popover, click it, then `await waitFor(...)` until the body is gone. Fails on develop.
2. "closes when another React Aria tab is pressed": RAC `Tabs` with the popover in the `shouldForceMount` panel of tab A; press tab B. Fails on develop.
3. "stays open for a portaled descendant outside any overlay root": a child renders `createPortal(<button onClick={e => e.stopPropagation()}>…</button>, document.body)`. Clicking it keeps the popover open. Fails with capture-only.
4. "closes only after the clicked element's own handler runs": in widget mode, spy on `widgetMgr.setBoolValue` and record the order next to an outside button's `onClick`. Expect `["outside", "popover"]`. Fails with capture-only.
5. If the keydown marking is kept: an Enter keydown on a portaled descendant, then a `document` click with a detached target, keeps the popover open.

All four drafts passed against the spike; on develop 1–2 fail, and with capture-only 3–4 fail. The existing 59 tests pass unchanged with the spike. Each test keeps a negative assertion: the body stays visible in the "stays open" cases, and the `order` array has exactly two entries.

Run `yarn test lib/src/components/elements/Popover/Popover.test.tsx` from `frontend/`. One combined run of the Block, Popover, Tabs and Expander suites, all 13 files in parallel, flagged `persists open state on toggle` and an `ElementNodeRenderer` progress test. Both passed on rerun (3/3 and 135/135), so it looks like a load flake. Check develop if it recurs.

### E2E test

Prefer visibility and value assertions; no new snapshot.

Append to the END of `e2e_playwright/st_popover.py` (adding cases mid-script shifts later snapshots):

```python
# Clicking another tab closes a popover opened in the current tab (#17901).
popover_tab, other_tab = st.tabs(["Popover tab", "Other tab"])
with popover_tab:
    with st.popover("popover in tab", key="popover_in_tab"):
        st.text_input("Tab popover text", key="tab_popover_text")
with other_tab:
    st.write("Other tab content")
st.write(f"Tab popover text value: {st.session_state.get('tab_popover_text', '')}")
```

New test `test_popover_in_tab_closes_on_tab_switch`:

1. Open "popover in tab" and `fill("typed")` in the text input without pressing Enter.
2. Click the "Other tab" tab and wait for the app run.
3. Expect `stPopoverBody` `not_to_be_attached()`, and `expect_markdown(app, "Tab popover text value: typed")` (the blur commit happened).
4. Click "Popover tab" and expect the trigger visible and the body still not attached. This is the "must not happen" check: no reappearing or stranded body.

Existing guards for the inner-overlay and dialog paths, worth running locally:
- `test_selectbox_selection_does_not_dismiss_popover`
- `test_date_input_selection_does_not_dismiss_popover`
- `test_multiselect_dropdown_renders_above_popover_body`
- in `st_dialog_test.py`: `test_dialog_allows_interacting_with_widget_in_popover` and the color-picker-in-popover test

Command: `make run-e2e-test st_popover_test.py st_dialog_test.py` (bare names). Also run `st_menu_button_test.py`, `st_color_picker_test.py` and `st_date_input_test.py`, since their overlays can live inside popovers.

### QA

A light QA pass is warranted. The change touches the outside-click path of every `st.popover`; the code is small, but dismissal is used by many widgets. Re-run the automated scripts in `work-tmp/bug-17901/` against the implemented branch in all three browsers (`run_all_browsers.py` and `inner_overlays_playwright.py`). Also check these by hand:
- A popover in the sidebar; clicking the main area closes it.
- A dialog opened from a non-widget popover and from a widget popover.
- A popover inside a dialog.
- Nested popovers.
- Clicking the main menu and the header while a popover is open.

A full `qa-testing-feature` run is optional.

## Open questions

1. Should the PR call out the newly fixed side effect? Clicks on outside checkboxes, radios, segmented controls and pills, and on React Aria widgets in a dialog, now close the popover; on develop they don't. This matches the 1.58 behavior, so it is a `[fix]`, but a reviewer may want it stated.
2. Keep the `onKeyDownCapture` marking? It is defensive symmetry; no probe needed it.
3. Is the programmatic hide path worth a follow-up issue? The `checkVisibility` middleware covers the tab half for about 10 lines. The expander half needs ancestor observation.
4. Unrelated, found while probing:
   - A widget popover closed by a click on plain text inside a dialog opened from it triggers a full rerun that tears down the dialog. This happens on develop too.
   - `WidgetStateManager.scheduleFlush` treats a `""` fragmentId as a value in `??=`, so the first update in a batch decides the scope.
   - Both may deserve their own issues; both stay out of this PR.

