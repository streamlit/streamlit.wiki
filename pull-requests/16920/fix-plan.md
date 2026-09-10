# Fix plan: Issue #16909

**Root cause:** Glide controls the numeric overlay with parsed numeric cell data,
which cannot represent an incomplete leading decimal.

**Approach:** Extend the existing Glide patch so the overlay controls its input
with raw in-progress text while continuing to send parsed values to the grid.

## Alternatives considered

### Add a Streamlit-specific numeric editor

Implement and register a custom `GridCellKind.Number` editor in
`useCustomEditors`. This would duplicate Glide's formatting, locale, selection,
validation, and keyboard behavior for a narrowly scoped input-state bug.

### Store raw text in `NumberCell.data`

Change Glide's number renderer to retain `NumericFormat.value` directly in the
cell. `NumberCell.data` is contractually numeric, so allowing strings would
spread type and rendering changes beyond the overlay.

### Use an uncontrolled numeric input

Pass `defaultValue` instead of `value` to `NumericFormat`. Fully disconnecting
the editor from cell updates could hide validation corrections made by Glide or
Streamlit.

## Chosen implementation

- Extend the CJS and ESM `NumberOverlayEditor` builds in the existing Glide
  patch.
- Keep `NumericFormat`'s exact in-progress text in local state.
- Track the latest parsed value so an equivalent parent update does not erase
  `.`, `.0`, `.07`, `-`, or `-0`.
- Replace the local text when validation or another parent update supplies a
  different numeric value.
- Add an E2E regression that enters `.07` with sequential key presses, verifies
  the open input, commits, and verifies `0.07`.

## Compatibility

The committed cell value remains numeric and all existing editor callbacks are
preserved. Paste, locale separators, fixed precision, and IME handling continue
through Glide's existing editor.
