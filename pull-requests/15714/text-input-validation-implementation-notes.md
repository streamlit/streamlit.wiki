# `st.text_input(validate=...)` implementation notes

## Scope implemented

- Implemented the client-side regex validation branch for `st.text_input`.
- Did not implement server-side callable validation.
- Public API remains `validate: str | tuple[str, str] | None`.

## Key implementation notes

- Added `validate_regex` and `validate_message` to `TextInput.proto`.
- Backend normalizes `validate` without compiling regexes in Python.
- `validate_regex` participates in `key_as_main_identity`; `validate_message` does not.
- Frontend compiles regexes with `new RegExp(pattern, "us")`.
- Invalid regexes surface visible widget errors immediately and log to the frontend console.
- Outside forms, invalid values block blur/Enter commits.
- Inside forms, validation runs at submit time through a new `WidgetStateManager` per-form validator registry.

## Verification notes

- `make protobuf` passed.
- Python unit tests passed.
- Frontend unit tests for `TextInput` and `WidgetStateManager` passed.
- Python and frontend type checks passed.
- `make autofix` passed.
- Manual debug verification completed with screenshot at `work-tmp/debug/text_input_validation_error_state.png`.
- Full `make run-e2e-test st_text_input_test.py` still reports expected snapshot-teardown failures for pre-existing missing snapshots.
- After rebuilding the frontend with `make frontend-fast`, the focused validation-related Playwright subset passed:
  - initial values
  - non-form validation blocking/recovery
  - custom message + invalid regex tooltip behavior
  - form submit blocking/recovery
  - existing rerun-counter regression check updated for exact matching

## Post-review refinements (addressed code-review findings)

- `WidgetStateManager.submitForm` now runs ALL registered form validators (no `.some()` short-circuit) so every invalid field surfaces its error before submission is aborted.
- Accessibility: the validation message is now exposed to assistive tech via a visually hidden `role="alert"` element linked to the input through `aria-describedby` (in addition to `aria-invalid`).
- `displayedError` is now derived during render (removed an effect that cleared `userError`).
- Simplified the invalid-regex console logging (removed element-state dedup bookkeeping; logs once per distinct config error).
- Docstring now documents that client-side validation can be bypassed (use server-side validation for security) and recommends custom error messages.
- Added typing assertion for `value=None` + `(regex, message)` tuple, a `WidgetStateManager` test that all validators run even when an earlier one fails, and a frontend a11y test for `aria-describedby`.

## Spec divergences

- No intentional behavior divergences from the settled decisions.
- E2E verification was focused on the validation scenarios because the full file is currently noisy from missing snapshot baselines unrelated to this feature.
