# Fix plan: issue #18071

**Root cause:** `react-number-format` strips rejected characters before Streamlit validates.
**Approach:** In the patched Glide number overlay, detect input `NumericFormat` would
strip or reinterpret; keep that text unformatted and emit `NaN` so Streamlit's existing
validation marks the overlay invalid and refuses to commit it.
**Complexity:** Moderate
**Breaking changes:** No public API change. Typing `1,000` (or `1.5` in an integer
column, `-5` in an unsigned column) now shows invalid instead of saving a different number.

## Alternatives considered

### Accept `,` as an extra decimal separator (`allowedDecimalSeparators: [".", ","]`)
- Rejected: `1,000` would silently commit `1.0` in `.`-decimal locales; `1,234.56` would
  become `1.23456`; react-number-format only remaps single keystrokes, so paste differs.

### Streamlit-owned number editor via `useCustomEditors().provideEditor`
- Would need to reimplement locale separators, precision, negation toggling, selection and
  the #16909 leading-decimal handling that the patched Glide editor already provides.

### Plain `<input>` inside the patched overlay with strict parsing
- Same reimplementation cost; changes live precision truncation for valid input.

## Files to modify

- `frontend/.yarn/patches/@glideapps-glide-data-grid-npm-6.0.4-alpha24-9c1a40557b.patch`
  - `number-overlay-editor.js` (esm + cjs): compose `useNumericFormat` + `NumberFormatBase`
    and wrap `removeFormatting`/`format`/`onBlur`/`isValidInputCharacter` so rejected text
    passes through unchanged; emit `floatValue: NaN` and `isRejected: true` for it.
  - `cells/number-cell.js` (esm + cjs): keep `NaN` for rejected text. Other `NaN`
    values (the library emits them on blur for `-` or empty input) are still
    mapped to `0`.

## Tests to add or update

- E2E `e2e_playwright/st_data_editor_editing_test.py` (existing #16909 test lives here):
  - `1,23` and `1a2` stay visible, overlay has `gdg-invalid`, Enter keeps previous value.
  - `1.23` commits `1.23` (valid path, `,` not reinterpreted as decimal).
  - Existing `.07` test still passes.
- Frontend unit test for `NumberColumn` NaN validation (already rejects NaN — check coverage).

## Edge cases

- Comma-decimal locale: typed `.` still remapped (single keystroke); pasted `1.5` rejected.
- Leading/trailing whitespace trimmed (library strips it; no value change).
- `-` typed anywhere stays valid when negatives are allowed, so the library's sign
  toggle still works (`5-` → `-5`, a second `-` cancels the first).
- A separator typed right after the existing one stays valid (the caret skips it).
- `decimalScale` truncation of extra decimals for valid input unchanged.
- Blur with rejected text must not clear/reformat it.
