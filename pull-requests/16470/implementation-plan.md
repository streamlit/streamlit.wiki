# Implementation plan: `wrap` for `st.checkbox` and `st.toggle`

Spec: `specs/2026-07-23-horizontal-wrap-control/product-spec.md` (scoped to checkbox & toggle only).

## Summary

Add a keyword-only `wrap: bool | None = None` parameter to `st.checkbox` and
`st.toggle`, matching the already-shipped behavior on `st.button` /
`st.download_button` / `st.link_button` / `st.popover` / `st.menu_button`.

- `wrap=False` → keep the control on one line; the label ellipsizes; the
  checkbox indicator / toggle switch and the help icon stay visible.
- `wrap=True` → the label may wrap onto multiple lines (today's behavior).
- `wrap=None` (default, "auto") → resolved on the frontend via
  `useResolvedWrap` + `FlexContext`: no-wrap inside a horizontal container,
  wrap otherwise. Mirrors the button precedent.
- Native `title` tooltip with the full plain-text label when the resolved
  `wrap` is no-wrap AND `help` is not set (help tooltip otherwise takes over).
- `wrap` is layout-only: excluded from the element id (no state reset).

## Existing patterns to follow

- Button proto field: `optional bool wrap = 13;` (comment explains auto).
- Button backend: `if wrap is not None: button_proto.wrap = wrap`, and `wrap`
  NOT passed to `compute_and_register_element_id`.
- Frontend button: `useResolvedWrap(element.wrap)` + `DynamicButtonLabel`
  (`truncate={!wrap}`, MutationObserver syncing a native `title`).
- `wrap` already in `EXCLUDED_KWARGS_FOR_ELEMENT_ID_COMPUTATION`.

## Files to change

### Proto
- `proto/streamlit/proto/Checkbox.proto`: add `optional bool wrap = 12;` with a
  comment mirroring `Button.proto`. Run `make protobuf`.

### Backend
- `lib/streamlit/elements/widgets/checkbox.py`:
  - Add `wrap: bool | None = None` (keyword-only) to `checkbox()`, `toggle()`,
    `_checkbox()`.
  - Forward `wrap` from `checkbox()`/`toggle()` into `_checkbox()`.
  - In `_checkbox()`: `if wrap is not None: checkbox_proto.wrap = wrap`.
  - Do NOT add `wrap` to `compute_and_register_element_id`.
  - Add `wrap` docstrings to both public methods (model on button wording,
    adapted for the binary control: indicator/switch and help icon stay
    visible).

### Frontend
- New shared hook `frontend/lib/src/hooks/useTitleTooltipSync.ts`: extracts the
  MutationObserver-based native `title` sync currently inline in
  `DynamicButtonLabel`. Returns `{ titleRef, labelTextRef }`.
- Refactor `DynamicButtonLabel.tsx` to use the shared hook (behavior-preserving;
  guarded by existing button unit + e2e tests).
- `frontend/lib/src/components/widgets/Checkbox/Checkbox.tsx`:
  - `const wrap = useResolvedWrap(element.wrap)` and
    `const truncate = !wrap`, `const addTitleTooltip = !wrap && !element.help`.
  - Use `useTitleTooltipSync` to set the title on `StyledContent` and read plain
    text from a `display: contents` span wrapping the label markdown.
  - Pass `truncate` to `StreamlitMarkdown` and `$truncate` to styled components.
- `frontend/lib/src/components/widgets/Checkbox/styled-components.tsx`:
  - Add `$truncate` to `StyledContent`, `StyledCheckboxRoot`, `StyledSwitchRoot`.
  - When truncating: root gets `flexGrow: 1; minWidth: 0` (fill available width
    so the label can be constrained), `StyledContent` gets `minWidth: 0` (allow
    the markdown to shrink and ellipsize). Indicator/track already `flexShrink:
    0`; help icon keeps its intrinsic size (no minWidth:0), so both stay visible.

## Tests

- Backend `lib/tests/streamlit/elements/checkbox_test.py`:
  - `test_wrap_default` (no `wrap` field set), `test_wrap` (True/False forwarded)
    for both checkbox and toggle, `test_wrap_excluded_from_id` (duplicate id
    collision proves it is excluded).
- Typing `lib/tests/streamlit/typing/checkbox_types.py`: add
  `wrap=True/False/None` assertions for checkbox and toggle.
- Frontend `Checkbox.test.tsx`: title present when `wrap=false`; absent by
  default in vertical; present under a horizontal `FlexContext` (auto); absent
  with explicit `wrap=true` in horizontal; absent when `help` is set. Cover both
  checkbox and toggle variants.
- E2E `e2e_playwright/st_checkbox.py` + `_test.py` and `st_toggle.py` +
  `_test.py`: add a narrow-width `wrap=False`, an auto vertical, a `help`
  precedence, and an auto-inside-horizontal-container scenario (mirror
  `st_button` wrap tests). Update element counts if asserted.

## Verification

- `make protobuf`, then Python + frontend checks, then targeted e2e.
