# Implementation plan: `wrap` for `st.pills` and `st.segmented_control`

Feature name: **horizontal-wrap-control** (branch: `lukasmasuch/quito-v3`)

**Scope (CRITICAL):** Implement `wrap` for `st.pills` and `st.segmented_control` only. Do **not** implement wrap for `st.container`, `st.columns`, `st.multiselect`, buttons, checkbox, toggle, or other commands in this slice.

Product source: `specs/2026-07-23-horizontal-wrap-control/product-spec.md` (section `st.pills` and `st.segmented_control`). Related issues: [#13516](https://github.com/streamlit/streamlit/issues/13516), [#12645](https://github.com/streamlit/streamlit/issues/12645), [#12038](https://github.com/streamlit/streamlit/issues/12038).

---

## 1. Feature requirements summary (pills + segmented_control only)

Add keyword-only parameter to both commands:

```python
def pills(..., *, ..., wrap: bool | None = None) -> ...
def segmented_control(..., *, ..., wrap: bool | None = None) -> ...
```

| Value | Behavior |
|-------|----------|
| `None` (default) | Auto: resolves to `False` inside a horizontal container (`st.container(horizontal=True)`) and `True` in any other layout |
| `True` | Options wrap to additional rows when they cannot fit (today's behavior) |
| `False` | Options remain in one row; the option group scrolls horizontally if needed |

Command-specific rules:

- Option buttons retain current minimum height and single-line labels (already `whiteSpace: nowrap` on toggle buttons).
- With `width="content"`, options use natural widths.
- With `width="stretch"`, options distribute across available width when they fit; if not, stop shrinking below usable minimum (`flex: 1 1 fit-content` already) and the group scrolls.
- On initial render, a selected option that would otherwise be off-screen is scrolled into view. Keyboard focus does the same while navigating.
- Selection behavior, return values, and callbacks are unchanged.
- Changing `wrap` must not reset widget value / session state.
- Overflow is local to the element (never page-level scrollbar).
- Native horizontal scrolling; keyboard focus auto-scrolls off-screen items into view.
- No content removed from DOM.

**Explicit non-goals for this slice:** layout containers, multiselect, buttons/checkbox/toggle (button-family wrap already exists separately).

---

## 2. Do pills and segmented_control share the same code path?

**Yes — fully shared.** Both are thin public APIs over one backend + one frontend path:

| Layer | Shared path | Differentiation |
|-------|-------------|-----------------|
| Public API | `ButtonGroupMixin.pills` / `.segmented_control` in `lib/streamlit/elements/widgets/button_group.py` | `style="pills"` vs `style="segmented_control"` |
| Internal | `_internal_button_group` → `_button_group` → `_build_proto` | Same |
| Proto | `ButtonGroup` message (`proto/streamlit/proto/ButtonGroup.proto`) | `Style.PILLS` vs `Style.SEGMENTED_CONTROL` |
| Frontend | `frontend/lib/src/components/widgets/ButtonGroup/ButtonGroup.tsx` | Chooses pill vs segmented styled buttons |
| Styles | `StyledToggleButtonGroup` + pill/segmented toggle buttons in `frontend/lib/src/components/shared/BaseButton/styled-components.ts` | Gaps, radii, border overlap |
| AppTest | `at.pills` / `at.segmented_control` filter `button_group` by style | Same `ButtonGroup` widget class |
| Tests | `lib/tests/streamlit/elements/button_group_test.py` already parametrizes over both commands | Same |

**Implication:** Implement `wrap` once on the shared ButtonGroup path. Both commands get the feature automatically. Overloads/docstrings must still be updated on both public methods.

---

## 3. Relevant existing patterns found in the codebase

### 3.1 Shared ButtonGroup path (target of this work)

| Piece | Path | Notes |
|-------|------|-------|
| Backend mixin | `lib/streamlit/elements/widgets/button_group.py` | `pills` / `segmented_control` → `_internal_button_group` → `_button_group` |
| Proto builder | `_build_proto(...)` in same file | Builds `ButtonGroupProto`; no `wrap` field yet |
| Element ID | `compute_and_register_element_id(style, ..., key_as_main_identity={"click_mode"}, ...)` | Hashes options/default/click_mode/style/width/label/help — **do not add `wrap`** |
| Proto | `proto/streamlit/proto/ButtonGroup.proto` | Fields through 16; next id 17 |
| Frontend widget | `frontend/lib/src/components/widgets/ButtonGroup/ButtonGroup.tsx` | Uses `shouldWidthStretch(widthConfig)` → `$containerWidth` |
| Group styles | `StyledToggleButtonGroup` | **Hardcodes `flexWrap: "wrap"` today** — primary CSS change site |
| Option styles | `StyledPillsToggleButton` / `StyledSegmentedControlToggleButton` | Stretch uses `flex: 1 1 fit-content`; labels already nowrap |

### 3.2 Button-family `wrap` (best API/proto/frontend precedent)

Already shipped for `st.button`, download/link/form-submit buttons, popover, menu_button:

| Pattern | Location |
|---------|----------|
| Keyword-only `wrap: bool \| None = None` | e.g. `lib/streamlit/elements/widgets/button.py` |
| Proto `optional bool wrap` — set only when not `None` | e.g. `Button.proto` field 13; `if wrap is not None: proto.wrap = wrap` |
| Frontend resolve auto via layout | `frontend/lib/src/components/shared/BaseButton/useResolvedWrap.ts` |
| Auto rule | `return wrap ?? !isInHorizontalLayout` |
| Horizontal awareness | `FlexContext.isInHorizontalLayout` (`frontend/lib/src/components/core/Layout/FlexContext.tsx`) |
| Unit tests for resolve | `useResolvedWrap.test.tsx` |
| E2E for auto + explicit | `e2e_playwright/st_button.py` / `st_button_test.py` (`test_wrap_false_*`, `test_wrap_auto_no_wrap_inside_horizontal_container`) |

**Reuse `useResolvedWrap` directly** for ButtonGroup — same tri-state semantics as the product spec.

### 3.3 Markdown `width="auto"` precedent (conceptual, not code to copy)

- Backend: `st.markdown(..., width="auto")` omits width config when auto (`lib/streamlit/elements/markdown.py`).
- Frontend: missing width config → `DimensionType.AUTO` in `useLayoutStyles.ts`, which flex-resolves differently in horizontal vs vertical parents via `FlexContext`.
- Spec cites this as the UX precedent for adaptive defaults; for wrap, the **button** path (`useResolvedWrap`) is the concrete implementation to follow.

### 3.4 Horizontal containers

- Backend: `st.container(horizontal=True)` sets `flex_container.direction = HORIZONTAL` and `flex_container.wrap = True` (`layouts.py`).
- Frontend: `FlexContextProvider` sets `isInHorizontalLayout` from direction; children consume via `useContext(FlexContext)`.
- Columns are also horizontal flex containers, so auto wrap for pills/segmented_control inside columns also resolves to `False` (matches spec: "inside a horizontal container").

### 3.5 Horizontal scroll + scroll-into-view precedents

| Pattern | Path | Relevance |
|---------|------|-----------|
| Tab list overflow | `Tabs/styled-components.ts` (`overflowX: "auto"`) | Local horizontal scroll |
| Active tab into view | `Tabs.tsx` `scrollIntoView({ block: "nearest", inline: "nearest" })` | Selected option on mount / selection change |
| Columns wrap=False scroll | agent-wiki `16367` (already implemented on another branch) | Local overflow, no page scroll |
| JSDOM stub | `frontend/vitest.setup.ts` stubs `scrollIntoView` | Unit tests won't assert real scrolling |

### 3.6 Related agent-wiki / partial work

| Artifact | Relevance |
|----------|-----------|
| `agent-wiki/pull-requests/16367/` | Columns-only wrap slice (done/QA pass on other branch) — **out of scope** here |
| Button-family wrap | Already on this codebase — **reuse**, do not reimplement resolve logic |
| No agent-wiki notes for pills/segmented `wrap` yet | This plan is the first pills/segmented slice plan |
| Spec folder | `specs/2026-07-23-horizontal-wrap-control/product-spec.md` only (no tech-spec) |

### 3.7 Existing pills wrap regression (different meaning)

`e2e_playwright/st_pills.py` + `test_pills_regression_no_wrap_at_app_start` covers **gh-12067** (unwanted wrap of 3 short options at app start due to a layout bug). That is unrelated to the new API but must keep passing; new `wrap=False` scroll cases should not break it.

---

## 4. Files to create or modify

### Proto

| File | Change |
|------|--------|
| `proto/streamlit/proto/ButtonGroup.proto` | Add `optional bool wrap = 17;` with comment: absent = auto (frontend resolves from layout); false = single-row scroll; true = allow wrap. Update `// next id`. |
| Generated outputs | Run `make protobuf` (Python + TS protobuf packages) |

### Backend

| File | Change |
|------|--------|
| `lib/streamlit/elements/widgets/button_group.py` | Add `wrap` to all `pills` / `segmented_control` overloads + implementations; thread through `_internal_button_group` → `_button_group` → `_build_proto`; set `proto.wrap` only when `wrap is not None`; docstrings (Numpydoc bullets matching button wrap tone, adapted for option-group scroll); **do not** pass `wrap` into `compute_and_register_element_id` |

### Frontend

| File | Change |
|------|--------|
| `frontend/lib/src/components/widgets/ButtonGroup/ButtonGroup.tsx` | `useResolvedWrap(element.wrap)`; pass `$wrap` into styled group; when `!$wrap`, scroll selected option into view on mount / when selection changes (Tabs pattern) |
| `frontend/lib/src/components/shared/BaseButton/styled-components.ts` | `StyledToggleButtonGroup`: accept `$wrap`; `flexWrap: $wrap ? "wrap" : "nowrap"`; when `!$wrap`: `overflowX: "auto"`, keep `maxWidth`/`width` so stretch still fills parent; ensure overflow stays on the group (local scrollport) |
| `useResolvedWrap.ts` | **No change** — reuse as-is |

### Tests

| File | Change |
|------|--------|
| `lib/tests/streamlit/elements/button_group_test.py` | Parametrized proto tests: `wrap=True/False` sets field; default/`None` leaves unset (`HasField("wrap")` is False) |
| `lib/tests/streamlit/typing/pills_types.py` | `assert_type(..., wrap=True/False/None)` |
| `lib/tests/streamlit/typing/segmented_control_types.py` | Same |
| `frontend/.../ButtonGroup/ButtonGroup.test.tsx` | Resolve auto via FlexContext; explicit true/false; styles/DOM attributes reflecting wrap vs nowrap + overflow; selection still works with wrap=false |
| `e2e_playwright/st_pills.py` + `st_pills_test.py` | Scenarios below |
| `e2e_playwright/st_segmented_control.py` + `st_segmented_control_test.py` | Mirror critical scenarios (or one shared scenario file if preferred — existing pattern is per-command files) |

### Optional / probably not needed

| File | Notes |
|------|-------|
| `lib/streamlit/testing/v1/element_tree.py` | No API change required unless exposing `wrap` on AppTest `ButtonGroup` (nice-to-have, not required for feature) |
| `lib/tests/streamlit/runtime/state/widgets_test.py` | Signature map for pills/segmented — update only if that test enumerates kwargs and fails |

---

## 5. Implementation steps (ordered)

### Step 1 — Proto

1. Add to `ButtonGroup.proto`:

```protobuf
  // If false, options stay on one row and the group scrolls horizontally.
  // Absent means the frontend decides based on layout (no wrap in horizontal
  // containers; wrap otherwise).
  optional bool wrap = 17;
```

2. Run `make protobuf`.

### Step 2 — Backend API plumbing

1. Add `wrap: bool | None = None` to every `pills` / `segmented_control` overload and both implementations (after `width` / near other layout kwargs, still keyword-only).
2. Pass `wrap=wrap` into `_internal_button_group` and `_button_group`.
3. Extend `_build_proto` with `wrap: bool | None = None`; if `wrap is not None: proto.wrap = wrap`.
4. **Identity:** omit `wrap` from `compute_and_register_element_id(...)` kwargs (same as buttons). This satisfies "changing wrap must not reset widget value" for unkeyed widgets; keyed widgets already ignore layout kwargs via `key_as_main_identity={"click_mode"}`.
5. Docstrings: document `None` / `True` / `False` like button wrap, but describe option-group scrolling (not label ellipsis). Mention auto resolution inside horizontal containers.

### Step 3 — Frontend layout CSS

1. In `StyledToggleButtonGroup`, add `$wrap: boolean`.
2. Map:
   - `$wrap === true`: keep today's `flexWrap: "wrap"` (and existing gaps).
   - `$wrap === false`: `flexWrap: "nowrap"`, `overflowX: "auto"`, `overflowY: "hidden"` (or `visible` if needed for focus rings — verify visually), width/maxWidth unchanged so stretch still uses full parent width.
3. Stretch option flex (`1 1 fit-content`) already matches "don't shrink below usable minimum"; with nowrap + overflow, excess options scroll instead of wrapping. Confirm segmented border-overlap still looks correct when scrolled.
4. Prefer the **toggle group** as the scrollport (not the page, not `StyledButtonGroup` alone) so the widget label stays fixed and only options scroll.

### Step 4 — Frontend resolve + scroll-into-view

1. In `ButtonGroup.tsx`:

```tsx
const wrap = useResolvedWrap(element.wrap)
```

2. Pass `$wrap={wrap}` to `StyledToggleButtonGroup`.
3. When `!wrap`, scroll the selected option into view:
   - On mount and when `value` / options change.
   - Prefer Tabs pattern: `querySelector("[data-selected]")` (or React Aria selected) + `scrollIntoView({ block: "nearest", inline: "nearest", behavior: reduceMotion ? "instant" : "smooth" })`.
   - Rely on native focus scrolling for keyboard navigation into off-screen options; add custom focus handlers only if e2e shows a gap.
4. Do not remove options from the DOM when overflowing.

### Step 5 — Unit / typing tests

1. Python: assert proto field for explicit true/false; assert unset for default.
2. Typing tests for both commands.
3. Frontend: FlexContext horizontal → auto resolves to no-wrap; vertical → wrap; explicit overrides; group has overflow/nowrap styles when wrap=false; click selection still updates widgetMgr.

### Step 6 — E2E tests

Add to existing pills / segmented_control apps + tests (keep gh-12067 regression). Suggested scenarios (aggregate where possible):

| ID | Scenario | Assert |
|----|----------|--------|
| E1 | Many options, `wrap=False`, narrow width | Single row height; `scrollWidth > clientWidth` on option group; page does not gain horizontal scroll |
| E2 | Same options, `wrap=True` (or default in vertical) | Multiple rows / taller than E1 |
| E3 | Default (`None`) inside `st.container(horizontal=True, width=...)` | Behaves like no-wrap (single row) |
| E4 | Default outside horizontal container | Behaves like wrap (today) |
| E5 | `width="stretch"` + `wrap=False` + too many options | Options don't collapse below usable min; group scrolls |
| E6 | `width="content"` + `wrap=False` | Natural option widths; scroll if constrained by parent |
| E7 | Selected default near end of long list + `wrap=False` | Selected option visible after load (scrolled into view) |
| E8 | Change `wrap` True↔False with stable `key` | Selection / session state preserved across rerun |
| E9 | Keyboard Tab/arrow into off-screen option | Option becomes visible in scrollport |
| E10 | Existing gh-12067 regression | Still passes |

Mirror a minimal subset for segmented_control (E1/E3/E7 sufficient if pills covers the rest thoroughly).

### Step 7 — Validation

1. `uv run pytest lib/tests/streamlit/elements/button_group_test.py`
2. Frontend: `yarn test lib/src/components/widgets/ButtonGroup/ButtonGroup.test.tsx` (from `frontend/`)
3. `make run-e2e-test st_pills_test.py` and `st_segmented_control_test.py`
4. `make check` before finishing

---

## 6. Key decisions and trade-offs

### D1 — One proto field on shared `ButtonGroup` ✅

Both commands share one message. A single `optional bool wrap` covers both. No per-style fields.

### D2 — Resolve auto on the frontend (not backend) ✅

Matches button-family wrap and markdown auto-width: backend leaves proto unset for `None`; frontend uses `FlexContext`. Backend cannot know visual parent flex direction reliably across all nesting.

### D3 — Reuse `useResolvedWrap` ✅

Identical auto semantics (`wrap ?? !isInHorizontalLayout`). Avoids a second helper. If the hook's JSDoc says "button label", broaden the comment slightly to "button-like / option-group wrap" — optional cleanup.

### D4 — Omit `wrap` from element ID ✅

Required so unkeyed widgets don't reset when authors toggle wrap. Aligns with buttons (wrap not hashed). Trade-off: wrap is "presentation-only" for identity — acceptable per product spec.

### D5 — Scrollport = `StyledToggleButtonGroup`, not the element container

Keeps the widget label fixed; overflow stays local. Trade-off: segmented control's continuous border must still look coherent while scrolling (existing negative margins / overlapping borders). Verify visually; if broken, consider an inner scroll wrapper with the button row as flex nowrap child.

### D6 — Custom `scrollIntoView` for selection vs native-only

Spec requires selected option visible on initial render. Native focus scrolling alone does not cover "selected but not focused" defaults. Follow Tabs' explicit `scrollIntoView`. Prefer `inline: "nearest"` to avoid unnecessary motion. Trade-off: small Effect; justified as DOM/external sync.

### D7 — Stretch + wrap=False interaction

Keep existing `flex: 1 1 fit-content` on options. When the sum of mins exceeds container width, flex items stop shrinking at content min and the nowrap row overflows → horizontal scroll. Do **not** force `flex: 0 0 auto` unless stretch distribution when options *fit* regresses.

### D8 — Scope vs full product spec

Full spec also covers container/columns/multiselect/buttons/checkbox/toggle. Buttons already shipped; columns planned/done elsewhere (`16367`). This slice only ButtonGroup. Avoid generalizing container overflow helpers until needed.

### D9 — Default behavior change inside horizontal containers

Auto `None` → no-wrap inside horizontal layouts is an intentional behavior change (spec: existing apps keep wrapping everywhere **except** controls inside horizontal containers). Accept as product intent; call out in PR description. Outside horizontal layouts, default remains wrap-to-rows (no visual change).

---

## 7. Test strategy

### Python unit

- Proto presence/absence for `wrap`.
- Both `st.pills` and `st.segmented_control` (parametrize like existing width tests).
- Invalid type optional (only if other widgets validate wrap types — buttons currently trust typing; match that unless a shared validator exists).

### Python typing

- `wrap=True` / `False` / `None` accepted on both commands without breaking return-type overloads.

### Frontend unit

- `useResolvedWrap` already covered — ButtonGroup tests should mount under `FlexContext` providers.
- Assert `$wrap`/styles: nowrap + overflow-x when resolved false; wrap when true.
- Selection / multi-select / required behaviors unchanged with wrap=false.
- Optionally assert `scrollIntoView` called when wrap=false and selection exists (mock already in vitest setup).

### E2E

- Prefer behavioral asserts (`bounding_box` height, `scrollWidth`/`clientWidth`, `scrollLeft`, selected option visibility) over many full-widget screenshots.
- One snapshot each for wrap=false overflow row (pills + segmented) is enough for visual lock.
- Update any `to_have_count` if new widgets are appended to existing app scripts.
- Keep `test_pills_regression_no_wrap_at_app_start`.

### Manual / QA checklist (quick)

- Narrow mobile viewport with many pills, wrap=False → single-row scroll.
- Horizontal toolbar: default pills stay one row next to other controls.
- Stretch width with 2 options that fit → equal-ish stretch, no scrollbar.
- Stretch with 12 options → scroll, options readable.
- Form + fragment + keyed widget: toggle wrap without losing selection.

---

## 8. Architecture sketch

```mermaid
flowchart LR
  subgraph Backend
    Pills["st.pills(wrap=...)"]
    Seg["st.segmented_control(wrap=...)"]
    IBG["_internal_button_group"]
    Proto["ButtonGroupProto.wrap optional"]
    Pills --> IBG
    Seg --> IBG
    IBG --> Proto
  end

  subgraph Frontend
    BG["ButtonGroup.tsx"]
    Resolve["useResolvedWrap + FlexContext"]
    Style["StyledToggleButtonGroup flex-wrap / overflow-x"]
    Scroll["scrollIntoView selected when !wrap"]
    Proto --> BG
    BG --> Resolve
    Resolve --> Style
    Resolve --> Scroll
  end
```

---

## 9. Open risks / watch items

1. **Segmented control border continuity** while horizontally scrolling (overlapping borders / radius on first/last visible vs DOM first/last).
2. **Focus ring clipping** if `overflowY: hidden` is too aggressive — verify `:focus-visible` outlines.
3. **Scrollbar discoverability** — native scrollbars OK (unlike tabs which hide them); keep visible so overflow is obvious.
4. **Columns as horizontal flex** — auto wrap=False inside columns may surprise authors who expected wrapping there; matches written spec.
5. **Existing snapshot drift** — if default inside any horizontal layout in e2e apps changes height, update snapshots intentionally.

---

## 10. Success criteria

- `wrap` works identically for pills and segmented_control via shared ButtonGroup.
- Auto default matches button-family resolve rules.
- `wrap=False` yields local horizontal scroll without page scrollbar or DOM pruning.
- Selected/focused options remain reachable.
- Widget identity/state stable when wrap changes.
- Unit + typing + e2e coverage green; gh-12067 regression still passes.
