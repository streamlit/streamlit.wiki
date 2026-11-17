# Bug #18066: a retained widget stays visible for the whole run after a click

Issue: https://github.com/streamlit/streamlit/issues/18066

## Reproduction (confirmed on `develop` @ ca51c5ff13)

App: [`repro_app.py`](repro_app.py) (issue app plus two extra modes). A Playwright probe
run against `make debug` clicks pill A,
then about 0.8s later records the pills' state.

| Mode | Chromium | Firefox | WebKit |
|---|---|---|---|
| `direct` (`slot.pills`, slot left empty next run) | pills visible | visible | visible |
| `container` (`slot.container()` + `st.pills`) | gone | gone | gone |
| `replace` (no `st.empty`; `st.write` replaces the pills) | **visible** | **visible** | **visible** |
| `direct`, activated by keyboard (focus + Space) | visible | visible | visible |

In each visible case the container has `data-retained="true"` and `data-stale="true"`,
matches `:focus-within`, and has `display: block`. The opacity is about 0.9 because the
stale fade only starts after a 0.5s delay, so the report's "not faded" is only true for
the first ~0.5s. After a mouse click no descendant matches `:focus-visible`; after
keyboard activation one does. The pills disappear after the run finishes, through stale
cleanup. The retained pills even render *below* the new "Picked A" text: when a node is
written at a slot, retained entries anchored there move behind it.

Screenshots: see [Screenshots](#screenshots-chromium-800-ms-after-clicking-pill-a) at the end.

Extra check (`refill` mode, `slot = st.empty(); sleep(2); slot.text_input(key=...)`):
the keyed widget keeps its DOM node across reruns in all three browsers. Retention is
what preserves it: the `empty` write displaces the widget and the refill reclaims it.

## Root cause

1. `SetNodeByDeltaPathVisitor.getRetained` calls `getRetainedAfterWrite` for every
   direct child write (`frontend/lib/src/render-tree/visitors/SetNodeByDeltaPathVisitor.ts:188-209`).
2. `getRetainedAfterWrite` (`frontend/lib/src/render-tree/elementRetention.ts:153-232`)
   retains a prior-run, keyed `ElementNode` whenever it's replaced by a node with a
   different React key (lines 194-222). `st.empty()` (an `empty` element without an ID),
   a markdown element, or any other element qualifies. It can't know whether the ID will
   come back later in the run. That's by design (tech spec "The unavoidable trade-off").
3. Retained elements render with `RETAINED_STYLES`
   (`frontend/lib/src/components/core/Block/styled-components.ts:165-174`, used at
   line 254 for `StyledElementContainer` and line 1070 for grid cells):
   `"&:not(:focus-within)": { display: "none" }`.
4. Pills (React Aria toggle buttons) take focus on press in every browser, so the
   clicked widget holds focus when the run it triggered displaces it. The
   `:focus-within` exception keeps it visible, stale and interactive, until it's
   reclaimed, which never happens here, or until stale cleanup runs at the end of the
   run (`ClearStaleNodeVisitor`).
5. Container mode works because the slot's occupant is a `BlockNode`, which is never
   retained.

The root cause isn't `st.empty`. It's that **the focus exception also applies to
controls whose focus came from a completed pointer interaction**, typically the click
that triggered the rerun. Any keyed, focus-on-click widget that the triggered run
replaces is affected: pills, segmented control, buttons, checkbox, toggle, radio, and
others.

## Regression origin

[PR #17804](https://github.com/streamlit/streamlit/pull/17804) (commit `e1390bab12`,
merged 2026-11-02) added `BlockNode.retained`, `elementRetention.ts`, and
`RETAINED_STYLES` with the `:focus-within` exception. Before it,
`SetNodeByDeltaPathVisitor` simply overwrote the slot, so the pills unmounted as soon as
the `empty` (or markdown) delta arrived. #17924 (skeletons) later touched retention but
didn't change this behavior. I verified this by reading the code, not by bisecting a
build.

## Why focus keeps retained elements visible (and must partly stay)

From the tech spec (agent wiki `pull-requests/17804/tech-spec.md`, section "Parking"):
hiding a focused control fires `blur`/`focusout` in Chromium and Firefox, and
`TextInput` (also `TextArea`, `NumberInput`, `DateInput`, `TimeInput`, `DateTimeInput`)
commits a dirty value on blur, which would request a rerun in the middle of the run. In
WebKit, focus stays stuck in an invisible field. The exception protects in-progress text
entry. E2E `test_displaced_input_keeps_focus` covers it.

## Chosen fix: keep a retained element visible only while it holds `:focus-visible`

In `RETAINED_STYLES`, change the selector:

```ts
const RETAINED_STYLES = {
  "&:not(:has(:focus-visible))": {
    display: "none",
  },
}
```

and update the JSDoc so it says that pointer focus on a control doesn't keep it
visible, and why: that focus comes from a completed click, and hiding it only blurs a
control that has nothing to commit.

Rationale:

- Text-entry controls (`<input type=text|number|...>`, `<textarea>`, combobox inputs)
  match `:focus-visible` whenever they're focused, regardless of modality, in all three
  engines. So every widget that commits on blur keeps today's protection, and
  `test_displaced_input_keeps_focus` still holds.
- Pointer-focused buttons, radios, checkboxes, and toggles don't match `:focus-visible`
  (verified in the probe for all three browsers), so the clicked pills hide immediately.
  That is the pre-#17804 behavior (the unmount also dropped focus), and it matches
  container mode.
- Keyboard users keep the exception, so a keyboard-focused control that gets displaced
  keeps focus, which is exactly the accessibility concern the exception exists for.
- It fixes every replacement path (`st.empty`, `slot.empty()`, any other element
  replacing the widget), not just one element type, and keeps
  `elementRetention.ts`/render-tree logic and widget-state preservation untouched.
- It's a one-line CSS change in shared code with no element-specific checks.
  `:has()` is already used in the same file (`:has(> .stCacheSpinner)`).
- The grid-cell usage (line 1070) shares the constant and gets the fix automatically.

Residual, accepted trade-offs (state them in the PR):

- A keyboard-activated widget that its own run removes still shows, stale and fading,
  until the run ends. This is the existing designed trade-off, now limited to keyboard
  focus. Acceptable per "Keep fixes proportionate".
- A mouse-focused data grid (`st.dataframe`/`st.data_editor` cell selected, not editing)
  that is displaced is now hidden, so its `onBlur` clears the visual cell selection.
  The cell editor overlay is portaled and was never covered by `:focus-within`. Same as
  before #17804, where the remount dropped it too.

### Rejected alternatives

- **(a) Skip retention when the incoming node is an `empty` element.** Doesn't fix the
  same bug when any other element replaces the widget (`replace` mode reproduces it).
  It also removes a real benefit of #17804: the common `slot = st.empty(); ...work...;
  slot.widget(key=...)` refill pattern relies on retention to keep the widget mounted
  (the `refill` probe shows the DOM node survives). The same goes for an `st.empty()`
  placeholder conditionally inserted above a keyed widget. Retained entries are
  reclaimed only by the same element ID in the same parent
  (`elementRetention.ts:190-192`), and a refill or later re-emission is exactly that
  case. It would also add an element-type special case to `render-tree/`.
- **Always hide retained elements (drop the focus exception).** That reintroduces the
  blur commit of dirty text inputs mid-run and stranded focus in WebKit. The spec
  already rejected it.
- **Element-specific allowlist of text-entry types for the exception.** It needs
  element-type checks in shared code and duplicates what `:focus-visible` already
  expresses.
- **Time-limited focus exception, or skipping retention for the widget that triggered
  the rerun.** Both need new state or heuristics and plumbing. Out of proportion.

## Files to change

- `frontend/lib/src/components/core/Block/styled-components.ts`: `RETAINED_STYLES`
  selector and JSDoc.
- Unit test (see below), plus E2E app and test.
- Optionally, the architecture skill reference
  (`.claude/skills/understanding-streamlit-architecture/references/frontend.md` and
  `element-identity.md`) if they mention `:focus-within` for retained elements. Grep
  and update the wording.

## Test strategy

Frontend unit tests:

- `ElementContainer.test.tsx` ("retained state"): assert that a retained container gets
  `display: none` under the `:not(:has(:focus-visible))` selector (for example
  `toHaveStyleRule("display", "none", { target: ":not(:has(:focus-visible))" })` if
  `@emotion/jest` matchers are available; otherwise inspect the generated CSS). Add a
  negative check that a non-retained container doesn't get the rule. jsdom can't
  evaluate focus-visible, so the behavior itself is covered by E2E.
- `elementRetention.test.ts` needs no change. Retention logic is unchanged. Optionally
  add a case that documents an `empty` element displacing a keyed prior-run element and
  a later same-ID write reclaiming it, to guard the refill pattern against a future
  "skip empty" change.

E2E (extend the existing files, don't create new ones):

- `e2e_playwright/element_retention.py`: add a `st.container(key="click_section")`
  holding `slot = st.empty()`. If `st.session_state.get("follow_up")`, write
  `st.write("Picked ...")` and `time.sleep(1.5)`. Otherwise call
  `slot.pills("Follow up", ["A", "B"], key="follow_up")`.
- `e2e_playwright/element_retention_test.py`: new test
  `test_clicked_widget_hidden_when_run_clears_slot`. Click pill A, expect the
  "Picked A" text to be visible, expect the pills (`get_element_by_key(app,
  "follow_up")`) to be hidden **while the app is still running** (assert
  `data-test-script-state` is `running`, as `test_input_after_spinner_is_visible_during_run`
  does), then `wait_for_app_run` and expect them to be detached. Before the fix this
  fails in all three browsers: pills take focus on press through React Aria.
- `test_displaced_input_keeps_focus` must keep passing in all three browsers. It's the
  key regression guard for the selector change.
- Run with `make run-e2e-test e2e_playwright/element_retention_test.py` after
  `make frontend-fast`. Also rerun `e2e_playwright/st_pills_test.py`,
  `st_segmented_control_test.py`, and `st_data_editor_editing_test.py`, which #17804
  changed for retention.

Manual verification: rerun the probe after the fix.
Expected: `direct` and `replace` show `pills_visible_during_run=False` after a mouse
click, keyboard activation still shows the pills (accepted trade-off), and `refill`
still keeps the DOM node.

## QA

Light QA is warranted because the change affects every retained element. Check
mouse-clicked buttons, pills, checkboxes, and toggles replaced by their own run (hidden
immediately). Check that a typed but uncommitted `text_input` displaced by a fragment
or inserted notice keeps focus and text in all three browsers. Check that a
keyboard-focused button displaced by an insertion keeps focus. Check that
`st.data_editor` displaced while a cell is selected doesn't show a duplicate.

## Outcome

Implemented as planned in [#18072](https://github.com/streamlit/streamlit/pull/18072).
QA ([qa-report.md](qa-report.md)) corrected one claim above: mouse-clicked `st.checkbox`,
`st.radio`, and `st.slider` *do* match `:focus-visible`, because React Aria focuses their
hidden native input from a script after the press. They still stay visible (faded) until
the run ends, as before the fix. The PR lists this as a known gap.

## Screenshots (Chromium, ~800 ms after clicking pill A)

| Mode | Before | After |
|---|---|---|
| `direct` (`st.empty()` slot) | ![before](before-direct.png) | ![after](after-direct.png) |
| `replace` (`st.write` takes the slot) | ![before](before-replace.png) | ![after](after-replace.png) |
