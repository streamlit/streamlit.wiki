# Spec verification: `st.columns` wrap (columns-only slice)

Source: `specs/2026-07-23-horizontal-wrap-control/product-spec.md` (§ `st.columns`).

## Requirements checklist

| Requirement | Status |
|-------------|--------|
| Keyword-only `wrap: bool \| None = None` on `st.columns` | Met |
| `None` / `True` keep current 640px stacking | Met |
| `False` disables stacking; single row from `spec` | Met |
| Relative widths unchanged | Met |
| Usable column min-width when `wrap=False` | Met (`8rem` / `theme.spacing.sixXL`) |
| Local horizontal scroll on column group, not page | Met (`overflow: auto` on `stHorizontalBlock`) |
| No adaptive auto resolution from parent layout | Met (backend always maps `None`→`True`) |
| Native scroll / focus-into-view | Met (native scrollport; no custom JS) |
| Other commands (container, widgets, buttons) | Out of scope per user request |

## Divergences

None material for the columns-only slice. Broader-spec items (container wrap, control wrap, adaptive defaults, tooltips) are intentionally not implemented.

## Min-width note

Spec asks for a "usable minimum width" without a numeric value. Implementation uses `8rem`, matching existing column/flex `minStretchBehavior` vocabulary (`MinStretchWidth.MEDIUM`).