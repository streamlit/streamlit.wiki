## Summary

Issue #15859 reports that `st.date_input` calendar popovers render behind the
React Aria `st.dialog` modal overlay in Streamlit 1.59.0, making the calendar
visible but not clickable. This likely regressed when dialogs moved from the
BaseWeb layer stack to React Aria while legacy BaseWeb popovers continued using
the shared popup z-index.

## Existing Patterns

- `frontend/lib/src/theme/primitives/zIndices.ts` centralizes Streamlit layer
  ordering.
- `frontend/lib/src/components/shared/Modal/styled-components.ts` gives React
  Aria modal overlays `theme.zIndices.popup`.
- `RootStyleProvider` gives BaseWeb `Layer` instances `theme.zIndices.popup`.
- BaseWeb's default `LayersContainer` is rendered inside the app root, so it
  can still sit below body-level React Aria portals unless the host itself is
  placed on an explicit top-level layer.
- Shared React Aria/Floating overlays use `getOverlayZIndex(theme)`, which also
  resolves to `theme.zIndices.popup`.

## Files To Modify

- `frontend/lib/src/theme/primitives/zIndices.ts`
- `frontend/lib/src/RootStyleProvider.tsx`
- `frontend/lib/src/theme/globalStyles.ts`
- `frontend/lib/src/components/shared/Modal/styled-components.ts`
- `frontend/lib/src/components/shared/Modal/Modal.test.tsx`
- `e2e_playwright/st_dialog.py`
- `e2e_playwright/st_dialog_test.py`
- `e2e_playwright/st_dataframe_interactions_test.py`

## Implementation Steps

1. Add a dedicated modal z-index just below the popup layer.
2. Use the modal z-index for React Aria dialog overlays.
3. Place BaseWeb's `LayersContainer` on a fixed popup layer so legacy BaseWeb
   overlays escape the app-root stacking context.
4. Keep the empty BaseWeb layer host click-through while restoring pointer
   events for actual layer children.
5. Keep popovers/dropdowns/tooltips on the popup layer so nested overlays render
   above dialog surfaces.
6. Add a unit assertion for the modal overlay z-index.
7. Add E2E regression tests that open date input, selectbox, and multiselect
   overlays inside a dialog.
8. Add an E2E regression test that opens a dataframe column menu while the
   dataframe is fullscreen.

## Related Overlay Risk

Any overlay portalled outside the dialog at the popup layer could be affected by
the same stacking conflict. The broad modal-below-popup fix covers BaseWeb
date/time/multiselect popovers, React Aria select/menu/popover overlays,
color-picker overlays, dataframe menus/tooltips, and chart/tooltips that use the
shared popup layer.

## Test Strategy

- Run the modal frontend unit test file.
- Run focused dialog and fullscreen dataframe E2E tests through
  `make run-e2e-test`.
- Run `make check` after implementation if time permits.
