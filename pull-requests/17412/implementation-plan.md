# Implementation plan: pixel width for `st.dialog`

## Summary

Allow `st.dialog` / `@st.dialog` `width` to take a positive Python `int` (CSS pixels at the default 16px root) in addition to the existing presets `"small"`, `"medium"`, and `"large"`.

There is no technical blocker, and there is no open GitHub issue for this work (a search for open `dialog width` issues does not turn up a pixel-width request). Do not reopen or close https://github.com/streamlit/streamlit/issues/8904. That issue declined arbitrary pixels because dialogs would look inconsistent and a large pixel width could cover a small screen. Presets later landed as small = 500px, medium = 750px, large = 1280px, and the issue was closed. The current request explicitly wants positive integer pixels. Viewport overflow is already handled by the dialog panel's `maxWidth`, so a large pixel width cannot cover the entire viewport.

Out of scope: percentage strings, `"stretch"`, `"content"`, height, and any change to the three presets.

Dialogs are event-container blocks, not widgets. Width is fixed for the life of the open dialog: the backend writes it on the `Block.Dialog` proto inside a `ForwardMsg` delta, and the frontend `Dialog` component renders that proto through the shared `Modal`. No `BackMsg` is involved. Side-drawer drag state stays in the browser until the dialog unmounts.

## Relevant existing patterns

### Backend and public API

- `DialogWidth` is `Literal["small", "large", "medium"]` in `lib/streamlit/elements/lib/dialog.py`. `_process_dialog_width_input` maps `"large"` / `"medium"` to the proto enum and **falls through to `SMALL` for every other value**, including typos. `_process_dialog_position_input` does the opposite: an unrecognized position raises `StreamlitValueError` and does not default. Pixel validation should follow the position function, not the width fall-through.
- `Dialog._create` writes `block_proto.dialog.width` and passes the original `width` into `compute_and_register_element_id(..., width=width, ...)`. That id distinguishes dialogs (issue #10907). The user-supplied value, including the integer, must stay in the identity. If the id were built from the enum only, every pixel width would collide with `"small"` once the enum fallback is `SMALL`.
- The public entry point is `dialog_decorator` in `lib/streamlit/elements/dialog_decorator.py` (exported as `st.dialog`). Both overloads, the implementation, and `_dialog_decorator` annotate `width: DialogWidth`. The Numpydoc `width` section lists only the three presets (500 / 750 / 1280). The same decorator is `@st.dialog` and `st.dialog(...)`.
- The internal `LayoutsMixin._dialog` in `lib/streamlit/elements/layouts.py` repeats the literal annotation and forwards to `Dialog._create`. It must accept `int` too, or the decorator cannot pass a pixel width through with a consistent type.

### Protobuf

- `proto/streamlit/proto/Block.proto` `message Dialog` fields run through `position = 7`. The next free field number is **8**. `DialogWidth` is an enum (`SMALL = 0`, `LARGE = 1`, `MEDIUM = 2`) and must not be overloaded with a pixel value.
- `WidthConfig.pixel_width` (`proto/streamlit/proto/WidthConfig.proto`) is a `uint32` inside a `oneof`, which gives presence. `Dialog` has no width `oneof`. A new scalar needs `optional` so proto3 can tell "unset" from `0`.
- protobufjs static codegen types existing optional scalars as `field?: (number|null)` (see `AudioInput.sampleRate` in `frontend/protobuf/proto.d.ts`). `Dialog.isOpen` is already `isOpen?: (boolean|null)`, and `Dialog.tsx` checks it with `notNullOrUndefined`, not truthiness. `notNullOrUndefined` (`frontend/utils/src/types/index.ts`) is true for `0`.

### Frontend

- `mapDialogWidthToModalSize` in `frontend/lib/src/components/elements/Dialog/Dialog.tsx` maps the enum to `"default"` / `"medium"` / `"large"`. `Block.tsx` passes the dialog proto through unchanged, so the new field is read in `Dialog.tsx` only.
- `Modal` (`frontend/lib/src/components/shared/Modal/Modal.tsx`) already prefers an explicit CSS `width` string over `size`:

  `presetWidth = width ?? calculateModalSize(...)`.

  `calculateModalSize` documents the default as `31.25rem` (= 500px at a 16px root) so the dialog scales with the root font size. `"large"` uses `theme.sizes.dialogLargeWidth` (`"80rem"` = 1280px). The `width` prop is also used by non-dialog chrome (`VideoRecordedDialog` passes `width="80vw"`), so pixel-dialog behavior must not change that caller's minimum width.
- `StyledDialogPanel` (`frontend/lib/src/components/shared/Modal/styled-components.ts`) sets `width` from `$dialogWidth` and always sets:

  `minWidth: min(<theme floor>, <maxWidth>)`

  Centered floor is `theme.sizes.minPopupWidth` (`"20rem"`, 320px at 16px). Drawer floor is `theme.sizes.minSidebarWidth` (`"12.5rem"`, 200px). `maxWidth` is `calc(100% - lg - lg)` for centered dialogs (1rem + 1rem; a 600px viewport paints 568px, which `test_medium_width_dialog_keeps_narrow_viewport_gutter` asserts) and `calc(100% - twoXL)` for drawers (`twoXL` is 1.5rem). CSS `min-width` wins over `width` when it is larger, so an explicit 100px width is silently floored today.
- `useDrawerResize` (`frontend/lib/src/components/shared/Modal/useDrawerResize.ts`) uses `presetWidth` until the user drags, then `${resizedWidthPx}px`. Double-click sets `resizedWidthPx` back to `undefined`, which restores `presetWidth`. `clampDrawerWidth` clamps drags to `minSidebarWidth` … viewport minus the `twoXL` gutter. Centered dialogs skip resizing. The hook does not need to learn about pixel widths if `presetWidth` is the rem string.
- Layout `widthConfig.pixelWidth` is turned into raw `` `${pixels}px` `` in `frontend/lib/src/components/core/Layout/useLayoutStyles.ts`. That path is for in-page flex items. Dialog presets are rem on purpose. Do not copy the raw-px layout path.
- `convertRemToPx` in `frontend/lib/src/theme/utils.ts` divides by `theme.fontSizes.baseFontSize` (the same value `globalStyles` writes as `html { font-size }`). The inverse used for heading fonts is `px / baseFontSize`, then a rem string. There is no shared `convertPxToRem` helper. Heading conversion also rounds to the nearest eighth; dialog pixels must not, or `400` would not stay 400px at a 16px root.

### Errors

- `validate_width` / `StreamlitInvalidWidthError` (`lib/streamlit/elements/lib/layout_utils.py`, `lib/streamlit/errors.py`) describe width as "a positive integer (pixels) or `'stretch'`" (and `'content'` when allowed). Dialog accepts neither string. `validate_width` also treats `bool` as `int`, so `True` passes as 1 pixel (`True > 0`). Do not call it.
- Neighboring dialog validation raises `StreamlitValueError`. The same type is used for mixed literal-or-positive-int parameters (`st.toast` `duration`, `st.space` `size`, `st.chat_input` `max_upload_size`). `max_upload_size` rejects bool with `isinstance(value, bool) or not isinstance(value, int)`. `gap` uses `isinstance(gap, int) and not isinstance(gap, bool)`.

### Tests and docs already in place

- Python: `DialogTest.test_dialog_width` in `lib/tests/streamlit/elements/layouts_test.py` asserts the three presets. Nothing asserts invalid widths. Typing: `lib/tests/streamlit/typing/dialog_types.py` accepts the three literals and rejects `width="invalid"`.
- Frontend: `Dialog.test.tsx` only checks that each enum renders. `Modal.test.tsx` asserts the `width` override and the `min(20rem, …)` / `min(12.5rem, …)` floors.
- E2E: `e2e_playwright/st_dialog.py` and `st_dialog_test.py`. Medium-on-600px asserts width `568`. Left/right drawers assert the small preset at `500`. Drawer resize tests measure the panel (parent of `[role=dialog]`) via `_drawer_width`.
- Embedded skill: the dialog section in `lib/streamlit/.agents/skills/developing-with-streamlit/references/layouts.md` mentions side drawers and does not mention `width`. `api-reference.md` stays a one-line overview and should not gain parameter detail (`lib/streamlit/.agents/skills/AGENTS.md`).

## Locked decisions

### 1. Public API

```python
width: Literal["small", "medium", "large"] | int = "small"
```

Update the `DialogWidth` alias to that union (order matches the docstring, not today's `"small", "large", "medium"` literal order). Use it from `dialog.py`, `dialog_decorator.py` (both overloads, the implementation, and `_dialog_decorator`), and `LayoutsMixin._dialog`.

- Positive `int`: CSS pixel width.
- Presets `"small"` / `"medium"` / `"large"` stay exactly as they are, including their painted sizes.
- Raise `StreamlitValueError` for `0`, negatives, `bool` (`True` and `False`), `float` (including `1.0`; do not truncate), any other string (`"stretch"`, `"content"`, `"500"`, `"500px"`, `"50%"`, typos), and any other type.
- No upper bound in Python. The frontend `maxWidth` clamps painting.
- Check `bool` before `int`. `bool` is a subclass of `int`; `True > 0` is true and would otherwise become a 1px dialog.

Error shape, matching position / space / toast:

```python
raise StreamlitValueError(
    "width",
    ["'small'", "'medium'", "'large'", "a positive integer"],
    detail=f"Got {width!r}.",
)
```

Telemetry key is `StreamlitValueError:width`. Do not add a new exception class. Do not use `StreamlitInvalidWidthError`.

Unrecognized strings currently become `"small"` at runtime. That fall-through goes away. No existing test depends on it. Position already raises for bad values; width should too.

### 2. Protobuf

Add this field to `message Dialog` in `proto/streamlit/proto/Block.proto`. Do not change the `DialogWidth` enum.

```protobuf
// Explicit width in CSS pixels. Present only when the user passed a positive
// int. Unset means the `width` enum is the preset. Proto3 would otherwise
// treat 0 as both "unset" and "0px", so this must stay optional.
optional uint32 pixel_width = 8;
```

- Field number **8**, name **`pixel_width`** (JS `pixelWidth`). `uint32` matches `WidthConfig.pixel_width`. `optional` is required: the proto3 default for a non-optional scalar is `0`, and `0` is not a valid pixel width.
- When the user passes an int, set `pixel_width` to that int and set the enum `width` to `SMALL`. Older frontends ignore unknown field 8 and still render the small preset. Do not snap the enum to the nearest preset.
- When the user passes a preset, leave `pixel_width` unset (`HasField("pixel_width")` is false). Do not write `0`.
- Generated code comes from `make protobuf` (Python `Block_pb2.py` / `Block_pb2.pyi` under `lib/streamlit/proto/`, and `frontend/protobuf/proto.js` / `proto.d.ts`). Do not hand-edit those files. protobufjs will type the field as `pixelWidth?: (number|null)`.

### 3. Frontend behavior

**Presence.** In `Dialog.tsx`, read `element.pixelWidth` with `notNullOrUndefined` (same helper as `isOpen`). Do not use `if (pixelWidth)`, which treats `0` as absent. If the field is present and `> 0`, ignore the enum and pass an explicit width. If it is absent, or present but not positive (defensive; this backend never sends `0`), keep today's enum mapping.

**Rem, not raw px.** Convert with the theme root size:

```ts
`${pixelWidth / fontSizes.baseFontSize}rem`
```

`fontSizes.baseFontSize` comes from `useEmotionTheme()` (default 16). `400` becomes `"25rem"`, which is 400px at a 16px root and scales when `theme.baseFontSize` changes, same as `31.25rem` for small. Do not round. A local function in `Dialog.tsx` is enough; do not add a theme-utils helper for one call site. Comment why this is rem: presets already scale with the root font size, and dialog styling avoids raw px. Leave the post-drag `` `${resizedWidthPx}px` `` path in `useDrawerResize` alone; that string is a live measured width, not the configured width.

Pass the rem string as `Modal`'s existing `width` prop so it overrides `size`. `size` can still be the enum mapping; `width ?? calculateModalSize` will ignore it.

**Centered dialog.** Requested width, still clamped by the existing viewport `maxWidth`. No new max-width math.

**Relax `minWidth` only for an explicit pixel width.** Add a Modal prop, default `false`, for example `relaxMinWidth`, forwarded to `StyledDialogPanel` as a transient prop. `VideoRecordedDialog`'s `width="80vw"` must keep today's floor.

When the flag is false, keep:

```ts
minWidth: `min(${isDrawer ? theme.sizes.minSidebarWidth : theme.sizes.minPopupWidth}, ${maxWidth})`
```

When the flag is true and `$dialogWidth` is set:

```ts
minWidth: `min(max(${$dialogWidth}, ${minSidebarWidth}), ${maxWidth})`
```

`min(max(requested, minSidebarWidth), maxWidth)` lets a width below the centered preset floor (`minPopupWidth`, 20rem) paint, while keeping the side-drawer drag floor (`minSidebarWidth`, 12.5rem). A narrower viewport still wins. Do not drop `minWidth` to `0` for presets. Do not change `minPopupWidth` or `minSidebarWidth` themselves.

**Side drawers.** The rem string is `presetWidth`. It is the width until the user drags. Double-click restores it (`setResizedWidthPx(undefined)` already does this). Do not change `clampDrawerWidth` or the drag listeners.

**Minimum width (updated after review).** An explicit pixel width may be narrower than the centered preset floor (`minPopupWidth`, 20rem) but not narrower than `minSidebarWidth` (12.5rem, 200px at the default root). That is the same floor a side drawer can be dragged to. `minWidth` is `min(max($dialogWidth, minSidebarWidth), maxWidth)`. Values below that floor paint at the floor. The backend still accepts any positive int; the clamp is frontend-only, same as the viewport max.

### 4. Docstring

Update only the `width` parameter in `dialog_decorator.py`, in the existing Numpydoc style. Keep the three preset bullets and their pixel numbers. Extend the type line and add:

- An integer is a width in pixels (for example, ``width=400``).
- The dialog will not exceed the viewport.
- For ``position="left"`` or ``"right"``, an integer is the initial width. The user can drag the drawer, and double-clicking the resize handle restores that width.

Do not document rem conversion, `minWidth`, or field numbers in the docstring. Do not add an example block unless a single short snippet fits the existing examples without a new docs screenshot; the parameter text is the required doc change. No version stamp.

### 5. Embedded skill

In the existing "Dialogs for focused interactions" section of `references/layouts.md`, add one sentence after the side-drawer sentence: `width` may be `"small"`, `"medium"`, `"large"`, or a positive integer pixel width; the dialog stays within the viewport, and on a side drawer the integer is the initial width. Do not add a reference page, a `SKILL.md` routing entry, or a version stamp. Do not edit `api-reference.md`.

## Files to create or modify

No new source files. No new test modules.

| File | Change |
| --- | --- |
| `proto/streamlit/proto/Block.proto` | `optional uint32 pixel_width = 8` |
| `lib/streamlit/proto/Block_pb2.py`, `Block_pb2.pyi` | Generated by `make protobuf` |
| `frontend/protobuf/proto.js`, `proto.d.ts` | Generated by `make protobuf` |
| `lib/streamlit/elements/lib/dialog.py` | `DialogWidth`, validation, set `pixel_width` only for ints |
| `lib/streamlit/elements/dialog_decorator.py` | Signature, overloads, `width` docstring |
| `lib/streamlit/elements/layouts.py` | `_dialog` `width` annotation uses `DialogWidth` |
| `frontend/lib/src/components/elements/Dialog/Dialog.tsx` | Presence check, px-to-rem, pass `width` + `relaxMinWidth` |
| `frontend/lib/src/components/shared/Modal/Modal.tsx` | `relaxMinWidth` prop, default false |
| `frontend/lib/src/components/shared/Modal/styled-components.ts` | Relax `minWidth` only when that flag is set |
| `lib/tests/streamlit/elements/layouts_test.py` | Pixel proto + invalid values |
| `lib/tests/streamlit/typing/dialog_types.py` | `width=400` valid; `"stretch"` / float invalid |
| `frontend/lib/src/components/elements/Dialog/Dialog.test.tsx` | Pixel width wins over the enum |
| `frontend/lib/src/components/shared/Modal/Modal.test.tsx` | `relaxMinWidth` vs today's floor |
| `frontend/lib/src/components/shared/Modal/useDrawerResize.test.ts` | Narrow preset is used until drag; clamp unchanged |
| `e2e_playwright/st_dialog.py`, `st_dialog_test.py` | Computed-width assertions |
| `lib/streamlit/.agents/skills/developing-with-streamlit/references/layouts.md` | One sentence |

Do not modify `useDrawerResize.ts`, `Block.tsx`, `WidthConfig.proto`, or `layout_utils.validate_width`.

## Implementation steps

1. **Proto.** Add `optional uint32 pixel_width = 8` and the presence comment on `Dialog`. Run `make protobuf` before frontend or Python tests that touch the field.
2. **Validate in one place.** Rewrite `_process_dialog_width_input` so it returns the enum plus `int | None`. Reject bool first, then non-`int`/non-preset values, then `<= 0`. Map the three strings as today. For a positive int, return `(SMALL, pixel_width)`. Stop returning `SMALL` for unknown strings.
3. **Write the proto in `Dialog._create`.** Always set the enum. Set `pixel_width` only when the optional int is not `None`. Keep `width=width` (the original user value) in `compute_and_register_element_id`.
4. **Thread the type.** Point `DialogWidth` at `Literal["small", "medium", "large"] | int` and use that alias on the decorator (both overloads and the runtime signature) and on `LayoutsMixin._dialog`.
5. **Docstring.** Update the `width` section as in the locked docstring decision.
6. **Frontend width.** In `Dialog.tsx`, if `pixelWidth` is present and positive, convert to rem with `fontSizes.baseFontSize` and pass it as `Modal` `width` with `relaxMinWidth`. Otherwise keep `mapDialogWidthToModalSize`.
7. **Frontend floor.** Add `relaxMinWidth` (default `false`) to `Modal` and the panel. Apply `min($dialogWidth, maxWidth)` only when the flag is set. Presets and `width="80vw"` chrome dialogs keep the theme floor.
8. **Tests and the one-line skill note**, then `make check`. E2E is `make run-e2e-test e2e_playwright/st_dialog_test.py` (or the new test names), not raw `pytest` on `e2e_playwright/`.

## Key decisions and trade-offs

- **Separate optional field, not a wider enum.** Presets stay compatible. Unset means "use the enum." A non-optional `uint32` cannot express that, because `0` is the default.
- **Enum stays `SMALL` when a pixel width is set.** Old clients render a small dialog instead of guessing. New clients ignore the enum when `pixel_width` is present.
- **Rem conversion matches presets, not `useLayoutStyles`' raw px.** A pixel width scales with `theme.baseFontSize` the same way 500px / 1280px presets do. The user-facing docstring still says "pixels," which is what the preset bullets already say.
- **Floor is the side-drawer drag minimum.** Issue 8904's "large widths cover small screens" case is the existing `maxWidth` gutter. Explicit pixel widths may go below the centered preset floor (`minPopupWidth`, 20rem) but not below `minSidebarWidth` (12.5rem). The theme floors remain for presets and for non-dialog modals.
- **Drag clamp stays at `minSidebarWidth`.** A narrow pixel drawer can paint below that floor and can be restored there by double-click, but dragging still cannot go below the sidebar minimum. Avoid a second clamp policy in the hook.
- **`StreamlitValueError`, not `StreamlitInvalidWidthError`.** The shared width error advertises `"stretch"` and `"content"`, which this API rejects, and it accepts `True`.
- **Invalid strings now raise.** Previously they were stored as small. That matches position handling and the type stubs, which already rejected those strings.
- **Spec divergence.** No percentages, `"stretch"`, `"content"`, or height. No numpy integer support (`np.int64` is not a Python `int`; `validate_width` rejects it the same way). No Python-side cap. Pixel width does not disable the drawer resize handle.

## Test strategy

### Python unit (`layouts_test.py`, on `DialogTest`)

- Presets still set the enum and do **not** `HasField("pixel_width")`.
- `width=400` sets `pixel_width == 400`, `HasField("pixel_width")`, and enum `SMALL`. Cover the decorator path as well as `_dialog`, same as the position decorator test.
- `width=1` is accepted (smallest positive int).
- Raise `StreamlitValueError` for `0`, `-1`, `True`, `False`, `1.5`, `"stretch"`, `"content"`, `"50%"`, `"500px"`, and `"huge"`. One parametrized test is enough. Assert the message mentions `width` so a future swap to `StreamlitInvalidWidthError` fails.
- Preset tests keep asserting the enum so a pixel-field regression cannot swap the two modes.

### Typing (`dialog_types.py`)

- Valid: `@dialog("Pixels", width=400)`.
- Invalid, with the existing mypy and ty suppressions: `width="stretch"`, `width="content"`, `width=1.5`. Update the comment that says width only accepts the three strings.
- Do not expect the type checker to reject `True` or `-1`. `bool` is compatible with `int` in the checkers, and positive-only ints are not expressible. Those are runtime tests.

### Frontend unit

- `Dialog.test.tsx`: `pixelWidth: 400` plus enum `LARGE` paints width `25rem` (default `baseFontSize` 16), not the large preset. Omitted / `null` `pixelWidth` with `LARGE` still uses the large size. A present `0` does not set a `0` width (falls back to the enum).
- `Modal.test.tsx`: `width="12.5rem"` without the new flag still has `minWidth: min(20rem, calc(100% - 1rem - 1rem))`. The same width with `relaxMinWidth` has `minWidth: min(12.5rem, calc(100% - 1rem - 1rem))` and `width: 12.5rem`. One drawer case: `position="left"`, `width="6.25rem"`, flag on, `minWidth` uses `6.25rem` rather than `12.5rem`, and `maxWidth` stays `calc(100% - 1.5rem)`. Assert `width="80vw"` without the flag is unchanged.
- `useDrawerResize.test.ts`: `presetWidth: "6.25rem"` is the returned width for a left drawer until drag. A drag that tries to go narrower still clamps to `minSidebarWidth`. Double-click restores `"6.25rem"`. No production change in the hook.

### E2E

Extend `st_dialog.py` / `st_dialog_test.py`. Mark geometry `only_browser("chromium")`, matching the 568px test. Set the viewport explicitly. Measure with `get_by_role("dialog").bounding_box()` for centered dialogs (that is what the 568px test measures; the inner dialog stretches to the panel). For a drawer, use `_drawer_width` (the panel).

One centered scenario is enough:

- Viewport wide enough (for example 1280×720), `width=400`: painted width `pytest.approx(400, abs=2)`, and not `500` (the small preset).
- Same viewport, `width=200` (below `20rem`): width `approx(200, abs=2)`, and not `320`.
- Viewport 600×600, `width=2000`: width `approx(568, abs=1)` and `x` `approx(16, abs=1)`, same gutter as `test_medium_width_dialog_keeps_narrow_viewport_gutter`.

Drawer: `position="left"`, `width=420`, assert the panel starts at `approx(420, abs=2)` rather than `500` or the full viewport. Do not re-test the full drag/double-click sequence; existing drawer e2e and the hook unit test cover the clamp and restore. A numeric assertion is the coverage for the pixel case. Do not add a snapshot-only test for it.

Run `make protobuf` after the proto edit, then targeted pytest / vitest, then `make check`.
