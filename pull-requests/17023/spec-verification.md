# Spec verification: `required` on `st.number_input`

Source: `specs/2026-08-18-required-widgets/product-spec.md` (Wave 1, number_input only).
Canonical pattern: PR #16956 (`st.text_input`).

## Requirements met

| Spec item | Status |
| --- | --- |
| Keyword-only `required: bool = False` | Met |
| Empty means `None` (not whitespace); `0` is valid | Met |
| Defaults unchanged (`value=None` for empty required) | Met |
| Client-side only; copy `This field is required.` | Met |
| Visible `(required)` marker; hidden/collapsed omit it | Met |
| `aria-required` when required | Met |
| Hide None-default clear X and Escape-to-clear | Met |
| Keyboard emptying still allowed | Met |
| Initial empty: no error | Met |
| Unedited empty blur outside form: no error | Met |
| Dirty empty commit outside form: error, no rerun, last value kept, dirty kept | Met |
| In-form blur/Enter without submit: skip required (stage) | Met |
| Form submit gated; all failing fields show error; no `clear_on_submit` | Met |
| Do not disable submit button; do not raise outside forms | Met |
| Required first, then range | Met |
| `on_change="ignore"`: blocked empty does not replace pending | Met |
| Identity: hashed unkeyed, not keyed (`key_as_main_identity=True`) | Met |
| Return types do not narrow | Met |
| Metrics via existing `@gather_metrics` kwargs | Met |
| Docstring + bundled `session-state.md` | Met |

## Intentional notes (not spec divergences)

- Form submit validators are registered for every in-form NumberInput and run required then range. Clicking submit with an out-of-range value now fails (previously Enter-only). Matches `text_input` `validate`.
- No `live` on number_input; those spec rows do not apply.
- Required alert text has no `Error:` prefix; range chrome still does.
