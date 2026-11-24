# Root cause: issue #18071

**Title:** st.data_editor NumberColumn drops not allowed characters without any feedback
**Date:** 2026-11-24
**Issue:** https://github.com/streamlit/streamlit/issues/18071

## Summary

Glide's number overlay editor renders `react-number-format`'s `NumericFormat`, whose
`removeFormatting` strips every character it does not accept, so the parsed number
handed to Streamlit's `validateInput` is already a different, valid-looking number.

## Affected components

- **API:** `st.data_editor` + `st.column_config.NumberColumn`
- **Frontend:** `frontend/lib/src/components/widgets/DataFrame/columns/NumberColumn.ts`
  (passes `thousandSeparator: ""`), and the patched Glide number overlay in
  `frontend/.yarn/patches/@glideapps-glide-data-grid-npm-6.0.4-alpha24-9c1a40557b.patch`

## Root cause

`removeFormatting` (react-number-format 5.4.4) keeps only digits, a leading `-` (when
`allowNegative`), and the locale decimal separator; a single typed `.` is remapped to
the decimal separator (or dropped when `decimalScale === 0`). Everything else is removed
and the input text is reformatted to the stripped value. `onValueChange` then emits the
parsed float, and `number-cell.js` maps it onto the cell. Streamlit's `validateInput`
only sees e.g. `123` for `1,23`, so the overlay is never marked invalid and the
different number is committed.

Probed with `removeNumericFormat` / `numericFormatter`:
`1,23`→`123`, `1a2`→`12`, `1.2.3`→`1.23`, `1e5`→`15`; integer column (`decimalScale: 0`)
typing `1.5` → `15`; unsigned column `-5` → `5`; comma locale pasted `1.5` → `15`.

## Evidence

- **Code path:** `NumericFormat._onChange` → `formatInputValue` → `removeFormatting`
  (strip) → `onValueChange` → `number-overlay-editor.js` `handleValueChange` →
  `number-cell.js` `onChange` → `DataGridOverlayEditor.setTempValue` → Streamlit
  `validateCell` / `NumberColumn.validateInput` (sees valid number).
- **Git history:** long-standing (1.30.0 affected). #16920 (03c9721f4f) patched the same
  overlay to keep in-progress text, but did not stop stripping.
- **Triage comment accuracy:** Confirmed.

## Confidence

**Level:** High (reproduced on 1.67.0, 1.52.2, 1.30.0 in st-issues `gh-18071`; code
path confirmed in installed sources).
