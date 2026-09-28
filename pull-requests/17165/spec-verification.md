# Spec verification: `required` on `st.date_input`

Governing spec: `specs/2026-08-18-required-widgets/product-spec.md`  
Scope of this PR: `st.date_input` only.

| Spec row | Status | Notes |
| --- | --- | --- |
| Keyword-only `required: bool = False` | Met | All overloads + `_date_input`. |
| Empty = `None` (single); range empty = `()`, missing bound, or one-element tuple | Met | `isRequiredEmptyDateValue`: single `length === 0`; range `length !== 2`. Incomplete required ranges stage as `[]`. |
| `required=False` partial-range commit unchanged | Met | `deferIncompleteCommit` only when `required`. Existing one-element commit tests kept. |
| Empty UI while editing allowed; empty commit blocked | Met | `commitIsoValue` gates writes. |
| Initial empty required: no error | Met | Frontend + e2e. |
| Unedited empty blur: no error | Met | Frontend unit. |
| Dirty empty commit outside form: error, no rerun, last value kept, stay dirty | Met | `commitIsoValue` returns false; `suppressCommittedSync={dirty}`. |
| Incomplete range while picker open: local UI, no error, no commit | Met | `onEdit` only; no `setStringArrayValue`. |
| Re-edit complete range to one bound: do not send previous `(start, end)` or `[start]` | Met | Frontend unit. |
| In-form blur/close: stage without required check | Met | `skipRequired: inForm`. |
| Form submit gates all required fields; do not disable submit; no `clear_on_submit` on failure | Met | `addFormSubmitValidator`; e2e + frontend multi-field tests. |
| Visible `(required)` marker; hidden/collapsed omit it | Met | `WidgetLabel required={element.required}`. |
| Error copy `This field is required.` (with period) | Met | `REQUIRED_FIELD_MESSAGE`. |
| `aria-required` / `aria-invalid` / hidden `role="alert"` | Met | Wrapper `aria-required`; DateField `isRequired` + existing error chrome. |
| Hide None-default clear X when required; keyboard empty stays | Met | `clearable = allowEmptyCommit && !required`. D2 split so keyboard-clear still notifies parent. |
| Identity: hash unkeyed; omit from keyed (`format` allowlist unchanged) | Met | Python tests. |
| Return types do not narrow | Met | Typing tests. |
| `required=True` does not change today default | Met | Python test; docstring. Empty required needs `value=None` / `value=[]`. |
| Leftover chrome clears when required off or field filled | Met | Frontend leftover suite. |
| Client-side only; docstring browser-bypass note | Met | Matches number_input. |
| Compose with existing `on_change="ignore"` and `bind="query-params"` | Met | Blocked empty does not write. |
| Do not add ignore plumbing | Met | Already shipped. |

## Intentional implementation notes (not product divergences)

- Form-submit validator does **not** abort non-required min/max-invalid submits. Date input already blocked out-of-range at commit time only; this PR does not add number_input’s range-on-submit-click change.
- `hasEditedRef` lets type-then-clear to an empty default still notify the parent when pending equals the empty committed default.

## Out of scope (this PR)

- `st.time_input`, `st.datetime_input`, other Wave 1 widgets.
- Custom required message, server-side enforcement, native HTML `required`.
