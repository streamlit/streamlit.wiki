# Spec verification: `required` for `st.text_input`

Sources: PR 16555 latest product + tech specs (including commit 28c03037 hide-search-X). Scope: `st.text_input` only.

## Requirements met

- Keyword-only `required: bool = False` on `st.text_input`
- Proto `bool required = 20`; not hashed into widget ID
- Client-side emptiness: `null` / `trim() === ""`
- Validate-skip unchanged: `""` / `null` only (whitespace still runs regex when `required=False`)
- Commit pipeline order: required-empty → validate-skip → regex
- Outside form: empty commit blocked, last accepted value kept, error UI, no rerun
- Inside form: blur stages pending; submit runs all validators; `clear_on_submit` does not run on failure
- `(required)` marker on `WidgetLabel` when visible; `aria-required` on control
- Error copy `This field is required` in existing invalid chrome + `role="alert"`
- `type="search"`: **hide** the clear X when `required=True`; keyboard emptying stays
- `handleClear` defensive: if invoked with required, do not commit empty
- `on_change="ignore"`: blocked empty is not a pending value
- Metrics via existing `gather_metrics` kwargs
- First run still returns empty default; return types do not narrow
- No native HTML `required`; submit button stays enabled

## Intentional divergences / notes

- Wave 1 remainder (text_area, number/date/time, selectbox, …) is out of scope for this PR, as requested.
- Defensive `handleClear` with `required` does not stage form-pending empty (button is hidden). Keyboard emptying in a form still stages pending via `useOnInputChange`.
- `tryCommitOutsideForm` validates before the same-value short-circuit so type-then-clear back to an empty default still shows the required error.
