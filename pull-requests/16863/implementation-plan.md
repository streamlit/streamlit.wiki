# Implementation plan: `position` on `@st.dialog`

This plan adds `position: "left" | "center" | "right" = "center"` to `@st.dialog`. It does **not** add `st.drawer`. Do not implement from this file until the feature work is started.

Related GitHub issue: [streamlit/streamlit#8186](https://github.com/streamlit/streamlit/issues/8186) (originally proposed a new `st.drawer` component). Product direction for this change: extend `@st.dialog` with side placement only.

Architecture refs: `.claude/skills/understanding-streamlit-architecture/SKILL.md`, `wiki/new-feature-guide.md`. Dialogs are **blocks** (`Block.proto` `oneof type { Dialog dialog = 11 }`), not `Element.proto` types. They render from `Block.tsx`, not `ElementNodeRenderer`. Follow the existing `width` / `DialogWidth` path; do not treat this as a new element.

---

## 1. Summary of feature requirements

Add a keyword-only `position` parameter to `@st.dialog`:

| Value | Behavior |
| --- | --- |
| `"center"` (default) | Current modal: centered panel, overlay top/bottom padding, overlay-scroll for tall content. Unchanged. |
| `"left"` | Full-height dismissible drawer attached to the left edge of the viewport. |
| `"right"` | Full-height dismissible drawer attached to the right edge of the viewport. |

**Placement/layout only.** Do not change:

- Dismiss: overlay click, ESC, close (×) button
- `on_dismiss` (`"ignore"` / `"rerun"` / callback)
- `dismissible`
- `width` (`"small"` / `"medium"` / `"large"`) — drawers keep the same width mapping so they are not always full-width
- `icon`
- Fragment / partial-rerun behavior
- One-dialog-at-a-time (`has_dialog_opened`)
- Nested-dialog prohibition
- Parallel-fragment prohibition (`_check_not_parallel_worker("@st.dialog")`)
- Overlay `shouldCloseOnInteractOutside` (popover / date / color-picker / menu / JSON tooltip hosts)

**Do not** create `st.drawer`. **Do not** add slide-in animation. Backdrop color, z-index, and React Aria modal focus-lock stay as they are.

Issue #8186 asked for different drawer *behavior* (background click does not dismiss, background remains scrollable). That is explicitly **out of scope**. Side dialogs use the same dismiss and overlay contract as center dialogs.

---

## 2. Relevant existing patterns found in the codebase

### 2.1 End-to-end dialog path

```
@st.dialog (dialog_decorator.py)
  -> event_dg._dialog()          (layouts.py, internal)
  -> Dialog._create()            (elements/lib/dialog.py)
  -> Block proto (dialog { ... })
  -> Dialog open() re-sends block with is_open
  -> frontend Block.tsx sees node.deltaBlock.dialog
  -> Dialog.tsx maps proto -> <Modal size=...>
  -> shared Modal (react-aria ModalOverlay + Dialog)
```

Public API is the decorator only (`lib/streamlit/__init__.py`: `dialog = _dialog_decorator`). `_dialog` is internal.

### 2.2 Proto enum with 0 = default (copy this)

`Block.Dialog.DialogWidth`: `SMALL = 0; LARGE = 1; MEDIUM = 2`. Unset proto3 enum is `0`, so old messages stay small/center-compatible.

Python: `DialogWidth` `TypeAlias` + `_process_dialog_width_input()` in `elements/lib/dialog.py`.

Frontend: `mapDialogWidthToModalSize()` in `Dialog.tsx` with `assertNever` in the `default` branch.

### 2.3 Invalid values: follow `on_dismiss`, not `width`

`_process_dialog_width_input` **silently** maps anything that is not `"large"` / `"medium"` to `SMALL`. Do **not** copy that for `position`.

`Dialog._create` validates `on_dismiss` with `StreamlitValueError("on_dismiss", ["'ignore'", "'rerun'", "a callback function"])`. Raise the same exception type for bad `position` values.

### 2.4 Identity

`compute_and_register_element_id("dialog", ..., title=, dismissible=, width=, icon=, on_dismiss=)` already hashes layout-ish kwargs. Add `position=` so two dialogs that differ only by position do not share an ID (same motivation as issue #10907 stale-content guard).

### 2.5 Keyword-only public params

`dialog_decorator` already has `*` before `width`. Add `position` next to `width` (still keyword-only). Typing tests already reject positional option args (`dialog("Positional option", "small")`).

### 2.6 Layout CSS (what `"center"` must keep)

`StyledDialogOverlay` (`styled-components.ts`):

- `position: fixed; inset: 0; display: flex`
- `alignItems: flex-start; justifyContent: center`
- `paddingTop` / `paddingBottom`: `theme.spacing.threeXL` (2rem / 32px)
- `overflowY: auto` — panel has **no** `maxHeight`; tall content scrolls on the overlay so element toolbars (`top: -2.65rem`) are not clipped

`StyledDialogPanel`:

- `borderRadius: theme.radii.xxl` (1rem)
- `margin: theme.spacing.lg` (1rem) — this plus overlay padding is why `test_medium_width_dialog_keeps_narrow_viewport_gutter` expects `x ≈ 16`, `y ≈ 48` (32px padding + 16px margin)
- `maxWidth: calc(100% - lg - lg)` gutter cap
- `overflow: hidden`, flex column, optional `width` from size

E2E gutter math to preserve for center: overlay padding 32px + panel margin 16px = 48px top; 16px side gutters.

### 2.7 Modal is Dialog-only

`frontend/lib/src/components/shared/Modal/Modal.tsx` is imported only by `Dialog.tsx`. Safe to add a `position` prop there. Do **not** touch `frontend/app/src/components/StreamlitDialog/` (connection / error modals; unrelated).

### 2.8 This is a Block field, not a new element

`wiki/new-feature-guide.md` step 1 (new `Element.proto` + `ElementNodeRenderer`) does **not** apply. Change `message Dialog` in `Block.proto` field **7**, then `make protobuf`. Frontend registration in `Block.tsx` already passes the whole `dialog` proto into `Dialog`.

---

## 3. Files to create or modify

No new Python/TS modules. No new public API names.

### Proto (source + generated)

| File | Change |
| --- | --- |
| `proto/streamlit/proto/Block.proto` | Add `enum DialogPosition` and `DialogPosition position = 7` on `message Dialog` |
| `lib/streamlit/proto/Block_pb2.py` | Regenerated by `make protobuf` |
| `lib/streamlit/proto/Block_pb2.pyi` | Regenerated |
| `frontend/protobuf/proto.js` | Regenerated |
| `frontend/protobuf/proto.d.ts` | Regenerated (`Block.Dialog.DialogPosition`, `position` on `$Properties`) |

### Backend

| File | Change |
| --- | --- |
| `lib/streamlit/elements/lib/dialog.py` | `DialogPosition` alias, `_process_dialog_position_input`, thread through `Dialog._create`, set proto field, include in element ID |
| `lib/streamlit/elements/dialog_decorator.py` | Overloads, `_dialog_decorator`, `dialog_decorator`, docstring |
| `lib/streamlit/elements/layouts.py` | Internal `LayoutMixin._dialog` signature + `_create(...)` kwargs |

### Frontend

| File | Change |
| --- | --- |
| `frontend/lib/src/components/elements/Dialog/Dialog.tsx` | Read `element.position`, map to Modal `position` |
| `frontend/lib/src/components/shared/Modal/Modal.tsx` | `position` prop, pass `$position` into styled overlay/panel/inner/body |
| `frontend/lib/src/components/shared/Modal/styled-components.ts` | Center vs left/right overlay, panel, inner scroll, radii, margins |

Unchanged unless a prop needs forwarding (it should not): `Dialog/styled-components.ts` (title/icon only), `Block.tsx` (already passes full proto).

### Tests

| File | Change |
| --- | --- |
| `lib/tests/streamlit/elements/layouts_test.py` | `DialogTest`: proto mapping + invalid value |
| `lib/tests/streamlit/typing/dialog_types.py` | Valid/invalid `position` + combined overload |
| `frontend/lib/src/components/elements/Dialog/Dialog.test.tsx` | Renders for each proto position |
| `frontend/lib/src/components/shared/Modal/Modal.test.tsx` | Overlay/panel styles + unchanged dismiss |
| `e2e_playwright/st_dialog.py` | Left/right (and tall left) sample dialogs |
| `e2e_playwright/st_dialog_test.py` | Snapshots, bounding boxes, inner scroll, dismiss smoke |
| `e2e_playwright/mega_tester_app.py` | Manual QA control for `position` |

### Docs / skills

| File | Change |
| --- | --- |
| `lib/streamlit/elements/dialog_decorator.py` | User-facing docstring (source of docs.streamlit.io) |
| `lib/streamlit/.agents/skills/developing-with-streamlit/references/layouts.md` | One brief mention only |

### Do not change

- `lib/streamlit/__init__.py` — `st.dialog` already points at the decorator
- `lib/tests/streamlit/element_mocks.py` — `("dialog", lambda: st.dialog("Dialog"))` still valid
- `lib/tests/streamlit/elements/dialog_decorator_test.py` — path/open tests; no position behavior
- `lib/streamlit/.agents/skills/developing-with-streamlit/references/api-reference.md` — per `AGENTS.md`, do not list individual parameters
- `.claude/skills/understanding-streamlit-architecture/` — not a new architecture concept
- `wiki/new-feature-guide.md`
- Theme e2e apps (`e2e_playwright/theming/*`)
- Dashboard skill template `assets/templates/apps/dashboard-companies/streamlit_app.py`

---

## 4. Implementation steps (in order)

### Step 0 — Proto

In `proto/streamlit/proto/Block.proto`, inside `message Dialog` (fields 1–6 today):

```protobuf
enum DialogWidth {
  SMALL = 0;
  LARGE = 1;
  MEDIUM = 2;
}

enum DialogPosition {
  CENTER = 0;
  LEFT = 1;
  RIGHT = 2;
}

string title = 1;
bool dismissible = 2;
DialogWidth width = 3;
optional bool is_open = 4;
string id = 5;
string icon = 6;
DialogPosition position = 7;
```

`CENTER = 0` so omitted/legacy messages stay centered. Not `optional`. Next Dialog field after this is **8**.

Then:

```bash
make protobuf
```

This rewrites `Block_pb2.py`, `Block_pb2.pyi`, `frontend/protobuf/proto.js`, and `frontend/protobuf/proto.d.ts`. Commit those generated files with the feature.

### Step 1 — Backend mapper + `Dialog._create`

In `lib/streamlit/elements/lib/dialog.py`:

```python
DialogWidth: TypeAlias = Literal["small", "large", "medium"]
DialogPosition: TypeAlias = Literal["left", "center", "right"]
```

Add `_process_dialog_position_input(position: DialogPosition) -> BlockProto.Dialog.DialogPosition.ValueType`:

- `"left"` → `DialogPosition.LEFT`
- `"right"` → `DialogPosition.RIGHT`
- `"center"` → `DialogPosition.CENTER`
- anything else → `raise StreamlitValueError("position", ["'left'", "'center'", "'right'"])`

Unlike `_process_dialog_width_input`, do **not** fall through to a default.

`Dialog._create` (after the existing `*`):

```python
width: DialogWidth = "small",
position: DialogPosition = "center",
dismissible: bool = True,
icon: str | None = None,
on_dismiss: Literal["ignore", "rerun"] | WidgetCallback = "ignore",
```

Keep `on_dismiss` validation as-is. Then:

```python
block_proto.dialog.position = _process_dialog_position_input(position)
```

Pass `position=position` into `compute_and_register_element_id(...)` next to `width=width`.

### Step 2 — Internal `_dialog` and public decorator

`LayoutMixin._dialog` in `lib/streamlit/elements/layouts.py` (~line 2058): add `position: Literal["left", "center", "right"] = "center"` (or import `DialogPosition`) and pass it to `_create`.

`dialog_decorator.py`:

- TYPE_CHECKING import: `DialogPosition` alongside `DialogWidth`
- `_dialog_decorator(...)`: add `position: DialogPosition = "center"`; pass to `event_dg._dialog(...)`
- Both `@overload`s and the `@gather_metrics("dialog")` implementation: same keyword-only param, same default
- Both call sites that invoke `_dialog_decorator(...)` (string-title wrapper and bare-function path)

Parameter order (match in every signature):

`title`, then `width`, `position`, `dismissible`, `icon`, `on_dismiss`.

### Step 3 — Docstring (match `width` style)

In `dialog_decorator()`:

1. After the first paragraph, one sentence: default is a centered modal; `position="left"` / `"right"` shows a full-height side drawer. Dismissal, `width`, `icon`, and `on_dismiss` are unchanged.
2. New **Parameters** entry immediately after `width`:

```
position : "center", "left", "right"
    The position of the modal dialog. This can be one of the following:

    - ``"center"`` (default): The modal dialog is centered in the
      viewport.
    - ``"left"``: The dialog is shown as a full-height drawer attached
      to the left side of the viewport.
    - ``"right"``: The dialog is shown as a full-height drawer attached
      to the right side of the viewport.
```

Do not add a second full worked example unless it stays as short as the existing vote example. `width` has no extra example.

### Step 4 — Frontend mapping (`Dialog.tsx`)

Destructure `position` from `element`. Add `mapDialogPositionToModalPosition` mirroring `mapDialogWidthToModalSize`:

```ts
function mapDialogPositionToModalPosition(
  dialogPosition: BlockProto.Dialog.DialogPosition
): "left" | "center" | "right" {
  switch (dialogPosition) {
    case BlockProto.Dialog.DialogPosition.LEFT:
      return "left"
    case BlockProto.Dialog.DialogPosition.RIGHT:
      return "right"
    case BlockProto.Dialog.DialogPosition.CENTER:
      return "center"
    default: {
      assertNever(dialogPosition)
      return "center"
    }
  }
}
```

**Do not** use truthiness on the enum: `CENTER = 0` is falsy. Always switch on the enum.

Pass `position={mapDialogPositionToModalPosition(position)}` to `<Modal>`. Do not change `handleClose`, R-key suppress, `closeable={dismissible}`, or `size={...}`.

### Step 5 — Modal layout (`Modal.tsx` + `styled-components.ts`)

`StreamlitModalProps`:

```ts
position?: "left" | "center" | "right"
```

Default `position = "center"` in `Modal()` so omitted props stay current.

Pass `$position` into `StyledDialogOverlay`, `StyledDialogPanel`, `StyledDialogInner`, and `StyledModalBody`.

**Decision (document in code comments):** drawers use **square corners on the attached edge** and **`theme.radii.xxl` on the inner-edge corners**. This reads as a side sheet without looking like a floating card. If the drawer is nearly full viewport width on a narrow screen, the inner-edge radius is a small overlay bite on the far corners; that is acceptable.

#### Overlay (`StyledDialogOverlay`)

Center (default; keep today’s rules):

- `alignItems: flex-start`
- `justifyContent: center`
- `paddingTop` / `paddingBottom`: `threeXL`
- `overflowY: auto`

Left / right:

- `alignItems: stretch` (panel is full overlay height)
- `justifyContent: flex-start` (left) or `flex-end` (right)
- `paddingTop` / `paddingBottom`: `0` (flush to the viewport)
- `overflowY: hidden` (do not overlay-scroll; the panel is already 100% tall)

Backdrop (`darkenedBgMix25`), `zIndex: modal`, `position: fixed; inset: 0` unchanged. Overlay click still dismisses via React Aria `isDismissable` — clicking the uncovered main-app side of a drawer must still close it.

#### Panel (`StyledDialogPanel`)

Center: keep `margin: spacing.lg`, `borderRadius: radii.xxl`, gutter-aware `minWidth` / `maxWidth`.

Left / right:

- `height: 100%` (or rely on overlay `alignItems: stretch`; set height explicitly so it is not content-sized)
- `margin: 0` (no outer-edge gap; inner edge also 0 — leftover overlay is the backdrop)
- `maxWidth: 100%` (flush allowed; width still comes from `calculateModalSize`)
- `minWidth: min(theme.sizes.minPopupWidth, 100%)`
- Left radii: `borderTopLeftRadius: 0; borderBottomLeftRadius: 0; borderTopRightRadius: xxl; borderBottomRightRadius: xxl`
- Right radii: the inverse
- Keep `width` from `$dialogWidth` so small/medium/large still apply
- Keep `overflow: hidden`, flex column, `boxShadow: popover`
- **No** enter/exit transform or animation

#### Inner scroll (drawers only)

Because the panel is viewport-tall, overflow must move inside the drawer:

- `StyledDialogInner`: for left/right, `flex: 1`, `minHeight: 0`, `height: 100%`, column flex. Header stays `flexShrink: 0`. Close button stays absolutely positioned in the inner dialog.
- `StyledModalBody`: for left/right, `flex: 1`, `minHeight: 0`, `overflowY: auto`. Center body stays as today (no inner max-height; overlay scrolls).

Do **not** change center overlay-scroll. That path exists so dataframe/chart toolbars that use `top: -2.65rem` are not clipped (`test_dialog_with_dataframe_shows_toolbar`). Drawers will clip those toolbars at the body/header edge the same way a fixed-height `st.container` does. That is an accepted trade-off; do not try to restore overlay-scroll for side positions.

### Step 6 — Python unit + typing tests

`lib/tests/streamlit/elements/layouts_test.py` `DialogTest`:

1. `test_dialog_position` — `@parameterized.expand` like `test_dialog_width`:

   - `("center", BlockProto.Dialog.DialogPosition.CENTER)`
   - `("left", BlockProto.Dialog.DialogPosition.LEFT)`
   - `("right", BlockProto.Dialog.DialogPosition.RIGHT)`

   Assert `get_delta_from_queue().add_block.dialog.position == expected`.

2. Default: existing `test_dialog_deltagenerator_usage_with_context_manager` should also assert `dialog.position == CENTER` when `position` is omitted (add one assert there, or a tiny `test_dialog_position_default`).

3. `test_dialog_decorator_invalid_position` — copy `test_dialog_decorator_invalid_on_dismiss`:

   ```python
   @dialog_decorator("Test Dialog", position="top")  # or "invalid"
   def test_dialog():
       pass
   test_dialog()
   ```

   Expect `StreamlitValueError` and `"Invalid \`position\` value"` in the message.

4. Optional: `test_dialog_decorator_sets_position` analogous to `test_dialog_decorator_sets_icon` (proto field present after `@st.dialog(..., position="left")()`).

Do not add invalid-`width` tests; width still silently defaults.

`lib/tests/streamlit/typing/dialog_types.py`:

- Valid: `@dialog("Left", position="left")` (and center/right)
- Combined overload: add `position="left"` next to existing `width` / `dismissible` / `icon` / `on_dismiss`
- Invalid: `dialog("Bad position", position="top")  # type: ignore[call-overload]  # ty: ignore[no-matching-overload]`

`make python-types` covers this directory (not pytest).

### Step 7 — Frontend unit tests

`Dialog.test.tsx` — `describe("dialog position")` with `it.each` like width, for `CENTER` / `LEFT` / `RIGHT`. Assert `getByRole("dialog")` is visible. Do not re-test dismiss per position here.

`Modal.test.tsx`:

- Existing `"keeps a viewport gutter around the dialog panel"` must still pass with default/`position="center"`.
- New: left overlay `justifyContent: flex-start`, `alignItems: stretch`, `paddingTop: 0`, `paddingBottom: 0` (query `getByTestId("stDialog")`).
- New: right overlay `justifyContent: flex-end`.
- New: left panel `margin: 0`, `height: 100%`, attached-edge radii 0 / inner-edge `xxl`.
- New: `position="left"` still calls `onClose` on Escape, close button, and overlay click (one short case each, or one test with three actions on a rerender). Non-dismissible (`closeable={false}`) still must not close. This is the unit-level proof that position does not change dismiss.

`calculateModalSize` tests stay unchanged.

`Block.test.tsx` `"renders a dialog block when open"` needs no change (proto default is CENTER).

### Step 8 — E2E

Add to `e2e_playwright/st_dialog.py` (keep existing center fixtures; E2E is expensive so add the minimum apps):

```python
@st.dialog("Left drawer", position="left")
def left_drawer_dialog() -> None:
    st.write("Left drawer content")
    if st.button("Submit", key="left-dialog-btn"):
        st.rerun()

@st.dialog("Right drawer", position="right")
def right_drawer_dialog() -> None:
    st.write("Right drawer content")
    if st.button("Submit", key="right-dialog-btn"):
        st.rerun()

@st.dialog("Tall left drawer", position="left")
def tall_left_drawer_dialog() -> None:
    st.write("Top of tall drawer")
    for i in range(40):
        st.write(f"Row {i}")
    if st.button("Submit", key="tall-left-dialog-btn"):
        st.rerun()
```

Plus `if st.button(...):` openers matching the existing pattern.

`e2e_playwright/st_dialog_test.py` (prefer one aggregated scenario over many micro-tests per `e2e_playwright/AGENTS.md`):

| Test | What it proves |
| --- | --- |
| `test_left_drawer_displays_correctly` | Snapshot `get_by_role("dialog")` → `st_dialog-position_left`. Click title first for focus stability (same as `test_dialog_displays_correctly`). |
| `test_right_drawer_displays_correctly` | Snapshot → `st_dialog-position_right`. |
| `test_side_drawers_are_flush_full_height` | `@pytest.mark.only_browser("chromium")` like the gutter test. Left: `x ≈ 0`, `y ≈ 0`, `height ≈ viewport height`. Right: `x + width ≈ viewport width`, `y ≈ 0`, `height ≈ viewport`. Width still ≈ small size (31.25rem / 500px) not full viewport on the default desktop viewport. |
| `test_left_drawer_dismisses_like_center_dialog` | Open left drawer; ESC hides it (`expect(dialog).not_to_be_attached()`). Reopen; click overlay/body outside the panel; it dismisses. Negative: dialog count is 0 after dismiss. **Do not** copy the entire non-dismissible / `on_dismiss` suites. |
| `test_tall_left_drawer_scrolls_inside` | Open tall left drawer. Submit button not in viewport. `scroll_into_view_if_needed()` on Submit. Button becomes in viewport. Drawer `y` stays ≈ 0 (panel does not move; overlay is not the scroller). |

Do not re-run nested-dialog, fragment-id, copy-button, or chart-tooltip tests per position.

Snapshots live in `e2e_playwright/__snapshots__/<os>/` with names `st_dialog-position_left` / `st_dialog-position_right`. Missing snapshots are updated manually; do not fail the plan on first-run snapshot errors. Full-height panels are taller than the 640px page-header guidance; these are portaled overlays, so snapshot the `role=dialog` node (panel), not the full page.

### Step 9 — Mega tester (manual QA)

`e2e_playwright/mega_tester_app.py`: next to the existing `dialog_width` `st.segmented_control` (~line 816) add:

```python
st.segmented_control(
    "Dialog position",
    ["center", "left", "right"],
    default="center",
    key="dialog_position",
)
```

Thread `position=st.session_state.get("dialog_position", "center")` into the existing `@st.dialog("Test dialog", width=..., dismissible=...)`.

### Step 10 — Skills (brief)

`lib/streamlit/.agents/skills/developing-with-streamlit/references/layouts.md`, section **Dialogs for focused interactions**: one sentence after the existing example, e.g. `position="left"` / `"right"` shows the same dialog as a full-height side drawer; dismissal and other parameters are unchanged. Do **not** add a new section or a second code sample. Optionally extend the overview table cell for `@st.dialog` with “or a side drawer” — only if it stays one line.

Do not update `api-reference.md` (no per-parameter lists).

### Step 11 — Verify

```bash
make protobuf          # already done in step 0; re-run if proto was edited again
uv run pytest lib/tests/streamlit/elements/layouts_test.py::DialogTest
# typing: make python-types (or the repo’s targeted typing invocation)
cd frontend && yarn test lib/src/components/elements/Dialog/Dialog.test.tsx
cd frontend && yarn test lib/src/components/shared/Modal/Modal.test.tsx
make run-e2e-test e2e_playwright/st_dialog_test.py
make autofix
make check
```

---

## 5. Key decisions and trade-offs

| Decision | Choice | Why |
| --- | --- | --- |
| API | Parameter on `@st.dialog`, not `st.drawer` | Explicit product override of #8186 and of docs PR #16612 (separate drawer spec). |
| Proto default | `DialogPosition.CENTER = 0`, field number **7** | Backward compatible with clients/servers that omit the field. |
| Invalid Python values | `StreamlitValueError`, not silent `CENTER` | Matches `on_dismiss`. `width` still silently defaults; do not “fix” that in this change. |
| Keyword-only | Same `*` as `width` | Consistent decorator API; typing test already forbids positional options. |
| Element ID | Hash `position` | Same stale-dialog protection as `width` / `title`. |
| Dismiss / overlay | Unchanged for all positions | Requirement. #8186’s “clicking the background does not exit” is rejected. |
| Width on drawers | Reuse small/medium/large | Drawers are not always full-width; large + narrow viewport can still go `maxWidth: 100%`. |
| Animation | None | Placement-only. |
| Drawer corners | Square attached edge, `radii.xxl` inner edge | Looks like a sheet, not a centered card. Alternative (all-square) is simpler on full-width mobile but less drawer-like. |
| Drawer margins | All 0 | Flush to the attached viewport edge. Inner leftover space is backdrop, not panel margin. |
| Scroll | Center: overlay. Left/right: `ModalBody` | Full-height panel cannot grow; overlay-scroll would move a flush drawer. |
| Toolbar clipping in drawers | Accept | Overlay-scroll was designed to avoid clipping `top: -2.65rem` toolbars. Restoring that for drawers would break flush full-height. Center screenshots/tests stay valid. |
| Modal vs Dialog split | Layout in shared `Modal` | Modal has no other callers. Mapping proto enums stays in `Dialog.tsx`. |
| Skills | One sentence in `layouts.md` | Niche param; `AGENTS.md` forbids a big new section. |
| Docs site | Decorator docstring only | Streamlit docs are generated from this docstring; there is no in-repo `docs/` page for `st.dialog`. |
| Generated protobuf | Commit after `make protobuf` | Required for Python and TS consumers. |

**Out of scope (do not sneak in):**

- Changing `width` validation to `StreamlitValueError`
- Slide animations, drag-to-resize, modeless drawers, `st.sidebar` interaction changes
- Allowing two dialogs at once
- Different dismiss rules for drawers
- New `data-testid` (keep `stDialog`)

---

## 6. Test strategy

### Unit (Python)

- Proto mapping for all three literals (`test_dialog_position`).
- Omitted `position` → `CENTER`.
- Decorator forwards `position` (optional dedicated test).
- Invalid string → `StreamlitValueError` (`test_dialog_decorator_invalid_position`).
- Existing tests (`test_dialog_width`, dismissible, `on_dismiss`, nested, one-at-a-time, icon) remain the regression net for “position does not affect other fields.”

Run: `uv run pytest lib/tests/streamlit/elements/layouts_test.py::DialogTest`

### Typing

- `position="left"|"center"|"right"` type-check.
- Combined kwargs still match an overload.
- `position="top"` (or `"invalid"`) is rejected with the same ignore comments as bad `width`.

Not pytest; `make python-types`.

### Frontend (Vitest)

- `Dialog.test.tsx`: each proto enum renders `role=dialog`.
- `Modal.test.tsx`: center gutter styles unchanged; left/right overlay + panel geometry; dismiss (ESC, ×, overlay) still wired for a left drawer; `closeable={false}` still blocks dismiss.

Run from `frontend/`:

```bash
yarn test lib/src/components/elements/Dialog/Dialog.test.tsx
yarn test lib/src/components/shared/Modal/Modal.test.tsx
```

### E2E (Playwright)

- Visual: left and right snapshots on `role=dialog`.
- Geometry: flush full-height, preserved width, chromium-only (same flakiness profile as `test_medium_width_dialog_keeps_narrow_viewport_gutter`).
- Behavior: left drawer dismiss via ESC and overlay click (proves dismiss was not special-cased).
- Scroll: tall left drawer scrolls **inside**; panel `y` stays 0.

Run: `make run-e2e-test e2e_playwright/st_dialog_test.py`

Existing tests (`test_dialog_dismisses_properly`, `test_dialog_is_scrollable`, gutter, `on_dismiss`, non-dismissible, nested) continue to cover `"center"`.

### Manual

Mega tester: width × position × dismissible. Confirm large+left on a wide window still leaves backdrop, and small+right is a narrow full-height sheet.

---

## Function / symbol checklist

| Layer | Symbol |
| --- | --- |
| Proto | `Block.Dialog.DialogPosition` `{ CENTER=0, LEFT=1, RIGHT=2 }`; field `position = 7` |
| Python types | `DialogPosition` |
| Python mapper | `_process_dialog_position_input` |
| Python create | `Dialog._create(..., position=...)` |
| Internal API | `LayoutMixin._dialog(..., position=...)` |
| Public API | `dialog_decorator` / `_dialog_decorator` overloads |
| Element ID | `compute_and_register_element_id(..., position=position)` |
| Frontend map | `mapDialogPositionToModalPosition` |
| Modal | `StreamlitModalProps.position`; styled `$position` |
| Tests | `test_dialog_position`, `test_dialog_decorator_invalid_position`, `test_left_drawer_displays_correctly`, `test_right_drawer_displays_correctly`, `test_side_drawers_are_flush_full_height`, `test_left_drawer_dismisses_like_center_dialog`, `test_tall_left_drawer_scrolls_inside` |
