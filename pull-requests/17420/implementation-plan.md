# Add `required` to `st.time_input`

Implementation plan only. Scope is **`st.time_input`**. Do not change `date_input`, `datetime_input`, `text_area`, `selectbox`, or other widgets.

Source of truth: `specs/2026-08-18-required-widgets/product-spec.md`. Closest shipped analog is `st.number_input` (empty is `None`, clear button, form submit validators, `on_change="ignore"`). Open PR [#17165](https://github.com/streamlit/streamlit/pull/17165) (`feature/add-required-to-date-input`) is a sibling pattern for `st.date_input` in the same `time_widgets.py`. Do not depend on that unmerged branch. This branch is current `develop` and does not have date-input `required`.

## Feature requirements (time input)

Empty means `None`. `00:00` is a real time, not empty.

`required: bool = False` is keyword-only. Default stays `"now"` (current time). `required=True` does not change that. An empty required field is `value=None` together with `required=True`.

Return type does not narrow. `value=None` still returns `datetime.time | None` until the user provides a time, even when `required=True`. `value="now"` or a concrete time still returns `datetime.time`.

Client-side only. Do not raise outside a form. Do not raise for `disabled=True` + `required=True`. Do not disable `st.form_submit_button`. AppTest and a tampered client can still set `None`. There is no `validate` and no min/max.

| Moment | Empty + `required=True` | Result |
| --- | --- | --- |
| Initial render (`value=None`) | Yes | No error. Return value is `None`. |
| Unedited empty blur / Enter outside a form (`dirty === false`) | Yes | No error, no rerun. |
| Empty UI while editing (Backspace) | Yes | Allowed. Do not paint the error while the user is still editing. |
| Empty commit after an edit outside a form (blur / Enter) | Yes | Show `This field is required.` (period included). No rerun. Last accepted value kept (backend, or unflushed frontend state when `on_change="ignore"`). Field stays visually empty. A later rerun from another widget must not snap the display back to the stored value (keep `dirty`). |
| Blur inside a form | Yes | Stage `None` into form pending state. Do not run the required check yet (same as `validate` on text/number). |
| Enter that submits the form (`enter_to_submit=True`) | Yes | This is form submit, not the blur row. |
| Form submit with any required field empty | Yes | Abort. No rerun, no `clear_on_submit`. Every failing field shows the error. Submit button stays enabled. |
| User commits a non-empty time | No | Commit, following `on_change` (`"rerun"`, a callable, or `"ignore"`). |

Required chrome follows `required` AND emptiness. Clear it when `required` flips off or the field is filled, including a programmatic `st.session_state` write. A programmatic write of `None` is allowed and must not itself paint the error; the error appears on the next user commit or submit.

Label: when `required=True` and `label_visibility="visible"`, append `(required)` in the existing caption-sized muted marker, including when the label string is `""`. Hidden and collapsed labels omit the marker. `aria-required="true"` remains.

Accessibility: `aria-required="true"` when required; `aria-invalid="true"` and `aria-describedby` pointing at a visually hidden `role="alert"` while the error is shown. Alert text for required is exactly `This field is required.` with no `Error:` prefix. Reuse the existing invalid-field chrome (red field, error icon, tooltip).

Widget identity:

| | `required` in the element id? |
| --- | --- |
| No `key` | Yes. Hash it with the other call kwargs. |
| With `key` | No. Do not add it to `key_as_main_identity`. Flipping `required` must not reset the stored value. |

`disabled` stays omitted from the id even without a key. Do not copy `disabled`'s omission for `required`.

Hide the None-default clear X when `required=True`. Keyboard emptying stays.

`on_change="ignore"` already exists on this widget (see surprises). Required runs first. A blocked empty commit must not call `setStringValue`, so it must not replace an unflushed ignore pending value and must not write an empty query param.

## Surprises vs the spec

The spec says it does not add `"ignore"` plumbing to `st.time_input`. That plumbing has already shipped on this branch:

- `TimeWidgetsMixin.time_input` / `_time_input` accept `on_change` modes `("rerun", "ignore")` via `validate_on_change_mode`.
- `TimeInput.proto` field `bool ignore_rerun = 13` (next field is 14).
- `_time_input` sets `time_input_proto.ignore_rerun = True` when `on_change == "ignore"`.
- `updateWidgetMgrState` in `TimeInput.tsx` passes `triggerRerun: false` when `element.ignoreRerun`.

Implement the composition. Do not document it in the `required` docstring. Shipped `st.text_input` and `st.number_input` `required` docs also omit `on_change="ignore"`. The spec checklist says the generic wave-1 docstring is not the ignore composition.

Clear button today (`TimeInput.tsx`):

```ts
const clearable = isNullOrUndefined(element.default) && !disabled
```

Rendered only when `clearable && (displayValue != null || pasteOverride)`:

- `data-testid="stTimeInputClearButton"`
- `aria-label="Clear time"`
- `tabIndex={-1}`
- `onMouseDown` preventDefault so the click does not blur-commit first
- `handleClear` sets display to `null` and, if the committed value is not already `null`, calls `setStringValue(id, null, { fromUser: true })` (plus a synchronous form write)

Keyboard emptying is not the X. Backspace on a spinbutton makes React Aria call `onChange(null)`. `handleChange` rejects that null when `!clearable` (a default time is set) and accepts it when `clearable` (default is `None`), marking `dirty` and committing on blur/Enter. Comment on the button: keyboard users clear via Backspace/Delete. Required must split these:

- `allowEmptyDisplay = default is null && !disabled` — keep today's null acceptance in `handleChange`.
- `showClearButton = allowEmptyDisplay && !element.required` — hide the X only.

Do not fold `required` into the `handleChange` null guard. That would block Backspace.

Query-param binding is separate and must stay `clearable: !element.default`. Emptiness in the URL follows the default, not `required`. A blocked commit simply never calls `setStringValue(null)`, so the URL is not cleared.

There is no Escape-to-clear on time input (number input has one). Do not add it.

`step` does not make a value empty and does not range-check commits. Paste out-of-range stays the existing `validationError` path. There is no `min`/`max` and no `validate`.

## Patterns to copy

### Backend identity and proto

`NumberInputMixin._number_input` in `lib/streamlit/elements/widgets/number_input.py`:

- `required: bool = False` keyword-only, immediately after `disabled`.
- `compute_and_register_element_id(..., key_as_main_identity=True, ..., required=required)`. Comment: hashed only for unkeyed widgets; omitted from keyed identity because toggling it cannot make a stored value illegal.
- `number_input_proto.required = required`.
- `@gather_metrics("number_input")` is already on the public method. No separate metrics registry. `lib/streamlit/runtime/metrics_util.py` `_get_arg_metadata` records a passed bool as `m="val:True"` / `"val:False"`. Keyword-only args are recorded only when the caller passes them. `time_input` is already `@gather_metrics("time_input")`. Adding the parameter to that public signature is the metrics work.

`compute_and_register_element_id` in `lib/streamlit/elements/lib/utils.py`: when `user_key` is set and `key_as_main_identity` is a set, only names in that set are hashed. Time input already uses `key_as_main_identity={"step"}`. Pass `required=required` as a normal kwarg and do not add `"required"` to the set. Do not start passing `disabled` (it is omitted even without a key). `format` is also not hashed today; leave that alone.

`TimeWidgetsMixin._time_input` in `lib/streamlit/elements/widgets/time_widgets.py` (about lines 1039–1178):

- Overloads: one returns `time` (default / non-None value), one returns `time | None` (`value: None`). Add `required` to both, the public method, and `_time_input`. Do not add overloads that narrow on `required`.
- Identity kwargs today: `label`, `value`, `help`, `step`, `width`. Add `required`.
- `register_widget(..., clearable=(parsed_time is None))` is session-state clearability, not the X. Leave it. `value=None` stays clearable in session state so AppTest can set `None`.
- `TimeInputSerde.deserialize` already maps a missing UI value to the default. Do not change serde. The gate is frontend-only.

Proto comment style from `proto/streamlit/proto/NumberInput.proto` field 27, and from the date PR's `DateInput.proto` field 16:

```protobuf
// If true, empty (None) values cannot be committed (client-side).
bool required = 14;
// Next: 15
```

`ignore_rerun` stays 13.

### Docstring

Place `required` after `disabled` and before `label_visibility`.

Shared sentences from `st.text_input` (`text_widgets.py`) and `st.number_input` (`number_input.py`). Text input adds whitespace and a `validate` sentence; omit both. Number input's empty value is `None`, which matches time. Number input's "does not change the default" paragraph is about `min_value`; rewrite that paragraph for time's `"now"` default. Neither docstring mentions `on_change="ignore"`.

Use this text:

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

Do not add a new Examples block.

### Frontend

Reuse, do not edit:

- `frontend/lib/src/components/widgets/BaseWidget/requiredField.ts` — `REQUIRED_FIELD_MESSAGE` and `requiredFieldError(required, hasRequiredError, isEmpty)`. Callers clear the stored flag when this returns `null`, so turning `required` off or filling the field cannot resurrect the error on the next turn-on.
- `WidgetLabel` (`required` prop, `data-testid="stWidgetLabelRequired"`, marker hidden when the label is not visible, including hidden/collapsed). Empty string label still renders the marker; `WidgetLabel` only returns null when `label` is null/undefined.
- `StyledRequiredMarker` in `BaseWidget/styled-components.ts`.
- `WidgetStateManager.addFormSubmitValidator` / `removeFormSubmitValidator` / `submitForm`. `submitForm` runs every validator (no short-circuit) and returns `false` before copying form state or sending the rerun, so `clear_on_submit` does not run.

Copy the commit/form shape from `NumberInput.tsx` (`commitValue`, `formSubmitValidatorRef`, the register `useEffect`, `requiredFieldError` render-time clear, clear-button condition, alert text split). Time input has no range check, so drop `getRangeValidationMessage`.

Copy the clear-vs-keyboard split from the date PR's `DateInput.tsx` (unmerged, do not import it): `allowEmptyCommit = defaultEmpty && !disabled`, `clearable = allowEmptyCommit && !element.required`. On time input, name the first flag `allowEmptyDisplay` and use it only in the `handleChange` null guard. Name the second `showClearButton`.

Date PR also sets `aria-required` on the field wrapper and `validationBehavior="aria"` on the React Aria field, and does **not** pass `isRequired` (that would mark an empty field invalid by itself). Do the same on `StyledTimeField`. If `aria-required` does not land on the group in the unit test, put it on `StyledTimeInputWrapper` (`data-testid="stTimeInputTimeDisplay"`), which is what the date PR does on `stDateInputField`.

`TimeInput.tsx` does not import `useEffect` today. The validator registration needs it.

`TimeInput.tsx` does not register a form validator today. Enter already calls `widgetMgr.submitForm` when there is no paste `validationError`. A submit-button click bypasses that Enter gate. The new validator is what makes button click abort.

### Dirty, snap-back, and programmatic values

Time input already keeps an in-progress display when the hook `value` changes only if `displayValue === prevValue` (`TimeInput.tsx` render-time sync). A blocked empty commit leaves `displayValue === null` and `prevValue` equal to the last accepted time, so they differ.

- Another widget's rerun does not set `set_value` unless this widget's session value changed (`register_widget` / `widget_state.value_changed`). If the blocked commit never called `setStringValue`, the stored value is unchanged, `setValue` is not sent, and the empty display stays. Keep `dirty === true` anyway, matching number input (`setDirty(false)` only on a successful commit).
- Do not "fix" this by always writing the stored value back into `displayValue` on rerun.
- A real `setValue` from `st.session_state` changes the hook `value`. Today's gate will **not** adopt that new value while the display is the dirty empty string/`null`, because `displayValue !== prevValue`. That fails the spec (programmatic fill must clear chrome and show the new value). When the hook `value` changes (`prevValue !== value`), adopt it: `setDisplayValue(value)`, `setDirty(false)`, `setHasRequiredError(false)`, and keep the existing paste-override / `validationError` clear. Unchanged `value` (including a `setValue` echo of the same string, which React bails out of) must not touch the dirty display.
- This does not break `preserves pending edit when external value changes before blur`. That test changes `element.value` without `setValue: true`, so the hook `value` does not change.
- `requiredFieldError` plus `if (hasRequiredError && requiredError === null) setHasRequiredError(false)` clears chrome when `required` flips off or the displayed value is non-empty. On a programmatic clear to `None`, clear `hasRequiredError` explicitly in the value-change sync so the error does not appear until the next user commit/submit (number input test "programmatic fill-then-clear").

`onFormCleared` already resets display, `dirty`, paste override, and `validationError`. Also `setHasRequiredError(false)`.

### Commit helper

Add one function, modeled on `NumberInput.commitValue`, and send every user commit through it:

- `handleChange` immediate path (arrow keys, valid paste) — these values are non-null
- `handleBlur`
- `handleKeyCapture` Enter
- `handleClear`

```ts
function commitDisplayValue(
  next: string | null,
  { skipRequired = false }: { skipRequired?: boolean } = {}
): boolean
```

Rules:

1. If `element.required && next === null && !skipRequired`: `setHasRequiredError(true)`, `setDirty(true)`, `setValidationError(null)`, return `false`. Do not call `setValueWithSource` or `updateWidgetMgrState`.
2. Otherwise: `setHasRequiredError(false)`, `setDirty(false)`, `setValueWithSource({ value: next, fromUser: true })`. If `inForm`, also `updateWidgetMgrState` synchronously (blur/Enter/submit can race the effect). Return `true`.

`skipRequired` is true only for in-form blur and in-form Enter staging, so the submit validator can still paint the error. Form submit itself calls the helper with `skipRequired: false`.

Unedited outside-form blur/Enter: if `displayValue === value` and `dirty === false`, return before the helper. No error, no `setStringValue`. Use a `dirtyRef` mirrored like `displayValueRef`, because blur/Enter handlers must not close over a stale `dirty`.

Edited back to the same non-null value: keep today's "display === value → do not write" skip so there is no spurious rerun. Clear `dirty` on that skip.

Edited then deleted back to an already-null value (`dirty === true`, both sides `null`) outside a form: do not skip. Run the helper so the required error paints and `setStringValue(null)` is not called. Number input does this on type-then-clear-then-blur even when nothing was ever committed.

Inside a form, blur of that empty display uses `skipRequired: true` and writes `null`. No alert yet.

`handleChange` on any segment change (including accepted `null`): `setHasRequiredError(false)` so the error is not painted mid-Backspace. Paint on blur, Enter, or form submit.

`handleChange` null guard stays `if (newTime === null && !allowEmptyDisplay) return` after clearing the immediate-commit flag, validation error, and paste override. A widget with a default time still cannot be emptied, with or without `required`. Do not show a required error on that rejected Backspace (number input instead reverts an emptied field to its default on commit; time input never lets the display become empty when a default is set — keep that).

Enter outside a form: commit through the helper; if it returns false, do not rerun. Enter inside a form: commit with `skipRequired: true`, then `submitForm` only if that commit returned true and there is no paste `validationError` (today's Enter already refuses submit while `validationError` is set). `submitForm` then runs the validator, which re-checks required on the staged value.

### Form validator

```ts
formSubmitValidatorRef.current = () => {
  if (dirtyRef.current) {
    return commitDisplayValue(displayValueRef.current)
  }
  if (element.required && valueRef.current == null) {
    setHasRequiredError(true)
    return false
  }
  return !validationError
}
```

Register for every in-form time input (`useEffect` on `element.id`, `element.formId`, `inForm`, `widgetMgr`), including `required=false`, so a visible paste error also blocks a submit click. Today only Enter blocks paste errors; the button does not. Returning `!validationError` matches `NumberInput`'s `return !validationError` and today's Enter gate. It is a small behavior change: submit-button click while a paste error is showing will abort. Do not invent new paste copy.

`validationError` in that closure must be current. Mirror it in a ref, or assign `formSubmitValidatorRef.current` during render the way `NumberInput` does (it closes over the latest render). Prefer the number-input ref assignment during render plus a stable wrapper passed to `addFormSubmitValidator`.

Failed submit must not call `onFormCleared`. `submitForm` already returns before form clear when any validator returns false.

Disabled empty required fields still fail the validator. The spec rejected skipping `required` when `disabled=True`.

### Chrome

```ts
const isEmpty = displayValue == null
const requiredError = requiredFieldError(
  element.required,
  hasRequiredError,
  isEmpty
)
const displayedError =
  requiredError ?? validationError
const errorAlertText =
  requiredError ??
  (validationError
    ? /* existing paste/format alert string, including the "Error:" prefix */
    : null)
const errorTooltipSource =
  requiredError ??
  (validationError ? `**Error**: ${validationError}` : null)
```

Drive `isInvalid`, `data-has-error`, the error icon, and the visually hidden alert from `displayedError` / `errorAlertText`, not from `validationError` alone. Required tooltip content is the message itself (number input does not wrap it in `**Error**:`). Required alert text is `REQUIRED_FIELD_MESSAGE` only.

`WidgetLabel` gets `required={element.required}`.

`data-has-error` is currently `validationError ? "" : undefined` on `StyledTimeInputWrapper`. Switch it to `displayedError`.

## Files to modify

No new source files. `make protobuf` rewrites generated files; do not hand-edit those.

| File | Change |
| --- | --- |
| `proto/streamlit/proto/TimeInput.proto` | `bool required = 14;` and `// Next: 15`. |
| `lib/streamlit/proto/TimeInput_pb2.py` | Generated by `make protobuf`. |
| `lib/streamlit/proto/TimeInput_pb2.pyi` | Generated (`--mypy_out=lib`). |
| `frontend/protobuf/proto.js` and `frontend/protobuf/proto.d.ts` | Generated (`yarn workspace @streamlit/protobuf run generate-protobuf`, invoked by `make protobuf`). |
| `lib/streamlit/elements/widgets/time_widgets.py` | `time_input` only: overloads, docstring, public method, `_time_input` signature, identity kwargs, `time_input_proto.required`. |
| `frontend/lib/src/components/widgets/TimeInput/TimeInput.tsx` | Commit gate, clear-button condition, form validator, a11y, chrome, dirty/sync. |
| `frontend/lib/src/components/widgets/TimeInput/TimeInput.test.tsx` | `describe("required")`. |
| `lib/tests/streamlit/elements/time_input_test.py` | Proto, identity, no-raise disabled+required. |
| `lib/tests/streamlit/typing/time_input_types.py` | `required` does not narrow. |
| `e2e_playwright/st_time_input.py` | Required form, standalone, hidden label. Bump widget count. |
| `e2e_playwright/st_time_input_test.py` | Behavior test + themed snapshots. `NUM_TIME_INPUTS` is 22; four new widgets make it 26. |
| `e2e_playwright/__snapshots__/...` | New `st_time_input-required_marker` and `st_time_input-required_error` (light/dark, per browser/OS the suite writes). |
| `lib/streamlit/.agents/skills/developing-with-streamlit/references/session-state.md` | One parenthetical. |

Do not edit `requiredField.ts`, `WidgetLabel.tsx`, `NumberInput.tsx`, `TextInput.tsx`, `DateInput*`, `DateTimeInput*`, `Element.proto`, `TimeInputSerde`, or `metrics_util.py`.

## Implementation order

1. Proto: add field 14 in `TimeInput.proto`. Run `make protobuf` from the repo root before frontend or Python proto uses.
2. Backend in `time_widgets.py` (`time_input` / `_time_input` only).
3. Python unit tests and typing tests. Run `uv run pytest lib/tests/streamlit/elements/time_input_test.py` and `make python-types` (or at least the typing file via that target).
4. `TimeInput.tsx`.
5. Vitest: from `frontend/`, `yarn test lib/src/components/widgets/TimeInput/TimeInput.test.tsx`.
6. E2E app + test. `make frontend-fast` before e2e if the frontend bundle is stale. `make run-e2e-test e2e_playwright/st_time_input_test.py`. Update snapshots when the new ones are missing. Do not restyle unrelated snapshots.
7. Skill sentence.
8. `make check` on the branch changes.

## Backend steps

In both `@overload`s, the public `time_input`, and `_time_input`, add keyword-only `required: bool = False` immediately after `disabled` and before `label_visibility`. Thread it through the public method's call to `_time_input`.

Inside `_time_input`'s `compute_and_register_element_id` call:

```python
element_id = compute_and_register_element_id(
    "time_input",
    user_key=key,
    # When a key is set, only step stays in the widget identity.
    # `required` is hashed only for unkeyed widgets: toggling it cannot
    # make a stored value incompatible, so it is omitted from keyed identity.
    key_as_main_identity={"step"},
    dg=self.dg,
    label=label,
    value=parsed_time if isinstance(value, (datetime, time)) else value,
    help=help,
    step=step,
    width=width,
    required=required,
)
```

After `time_input_proto.disabled = disabled`:

```python
time_input_proto.required = required
```

No new exception. `check_widget_policies` stays as it is. `disabled=True, required=True` is valid. `required=True` outside a form is valid. `on_change="ignore"` and `required=True` together are valid.

Insert the docstring block from above between `disabled` and `label_visibility`.

## Frontend steps

In `TimeInput`:

1. State: `const [hasRequiredError, setHasRequiredError] = useState(false)`.
2. Refs: `dirtyRef`, and keep `displayValueRef` / `valueRef`. Assign `formSubmitValidatorRef` each render.
3. Replace `clearable` with `allowEmptyDisplay` and `showClearButton` as specified. Query-param `clearable: !element.default` stays.
4. `handleChange` null guard uses `allowEmptyDisplay`. On accepted changes, clear `hasRequiredError`. Immediate commits go through `commitDisplayValue`.
5. `handleBlur` / Enter use the unedited-skip rules, then `commitDisplayValue(..., { skipRequired: inForm })`.
6. `handleClear` uses `commitDisplayValue(null, { skipRequired: inForm })`. The button is not rendered when required, so this is only the `required=false` path plus a safety net.
7. Render `showClearButton` in place of `clearable` in the button condition. Leave the rest of the button (testid, aria-label, tabIndex, mousedown) unchanged.
8. Validator effect as above. Cleanup `removeFormSubmitValidator`.
9. Value sync: on hook `value` change, always adopt display and clear dirty, required error, paste override, and validation error. Do not adopt when `value` is unchanged.
10. `onFormCleared` clears `hasRequiredError`.
11. `WidgetLabel required={element.required}`.
12. `StyledTimeField`: `isInvalid={!!displayedError}`, `validationBehavior="aria"`, `aria-required={element.required ? true : undefined}`, `aria-describedby={displayedError ? validationErrorId : undefined}`. Do not pass `isRequired`.
13. Error icon, tooltip, and `role="alert"` follow `displayedError` / the alert-text split. `data-has-error` follows `displayedError`.

`updateWidgetMgrState` already adds `triggerRerun: false` when `element.ignoreRerun`. The required failure path must not call it.

## Test strategy

### Python (`lib/tests/streamlit/elements/time_input_test.py`)

Follow `number_input_test.py` `test_required_sets_proto_field`, `test_required_is_in_unkeyed_widget_id`, `test_required_not_in_keyed_widget_id`. The file is `unittest` + `@parameterized.expand` on `TimeInputTest`. Match that style.

- `test_just_label` (or the equivalent initial-proto test): `assert not c.required`.
- `required=True` and `required=False` both round-trip to `c.required`.
- Without a key, `required=False` vs `required=True` produces different `time_input.id` (patch `_register_element_id` the way the existing stable-id test does).
- With a key, those two ids are equal.
- Extend `test_stable_id_with_key`: second call passes `required=True` (and still changes `disabled`, label, value, width). Id stays equal. `step` remains the only whitelisted kwarg in `test_whitelisted_stable_key_kwargs`.
- `st.time_input("label", value=None, disabled=True, required=True)` does not raise. Proto has `disabled` and `required` both true, and no `default` field.
- `st.time_input("label", required=True)` still has a default time (not empty). `value=None, required=True` has no default.
- Do not add a backend rejection test. Optional: one AppTest that `at.time_input[0].set_value(None).run()` on a `required=True, value=None` widget still yields `None`. Number input does not have this test; a single AppTest is enough if you want the spec's bypass called out. Do not build a frontend in that test.

### Typing (`lib/tests/streamlit/typing/time_input_types.py`)

Inside the existing `TYPE_CHECKING` block:

```python
assert_type(time_input("label", required=True), time)
assert_type(time_input("label", required=False), time)
assert_type(time_input("label", value=None, required=True), time | None)
assert_type(time_input("label", value=time(8, 45), required=True), time)
assert_type(time_input("label", disabled=True, required=True), time)
```

`required=True` must not change `time` into `time` (non-optional) when `value=None`. No new overloads.

### Frontend unit tests

Add `describe("required")` to `TimeInput.test.tsx`. Helper like number input's `getRequiredEmptyProps`: `getProps({ default: undefined, required: true, ... })`. `TimeInputProto.create` treats missing `default` as empty (`optional string`). `getProps` currently sets `default: "12:45"`; the helper must override that with `default: undefined` or the proto will not be empty. For "already has a value" cases, pass `value: "12:45", setValue: true` and `default: undefined`.

Keyboard empty: focus a spinbutton and `{Backspace}`, which is what `does not commit null for non-clearable widget when a segment is cleared mid-edit` already does. Then blur by tabbing out of the wrapper or clicking `document.body`, matching `commits value on blur after a typed edit`. Enter: `{Enter}` on the spinbutton (`handleKeyCapture`).

Copy these number-input cases (`NumberInput.test.tsx` `describe("required")`), translated to time:

- No alert and no `stTooltipErrorHoverTarget` on initial empty render.
- `aria-required="true"` only when `required` is true; absent when false.
- Visible label shows `stWidgetLabelRequired` text `(required)`.
- Hidden and collapsed labels omit the marker and still set `aria-required`.
- Label `""` with visible label still shows the marker (spec; add this even if number input does not).
- Empty blur and empty Enter outside a form after an edit: `setStringValue` not called with `null`, alert text `This field is required.`, alert does not contain `Error:`, `aria-invalid="true"`, `aria-required="true"`, segments show placeholders (`HH` / `mm`).
- Unedited empty blur: no alert, no tooltip.
- `00:00` commits and does not show the required error (stand-in for number input's "0 is non-empty").
- `required=true` with `default: "12:45"`: Backspace does not commit `null`, does not show the required error, display stays `12:45` (time's non-clearable guard, not number input's revert-on-commit).
- No `stTimeInputClearButton` when required, outside and inside a form, after the display has a value.
- Clear button still present when `required: false` and `default` is null and the display has a value.
- No Escape-to-clear test.
- Backspace emptying is allowed (placeholders visible, no `setStringValue(null)` yet) and then blocked on blur.
- Empty blur inside a form stages `null` and does not show an alert.
- Form validator: `createFormWidgetMgr` is local to `NumberInput.test.tsx`. Copy that small helper into the time test file (do not export it). `submitForm("form")` on an empty required field does not call `sendRerunBackMsg` and shows the alert.
- Two time inputs in one form: one submit, two alerts, no rerun.
- `setFormSubmitBehaviors(formId, true)` plus a failed submit leaves the display empty, shows the alert, and does not rerun (`clear_on_submit` did not run).
- Unmount removes the validator; a later `submitForm` reruns.
- Turning `required` off clears the alert, `aria-invalid`, and `aria-required`. A later empty commit then calls `setStringValue(null)`.
- Turning `required` back on does not resurrect the alert.
- After a failed submit, rerender with `setValue: true` and a new `value` (for example `"09:30"`). Display updates, alert gone. Then `setValue: true, value: null` shows placeholders and no alert.
- `ignoreRerun: true`: commit `"09:30"` with Enter (`triggerRerun: false`), Backspace, blur. `setStringValue` not called with `null`. `widgetMgr.getStringValue` is still `"09:30"`. Alert shown. `sendRerunBackMsg` not called.
- `queryParamKey` set: blocked empty blur does not call `setStringValue` with `null`.
- Same-value rerender after a blocked empty commit does not snap segments back to the stored time. Display stays placeholder, alert stays. (Guards the dirty rule.)

Skip number-input cases that do not apply: range precedence, range copy, out-of-range submit, `%0.2f` rewrite, `Escape` clear, `live`, `validate`.

Also keep existing tests green: non-clearable Backspace, clearable X commit, blur of an unchanged value, form clear, `preserves pending edit`, paste error external update, ignore is unrelated but must still pass.

### E2E

Extend `e2e_playwright/st_time_input.py` at the bottom so existing labeled snapshots stay on the same widgets. Update `NUM_TIME_INPUTS` from 22 to 26 (custom-theme test uses the same constant).

Suggested widgets, mirroring `e2e_playwright/st_number_input.py`:

```python
st.markdown("Required time inputs:")

with st.form("required_time_input_form", clear_on_submit=True):
    st.time_input("Required start", value=None, key="required_start", required=True)
    st.time_input("Required end", value=None, key="required_end", required=True)
    required_form_submitted = st.form_submit_button("Submit required time input form")

st.write("required form submitted:", required_form_submitted)
st.write("required start:", st.session_state.get("required_start"))
st.write("required end:", st.session_state.get("required_end"))

required_standalone = st.time_input(
    "Required standalone",
    value=None,
    key="required_standalone",
    required=True,
)
st.write("required standalone:", required_standalone)

st.time_input(
    "Required hidden",
    value=None,
    key="required_hidden",
    required=True,
    label_visibility="hidden",
)
```

The script already increments `st.session_state.runs`. Use `Runs:` to prove blocked commits do not rerun.

`test_time_input_required_blocks_empty_commits_and_form_submits` in `st_time_input_test.py`, one scenario, modeled on `test_number_input_required_blocks_empty_commits_and_form_submits`:

- Initial: form not submitted, `Runs: 1`, no error icon, `aria-required="true"` on the time field/group, marker visible, submit button enabled.
- Click submit: both fields' alerts are `This field is required.`, form submitted markdown stays false, runs stay 1, button still enabled.
- `type_time` on the start field only, submit again: start error clears, end error remains, still no rerun.
- Fill end, submit: `wait_for_app_run`, submitted true, both session values written, runs become 2, both errors gone. `clear_on_submit` may then clear the form; assert the submitted markdown from the run that succeeded (same order as the number-input test, which asserts values after the successful submit).
- Standalone: `type_time` a value, expect a rerun and the written time. Clear button count is 0 (`stTimeInputClearButton`).
- Backspace the hour segment and blur: error visible, markdown still the previous time, runs unchanged.
- `type_time` `00:00` (or another time) and commit: rerun, error gone.
- Unedited: a fresh empty required field (the hidden one, or focus standalone only before any edit — easier to use the hidden widget before touching it) focused and blurred shows no alert.
- Hidden widget: `aria-required="true"`, `stWidgetLabelRequired` count 0.

`get_time_input` filters `stTimeInput` by label text. `(required)` is inside the label, so `has_text="Required start"` still matches. Prefer `get_element_by_key` for the hidden widget (no visible label), as the number-input test does.

Interactions: `type_time(time_display, hour, minute)` from `e2e_playwright/shared/app_utils.py`. Do not `fill()` a time input; it is not one `<input>`.

Snapshots, themed, like number input and the date PR:

- `assert_snapshot(widget, name="st_time_input-required_marker")` on `required_standalone` before the error.
- After an edited empty blur, `assert_snapshot(widget, name="st_time_input-required_error")`.

Do not snapshot the whole page. Element height stays under 640px.

## Spec divergences and time-specific notes

- No range mode. Incomplete-range rules in the spec are date-input only.
- No `validate`, no `live`, no whitespace. Empty is `None` only. `00:00` commits.
- `step` is unchanged: it selects minute vs second granularity and arrow snapping. It does not block commits and is not a required check.
- `on_change="ignore"` has already shipped. Compose in the frontend. Omit it from the docstring.
- Non-empty default: Backspace `onChange(null)` is still discarded. The field never shows an empty in-progress state. Number input shows empty and then reverts to the default on commit. Do not switch time input to that model.
- No Escape clear.
- Submit click while a paste `validationError` is visible will start failing once the validator returns `!validationError`. Enter already failed that case.
- `format` (`12h` / `24h` / `localized`) does not affect emptiness or identity. Do not start hashing `format`.
- `bind="query-params"`: blocked empty commit does not write `null`, so the URL param is not cleared. Do not change `queryParamBinding.clearable`.
- Fragments and dialogs use the same commit/submit gate. No extra code; the rerun that gets blocked is whatever `WidgetStateManager` would have sent (`triggerRerun` / form submit).
- Client bypass: no Python check. Programmatic `st.session_state[key] = None` is allowed.

## Merge conflicts with PR 17165

That PR edits `lib/streamlit/elements/widgets/time_widgets.py` only inside `date_input` / `_date_input` (overloads, docstring, `required=required` in `compute_and_register_element_id`, `date_input_proto.required = required`). This plan edits `time_input` / `_time_input` only. The hunks do not overlap and should auto-merge. Still expect a same-file merge because both land in `time_widgets.py`.

`session-state.md`: the date PR changes the same sentence to add `` `st.date_input` `` inside the `required` parenthetical. This plan adds `` `st.time_input` ``. Resolve by listing both if that PR merges first: `` `required` (`st.text_input`, `st.number_input`, `st.date_input`, `st.time_input`) ``. On this branch the current text is `` `required` (`st.text_input`, `st.number_input`) ``. Add only `st.time_input` here.

The date PR's diff shows `requiredField.ts` as a new file because that branch is behind `develop`. `develop` already has the helper. Do not replace it with the PR's comment text. Do not take that PR's `NumberInput.tsx` / `TextInput.tsx` edits.

`DateInput.proto` field 16 and `TimeInput.proto` field 14 are independent.

## What not to change

- Any widget other than `st.time_input`.
- `datetime_input` and `date_input` in `time_widgets.py`, including their `ignore_rerun` handling.
- `TimeInputSerde`, `register_widget(..., clearable=(parsed_time is None))`, and `register_widget` value type (`string_value`).
- `key_as_main_identity` membership (`{"step"}` only). Do not hash `disabled` or `format`.
- Return-type overloads. Do not narrow when `required=True`.
- `requiredField.ts`, `WidgetLabel`, `StyledRequiredMarker`.
- Submit-button disabled logic. In-flight upload disable is unrelated.
- Server-side enforcement, custom required messages, native HTML `required` bubbles.
- A warning for `disabled=True` + empty + `required=True` inside a form. The spec says wave 1 does not raise, warn, or document that trap.
- Docstring mention of `on_change="ignore"` composition, `validate`, or whitespace.
- New skill reference page, `SKILL.md` routing, `api-reference.md` (that overview must stay parameter-free), version stamps.
- `Element.proto` (time input is already a field).
- Generated protobuf sources by hand.

## Embedded skill

`lib/streamlit/.agents/skills/AGENTS.md`: only a brief mention where `required` already appears for text input and number input. That place is `references/session-state.md`, section "Widget input constraints are mostly client-side", the sentence that lists `` `required` (`st.text_input`, `st.number_input`) ``. Add `` `st.time_input` `` to that list. Do not add a section, a reference page, or a version.

## Checks

```bash
make protobuf
uv run pytest lib/tests/streamlit/elements/time_input_test.py
make python-types
cd frontend && yarn test lib/src/components/widgets/TimeInput/TimeInput.test.tsx
make frontend-fast
make run-e2e-test e2e_playwright/st_time_input_test.py
make check
```

E2E policy: do not invoke `uv run pytest` on `e2e_playwright/` directly.
