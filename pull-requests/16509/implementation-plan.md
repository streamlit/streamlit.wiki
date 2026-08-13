# Implementation Plan: `wrap: bool | None = None` for `st.multiselect`

Scope: add a keyword-only `wrap` parameter to **`st.multiselect` only**. This is a
layout-only control with an adaptive (`None` = "auto") default. It must not affect
widget identity/state. This plan is research + design only — no code has been changed.

Source spec: `specs/2026-07-23-horizontal-wrap-control/product-spec.md` (see the
`#### st.multiselect` section, lines ~356–376, and "Deterministic height", lines ~289–302).

---

## 1. Feature requirements (multiselect-only)

- API: `st.multiselect(..., *, wrap: bool | None = None)` (keyword-only).
- Behavior:
  - `wrap=True`: selected chips wrap onto additional rows when they cannot fit (today's behavior).
  - `wrap=False`: chips stay in **one** horizontal row inside the closed control; the chip
    area scrolls **horizontally** if needed. The clear (×) button and dropdown chevron stay
    **pinned** (do not scroll). Focusing the input or adding a selection scrolls the newest
    selection + input into view. Removing a chip preserves a useful scroll position. The open
    dropdown menu is unchanged. Empty value renders exactly like today. The control body
    renders at a **deterministic one-row height** at every viewport width / selection count
    (the external widget label can still wrap).
  - `wrap=None` (default, "auto"): resolve from the nearest layout ancestor — `False` inside a
    horizontal container (`st.container(horizontal=True)`), `True` in any other layout.
- **`wrap` is layout-only**: it must NOT be part of the widget identity/hash (so toggling it
  never resets the value or session state).

**Key finding:** the branch already ships this exact feature for button-like controls
(`st.button`, `st.download_button`, `st.link_button`, `st.form_submit_button`,
`st.popover`, `st.menu_button`). The proto field, the "auto default resolved on the
frontend from horizontal-container ancestry", the id-exclusion, and the test patterns all
already exist and should be mirrored. Multiselect is the **first collection** control to get
`wrap`, so the only genuinely new work is the frontend chip container (single-row +
horizontal scroll + pinned controls + scroll-into-view). Everything else is copy-the-pattern.

---

## 2. Existing patterns found in the codebase

### 2.1 The auto-resolution precedent lives on the FRONTEND, not the backend

The spec name-drops `st.markdown(width="auto")`, but the **directly reusable** precedent is
the button `wrap` feature, which resolves "auto" on the frontend via a React context that
knows the nearest layout ancestor's flex direction.

- Backend just forwards a tri-state field; absent = "auto". From `Button.proto`:

```37:39:proto/streamlit/proto/Button.proto
  // If false, the button label ellipsizes on one line instead of wrapping.
  // Absent means the frontend decides the optimal wrapping behavior based on the layout.
  optional bool wrap = 13;
```

- Backend only sets the field when the user passed a value (keeps it absent for auto):

```1761:1762:lib/streamlit/elements/widgets/button.py
        if wrap is not None:
            button_proto.wrap = wrap
```

- Frontend resolves absent → auto from `FlexContext.isInHorizontalLayout`:

```33:37:frontend/lib/src/components/shared/BaseButton/useResolvedWrap.ts
export function useResolvedWrap(wrap: boolean | null | undefined): boolean {
  const flexContext = useContext(FlexContext)
  const isInHorizontalLayout = flexContext?.isInHorizontalLayout ?? false
  return wrap ?? !isInHorizontalLayout
}
```

- `FlexContext` is provided by every layout container and exposes whether the nearest
  `st.container` ancestor is horizontal:

```21:36:frontend/lib/src/components/core/Layout/FlexContext.tsx
export interface IFlexContext {
  direction: Direction | undefined
  isInHorizontalLayout: boolean
  isInRoot: boolean
  ...
  isInContentWidthContainer: boolean
}
```

```85:105:frontend/lib/src/components/core/Layout/FlexContext.tsx
  const value = useMemo<IFlexContext>(() => {
    const isInHorizontalLayout = direction === Direction.HORIZONTAL
    ...
    return {
      direction,
      isInHorizontalLayout,
      isInRoot: isRoot ?? false,
      parentWidth,
      isInContentWidthContainer,
    }
  }, [...])
```

`useResolvedWrap` is consumed identically by `Button.tsx`, `DownloadButton.tsx`,
`FormSubmitButton.tsx`, and `MenuButton.tsx` (all `const wrap = useResolvedWrap(element.wrap)`).
The resolution rule `wrap ?? !isInHorizontalLayout` is EXACTLY what the multiselect spec asks
for (horizontal container → single row; elsewhere → wrap), so the same hook is reused as-is.

> Note on `st.markdown(width="auto")`: this is a *related but separate* mechanism. For
> markdown, the backend leaves the `width_config` **absent** when `width == "auto"`
> (`lib/streamlit/elements/markdown.py` lines 61–68), and the frontend
> (`useLayoutStyles.ts` + `FlexContext`) resolves the effective width from the same
> `isInHorizontalLayout` signal. It confirms the design principle ("absent proto field →
> frontend resolves from horizontal-container ancestry") but the button `wrap` path is the
> one to copy verbatim for multiselect.

**Recommendation: resolve `wrap=None` on the FRONTEND** (reuse `useResolvedWrap`), not the
backend. Rationale:
1. It is the established, tested pattern for this exact `wrap` feature.
2. The backend does not reliably know the rendered flex direction (theming/layout is a
   frontend concern — see `lib/streamlit/AGENTS.md` "Theming and Layout": layout calculations
   must be done in the frontend). The backend would have to introspect the active DG's parent
   block; the frontend already has the ancestor flex direction in context for free.
3. Keeps the proto tri-state (`true`/`false`/absent) semantically clean and matches every
   sibling control.

### 2.2 `wrap` is excluded from widget identity (id) — precedent

Button includes `width` in the id but deliberately omits `wrap`:

```1721:1734:lib/streamlit/elements/widgets/button.py
        element_id = compute_and_register_element_id(
            "form_submit_button" if is_form_submitter else "button",
            user_key=key,
            key_as_main_identity=True,
            dg=self.dg,
            label=label,
            icon=icon,
            help=help,
            is_form_submitter=is_form_submitter,
            type=type,
            width=width,
            icon_position=icon_position,
            shortcut=normalized_shortcut,
        )
```

Multiselect's existing id computation (note `width=width` IS included; `wrap` must NOT be):

```617:634:lib/streamlit/elements/widgets/multiselect.py
        element_id = compute_and_register_element_id(
            widget_name,
            user_key=key,
            key_as_main_identity={
                "max_selections",
                "accept_new_options",
            },
            dg=self.dg,
            label=label,
            options=formatted_options,
            default=default_values,
            help=help,
            max_selections=max_selections,
            placeholder=placeholder,
            accept_new_options=accept_new_options,
            filter_mode=filter_mode,
            width=width,
        )
```

→ Do **not** add `wrap` to this call. That alone guarantees `wrap` is not in the identity hash.

### 2.3 How the multiselect proto is populated today

```636:651:lib/streamlit/elements/widgets/multiselect.py
        proto = MultiSelectProto()
        proto.id = element_id
        proto.default[:] = default_values
        proto.form_id = form_id
        proto.disabled = disabled
        proto.label = label
        proto.max_selections = max_selections or 0
        proto.placeholder = placeholder or ""
        proto.label_visibility.value = get_label_visibility_proto_value(
            label_visibility
        )
        proto.options[:] = formatted_options
        if help is not None:
            proto.help = dedent(help)
        proto.accept_new_options = accept_new_options
        proto.filter_mode = proto_filter_mode
```

`width` flows through `create_layout_config(width=width)` and is passed to `_enqueue`
(lines 714–724). `wrap` is NOT a `LayoutConfig`/`WidthConfig` concept — it is a dedicated
proto field like on Button (a per-element `optional bool`, not a shared layout config).

### 2.4 Current frontend multiselect chip rendering (what changes for `wrap=False`)

`frontend/lib/src/components/widgets/Multiselect/Multiselect.tsx` DOM structure inside the
closed control:

```
StyledTrigger (flex row; minHeight; maxHeight = $maxHeight)      [ref = refs.setReference]
├─ StyledTagsContainer (THE scroll area) [ref = tagsContainerRef, onScroll=handleTagsScroll]
│   ├─ StyledTagGroup (display: contents)
│   │   └─ StyledTag* (chips: StyledTagText + StyledTagRemoveButton)
│   └─ StyledFilterInput
├─ StyledClearButton   (conditional; sibling of the scroll area → already pinned)
└─ StyledOpenButton    (chevron; sibling of the scroll area → already pinned)
```

The container that currently wraps chips and vertically scrolls (the prior change referenced
by the spec, issues #8671/#9085 — capped height + vertical scroll):

```72:84:frontend/lib/src/components/widgets/Multiselect/styled-components.ts
export const StyledTagsContainer = styled.div(({ theme }) => ({
  display: "flex",
  flexWrap: "wrap" as const,
  alignItems: "center",
  flexGrow: 1,
  overflowY: "auto" as const,
  overflowX: "hidden" as const,
  paddingLeft: theme.sizes.tagMarginInsideBorder,
  paddingTop: theme.sizes.tagMarginInsideBorder,
  paddingBottom: theme.spacing.none,
  paddingRight: theme.spacing.none,
  cursor: "text",
}))
```

The 5-row max-height cap (the "capped height + vertical scroll" the spec says already exists):

```307:315:frontend/lib/src/components/widgets/Multiselect/Multiselect.tsx
  // Max height: cut through 5th tag row
  const maxHeight = useMemo(() => {
    const rowHeight = `calc(${theme.sizes.elementHighlightHeight} + ${theme.sizes.tagMarginInsideBorder})`
    return `calc(4.5 * ${rowHeight} + ${theme.sizes.tagMarginInsideBorder} + 2 * ${theme.sizes.borderWidth})`
  }, [...])
```

Existing scroll-preservation logic (currently vertical `scrollTop`) that must gain a
horizontal (`scrollLeft`) variant for `wrap=False`:

```334:351:frontend/lib/src/components/widgets/Multiselect/Multiselect.tsx
  // Preserve scroll position when tags are removed via UI interaction.
  useLayoutEffect(() => {
    if (!scrollLockRef.current) return
    const savedScroll = scrollTopRef.current
    scrollLockRef.current = false
    const container = tagsContainerRef.current
    if (!container) return
    requestAnimationFrame(() => {
      container.scrollTop = savedScroll
      scrollTopRef.current = savedScroll
    })
  }, [value])

  const handleTagsScroll = useCallback((e: React.UIEvent<HTMLDivElement>) => {
    if (scrollLockRef.current) return
    scrollTopRef.current = e.currentTarget.scrollTop
  }, [])
```

**Good news for "pinned controls":** `StyledClearButton` and `StyledOpenButton` are already
siblings of `StyledTagsContainer` (not inside it). Only the tags container scrolls, so the
clear/chevron controls stay pinned for free — no structural change needed. The chevron/clear
already use `flexShrink: 0` and `alignSelf: center`.

The filter input that must be prevented from being squeezed to zero when scrolling
horizontally:

```147:158:frontend/lib/src/components/widgets/Multiselect/styled-components.ts
export const StyledFilterInput = styled(Input, {
  shouldForwardProp: (prop: string) => !prop.startsWith("$"),
})<{ $typingDisabled?: boolean; $hasValues?: boolean }>(
  ({ theme, $typingDisabled, $hasValues }) => ({
    ...
    flexGrow: 1,
    flexShrink: 1,
    flexBasis: $hasValues ? 0 : "100%",
    minWidth: $hasValues ? theme.spacing.sm : theme.spacing.threeXS,
```

### 2.5 How the frontend reads the proto field

`Multiselect.tsx` already imports `MultiSelect as MultiSelectProto` from `@streamlit/protobuf`
and receives `element: MultiSelectProto` in props. After `make protobuf`, `element.wrap` will
be typed `boolean | null` (matching `useResolvedWrap(wrap: boolean | null | undefined)`), so
`const wrap = useResolvedWrap(element.wrap)` works with no plumbing changes. `Multiselect` is
rendered within the block tree, so `FlexContext` is available in context.

---

## 3. Existing `wrap` scaffolding in the branch, and what to reuse

| Artifact | Location | Reuse for multiselect |
| --- | --- | --- |
| Tri-state proto field pattern (`optional bool wrap`, "absent = auto") | `Button.proto:39`, `DownloadButton.proto:38`, `LinkButton.proto:36`, `MenuButton.proto:29`, `Block.proto:173` (popover) | Add `optional bool wrap = 17;` to `MultiSelect.proto` (same comment). |
| Backend forward-only-if-set | `button.py` (`if wrap is not None: proto.wrap = wrap`) | Copy into `_multiselect`. |
| id-exclusion of `wrap` | button omits `wrap` from `compute_and_register_element_id` | Simply don't pass `wrap` there. |
| Frontend auto-resolution hook | `frontend/lib/src/components/shared/BaseButton/useResolvedWrap.ts` (+ `.test.tsx`) | Reuse `useResolvedWrap(element.wrap)` directly. |
| `FlexContext` horizontal-ancestry signal | `frontend/lib/src/components/core/Layout/FlexContext.tsx` | Consumed by the hook; no change. |
| Python test patterns | `lib/tests/streamlit/elements/button_test.py` (`test_button_wrap_default`, `test_button_wrap`, `test_button_wrap_excluded_from_id`) | Mirror for multiselect. |
| Frontend test patterns | `Button.test.tsx` `describe("wrap")`, `useResolvedWrap.test.tsx` | Mirror for multiselect. |
| E2E patterns | `st_button.py` / `st_button_test.py` wrap section | Mirror (collection semantics differ — see §6). |
| Container-level `FlexContainer.wrap` (bool, field 5) | `Block.proto:66`, set in `layouts.py:354/361/618` | **Not used by multiselect.** This is the container's own flex-wrap, a different axis. Do not conflate. |

**Nothing multiselect-specific exists yet.** Pills/segmented_control (`button_group.py`) do
**not** yet have `wrap` — multiselect is the first collection. So the frontend collection
behavior (single-row + horizontal scroll + scroll-into-view) has no existing collection to
copy; it must be written (design in §5). The backend/proto/auto-resolution/tests all have
direct, copyable precedents.

---

## 4. Exact files to create / modify

### Proto (1 file)
- **`proto/streamlit/proto/MultiSelect.proto`** — add field, bump the "Next" comment:
  ```proto
  // If false, selected chips stay in one horizontal row and the chip area
  // scrolls horizontally instead of wrapping onto additional rows.
  // Absent means the frontend decides based on the layout (single row inside a
  // horizontal container, wrapping otherwise).
  optional bool wrap = 17;
  // Next: 18
  ```
  (Field 17 is free; `reserved 7` stays.) Then run `make protobuf`.

### Backend (1 file)
- **`lib/streamlit/elements/widgets/multiselect.py`**
  - Add `wrap: bool | None = None` as a keyword-only param to all three `@overload`
    signatures, the public `multiselect(...)`, and the internal `_multiselect(...)`.
    Place it after `filter_mode`/`width` in the keyword-only block (keep `bind` /
    `persist_state` last to match neighbors, or place `wrap` immediately after `width`
    for grouping — pick one; recommended: right after `width=`).
  - Thread `wrap=wrap` from `multiselect` → `_multiselect`.
  - In `_multiselect`, after building the proto: `if wrap is not None: proto.wrap = wrap`.
  - Do **NOT** add `wrap` to `compute_and_register_element_id(...)`.
  - Add a `wrap` docstring block (mirror the button docstring wording, adapted to chips):
    - `None` (default): auto — single row inside a horizontal container, wraps elsewhere.
    - `True`: chips wrap onto additional rows.
    - `False`: chips stay in one row; the chip area scrolls horizontally.

### Frontend (2 files)
- **`frontend/lib/src/components/widgets/Multiselect/Multiselect.tsx`**
  - `import { useResolvedWrap } from "~lib/components/shared/BaseButton/useResolvedWrap"`.
  - `const wrap = useResolvedWrap(element.wrap)` (true = wrap rows; false = single-row scroll).
  - Pass `$wrap={wrap}` to `StyledTagsContainer` (and, if needed, to `StyledTrigger` /
    `StyledFilterInput`).
  - When `!wrap`, compute a single-row `maxHeight` (= `minElementHeight`) instead of the
    5-row cap so the control body height is deterministic.
  - Generalize the scroll bookkeeping to the active axis: track `scrollLeft` (add a
    `scrollLeftRef`) when `!wrap`, keep `scrollTop` when `wrap`. Update `handleTagsScroll`
    and the removal-restore `useLayoutEffect` to use the correct axis based on `wrap`.
  - Scroll-into-view on add/focus for `!wrap`: after a selection is added or the input is
    focused, set `tagsContainerRef.current.scrollLeft = scrollWidth` (or
    `inputRef.current.scrollIntoView({ inline: "nearest", block: "nearest" })`). The
    existing `handleContainerClick`/`handleInputPointerDown` focus flow is the hook point.
- **`frontend/lib/src/components/widgets/Multiselect/styled-components.ts`**
  - Make `StyledTagsContainer` accept a `$wrap` prop (via `shouldForwardProp` filtering
    `$`-prefixed props, like the other styled components here):
    - `$wrap` true → today's styles (`flexWrap: "wrap"`, `overflowY: "auto"`, `overflowX: "hidden"`).
    - `$wrap` false → `flexWrap: "nowrap"`, `overflowX: "auto"`, `overflowY: "hidden"`.
  - Possibly give `StyledFilterInput` a `flexShrink: 0` + sensible `minWidth` when `!wrap`
    so it isn't squeezed to 0 and stays scrollable into view (tune during implementation).
  - Keep `StyledClearButton` / `StyledOpenButton` unchanged (already pinned as siblings).

### Tests (4 files: 1 Python, 1 frontend, 1 typing, 1 E2E pair)
- **`lib/tests/streamlit/elements/multiselect_test.py`** — add `wrap` unit tests (§7).
- **`lib/tests/streamlit/typing/multiselect_types.py`** — add `wrap` typing assertions (§7).
- **`frontend/lib/src/components/widgets/Multiselect/Multiselect.test.tsx`** — add `wrap` tests (§7).
- **`e2e_playwright/st_multiselect.py`** + **`e2e_playwright/st_multiselect_test.py`** — add
  `wrap` app cases + assertions (§7). If either `_test.py` asserts a total element count,
  update it for the added instances.

---

## 5. Frontend design detail: single row + horizontal scroll + pinned controls + scroll-into-view

- **Single row:** `StyledTagsContainer` → `flexWrap: "nowrap"`. Chips already have
  `whiteSpace: "nowrap"` + `overflow: "hidden"` and `flexShrink: 0`-like sizing.
- **Horizontal scroll:** `StyledTagsContainer` → `overflowX: "auto"`, `overflowY: "hidden"`.
  Native touch/trackpad/shift-wheel scrolling comes for free (spec §"Shared no-wrap behavior").
- **Deterministic one-row height:** set `StyledTrigger` `maxHeight` to the single-row height
  (`minElementHeight`) when `!wrap`, so height no longer depends on selection count/width
  (spec "Deterministic height").
- **Pinned clear/chevron:** already siblings of the scroll area — no change. Verify visually
  that they don't get overlapped; they render after the scroll area in the flex row.
- **Scroll newest into view on add/focus:** on selection add and on input focus, set
  `container.scrollLeft = container.scrollWidth` (input is the last flex child, so this reveals
  the newest chip + input). Keyboard focus into an off-screen chip already calls `.focus()`,
  and browsers scroll focused elements into view along the scroll axis; verify with `nowrap`.
- **Preserve scroll on removal:** reuse the existing `scrollLockRef` + `useLayoutEffect`
  mechanism, but save/restore `scrollLeft` instead of `scrollTop` when `!wrap`.
- **Empty value:** with zero chips the input uses `flexBasis: "100%"`; `nowrap` is a no-op, so
  it renders exactly like today (spec requirement).
- **Open dropdown unchanged:** all changes are inside the closed-control trigger; the popover /
  `StyledListBox` are untouched.

Reuse decision: `useResolvedWrap` currently lives under `shared/BaseButton/`. It is generic
(`wrap ?? !isInHorizontalLayout`) and already imported by several widgets, so **reuse it
directly**. (Optional, non-blocking cleanup: relocate it to `core/Layout/` since it is no
longer button-specific — do this only if reviewers prefer; not required for this change.)

---

## 6. Implementation steps (in order)

1. **Proto**: edit `MultiSelect.proto` (add `optional bool wrap = 17;`), then **run
   `make protobuf`** (required — a field was added; regenerates Python + TS types).
2. **Backend**: add the `wrap` param (overloads + public + `_multiselect`), forward it, set
   `proto.wrap` only when not `None`, keep it out of `compute_and_register_element_id`, and
   write the docstring.
3. **Python unit tests**: add `wrap` tests to `multiselect_test.py`; run
   `uv run pytest lib/tests/streamlit/elements/multiselect_test.py`.
4. **Typing test**: extend `multiselect_types.py` (checked by mypy only).
5. **Frontend**: `useResolvedWrap` wiring in `Multiselect.tsx`, `$wrap` styling in
   `styled-components.ts`, axis-aware scroll logic + scroll-into-view. Run
   `make frontend-fast` (needed before E2E) if iterating on E2E.
6. **Frontend unit tests**: add `wrap` tests to `Multiselect.test.tsx`; run
   `cd frontend && yarn test lib/src/components/widgets/Multiselect/Multiselect.test.tsx`.
7. **E2E**: add app cases to `st_multiselect.py` and assertions to `st_multiselect_test.py`;
   run `make run-e2e-test st_multiselect_test.py`. (Snapshot mismatches for new snapshots are
   expected and updated manually.)
8. **`make autofix`** then **`make check`** to format/lint/type/test changed files.

---

## 7. Test strategy

### Python unit tests (mirror `button_test.py`)
Add to `lib/tests/streamlit/elements/multiselect_test.py` (in `class Multiselectbox`):
- `test_wrap_default_unset`: `st.multiselect("l", opts)` → `assert not c.HasField("wrap")`
  (auto stays absent).
- `test_wrap_true` / `test_wrap_false` (or parametrized): `st.multiselect(..., wrap=v)` →
  `assert c.wrap is v`.
- `test_wrap_excluded_from_id`: two otherwise-identical multiselects differing only in `wrap`
  collide on the id → `with pytest.raises(StreamlitDuplicateElementId): st.multiselect("same", opts, wrap=False)`
  after `st.multiselect("same", opts)`. This proves `wrap` is not in identity (mirrors
  `test_button_wrap_excluded_from_id`). `StreamlitDuplicateElementId` import already exists in
  the elements tests package (used by button_test).

Get the proto via the existing pattern in this file:
`c = self.get_delta_from_queue().new_element.multi_select`.

### Typing test (mirror existing `multiselect_types.py`)
Add inside the `if TYPE_CHECKING:` block:
```python
assert_type(multiselect("foo", ["a", "b"], wrap=True), list[str])
assert_type(multiselect("foo", ["a", "b"], wrap=False), list[str])
assert_type(multiselect("foo", ["a", "b"], wrap=None), list[str])
```
(Confirms `wrap` is accepted and does not disturb the generic return type / overloads.)

### Frontend unit tests (mirror `Button.test.tsx` `describe("wrap")` + `useResolvedWrap.test.tsx`)
Add to `Multiselect.test.tsx`, rendering inside `FlexContext.Provider` with
`isInHorizontalLayout` true/false (import `FlexContext`, `IFlexContext` from
`~lib/components/core/Layout/FlexContext`; select values via `rawValues` + `setValue` like the
existing "gets correct value from proto" test):
- `wrap=false` (explicit) → tags container is single-row / horizontally scrollable
  (assert `flexWrap: nowrap` / `overflowX: auto` on `stMultiSelectTagsContainer`, or a
  `data-*`/style assertion; the test id `stMultiSelectTagsContainer` already exists).
- `wrap=true` (explicit) → wraps (today's behavior) even inside a horizontal container.
- `wrap` unset + horizontal context → resolves to single-row (no wrap).
- `wrap` unset + vertical context → resolves to wrapping.
- Negative/anti-regression: clear (×) and chevron remain present/visible and outside the
  scroll container in the `wrap=false` case.

### E2E (mirror `st_button.py` / `st_button_test.py` wrap section)
In `st_multiselect.py`, add (wrap each in an `st.container(key=...)` for stable locators):
- a `wrap=False` multiselect with several long default selections (single-row + horizontal
  scroll; assert deterministic one-row height and pinned clear/chevron);
- a `wrap=True` multiselect (wraps as today);
- an auto (`wrap=None`) multiselect **inside `st.container(horizontal=True)`** (resolves to
  single row) vs. one in a normal vertical layout (wraps) — the core auto-default assertion the
  spec calls out.
In `st_multiselect_test.py`, assert (using `get_element_by_key` + `stMultiSelectTagsContainer`):
- `wrap=False` container is not taller than one row and scrolls horizontally
  (`scrollWidth > clientWidth`, `scrollHeight ≈ clientHeight`);
- auto inside horizontal container behaves like `wrap=False`; auto in vertical behaves like
  `wrap=True` (height comparison, mirroring `test_wrap_auto_no_wrap_inside_horizontal_container`);
- **must-not-happen**: `wrap=False` control does not grow to multiple rows / no page-level
  horizontal scrollbar appears.
- If `st_multiselect_test.py` asserts a total multiselect count anywhere, bump it for the new
  instances.
Consider desktop + one narrow viewport per the spec's "deterministic height at every width".

---

## 8. Key decisions & trade-offs (summary)

- **Where `wrap=None` resolves → FRONTEND** via the existing `useResolvedWrap`
  (`wrap ?? !isInHorizontalLayout`) reading `FlexContext.isInHorizontalLayout`. Chosen because
  it is the tested pattern for this exact feature, keeps layout logic on the frontend (per repo
  guidance), and needs zero new backend layout introspection. Backend only sends tri-state
  (`true`/`false`/absent).
- **Keeping `wrap` out of widget identity** → simply never pass `wrap` to
  `compute_and_register_element_id`, and only set `proto.wrap` when the user passed a value.
  Verified by a duplicate-id unit test (two identical multiselects differing only in `wrap`
  collide). Directly mirrors the button precedent.
- **Proto shape** → a dedicated `optional bool wrap` on `MultiSelect` (field 17), not a shared
  `WidthConfig`/`LayoutConfig` field and not the container-level `Block.FlexContainer.wrap`
  (that is the container's own flex-wrap, a different concept).
- **Frontend single-row mechanics** → toggle `StyledTagsContainer` between
  `wrap`+`overflowY:auto` (today) and `nowrap`+`overflowX:auto` via a `$wrap` prop; pin the
  clear/chevron by leaving them as siblings of the scroll area (already the case); make height
  deterministic by capping `StyledTrigger` at one row when `!wrap`; add axis-aware
  scroll-preservation and scroll-newest-into-view. This collection behavior is net-new (no
  existing collection `wrap` to copy) and is the main implementation effort.
- **`make protobuf` is required** (a field is added).
