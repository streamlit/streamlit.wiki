# Plan: restore in-place `st.toast` updates (#17522)

Branch: `fix/toast-update-in-place` | Scope: frontend only (no backend or proto change)

## 1. Bug summary and repro

`msg = st.toast(...); msg.toast(...)` no longer updates the toast. This regressed in 1.59 (#15523, BaseWeb to react-aria), and #16498 made it worse.

```python
def cook_breakfast():
    msg = st.toast("Gathering ingredients...")
    time.sleep(1)
    msg.toast("Cooking...")
    time.sleep(1)
    msg.toast("Ready!", icon="🥞")
if st.button("Cook breakfast"):
    cook_breakfast()
```

- **Observed:** "Gathering ingredients..." shows, never changes, and expires about 4s after the click. Clicking again while it is still visible shows nothing new, because the second run's toast is de-duped away.
- **Expected (1.58 and the docstring):** the same toast changes to "Cooking..." and then to "Ready!" with 🥞. Each update restarts the auto-hide timer. An update to a toast that has already expired or been dismissed is not shown.
- Repro scripts:
  - `work-tmp/debug/toast_update_repro.py`: the docs example, plus "Same content re-emit" and "Rerun noop" buttons.
  - `work-tmp/debug/toast_update_probe.py`: a Playwright probe with the scenarios `update`, `reclick`, `same` and `noop_rerun`.

## 2. Root cause

- **Backend** (`lib/streamlit/elements/toast.py:174-185`): enqueues the toast with `has_one_shot_effect=True`. The returned DG is locked to the same delta path, so `msg.toast()` sends a new delta to that path in the same run. This works correctly.
- **Render tree:**
  - `AppRoot.ts:248-271` creates a new `ElementNode`. Payload reuse is off for one-shot elements (`canReuseElementPayload`, line 64).
  - `ElementNodeRenderer.tsx:687-695` renders `<Toast key={node.scriptRunId} toastId={deltaPath.join("-")}>`. Toasts have no element id, so the Block key is index-based. As a result:
    - Within one run, the **same** `Toast` instance receives a new `element` prop.
    - On a rerun, the Toast remounts (new key).
  - `ClearStaleNodeVisitor` never prunes toast nodes, so a toast that is not re-emitted stays mounted with unchanged props.
- **Toast component** (`Toast.tsx:44-93`): it uses a single `useEffect(..., [])`, so it **never reacts to new props**. On a remount, the de-dupe at lines 70-74 returns early when any visible toast has the same `toastId`, even if the content differs. `StreamlitToastItem` renders `toast.content`, which is a snapshot taken when the toast was added.
- **react-aria** `UNSTABLE_ToastQueue` (react-stately 3.51.0, react-aria-components 1.22.1):
  - It has no update API. Its methods are `add` (returns a key), `close`, `pauseAll`, `resumeAll`, `clear` and `subscribe`.
  - `QueuedToast` publicly types `content`, `key`, `timeout` and `timer`.
  - `add` uses `unshift` (newest first). Each toast's timer starts on item mount (`useToast` → `timer.reset(timeout)`).

## 3. Relevant existing patterns

- **The Toast effect syncs with an external store.** This is a valid use of an effect. Keep:
  - no unmount cleanup (#7740);
  - the early return for the sidebar error (the error is rendered).
- **Unit tests** (`Toast.test.tsx`):
  - `vi.useFakeTimers()` in `beforeEach`. `afterEach` closes all `toastQueue.visibleToasts` and flushes and clears timers.
  - `render` from `~lib/test_util`, with `createContainer()` (a `ToastRegion` over the shared `toastQueue`) next to `<Toast>`.
  - `getProps(elementProps, toastId)` defaults to `duration: 0` (persistent).
  - Toasts are queried with `getByRole("alertdialog")`. Timers are advanced with `act(() => vi.advanceTimersByTime(ms))`. Closing uses `userEvent.setup({ advanceTimers: vi.advanceTimersByTime })`.
- **E2E** (`st_toast_test.py`):
  - Toasts are located by content (`get_by_test_id("stToast").filter(has_text=...)`), because stacking order is not a contract.
  - `click_button` waits for the run to finish. To watch intermediate states, use `get_button(app, ...).click()` without waiting (the `st_spinner_test.py` pattern).
  - `_STARTUP_TOAST_COUNT = 2` counts the two unconditional startup toasts. They are re-emitted, unchanged, on every full rerun.
- Playwright 1.64 `expect` polls immediately, then backs off over 20, 50, 100, 100 and 500 ms, then repeats every 500 ms. A 1s window is therefore polled at least once.
- Markdown does not apply smart punctuation, so `"..."` renders literally (confirmed in `work-tmp/debug/update_2.5s.png`).

## 4. Files to modify

| File | Change |
| --- | --- |
| `frontend/lib/src/components/elements/Toast/Toast.tsx` | Reconcile with the queue on content changes (main fix) and rewrite the comments |
| `frontend/lib/src/components/elements/Toast/toastQueue.ts` | Reword the `toastId` JSDoc ("de-dupe" becomes "reconcile": keep if identical, replace if changed) |
| `frontend/lib/src/components/core/Block/ElementNodeRenderer.tsx` | Reword the two toast comments (lines ~689-694) to say keep or replace instead of de-dupe |
| `frontend/lib/src/components/elements/Toast/Toast.test.tsx` | Add the new tests (section 6) |
| `e2e_playwright/st_toast.py` | Add the "Cook breakfast" button at the end |
| `e2e_playwright/st_toast_test.py` | Add `test_toast_updates_in_place` |

No changes are needed in:
- `lib/streamlit/elements/toast.py`. The docstring ("If a toast has already disappeared or been dismissed, the update will not be seen") already matches the new behavior. See open question 1.
- Protos, AppTest, typing tests or snapshots.

## 5. Implementation steps

1. **`Toast.tsx`:**
   - Compute `icon` (normalized: `element.icon || undefined`) and `timeout` during render. Add two module-level helpers:
     - `getToastTimeout(duration)`: `null`/`undefined` gives 4000 ms, `0` gives `undefined` (persistent), `n` gives `n * 1000`.
     - `hasSameContent(toast, content, timeout)`: compares `content.body`, `content.icon` and `toast.timeout`.
   - Add `hasSyncedRef = useRef(false)` with a JSDoc.
   - The effect deps are `[body, icon, timeout, toastId, theme.inSidebar]`. All are primitives, so a re-render with an identical new proto object does not re-run the effect. Remove the `eslint-disable` for exhaustive-deps.
   - Logic:
     1. In the sidebar: return. The error alert is rendered and the ref is not touched.
     2. Record `isFirstSync = !hasSyncedRef.current`, then set the ref to `true`.
     3. Look up `existing = toastQueue.visibleToasts.find(t => t.content.toastId === toastId)`.
     4. If `existing` has the same content: no-op. This covers a rerun re-emit (it keeps its timer, per #16498) and StrictMode's second mount effect.
     5. If `existing` has different content: `toastQueue.close(existing.key)`, then add.
     6. If there is no `existing` and this is not the first sync: no-op. The toast expired or was dismissed, so the update is not shown.
     7. If there is no `existing` and this is the first sync: add.
2. Rewrite the comments so they describe current behavior only:
   - Remove "intentional suppression of different content" (lines 64-69) and "never receives updated props" (lines 89-93).
   - Keep and reword the dialog-interleave caveat. An index shift can now briefly duplicate **or replace** a toast. It is rare and self-healing.
3. Reword the comments in `toastQueue.ts` and `ElementNodeRenderer.tsx`. `ClearStaleNodeVisitor.ts` ("overwritten in place when a toast is re-emitted at the same delta path") is still accurate.
4. Add the tests (section 6). Then run the targeted Vitest file, `make frontend-fast`, the E2E file, and `make check`.

**Sketch:**

```tsx
import { memo, type ReactElement, useEffect, useRef } from "react"

import type { QueuedToast } from "react-aria-components/Toast"

import type { Toast as ToastProto } from "@streamlit/protobuf"
import { isNullOrUndefined } from "@streamlit/utils"
// ...AlertElement, Kind, useEmotionTheme unchanged

import { type StreamlitToastContent, toastQueue } from "./toastQueue"

/** Auto-hide timeout used when the toast has no explicit duration. */
const DEFAULT_TIMEOUT_MS = 4_000

/**
 * Converts the proto `duration` (seconds) to a react-aria timeout (ms).
 * A duration of 0 means "until dismissed", which react-aria expresses as no timeout.
 */
function getToastTimeout(duration: number | null | undefined): number | undefined {
  if (isNullOrUndefined(duration)) {
    return DEFAULT_TIMEOUT_MS
  }
  return duration === 0 ? undefined : duration * 1_000
}

/** Whether a queued toast already shows this body, icon, and timeout. */
function hasSameContent(
  toast: QueuedToast<StreamlitToastContent>,
  { body, icon }: StreamlitToastContent,
  timeout: number | undefined
): boolean {
  return (
    toast.content.body === body &&
    toast.content.icon === icon &&
    toast.timeout === timeout
  )
}

function Toast({ element, toastId }: Readonly<ToastProps>): ReactElement | null {
  const { body } = element
  const icon = element.icon || undefined
  const timeout = getToastTimeout(element.duration)
  const theme = useEmotionTheme()
  /**
   * Whether this instance has already synced its toast to the queue. Later
   * syncs are `msg.toast()` updates within the same run, which must not revive
   * a toast that already expired or was dismissed.
   */
  const hasSyncedRef = useRef(false)

  useEffect(() => {
    if (theme.inSidebar) {
      return
    }

    const isFirstSync = !hasSyncedRef.current
    hasSyncedRef.current = true

    const content: StreamlitToastContent = { body, icon, toastId }
    // toastId is the delta path, so it identifies "this st.toast() call
    // position": a rerun remounts this component (keyed by scriptRunId) at the
    // same toastId, and msg.toast() updates the same instance in place.
    // <Dialog-interleave caveat, reworded: an index shift can briefly
    //  duplicate or replace a toast; rare and self-healing.>
    const existing = toastQueue.visibleToasts.find(
      toast => toast.content.toastId === toastId
    )

    if (existing) {
      // Same content (e.g. an unconditional st.toast() re-emitted on rerun):
      // keep the visible toast and its running timer.
      if (hasSameContent(existing, content, timeout)) {
        return
      }
      // New content (msg.toast() update, or a rerun emitting different content
      // here): replace the toast, which also restarts its timer with the new
      // duration. react-aria's queue has no in-place update.
      toastQueue.close(existing.key)
    } else if (!isFirstSync) {
      // The toast expired or was dismissed before this update arrived.
      return
    }

    // Intentionally no unmount cleanup (unchanged #7740 comment).
    toastQueue.add(content, { timeout })
  }, [body, icon, timeout, toastId, theme.inSidebar])

  // ...sidebarErrorMessage / return unchanged
}
```

**Notes:**
- `close` and then `add` run synchronously inside one passive effect, so React renders once with the final snapshot. `ToastRegion` (which renders null at 0 toasts) does not unmount in between.
- React 18.3.1 StrictMode keeps refs across the simulated unmount and remount. The second mount effect hits rule 1 (same content), so nothing is added twice. StrictMode does not double-invoke effects on prop updates.

## 6. Test strategy

### Unit tests (Vitest, `Toast.test.tsx`)

Add small helpers next to `renderComponent`. Both pass an explicit `key` (a run id) to `<Toast>` so a test can model either a same-run update (same key) or a rerun remount (new key).

```tsx
const renderToast = (props: ToastProps, runId = "run-1"): RenderResult =>
  render(<>{createContainer()}<Toast key={runId} {...props} /></>)
const rerenderToast = (rerender: RenderResult["rerender"], props: ToastProps, runId = "run-1"): void =>
  rerender(<>{createContainer()}<Toast key={runId} {...props} /></>)
```

New tests. Each pairs a positive assertion with a negative one.

1. **Same instance, new body.** Render "Gathering ingredients...", then rerender the same key with "Cooking...". Expect exactly 1 `alertdialog` with "Cooking...", and `queryByText("Gathering ingredients...")` is not in the document.
2. **Same instance, new icon.** Rerender with `body: "Ready!", icon: "🥞"`. The toast contains "🥞", does not contain "🐶", and the count is 1.
3. **Identical rerender keeps the timer** (`it.each` over same key and new key, i.e. same-run and rerun):
   - Render with `duration: 1`, then advance 600 ms.
   - Rerender with a new `ToastProto` that has identical values.
   - Expect 1 toast. Advance 500 ms and expect no toast (the timer was not restarted).
4. **An update restarts the timer:**
   - Render with `duration: 1`, then advance 600 ms.
   - Rerender (same key) with a new body.
   - Advance 600 ms: still visible, with the new body. Advance 500 ms more: gone.
5. **An update after dismissal is not revived:** Click Close and flush timers, then rerender (same key) with a new body. No `alertdialog`, and `queryByText(newBody)` is null.
6. **An update after expiry is not revived:** Use `duration: 1` and advance 1100 ms, then rerender (same key) with a new body. No toast.
7. **A rerun remount with different content replaces the toast:** Render "Ready!", then rerender with key `run-2` and "Gathering ingredients...". Expect exactly 1 toast with the new body; "Ready!" is gone.
8. **A rerun remount after expiry shows the toast again:** Expire it, then rerender with key `run-2` and the same content. 1 toast. This guards that the `hasSyncedRef` gate is per instance.
9. **A duration change alone is applied:** Render with `duration: 0` (persistent), then rerender (same key) with the same body and `duration: 1`. Visible at 900 ms, gone after 1100 ms.
10. **Distinct toastIds are unaffected:** Render `event-0` "A" and `event-1` "B", then update `event-0` to "A2". 2 toasts: "A2" and "B". "A" is gone.
11. **StrictMode:** Render inside `<StrictMode>`, which gives 1 toast. Rerender inside StrictMode with a new body, which gives 1 toast with the new body.

Existing tests stay unchanged and must pass, in particular:
- "keeps the toast visible after the Toast component unmounts"
- "de-dupes a second toast added with the same toastId"
- "shows separate toasts for distinct toastIds"
- the sidebar test
- "auto hides based on duration seconds"

Also run `StreamlitToastItem.test.tsx`, `ClearStaleNodeVisitor.test.ts` and `AppView.test.tsx`.

```bash
cd frontend && PATH=/Users/lmasuch/.local/share/mise/installs/node/24/bin:$PATH yarn test lib/src/components/elements/Toast/ lib/src/render-tree/visitors/ClearStaleNodeVisitor.test.ts app/src/components/AppView/AppView.test.tsx
```

### E2E (`st_toast.py` / `st_toast_test.py`)

**App:** add `import time` at the top, and append this **after** `st.button("Trigger dialog", ...)`. It is the docs example verbatim.

```python
def cook_breakfast() -> None:
    msg = st.toast("Gathering ingredients...")
    time.sleep(1)
    msg.toast("Cooking...")
    time.sleep(1)
    msg.toast("Ready!", icon="🥞")


if st.button("Cook breakfast"):
    cook_breakfast()
```

**Impact on existing tests: none.**
- The toasts only appear behind the button, so `_STARTUP_TOAST_COUNT` stays 2.
- There is no full-app snapshot. The snapshots cover single toasts and the dialog only.
- Each test loads a fresh page, so the shared queue state cannot leak between tests.
- On a "Cook breakfast" run, the two startup toasts are re-emitted unchanged and stay as they are (rule 1).
- The `mega_tester_app` is not involved.

**Test** (add `import re`; import `wait_for_app_run` from conftest and `get_button` from app_utils):

```python
def test_toast_updates_in_place(app: Page):
    """Test that msg.toast() updates the existing toast in place (#17522)."""
    breakfast_toast = app.get_by_test_id("stToast").filter(
        has_text=re.compile(r"Gathering ingredients|Cooking|Ready!")
    )
    # A single-element text assertion also fails if the updates stack up.
    toast_text = breakfast_toast.get_by_test_id("stToastText")

    # Don't wait for the run so the intermediate updates can be observed.
    get_button(app, "Cook breakfast").click()
    expect(toast_text).to_have_text("Gathering ingredients...")
    expect(toast_text).to_have_text("Cooking...")
    expect(breakfast_toast).to_contain_text("🥞Ready!")
    wait_for_app_run(app)
    # Each update replaced the toast instead of stacking a new one.
    expect(breakfast_toast).to_have_count(1)

    # Clicking again while "Ready!" is still visible restarts the sequence in
    # the same toast instead of being swallowed.
    get_button(app, "Cook breakfast").click()
    expect(toast_text).to_have_text("Gathering ingredients...")
    expect(breakfast_toast).to_have_count(1)
    wait_for_app_run(app)
    expect(breakfast_toast).to_contain_text("🥞Ready!")
    expect(breakfast_toast).to_have_count(1)
```

- It takes about 4s and runs in all browsers. There is no snapshot.
- **Flake risk:** each intermediate state lasts about 1s, which is polled at least once at 500 ms intervals. If CI flakes, raise the app sleeps to 2s (as `st_spinner.py` does) rather than adding `wait_for_timeout`.

```bash
PATH=/Users/lmasuch/.local/share/mise/installs/node/24/bin:$PATH make frontend-fast
make run-e2e-test e2e_playwright/st_toast_test.py
```

### Manual verification (`debugging-streamlit`)

Start the app with `PATH=…node/24/bin:$PATH make debug work-tmp/debug/toast_update_repro.py`. Then run the probe for each scenario with `STREAMLIT_APP_URL=<printed url> uv run python work-tmp/debug/toast_update_probe.py <scenario>`.

| Scenario | Expected |
| --- | --- |
| `update` | Exactly one toast at all times. The text goes "Gathering ingredients..." (t≈0), then "Cooking..." (t≈1s), then "Ready!" with 🥞 (t≈2s), and expires at about 6s. The probe's `id` changes on each update, which is expected: close+add remounts the `<li>`. |
| `reclick` | The second click (about 2.8s, while "Ready!" is showing) replaces it with "Gathering ingredients...". Still one toast. The sequence completes again. |
| `same` | "Same content" shows once. The identical update does not restart it, so it expires about 3s after the click. |
| `noop_rerun` | An unrelated rerun at about 2.5s leaves "Ready!" untouched. It expires at about 6s (not restarted, not duplicated). |

Also check the following:
- The dev server runs in StrictMode, so there must be no double toast on first show.
- Run the existing toast flows: Three cheers (stacks 3), toast + `st.rerun()` (#7740), toast from a dialog, and the startup toasts not restarting on rerun.

## 7. Phase 4 QA

**Yes, warranted.** The change is user-visible, timing-dependent UI behavior that touches a regression-prone area (#7740, #16498). QA should cover:
- the docs example;
- re-clicking while visible;
- dismissing mid-sequence (the update must not be revived);
- hovering the toast during updates;
- `duration="infinite"` followed by an update to the default duration (it must auto-hide);
- distinct stacked toasts;
- an unconditional toast across reruns;
- toast plus `st.rerun()`;
- a toast inside a dialog or fragment;
- light and dark themes;
- keyboard focus on a toast while it updates.

## 8. Risks and open questions

**Trade-offs of close+add** (record in the PR description):
- An updated toast moves to the newest position in the stack.
- Its item remounts, which resets the "view more" expanded state.
- Screen readers re-announce it, which is arguably desirable for an update.
- If the toast had keyboard focus, react-aria moves focus to a neighbouring toast, or out of the region in pointer modality.
- If the region is hovered when an update arrives, the replacement's timer runs. Hover-pause only applies on hover start, the same as for any newly added toast.

**Behavior changes:**
- **Position identity now replaces instead of suppressing.** A different toast emitted at the same delta path in a later run replaces a still-visible one. This matches 1.58, which unmounted and re-showed the toast. It reverses #16498's behavior note that a re-emitted toast "keeps its original content", but not the part about keeping its timer: identical re-emits still keep their timer. It also fixes `if A: st.toast("A")` / `if B: st.toast("B")`, where B used to be swallowed while A was visible.
- **Dialog interleave caveat:** an index shift can now briefly replace the wrong toast, not just duplicate it. It is still rare and self-healing, and is documented in the comment.
- **Duration on update:** the update's own `duration` is applied. 1.58 restarted with the original duration. The backend always sends an explicit duration, and the Python default is `"short"` (4s). So `msg.toast("Done!")` after `st.toast(..., duration="infinite")` auto-hides after 4s, and an update to a `"long"` toast without `duration` gets 4s.
- **Unchanged:** an identical toast re-emitted by a new user action within its lifetime still does not restart its timer. This is the #16498 behavior and is out of scope.

**Open questions:**
1. Should the `st.toast` docstring (Example 3) say that each update restarts the display timer using the update's `duration`? Not required for the fix. Leave it unless reviewers want it.
2. The E2E intermediate-state timing (1s windows). The fallback is 2s sleeps.
