# `st.text_input(validate=...)` client-side regex validation: implementation plan

## Settled decisions (orchestrator, Phase 2 sign-off)

- Public API for this PR: `validate: str | tuple[str, str] | None = None`. Do NOT add `Callable` yet (server-side is a follow-up).
- Proto fields: `optional string validate_regex = 16;` and `optional string validate_message = 17;` (flat, forward-compatible).
- Generic error message (string form, no custom message): `"Invalid input."` (consistent with `TextColumn`/`LinkColumn`).
- Invalid-regex developer error string: `Invalid validate regex: <pattern>. Error: <error>` plus a `LOG.error(...)` to the browser console.
- Custom error messages are plain text (no Markdown) for this PR.
- Inside forms: blur keeps committing the dirty value (no behavior change); validation runs only at form submit (button click or Enter-to-submit) via a `WidgetStateManager` form-submit validator registry.
- Empty string and `null`/empty-state bypass validation. Do NOT change existing `None` vs `""` backend semantics in this PR.
- Include `validate_regex` (NOT `validate_message`) in `key_as_main_identity` for `text_input` element-id computation.
- Scope: `st.text_input` only. `st.text_area` is out of scope for this PR.

## Scope and recommendation

This plan covers **client-side regex validation only** for `st.text_input`.
The future **server-side callable validation** path should remain possible, but it should **not** be partially exposed or implemented in this change.

Recommended public API for this PR:

```python
st.text_input(
    ...,
    validate: str | tuple[str, str] | None = None,
)
```

Recommended decision for the callable follow-up:

- **Do not include `Callable[[str], bool | str]` in the public type signature yet.**
- Add it later, together with the actual server-side behavior.

Why this is the cleanest option:

- It keeps the public signature honest: only supported behavior is typed and documented.
- It avoids adding a public branch that can only raise `NotImplementedError`.
- It avoids premature backend work around callable hashing / widget identity / error semantics.
- Adding the callable branch later is a **backwards-compatible type expansion** as long as the client-side regex transport stays isolated in dedicated protobuf fields.

## Feature requirements summary

Requested behavior:

- `validate=None`: no validation.
- `validate="regex"`: compile on the frontend with `new RegExp(pattern, "us")`; use a generic error message.
- `validate=("regex", "message")`: same regex behavior, but use the supplied error message.
- Validation is **client-side only** in this phase.
- Validation does **not** run on initial render.
- For widgets **outside forms**, validation runs when the user tries to commit (`blur` / `Enter`).
- For widgets **inside forms**, validation runs when the user submits the form (button click or Enter-to-submit), not on per-field blur.
- Empty string bypasses validation.
- `None` / empty-state resets must bypass validation.
- Invalid input must:
  - show error UI,
  - block commit / submit,
  - avoid sending the invalid value to the backend.
- Invalid regex must:
  - be surfaced visibly in the widget,
  - log an error in the browser console,
  - never silently disable validation.

## Existing code patterns to anchor the design

### 1. Backend `st.text_input` already has the right proto + widget registration shape

Relevant code:

- `lib/streamlit/elements/widgets/text_widgets.py:58-70` (`TextInputSerde`)
- `lib/streamlit/elements/widgets/text_widgets.py:88-155` (`TextWidgetsMixin.text_input` overloads + signature)
- `lib/streamlit/elements/widgets/text_widgets.py:339-473` (`_text_input`)

What matters:

- `_text_input()` normalizes `value`, computes `element_id`, fills `TextInputProto`, then calls `register_widget(...)`.
- `TextInputSerde.deserialize()` currently only enforces `max_chars` and otherwise returns the frontend value unchanged.
- `register_widget(..., value_type="string_value", clearable=True)` means the browser can send `string_value` updates, and the widget is already treated as clearable.
- `compute_and_register_element_id(...)` already whitelists `max_chars` in `key_as_main_identity` because changing it can invalidate state; validation regex should be treated similarly.

### 2. `TextInput.proto` has open field numbers after 15

Relevant code:

- `proto/streamlit/proto/TextInput.proto:21-46`

Current fields stop at `query_param_key = 15`, so `16+` are available for validation transport.

### 3. Current frontend `TextInput` flow is local `uiValue` + `dirty`, with commit on blur / Enter

Relevant code:

- `frontend/lib/src/components/widgets/TextInput/TextInput.tsx:76-85` (`uiValue`, `dirty`)
- `frontend/lib/src/components/widgets/TextInput/TextInput.tsx:104-118` (`useBasicWidgetState`)
- `frontend/lib/src/components/widgets/TextInput/TextInput.tsx:133-136` (`commitWidgetValue`)
- `frontend/lib/src/components/widgets/TextInput/TextInput.tsx:150-164` (`handleBlur`)
- `frontend/lib/src/components/widgets/TextInput/TextInput.tsx:170-184` (`onChange`, `useSubmitFormViaEnterKey`)
- `frontend/lib/src/components/widgets/TextInput/TextInput.tsx:280-291` (`updateWidgetMgrState -> widgetMgr.setStringValue(...)`)

What matters:

- The component already distinguishes between:
  - `uiValue`: what the user is typing locally,
  - `value`: the committed value managed by `useBasicWidgetState`,
  - `dirty`: whether `uiValue` diverged from committed state.
- Outside a form, `setStringValue(..., fromUi=true)` ultimately schedules a rerun.
- Inside a form, `setStringValue(..., fromUi=true)` writes into the form’s pending widget-state bucket instead of sending immediately.

### 4. Forms are centrally submitted by `WidgetStateManager.submitForm`

Relevant code:

- `frontend/lib/src/WidgetStateManager.ts:346-399` (`submitForm`)
- `frontend/lib/src/WidgetStateManager.ts:801-812` (`onWidgetValueChanged`)
- `frontend/lib/src/WidgetStateManager.ts:873-880` (`createWidgetState`)
- `frontend/lib/src/WidgetStateManager.ts:932-949` (`allowFormEnterToSubmit`)
- `frontend/lib/src/components/widgets/Form/Form.tsx:80-83` (`setFormSubmitBehaviors`)
- `frontend/lib/src/components/widgets/Form/FormSubmitButton.tsx:65-71` (`widgetMgr.submitForm(...)`)

What matters:

- Form widgets with `fromUi=true` write into `form.widgetStates`, not global widget state.
- `submitForm()` copies the form’s pending widget states into the outgoing widget message and triggers the rerun.
- This is the right interception point for **submit-time validation**.

### 5. `useBasicWidgetState` explicitly calls out validation errors as local UI state that should be cleared on form reset

Relevant code:

- `frontend/lib/src/hooks/useBasicWidgetState.ts:168-183` (`FormClearBehaviorArgs`)
- `frontend/lib/src/hooks/useBasicWidgetState.ts:243-253`
- `frontend/lib/src/components/widgets/Form/FormClearHelper.ts:92-110`

Important detail:

- The hook contract already documents `validation errors` as an example of local ephemeral state that should be cleared by `formClearBehavior: "resetValueAndRunCallback"`.
- `TextInput` already uses `resetValueAndRunCallback`, so adding validation UI state fits the existing pattern cleanly.

### 6. `TextColumn` and `LinkColumn` are the current regex-validation precedent

Relevant backend transport pattern:

- `lib/streamlit/elements/lib/column_types.py:694-829` (`TextColumn(validate=...)`)
- `lib/tests/streamlit/elements/lib/column_types_test.py:111-139`
- `proto/streamlit/proto/Dataframe.proto:26-30` (`columns` JSON field)
- `frontend/lib/src/components/widgets/DataFrame/hooks/useColumnLoader.ts:239-252` (`JSON.parse(configJson)`)
- `frontend/lib/src/components/widgets/DataFrame/hooks/useColumnLoader.ts:214-229` (`columnTypeOptions: columnConfig.type_config`)

Relevant frontend validation behavior:

- `frontend/lib/src/components/widgets/DataFrame/columns/TextColumn.ts:46-58`
- `frontend/lib/src/components/widgets/DataFrame/columns/TextColumn.ts:73-100`
- `frontend/lib/src/components/widgets/DataFrame/columns/TextColumn.ts:108-128`
- `frontend/lib/src/components/widgets/DataFrame/columns/TextColumn.test.ts:102-164`
- `frontend/lib/src/components/widgets/DataFrame/columns/LinkColumn.ts:58-70`
- `frontend/lib/src/components/widgets/DataFrame/columns/LinkColumn.ts:119-141`
- `frontend/lib/src/components/widgets/DataFrame/columns/LinkColumn.ts:150-178`
- `frontend/lib/src/components/widgets/DataFrame/columns/LinkColumn.test.ts:92-165`

What to copy from this precedent:

- Compile with `new RegExp(pattern, "us")`.
- Treat empty `validate` as disabled.
- On invalid regex, surface the message string:
  - `Invalid validate regex: <pattern>. Error: <error>`
- Do not silently fall back to “no validation”.

What is different for `st.text_input`:

- `TextColumn` / `LinkColumn` validate only inside the editable grid flow.
- `st.text_input` needs standalone widget UI, rerun blocking, and form-submit blocking.
- `TextColumn` / `LinkColumn` currently do **not** log invalid regex to the console; `st.text_input` should.

### 7. Existing error-UI pattern: red styling + tooltip + error icon

Relevant code:

- `frontend/lib/src/components/widgets/DateInput/DateInput.tsx:203-220` (error message creation)
- `frontend/lib/src/components/widgets/DateInput/DateInput.tsx:435-477` (tooltip icon + red styling)
- `frontend/lib/src/components/shared/Tooltip/Tooltip.tsx:310-334` (error tooltip test IDs)
- `frontend/lib/src/components/widgets/DateTimeInput/DateTimeInput.test.tsx:222-249`
- `frontend/lib/src/components/widgets/DateTimeInput/DateTimeInput.test.tsx:252-325`

What to reuse conceptually:

- Error icon in the field end enhancer.
- Tooltip for the message.
- Error-specific tooltip test IDs:
  - `stTooltipErrorHoverTarget`
  - `stTooltipErrorContent`
- Clearing the validation UI when the form is cleared.

## Proposed public API behavior

### Accepted Python inputs in this PR

- `None`
- `str`
- `tuple[str, str]`

### Rejected inputs in this PR

- Callable validators
- Non-2-tuples
- Tuples containing non-strings
- Lists or other sequence-like substitutes

Recommended runtime behavior:

- Reject unsupported `validate` values with `StreamlitAPIException`.
- Do **not** raise `NotImplementedError` for callables in this PR, because the callable branch is not being advertised publicly yet.

### Normalize backend input to two frontend-friendly pieces

Inside `text_widgets.py`, normalize:

- `None -> (validate_regex=None, validate_message=None)`
- `"regex" -> (validate_regex="regex", validate_message=None)`
- `("regex", "message") -> (validate_regex="regex", validate_message="message")`

This keeps the client payload regex-specific and leaves room to add a later callable branch without changing the existing regex fields.

## Protobuf design

### Recommended fields

Add to `proto/streamlit/proto/TextInput.proto`:

```proto
optional string validate_regex = 16;
optional string validate_message = 17;
```

### Why these names

- `validate_regex` is explicit that this protobuf field is only for the **client-side regex** branch.
- `validate_message` is generic enough to cover both the default/custom client-side regex message now, and future UI reuse if server validation later returns frontend-displayable text.

### Why not a `oneof` now

I do **not** recommend a `oneof` or nested `Validation` message in this first step.

Reasons:

- The only frontend-transported validation type in scope is regex.
- The future server-side callable validator is not serializable to the browser anyway.
- Two flat optional fields are simpler in Python, TS, generated types, and tests.
- Future work can still add new optional fields at `18+` without breaking the regex contract.

### Forward-compatibility story for callable follow-up

This proto stays forward-compatible because:

- The regex transport is isolated to `validate_regex` / `validate_message`.
- A later server-side callable path can add separate fields if the frontend ever needs to know about server validation state (for example `server_validation_enabled`, `server_validation_error`, or a richer validation result channel).
- None of that requires changing or removing the regex fields.

## Recommended frontend design

### 1. Keep validation state local to `TextInput`

Add local state in `frontend/lib/src/components/widgets/TextInput/TextInput.tsx` for:

- `userValidationError: string | null`
- derived `configValidationError` from regex compilation

Recommended displayed error:

```ts
const displayedError = configValidationError ?? userValidationError
```

Why local state is enough:

- Validation is purely client-side in this phase.
- No rerun should happen when validation blocks the commit.
- `useBasicWidgetState` already supports clearing local validation state on form clear.
- `WidgetStateManager.elementStates` is not needed unless persistence across remounts becomes important later.

### 2. Compile regex on the frontend with `us` flags

Recommended helper (new file):

- `frontend/lib/src/components/widgets/TextInput/validation.ts`

Proposed helper behavior:

- If no pattern or `""`, return “disabled / no validation”.
- Try `new RegExp(pattern, "us")`.
- On failure, return the exact developer-facing string:
  - `Invalid validate regex: ${pattern}. Error: ${error}`

Also add a `LOG.error(...)` in `TextInput.tsx` when compilation fails so the browser console gets a visible developer signal.

Important nuance:

- Invalid regex is a **configuration error**, not a user input error.
- It should be surfaced **immediately** once compiled, even though normal user-value validation should not run on initial render.

### 3. Validation predicate

Recommended logic in `TextInput.tsx`:

- If `displayedError` is caused by invalid regex config, block all commit/submit paths.
- Otherwise, for user-value validation:
  - `uiValue === null` -> valid / bypass
  - `uiValue === ""` -> valid / bypass
  - no regex configured -> valid
  - regex configured and `.test(uiValue) === true` -> valid
  - regex configured and `.test(uiValue) === false` -> invalid

Recommended message selection:

- tuple branch -> use custom `validate_message`
- string branch -> use `"Invalid input."`

This matches existing `TextColumn` / `LinkColumn` generic invalid messaging.

### 4. Clear error state on typing

Update the input `onChange` path so typing always:

- updates `uiValue`
- marks `dirty=true`
- clears `userValidationError`

Do **not** clear `configValidationError` on typing, because typing cannot fix an invalid regex supplied by the app author.

### 5. Outside forms: validate before commit

Recommended behavior:

- On blur outside a form:
  - if not dirty, do nothing
  - if dirty, validate `uiValue`
  - if invalid, set local error and **do not** call `setValueWithSource`
  - if valid, clear error and commit normally
- On Enter outside a form:
  - same logic as blur
  - invalid value must block rerun and backend update

This requires replacing the generic `useSubmitFormViaEnterKey(...)` usage in `TextInput.tsx` with widget-specific `handleKeyDown` logic, because this widget now has custom validation semantics that differ inside vs. outside forms.

### 6. Inside forms: validate on submit, not on blur

Recommended behavior inside forms:

- On blur:
  - keep today’s behavior of committing the dirty value into the form’s pending widget state
  - **do not validate**
- On Enter when the form is **not** allowed to submit on Enter:
  - preserve current behavior (commit dirty value if needed, no validation)
- On Enter when the form **is** allowed to submit on Enter:
  - do **not** pre-commit via `setValueWithSource`
  - call `widgetMgr.submitForm(...)`
  - let the form-submit validator path validate and synchronously commit if valid
- On submit button click:
  - same `widgetMgr.submitForm(...)` path

This matches the spec’s “forms validate on submit button / form submit event, not per-field blur”.

### 7. Add a form-submit validator registry to `WidgetStateManager`

Recommended `WidgetStateManager` change:

- Add a per-form validator registry, owned by internal form state.
- Expose methods such as:
  - `addFormSubmitValidator(formId, widgetId, validator)`
  - `removeFormSubmitValidator(formId, widgetId)`

Recommended callback contract:

```ts
type FormSubmitValidator = () => boolean
```

Recommended `submitForm(...)` sequence:

1. Load form state.
2. Run all registered validators for that form.
3. If any validator returns `false`, abort immediately:
   - do not set the submit-button trigger
   - do not copy pending form widget states
   - do not send rerun message
   - do not clear the form
4. If all validators pass, continue with existing submit behavior.

Why this is the right architecture:

- It catches both submit-button clicks and Enter-to-submit.
- It keeps validation centralized at the actual form-submit boundary.
- It scales if other widgets ever gain client-side submit-time validation.

### 8. TextInput’s form validator must commit synchronously when valid

Important implementation detail:

- A form-submit validator cannot rely on `setValueWithSource(...)`, because that path updates widget manager state asynchronously through React state/effects.
- `WidgetStateManager.submitForm()` needs the new value in `form.widgetStates` **synchronously**, before it copies and sends them.

Recommended approach inside the validator callback:

- Validate current `uiValue`.
- If invalid:
  - set local error state
  - return `false`
- If valid and `dirty`:
  - call `widgetMgr.setStringValue(element, uiValue, { fromUi: true }, fragmentId)` directly
  - set `dirty=false`
  - clear error
  - return `true`
- If valid and not dirty:
  - clear error
  - return `true`

One subtle but acceptable consequence:

- If one field commits successfully during validation and a later field blocks the form, that earlier valid field remains in the form’s pending state.
- This is okay and arguably desirable: the user should not have to re-enter the valid field before retrying submit.

### 9. Error UI approach

Recommended UI implementation:

- Extend `StyledInputRoot` in `frontend/lib/src/components/widgets/TextInput/styled-components.tsx` with a `$hasError` prop.
- Use theme-driven red border / background when `$hasError=true`.
- Add an error end enhancer using the same `Tooltip` + icon pattern as `DateInput`.
- Set `aria-invalid` on the actual input when there is an error.

Suggested visible behavior:

- red border
- red-tinted background
- error icon in field
- hover/focus tooltip with message

This mirrors the existing visual pattern already used by date/time inputs and keeps the widget visually consistent with existing error affordances.

## Recommended file-by-file change list

### Hand-edited backend / proto files

1. `lib/streamlit/elements/widgets/text_widgets.py`
   - Add `validate` to the overloads and runtime signature.
   - Normalize `validate` into regex/message pieces.
   - Marshal those pieces into `TextInputProto`.
   - Include `validate_regex` in `compute_and_register_element_id(...)` main-identity inputs, similar to `max_chars`.
   - Add docstring documentation for the new parameter and note that changing validation config can reset the widget when the regex changes.

2. `proto/streamlit/proto/TextInput.proto`
   - Add:
     - `optional string validate_regex = 16;`
     - `optional string validate_message = 17;`

### Generated artifacts (do not hand-edit)

3. `lib/streamlit/proto/TextInput_pb2.py`
4. `lib/streamlit/proto/TextInput_pb2.pyi`
5. Frontend protobuf package outputs regenerated by `make protobuf`

### Hand-edited frontend files

6. `frontend/lib/src/components/widgets/TextInput/TextInput.tsx`
   - Add regex compilation, validation helpers, local error state, logging, error UI, submit-time registration, and custom keydown handling.

7. `frontend/lib/src/components/widgets/TextInput/styled-components.tsx`
   - Add error styling props and end-enhancer spacing/styling support.

8. `frontend/lib/src/components/widgets/TextInput/validation.ts` (new)
   - Small helper for regex compilation / invalid-regex message formatting.

9. `frontend/lib/src/WidgetStateManager.ts`
   - Add form-submit validator registration and blocking logic.

### Hand-edited tests

10. `lib/tests/streamlit/elements/text_input_test.py`
    - Add backend/proto marshalling and API validation tests.

11. `lib/tests/streamlit/typing/text_input_types.py`
    - Add type assertions for `validate="..."` and `validate=("...", "...")`.
    - Do **not** add callable assertions in this PR.

12. `frontend/lib/src/components/widgets/TextInput/TextInput.test.tsx`
    - Add unit tests for validation behavior, invalid regex UI, form blocking, and error clearing.

13. `e2e_playwright/st_text_input.py`
    - Add demo widgets that exercise:
      - generic regex validation
      - custom message validation
      - invalid regex
      - form submit blocking
    - Update `TEXT_INPUT_ELEMENTS` and any affected expectations.

14. `e2e_playwright/st_text_input_test.py`
    - Add end-to-end tests for commit blocking / rerun blocking / form behavior / tooltip behavior.

## Backend implementation details

### Signature shape

Recommended Python signature in this PR:

```python
validate: str | tuple[str, str] | None = None
```

Do not add `Callable` yet.

### Suggested normalization helper

Add a small private helper in `text_widgets.py` (name not important; something like `_parse_text_input_validate`) that:

- returns `(validate_regex, validate_message)`
- raises `StreamlitAPIException` on invalid Python-side shape
- deliberately does **not** compile or validate the regex syntax

### Widget identity decision

Recommended identity behavior:

- Include `validate_regex` in `key_as_main_identity`
- Do **not** include `validate_message` in `key_as_main_identity`

Rationale:

- Regex changes can invalidate the current widget value and should reset identity like `max_chars`.
- Message-only changes only affect presentation and should not reset the widget.

### Docstring notes to add

The new parameter description should say:

- accepts a JS-flavored regex string or `(regex, message)` tuple
- validation runs client-side
- invalid values are not submitted
- empty input bypasses validation

Optional note worth adding in the `key` section:

- changing the validation regex resets the widget even when a key is provided

## Frontend implementation details

### Suggested `TextInput` control flow after the change

Recommended local helpers:

- `compileValidation(...)`
- `getValidationError(value)`
- `tryCommitOutsideForm()`
- `handleSubmitAttemptInForm()`

Suggested behavior split:

- `handleBlur`:
  - outside form -> validate then commit
  - inside form -> commit without validation
- `handleKeyDown`:
  - outside form + Enter -> validate then commit
  - inside form + Enter + allow submit -> call `widgetMgr.submitForm(...)`
  - inside form + Enter + no submit -> preserve current commit-only behavior

### Invalid-regex logging

Use `loglevel` per frontend conventions:

- create `const LOG = getLogger("TextInput")`
- log once when `validate_regex` fails to compile

The UI should still show the developer-facing error even if the console is missed.

### Tooltip content format

Recommended content:

- custom message -> plain text in tooltip
- generic invalid input -> plain text `Invalid input.`
- invalid regex -> plain text `Invalid validate regex: ...`

Do not treat tuple-provided messages as Markdown in this first pass unless product explicitly wants that.

## Key decisions and trade-offs

### Decision: do not expose `Callable` yet

Pros:

- truthful public API
- less backend complexity
- smaller test/docs surface

Cons:

- typing/docs will need a second update when callable validation is implemented

Recommendation:

- Accept this follow-up cost. It is lower risk than publicly advertising an unavailable branch.

### Decision: flat proto fields instead of a nested validation message

Pros:

- simpler codegen and simpler Python/TS access
- enough for the client-regex branch

Cons:

- slightly less “future-framework-like” than a nested message

Recommendation:

- Prefer simplicity now; future server validation does not need to reuse the same wire representation.

### Decision: form-submit validators in `WidgetStateManager`

Pros:

- precise submit boundary
- covers button click and Enter-to-submit uniformly
- reusable for future widgets

Cons:

- adds a small new registry to widget manager

Recommendation:

- Worth it. This is cleaner than trying to coordinate validation from `FormSubmitButton`, `useSubmitFormViaEnterKey`, or DOM blur timing.

### Decision: keep `None` semantics stable in this PR

Important nuance:

- Current `st.text_input(value=None)` behavior eventually returns `""` when the user manually clears and commits, as covered by `e2e_playwright/st_text_input_test.py:253-272`.
- The new validation logic should bypass both `null` empty-state and `""`, but it should **not** try to redefine backend `None` vs `""` semantics in this PR.

Recommendation:

- Treat the spec’s “None reset is allowed” requirement as “validation must not block empty-state / reset scenarios”.
- If product wants manual clear to round-trip back to Python as `None`, that should be a separate widget-state/serde change.

## Implementation steps in order

1. Update `TextInput.proto` with `validate_regex` and `validate_message`; regenerate protobuf outputs with `make protobuf`.
2. Update `text_widgets.py`:
   - add the `validate` parameter
   - parse / normalize it
   - marshal it to proto
   - add docstring docs
   - include `validate_regex` in widget identity inputs
3. Add backend tests in `lib/tests/streamlit/elements/text_input_test.py`.
4. Update typing tests in `lib/tests/streamlit/typing/text_input_types.py`.
5. Add the frontend regex helper (`TextInput/validation.ts`).
6. Update `WidgetStateManager.ts` with per-form submit validator registration + blocking.
7. Update `TextInput.tsx`:
   - compile regex
   - log invalid regex
   - add local validation state
   - add error UI
   - replace generic Enter handling with widget-specific logic
   - register/unregister form-submit validator when validation is configured
8. Update `TextInput` styles for error state.
9. Add frontend unit tests in `TextInput.test.tsx`.
10. Extend `e2e_playwright/st_text_input.py` with validation scenarios and update counts.
11. Add targeted E2E tests in `st_text_input_test.py`.
12. Run focused backend/frontend/E2E checks during implementation.

## Test strategy

### Python unit tests (`lib/tests/streamlit/elements/text_input_test.py`)

Add tests for:

- `validate=None` -> proto fields absent
- `validate="^[a-z]+$"` -> `validate_regex` set, message absent
- `validate=("^[a-z]+$", "Lowercase only")` -> both proto fields set
- invalid Python shapes raise `StreamlitAPIException`:
  - `validate=("only-one-item",)`
  - `validate=(1, "msg")`
  - `validate=("regex", 1)`
  - `validate=["regex", "msg"]`
- changing regex changes widget identity / reset behavior
- changing only custom message does **not** need to reset widget identity if the chosen implementation excludes it from main identity

### Typing tests (`lib/tests/streamlit/typing/text_input_types.py`)

Add assertions for:

- `assert_type(text_input("Label", validate="^[a-z]+$"), str)`
- `assert_type(text_input("Label", value=None, validate="^[a-z]+$"), str | None)`
- `assert_type(text_input("Label", validate=("^[a-z]+$", "msg")), str)`
- `assert_type(text_input("Label", value=None, validate=("^[a-z]+$", "msg")), str | None)`

Do **not** add callable typing in this PR.

### Frontend unit tests (`frontend/lib/src/components/widgets/TextInput/TextInput.test.tsx`)

Add tests for non-form behavior:

- does not show validation error on initial render for a valid regex
- blur with invalid value shows error UI and does not call `setStringValue(... fromUi=true)`
- Enter with invalid value shows error UI and does not call `setStringValue(... fromUi=true)`
- blur/Enter with valid value clears error and commits normally
- typing after an invalid attempt clears the user-validation error
- empty string bypasses validation and commits
- invalid regex shows visible error immediately
- invalid regex logs to frontend logger / console
- custom message tuple shows the provided message

Add tests for form behavior:

- blur inside form does not show validation error
- submit button path blocks `submitForm` send when current value is invalid
- Enter-to-submit path blocks `submitForm` send when current value is invalid
- valid dirty value is synchronously written to form state during submit validation and then submitted
- typing after a blocked form submit clears the field error
- form clear resets both value and validation error state

Add one or two tests at the `WidgetStateManager` level if the validator registry is added there:

- `submitForm()` aborts when any validator returns false
- `submitForm()` proceeds when validators pass

### E2E tests (`e2e_playwright/st_text_input.py` + `st_text_input_test.py`)

Add a few high-signal scenarios rather than many micro-tests:

1. **Outside form, generic regex**
   - type invalid value
   - press Enter or blur
   - assert error icon/tooltip appears
   - assert displayed backend value / rerun counter did not change
   - type valid value
   - submit again
   - assert value updates and rerun occurs

2. **Outside form, custom message**
   - invalid input shows the exact custom tooltip text

3. **Invalid regex**
   - widget shows visible error immediately
   - no silent success path
   - preferably verify console logging in frontend unit tests, not E2E

4. **Inside form**
   - type invalid value
   - click submit
   - assert form does not rerun / backend markdown does not change
   - assert field shows error
   - fix value
   - click submit
   - assert exactly one successful rerun and updated backend output

5. **Empty-string / reset path**
   - clear the field and submit
   - assert no validation error appears

Keep these in the existing `st_text_input` fixture rather than splitting into a new E2E app unless that file becomes unwieldy.

## Risks / open questions to settle before coding

1. **Generic error message string**
   - Recommendation: reuse `"Invalid input."` for consistency with `TextColumn` / `LinkColumn`.
   - If product wants a more descriptive default, settle it before snapshot/E2E work.

2. **Whether blur inside forms should still commit dirty values**
   - Recommendation: keep current behavior and only move validation to submit-time.
   - This minimizes behavioral drift outside the requested validation change.

3. **Whether custom error messages should allow Markdown**
   - Recommendation: no, use plain text for now.
   - This keeps validation messages simple and avoids opening a formatting question in the same PR.

4. **Manual clear back to `None`**
   - Recommendation: do not reinterpret current text-input empty-string semantics in this PR.
   - Only guarantee that empty-state / cleared values bypass validation.

## Final recommendation

Implement this as a focused cross-layer change:

- backend normalizes and transports regex + optional message,
- frontend owns regex compilation and validation UI,
- `WidgetStateManager.submitForm()` gains a small validator registry so form submission can be blocked cleanly.

That delivers the requested client-side behavior without prematurely exposing the callable server-validation API, and it leaves a clean follow-up path for backend validation later.
