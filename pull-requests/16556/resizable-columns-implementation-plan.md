---
title: Implementation plan — `resizable` parameter for `st.columns`
spec: work-tmp/resizable-columns-product-spec.md
prior_art: work-tmp/pr-14547.diff (draft PR #14547, March 2026 — does NOT apply cleanly)
created: 2026-08-18
---

# Implementation plan: `resizable` parameter for `st.columns`

## 1. Requirements summary

From `work-tmp/resizable-columns-product-spec.md`:

| # | Requirement | Notes |
|---|---|---|
| R1 | `resizable: bool = False`, keyword-only, on `st.columns` | Boolean chosen over `resize_mode` enum (spec §Alternatives) |
| R2 | Drag the border between two adjacent columns to resize | Purely client-side, **no rerun**, no widget state |
| R3 | Hover indicator: vertical line fades in over 150 ms; cursor `col-resize` | |
| R4 | Drag adjusts **only** the two adjacent columns; the pair's total width is preserved; other columns unchanged | |
| R5 | Double-click the handle resets to original `spec` proportions | |
| R6 | Minimum column width 64 px | |
| R7 | Keyboard: `ArrowLeft` / `ArrowRight` resize in 10 px steps when the handle is focused | |
| R8 | A11y: `role="separator"`, `aria-orientation="vertical"`, `aria-valuenow/min/max`, visible focus indicator | |
| R9 | Below `theme.breakpoints.columns` (640 px) columns stack and handles are hidden; they reappear when widened | |
| R10 | Widths live in React state for the session; reset on refresh, on column-config change (different spec/count), and on stack↔unstack | |
| R11 | Single column → no handle; nested columns keep independent state; `gap=None` still shows a handle at the boundary; touch devices work; rapid dragging is throttled | |

### Requirement gap found during research (must be handled)

`st.columns` gained a **`wrap: bool = True`** parameter after the spec was written
(`lib/streamlit/elements/layouts.py:451`, `:516-522`). With `wrap=False` the columns
**never stack** — they shrink to a `min-width: 8rem` floor and the row scrolls horizontally
(`frontend/lib/src/components/core/Block/styled-components.ts:175-184`). R9 must therefore be
expressed as "hidden **while stacked**", where stacked ⇔ `wrap === true && viewportWidth <= 640`,
not simply "viewport <= 640". The old draft predates `wrap` entirely.

---

## 2. Current state of the code (existing patterns found)

### 2.1 Protobuf

`proto/streamlit/proto/Block.proto`

```
55  message FlexContainer {
56    bool border = 1;
57    streamlit.GapConfig gap_config = 2;
58    float scale = 3;
65    Direction direction = 4;
66    bool wrap = 5;
75    Justify justify = 7;      // NOTE: field 6 is unused (was `direction` before PR #11383 renumbered it)
84    Align align = 8;
85  }
87  message Column {
88    double weight = 1;
95    VerticalAlignment vertical_alignment = 3;
96    bool show_border = 4;
98    optional streamlit.GapConfig gap_config = 5;
100   reserved 2;
101 }
```

`weight` is already a **normalized fraction** (`layouts.py:706` divides each weight by the total),
which is the key enabler for the fraction-based design below.

### 2.2 Backend

- `lib/streamlit/elements/layouts.py:442-706` — `columns()`. Signature at `:443-452`,
  `wrap` validation at `:662-663` (`StreamlitValueError`), per-column proto factory
  `column_proto()` at `:681-690`, row-level flex-container proto at `:692-699`.
- `lib/tests/streamlit/elements/layouts_test.py:43` — `ColumnsTest(DeltaGeneratorTestCase)`.
  Closest patterns: `test_columns_with_border` (`:313`), `test_columns_wrap` (`:355-366`),
  `test_columns_wrap_default_omitted` (`:368-373`), `test_columns_with_invalid_wrap` (`:375-386`).
- `lib/tests/streamlit/typing/columns_types.py:47-49` — `wrap` typing assertions; the file is
  mypy-only (all inside `if TYPE_CHECKING:`), calls `LayoutsMixin().columns`.
- `lib/streamlit/testing/v1/element_tree.py:2354-2385` — `Column` block surfaces only
  `weight` and `gap`, so **no AppTest change is needed** (the flag lives on the row anyway).

### 2.3 Frontend — Block rendering

- `frontend/lib/src/components/core/Block/Block.tsx:155-236` — `FlexBoxContainer`: renders
  `StyledFlexContainerBlock` for every container, reads `wrap` (`:171`), gap (`:181`), and
  attaches `scrollContainerRef` from `useScrollToBottom` (`:162`, `:227`). **The ref object is
  returned unconditionally regardless of `activateScrollToBottom`**
  (`frontend/lib/src/hooks/useScrollToBottom.ts:62-65`, `:260`), so it is a ready-made handle on
  the row's DOM node that we can reuse for measurement without introducing ref-merging (there is
  no `mergeRefs` utility in the repo).
- `Block.tsx:404-421` — the **single existing column render path** inside `BlockNodeRenderer`.
  It already reads `flexContext?.wrap` for the `$wrap` prop.
- `Block.tsx:71-112` — `ChildRenderer` memoizes `RenderNodeVisitor.collectReactElements` on
  `[node, …singletons]`. Because the returned element array is referentially stable across
  re-renders that do not change `node`, React bails out of re-rendering column subtrees. This is
  what makes per-frame re-renders of `StyledColumn` cheap.
- `Block.tsx:120-149` — `ContainerContentsWrapper` (the `stVerticalBlock` inside each column).
- `frontend/lib/src/components/core/Block/RenderNodeVisitor.tsx:78-95` — `visitBlockNode` keys
  children by `deltaBlock.id` or positional index. **`st.columns` never sets an `id` on columns**
  (`layouts.py:681-690`), so columns are keyed positionally — there is no stable per-column
  identifier we can use as a state key. Node object identity is the only handle we have.
- `frontend/lib/src/components/core/Layout/utils.ts:26-40` — `getDirectionOfBlock`.
- `frontend/lib/src/components/core/Layout/FlexContext.tsx:43-128` — the model to copy for a new
  context: `createContext<T | null>(null)` + a provider component with a `useMemo`'d value.

### 2.4 Frontend — styling

- `styled-components.ts:28-55` — `translateGapWidth(gap: streamlit.IGapConfig, theme)`
  (module-private; the new handle styled component must live in this same file to use it).
  `gap` is now `streamlit.IGapConfig`, **not** `streamlit.GapSize` as in the old draft.
- `styled-components.ts:147-217` — `StyledColumn`. Props are now
  `{ weight, gap: IGapConfig, showBorder, verticalAlignment, $wrap }`. Width is
  `calc(weight*100% - gapWidth)` with `flex: 1 1 <width>`; the `$wrap` branch (`:175-184`) holds
  the 640 px media query.
- `utils.ts:187-198` — `getColumnGapConfig` (renamed from the draft's `getColumnGapSize`).
- `frontend/lib/src/theme/primitives/breakpoints.ts:23` — `columns: "640px"`.
- `frontend/lib/src/theme/primitives/zIndices.ts:56` — `priority: 1` ("ensure an element is shown
  above the parent elements"). Precedent for exactly this use:
  `BaseButton/styled-components.ts:353-356, 378-381` uses `zIndices.priority` to raise a
  hovered/focused segmented-control button over its neighbors.
- `theme.sizes.borderWidth` (`1px`), `theme.sizes.focusRingWidth` (`0.2rem`),
  `theme.shadows.focusRing` / `focusRingMuted`, `theme.spacing.sm` (`0.5rem`).

### 2.5 Existing drag-to-resize pattern — the sidebar resizer

`frontend/app/src/components/Sidebar/Sidebar.tsx:262-292` uses the third-party **`re-resizable`**
`<Resizable>` component with `handleComponent={{ right: <StyledResizeHandle onDoubleClick={resetSidebarWidth}/> }}`,
`onResizeStop` (`:159-174`) committing the width, and `resetSidebarWidth` (`:226-235`)
implementing double-click-to-reset.
`Sidebar/styled-components.ts:130-145` — `RESIZE_HANDLE_WIDTH = "8px"`, absolutely positioned,
`cursor: "col-resize"`, `zIndex: theme.zIndices.sidebarMobile`, a `linear-gradient` "line" that
darkens on hover.

**Takeaways we reuse:** 8 px hit area, `cursor: col-resize`, double-click resets, a thin visual
line centred in the hit area, absolute positioning.
**Takeaways we deliberately do not reuse:** `re-resizable` is an `app`-package dependency and is
built around resizing **one** box against the viewport; we need to redistribute width between a
**pair** of flex siblings, it has no keyboard support and no `role="separator"` semantics, and
pulling it into `frontend/lib` would add a dependency to the shared library for ~40 lines of
pointer math. `Sidebar` also has no keyboard resize, so R7 has no precedent to copy.

### 2.6 Frontend — measurement, resize & lint constraints

- **`getBoundingClientRect`, `clientWidth`, `offsetWidth`, `window.innerWidth` are all banned by
  lint** (`frontend/eslint-plugin-streamlit-custom/src/no-force-reflow-access.ts:88-116, 51-85`);
  each use needs an `// eslint-disable-next-line streamlit-custom/no-force-reflow-access -- <reason>`.
  This is a strong argument against the old draft's measure-everything-on-mount approach.
- `frontend/lib/src/hooks/useResizeObserver.ts:53-134` — observes DOMRect keys on its **own**
  `elementRef` with optional throttling. Usable but would require merging refs with
  `scrollContainerRef`; it also re-renders the whole row on every container resize.
- `frontend/lib/src/components/shared/WindowDimensions/useWindowDimensions.tsx:37-84` +
  `useWindowDimensionsContext.tsx:23-25` — still the canonical viewport-width source, throttled at
  100 ms, and already used from `frontend/lib` (`widgets/ChatInput/ChatInput.tsx`). The provider is
  mounted in `frontend/app/src/ThemedApp.tsx:40` and in `renderWithContexts`
  (`frontend/lib/src/test_util.tsx:127`), so it is safe to consume from `Block.tsx`.
  `useRequiredContext` throws when the provider is missing, which is acceptable given the existing
  `ChatInput` precedent.
- `frontend/lib/src/hooks/useThrottledCallback.ts:52` — leading+trailing throttle, available if
  we prefer time-based throttling over `requestAnimationFrame` coalescing.

### 2.7 E2E

- `e2e_playwright/st_columns.py` — app script; the newest sections use
  `with st.container(key="…")` wrappers (`:173-187`) so tests can locate them via
  `get_element_by_key`.
- `e2e_playwright/st_columns_test.py` — `wait_until` + `bounding_box()` comparisons are already the
  established pattern for layout assertions (`:285-309`, `:328-336`).
- Snapshots live in `e2e_playwright/__snapshots__/linux/st_columns_test/` (×3 browsers per name).

---

## 3. Assessment of the old draft (PR #14547)

| Aspect | Old draft | Verdict | Rationale |
|---|---|---|---|
| Python API + docstring | `resizable: bool = False` on `columns()`, docstring paragraph | **Reuse (adapt)** | Matches the spec; docstring wording is good. Add `wrap`-interaction note and place after `wrap` in the signature. |
| Proto field | `Block.Column.resizable = 6` | **Change** → `Block.FlexContainer.resizable = 9` | Resizability is a property of the **row**, not of each column. The draft's own `hasResizableColumns` had to assert `children.every(child => child.column.resizable)` and carried a comment apologising for it (`Block.tsx` in the diff). A row-level field makes the check a single boolean and models the API truthfully. Use field **9**, not 6: 6 is unused-but-unreserved in `FlexContainer` (it held `direction` before PR #11383). |
| `ResizableColumnsBlock` bypassing `BlockNodeRenderer` | Renders `StyledColumn` + `ContainerContentsWrapper` itself, with an in-code comment admitting "column rendering logic exists in two places" | **Change — this is the biggest fix** | See §4. A context + the existing single column branch removes the duplicate path entirely. |
| Absolute pixel widths measured on mount | `useLayoutEffect` → `getBoundingClientRect()` on every column → `flex: 0 0 <px>` **before any drag** | **Change — second biggest fix** | Freezes the row at fixed pixels the moment it mounts, so the row stops responding to container/sidebar/window resizes even for users who never drag. It also needs a lint suppression per measurement and cannot work in jsdom without mocks. Replace with **fraction overrides on the existing `weight` prop** (§4.2). |
| Stale widths on config change | `prevColumnsLengthRef` / `prevInnerWidthRef` + a multi-branch `useLayoutEffect` that clears state and re-measures on the next cycle | **Change** | Only detected *count* changes, not weight changes, and the "clear then re-measure" round trip caused a visible flash. Replace with the React "adjust state during render" pattern keyed on a derived config key (§4.4). |
| Mouse-only events | `onMouseDown` + `window` `mousemove`/`mouseup` listeners added in a `useEffect` keyed on `draggingIndex` | **Change** | Fails R11 (touch). The listener-attachment-after-re-render race even forced the draft's own E2E test to insert `app.wait_for_timeout(100)` between `mouse.down()` and `mouse.move()`. Replace with **pointer events + `setPointerCapture`** (§4.3) — no window listeners, no effect, no cleanup race. |
| `zIndex: theme.zIndices.priority` | — | **Reuse** | `priority` (=1) is exactly right and has precedent in `BaseButton/styled-components.ts:353-356`. A larger value would let the handle paint over popovers/dialogs. |
| Handle styling (8 px hit area, `::after` 1 px line, `opacity 0 → 1`, 150 ms) | — | **Reuse (adapt)** | Change the line colour from `fadedText40` to `theme.colors.borderColor` for consistency with the sidebar handle and `showBorder` columns; `gap` prop type becomes `streamlit.IGapConfig`. |
| A11y attributes | `role="separator"`, `aria-orientation`, `aria-valuenow/min/max`, `tabIndex=0` | **Reuse** | Correct ARIA "window splitter" pattern. Add the missing **visible focus indicator** (R8) — the draft only raised opacity. |
| `getResizableColumnKey` (module-level counter + `WeakMap` fallback) | — | **Drop** | Only needed because the draft owned the `key`s. With rendering left to `RenderNodeVisitor` this disappears. |
| Frontend tests | Two `Block.test.tsx` cases mocking `HTMLElement.prototype.getBoundingClientRect` globally, with 6 `eslint-disable testing-library/prefer-user-event` suppressions | **Change** | Global rect mocks make assertions brittle; `userEvent.pointer()` removes every suppression. Coverage also has to grow (keyboard, narrow viewport, single column, min-width clamp). |
| E2E tests | Handle count, hover opacity, drag/reset/keyboard, narrow viewport | **Reuse (adapt)** | Good scenarios. Consolidate into fewer tests per the e2e AGENTS guidance, drop the `wait_for_timeout(100)` hack (no longer needed), and add `wrap=False` coverage. |

---

## 4. Recommended frontend architecture

**Guiding principle: there must remain exactly one place that renders a column.**

### 4.1 Shape

```
FlexBoxContainer                       (Block.tsx — the st.columns row)
├─ isResizableColumnRow = flexContainer.resizable
│                         && direction === HORIZONTAL
│                         && every child is a column BlockNode
├─ isStacked = wrap && innerWidth <= parseInt(theme.breakpoints.columns)
├─ <ResizableColumnsProvider                     ← NEW, always rendered
│     node columnNodes containerRef enabled={isResizableColumnRow && !isStacked}>
│    └─ <StyledFlexContainerBlock ref={scrollContainerRef}>
│         └─ <ChildRenderer/>                     ← UNCHANGED
│              └─ RenderNodeVisitor → BlockNodeRenderer (per child)
│                   └─ node.deltaBlock.column branch          ← the ONE column path
│                        <StyledColumn weight={override ?? spec} isResizable>
│                          <ContainerContentsWrapper/>        ← unchanged
│                          {showHandle && <ColumnResizeHandle index={i}/>}  ← NEW
│                        </StyledColumn>
```

`BlockNodeRenderer` gains one `useContext(ResizableColumnsContext)` next to the existing
`useContext(FlexContext)` / `useContext(ScriptRunContext)` calls at `Block.tsx:249-251`, and the
column branch (`Block.tsx:404-421`) grows ~6 lines. Nothing else about child rendering changes.

**Why context instead of prop drilling:** columns are produced by `RenderNodeVisitor`, which has no
notion of column semantics; threading a prop through it would mean special-casing the visitor.

**Index lookup:** the provider builds `useMemo(() => new Map(columnNodes.map((n, i) => [n, i])))`.
`BlockNodeRenderer` does `resizableColumns?.columnIndexes.get(node)`. `BlockNode` object identity is
stable within a render pass because both the provider and the visitor read the same
`props.node.children` array. Looking up by node identity is also what makes the context
**self-scoping**: a nested `st.columns` inside a resizable column provides its own context, and even
if a foreign node reached a stale context the map lookup returns `undefined` → no handle, no
override. This satisfies R11 (independent nested state) for free.

> `st.columns` children can be wrapped in a `transparent` block in some fragment scenarios
> (`Block.tsx:303-310`, covered by `Block.test.tsx:512-543`). The provider must therefore flatten
> transparent `BlockNode`s when collecting `columnNodes`, mirroring what `BlockNodeRenderer` does.

### 4.2 State model: fractions, not pixels

State is `widthFractions: number[] | null` — `null` means "use the `spec` weights". Because
`Block.Column.weight` is *already* a normalized fraction summing to 1, applying an override is
literally passing a different `weight` to the existing `StyledColumn`:

```tsx
weight={resizableColumns?.widthFractions?.[columnIndex] ?? node.deltaBlock.column.weight ?? 0}
```

Consequences:

- **No new width prop, no `widthOverride`, no `flex: 0 0 <px>` branch** in `StyledColumn`. The only
  styling change is `position: relative` when `isResizable` (so the absolutely positioned handle
  anchors to the column).
- **The row stays fully responsive.** Percentages track the container, so window resize, sidebar
  resize, and `width="stretch"` all keep working — before *and* after a drag.
- **Nothing is measured until the user actually interacts.** A non-interacting user pays zero
  measurement cost, versus the draft's `getBoundingClientRect()` per column on every mount.
- **Stacked layout keeps working unchanged**: the `$wrap` media query
  (`styled-components.ts:175-184`) forces `min-width: calc(100% - 1.5rem)` regardless of `weight`.

Pixel→fraction conversion needs the row's content width `W`, measured **once per gesture** in the
event handler (not per frame, not on mount):

```
fractionDelta = pixelDelta / W
minFraction   = MIN_COLUMN_WIDTH_PX / W        // 64px, R6
```

`W` comes from `containerRef.current.getBoundingClientRect().width` with a single, justified
`eslint-disable` comment. A `W <= 0` guard makes the handler a no-op (jsdom, hidden rows).

> The existing `flex: 1 1 <basis>` means the leftover `gap`-worth of space is shared equally across
> columns, so a column's rendered width is `weight*W - g + g/N` rather than exactly `weight*W`. The
> *difference* between two adjacent columns still changes by exactly `fractionDelta * W`, and the
> pair total is exactly preserved (R4), so no compensation is required.

Fractions are rounded to 4 decimals before being stored, which bounds the number of distinct
Emotion class names generated during a drag. (Passing a changing value into a styled component
during a drag is the established pattern here — `StyledSidebar` receives `sidebarWidth` the same
way, `Sidebar/styled-components.ts:50`.)

### 4.3 Interaction: pointer events + pointer capture

`ColumnResizeHandle` owns all gesture handling on its own element:

| Event | Behaviour |
|---|---|
| `onPointerDown` | `preventDefault()`; `currentTarget.setPointerCapture(e.pointerId)`; measure `W`; snapshot `startClientX` and `startFractions`; set `isDragging` |
| `onPointerMove` | if dragging: store `clientX` in a ref and schedule one `requestAnimationFrame` that calls `onResize(index, clientX - startClientX)` (R11 "throttled updates") |
| `onPointerUp` / `onPointerCancel` | `releasePointerCapture`; cancel any pending frame; clear `isDragging` |
| `onDoubleClick` | `onReset()` → `setWidthFractions(null)` (R5) |
| `onKeyDown` | `ArrowLeft`/`ArrowRight` → `preventDefault()`; measure `W`; `onResize(index, ∓10)` (R7) |

Pointer capture is what makes this simple and touch-capable (R11): after capture, all subsequent
`pointermove`/`pointerup` are delivered to the handle **even when the cursor leaves it**, so there
are **no `window` listeners, no `useEffect` subscription, and no attach-after-re-render race** —
the exact bug the draft papered over with `wait_for_timeout(100)` in its E2E test. `touch-action:
none` on the handle stops the browser from scrolling the page during a touch drag.

The only effect in the whole feature is a small one that sets `document.body.style.cursor =
"col-resize"` and `userSelect = "none"` while `isDragging`, with a cleanup that restores them
(legitimate "sync with an external system" per the frontend AGENTS effect rules).

### 4.4 Resetting state (R10) — no effects

Both resets use React's documented "adjust state during render" pattern rather than `useEffect`:

```tsx
// Column config changed (different spec or count) OR we crossed the stacking breakpoint.
const resetKey = `${isStacked}|${columnNodes.map(n => n.deltaBlock.column?.weight ?? 0).join(",")}`
const [prevResetKey, setPrevResetKey] = useState(resetKey)
if (prevResetKey !== resetKey) {
  setPrevResetKey(resetKey)
  setWidthFractions(null)
}
```

- Different `spec` or different column count → the joined weights change → reset. ✅ R10
- Ordinary reruns produce new `BlockNode`s with identical weights → key unchanged → widths persist. ✅
- Stack ↔ unstack flips `isStacked` → reset. ✅ R10
- Page refresh → component remounts → `null`. ✅ R10

> Trade-off worth flagging to the reviewer: with fractions, keeping the widths across a
> stack/unstack round trip would work correctly (unlike the pixel design, where it was
> *required* to avoid stale pixels). The plan follows the spec and resets, but this is a
> one-line change if product prefers persistence.

### 4.5 Handle geometry and hiding (R3, R9, R11)

`StyledColumnResizeHandle` (new, in `Block/styled-components.ts` so it can use the module-private
`translateGapWidth`):

```
position: absolute; top: 0; height: 100%;
width: theme.spacing.sm;                                   // 8px, matches the sidebar handle
right: calc((${gapWidth} + ${handleWidth}) / -2);          // centred on the boundary; correct for gap=None (R11)
cursor: col-resize;                                        // R3
touchAction: "none";                                       // R11 touch
zIndex: theme.zIndices.priority;                           // above the next column's border
opacity: 0; transition: opacity 150ms ease;                // R3
"&:hover, &:focus-visible, &[data-dragging='true']": { opacity: 1 }
"&:focus": { outline: "none" }
"&:focus-visible": { boxShadow: theme.shadows.focusRing }  // R8 visible focus indicator
"&::after": { 1px line, theme.colors.borderColor, centred }
"@media print": { display: "none" }
```

`data-dragging="true"` also keeps the indicator visible on touch, where `:hover` never matches.

Handles are hidden by **not rendering them** when `isStacked` (R9) — rather than `display: none` —
so they also leave the tab order and the accessibility tree. The last column never gets a handle,
which automatically satisfies "single column → no handle" (R11).

### 4.6 Performance notes

- Per drag frame only `StyledColumn` → `ContainerContentsWrapper` → `ChildRenderer` re-render for
  each column in the row; `ChildRenderer`'s `useMemo` (`Block.tsx:89-109`) returns the identical
  element array, so React bails out of the entire column subtree.
- `requestAnimationFrame` coalescing caps updates at one per frame.
- If profiling ever shows jank on very heavy columns, the escape hatch is to mutate the two
  adjacent columns' `flex-basis` imperatively during the drag and commit to React state only on
  `pointerup`. **Not** part of this plan — it costs testability and DOM registration plumbing.

### 4.7 Rejected alternatives

1. **`re-resizable` (like the sidebar)** — designed for resizing one box, no pair redistribution,
   no keyboard, no `separator` semantics, and would add an `app`-level dependency to `frontend/lib`.
2. **Handles as flex siblings between columns** — they would consume layout space, breaking the
   "weights sum to 100%" invariant and making `gap=None` impossible.
3. **Handles as overlays on the row, positioned at cumulative percentages** — avoids
   `position: relative` on the column, but the boundary offsets have to compensate for the
   `flex-grow` gap redistribution (`left: calc(cumFraction*100% + i*gap/N)`), which is clever,
   brittle, and worse than a handle that is correct by construction.
4. **CSS custom property + inline `style` for the width** — fewer Emotion classes during a drag,
   but inline `style` is discouraged by the frontend AGENTS rules and the sidebar precedent shows a
   styled-component prop is acceptable here.
5. **Keeping `resizable` on `Block.Column`** — forces an `every()` check and misrepresents a
   row-level behaviour as a per-column one.

---

## 5. Exact file list

### Protobuf (2 files + generated)

| File | Change |
|---|---|
| `proto/streamlit/proto/Block.proto` | Add `bool resizable = 9;` to `message FlexContainer` (after `Align align = 8;`), with a comment that it is set only by `st.columns`. Optionally `reserved 6;`. |
| generated | `make protobuf` → `lib/streamlit/proto/Block_pb2.py`, `Block_pb2.pyi`, `frontend/protobuf/src/lib/proto.js`, `proto.d.ts` |

### Backend (3 files)

| File | Change |
|---|---|
| `lib/streamlit/elements/layouts.py` | `columns()` signature: add `resizable: bool = False` after `wrap` (`:451`). Add a `resizable` docstring block after the `wrap` block (`:516-522`) covering the narrow-viewport/`wrap=False` behaviour and "no rerun". Add `isinstance(resizable, bool)` validation next to the `wrap` check (`:662-663`), raising `StreamlitValueError("resizable", ["True", "False"])`. Set `block_proto.flex_container.resizable = resizable` next to `flex_container.wrap` (`:696`). |
| `lib/tests/streamlit/elements/layouts_test.py` | New tests in `ColumnsTest` (§7.1). |
| `lib/tests/streamlit/typing/columns_types.py` | `assert_type(columns(3, resizable=True/False), list[DeltaGenerator])` alongside the `wrap` block (`:47-49`). |

### Frontend — new files (3 + 2 tests)

| File | Contents |
|---|---|
| `frontend/lib/src/components/core/Block/ResizableColumnsContext.tsx` | `ResizableColumnsContextValue` interface, `ResizableColumnsContext` (`createContext<… \| null>(null)`, `displayName`), and `ResizableColumnsProvider` owning `widthFractions` state, the reset key, `columnIndexes`, `resizeColumns(index, deltaPx)`, `resetColumns()`, `containerRef`, `activeHandleIndex`. Constants `MIN_COLUMN_WIDTH_PX = 64`, `KEYBOARD_RESIZE_STEP_PX = 10`. Modelled on `Layout/FlexContext.tsx`. |
| `frontend/lib/src/components/core/Block/ColumnResizeHandle.tsx` | The `role="separator"` handle: pointer/keyboard/double-click handlers, rAF coalescing, `aria-*`, `data-testid="stColumnResizeHandle"`, the body-cursor effect. |
| `frontend/lib/src/components/core/Block/ColumnResizeHandle.test.tsx` | Unit tests (§7.2). |
| `frontend/lib/src/components/core/Block/ResizableColumnsContext.test.tsx` | Pure reducer/clamping tests (§7.2). |

### Frontend — modified files (3 + 1 test)

| File | Change |
|---|---|
| `frontend/lib/src/components/core/Block/Block.tsx` | `FlexBoxContainer`: compute `isResizableColumnRow` + `isStacked` (via `useWindowDimensionsContext` + `useEmotionTheme`), wrap the container in `ResizableColumnsProvider`, pass `scrollContainerRef` as the measurement ref. `BlockNodeRenderer`: `useContext(ResizableColumnsContext)` at the top; in the column branch (`:404-421`) apply the weight override, `isResizable`, and render `<ColumnResizeHandle/>`. |
| `frontend/lib/src/components/core/Block/styled-components.ts` | Add `isResizable?: boolean` to `StyledColumnProps` → `position: "relative"`. Add exported `StyledColumnResizeHandle`. |
| `frontend/lib/src/components/core/Block/utils.ts` | Optional: `isResizableColumnRow(node: BlockNode): boolean` helper (direction + flag + all-children-are-columns + transparent flattening), so it can be unit-tested in `utils.test.ts`. |
| `frontend/lib/src/components/core/Block/Block.test.tsx` | Integration tests (§7.2); extend `makeHorizontalBlockWithColumns` with a `resizable` flag. |

No `frontend/lib/src/index.ts` export changes (all internal to `Block/`).

### E2E (2 files + snapshots)

| File | Change |
|---|---|
| `e2e_playwright/st_columns.py` | Add `st.container(key="resizable_columns")` (3 columns, `resizable=True`, `border=True`), `key="single_resizable_column"` (1 column), and `key="resizable_columns_nowrap"` (`resizable=True, wrap=False`). |
| `e2e_playwright/st_columns_test.py` | Tests per §7.3. |
| `e2e_playwright/__snapshots__/linux/st_columns_test/` | One new snapshot name × 3 browsers (see §7.3). |

---

## 6. Ordered implementation steps

1. **Proto** — add `FlexContainer.resizable = 9`; run `make protobuf`; commit generated files.
2. **Backend** — `columns()` parameter, validation, docstring, proto assignment.
3. **Backend tests** — `layouts_test.py` cases + `columns_types.py` assertions. Run
   `uv run pytest lib/tests/streamlit/elements/layouts_test.py -k Columns` and `make python-types`.
   *Checkpoint: backend is independently mergeable and inert (the frontend ignores the flag).*
4. **Styling** — `StyledColumnResizeHandle` + `isResizable` on `StyledColumn`.
5. **State layer** — `ResizableColumnsContext.tsx` (provider, clamping, reset key, index map,
   transparent flattening) + its unit tests. Pure logic first, no DOM.
6. **Handle component** — `ColumnResizeHandle.tsx` (pointer capture, rAF, keyboard, a11y,
   double-click) + its unit tests.
7. **Wiring** — `FlexBoxContainer` provider + `BlockNodeRenderer` column branch;
   `utils.ts` helper. Extend `Block.test.tsx`.
8. **Manual verification** — `make debug work-tmp/resizable_columns_demo.py`: drag with mouse and
   with touch emulation, keyboard, double-click, `gap=None`, `border=True`, `width=300`, nested
   columns, `wrap=False`, sidebar resize after a drag (must stay proportional), narrow viewport
   round trip, dark theme.
9. **E2E** — app-script sections and tests; `make frontend-fast` then
   `make run-e2e-test st_columns_test.py`; generate the snapshot.
10. **Checks** — `make check` (format, lint, types, unit tests on changed files); confirm frontend
    coverage did not regress (a stated criticism of the draft).

---

## 7. Test strategy

### 7.1 Python unit tests — `lib/tests/streamlit/elements/layouts_test.py` (`ColumnsTest`)

Follow the `wrap` tests' shape (`:355-386`); use `@parameterized.expand` (legacy `TestCase` class).

| Test | Assertion |
|---|---|
| `test_columns_resizable` (parameterized `True`/`False`) | `columns_block.add_block.flex_container.resizable is expected` |
| `test_columns_resizable_default_omitted` | Omitting the arg → `flex_container.resizable is False` |
| `test_columns_resizable_not_set_on_columns` | **Negative / anti-regression:** the flag lives on the row only — `column.HasField`/no `resizable` attribute on the per-column protos, and the column protos are otherwise unchanged (`weight`, `show_border`) |
| `test_columns_with_invalid_resizable` (`"yes"`, `1`, `None`) | Raises `StreamlitValueError` |
| `test_columns_resizable_with_wrap_false` | `resizable=True, wrap=False` sets both flags (no interaction/exception in the backend) |

Typing: `lib/tests/streamlit/typing/columns_types.py` — `assert_type(columns(3, resizable=True), list[DeltaGenerator])` and the `False` variant (mypy-only, inside `if TYPE_CHECKING:`).

### 7.2 Frontend unit tests

**Setup notes (pitfalls to encode in the tests):**
- jsdom returns a zero-size `DOMRect`. Mock the row width narrowly — spy on
  `getBoundingClientRect` **for the row element only** (not `HTMLElement.prototype` globally, as
  the draft did) so column assertions stay meaningful.
- jsdom does not implement `setPointerCapture`/`releasePointerCapture` — stub them in the test file
  (`Element.prototype.setPointerCapture = vi.fn()`), or add them to `frontend/vitest.setup.ts`
  next to the existing `ResizeObserver`/`matchMedia` mocks (`vitest.setup.ts:174-209`).
- Drive gestures with `userEvent.pointer([...])`, not `fireEvent` — this removes all six
  `eslint-disable testing-library/prefer-user-event` suppressions the draft needed.
- Stub `requestAnimationFrame` (or `vi.useFakeTimers()`) so the coalesced update flushes
  deterministically.
- `renderWithContexts` already supplies `WindowDimensionsProvider` (`test_util.tsx:127`); set
  `window.innerWidth` **before** render for narrow-viewport cases (see the precedent in
  `Sidebar.test.tsx:235-238`).

**`ResizableColumnsContext.test.tsx`** — pure logic, no DOM:
- Resizing index `i` changes only `f[i]` and `f[i+1]`; their sum is unchanged; all other fractions
  are byte-identical *(R4, incl. the negative "non-adjacent columns unchanged")*.
- Clamp: a large positive delta stops at `pairTotal - minFraction`; a large negative delta stops at
  `minFraction` — neither column collapses below 64 px *(R6, negative case)*.
- Reset key: same weights across renders → fractions preserved; changed weights → reset; changed
  count → reset; `isStacked` flip → reset *(R10)*.
- Transparent-wrapped columns are still indexed correctly.

**`ColumnResizeHandle.test.tsx`**:
- Renders with `role="separator"`, `aria-orientation="vertical"`, `aria-valuemin=0`,
  `aria-valuemax=100`, `aria-valuenow` = the pair share, `tabIndex=0`, and an accessible name
  *(R8)*. Query via `getByRole("separator")`, not the test id.
- Pointer drag right → `onResize` called with the expected positive pixel delta; `pointerup`
  releases capture; `aria-valuenow` updates.
- `pointercancel` ends the drag without a further resize *(negative)*.
- `ArrowRight` / `ArrowLeft` call `onResize` with `+10` / `-10`; other keys (`ArrowUp`, `Enter`,
  `a`) do **not** *(R7 + negative)*.
- `dblclick` calls `onReset` *(R5)*.
- `pointermove` **without** a preceding `pointerdown` does nothing *(negative)*.
- Zero container width → handlers are no-ops (no `NaN` fractions) *(negative)*.

**`Block.test.tsx`** (integration through the real render path):
- 3 resizable columns → 3 `stColumn` + **2** separators (never 3) *(R11 single-column/last-column)*.
- 1 resizable column → 1 `stColumn`, **0** separators *(R11)*.
- Default (`resizable` absent) → 0 separators *(negative — guards the default-off contract)*.
- A resizable row whose children are *not* columns (e.g. `st.container(horizontal=True)` shape)
  → 0 separators *(negative — guards the all-children-are-columns check)*.
- Drag: after a `userEvent.pointer` drag on the first handle, column 0's rendered `width`/`flex`
  percentage grows, column 1's shrinks by the same amount, and **column 2's style string is
  unchanged** *(R4)*.
- Double-click restores the original percentages *(R5)*.
- Narrow viewport (`window.innerWidth = 400`, `wrap` true) → 3 columns render but **0** separators;
  widening back to 1000 restores 2 separators *(R9)*.
- `wrap=false` at `innerWidth = 400` → separators **still** render *(the `wrap` interaction found
  in §1)*.
- Nested resizable columns: dragging the outer handle does not change the inner row's percentages
  *(R11 independent state)*.
- Existing non-resizable column tests must keep passing unchanged (no `position: relative`, no
  handle) — this is the regression guard for the shared column path.

### 7.3 E2E tests — `e2e_playwright/st_columns_test.py`

Per the e2e AGENTS guidance ("optimize for confidence per browser run", "prefer aggregated
scenario tests"), use **three** tests rather than the draft's three-plus-hover split:

1. **`test_resizable_columns_render_and_reset`** *(includes the snapshot)*
   - `get_element_by_key(app, "resizable_columns")` → 3 `stColumn`, 2 `role="separator"` handles.
   - Negatives in the same load: the default column container has **0** handles; the
     `single_resizable_column` container has **0** handles.
   - Handle is `opacity: 0` at rest, `opacity: 1` after `.hover()`, `cursor: col-resize`.
   - `assert_snapshot(container, name="st_columns-resizable")` **while hovering** so the indicator
     is visible (the at-rest state is visually identical to plain columns and would be a wasted
     snapshot). One new snapshot name × 3 browsers.
   - Double-click the handle → widths return to the initial values.
2. **`test_resizable_columns_drag_and_keyboard`** *(no snapshot)*
   - `bounding_box()` before/after a mouse drag of +80 px: column 0 grew, column 1 shrank,
     `|pairAfter - pairBefore| < 2`, and `|col2After - col2Before| < 2` *(R4 negative)*.
   - Drag far left past the clamp → column 0 width stays `>= 64 - 2` *(R6)*.
   - Focus the handle and press `ArrowRight` ×5 → column 0 grows ~50 px; `aria-valuenow` changes.
   - Use `wait_until` for width assertions; **no `wait_for_timeout`** is needed now that pointer
     capture removes the listener race the draft worked around.
3. **`test_resizable_columns_hidden_when_stacked`** *(no snapshot)*
   - Viewport 400×800: `resizable_columns` shows 3 columns and **0** handles; restore to 1000 and
     `wait_until` 2 handles reappear *(R9 round trip)*.
   - Same viewport: `resizable_columns_nowrap` (`wrap=False`) still shows 2 handles
     *(the `wrap` interaction)*.

**Snapshot policy:** exactly **one** new snapshot (`st_columns-resizable`, hovered). Drag results
are asserted numerically via `bounding_box()` because pixel snapshots of dragged layouts are
inherently flaky across browsers. Existing `st_columns` snapshots must not change — appending new
sections to `st_columns.py` does not affect the indices used by the existing tests
(`_get_basic_column_container(app, 0..2)` and the `get_expander`-based lookups), but this must be
re-verified when the app script is edited.

---

## 8. Key decisions and trade-offs (summary for reviewers)

| Decision | Alternative rejected | Why |
|---|---|---|
| `resizable` on `Block.FlexContainer` (field 9) | `Block.Column` field 6 (old draft) | Row-level behaviour; single boolean check instead of `children.every(...)`; field 6 is unused-but-unreserved in `FlexContainer` |
| Fraction overrides on the existing `weight` prop | Absolute pixel widths measured on mount (old draft) | Keeps the row responsive, requires no new styling prop, and measures nothing until the user interacts |
| Context + the existing single column branch | `ResizableColumnsBlock` bypassing `BlockNodeRenderer` (old draft) | Eliminates the duplicate column-rendering path — the draft's top maintainability criticism |
| Pointer events + `setPointerCapture` | Mouse events + `window` listeners in an effect (old draft) | Touch support (R11), no subscription effect, no attach-after-re-render race |
| Node-identity index map | Per-column IDs or a counter/`WeakMap` key scheme | `st.columns` sets no column IDs; identity lookup also makes nested scoping automatic |
| Reset via a derived key adjusted during render | `useEffect` + `prevLength`/`prevWidth` refs (old draft) | Catches weight changes as well as count changes, and avoids the clear-then-re-measure flash |
| `isStacked = wrap && innerWidth <= 640` | `innerWidth <= 640` (old draft) | `wrap=False` columns never stack, so handles must stay |
| rAF-coalesced React state updates | Imperative DOM writes during drag | Simpler and testable; `ChildRenderer`'s memo already prevents subtree re-renders. Documented as the escape hatch if profiling demands it |
| `theme.zIndices.priority` (=1) | A higher z-index | Enough to clear the neighbouring column's border, low enough never to escape above popovers/dialogs |
| One hovered E2E snapshot | Snapshotting drag results too | Dragged-layout snapshots are cross-browser flaky; numeric `bounding_box()` assertions are precise |

## 9. Resolved decisions (were open questions)

1. **Reset on stack/unstack (R10) — DIVERGE FROM SPEC: preserve widths across the round trip.**
   The spec mandated a reset only because the original pixel-based design left stale pixel widths
   behind. With fractions there is nothing stale to clear, and the spec PR's own review flagged the
   reset as user-hostile ("a user who briefly resizes their browser past the 640px threshold and
   back would lose all width customizations"). So `isStacked` is **not** part of the reset key.
   Config changes (weights/count) and page refresh still reset. Document this divergence in the PR.
2. **`aria-valuemin`/`aria-valuemax`** — fixed `0`/`100`, as recommended.
3. **Keyboard reset — ADD IT.** Without it, reset-to-original is mouse-only, so the feature is not
   keyboard-complete. Bind `Enter` on the focused handle to the same action as double-click.
   Small addition beyond the spec; call it out in the PR description.
4. **`resizable` validation** — yes, validate like the adjacent `wrap` parameter (match whatever
   `wrap` does exactly, including the exception type and message shape).
