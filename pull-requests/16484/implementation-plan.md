# Implementation plan: `wrap` for `st.container(horizontal=True)`

Scope (this branch only): add the `wrap: bool | None = None` keyword-only parameter to
`st.container`. The broader spec (columns, controls, buttons) is out of scope here.

Spec: `specs/2026-07-23-horizontal-wrap-control/product-spec.md`

## Behavior

- `wrap` applies only when `horizontal=True`.
- `wrap=None` (default) and `wrap=True`: keep today's behavior — a horizontal container
  wraps its children onto additional rows. No adaptive/auto resolution for the container.
- `wrap=False`: children stay in a single row; the container scrolls horizontally when the
  children don't fit (overflow-x), instead of wrapping or overflowing the page.
- Passing an explicit `wrap` (True or False) with `horizontal=False` raises
  `StreamlitAPIException` (spec requires this for `wrap=False`; we also raise for `wrap=True`
  because `wrap` only applies to horizontal containers — fail-fast, no silent no-op).
- `wrap` is layout-only; it never affects widget state.

## Key finding

The proto `Block.FlexContainer.wrap` (bool, field 5) ALREADY exists and is consumed by the
frontend (`flex-wrap: wrap|nowrap`). Today a horizontal container always sets `wrap=True`.
So **no proto change is needed**. The new render path is "horizontal + nowrap", which needs
horizontal scrolling enabled on the frontend.

## Backend — `lib/streamlit/elements/layouts.py` (`container`)

1. Add `wrap: bool | None = None` to the signature, right after `horizontal`.
2. Validate: `if wrap is not None and not horizontal: raise StreamlitAPIException(...)`.
3. Proto mapping in the `if horizontal:` branch:
   `block_proto.flex_container.wrap = wrap is not False`  (None/True -> True, False -> False).
   Vertical branch unchanged (`wrap = False`).
4. Docstring: add `wrap` parameter docs + a horizontal no-wrap toolbar example.

## Frontend — enable horizontal scrolling for horizontal + nowrap

Files:
- `frontend/lib/src/components/core/Block/Block.tsx` (`FlexBoxContainer`)
- `frontend/lib/src/components/core/Block/styled-components.ts` (`StyledFlexContainerBlock`)

Logic:
- In `FlexBoxContainer`, compute `enableHorizontalScroll = direction === HORIZONTAL && !$wrap`.
- When enabled, set `overflow-x: auto` on `StyledFlexContainerBlock`. When the container also
  has a fixed pixel height (`layout_styles.overflow === "auto"`), keep both axes scrollable.
- Because CSS coerces `overflow-y: visible` to `auto` when `overflow-x` is `auto`, add small
  vertical padding + compensating negative margin so focus rings/box-shadows on child buttons
  are not clipped (verify visually; tune the value against the button focus shadow).
- Content-width children (e.g. `st.button`, default `width="content"`) already use
  `flex: 0 0 fit-content` (no shrink), so they overflow → scroll. Stretch children keep their
  existing shrink-to-fill behavior. No child flex changes needed for the container case.

## Tests

- Python unit (`lib/tests/streamlit/elements/layouts_test.py` or container test): assert
  `flex_container.wrap` is True for `horizontal=True` default/`wrap=True`, False for
  `horizontal=True, wrap=False`; assert `StreamlitAPIException` for `wrap=False`/`wrap=True`
  with `horizontal=False`; assert vertical default unchanged.
- Frontend unit (`Block.test.tsx`): horizontal block + `wrap:false` → `flex-wrap: nowrap` +
  `overflow-x: auto`; horizontal block + `wrap:true` → no `overflow-x: auto`.
- E2E: extend `st_layouts_container_directions.py` / `_test.py` with a
  `st.container(horizontal=True, wrap=False, key=...)` toolbar of buttons; assert
  `overflow-x: auto` via CSS and add a snapshot at a narrow viewport.

## Verification

- `make debug` with a toolbar app: verify one-row + horizontal scroll at narrow width,
  focus ring visibility while scrolling, and that `wrap=True`/default still wraps.
- `make check`.
