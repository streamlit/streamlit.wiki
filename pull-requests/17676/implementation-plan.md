# Implementation plan: `required` on `st.selectbox`

Branch: `feature/selectbox-required` (based on `ee8fd5867a`, text_area `required` just merged).
Spec: `specs/2026-08-18-required-widgets/product-spec.md`. This is the last Wave 1 widget.

Reference diffs: PRs #16956, #17420, and #17565 (text_input, time_input,
datetime_input). Text_area is `git show ee8fd5867a`.

---

## 1. Requirements for selectbox (from the spec)

| Topic | Requirement |
| --- | --- |
| API | Keyword-only `required: bool = False`, placed right after `disabled` (same position as text_area/time_input). |
| Empty | Only `None` (`index=None`) is empty. A selected option, including a typed new option with `accept_new_options=True`, is non-empty. |
| Defaults | `required=True` does **not** change defaults. `st.selectbox(opts, required=True)` still starts on option 0. Use `index=None` to get an empty required selectbox. |
| Enforcement style | **Selection widget**: once a value is picked, it cannot go back to empty. Hide the clear **X** and block the keyboard clear (Escape) when `required=True`. Replacing the selection with another option is still allowed. |
| Starts empty, inside a form | Submit is gated (no rerun, no `clear_on_submit`). Every failing field shows `This field is required.` |
| Starts empty, outside a form | Only the label marker plus "cannot clear after the first choice". No error chrome ever (there is no empty-commit path left). `if country:` stays necessary. |
| Error chrome | Reuse the invalid-input chrome: red border + red background, error icon with error tooltip, visually hidden `role="alert"` linked by `aria-describedby`, `aria-invalid="true"` while shown. |
| Chrome lifetime | Show the error only while `required` **and** still empty. Clear it on selection, on a keyed `required` True->False toggle, and on a `session_state` fill. It must not come back when `required` turns on again. |
| Label marker | `(required)` when the label is visible, including an empty label string. Omitted for hidden or collapsed labels. |
| ARIA | `aria-required="true"` whenever `required` (combobox role honors it, so no accessible-name fallback is needed). |
| Identity | `required` is hashed for unkeyed widgets. It is **not** on `key_as_main_identity` (keyed value survives a toggle). |
| Types | No narrowing: `index=None, required=True` stays `T \| None`. |
| `disabled=True` | Do not raise. The validator still runs (same as `validate` / other required widgets). |
| Outside form | Do not raise. |
| `on_change="ignore"` | Composes. No empty commit exists, so nothing can overwrite an ignore-buffered value. |
| `bind="query-params"` | A blocked empty commit must not write `?key=` to the URL. That holds because no empty commit happens. |
| Client-side only | AppTest and tampered clients can still set `None`. The docstring note says so. |
| Metrics | Already covered: `gather_metrics` records bool kwargs as `val:True` (`_get_arg_metadata` in `runtime/metrics_util.py`). No extra code is needed (no prior PR added any). |

---

## 2. Existing patterns (with file paths and snippets)

### 2.1 Proto field (other widgets)

`proto/streamlit/proto/TimeInput.proto`:
```proto
  bool ignore_rerun = 13;
  // If true, empty (None) values cannot be committed (client-side).
  bool required = 14;
```
`Selectbox.proto` currently ends at `bool ignore_rerun = 16; // Next: 17`.

### 2.2 Python plumbing + ID (time_input, `lib/streamlit/elements/widgets/time_widgets.py`)

```python
element_id = compute_and_register_element_id(
    "time_input",
    user_key=key,
    # `required` is hashed only for unkeyed widgets: toggling it cannot
    # make a stored time illegal. `step` stays in the keyed identity
    # because it changes which fields the widget edits.
    key_as_main_identity={"step"},
    ...,
    width=width,
    required=required,
)
...
time_input_proto.required = required
...
register_widget(..., clearable=(parsed_time is None))       # URL semantics: unchanged by required
...
agent_props=agent_spec.element(
    "time_input", ...,
    # No initial time, and not required: a later value can be cleared.
    clearable=parsed_time is None and not required,
    ...,
    disabled=disabled,
    required=required,
    ...
)
```
text_area adds this comment on the agent prop:
```python
# `required` is checked by the browser, not by this interface,
# so a client has to send values that pass it.
required=required,
```
`agent_spec_coverage_test.py` fails unless every signature parameter is reported or listed
in `_OMITTED`. Reporting `required=required` is the established choice.

### 2.3 Docstring (number_input / time_input wording, adapted)

```
required : bool
    An optional boolean that requires a non-empty value if set to
    ``True``. The default is ``False``. If this is ``True``, empty
    values (``None``) cannot be submitted.

    Outside a form, clearing the field does not rerun the app, and
    the last committed value is kept. Inside a form, submission is
    blocked until the field has a value. The widget still returns
    its default value until the user provides input.

    ``required=True`` does not change the widget's default. A
    time input still starts at the current time unless you pass
    ``value=None``. Use ``value=None`` together with
    ``required=True`` for an empty required field.

    .. note::
       This check runs in the user's browser and can be bypassed.
       If requiredness is security-relevant, you must also check the
       value on the server (in your app code) after it is submitted.
```

### 2.4 Frontend: shared required helpers

`frontend/lib/src/components/widgets/BaseWidget/requiredField.ts`:
```ts
export const REQUIRED_FIELD_MESSAGE = "This field is required."
export function requiredFieldError(required: boolean, hasRequiredError: boolean, isEmpty: boolean): string | null
```
Callers keep a `hasRequiredError` state flag and clear it during render once the helper
returns `null`. That is how chrome disappears on fill or on `required` off, and why it does
not come back:
```ts
const requiredError = requiredFieldError(element.required, hasRequiredError, isEmpty)
if (hasRequiredError && requiredError === null) {
  setHasRequiredError(false)
}
```

### 2.5 Form submit validator (TextArea, the simplest version)

`frontend/lib/src/components/widgets/TextArea/TextArea.tsx`:
```ts
const formSubmitValidatorRef = useRef(validateBeforeCommit)
formSubmitValidatorRef.current = validateBeforeCommit

useEffect(() => {
  if (!inForm || !element.required) {
    return undefined
  }
  const validator = (): boolean => formSubmitValidatorRef.current()
  widgetMgr.addFormSubmitValidator(formId, element.id, validator)
  return () => {
    widgetMgr.removeFormSubmitValidator(formId, element.id)
  }
}, [element.id, element.required, formId, inForm, widgetMgr])
```
`WidgetStateManager.submitForm` (`frontend/lib/src/WidgetStateManager.ts`) runs **every**
validator without short-circuiting, aborts if any returns `false`, and then never reaches
`formCleared.emit()`. So a failed submit has no rerun and no `clear_on_submit` for free.
Enter-to-submit from other widgets in the form goes through the same `submitForm`.

### 2.6 Label marker

`frontend/lib/src/components/widgets/BaseWidget/WidgetLabel.tsx` already supports
`required?: boolean`. It renders `StyledRequiredMarker` (`data-testid="stWidgetLabelRequired"`,
`aria-hidden`) only when the label is visible. The shared selectbox only has to pass it.

### 2.7 Error chrome components

- Icon + tooltip (TextArea / TextInput):
  ```tsx
  <StyledErrorIcon data-testid="stTextAreaErrorIcon">
    <Tooltip content={requiredError} placement={Placement.TOP_RIGHT} error>
      <Icon content={ErrorOutline} size="base" />
    </Tooltip>
  </StyledErrorIcon>
  ```
  `Tooltip` with `error` gives `data-testid="stTooltipErrorHoverTarget"`. It portals through
  `FloatingPortal id={FLOATING_OVERLAY_PORTAL_ID}` and uses no RAC `Button`/`Popover`, so it
  does not consume the ComboBox's `ButtonContext`/`PopoverContext`. It is safe to place
  inside the RAC `Group`.
- Hidden alert (TextArea):
  ```tsx
  <StyledVisuallyHidden id={errorId} role="alert">{requiredError}</StyledVisuallyHidden>
  // TextArea/styled-components.ts:
  export const StyledVisuallyHidden = styled.span(VISUALLY_HIDDEN_STYLES) // ~lib/theme/consts
  ```
- Red field (TextInput `StyledInputRoot`, TimeInput `[data-has-error]`):
  `borderColor: theme.colors.redTextColor`, `backgroundColor: theme.colors.redBackgroundColor`.
  The error border also wins while focused.
- ARIA with React Aria fields (TimeInput / NumberInput): `validationBehavior="aria"`,
  `isInvalid={!!displayedError}`, `isRequired={element.required}`. `"aria"` keeps RAC out of
  native constraint validation.

### 2.8 Clear-button hiding pattern

NumberInput: `const clearable = isNullOrUndefined(element.default) && !disabled && !element.required`.
TimeInput: `const showClearButton = allowEmptyDisplay && !element.required`.
DateTimeInput: `const clearable = allowEmptyCommit && !element.required`.
In all three, the query-param binding `clearable` stays based on the default only
(`!element.default` / `isNullOrUndefined(element.default)`).

### 2.9 Blocked commits outside forms (clearable widgets)

Typed widgets keep a `dirty` empty display, show the error, and skip `setValueWithSource`.
Selectbox does **not** need this machinery. See 2.10: after we hide X and Escape, the
shared ComboBox has no path left that commits `null`.

### 2.10 Shared ComboBox: every path that can commit `null`

The shared component is `frontend/lib/src/components/shared/Dropdown/Selectbox.tsx`. It is
React Aria `ComboBox` (not BaseWeb), so there is no `backspaceRemoves`.

| Path | Commits `null`? |
| --- | --- |
| `handleClearValue` (X button, rendered `clearable && !isNullOrUndefined(value)`) | Yes, gated by `clearable` |
| Escape when not filtering: `if (clearable && !isNullOrUndefined(valueRef.current)) commitSelection(null)` | Yes, gated by `clearable` |
| `handleSelectionChange(null)` (RAC fires it when the text stops matching, or `commitCustomValue` on blur/Escape with `allowsCustomValue`) | No. It only reverts display text and never calls `commitSelection(null)`. It also bails when the dropdown is closed. |
| Backspace / select-all + delete, then blur | No. `handleBlur` restores the committed label. The existing test `does not call onChange when the user deletes characters` covers this. |
| Enter with an empty input | Commits the first option, or nothing when there are no options. Never `null`. The creatable row needs a non-empty `inputValue`. |

**Conclusion:** passing `clearable=false` when `required` blocks every UI path to empty.
`required` needs no shared-component changes to the commit logic, only the chrome.

Who uses the shared component: only `widgets/Selectbox/Selectbox.tsx`. It is also exported
as `UISelectbox` from `frontend/lib/src/index.ts` (public lib entry), so every new prop must
be optional and a no-op by default.

RAC facts, verified against the `react-aria-components` `ComboBox.tsx` source:
- `validationBehavior` defaults to `'native'`. We must pass `"aria"`.
- The ComboBox provides `GroupContext` with `isInvalid: validation.isInvalid`. The RAC
  `Group` (our `StyledGroup`) therefore gets `data-invalid` when `isInvalid` is set. We can
  style the red field with `"&[data-invalid]"`, like the existing `"&[data-focus-within]"`.
- `isRequired` + `"aria"` gives the input `aria-required="true"`. `isInvalid` gives it
  `aria-invalid="true"`. `aria-describedby` on `ComboBox` is merged into the input's
  `aria-describedby` by `useTextField`/`useField`. Verify all three in unit tests. The
  fallback is to pass `aria-*` directly on `StyledInput` (RAC `Input` merges its own props
  over the context props).

### 2.11 How prior PRs handled `hasRequiredError` storage

The flag lives in a widget-level `useState(false)`. It is set to `true` by the submit
validator (and, for typed widgets, by a blocked commit) and cleared during render via
`requiredFieldError(...) === null`. The keyed widget keeps its instance when `required`
toggles, so the during-render clear is what drops a stale flag. TimeInput also resets it in
`onFormCleared`, which selectbox does not need: a cleared form only follows a successful
submit, and every validator passed then.

---

## 3. Files to modify

### Proto
- `proto/streamlit/proto/Selectbox.proto`: add `bool required = 17;` and `// Next: 18`.
  Regenerate with `make protobuf`.

### Backend
- `lib/streamlit/elements/widgets/selectbox.py`
  - Add `required: bool = False` after `disabled` in all **7 overloads**, the public
    `selectbox`, the `_selectbox` signature, and the `self._selectbox(...)` call.
  - Docstring `required : bool` entry after `disabled` (text in step 3 below).
  - `compute_and_register_element_id(..., required=required)`. Extend the existing
    `key_as_main_identity={"accept_new_options"}` comment to say `required` is hashed only
    for unkeyed widgets.
  - `selectbox_proto.required = required`.
  - `register_widget(... clearable=(index is None))`: **unchanged**.
  - `agent_spec.element(...)`: change to `clearable=index is None and not required` (update
    the comment) and add `required=required` with the text_area comment.

### Frontend
- `frontend/lib/src/components/widgets/Selectbox/Selectbox.tsx`: the validation owner
  (`hasRequiredError`, validator registration, `clearable && !required`). It passes
  `required` + `error` down.
- `frontend/lib/src/components/shared/Dropdown/Selectbox.tsx`: new optional props
  `required?: boolean` and `error?: string | null`. Renders the marker, ARIA, icon + tooltip
  and the hidden alert.
- `frontend/lib/src/components/shared/Dropdown/Selectbox.styled.ts`: `"&[data-invalid]"` on
  `StyledGroup`, new `StyledErrorIcon` and `StyledVisuallyHidden`.

### Tests
- `lib/tests/streamlit/elements/selectbox_test.py`
- `lib/tests/streamlit/typing/selectbox_types.py`
- `lib/tests/streamlit/runtime/agent/snapshot_test.py` (`clearable` drops for required).
- `frontend/lib/src/components/widgets/Selectbox/Selectbox.test.tsx`
- `frontend/lib/src/components/shared/Dropdown/Selectbox.test.tsx`
- `e2e_playwright/st_selectbox.py`, `e2e_playwright/st_selectbox_test.py`
- New snapshots (generated by CI via the `update-snapshots` label; never hand-made):
  `e2e_playwright/__snapshots__/linux/st_selectbox_test/st_selectbox-required_marker[{light,dark}_theme-{chromium,firefox,webkit}].png`
  and `st_selectbox-required_error[...]` (12 files).

### Embedded skill docs (prior PRs touched these two)
- `lib/streamlit/.agents/skills/developing-with-streamlit/references/session-state.md`
  line 85: add `st.selectbox` to the `required (...)` list.
- `lib/streamlit/.agents/skills/developing-with-streamlit/references/performance.md`
  "Client-side validation" section: add `st.selectbox`: `required` (merge into an existing
  bullet if possible; the file is at **497/500** lines). Extend the "`required=True` does
  not change the default" bullet: `st.selectbox` still starts on its first option, so pass
  `index=None` for an empty required selectbox.

### No change needed (checked)
- AppTest (`lib/streamlit/testing/v1/element_tree.py`): `Element.__getattr__` falls through
  to the proto, so `at.selectbox[0].required` works. Prior PRs only added an AppTest test.
- `e2e_playwright/shared/app_utils.py`: `get_selectbox`, `select_selectbox_option`, and
  `get_element_by_key` are enough.
- Metrics: generic kwarg telemetry.
- `useBasicWidgetState` / `WidgetStateManager`: no API changes.
- Shared commit logic in `shared/Dropdown/Selectbox.tsx` (see 2.10).

---

## 4. Implementation steps (in order)

1. **Proto.** Add the field in `Selectbox.proto`:
   ```proto
     bool ignore_rerun = 16;

     // If true, an empty selection (None) cannot be committed or submitted
     // (client-side).
     bool required = 17;
     // Next: 18
   ```
   Then run `make protobuf`. Per memory: use mise node 24 and grpcio-tools protoc if the
   default toolchain fails.

2. **Python `selectbox.py`.**
   - Signatures (7 overloads + impl + `_selectbox`): `disabled: bool = False,` then
     `required: bool = False,`.
   - ID: add `required=required` to `compute_and_register_element_id`. Comment:
     ```python
     # Treat the provided key as the main identity. Only include
     # accept_new_options in the identity computation because it can
     # invalidate the current selection and is complex to support.
     # `required` is hashed only for unkeyed widgets: toggling it cannot
     # make a stored selection illegal.
     key_as_main_identity={"accept_new_options"},
     ```
   - `selectbox_proto.required = required` (next to `disabled`).
   - Agent props:
     ```python
     # No initial selection, and not required: a later choice can be
     # cleared back to the placeholder. `index` itself is only the
     # starting value.
     clearable=index is None and not required,
     ...
     disabled=disabled,
     # `required` is checked by the browser, not by this interface,
     # so a client has to send values that pass it.
     required=required,
     ```
   Formatter hook warning (memory): ruff strips unused imports. No new imports are needed here.

3. **Docstring** (after `disabled`):
   ```
   required : bool
       An optional boolean that requires a selection if set to
       ``True``. The default is ``False``. If this is ``True``, an
       empty selection (``None``) cannot be submitted.

       After the user selects an option, the selection can't be
       cleared, but the user can still choose a different option.
       Inside a form, submission is blocked until the user selects an
       option. The widget still returns its default value until the
       user selects an option.

       ``required=True`` does not change the widget's default. A
       selectbox still starts on its first option unless you pass
       ``index=None``. Use ``index=None`` together with
       ``required=True`` for an empty required selectbox.

       .. note::
          This check runs in the user's browser and can be bypassed.
          If requiredness is security-relevant, you must also check the
          value on the server (in your app code) after it is submitted.
   ```
   Do not mention `on_change="ignore"` composition (spec checklist). The existing `on_change`
   and `bind` bullets that mention "clearing the value" stay correct for non-required
   selectboxes.

4. **Shared `Dropdown/Selectbox.styled.ts`.**
   ```ts
   export const StyledGroup = styled(Group)(({ theme }) => ({
     ...,
     "&[data-focus-within]": { borderColor: getBorderColor(theme.colors, true) },
     // React Aria sets data-invalid from the ComboBox's isInvalid. Declared after
     // focus-within so the error border also shows while focused, as in st.text_input.
     "&[data-invalid]": {
       borderColor: theme.colors.redTextColor,
       backgroundColor: theme.colors.redBackgroundColor,
     },
   }))

   /** Error icon between the input and the trailing clear/open buttons. */
   export const StyledErrorIcon = styled.div(({ theme }) => ({
     display: "flex",
     alignItems: "center",
     flexShrink: 0,
     paddingLeft: theme.spacing.twoXS,
     color: theme.colors.redTextColor,
   }))

   export const StyledVisuallyHidden = styled.span(VISUALLY_HIDDEN_STYLES)
   ```
   Tune the padding against the snapshot. The chevron button already has `paddingLeft: twoXS`.

5. **Shared `Dropdown/Selectbox.tsx`** (opt-in, presentational).
   - Props:
     ```ts
     /** Shows the `(required)` label marker and sets `aria-required`. */
     required?: boolean
     /** Validation message. When set, shows the invalid chrome and announces it. */
     error?: string | null
     ```
   - `const errorId = \`${useId()}-error\``. Then `const hasError = Boolean(error)`.
   - `<WidgetLabel ... required={required}>`.
   - `<ComboBox ... isRequired={required} isInvalid={hasError} validationBehavior="aria" aria-describedby={hasError ? errorId : undefined}>`.
     Add a comment: `"aria"` keeps React Aria out of native constraint validation, because
     Streamlit owns the required state.
   - Inside `StyledGroup`, after `StyledInput` and before the clear button:
     ```tsx
     {hasError && (
       <StyledErrorIcon data-testid="stSelectboxErrorIcon">
         <Tooltip content={error} placement={Placement.TOP_RIGHT} error>
           <Icon content={ErrorOutline} size="base" />
         </Tooltip>
       </StyledErrorIcon>
     )}
     ```
   - After `</I18nProvider>`, inside `stSelectbox`:
     ```tsx
     {hasError && (
       // The tooltip trigger isn't focusable, so expose the message to assistive tech via
       // a visually hidden alert linked by aria-describedby.
       <StyledVisuallyHidden id={errorId} role="alert">{error}</StyledVisuallyHidden>
     )}
     ```
   - Imports: `ErrorOutline` from `@emotion-icons/material-outlined` (already imports
     `KeyboardArrowDown` from there), `Icon`, `Tooltip, { Placement }`, `useId`.
   - Update the `handleInputKeyDownCapture` JSDoc ("On Escape when not filtering and
     clearable...") only if wording needs it. The logic is unchanged.

6. **Widget `widgets/Selectbox/Selectbox.tsx`.**
   ```ts
   /**
    * Set by a failed form submit while the selectbox is required and empty. The
    * displayed error is derived from this flag, the current `required` flag, and the
    * current value.
    */
   const [hasRequiredError, setHasRequiredError] = useState(false)
   const requiredError = requiredFieldError(
     element.required, hasRequiredError, isNullOrUndefined(value)
   )
   // Drop the flag once the error is hidden (a selection, a session_state write,
   // or `required` turned off), so it cannot reappear when `required` turns back on.
   if (hasRequiredError && requiredError === null) {
     setHasRequiredError(false)
   }

   const inForm = isInForm({ formId: element.formId })
   // Reads the latest render's value: a submit always runs in a later event than the
   // selection that staged the value.
   const formSubmitValidatorRef = useRef<() => boolean>(() => true)
   formSubmitValidatorRef.current = () => {
     if (element.required && isNullOrUndefined(value)) {
       setHasRequiredError(true)
       return false
     }
     return true
   }
   useEffect(() => {
     if (!inForm || !element.required) return undefined
     const validator = (): boolean => formSubmitValidatorRef.current()
     widgetMgr.addFormSubmitValidator(element.formId, element.id, validator)
     return () => widgetMgr.removeFormSubmitValidator(element.formId, element.id)
   }, [element.id, element.formId, element.required, inForm, widgetMgr])

   // Only an empty default can be cleared back to. A required selectbox cannot return
   // to empty: no clear button and no Escape-to-clear.
   const clearable = isNullOrUndefined(element.default) && !disabled && !element.required
   ...
   <UISelectbox ... clearable={clearable} required={element.required} error={requiredError} />
   ```
   Keep `queryParamBinding.clearable: isNullOrUndefined(element.default)` **unchanged**,
   with a short comment that `required` does not change URL semantics: `?key=` still means
   the empty default.

7. **Python unit tests, typing tests, agent snapshot test** (section 6).

8. **Frontend unit tests** (section 6). Run
   `cd frontend && yarn test lib/src/components/widgets/Selectbox lib/src/components/shared/Dropdown`.

9. **E2E app + tests** (section 6). Run `make frontend-fast`, then
   `make run-e2e-test e2e_playwright/st_selectbox_test.py`. Missing snapshots are expected
   locally. Add the `update-snapshots` label on the PR.

10. **Skill docs** (`session-state.md`, `performance.md`).

11. `make check` (format, lint, mypy + ty, changed-file unit tests). Before pushing,
    merge `origin/develop` first (memory: CI lints the PR merged with develop).

---

## 5. Key decisions and trade-offs

1. **Validation state lives in the widget, chrome lives in the shared component.** The
   widget owns `hasRequiredError` and the form validator. The shared `UISelectbox` gets two
   optional, presentational props (`required`, `error`). This keeps the public `UISelectbox`
   export backwards compatible (no props means no chrome, no `aria-required`, no
   `aria-invalid`). It also leaves the error prop generic for multiselect/radio later.

2. **Blocking "return to empty" = `clearable=false`.** Only the X button and the
   Escape-clear branch can commit `null` (2.10). Both are gated by `clearable`, so the widget
   passes `clearable = default is None && !disabled && !required`. There are no new key
   handlers and no `backspaceRemoves` equivalent. Backspace or select-all + delete only edits
   the filter text, and blur restores the committed label. The spec's "keyboard emptying
   stays" exception is for typed widgets only.

3. **No error outside forms.** No empty commit exists, so there is nothing to block and no
   reason to paint an error. Outside a form, `required` is the marker, ARIA, and "cannot
   clear". The validator only registers when `inForm && required` (TextArea pattern).

4. **Error icon placement.** Inside the RAC `Group` row, between the input and the trailing
   buttons: `[input][error icon][X (never shown when required)][chevron]`. This matches
   NumberInput (icon before +/-) and TimeInput (icon before clear). It keeps the chevron in
   place and avoids moving the error onto the label. Red border + background via
   `StyledGroup[data-invalid]`, which RAC sets from `ComboBox isInvalid`. Exact padding is
   finalized against snapshots or design (spec allows it).

5. **Error clears on selection only, not while filtering.** Typing in the filter does not
   change the value. The spec ties the chrome to "still empty", so the error stays until a
   value is committed or filled programmatically. TextArea hides its error while editing, but
   there the edit *is* the value.

6. **`accept_new_options=True`.**
   - Typing then deleting all text then blur: no commit. RAC's `commitCustomValue` calls
     `setSelectedKey(null)`, which is a no-op or is ignored by `handleSelectionChange`, and
     `handleBlur` restores the label.
   - Escape with a custom committed value (`localSelectedKey === null`): RAC `revert()` ->
     `commitCustomValue` does not reach `onChange(null)`. Our clearable branch is off.
     Add a unit test.
   - Whitespace-only new options (`"   "`) are **not** treated as empty. The spec defines
     selectbox emptiness as `None` only. Flag this as an open question in the PR (text
     widgets strip whitespace).

7. **Query params.**
   - Frontend `queryParamBinding.clearable` stays `isNullOrUndefined(element.default)`. It
     only decides `?key=` vs. removing the param when the value is `null`. Required
     selectboxes never commit `null` from the UI, and a form clear resets to the default,
     which removes the param.
   - Backend `register_widget(clearable=(index is None))` is unchanged (same as
     number/time/date/datetime). `?key=` on page load still seeds the empty default; that is
     the initial state, not a user commit.
   - The agent `clearable` becomes `index is None and not required`, so the agent API refuses
     `null` for a required selectbox (same as the other required widgets).

8. **`disabled=True` / no options.** The validator does not skip disabled widgets (spec,
   matches TextArea/TimeInput). `st.selectbox("x", [], required=True)` in a form is the same
   class of "can never submit" trap as `disabled + empty + required`. The spec puts the
   warning and docs callout out of scope for Wave 1, so we do not raise or warn. Mention it in
   the PR as a follow-up.

9. **Programmatic writes.** `session_state[key] = None` is allowed and shows no error until
   the next submit. A `session_state` fill clears a leftover form error (derived from the
   value). A programmatic `None` after that does not bring it back, because the flag was
   dropped. A programmatic `None` written while the error is still showing keeps the error,
   since the field is still empty after a failed submit. This is acceptable and needs no
   special case.

10. **Identity.** Hash `required` for unkeyed widgets. Keep `key_as_main_identity` as
    `{"accept_new_options"}`. Adding a new hashed kwarg changes unkeyed selectbox IDs once
    on upgrade; every prior required PR accepted the same.

11. **`validationBehavior="aria"` always on the ComboBox.** It is a no-op for non-required
    selectboxes (no constraints) and prevents RAC native `required` validation from marking
    the field invalid on blur.

---

## 6. Test strategy

### 6.1 Python unit tests (`lib/tests/streamlit/elements/selectbox_test.py`)

Use the existing `SelectboxTest(DeltaGeneratorTestCase)` with `parameterized.expand`
(time_input / text_area style):
- `test_just_label`: add `assert not c.required`.
- `test_required_sets_proto_field` (True/False).
- `test_required_changes_widget_id_only_without_key`, parameterized
  `("unkeyed", None, False)` and `("keyed", "selectbox_key", True)`, patching
  `streamlit.elements.lib.utils._register_element_id`.
- `test_stable_id_with_key`: add `required=False` to the first call and `required=True` to
  the second (non-allowlisted change keeps the ID).
- `test_disabled_required_does_not_raise` (`index=None, disabled=True, required=True`:
  disabled, required, no `default` field).
- `test_required_true_keeps_default_index` (`required=True`: `c.default == 0`, `HasField("default")`).
- `test_index_none_required_has_no_default`.
- `test_required_inside_form_does_not_raise` (optional; or assert `form_id` in the above).
- `SelectboxOnChangeModeTest.test_on_change_ignore_composes_with_required`: both
  `ignore_rerun` and `required` are set.
- `SelectboxBindQueryParamsTest.test_bind_with_index_none_and_required`: the query key is
  set, there is no default, and `required` is set.
- Module-level AppTest test `test_selectbox_required_is_exposed_in_app_test`:
  `at.selectbox[0].required is True`, value `None`, `set_value("m")` then `set_value(None)`
  still works (client-side only).

Agent snapshot (`lib/tests/streamlit/runtime/agent/snapshot_test.py`,
`test_clearable_records_an_empty_default_the_value_hides`): add
`st.selectbox("Needed city", ["Paris"], index=None, required=True, key="needed_city")`
and assert `"clearable" not in _one_keyed(snapshot.document, "selectbox", "needed_city")`.
Also run `lib/tests/streamlit/elements/lib/agent_spec_coverage_test.py`.

Commands:
`uv run pytest lib/tests/streamlit/elements/selectbox_test.py lib/tests/streamlit/runtime/agent/snapshot_test.py lib/tests/streamlit/elements/lib/agent_spec_coverage_test.py`

### 6.2 Typing tests (`lib/tests/streamlit/typing/selectbox_types.py`)

The return type does not narrow:
```python
# Check required parameter; it does not narrow the return type.
assert_type(selectbox("foo", [1, 2, 3], required=True), int)
assert_type(selectbox("foo", [1, 2, 3], required=False), int)
assert_type(selectbox("foo", [1, 2, 3], index=None, required=True), int | None)
assert_type(selectbox("foo", ["a", "b"], index=None, accept_new_options=True, required=True), str | None)
assert_type(selectbox("foo", [1, 2, 3], index=None, required=True, on_change="ignore"), int | None)
assert_type(selectbox("foo", [1, 2, 3], disabled=True, required=True), int)
dynamic_required: bool = True  # annotated as bool, so not a Literal
assert_type(selectbox("foo", [1, 2, 3], index=None, required=dynamic_required), int | None)
```
Also add `required=True` to the "Common parameters combined" call. Checked by
`make python-types` (mypy + ty).

### 6.3 Frontend unit tests

**Shared** `frontend/lib/src/components/shared/Dropdown/Selectbox.test.tsx` (props-level, opt-in contract):
- Without `required`/`error`: no `aria-required`, no `aria-invalid`, no `aria-describedby`,
  no `alert`, no `stSelectboxErrorIcon`, `group` has no `data-invalid` (guards `UISelectbox`
  consumers).
- `required`: `stWidgetLabelRequired` visible and combobox `aria-required="true"`.
  `it.each` over hidden/collapsed: no marker, `aria-required` kept.
- `error="This field is required."`: error icon visible, `alert` has the text,
  `aria-invalid="true"`, `aria-describedby` equals the alert id, and `getByRole("group")`
  has `data-invalid`.
- `clearable=false` + committed value + Escape: `onChange` not called (counterpart to the
  existing "Escape without a typed query still clears a clearable committed value").
- `acceptNewOptions` + `clearable=false` + custom committed value ("purple" not in options):
  Escape, and clear text + blur, never call `onChange(null)`, and the input shows "purple"
  again.

**Widget** `frontend/lib/src/components/widgets/Selectbox/Selectbox.test.tsx`: new
`describe("Selectbox required")` with `createWidgetMgr()` and
`expectRequiredError` / `expectNoRequiredError` helpers as in `TextArea.test.tsx`
(`REQUIRED_FIELD_MESSAGE`):
1. No error on initial render (`default: null, required: true`); `aria-required="true"`;
   marker visible.
2. `aria-required` only when required; no marker when not required.
3. Hides the "Clear value" button for a required empty-default selectbox after picking an
   option. The non-required counterpart still shows it.
4. Escape after picking does not clear: `setStringValue` last called with `"b"`, never `null`.
5. Outside a form, required never registers a validator: spy `addFormSubmitValidator` not called.
6. Form: two required empty selectboxes, `submitForm`: `sendRerunBackMsg` not called, two
   alerts, two `stSelectboxErrorIcon`.
7. Picking an option clears that field's error. The other still blocks. Once both are
   filled, submit sends a rerun.
8. Failed submit does not clear form values (`setFormSubmitBehaviors("form", true)`): the
   filled one keeps `"b"`, has no `aria-invalid`, and the empty one is `aria-invalid`.
9. Successful submit with `clear_on_submit` resets to the placeholder with no error. The
   next submit is gated again and shows the error.
10. `required: false` does not gate a form submit.
11. Required True -> False rerender clears a leftover error. True again does not resurrect it.
12. `session_state` fill (`setValue: true, rawValue: "b"`) clears a leftover form error. A
    later programmatic `None` (`setValue: true`, no `rawValue`) shows no error.
13. Validator is deregistered on unmount.
14. `ignoreRerun` + required + empty default: pick "b" then Escape: no `setStringValue(null)`,
    `triggerRerun: false` preserved for "b".
15. Query param: `queryParamKey` + required + `default: null` still registers with
    `clearable=true`. Pick then Escape: no null write (`setStringValue` never called with `null`).
16. `disabled` + required + empty in a form: submit still blocked (documents the spec choice).

Commands (from `frontend/`):
`yarn test lib/src/components/widgets/Selectbox/Selectbox.test.tsx lib/src/components/shared/Dropdown/Selectbox.test.tsx`

### 6.4 E2E (`e2e_playwright/st_selectbox.py` + `_test.py`)

App: append after the `on_change="ignore"` section (so the `Runs:` counter exists) and
**before** the sidebar block:
```python
# --- required selectboxes ---
st.markdown("Required selectboxes:")

with st.form("required_selectbox_form", clear_on_submit=True):
    st.selectbox("Required country", ["France", "Germany", "Italy"], index=None,
                 key="required_country", required=True)
    st.selectbox("Required city", ["Paris", "Berlin", "Rome"], index=None,
                 key="required_city", required=True)
    required_form_submitted = st.form_submit_button("Submit required selectbox form")
st.write("required form submitted:", required_form_submitted)
st.write("required country:", st.session_state.get("required_country"))
st.write("required city:", st.session_state.get("required_city"))

required_color = st.selectbox("Required color", ["red", "green", "blue"], index=None,
                              key="required_color", required=True, accept_new_options=True)
st.write("required color:", required_color)

st.selectbox("Required hidden", ["a", "b"], index=None, key="required_hidden_select",
             required=True, label_visibility="hidden")
```
Update `NUM_SELECTBOXES = 31` to `35`.

Tests (one aggregated scenario + one snapshot test, as in text_area/time_input):

- `test_selectbox_required_blocks_empty_form_submits_and_clearing(app)`:
  - Initially: "required form submitted: False", "Runs: 1". No
    `stTooltipErrorHoverTarget` / `stSelectboxErrorIcon`. Combobox
    `aria-required="true"`. `stWidgetLabelRequired` visible.
  - Click submit: both fields show `get_by_role("alert")` "This field is required.", combobox
    `aria-invalid="true"`, still "Runs: 1", "Runs: 2" not visible, submit button still enabled.
  - `select_selectbox_option(app, "Required country", "Germany")`, submit: country alert
    count 0, city alert remains, no rerun.
  - Select a city, submit: `wait_for_app_run`, "required form submitted: True", "required
    country: Germany", "Runs: 2". `clear_on_submit` empties the inputs (`to_have_value("")`).
    No alerts.
  - Standalone `Required color`: no "Clear value" button before selection. Select "green",
    rerun, "required color: green", "Runs: 3", `get_by_role("button", name="Clear value")`
    count 0. Focus input + `Escape`: still "green", "Runs: 3". `fill("")` then blur: input
    back to "green", no rerun. Type "purple" + Enter (new option): "required color: purple",
    "Runs: 4". No alert is ever shown outside the form.
  - Hidden label: no `stWidgetLabelRequired`, combobox `aria-required="true"`.
- `test_selectbox_required_marker_and_error_rendering(themed_app, assert_snapshot)`:
  ```python
  widget = get_element_by_key(themed_app, "required_country")
  expect(widget.get_by_test_id("stWidgetLabelRequired")).to_be_visible()
  assert_snapshot(widget, name="st_selectbox-required_marker")
  themed_app.get_by_role("button", name="Submit required selectbox form", exact=True).click()
  expect(widget.get_by_test_id("stSelectboxErrorIcon")).to_be_visible()
  assert_snapshot(widget, name="st_selectbox-required_error")
  ```
  Focus has moved to the submit button, so there is no focus ring in the error snapshot.
  Do not hover, because a tooltip would make the snapshot unstable.

Run: `make frontend-fast && make run-e2e-test e2e_playwright/st_selectbox_test.py`.
Snapshots come from CI.

### 6.5 Final checks
`make check`, `make frontend-knip` (new exports used), `make python-types`.

---

## 7. Open questions to flag in the PR

- Whitespace-only new options with `accept_new_options=True` count as non-empty (spec: `None` only).
- `options=[]` (no `accept_new_options`) + `required` + form: the disabled control can never
  submit. This is the same out-of-scope trap as `disabled + required + empty`.
- Error icon placement in the selectbox row is a design call (spec defers to Figma).
