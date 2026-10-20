# Implementation plan: help tooltip reopens and sticks after closing the `st.dialog` it opened (#17562)

Branch: `fix/help-tooltip-sticks-after-dialog-close` (base `develop`)
Issue: https://github.com/streamlit/streamlit/issues/17562
Scope: frontend only (one component change + tests). No backend, proto, docs or AppTest changes.

---

## 1. Bug summary and reproduction notes

`st.button("…", help="…")` that opens an `st.dialog` (centered or `position="left"/"right"`) shows its
help tooltip again after the dialog is closed **with the mouse** (✕ button, click outside, or an inner
button that calls `st.rerun()`). The tooltip then stays visible until the pointer passes over the button
again or the user clicks elsewhere.

Expected: focus that came from a mouse click, or that code moved to the trigger after a mouse interaction
(e.g. a dialog restoring focus on close), must not show the tooltip. Keyboard focus must still show it, and
a touch tap on a help trigger must still show it (mobile users rely on tapping help icons; see #12649).

Phase 1 reproduction (repro app `work-tmp/debug/repro_17562.py`, driver `work-tmp/debug/drive_repro_17562.py`):

| Scenario | Chromium | Firefox | WebKit (macOS) |
| --- | --- | --- | --- |
| Dialog / drawer closed with ✕, outside click, inner `st.rerun()` button | stuck | stuck | not reproducible (buttons are not focused on click, so no focus is restored) |
| Mouse click on a help button / widget help icon without a dialog, then pointer leaves | stuck | stuck | n/a |
| Control: same dialog from a button without `help` | fine | fine | fine |
| Tab onto help button | tooltip shown (must keep) | same | same |
| Touch tap on help icon / help button | tooltip shown and held (must keep) | same | – |

The same mechanism also applies to any other Tooltip trigger that receives focus back from an overlay
(e.g. `st.popover` / `st.menu_button` with `help`, chat-input upload button after the native picker
closes). These are expected to be fixed too; QA should confirm before the PR claims them.

## 2. Root cause

`frontend/lib/src/components/shared/Tooltip/Tooltip.tsx` (`TriggerArea`, lines verified on this branch):

- **L160–164**: `useFocusWithin`'s `onFocusWithin` sets `hasFocusWithinRef.current = true` and calls
  `state?.open(true)` for **every** focus — mouse click, programmatic/restored focus, keyboard.
- **L181–185**: `onPointerLeave` skips `state?.close(...)` while `hasFocusWithinRef.current` is true, so a
  tooltip opened by any focus stays until blur (L165–168).
- Doc comment **L128–134** documents exactly this ("opens/closes the tooltip immediately when any
  descendant receives or loses focus").

The dialog is React Aria's `ModalOverlay` (`frontend/lib/src/components/shared/Modal/styled-components.ts:102`
`StyledDialogOverlay = styled(ModalOverlay…)`, rendered at `Modal.tsx:177`). Its `Overlay` uses a
`FocusScope` with `restoreFocus: true` (`frontend/node_modules/react-aria/dist/private/overlays/Overlay.mjs:45`),
so when the dialog unmounts focus is moved back (by code) to the button that opened it → `onFocusWithin`
→ tooltip opens and is held. Clicking a help trigger without a dialog hits the same path (Chromium and
Firefox focus buttons on mousedown).

Introduced in `717e8a94ac` "Remove `BaseWeb` for `Tooltip` (#15310)".

## 3. Relevant existing patterns

- **React Aria `useTooltipTrigger`** (`frontend/node_modules/react-aria/dist/private/tooltip/useTooltipTrigger.mjs`):
  `onFocus` only opens when `isFocusVisible()` is true. That is the behavior we want to match. Streamlit
  manages tooltip state itself (see the Escape comment at `Tooltip.tsx:268–272`), so we copy that check
  instead of switching to `useTooltipTrigger`.
- **`isFocusVisible()`** (`react-aria/dist/private/interactions/useFocusVisible.mjs`) returns
  `currentModality !== "pointer"`:
  - It is module-global state, updated by document capture listeners for `keydown/keyup` (→ `"keyboard"`;
    modifier-only keys ignored), `pointerdown/move/up` (→ `"pointer"`, including touch), virtual clicks
    and focus events with no preceding user event (→ `"virtual"`, e.g. screen readers).
  - React Aria wraps `HTMLElement.prototype.focus` so programmatic `.focus()` (FocusScope restore) does
    **not** change the modality. Restored focus therefore keeps the modality of whatever closed the dialog:
    mouse → hidden, Escape or keyboard-activated `st.rerun()` button → shown. That matches when the browser
    shows `:focus-visible` (the focus ring), so tooltip-on-focus appears exactly when the focus ring does.
  - Window blur/refocus is ignored (`hasBlurredWindowRecently`), so switching browser tabs back onto a
    mouse-focused trigger no longer reopens the tooltip either.
  - Initial modality is `null` → `isFocusVisible()` is `true` before any interaction (same as today).
- **Import path / module identity**: `isFocusVisible` is not exported from the public `react-aria`
  entry (only `setInteractionModality` and the `useFocusVisible` hook are). It is exported from
  `react-aria/private/interactions/useFocusVisible`, which resolves through `react-aria`'s `"./*"` exports
  entry (types: `dist/types/exports/private/interactions/useFocusVisible.d.ts`). Both that entry and the
  public index re-export the **same** module `dist/private/interactions/useFocusVisible.mjs`, which is
  also the one React Aria's `FocusScope`, `useFocusRing` and `useTooltipTrigger` import. Only one
  `react-aria` copy is installed (`frontend/node_modules/react-aria`, 3.53.1; `react-aria-components`
  pins `react-aria: 3.53.1`). `@react-aria/interactions` is not installed; do not add it, because a
  separate package could carry a separate modality state.
- **Existing private-path imports (tests only today)**: `frontend/vitest.setup.ts:22–25` (with a
  "FRAGILE" note, and a global `beforeEach` that calls `setInteractionModality("pointer")`),
  `DateInput.test.tsx:26`, `NumberInput.test.tsx:19`. No lint rule restricts the path
  (`eslint.config.mjs` `getNoRestrictedImports`), and `knip.json` has nothing that would flag it
  (`react-aria` is already a direct dependency of `frontend/lib`).
- **Tooltip unit test setup** (`Tooltip.test.tsx:46–92`): fake timers, `renderHook(() => useFocusVisible())`
  in `beforeAll`, a `mousemove` dispatch in `beforeEach`, `act(cleanup)` + portal host removal in
  `afterEach`. jsdom 24 has no `PointerEvent`, so React Aria listens to `mousedown/move/up` in tests.
  `user-event` 14 still dispatches `pointerdown` with a real `pointerType` (it assigns the property), so
  React's `onPointerDown(Capture)` sees `"touch"` from `user.pointer({ keys: "[TouchA]", target })`.
  Its touch sequence matches browsers: `pointerdown` → `pointerup` → `pointerleave` → `mousedown` (focus)
  → `click`. Note that `fireEvent.pointerDown(el, { pointerType: "touch" })` does **not** work in jsdom:
  DTL falls back to a plain `Event` and drops `pointerType`.
- **Existing focus tests that must keep passing**: `TooltipIcon.test.tsx` ("shows tooltip content on
  keyboard focus and closes on blur", "closes the tooltip on Escape"), `BaseButtonTooltip.test.tsx`
  ("shows the tooltip immediately on keyboard focus"), and e2e
  `st_slider_test.py::test_help_tooltip_is_keyboard_accessible` (uses `reset_focus` + `tab_until_focused`).
- **E2E helpers**: `reset_hovering`, `reset_focus`, `tab_until_focused`, `get_button`,
  `get_element_by_key` (`e2e_playwright/shared/app_utils.py`); `wait_for_react_stability`
  (`e2e_playwright/shared/react18_utils.py`); `browser_name` fixture branching
  (e.g. `st_dialog_test.py::test_side_drawers_are_resizable`).

## 4. Files to create or modify

| File | Change |
| --- | --- |
| `frontend/lib/src/components/shared/Tooltip/Tooltip.tsx` | Core fix in `TriggerArea` (+ doc comment) |
| `frontend/lib/src/components/shared/Tooltip/Tooltip.test.tsx` | New `describe("focus")` block (7 tests) |
| `frontend/lib/src/components/shared/BaseButton/BaseButtonTooltip.test.tsx` | Reword `afterEach` comment (L71–72) |
| `e2e_playwright/st_dialog.py` | Append a dialog opened from a button with `help` |
| `e2e_playwright/st_dialog_test.py` | New test `test_help_tooltip_does_not_reopen_after_dialog_closes` |

No new files. No snapshot changes expected.

## 5. Implementation steps

### 5.1 `Tooltip.tsx`

This is the final intended shape. It was verified in a work-tmp harness (see 6.4): ESLint
(`import-x/order` included), oxlint `--deny-warnings` and `oxfmt --check` all pass, linted as if it lived
at the real path.

Import (ESLint `import-x/order` wants it between `react-aria` and `react-aria-components`):

```tsx
import { useFocusWithin } from "react-aria"
import { isFocusVisible } from "react-aria/private/interactions/useFocusVisible"
import { TooltipTriggerStateContext } from "react-aria-components"
import { useTooltipTriggerState } from "react-stately"
```

Optional (implementer's call, matches `vitest.setup.ts`): a one-line `//` comment above the private import,
e.g. `// isFocusVisible has no public export; this is the module React Aria's own tooltip uses.` If you add
it, re-run ESLint, because the comment can interact with `import-x/order` grouping.

Doc comment, replacing L128–134 (the "Hover:" paragraph stays as is):

```tsx
 * Focus: useFocusWithin opens the tooltip immediately when focus enters the
 * trigger with keyboard modality or from a touch tap on the trigger, and closes
 * it when focus leaves. Like React Aria's useTooltipTrigger, focus from a mouse
 * click, or moved by code after a mouse interaction (e.g. restored to the
 * trigger when a dialog closes), leaves the tooltip to hover.
 *
 * onPointerLeave does not close a tooltip held open by such focus. This keeps a
 * keyboard user's tooltip open when a mouse passes over the trigger, and keeps
 * a tapped tooltip open after the touch pointer leaves on release.
```

Refs (replacing `hasFocusWithinRef` at L150; the rename matters because the ref no longer means "focus is
within", only "focus within is holding the tooltip open"):

```tsx
  /** Whether focus within the trigger opened the tooltip and holds it open. */
  const isHeldOpenByFocusRef = useRef(false)
  /** Pointer type of the last pointerdown on the trigger, until focus leaves. */
  const pointerDownTypeRef = useRef<string | null>(null)
```

`useFocusWithin` (L160–169):

```tsx
  const { focusWithinProps } = useFocusWithin({
    onFocusWithin() {
      // React Aria reports touch taps as pointer modality, so a tap is detected
      // from the trigger's own pointerdown instead.
      isHeldOpenByFocusRef.current =
        isFocusVisible() || pointerDownTypeRef.current === "touch"
      if (!disabled && isHeldOpenByFocusRef.current) state?.open(true)
    },
    onBlurWithin() {
      isHeldOpenByFocusRef.current = false
      pointerDownTypeRef.current = null
      state?.close(true)
    },
  })
```

JSX: rename the ref in `onPointerLeave`, and add a capture-phase pointerdown handler right after it,
before `onClickCapture`:

```tsx
      onPointerLeave={() => {
        if (!isHeldOpenByFocusRef.current) {
          state?.close(closeImmediatelyOnPointerLeave)
        }
      }}
      onPointerDownCapture={e => {
        pointerDownTypeRef.current = e.pointerType
      }}
```

Design decisions and differences from the Phase 1 prototype (`work-tmp/debug/Tooltip.fixD.tsx`):

- **Capture phase (`onPointerDownCapture`) instead of `onPointerDown`.** A trigger child built on React
  Aria `usePress` stops `pointerdown` propagation (`usePress.mjs:365`), which would hide touch taps from
  a bubble-phase handler. Capture on the wrapper always sees the event, and it matches the existing
  `onClickCapture`.
- **Ref scoped to the trigger's own pointerdown, not the global `getPointerType()`.** Tapping the dialog's
  ✕ would set the global pointer type to `"touch"`, and the restored focus would then reopen the tooltip
  on touch devices.
- **Reset in `onBlurWithin` is required.** It covers re-tapping a trigger that already has focus (e.g. it
  got focus back from the previous dialog). That tap records `"touch"` but fires no `onFocusWithin`, so
  without the reset the next restored focus would reopen the tooltip. A unit test locks this in (6.1 #7;
  the ablation fails it).
- **No extra "clear after read" in `onFocusWithin`.** Phase 1 suggested it, but it is redundant: an
  `onBlurWithin` (which resets) always happens between two `onFocusWithin` calls. It also wouldn't help
  the case it was meant for: after a tap that doesn't focus (iOS Safari), the next focus reads the stale
  value before any clear could run. That stale case only matters if code focuses a trigger that never had
  focus while in pointer modality. Streamlit's focus restoration only targets the element that was focused
  before, so we accept it.
- `pen` is treated like mouse (only `"touch"` holds). Pen hover opens the tooltip as usual.
- Keep the inline arrow handlers so the change matches the surrounding code. No `handle*` extraction.

### 5.2 `BaseButtonTooltip.test.tsx` comment (L71–72)

The comment currently reads: "Drop focus before unhover: pointer leave does not close while focus is
inside the trigger, and an open tooltip keeps React Aria warmed up."

Proposed:

```tsx
      // Drop focus before unhover: pointer leave does not close a tooltip that
      // keyboard focus opened, and an open tooltip keeps React Aria warmed up.
```

### 5.3 Checks

From the repo root: `make frontend-format`, `make frontend-lint`, `make frontend-types`,
`make frontend-knip`, then the targeted unit tests (6.1) and the e2e test (6.2). Finish with `make check`.
Use the Node version from `.nvmrc`. Do **not** run
`make protobuf`.

## 6. Test strategy

### 6.1 Frontend unit tests: `frontend/lib/src/components/shared/Tooltip/Tooltip.test.tsx`

Add `import { setInteractionModality } from "react-aria/private/interactions/useFocusVisible"` (same
pattern as `DateInput.test.tsx:26`). Then add a nested `describe("focus", …)` **inside** the existing
`describe("Tooltip element")` so it inherits its fake-timer, modality and cleanup hooks. Modality
simulation:

- **keyboard**: `await user.tab()`. user-event dispatches `keydown Tab` → modality `"keyboard"`.
- **mouse**: `await user.click(trigger)`. Mouse events → modality `"pointer"`, and the button gets focus.
- **code-moved focus**: `act(() => { setInteractionModality(m); trigger.focus() })`. `.focus()` goes
  through React Aria's prototype wrapper, so modality `m` is kept. `vitest.setup.ts` already primes
  `"pointer"` before each test; the explicit call is for readability.
- **touch**: `await user.pointer({ keys: "[TouchA]", target: trigger })`. Do not use `fireEvent.pointerDown`
  (see section 3).

The block below is the exact code verified in the harness (run `make frontend-format` afterwards; oxfmt
re-wraps the long `it(...)` titles):

```tsx
  describe("focus", () => {
    const renderWithTriggerButton = (): void => {
      render(
        <>
          <Tooltip {...getProps()}>
            <button type="button">trigger</button>
          </Tooltip>
          <button type="button">other</button>
        </>
      )
    }

    it("opens on keyboard focus and stays open when the pointer leaves", async () => {
      const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
      renderWithTriggerButton()

      await user.tab()
      expect(screen.getByRole("button", { name: "trigger" })).toHaveFocus()
      expect(screen.getByTestId("stTooltipContent")).toBeVisible()

      const tooltipTarget = screen.getByTestId("stTooltipHoverTarget")
      await user.hover(tooltipTarget)
      await user.unhover(tooltipTarget)
      act(() => {
        vi.advanceTimersByTime(500)
      })
      expect(screen.getByTestId("stTooltipContent")).toBeVisible()
    })

    it("closes when the pointer leaves after a mouse click focused the trigger", async () => {
      const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
      renderWithTriggerButton()
      const trigger = screen.getByRole("button", { name: "trigger" })
      const tooltipTarget = screen.getByTestId("stTooltipHoverTarget")

      await user.click(trigger)
      act(() => {
        vi.advanceTimersByTime(0)
      })
      expect(trigger).toHaveFocus()
      expect(screen.getByTestId("stTooltipContent")).toBeVisible()

      await user.unhover(tooltipTarget)
      act(() => {
        vi.advanceTimersByTime(500)
      })
      expect(trigger).toHaveFocus()
      expect(screen.queryByTestId("stTooltipContent")).not.toBeInTheDocument()
    })

    it("still opens and closes on hover while a mouse click keeps focus on the trigger", async () => {
      const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
      renderWithTriggerButton()
      const trigger = screen.getByRole("button", { name: "trigger" })
      const tooltipTarget = screen.getByTestId("stTooltipHoverTarget")

      await user.click(trigger)
      await user.unhover(tooltipTarget)
      act(() => {
        vi.advanceTimersByTime(500)
      })
      expect(screen.queryByTestId("stTooltipContent")).not.toBeInTheDocument()

      await user.hover(tooltipTarget)
      // Async advance: the reopened tooltip's Floating UI position update
      // resolves on a microtask, which a sync act() would leave outside act.
      await act(async () => {
        await vi.advanceTimersByTimeAsync(0)
      })
      expect(trigger).toHaveFocus()
      expect(screen.getByTestId("stTooltipContent")).toBeVisible()

      await user.unhover(tooltipTarget)
      act(() => {
        vi.advanceTimersByTime(500)
      })
      expect(screen.queryByTestId("stTooltipContent")).not.toBeInTheDocument()
    })

    it("does not open when code moves focus to the trigger after a pointer interaction", () => {
      renderWithTriggerButton()
      const trigger = screen.getByRole("button", { name: "trigger" })

      // Mirrors a dialog restoring focus to its trigger after a mouse close.
      act(() => {
        setInteractionModality("pointer")
        trigger.focus()
      })
      act(() => {
        vi.advanceTimersByTime(500)
      })

      expect(trigger).toHaveFocus()
      expect(screen.queryByTestId("stTooltipContent")).not.toBeInTheDocument()
    })

    it("opens when code moves focus to the trigger after a keyboard interaction", () => {
      renderWithTriggerButton()
      const trigger = screen.getByRole("button", { name: "trigger" })

      // Mirrors a dialog restoring focus to its trigger after Escape.
      act(() => {
        setInteractionModality("keyboard")
        trigger.focus()
      })
      act(() => {
        vi.advanceTimersByTime(0)
      })

      expect(trigger).toHaveFocus()
      expect(screen.getByTestId("stTooltipContent")).toBeVisible()
    })

    it("opens on a touch tap and stays open after the touch ends", async () => {
      const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
      renderWithTriggerButton()
      const trigger = screen.getByRole("button", { name: "trigger" })

      await user.pointer({ keys: "[TouchA]", target: trigger })
      act(() => {
        vi.advanceTimersByTime(500)
      })

      expect(trigger).toHaveFocus()
      expect(screen.getByTestId("stTooltipContent")).toBeVisible()
    })

    it("does not reopen when code restores focus after tapping an already focused trigger", async () => {
      const user = userEvent.setup({ advanceTimers: vi.advanceTimersByTime })
      renderWithTriggerButton()
      const trigger = screen.getByRole("button", { name: "trigger" })
      const other = screen.getByRole("button", { name: "other" })

      await user.pointer({ keys: "[TouchA]", target: trigger })
      // A second tap does not move focus, as when opening a dialog again
      // from a trigger that got focus back from the previous dialog.
      await user.pointer({ keys: "[TouchA]", target: trigger })
      act(() => {
        other.focus()
      })
      expect(screen.queryByTestId("stTooltipContent")).not.toBeInTheDocument()

      act(() => {
        trigger.focus()
      })
      act(() => {
        vi.advanceTimersByTime(500)
      })

      expect(trigger).toHaveFocus()
      expect(screen.queryByTestId("stTooltipContent")).not.toBeInTheDocument()
    })
  })
```

(In the harness the Tooltip was rendered with explicit props equal to `getProps()`: `Placement.AUTO`,
`<div>Tooltip content text.</div>`, `onMouseEnterDelay={0}`. Using `{...getProps()}` in the real file is
equivalent.)

Coverage vs. the requested cases:

| Requested case | Test |
| --- | --- |
| Mouse-click focus does not stick after pointer leave | #2 |
| Mouse-hover-opened tooltip still closes on pointer leave while trigger has non-visible focus | #3 |
| Programmatic `.focus()` after pointer modality does not open | #4 |
| Keyboard focus opens (and holds through pointer leave) | #1, plus #5 for code-moved focus after keyboard |
| Touch tap opens and is held | #6 |
| Touch ref reset on blur (re-tap of focused trigger) | #7 |

Run:
`cd frontend && yarn test lib/src/components/shared/Tooltip lib/src/components/shared/TooltipIcon lib/src/components/shared/BaseButton`
(and ideally all of `lib`, see 6.4).

### 6.2 E2E: `e2e_playwright/st_dialog.py` + `st_dialog_test.py`

**App code**: append at the very end of `st_dialog.py`, after `dialog_parent_fragment()`:

```python
# Regression coverage for #17562: closing a dialog with the mouse returns focus
# to the button that opened it, which must not reopen the button's help tooltip.
@st.dialog("Dialog opened from help button")
def help_button_dialog() -> None:
    st.write("This dialog was opened from a button with help.")
    if st.button("Done", key="help-button-dialog-done-btn"):
        st.rerun()


if st.button(
    "Open dialog from help button",
    key="help_button_dialog_trigger",
    help="Help for the dialog trigger",
):
    help_button_dialog()
```

Label constraints (verified against the existing tests): avoid "Close" in any new label.
`get_by_label("Close")` is used at `st_dialog_test.py:958/1121`, and
`get_by_test_id("stButton").filter(has_text="Close Dialog")` at L895. `get_button` uses substring
`has_text`, so new labels must not contain existing labels such as "Submit". No test in the file counts
main-page buttons or tooltips, all snapshots target `role=dialog` (panel only), and "Rerun count"
assertions are unaffected, because the new dialog only reruns when it is opened.

**Test** (add near the other dismiss tests; new imports `get_element_by_key`, `reset_focus`,
`reset_hovering`, `tab_until_focused` from `e2e_playwright.shared.app_utils`, and
`wait_for_react_stability` from `e2e_playwright.shared.react18_utils`):

```python
def test_help_tooltip_does_not_reopen_after_dialog_closes(app: Page, browser_name: str):
    """Test that a trigger's help tooltip stays hidden after a mouse close (#17562).

    Closing a dialog returns focus to the button that opened it. That focus must not
    show the button's help tooltip, while keyboard focus still does.
    """
    # Buttons with help render a hidden copy for narrow screens; get_by_role only
    # matches the visible one.
    trigger = get_element_by_key(app, "help_button_dialog_trigger").get_by_role(
        "button", name="Open dialog from help button"
    )
    dialog = app.get_by_test_id(modal_test_id)
    tooltip = app.get_by_test_id("stTooltipContent")

    def close_with_x() -> None:
        dialog.get_by_label("Close").click()

    def close_with_rerun_button() -> None:
        get_button(dialog, "Done").click()

    for close_dialog in (close_with_x, close_with_rerun_button):
        trigger.click()
        expect(dialog).to_be_visible()
        close_dialog()
        expect(dialog).not_to_be_attached()
        wait_for_app_run(app)
        # WebKit does not focus buttons on click, so there is no focus to restore.
        if browser_name != "webkit":
            expect(trigger).to_be_focused()
        reset_hovering(app)
        wait_for_react_stability(app)
        expect(tooltip).not_to_be_attached()

    # Keyboard focus on the same trigger still shows its tooltip.
    reset_focus(app)
    tab_until_focused(app, trigger, max_tabs=100)
    expect(tooltip).to_be_visible()
    expect(tooltip).to_have_text("Help for the dialog trigger")
```

Notes and browser caveats:

- The `to_be_focused()` wait makes sure the restore already happened, so `not_to_be_attached()` is
  meaningful. On current code the tooltip opens on that focus and is held, so the assertion fails after
  the timeout. That is the regression signal on Chromium/Firefox.
- WebKit: no focus restore, so the negative assertions pass trivially. The keyboard positive control runs
  everywhere (`st_slider_test.py::test_help_tooltip_is_keyboard_accessible` shows WebKit tabbing works).
- `max_tabs=100`: the trigger sits after about 40 focusable buttons (header, sidebar, main page), above the
  helper's default of 50. Alternatively, click a nearby non-focusable element (e.g.
  `app.get_by_text("Dialog parent runs:")`) to set the sequential-focus starting point, then call
  `tab_until_focused` with the default. Pick whichever is more stable in local runs.
- The two close paths are distinct code paths: dismiss via ✕ (an outside click takes the same path) vs.
  unmount after `st.rerun()`. The second iteration also covers re-clicking a trigger that already has
  focus. The drawer variant uses the same `ModalOverlay`/`FocusScope` path and is left to the repro driver
  and QA, to keep e2e cost down.
- Run: `make run-e2e-test e2e_playwright/st_dialog_test.py::test_help_tooltip_does_not_reopen_after_dialog_closes`
  (after `make frontend-fast`). Then run the whole `st_dialog_test.py`. Optionally confirm the test fails
  on current code by running it before applying the `Tooltip.tsx` change.
- Also run the other e2e files that exercise tooltip triggers, to catch behavior or snapshot drift:
  `st_button_test.py`, `st_popover_test.py`, `st_menu_button_test.py`, `st_download_button_test.py`,
  `help_tooltip_test.py`, `st_slider_test.py`, `st_dataframe_interactions_test.py`,
  `st_audio_input_test.py`, `st_form_test.py`, `st_page_link_test.py`, `st_markdown_test.py`,
  `st_metric_test.py`, `st_checkbox_test.py`, `st_toggle_test.py`. A static review found none that relies
  on a click holding a tooltip open, and they all assert tooltips via hover.

### 6.3 Verification with the Phase 1 repro driver

1. `make debug work-tmp/debug/repro_17562.py` (note the printed port; frontend hot-reloads the Tooltip change).
2. `STREAMLIT_APP_URL=http://localhost:<port> LABEL=after BROWSERS=chromium,firefox,webkit PYTHONPATH=. uv run python work-tmp/debug/drive_repro_17562.py`
3. Expected `tooltip_visible` after the fix:

| Scenario | Chromium / Firefox | WebKit |
| --- | --- | --- |
| `dialog_x`, `dialog_outside`, `dialog_inner_rerun`, `drawer_x`, `drawer_outside`, `drawer_inner_rerun` | **False** (active element = trigger) | False (active = body) |
| `control_no_help_x` | False | False |
| `plain_help_button_click`, `help_icon_click` (after moving away) | **False** | False |
| `keyboard_tab` | True | True |
| `keyboard_open_escape`, `dialog_escape_after_mouse_open` | True (Escape is keyboard modality, focus ring visible; consistent in both engines, unlike Fix A) | – |
| `touch_tap_help_icon`, `touch_tap_help_button` | **True** | – |
| `touch_dialog_x` | False | – |

4. Add one scenario to the driver to exercise the blur reset in real browsers: `touch_dialog_x_twice`.
   Tap "Open dialog", tap ✕, tap "Open dialog" again (the trigger already has focus), tap ✕. Expect
   `tooltip_visible == False`.
5. Compare `before-*` and `after-*` screenshots in `work-tmp/debug/screens_17562/`.

### 6.4 Pre-verification already done for this plan (work-tmp only, no source edits)

`work-tmp/plan-verify-17562/` contains a vitest harness: `vitest.config.mts` reuses
`frontend/lib/vite.config.ts`, and `node_modules` is a symlink. It holds the current file, the final shape
(`Tooltip.final.tsx`, generated by `make_final.py`) and two ablations. Results:

| Variant | Failing tests (of the 7 in 6.1) |
| --- | --- |
| current `Tooltip.tsx` | #2, #3, #4, #7 (the bug) |
| final shape | none |
| final without `onBlurWithin` ref reset | #7 only |
| final without the touch check (≈ reporter's focus-visible-only Fix A) | #6 only |

`vitest.swap.config.mts` re-ran the **entire `frontend/lib` unit suite** with every `Tooltip.tsx` import
redirected to the final shape: **300 files / 8,875 tests passed, no unhandled errors**
(`work-tmp/plan-verify-17562/full-lib-swap.log`). `frontend/app` only uses Tooltip in `StatusWidget`
(non-focusable connection badge), so it is unaffected. Re-run from `frontend/` with Node 24:
`node node_modules/vitest/vitest.mjs run --config ../work-tmp/plan-verify-17562/vitest.config.mts`.
The harness lives in gitignored `work-tmp`; leave it out of the PR.

## 7. Phase 4 QA: warranted (yes)

It is a user-visible interaction change in a shared component with about 22 consumers (help icons on
every widget, button/popover/menu/download/link/page-link help, dataframe toolbar, chat-input buttons,
camera switch, metric, markdown help), and it depends on browser-specific focus heuristics and touch.
Unit tests and one e2e path cannot cover that matrix. Suggested QA matrix (Chromium + Firefox + WebKit,
plus touch emulation and a narrow viewport):

- `st.dialog` (center, left, right) opened from a help button: close via ✕, outside click, inner
  `st.rerun()` button, Escape, and a keyboard-activated inner button. Tooltip hidden after mouse closes and
  shown after keyboard closes.
- `st.popover` and `st.menu_button` with `help`: open with the mouse, close by outside click / selection.
  The tooltip must not reappear stuck (same bug class; confirm before claiming it in the PR).
- Widget help icons (text input, slider, checkbox, selectbox): hover shows the tooltip; click then move
  away closes it; Tab shows it and keeps it while the mouse passes over; Escape closes it.
- Interactive help with links: hover the icon, move into the tooltip, click the link. Still works after a
  click on the icon.
- Touch (`has_touch` / device emulation): tapping a help icon shows the tooltip and keeps it open until
  tapping elsewhere. Tapping a help button that opens a dialog, then tapping ✕, does not reopen the
  tooltip (twice in a row). Narrow viewport: `BaseButtonTooltip` renders the mobile copy without a
  tooltip; this is unchanged (#12649).
- `st.chat_input(accept_file=True)`: click the upload button, cancel the native picker. The tooltip does
  not pop up stuck.
- Dataframe toolbar: hover/click search, download and fullscreen actions. Tooltips behave as before.
- Screen reader smoke test (VoiceOver on a help icon): virtual modality → tooltip opens on focus.
- Switch browser tabs while a mouse-clicked help trigger has focus, then come back: the tooltip should not
  reopen.

## 8. Risks / open questions

1. **Private import path.** `react-aria/private/interactions/useFocusVisible` is not public API. A React
   Aria upgrade could move it, but that would fail loudly (tsc/vite resolution) rather than silently.
   `vitest.setup.ts` already depends on the same path (with a "FRAGILE" note), so Dependabot bumps would
   surface it anyway. The public alternatives are worse:
   - `useFocusVisible()`/`useFocusRing()` hook state re-renders every trigger on modality changes, and it
     is read through state that can lag the focus event.
   - `@react-aria/interactions` is a separate install and risks a separate modality state.
   - `:focus-visible` (Fix A) breaks touch, differs between engines, and is untestable in jsdom (nwsapi
     treats it like `:focus`).
2. **Module identity.** The fix depends on the private entry sharing state with React Aria's
   FocusScope/keyboard listeners. Verified for 3.53.1 (single install; both entries re-export
   `dist/private/interactions/useFocusVisible.mjs`). In the vite lib build rolldown sees the same file
   path, so it is a single module.
3. **WebKit.** No focus on click, so there was no bug and there is no change. The e2e negative
   assertions are trivially true there; keyboard behavior is still asserted.
4. **Mobile / touch.** Handled by the trigger-scoped `pointerDownTypeRef`. `pen` behaves like mouse. iOS
   Safari doesn't focus tapped buttons, so its behavior is unchanged. The known stale-ref edge (tap without
   focus, followed by code focusing a never-focused trigger in pointer modality) is accepted (see 5.1).
5. **Blast radius / behavior change.** A mouse click no longer pins any tooltip open. After a click, the
   tooltip follows hover (closes on pointer leave, reopens on hover). Some users may have relied on
   "click to pin" with a help icon. The interactive-tooltip path (moving from trigger into the tooltip) is
   unaffected. Full lib unit suite passes; e2e and QA must confirm no snapshot or UX regressions.
6. **Escape after a mouse-opened dialog shows the tooltip.** This is intended, because it is keyboard
   modality and matches the visible focus ring and React Aria. Reviewers may question it; mention it in
   the PR description. If product prefers hidden-on-any-restore, that needs a different design (e.g.
   suppressing open on the first focus after an overlay closes) and is out of scope here.
7. **Initial modality `null` → focus-visible.** Code focusing a trigger before any user interaction still
   opens the tooltip, as it does today.
