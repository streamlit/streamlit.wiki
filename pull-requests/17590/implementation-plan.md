# Implementation plan: `required` for `st.text_area`

Branch: `feature/text-area-required` (based on develop @ a2da6f5c9c).
Spec: `specs/2026-08-18-required-widgets/product-spec.md` (wave 1, typed widgets).
Closest precedent: #16956 (`st.text_input`). Later lessons: #17023, #17165, #17345
(shared helper), #17420, #17565.

---

## 1. Requirements as they apply to `st.text_area`

- **API:** keyword-only `required: bool = False`, after `disabled`, before
  `label_visibility` (same slot as `st.text_input`). Return types do not narrow.
- **Empty means** `None` or whitespace-only (`value.strip() == ""`). `"\n\n"`
  counts as empty. `text_area` has no `validate` and no `live` (verified on
  develop), so only the required check runs.
- **Outside a form:**
  - Initial render shows no error. Unedited focus and blur, or Ctrl/Cmd+Enter on an
    untouched field, shows no error (`dirty === false`).
  - Empty commit after an edit (blur or Ctrl/Cmd+Enter): blocked. No
    `setStringValue`, no rerun, no query-param write. The backend keeps the last
    accepted value. The field shows the empty UI plus the required error
    (`This field is required.`).
  - A rerun from another widget must **not** snap the field back to the stored
    value, so `dirty` stays true after a block.
  - `on_change="ignore"` exists on text_area (#17002, merged after the spec was
    written). A blocked empty value must not overwrite an unflushed ignore value
    (type `world`, Ctrl+Enter, clear, blur: WidgetStateManager still holds
    `world`).
  - `bind="query-params"` exists. A blocked empty commit outside a form must not
    write `""` into the URL. This holds because no `setStringValue` happens.
- **Inside a form:**
  - Keystrokes and blur stage into the form's pending state without the required
    check. This is already how `useOnInputChange` works.
  - Ctrl/Cmd+Enter with enter-to-submit allowed counts as a form submit.
    Ctrl/Cmd+Enter without submit only stages.
  - Form submit with an empty required field is aborted (no rerun, no
    `clear_on_submit`). Every failing field shows its error, through
    `addFormSubmitValidator`.
- **Chrome:** `(required)` marker through `WidgetLabel required` (already
  built). `aria-required="true"`. While the error shows, the textarea also gets
  `aria-invalid="true"` and `aria-describedby`, which points at a visually
  hidden `role="alert"` with the message. The field gets a red border and
  background and an error icon with a tooltip.
- **Chrome lifetime:** show the error only while `required` is true **and** the
  field is still empty. Clear it when `required` flips to False (keyed widget),
  when session_state fills the field, or after a successful `clear_on_submit`.
  Never bring a stale error back: required off→on, or a programmatic fill then
  clear.
- **Programmatic `st.session_state[key] = ""`** is allowed. The error waits for
  the next user commit or submit.
- **Identity:** hash `required` into the ID for unkeyed widgets. Do **not** add
  it to `key_as_main_identity` (that stays `{"max_chars"}`).
- **`disabled=True` + `required=True`:** do not raise. Like TextInput, there is
  no disabled skip.
- **Docs:** a docstring that matches `st.text_input`'s `required` text, minus the
  `validate` paragraph. Also update the embedded skill references.

---

## 2. Existing patterns (file:line on develop)

### Frontend

- `frontend/lib/src/components/widgets/BaseWidget/requiredField.ts:22-42`:
  `REQUIRED_FIELD_MESSAGE` and `requiredFieldError(required, hasRequiredError, isEmpty)`.
  This is the shared helper from #17345. NumberInput, Date, Time, and DateTime
  use it.
- `frontend/lib/src/components/widgets/TextInput/validation.ts:19-25`:
  `isRequiredEmptyText(value)`. Only TextInput imports it today
  (`TextInput.tsx:84`).
- `TextInput.tsx` (reference implementation):
  - `:212` `hasRequiredError` state. `:214-220` `onFormCleared` resets it.
  - `:343-360` render-time `requiredFieldError(...)` plus a cleanup that drops
    the stored flag when the mask hides it. This prevents bringing a stale error
    back.
  - `:395-428` `validateBeforeCommit` (required first).
  - `:430-460` `tryCommitOutsideForm`. It returns early when not dirty, checks
    required **before** any same-value short-circuit, and keeps `dirty` on
    failure.
  - `:514-521` `handleAcceptedChange`: an accepted edit clears
    `hasRequiredError`.
  - `:523-540` and `:694-712`: `formSubmitValidatorRef` plus an effect that
    registers it only when `inForm && (required || validate)`, with
    `element.required` in the deps.
  - `:748-753` `$hasError` on the root. `:767-769` `aria-required`,
    `aria-invalid`, `aria-describedby`. `:790-800` error icon (`ErrorOutline` in
    `Tooltip placement=TOP_RIGHT error`, test id `stTextInputErrorIcon`).
    `:838-845` visually hidden `role="alert"`.
- `TextInput/styled-components.tsx:50-77`: `StyledInputRoot` error colors
  (`redTextColor` border, `redBackgroundColor` background, red border kept on
  `:focus-within`). `:132-138` `StyledErrorEnhancer` (`paddingLeft xs`,
  `paddingRight sm`, `color redTextColor`).
- `frontend/lib/src/theme/consts.ts:30` `VISUALLY_HIDDEN_STYLES`. BaseButton
  (`styled-components.ts:620`) and Expander use it via
  `styled.span(VISUALLY_HIDDEN_STYLES)`.
- `TimeInput/TimeInput.tsx:180-235`: render-time resync. When the field is dirty
  and empty, an incoming `setValue` replaces it, even when the value equals the
  committed one. This is the lesson from #17420/#17565 about session_state after
  a blocked clear.
- `DateTimeInput/DateTimeInput.tsx:279-306`: the same idea, implemented with an
  effect plus a remount key.
- `frontend/lib/src/WidgetStateManager.ts:393-488`: `addFormSubmitValidator` and
  `removeFormSubmitValidator`. `submitForm` runs **all** validators with no
  short-circuit, returns `false` before copying state or emitting `formCleared`.
  So `clear_on_submit` cannot run on a failed submit.
- `frontend/lib/src/hooks/useSubmitFormViaEnterKey.ts`: only TextArea uses it.
  On Ctrl/Cmd+Enter it calls `commitWidgetValue()` if dirty, then
  `submitForm` if `allowFormEnterToSubmit(formId)`, which is always false
  outside a form.
- `frontend/lib/src/hooks/useUpdateUiValue.ts`: syncs `uiValue` from `value`
  only when not dirty.
- `frontend/lib/src/hooks/useBasicWidgetState.ts` (the setValue effect near the
  end): consumes `element.setValue` in an effect. The backend sends `setValue`
  whenever session_state was assigned this run, even with an unchanged value
  (`lib/streamlit/runtime/state/session_state.py:1809-1825`).

### Current TextArea (`frontend/lib/src/components/widgets/TextArea/TextArea.tsx`)

- `:110` `dirty`. `:132` `uiValue`. `:136-139` `onFormCleared` (sets
  `dirty=true`).
- `:150-166` `useBasicWidgetState` plus `useUpdateUiValue`. `:79-94`
  `updateWidgetMgrState` adds `triggerRerun: false` for `ignoreRerun`.
- `:199-202` `commitWidgetValue` (no gating, and no same-value short-circuit:
  it commits whenever dirty). `:204-209` `onBlur`. `:215-228` `onChange` via
  `useOnInputChange` (stages into the form on each keystroke). `:230-237`
  `onKeyDown = useSubmitFormViaEnterKey(..., requireCommandKey=true)`.
- `:250-300` render. `WidgetLabel` has no `required` prop yet.
  `StyledTextAreaRoot` wraps `StyledTextAreaInput`. `InputInstructions` is
  absolutely positioned at the bottom right of `StyledTextAreaContainer`
  (`BaseWidget/styled-components.ts:65-73`).
- `TextArea/styled-components.ts:34-43` `StyledTextAreaRoot`: a block element
  with no error styles, `focus-within` border primary. `:45-75`
  `StyledTextAreaInput`: `padding: md`, `fontSize sm`,
  `lineHeight inputWidget (1.4)`.

### Backend

- `lib/streamlit/elements/widgets/text_widgets.py`:
  - text_input `required` docstring `:502-518`. Identity comment and kwarg
    `:810-831`. Proto `:862`. `agent_props` `required=required` with comment
    `:951-956`.
  - text_area overloads `:972-1014`, implementation signature `:1016-1035`,
    docstring `disabled` `:1151-1153`, call into `_text_area` `:1238-1256`.
    `_text_area` signature `:1258-1277`. Identity `:1294-1308`. Proto fill
    `:1314-1339`. `agent_props` `:1379-1391`.
- `proto/streamlit/proto/TextArea.proto:37-42`: `bool ignore_rerun = 14;`,
  `// Next: 15`, `reserved 4;`. **The next free field number is 15.**
- `lib/tests/streamlit/elements/lib/agent_spec_coverage_test.py`
  (`test_description_matches_signature`): every parameter must be reported in
  `agent_props` or listed as omitted. TextInput reports `required`, and text_area
  must too. The test fails otherwise.
- Agent snapshot (`lib/streamlit/runtime/agent/snapshot.py`): #17565 only changed
  `snapshot_test.py` for `clearable` on widgets with a `None` default and a clear
  X. text_area never passes `clearable` to `agent_spec.element` (its
  `register_widget(clearable=True)` is the query-param flag), and TextInput was
  not added there either. **No snapshot change is needed.**
- AppTest (`lib/streamlit/testing/v1/element_tree.py:2988-3035`, `TextArea`):
  `Element.__getattr__` (`:446`) passes unknown names through to the proto, so
  `at.text_area[0].required` works once the proto field exists. No earlier
  wave-1 PR declared `required` on its AppTest node (TextInput, DateTimeInput,
  and TimeInput rely on the passthrough). Follow that precedent and add only a
  test, like `datetime_input_test.py:449-470` and `time_input_test.py:380-397`.

---

## 3. Files to change

| Area | File | Change |
| --- | --- | --- |
| Proto | `proto/streamlit/proto/TextArea.proto` | `bool required = 15;`, `// Next: 16` |
| Backend | `lib/streamlit/elements/widgets/text_widgets.py` | 2 overloads, implementation, `_text_area`, docstring, identity kwarg, proto, `agent_props` |
| Py tests | `lib/tests/streamlit/elements/text_area_test.py` | proto, identity, disabled, ignore composition, AppTest |
| Typing | `lib/tests/streamlit/typing/text_area_types.py` | `required` section plus both "all params" calls |
| Frontend (shared) | `frontend/lib/src/components/widgets/BaseWidget/requiredField.ts` (+ `.test.ts`) | move `isRequiredEmptyText` here |
| Frontend (shared) | `frontend/lib/src/components/widgets/TextInput/validation.ts` (+ `.test.ts`), `TextInput.tsx` | remove the moved helper and its test, update the import |
| Frontend | `frontend/lib/src/components/widgets/TextArea/TextArea.tsx` | commit gating, validator, resync, chrome |
| Frontend | `frontend/lib/src/components/widgets/TextArea/styled-components.ts` | `$hasError` on root and input, `StyledErrorIcon`, `StyledVisuallyHidden` |
| Frontend tests | `frontend/lib/src/components/widgets/TextArea/TextArea.test.tsx` | new `describe("required")`, plus ignore and query-param cases |
| E2E | `e2e_playwright/st_text_area.py`, `e2e_playwright/st_text_area_test.py` | required widgets, scenario test, snapshot test, `NUM_TEXT_AREAS` 29→32 |
| E2E snapshots | `e2e_playwright/__snapshots__/linux/st_text_area_test/st_text_area-required_{marker,error}[*].png` | generated by CI (`update-snapshots` label) |
| Skill docs | `lib/streamlit/.agents/skills/developing-with-streamlit/references/session-state.md:85`, `performance.md:332` | add `st.text_area` to the `required` lists |

There are no AppTest source changes and no agent snapshot changes (see §2).

---

## 4. Implementation steps

### Step 1: Proto

```proto
  bool ignore_rerun = 14;

  // If true, empty / whitespace-only values cannot be committed (client-side).
  bool required = 15;
  // Next: 16

  reserved 4;
```

Regenerate. `make protobuf` needs node 24 from mise on PATH. If Homebrew protoc
35.1 breaks `import streamlit`, regenerate the Python protos with:

```
uv run --no-project --with grpcio-tools==1.78.0 python -m grpc_tools.protoc \
  --proto_path=proto --python_out=lib proto/streamlit/proto/*.proto
```

Then check with `uv run python -c "import streamlit"`.

### Step 2: Backend (`text_widgets.py`)

1. Add `required: bool = False,` after `disabled: bool = False,` in both
   `@overload`s, the public `text_area`, and `_text_area`. Pass
   `required=required` in the call at `:1238`.
2. Docstring, inserted after `disabled` (`:1153`). This is TextInput's text minus
   the `validate` paragraph. text_area's default is already `""`, so it needs no
   "does not change the default" paragraph:

   ```
           required : bool
               An optional boolean that requires a non-empty value if set to
               ``True``. The default is ``False``. If this is ``True``, empty
               and whitespace-only values cannot be submitted.

               Outside a form, clearing the field does not rerun the app, and
               the last committed value is kept. Inside a form, submission is
               blocked until the field has a value. The widget still returns
               its default value until the user provides input.

               .. note::
                  This check runs in the user's browser and can be bypassed.
                  If requiredness is security-relevant, you must also check the
                  value on the server (in your app code) after it is submitted.
   ```

3. Identity:

   ```python
           element_id = compute_and_register_element_id(
               "text_area",
               user_key=key,
               # Explicitly allowlist max_chars so the ID changes when it changes,
               # since the widget value might become invalid based on a different
               # max_chars. `required` is hashed for unkeyed widgets but is not on
               # this allowlist: toggling it cannot make a stored value incompatible.
               key_as_main_identity={"max_chars"},
               ...,
               width=width,
               required=required,
           )
   ```

4. Proto: `text_area_proto.required = required` next to `disabled`.
5. `agent_props`: add `required=required` with a short comment, like TextInput's
   (`# `required` is checked by the browser, not by this interface, so a client
   has to send values that pass it.`).

### Step 3: Shared frontend helper (small refactor)

Move `isRequiredEmptyText` from `TextInput/validation.ts` to
`BaseWidget/requiredField.ts`, keeping the JSDoc. Update `TextInput.tsx:80-86` to
import it from `~lib/components/widgets/BaseWidget/requiredField`. Move its
`describe("isRequiredEmptyText")` block from `validation.test.ts` into
`requiredField.test.ts`. TextArea must not import from the `TextInput/` folder.
#17345 already made `requiredField.ts` the shared home for required logic.
There are no barrels and no re-exports (frontend AGENTS.md). Knip stays clean
because both modules keep their remaining users.

### Step 4: `TextArea.tsx`

New imports: `useEffect`, `ErrorOutline` (`@emotion-icons/material-outlined`),
`Icon`, `Tooltip, { Placement }`, and
`{ isRequiredEmptyText, requiredFieldError }` from `BaseWidget/requiredField`.

```tsx
const [hasRequiredError, setHasRequiredError] = useState(false)
const inForm = isInForm({ formId: element.formId })
const errorId = `${id}-error`

const onFormCleared = useCallback(() => {
  setUiValue(element.default ?? null)
  setDirty(true)
  setHasRequiredError(false)
}, [element])

// ... useBasicWidgetState / useUpdateUiValue unchanged ...

// A blocked empty commit keeps `dirty`, so an ordinary rerun does not snap the
// field back to the last accepted value. A session_state write is
// authoritative, so it replaces that blocked empty edit. It is sent with
// `setValue` even when the value equals the committed one. Clearing `dirty`
// lets useUpdateUiValue repaint from `value`. Runs before the chrome cleanup
// below, so a rerun that also turns `required` off still resyncs.
if (element.setValue && dirty && hasRequiredError) {
  setDirty(false)
  setHasRequiredError(false)
}

// `required` is not part of keyed identity, so the stored flag can outlive a
// rerun that turns `required` off or fills the field. Drop it once hidden so
// required off→on or a programmatic fill-then-clear does not bring it back.
const requiredError = requiredFieldError(
  element.required,
  hasRequiredError,
  isRequiredEmptyText(uiValue)
)
if (hasRequiredError && requiredError === null) {
  setHasRequiredError(false)
}

const commitWidgetValue = useCallback((): void => {
  setDirty(false)
  setValueWithSource({ value: uiValue, fromUser: true })
}, [uiValue, setValueWithSource])

/**
 * Commits a dirty value outside a form unless `required` blocks an empty one.
 * A blocked commit paints the required error and keeps `dirty`, so the
 * last accepted value (or an unflushed `on_change="ignore"` value) stays in
 * WidgetStateManager and nothing reaches the URL.
 */
const tryCommitOutsideForm = useCallback((): void => {
  if (!dirty) return
  if (element.required && isRequiredEmptyText(uiValue)) {
    setHasRequiredError(true)
    return
  }
  commitWidgetValue()
}, [commitWidgetValue, dirty, element.required, uiValue])

// Inside a form, blur and Ctrl+Enter only stage the value. The submit
// validator gates the whole form.
const commitOrStage = inForm ? commitWidgetValue : tryCommitOutsideForm

const onBlur = useCallback(() => {
  if (dirty) commitOrStage()
  setFocused(false)
}, [dirty, commitOrStage])

const additionalAction = useCallback(() => {
  // Editing hides a leftover required error until the next commit or submit.
  setHasRequiredError(false)
  if (isAutoHeight) updateScrollHeight()
}, [isAutoHeight, updateScrollHeight])

const onKeyDown = useSubmitFormViaEnterKey(
  element.formId,
  commitOrStage,
  dirty,
  widgetMgr,
  fragmentId,
  true
)

const formSubmitValidatorRef = useRef<() => boolean>(() => true)
formSubmitValidatorRef.current = () => {
  // Keystrokes already stage into the form (useOnInputChange), so only the
  // required check is needed here.
  if (isRequiredEmptyText(uiValue)) {
    setHasRequiredError(true)
    return false
  }
  return true
}

useEffect(() => {
  if (!inForm || !element.required) return undefined
  const validator = (): boolean => formSubmitValidatorRef.current()
  widgetMgr.addFormSubmitValidator(element.formId, element.id, validator)
  return () => {
    widgetMgr.removeFormSubmitValidator(element.formId, element.id)
  }
}, [element.formId, element.id, element.required, inForm, widgetMgr])
```

Render changes:

```tsx
<WidgetLabel ... required={element.required}>
<StyledTextAreaRoot data-testid="stTextAreaRootElement" $hasError={Boolean(requiredError)}>
  <StyledTextAreaInput
    ...
    $hasError={Boolean(requiredError)}
    aria-required={element.required ? true : undefined}
    aria-invalid={requiredError ? true : undefined}
    aria-describedby={requiredError ? errorId : undefined}
  />
  {requiredError && (
    <StyledErrorIcon data-testid="stTextAreaErrorIcon">
      <Tooltip content={requiredError} placement={Placement.TOP_RIGHT} error>
        <Icon content={ErrorOutline} size="base" />
      </Tooltip>
    </StyledErrorIcon>
  )}
</StyledTextAreaRoot>
{requiredError && (
  // The tooltip trigger is not focusable, so expose the message to
  // assistive tech through an aria-describedby-linked alert.
  <StyledVisuallyHidden id={errorId} role="alert">{requiredError}</StyledVisuallyHidden>
)}
```

Replace the existing `const { placeholder, formId } = element` and
`isInForm({ formId })` uses with the new `inForm` constant.

Notes:

- Use the render closure (`uiValue`, `dirty`) rather than new refs. Every caller
  of the validator and commit runs in a later event than the last keystroke's
  render: the submit button click, Ctrl+Enter keydown, or another widget's Enter.
  Inside the same Ctrl+Enter handler, `commitWidgetValue` sets state but does not
  change `uiValue`. If review prefers parity with TextInput, `uiValueRef` and
  `dirtyRef` are a drop-in change.
- Keep TextArea's existing "commit whenever dirty" behavior (no same-value
  short-circuit). Required runs first anyway, which covers the TextInput lesson
  "type x, clear, blur with empty default must still block".

### Step 5: `TextArea/styled-components.ts`

```ts
import { VISUALLY_HIDDEN_STYLES } from "~lib/theme/consts"

export const StyledTextAreaRoot = styled.div<{ $hasError: boolean }>(
  ({ theme, $hasError }) => ({
    // Anchors the required-error icon.
    position: "relative",
    border: `${theme.sizes.borderWidth} solid`,
    borderColor: $hasError
      ? theme.colors.redTextColor
      : (theme.colors.widgetBorderColor ?? theme.colors.secondaryBg),
    borderRadius: theme.radii.default,
    backgroundColor: $hasError
      ? theme.colors.redBackgroundColor
      : theme.colors.secondaryBg,
    flexGrow: 1,
    "&:focus-within": {
      borderColor: $hasError ? theme.colors.redTextColor : theme.colors.primary,
    },
  })
)

// StyledTextAreaInput: add `$hasError` and, while true, use
// paddingRight: `calc(${theme.spacing.xs} + ${theme.iconSizes.base} + ${theme.spacing.sm})`
// (TextInput's StyledErrorEnhancer footprint), so a placeholder or
// whitespace-only text does not run under the icon.

/** Required-error icon in the top-right corner, centered on the first text line. */
export const StyledErrorIcon = styled.div(({ theme }) => ({
  position: "absolute",
  top: theme.spacing.md, // the textarea's paddingTop
  right: theme.spacing.sm, // same right inset as TextInput's error icon
  height: `calc(${theme.fontSizes.sm} * ${theme.lineHeights.inputWidget})`,
  display: "flex",
  alignItems: "center",
  color: theme.colors.redTextColor,
}))

export const StyledVisuallyHidden = styled.span(VISUALLY_HIDDEN_STYLES)
```

### Step 6: Tests (see §6), docs (§3), then `make check`

---

## 5. Decisions and trade-offs

1. **Error icon placement: absolute, top right, aligned with the first line.**
   TextInput uses a flex end enhancer in a single-row field. A textarea is
   multi-line, resizable, and has stretch, content, and pixel height modes.
   Making `StyledTextAreaRoot` a flex row would change the layout of every text
   area in every state, including `height: 100%` resolution for stretch and
   existing snapshots. An absolute icon with `position: relative` on the root
   changes nothing when there is no error. The required error only shows while
   the field is empty or whitespace, so overlap is limited to the placeholder.
   The error-only `paddingRight` on the textarea handles that. The resize grip
   (bottom right) and the `InputInstructions` (absolute, bottom right of the
   container) do not collide with a top-right icon, so the icon needs no
   `StyledInputInstructionsContainer`-style offset. One known edge case: the
   icon can overlap the top of a vertical scrollbar when whitespace-only content
   overflows. **Design may want to confirm this placement.** The alternative is
   a flex sibling column on the right.
2. **Ctrl/Cmd+Enter:** keep `useSubmitFormViaEnterKey` (TextArea is its only
   user) and pass a gated callback (`commitOrStage`). Plain Enter still inserts
   a newline. In a form, Ctrl+Enter stages and then calls `submitForm`, and the
   validator does the gating. There is no stale-error-prop problem like the one
   #17565 fixed for DateTimeInput: the hook never looks at error state, and
   `submitForm`'s return value already gates the submit.
3. **Validator registration:** register only when `inForm && element.required`,
   with `element.required` in the deps. This follows the sibling TextInput.
   DateTimeInput registers unconditionally. Both work; this one avoids a no-op
   validator on every in-form text area.
4. **session_state after a blocked commit (lesson from #17420 and #17565):**
   - Handled with a render-time check:
     `element.setValue && dirty && hasRequiredError` clears `dirty` and the error.
     `useUpdateUiValue` then repaints, including the same-value case.
   - It is scoped to the blocked, painted state. A non-required text area keeps
     today's "dirty edits win over script writes" behavior. So does an
     in-progress edit after a block, because typing clears `hasRequiredError`.
   - It must run before the `requiredFieldError` cleanup, so a rerun that both
     turns `required` off and writes session_state still resyncs.
   - A different incoming value follows the same effect-lag path as today's
     non-dirty setValue (one extra frame on the old value). There is no remount.
5. **`on_change="ignore"` composition:** nothing extra to do. A blocked commit
   never calls `setValueWithSource`, so the buffered value stays in
   WidgetStateManager. `updateWidgetMgrState` keeps adding `triggerRerun: false`
   for passing commits.
6. **`bind="query-params"`:** a blocked commit makes no `setStringValue`, so the
   URL is not written outside a form. Inside a form, keystrokes still stage into
   widget and URL state before submit, which the spec accepts as a caveat. The
   docstring is not updated for this, matching TextInput.
7. **Shared helper:** move `isRequiredEmptyText` instead of duplicating it or
   importing across widget folders. `StyledVisuallyHidden` is redeclared in
   TextArea's styled-components through `VISUALLY_HIDDEN_STYLES` (the
   BaseButton and Expander pattern), not imported from TextInput.
8. **AppTest:** no source change, because the proto passthrough exposes
   `.required`. This follows the earlier wave-1 widgets.

---

## 6. Test strategy

### Python unit tests (`lib/tests/streamlit/elements/text_area_test.py`)

This is a legacy class-based file. Use `@parameterized.expand` inside the
classes and plain pytest functions for AppTest.

- `test_just_label`: add `assert not c.required`.
- `test_required_sets_proto_field` (True/False).
- `test_required_is_in_unkeyed_widget_id`: IDs differ (patch
  `_register_element_id`, as in text_input_test).
- `test_required_not_in_keyed_widget_id`: same ID with a key. The docstring
  explains that unlike `max_chars`, `required` cannot make a stored value
  incompatible.
- `test_required_with_disabled_does_not_raise`: sets both fields.
- `TextAreaOnChangeModeTest.test_on_change_ignore_composes_with_required`: sets
  both `ignore_rerun` and `required`.
- `test_text_area_required_is_exposed_in_app_test` (standalone):
  `at.text_area[0].required is True`, value `""`. `input("Foo")` and then
  `set_value("")` still round-trip, because AppTest bypasses the browser check.
- The agent coverage test (`agent_spec_coverage_test.py`) passes automatically
  once `agent_props` reports `required`. Run it explicitly:
  `uv run pytest lib/tests/streamlit/elements/lib/agent_spec_coverage_test.py -k text_area`.

### Typing (`lib/tests/streamlit/typing/text_area_types.py`)

Add after the `disabled` section (`:89-94`):

```python
    # =====================================================================
    # Test required parameter (keyword-only)
    # =====================================================================

    assert_type(text_area("Enter text", required=True), str)
    assert_type(text_area("Enter text", required=False), str)
    assert_type(text_area("Enter text", value=None, required=True), str | None)
```

Add `required=True,` after `disabled=False,` in both "all parameters combined"
calls (`:171`, `:195`). Run `make python-types`.

### Frontend vitest

`TextArea.test.tsx` gets a new `describe("required")`. Use
`getProps({ required: true, default: "hello" })` where a prior accepted value
matters, and a real `WidgetStateManager` with a `sendRerunBackMsg` spy for form
cases.

1. No error on initial render (no `stTextAreaErrorIcon`, no `alert`).
2. `aria-required="true"` only when required (unmount, then render with
   `required: false`).
3. Shows the `stWidgetLabelRequired` marker for a visible label. Omits it for
   hidden and collapsed labels.
4. Blocks an empty blur outside a form:
   - `setStringValue` is not called with `""`.
   - The error icon is visible, `aria-invalid="true"`, and `aria-describedby`
     equals the alert's `id`.
   - The alert reads `This field is required.`
5. Blocks an empty Ctrl+Enter outside a form (`{Control>}{Enter}`). Add a Meta
   variant inside the existing "on mac" block if cheap.
6. Unedited empty blur and untouched Ctrl+Enter show no error.
7. Typing `x` and then clearing a field whose last accepted value is empty
   (default `""`) still blocks with no `setStringValue`.
8. Whitespace-only `"  \n "` is blocked with the required error.
9. Typing after a block hides the error (positive: error gone; negative: no
   commit yet). The next empty blur paints it again.
10. A non-empty commit after a block calls `setStringValue("abc", ...)` and
    clears the error.
11. Does not snap back on an ordinary rerender: rerender with
    `TextAreaProto.create({...element})` without `setValue`. The field stays
    `""`, the error stays, and `getStringValue` is still `"hello"`.
12. Applies a same-value session_state write after a block: rerender with
    `setValue: true, value: "hello"`. The field shows `"hello"` and the error is
    gone.
13. Applies a different-value session_state write after a block (`"Ada"`).
14. Clears a leftover error when `required` flips to False (no `aria-required`,
    no `aria-invalid`). A later empty blur then commits `""`.
15. Does not bring the error back when `required` goes back to True.
16. A programmatic refill clears a leftover form error. A programmatic
    fill-then-clear shows no error (form + `submitForm` + `setValue`, copied
    from TextInput).
17. A programmatic `setValue: ""` on a required field shows no error until the
    next commit.
18. Empty blur inside a form shows no error, and the value stages into form
    state.
19. Form submit with two empty required text areas: `sendRerunBackMsg` is not
    called, and there are two alerts and two error icons.
20. A failed required submit does not clear values (`setFormSubmitBehaviors("form", true)`,
    the typed value is kept, `formCleared` is not emitted).
21. Ctrl+Enter-to-submit on an untouched empty required form field
    (`allowFormEnterToSubmit` mocked true): `submitForm` is called once,
    `sendRerunBackMsg` is not, and the error is painted.
22. Ctrl+Enter-to-submit after typing a valid value submits once, with no
    error.
23. A successful `clear_on_submit` leaves the field empty without an error.
24. The validator is deregistered on unmount: a second `submitForm` after
    unmount sends a rerun.
25. No validator is registered when `required` is false, so an in-form submit
    goes through.

In the `describe("on_change='ignore' mode")` block:

26. Keeps the last accepted ignore value when a required empty commit is
    blocked. Type `world` and Ctrl+Enter (asserts `triggerRerun: false`), clear,
    blur. Then: no `setStringValue("")`, `getStringValue` is `"world"`, the
    error shows, and after `flushScheduledRerun` no rerun was sent.

In the `describe("TextArea query param binding")` block:

27. A blocked empty commit with `queryParamKey` set. The non-empty commit called
    `setStringValue("hello2")`, there is no `setStringValue("")`, and the error
    shows.

`requiredField.test.ts`: the moved `isRequiredEmptyText` cases
(`null`, `""`, `"   "`, `"\t\n"` are empty; `"a"`, `" a "`, `"0"` are not).

Run with `cd frontend && yarn test lib/src/components/widgets/TextArea lib/src/components/widgets/BaseWidget lib/src/components/widgets/TextInput`.

### E2E (`e2e_playwright/st_text_area.py` + `_test.py`)

App additions, appended after the "Apply ignore text area" button, which reuses
the existing `Runs:` counter:

```python
st.markdown("Required text areas:")

with st.form("required_text_area_form", clear_on_submit=True):
    st.text_area("Required message", key="required_message", required=True)
    st.text_area("Required details", key="required_details", required=True)
    required_form_submitted = st.form_submit_button(
        "Submit required text area form"
    )
st.write("required form submitted:", required_form_submitted)
st.write("required message:", st.session_state.get("required_message", ""))

required_notes = st.text_area("Required notes", key="required_notes", required=True)
st.write("required notes:", required_notes)
```

Bump `NUM_TEXT_AREAS` from 29 to 32. Existing `stForm.nth(2)` and
`stHorizontalBlock.nth(1)` locators are unaffected because the new elements are
appended at the end. Use `get_element_by_key` for the new widgets.

`test_text_area_required_blocks_empty_commits_and_form_submits(app)`, a single
aggregated scenario:

1. Initial state: `Runs: 1`, no `stTextAreaErrorIcon`, the textarea has
   `aria-required="true"`, and `stWidgetLabelRequired` is visible.
2. Click submit. Both form fields show the error icon and the alert
   `This field is required.` The output still reads `required form submitted: False`
   and `Runs: 1`.
3. Fill the message and click submit. The message has no error, details still
   has one, and the run count is still 1.
4. Fill details and press `Control+Enter` (Ctrl+Enter submits the form). The
   output reads `submitted: True` and `required message: ...`, `Runs: 2`, and
   no error icons remain.
5. Standalone field: fill `select 1` and press `Control+Enter`. The output reads
   `required notes: select 1` and `Runs: 3`.
6. Clear the field and blur. The error icon and alert show, and the output still
   reads `required notes: select 1` and `Runs: 3`.
7. Click "Apply ignore text area" (a rerun from another widget). The output
   reads `Runs: 4`. The notes textarea still `to_have_value("")`, the error icon
   is still visible, and the output reads `required notes: select 1`. This
   checks the no-snap-back rule.

`test_text_area_required_marker_and_error_rendering(themed_app, assert_snapshot)`:
on `required_notes`, snapshot `st_text_area-required_marker`, then fill, press
Ctrl+Enter, `wait_for_app_run`, clear, blur, expect the error icon, and snapshot
`st_text_area-required_error`.

Run with `make run-e2e-test e2e_playwright/st_text_area_test.py`, after
`make frontend-fast`. Snapshots come from CI.

---

## 7. Lessons from later PRs to apply from the start

- Use the shared `requiredFieldError` and `REQUIRED_FIELD_MESSAGE` (#17345). Do
  not hardcode the string.
- Run the required check **before** any same-value or dedup short-circuit
  (#16956, `TextInput.tsx:439-444`).
- Clear the stored `hasRequiredError` during render once the mask hides it, so a
  stale error never comes back (#16956, #17345).
- Gate Enter-to-submit on the actual commit or `submitForm` result, not on a
  stale error prop (#17565). TextArea's hook already does this, so do not add
  error-prop gating.
- An authoritative session_state write must repaint a blocked empty field, even
  with an unchanged value. An ordinary rerun must not (#17420, #17565).
- Composition with `on_change="ignore"`: the blocked value never reaches
  WidgetStateManager. Test it explicitly (#16956, #17565).
- Composition with a query-param binding: no empty write on a block. Test it
  explicitly (#17565).
- Report `required` in `agent_props`. The coverage test enforces it.
- Update the embedded skill references `session-state.md` and `performance.md`
  (#16956, #17565). In `performance.md:332`, change
  "`st.text_area` and `st.chat_input`: `max_chars`." to
  "`st.text_area`: `required` and `max_chars`. `st.chat_input`: `max_chars`."
  In `session-state.md:85`, add `st.text_area` to the `required (...)` list.

---

## 8. Open questions

1. **Error icon placement in a textarea** (top-right absolute, centered on the
   first line). This is the main visual decision. Confirm it with design, or
   accept it based on the PR snapshots.
2. **Likely TextInput gap (from reading the code; not verified by running it):**
   outside a form, after a blocked empty commit TextInput keeps `dirty`, so a
   later session_state write updates `value` but `useUpdateUiValue` skips the
   repaint. The field then stays empty with the error. TextArea handles this
   (decision 4). TextInput may want the same fix as a follow-up. Keep it out of
   this PR, except for the `isRequiredEmptyText` import move.
3. **Validator closure vs. refs.** The plan uses the render closure for
   simplicity. Switch to `uiValueRef` and `dirtyRef` if review prefers exact
   parity with TextInput.
