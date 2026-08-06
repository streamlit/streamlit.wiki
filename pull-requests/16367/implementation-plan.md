# Implementation plan: `st.columns(..., wrap=...)`

Feature branch context: `lukasmasuch/bissau` → **horizontal-wrap-control** (columns-only slice).

**Scope (CRITICAL):** Implement `wrap` for `st.columns` only. Do **not** implement wrap for `st.container`, multiselect, pills, buttons, checkbox, toggle, or any other command in this slice.

Product source: `specs/2026-07-23-horizontal-wrap-control/product-spec.md` (section `st.columns`). Related issues: [#5003](https://github.com/streamlit/streamlit/issues/5003), [#2313](https://github.com/streamlit/streamlit/issues/2313).

---

## 1. Feature requirements summary (`st.columns` only)

Add keyword-only parameter:

```python
def columns(
    self,
    spec: SpecType,
    *,
    gap: Gap | None = "small",
    vertical_alignment: Literal["top", "center", "bottom"] = "top",
    border: bool = False,
    width: WidthWithoutContent = "stretch",
    wrap: bool | None = None,  # NEW
) -> list[DeltaGenerator]:
```

| Value | Behavior |
|-------|----------|
| `None` (default) | Keep today’s responsive stacking at `theme.breakpoints.columns` (`640px`). |
| `True` | Same as `None` for columns (explicit opt-in to current stacking). |
| `False` | Disable responsive stacking; keep all columns in one row from `spec`. |

**`wrap=False` layout rules:**

1. Relative widths from `spec` stay the same (normalized weights → flex-basis percentages).
2. Columns may still shrink with the group (as they do above the mobile breakpoint today).
3. **New invariant:** each column keeps a usable **minimum width** (today columns can shrink toward zero).
4. Once columns hit that minimum and still do not fit, the **column group** scrolls horizontally (local overflow), never the page.
5. Overflow is contained by the columns element (`stHorizontalBlock`).
6. Native browser horizontal scrolling (touch / trackpad / shift-wheel / keyboard).
7. Keyboard focus must scroll off-screen interactive items into view (rely on native `overflow` scrollport behavior; no custom focus JS required).
8. No content removed from the DOM.

**Explicit non-goals for this slice:**

- No adaptive auto resolution from parent horizontal containers (`wrap=None` does **not** become `False` inside `st.container(horizontal=True)`).
- No configurable breakpoint / min-width API.
- No wrap for other commands.

---

## 2. How `st.columns` works today

### Backend → proto

`LayoutsMixin.columns` in `lib/streamlit/elements/layouts.py`:

1. Builds a parent `BlockProto` with `flex_container`:
   - `direction = HORIZONTAL`
   - `wrap = True` (always)
   - `gap_config`, `scale = 1`, `align = STRETCH`
   - `width_config` from `width`
2. Creates one child `BlockProto` per column with `column`:
   - `weight` (normalized), `gap_config`, `vertical_alignment`, `show_border`
   - `allow_empty = True`

Relevant proto (`proto/streamlit/proto/Block.proto`):

- `FlexContainer.wrap` (field 5, `bool`) — already exists; no new proto field required for the wrap flag.
- `Column` message — weights / alignment / border / gap; **no** wrap field today.

### Frontend rendering

| Piece | Path | Role |
|-------|------|------|
| Flex row | `FlexBoxContainer` in `frontend/lib/src/components/core/Block/Block.tsx` | Reads `flexContainer.wrap` → `$wrap` on `StyledFlexContainerBlock`; test id `stHorizontalBlock` |
| Flex CSS | `StyledFlexContainerBlock` in `frontend/lib/src/components/core/Block/styled-components.ts` | `flexWrap: $wrap ? "wrap" : "nowrap"`; `overflow` from layout styles (usually `visible`) |
| Column cell | `StyledColumn` (same file) + `BlockNodeRenderer` column branch | `flex: 1 1 ${width}` with percentage/`calc` width from weight + gap |
| Stacking | `StyledColumn` media query | At `@media (max-width: ${theme.breakpoints.columns})` (`640px` in `frontend/lib/src/theme/primitives/breakpoints.ts`), sets `minWidth: calc(100% - ${theme.spacing.twoXL})`, which forces each column onto its own row **because the parent has `flex-wrap: wrap`** |

**Stacking mechanism (important):** Responsive stacking is the **combination** of:

1. Parent `flex_container.wrap = true` → CSS `flex-wrap: wrap`
2. Column media-query `min-width ≈ 100%` below 640px

Setting `wrap=False` alone is **not** enough: the media query would still inflate each column’s min-width and produce a near-`N × 100%` row. The media query must be gated off when wrapping/stacking is disabled.

### Existing `wrap` patterns (for API consistency only)

| Pattern | Location | Notes |
|---------|----------|-------|
| Horizontal container always wraps | `layouts.py` `container()` sets `flex_container.wrap = True` when `horizontal=True` | Out of scope; same proto field will be reused later |
| Container wrap unit tests | `layouts_test.py` `test_container_wrap` | Asserts proto `wrap` from `horizontal` |
| Popover label wrap | `Block.Popover.wrap` optional bool + `layouts.py` popover | Different meaning (label text wrap), not layout row wrap |
| Flex wrap frontend tests | `Block.test.tsx` | Asserts `flex-wrap: wrap/nowrap` from proto |

---

## 3. Relevant existing patterns to follow

### API / docstring

- Keyword-only params after `*` (same as `gap`, `border`, `width`).
- Numpydoc with bullet options for `None` / `True` / `False`; match tone of `gap` / `border`.
- Validation: only accept `bool | None`; raise `StreamlitAPIException` / `StreamlitValueError` for other types (follow `vertical_alignment` / gap validation style in `layouts.py` + `errors.py`).

### Proto plumbing

- Prefer reusing `FlexContainer.wrap` — columns already set it.
- Mapping for columns: `None` → `True`, `True` → `True`, `False` → `False`.
- No `make protobuf` required unless a new field is added (see decisions).

### Frontend layout / overflow

- Horizontal scroll precedent: `StyledTabList` (`overflowX: "auto"`) in `frontend/lib/src/components/elements/Tabs/styled-components.ts`. For columns, **keep native scrollbars visible** (do not copy tabs’ scrollbar hiding) so overflow is discoverable.
- Min-width vocabulary already in the layout system:
  - `MinStretchWidth.MEDIUM = "8rem"` (128px) — widgets
  - `MinStretchWidth.LARGE = "14rem"` (224px) — charts / media
  - `theme.spacing.sixXL = "8rem"`
  - Non-empty columns/flex containers already use `"8rem"` as `minStretchBehavior` in `BlockNodeRenderer` when sitting in content-width parents
- Default element min-width elsewhere: `1rem` on `StyledElementContainer` / `StyledFlexContainerBlock`.

### Focus-into-view

- Spec requires keyboard focus to bring off-screen controls into view.
- Prefer **native** behavior of a scrollport (`overflow-x: auto` ancestor): browsers scroll focused descendants into view. Avoid custom `scrollIntoView` unless e2e proves a gap (tabs use custom scroll for the active tab indicator for a different UX).

---

## 4. Files to create or modify

### Backend

| File | Change |
|------|--------|
| `lib/streamlit/elements/layouts.py` | Add `wrap: bool \| None = None` to `columns()`; map to `block_proto.flex_container.wrap`; docstring + example |
| `lib/streamlit/errors.py` | Only if a dedicated invalid-wrap error type is preferred over reusing `StreamlitValueError` / `StreamlitAPIException` |

### Proto

| File | Change |
|------|--------|
| `proto/streamlit/proto/Block.proto` | **No required change** for wrap flag (`FlexContainer.wrap` exists). Optional comment clarifying columns use. See decisions if a columns-specific min-width / overflow marker is preferred. |

### Frontend

| File | Change |
|------|--------|
| `frontend/lib/src/components/core/Block/styled-components.ts` | Gate stacking media query; add wrap=False min-width on `StyledColumn`; support horizontal overflow on `StyledFlexContainerBlock` when nowrap |
| `frontend/lib/src/components/core/Block/Block.tsx` | Pass wrap/stacking props; set overflow-x for nowrap horizontal columns row; optionally extend `FlexContext` |
| `frontend/lib/src/components/core/Layout/FlexContext.tsx` (+ test) | Optional: expose parent `wrap` (and/or `isColumnsRow`) so `StyledColumn` / column renderer can disable stacking |
| `frontend/lib/src/theme/primitives/...` | Optional: named token for column min-width if not reusing `spacing.sixXL` / `MinStretchWidth.MEDIUM` |

### Tests

| File | Change |
|------|--------|
| `lib/tests/streamlit/elements/layouts_test.py` | Proto assertions for `wrap=None/True/False`; invalid type |
| `lib/tests/streamlit/typing/columns_types.py` | `assert_type` for `wrap=True/False/None` |
| `frontend/lib/src/components/core/Block/Block.test.tsx` | nowrap + overflow; column stacking disabled |
| New or extended styled-component / column unit tests | Media-query / min-width behavior if practical under Vitest/jsdom |
| `e2e_playwright/st_columns.py` | Scenarios for wrap default / False at narrow viewport |
| `e2e_playwright/st_columns_test.py` | Assertions + snapshots for no-stack + horizontal scroll |

### Docs / changelog

- Docstring in `layouts.py` is the public docs source for this PR.
- Website docs / changelog typically land with release; not blocking for the feature PR unless process requires it.

---

## 5. Implementation steps (ordered)

### Step 1 — Backend API

1. Add `wrap: bool | None = None` to `LayoutsMixin.columns`.
2. Validate: if `wrap is not None` and not `isinstance(wrap, bool)`, raise a clear API error.
3. Set:

   ```python
   block_proto.flex_container.wrap = True if wrap is None else wrap
   ```

   Equivalently: `wrap is not False` → `True`, else `False`.

4. Document parameter and add a short example (thumbnail row with `wrap=False`).
5. **Do not** resolve wrap from parent horizontal layout context.

### Step 2 — Frontend: disable stacking when wrap is false

1. Propagate parent flex wrap to the column renderer (preferred approaches, pick one):

   - **A (recommended):** Extend `IFlexContext` with `wrap: boolean` (default `true` for backwards compat). Set it in `FlexBoxContainer` from `props.node.deltaBlock.flexContainer?.wrap ?? false` (same source as `$wrap`). In the column branch of `BlockNodeRenderer`, read `FlexContext` and pass `allowResponsiveStacking={flexContext?.wrap ?? true}` into `StyledColumn`.
   - **B:** Add `data-wrap` on `StyledFlexContainerBlock` and drive column CSS via parent selectors (more brittle with Emotion).

2. Update `StyledColumn`:

   - When `allowResponsiveStacking` is true (default): keep today’s media query.
   - When false: **omit** the `@media (max-width: columns)` rule.
   - When false: set `minWidth` to the chosen usable minimum (see §6). Keep `flex: 1 1 ${width}` and percentage/`calc` width so relative weights still apply while allowing shrink down to the min.

### Step 3 — Frontend: local horizontal scroll

1. On the columns flex row (`StyledFlexContainerBlock` / `FlexBoxContainer`), when `direction === horizontal` and `wrap === false`:

   - Apply `overflowX: "auto"` (and keep vertical overflow non-clipping for focus rings/tooltips where possible).
   - Keep `width` / `maxWidth: "100%"` so the scrollport is the columns element, not the page.

2. Ensure default `wrap=True` path stays `overflow: visible` (current `useLayoutStyles` behavior) so existing layouts do not gain scrollbars.

3. Optionally set `data-test-wrap="false"` on `stHorizontalBlock` for stable e2e targeting.

4. Rely on native focus scrolling into the overflow container; add e2e coverage rather than custom JS unless a browser gap appears.

### Step 4 — Unit / typing tests

1. Python: assert `flex_container.wrap` for `None`/`True`/`False`; assert weights/gap unchanged; invalid wrap type.
2. Typing: `columns(3, wrap=False)` etc. in `columns_types.py`.
3. Frontend: extend `Block.test.tsx` wrap cases; add coverage that a columns tree with `wrap: false` does not apply stacking min-width and gets horizontal overflow.

### Step 5 — E2E

1. Extend `e2e_playwright/st_columns.py` with keyed containers, e.g.:

   - Default wrap, viewport ≤640 — still stacks (existing tests).
   - `wrap=False`, many columns / narrow viewport — remains one row; `scrollWidth > clientWidth` when content cannot fit; page (`body`/`#root`) does not grow horizontally from this overflow.
   - `wrap=False` above breakpoint — relative widths look like today’s horizontal layout (snapshot).
   - Optional: tab into a widget in an off-screen column and assert it becomes visible (scrollLeft changes / bounding box in view).

2. Extend `st_columns_test.py` accordingly; prefer keyed `st.container(key=...)` wrappers for locators.

3. Update snapshots only for intentional visual changes.

### Step 6 — Validate

- `make check` on changed files (or targeted pytest / vitest / `make run-e2e-test st_columns_test.py`).
- Manual smoke with `make debug` on a small script using the thumbnail example from the product spec.

---

## 6. Key decisions and trade-offs

### Decision 1 — Proto: reuse `FlexContainer.wrap` (preferred)

**Choice:** No new proto field for columns wrap.

**Pros:** Already wired end-to-end; `st.container` can later flip the same bit; zero protobuf churn.

**Cons:** Cannot distinguish “unset” vs `false` on the wire (proto3 bool default). Irrelevant for columns because `None` and `True` share behavior and the backend always sets the field explicitly.

**Alternative (rejected for this slice):** `optional bool wrap` on `Column` or a new `Columns` block type — unnecessary duplication.

### Decision 2 — Min-width value for `wrap=False` columns

**Recommendation: `8rem` (`MinStretchWidth.MEDIUM` / `theme.spacing.sixXL`).**

| Option | Value | Pros | Cons |
|--------|-------|------|------|
| **A — 8rem (recommended)** | `theme.spacing.sixXL` | Matches existing column/flex `minStretchBehavior` in `BlockNodeRenderer`; usable for widgets; documented layout vocabulary | Six equal columns need ~768px+gaps before scroll (acceptable per spec) |
| B — 14rem | `MinStretchWidth.LARGE` | Safer for charts | Aggressive scrolling for thumbnail grids (spec’s motivating example) |
| C — 4–5rem | e.g. denser thumbnails | Better for image strips | Below widget comfort; invents a new ad-hoc size |
| D — Content / fit-content | — | “Natural” size | Breaks relative `spec` widths; unstable across content |

**Implementation detail:** Apply the min-width only when stacking is disabled. Leave today’s above-breakpoint behavior unchanged for `wrap=None/True` (still effectively free to shrink, aside from incidental flex/`1rem` parents).

**Weighted min-widths** (e.g. `8rem * weight`) were considered and rejected: more complex, uneven scroll thresholds, and the spec asks for a single usable floor, not proportional floors.

### Decision 3 — Scroll container structure

**Recommendation:** Put `overflow-x: auto` on the existing columns row DOM node — `StyledFlexContainerBlock` with `data-testid="stHorizontalBlock"` — when `wrap=False`.

```
stHorizontalBlock  (flex row, nowrap, overflow-x: auto, max-width 100%)
  └── stColumn × N  (flex 1 1 <pct>, min-width 8rem)
        └── stVerticalBlock (column contents)
```

**Pros:** No extra wrapper DOM; matches “overflow contained by the columns element”; keyboard focus targets remain descendants of the scrollport.

**Cons / watchouts:**

- CSS quirk: if `overflow-x` is `auto` and `overflow-y` is `visible`, `visible` may compute to `auto`. Acceptable; verify tooltips/focus rings in e2e/snapshots.
- Fixed-height columns groups already may set `overflow: auto` via `useLayoutStyles`; combine carefully so wrap=False does not regress vertical scrolling when `height` is set (rare for columns today — columns API has no height param on the group, but nested layout config could still apply).

**Alternative:** Extra inner scroll wrapper — only if the flex node cannot both scroll and participate in outer layout correctly. Avoid unless needed.

### Decision 4 — How columns learn “do not stack”

**Recommendation:** FlexContext `wrap` flag (Decision path A in Step 2).

Avoid teaching `StyledColumn` to always look at viewport only; stacking must be an explicit product of parent wrap policy.

### Decision 5 — `wrap=True` vs `None`

Both keep current stacking. Still accept `True` for API symmetry with the broader product spec and future container work.

### Decision 6 — Scrollbar visibility

Show native scrollbars when overflowing (unlike tabs). Discoverability matters for #2313-style wide column rows.

### Decision 7 — Scope boundary for shared flex overflow

Implementing `overflow-x: auto` for **any** horizontal `FlexContainer` with `wrap=false` would partially pave the way for `st.container(horizontal=True, wrap=False)`. That is acceptable **only if** it does not change today’s container behavior (containers currently always set `wrap=True`). Do not expose or document container wrap in this slice.

---

## 7. Test strategy

### Python unit (`lib/tests/streamlit/elements/layouts_test.py`)

- `wrap=None` / omitted → `flex_container.wrap is True`
- `wrap=True` → `True`
- `wrap=False` → `False`
- Weights, gap, border, width unchanged when wrap is set
- Invalid `wrap` (e.g. `"no"`, `1`) raises

### Typing (`lib/tests/streamlit/typing/columns_types.py`)

- `assert_type(columns(3, wrap=False), list[DeltaGenerator])` (and `True` / `None`)

### Frontend unit

- `Block.test.tsx`: horizontal flex `wrap: false` → `flex-wrap: nowrap`; overflow-x auto when exercising the columns path
- Column rendering: with parent wrap false, computed style must **not** force ~100% min-width at narrow widths (approximate via prop/style assertions if media queries are hard under jsdom)
- FlexContext tests if `wrap` is added

### E2E (`e2e_playwright/st_columns*.py`)

| Case | Assert |
|------|--------|
| Default / `wrap=True`, width 640 | Still stacks (existing snapshots) |
| `wrap=False`, width 640, ≥3–6 columns | Single row (`stColumn` y-positions aligned); may scroll |
| Overflow contained | Column group `scrollWidth > clientWidth`; document/body width not expanded by the row |
| Relative widths | Snapshot with unequal `spec` and `wrap=False` at desktop width |
| Focus (optional but valuable) | Focus widget in last column → scrolled into view |
| Nested one-level columns | No regression with default wrap |

Run via: `make run-e2e-test st_columns_test.py` (not raw pytest on `e2e_playwright/`).

---

## 8. Risk notes

- **Gap + min-width math:** Existing width uses `calc(${percentage}% - ${gapWidth})` with a historical gap subtraction quirk. Keep that formula; only add `minWidth` when not stacking. Re-snapshot gap tests if visuals shift.
- **Empty columns:** `allow_empty=True` and empty-column e2e exist. Min-width on empty `wrap=False` columns should still reserve space (desired).
- **Nested columns:** Outer `wrap=False` + inner default wrap should still allow the inner group to stack at 640px — stacking is per row’s own `flex_container.wrap`.
- **Print CSS:** `StyledElementContainer` forces `overflow: visible` in `@media print`; confirm columns row does not clip print output oddly (secondary).

---

## 9. Out of scope (do not implement in this slice)

- `st.container(..., wrap=...)`
- Multiselect / pills / segmented_control / button-like / checkbox / toggle wrap
- Adaptive auto wrap from parent horizontal layout
- Author-configurable breakpoints or min-widths
- Changing default stacking breakpoint (`640px`)

---

## 10. Suggested implementation checklist

- [ ] Backend `wrap` param + docstring + validation
- [ ] Map to `flex_container.wrap`
- [ ] Frontend: disable `StyledColumn` stacking media query when wrap is false
- [ ] Frontend: `min-width: 8rem` on non-stacking columns
- [ ] Frontend: `overflow-x: auto` on `stHorizontalBlock` when wrap is false
- [ ] Python + typing tests
- [ ] Frontend unit tests
- [ ] E2E + snapshots
- [ ] `make check` / targeted e2e
