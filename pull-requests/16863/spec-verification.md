# Spec verification: `position` on `@st.dialog`

## Source of truth

User request (overrides GitHub issue #8186): add `position: "left" | "center" | "right" = "center"` to `st.dialog`. Left/right are full-height drawers attached to that side. Position only changes placement, not other behavior.

Issue #8186 proposed a new `st.drawer` with different dismiss rules (background click does not close; background remains scrollable). That API and those behavior changes are **out of scope**.

## Requirements vs implementation

| Requirement | Status |
| --- | --- |
| Keyword-only `position` with `"left" \| "center" \| "right"`, default `"center"` | Met |
| `"center"` keeps current centered modal | Met |
| `"left"` / `"right"`: full-height, attached to that viewport edge | Met (CSS: overlay align + panel `height: 100%`, `margin: 0`) |
| Placement only: dismiss, width, icon, on_dismiss, fragments, one-dialog-at-a-time unchanged | Met |
| No `st.drawer` | Met |
| Invalid values raise | Met (`StreamlitValueError`) |

## Intentional divergences from issue #8186

- Implemented as `@st.dialog(position=...)`, not `st.drawer`.
- Side dialogs still dismiss on overlay click, ESC, and the close button (same as center).
- Overlay still greys out the rest of the app; the uncovered side is not independently scrollable.

## Implementation notes (not spec gaps)

- Drawers reuse `width` (small/medium/large); they are not always full-width.
- Tall drawer content scrolls inside `ModalBody`; centered dialogs still overlay-scroll.
- Attached-edge corners are square; inner-edge corners keep `radii.xxl`.
- No slide-in animation.
