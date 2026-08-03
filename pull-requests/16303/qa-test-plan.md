# QA Test Plan: Server-side (callable) validation for `st.text_input`

## Feature summary

`st.text_input` accepts a callable for its `validate` parameter
(`validate: str | tuple[str, str] | Callable[[str], bool | str] | None`). When
`validate` is a callable, it runs on the BACKEND when the user commits a value
(blur/Enter outside a form; form submit inside a form) via a deferred
"backend operation" round-trip that does NOT trigger a full script rerun.

Return contract:
- `True` -> valid (commit + normal rerun + on_change)
- `False` -> invalid with generic message ("Invalid input.")
- `str` -> invalid with that custom message
- raised exception / unexpected return type / >10s timeout -> invalid with a
  generic message; exception traceback logged to backend console only (never
  sent to browser). Timeout uses a dedicated message "Validation timed out.
  Please try again."
- empty string / `None` -> bypass validation and commit.

While validating, a spinner is shown (icon test id `stTextInputSpinner`, wrapper
`stTextInputLoadingIcon`) and commit/submit is blocked. Editing while a
validation is in flight cancels the stale response.

## Source documentation

- Spec: `specs/2025-12-03-text-input-validation/product-spec.md`
  ("Server-side validation (callable)", "Edge cases", "Forms")
- Implementation plan: `work-tmp/text-input-server-validation-implementation-plan.md`
- API docstring: `lib/streamlit/elements/widgets/text_widgets.py`
- Backend: `lib/streamlit/runtime/widget_validator_manager.py`,
  `lib/streamlit/runtime/widget_validation_handler.py`
- Frontend: `frontend/lib/src/components/widgets/TextInput/TextInput.tsx`,
  `frontend/lib/src/WidgetStateManager.ts`,
  `frontend/lib/src/BackendOperationClient.ts`
- Related tests: `e2e_playwright/st_text_input_test.py` (server-validation tests),
  frontend unit tests in `TextInput.test.tsx`, `WidgetStateManager.test.ts`,
  `BackendOperationClient.test.ts`

## Test app

`e2e_playwright/st_text_input.py` (run via `make debug`). Relevant widgets:

- key `server_validated_input` (text input 23) - non-form server-validated input.
  Validator: `"taken"` -> string message "Username already taken. Try another
  one."; `"boom"` -> raises `ValueError("intentional validator failure for
  testing")`; any other non-empty value -> valid. Output: `server-side value: <v>`.
- form "server_validated_text_input_form" with key `server_validated_form_input`
  (text input 24), same validator, submit button "Submit server validated form".
  Output: `server-side form value:` and `server-side form submitted:`.

## Key selectors / expected UI

- Widget root: `get_element_by_key(page, "server_validated_input")`
- Input field: within widget `.locator("input").first` (test id `stTextInputField`)
- Error hover target (icon): `stTooltipErrorHoverTarget`
- Error tooltip content (on hover): `stTooltipErrorContent`
- Spinner icon: `stTextInputSpinner` (wrapper `stTextInputLoadingIcon`)
- Error state: input has `aria-invalid="true"` and `aria-describedby=<id>-error`
  linking to a `role="alert"` node containing the message.
- Generic message: "Invalid input."

## Test scenarios

### Functional tests
| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| F1 | Valid value (non-form): type "alice", blur/Enter | Value committed, `server-side value: alice`, normal rerun, no error | High |
| F2 | Invalid custom message: type "taken", blur | Red error state + tooltip "Username already taken. Try another one."; commit blocked (`server-side value:` empty); no rerun | High |
| F3 | Exception in validator: type "boom", blur | Generic "Invalid input." message shown; exception text NOT leaked; commit blocked; traceback logged to backend.log | High |
| F7 | Form invalid then valid: submit "taken", then "alice" | Invalid blocks submission (form value/submitted stay empty/False), field error shown; valid submits form once (value + submitted True) | High |

### Edge cases
| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| E5 | Empty value bypass: fill "alice", commit, clear, commit | Clearing commits empty with no error | High |
| E6 | Concurrent edit cancel: submit slow-ish then edit | No stale error remains for changed value; corrected value handled | Medium |
| E9 | Recovery after error: "taken" (error) then "alice" | Error clears when typing; valid value commits | Medium |

### Visual/UI tests
| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| V4 | Loading indicator: while validation in flight | Spinner `stTextInputSpinner` appears (may be brief) | Medium |
| Vsnap | Screenshots of valid-commit, custom-error (tooltip), exception-generic, form-blocked | Captured for report | High |

### Accessibility tests
| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| A8 | Error state a11y | Input gets `aria-invalid="true"` and `aria-describedby` linked to `role="alert"` with the message | High |

### Regression / negative checks
| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| N1 | No rerun on invalid commit | Rerun counter / output unchanged on invalid values | High |
| N2 | Exception detail not in DOM | "intentional validator failure" never present anywhere in page | High |
| N3 | Backend log has no leak to browser but logs traceback | backend.log contains the validator-error log + ValueError traceback | High |
