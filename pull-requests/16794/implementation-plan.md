# Implementation plan: delay `st.button` help tooltips

**Issue:** [#8686](https://github.com/streamlit/streamlit/issues/8686) — `st.button` - add delay to `help` tooltip
**Branch:** `lukasmasuch/default-delay-8686`
**Scope:** Frontend-only. No protobuf, Python API, docs parameter, or skill/reference updates.

---

## Summary of requirements

### Original request (issue)

Help tooltips on `st.button` appear immediately and cover nearby widgets. The reporter asked for a public `tooltip_delay` parameter (0 = instant; larger values delay show; leaving the pointer before the delay elapses should cancel the tooltip). They also suggested a placement parameter (out of scope).

### User override (this work)

- **Do not** add a public Python/API parameter (`tooltip_delay` or similar).
- Add a **reasonable default hover delay** on button-style help tooltips, matching delays already in the frontend.
- Chosen delay: **500ms**.

### In-scope behavior

- Hovering a button (or other `BaseButtonTooltip` trigger) with `help=` must **not** show the tooltip immediately.
- After the pointer stays on the trigger for **500ms**, the tooltip appears.
- If the pointer leaves before 500ms, the tooltip must **not** appear.
- Keyboard/focus tooltips stay **immediate**. `Tooltip` already opens on focus via `useFocusWithin` → `state.open(true)` (no delay). Do not change that; the issue is pointer hover covering nearby widgets.

### Out of scope

- Public `tooltip_delay` / placement parameters.
- Changing the global `Tooltip` default (`onMouseEnterDelay ?? 200`). Help **icons** are hovered on purpose and should stay snappy.
- Protobuf, Python backend, user-facing docs for a new param.
- `expect_help_tooltip` in `e2e_playwright/shared/app_utils.py` (help-icon tooltips at 200ms, not `st.button`).
- New e2e app scripts.

---

## Architecture (why this is frontend-only)

Streamlit’s `help=` string already travels Python → protobuf → React. `st.button` / download / link / page_link / form submit / popover / menu_button / markdown badges wrap the trigger in `BaseButtonTooltip`, which renders `TooltipIcon` → `Tooltip`.

`Tooltip` uses `useTooltipTriggerState({ delay: onMouseEnterDelay ?? 200, ... })`. Hover calls `state.open(false)` (honors delay). Focus calls `state.open(true)` (immediate). Pointer leave calls `state.close(...)`, which cancels a pending open.

No protocol or script-rerun change: this is a hover-timer on an existing shared wrapper.

```
st.button(..., help="...")  →  Button.proto.help
        →  Button.tsx  →  BaseButtonTooltip  →  TooltipIcon  →  Tooltip
                                                            (delay currently 200ms)
```

---

## Existing patterns (verified)

| Location | Delay | Notes |
|---|---|---|
| `frontend/lib/src/components/shared/Tooltip/Tooltip.tsx` | `onMouseEnterDelay ?? 200` | Global default. Leave this alone. |
| `frontend/lib/src/components/shared/Toolbar/Toolbar.tsx` | `onMouseEnterDelay={1000}` | Comment: 200ms is too fast for clickable toolbar buttons. |
| `frontend/lib/src/components/widgets/ChatInput/fileUpload/ChatFileUploadButton.tsx` | `onMouseEnterDelay={500}` | Clickable button tooltip. **Match this.** |
| `frontend/lib/src/components/widgets/DataFrame/hooks/useTooltips.ts` | `DEBOUNCE_TIME_MS = 600` | Separate glide-data-grid hover debounce, not `Tooltip`. |
| `BaseButtonTooltip.tsx` | **none** (inherits 200ms) | This is the gap. |

**`BaseButtonTooltip` consumers** (all pick up the delay automatically):

- `widgets/Button/Button.tsx`
- `widgets/DownloadButton/DownloadButton.tsx`
- `widgets/Form/FormSubmitButton.tsx`
- `widgets/MenuButton/MenuButton.tsx`
- `elements/LinkButton/LinkButton.tsx`
- `elements/PageLink/PageLink.tsx`
- `elements/Popover/Popover.tsx`
- `elements/Markdown/Markdown.tsx` (single-badge hover tooltip)

Help **icons** (`InlineTooltipIcon` / `WidgetLabelHelpIcon`) keep 200ms.

### Why 500ms, not 1000ms

1. RTL `findBy*` default timeout is 1000ms. A 1000ms delay would flake existing hover+`findByTestId("stTooltipContent")` tests.
2. Matches `ChatFileUploadButton`, the closest clickable-button tooltip.
3. Long enough that accidental hover while aiming to click usually will not show the tooltip.
4. Native browser `title` tooltips are typically ~500ms.
5. Toolbar’s 1000ms is for dense icon chrome, not primary widgets.

---

## Files to create or modify

### Backend / proto / Python API / docs / skills

None.

### Frontend (modify)

- `frontend/lib/src/components/shared/BaseButton/BaseButtonTooltip.tsx`
  - Named constant (e.g. `HELP_TOOLTIP_HOVER_DELAY_MS = 500`).
  - Pass `onMouseEnterDelay={HELP_TOOLTIP_HOVER_DELAY_MS}` to `TooltipIcon`.
  - Short JSDoc/comment: 200ms is too fast for clickable buttons; 500ms matches `ChatFileUploadButton` and typical native `title` delay.

### Frontend tests (create + modify)

- **Create** `frontend/lib/src/components/shared/BaseButton/BaseButtonTooltip.test.tsx`
  - Delay coverage with fake timers (pattern from `TooltipIcon.test.tsx`).
  - Leave-before-delay negative case.
- **Modify** `frontend/lib/src/components/widgets/Button/Button.test.tsx`
  - `"renders with help properly"` currently uses real timers + `findBy` (default 1000ms). After 500ms delay it may still pass but is slow and closer to the timeout. Switch that case to fake timers.

**Do not rewrite** hover+`findBy` tests in DownloadButton, LinkButton, PageLink, Popover, MenuButton, FormSubmitButton, Markdown unless they fail. `findBy`’s 1000ms timeout still covers a 500ms delay (they just wait ~500ms of real time).

### E2E (modify)

- `e2e_playwright/st_button_test.py` — add **one** focused delay test (new function, same file). Reuse the existing help button (`key="help_button_key"` in `st_button.py`). Do **not** create a new e2e script or change `st_button.py`.

Existing hover-and-expect tests should keep passing via Playwright auto-wait:

- `e2e_playwright/st_button_test.py` (`test_button_hover`, `test_wrap_false_help_takes_precedence_over_title`)
- `e2e_playwright/st_download_button_test.py` (`test_show_tooltip_on_hover`)
- `e2e_playwright/st_menu_button_test.py`
- `e2e_playwright/st_page_link_test.py`
- `e2e_playwright/st_form_test.py`
- `e2e_playwright/st_popover_test.py` (`test_show_tooltip_on_hover`)

Do **not** change `expect_help_tooltip` in `app_utils.py`.

---

## Implementation steps (in order)

### 1. Set the delay on `BaseButtonTooltip`

In `BaseButtonTooltip.tsx`:

```tsx
/**
 * Hover delay for help tooltips on clickable buttons. The global Tooltip
 * default (200ms) is too fast here: accidental hover while aiming to click
 * would cover nearby widgets. 500ms matches ChatFileUploadButton and typical
 * native `title` tooltip delay.
 */
export const HELP_TOOLTIP_HOVER_DELAY_MS = 500
```

Export the constant so unit tests share the same value (same idea as DataFrame `DEBOUNCE_TIME_MS`).

Pass it through:

```tsx
<TooltipIcon
  content={help}
  placement={placement || Placement.TOP}
  containerWidth={containerWidth}
  constrainWidth={constrainWidth}
  onMouseEnterDelay={HELP_TOOLTIP_HOVER_DELAY_MS}
>
```

`TooltipIcon` already forwards `onMouseEnterDelay` to `Tooltip`. No changes to `Tooltip.tsx` or `TooltipIcon.tsx`.

Mobile: `StyledTooltipMobile` still renders children without a tooltip; delay is N/A.

### 2. Add `BaseButtonTooltip.test.tsx`

Follow `TooltipIcon.test.tsx` / `Tooltip.test.tsx`:

1. `beforeAll`: `renderHook(() => useFocusVisible())` so React Aria registers global modality listeners.
2. Fake-timer `describe` with `vi.useFakeTimers()` and a `mousemove` on `document` so modality is `'pointer'` (JSDOM uses `mousemove` instead of `pointermove`).
3. `userEvent.setup({ advanceTimers: vi.advanceTimersByTime })`.
4. `afterEach`: `act(() => cleanup())`, then `vi.useRealTimers()` (see `Tooltip.test.tsx` — Floating UI `autoUpdate` must unmount inside `act`).

**Tests:**

1. **No help → children only.** `help` omitted/undefined returns children; no `stTooltipHoverTarget`.
2. **Delay before show.** Hover `stTooltipHoverTarget` → `queryByTestId("stTooltipContent")` is not in the document → `act(() => vi.advanceTimersByTime(HELP_TOOLTIP_HOVER_DELAY_MS))` → `findByTestId("stTooltipContent")` has the help text. Also assert it is still absent after a shorter advance (e.g. 499ms) if that stays cheap.
3. **Leave before delay cancels.** Hover → unhover (`user.unhover`) before 500ms → advance 500ms+ → content still absent. This is the issue’s “If you move the pointer and the delay is still in progress, the tooltip will not be shown at all.”

Render a simple child button, e.g. `<button type="button">Click me</button>`, not the full `Button` widget.

### 3. Update `Button.test.tsx` help case

Isolate `"renders with help properly"` (or a small `describe`) with the same fake-timer + `useFocusVisible` + `mousemove` setup. Keep width assertions; after hover, advance 500ms then assert content.

Do not put fake timers on the whole `Button` file (click/shortcut tests should keep real timers).

### 4. Add one e2e delay assertion in `st_button_test.py`

New test, `app` fixture (not `themed_app` — no extra light/dark runs). Do not add this to `test_button_hover` (that test snapshots and is parametrized by theme).

Sketch (follow `e2e_playwright/AGENTS.md`: `expect` auto-wait, no `wait_for_timeout`):

```python
def test_help_tooltip_is_delayed_on_hover(app: Page):
    """Help tooltip must not appear immediately; it appears after the hover delay."""
    help_button = get_element_by_key(app, "help_button_key")
    tooltip_content = app.get_by_test_id("stTooltipContent")

    reset_hovering(app)
    expect(tooltip_content).not_to_be_attached()

    help_button.hover()
    # Negative: not attached immediately after hover. Playwright passes at once
    # when the locator is already detached; it does not wait out the 500ms delay.
    expect(tooltip_content).not_to_be_attached()
    # Positive: auto-waits until the delayed tooltip is visible.
    expect(tooltip_content).to_be_visible()
    expect(tooltip_content).to_have_text("help text")
```

Notes:

- `not_to_be_attached()` after hover is the required “must NOT happen” check. If the tooltip still opened instantly, this fails.
- `to_be_visible()` then waits up to the default timeout (~5s) for the 500ms delay. No `wait_for_timeout`.
- Leave-before-delay is **unit-tested** with fake timers. An e2e unhover-before-500ms would need a sleep and is flaky; skip it in e2e.
- Existing `test_button_hover` still `hover()` + `expect(...).to_be_visible()` + snapshot; auto-wait covers 500ms. No snapshot update expected if the tooltip is already waited on.

### 5. Run checks

After implementation:

1. Frontend unit tests:

   ```bash
   cd frontend && yarn test lib/src/components/shared/BaseButton/BaseButtonTooltip.test.tsx
   cd frontend && yarn test lib/src/components/widgets/Button/Button.test.tsx
   ```

   Optionally smoke neighboring hover+`findBy` files if anything looks timeout-sensitive.

2. `make check` (checking-changes skill). Includes format/lint/types/unit tests on uncommitted files.

3. Optional e2e (not in default `make check`):

   ```bash
   make run-e2e-test e2e_playwright/st_button_test.py
   ```

   If CI later fails sibling hover tests, run those files the same way. Snapshot mismatches can be ignored unless a tooltip snapshot is actually wrong.

---

## Key decisions and trade-offs

| Decision | Choice | Why |
|---|---|---|
| Public API param | **No** | User override. Avoids proto, docs, and per-app knobs for a papercut. |
| Where to set delay | **`BaseButtonTooltip` only** | One change covers all button-like `help=` tooltips. Help icons stay at 200ms. |
| Delay value | **500ms** | Matches `ChatFileUploadButton`; safer for existing `findBy` (1000ms); native-title-like. |
| vs 1000ms (toolbar) | Rejected | Would flake RTL `findBy`; too slow for primary widgets. |
| vs bumping global 200ms | Rejected | Help icons should stay snappy. |
| Named constant | **Yes, exported** | Comment + tests stay in sync if the value is tweaked. |
| Keyboard delay | **Unchanged (immediate)** | Existing `Tooltip` focus path; issue is pointer hover. |
| Rewrite all widget unit tests | **No** | 500ms < 1000ms `findBy` timeout. Only speed up `Button.test.tsx`. |
| New e2e script | **No** | Add one test to `st_button_test.py`. |
| `expect_help_tooltip` | **Unchanged** | Help-icon path (200ms), not `st.button`. |
| Leave-before-delay in e2e | **No** | Needs a sleep; cover in unit tests with fake timers. |

**Residual risk:** Other widget unit tests will each wait ~500ms of real time on hover+`findBy`. Acceptable. If any flake at 1000ms (slow CI), convert that file to fake timers like `Button.test.tsx`.

**Race (e2e negative assert):** `not_to_be_attached()` after `hover()` only fails if 500ms of wall time elapses before the assertion. Unlikely. Do not add `wait_for_timeout` to “make it more immediate.”

---

## Test strategy

### Unit (Vitest + RTL) — primary

| Case | Where | How |
|---|---|---|
| Tooltip hidden until 500ms | `BaseButtonTooltip.test.tsx` | Fake timers: hover → absent → advance 500ms → present |
| Leave before delay cancels | `BaseButtonTooltip.test.tsx` | Hover → unhover → advance 500ms → still absent |
| No `help` passthrough | `BaseButtonTooltip.test.tsx` | No hover target |
| Button still shows help | `Button.test.tsx` | Fake timers; keep width + text assertions |

Do not add delay cases to `Tooltip.test.tsx` / `TooltipIcon.test.tsx` unless forwarding regresses; `TooltipIcon` already tests `onMouseEnterDelay={500}` forwarding.

### E2E (Playwright) — one focused check

| Case | Where | How |
|---|---|---|
| Not immediate, then visible | `st_button_test.py` | `hover()` → `not_to_be_attached()` → `to_be_visible()` |
| Existing hover tests | Several `st_*_test.py` | Unchanged; auto-wait |

Use `stTooltipContent`, not `get_by_text("help text")`, for the delay test (stable, matches `app_utils`).

### Not required

- Python unit / typing tests (no API change).
- Proto compile.
- Docs / changelog for a user-facing param.
- Skill/reference updates.
- Cross-widget e2e delay matrix (one `st.button` test is enough; same wrapper).

---

## Implementation checklist

- [ ] `HELP_TOOLTIP_HOVER_DELAY_MS = 500` + `onMouseEnterDelay` in `BaseButtonTooltip`
- [ ] `BaseButtonTooltip.test.tsx` (delay + leave-before-delay + no-help)
- [ ] `Button.test.tsx` help case on fake timers
- [ ] `test_help_tooltip_is_delayed_on_hover` in `st_button_test.py`
- [ ] Targeted frontend unit tests
- [ ] `make check`
- [ ] Optional: `make run-e2e-test e2e_playwright/st_button_test.py`
