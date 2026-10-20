# Implementation plan: `required` parameter for `st.datetime_input`

Branch: `feature/datetime-input-required`.
Spec: `specs/2026-08-18-required-widgets/product-spec.md` (Wave 1 typed widget; empty means `None`).
Closest sibling: #17165 `st.date_input` (`git show 7ac5f83ca5`). Also #16956 (text_input), #17023 (number_input),
#17345 (shared `requiredField.ts`), #17267 (`on_change="ignore"` for datetime_input).

---

## 1. Feature requirements for `st.datetime_input`

API: keyword-only `required: bool = False`, placed right after `disabled` (same slot as `st.date_input`).
Return types do **not** narrow (`datetime` for non-None defaults, `datetime | None` for `value=None`).

| Moment | Behavior when `required=True` and the value is empty (`None`) |
| --- | --- |
| Initial render | No error, no `aria-invalid`. Returns the empty default. |
| Unedited empty blur / Enter outside a form (focus, then Tab/click away, or Enter on an untouched empty field) | No error, no write. |
| Edit, then commit empty **outside** a form (clear all segments then blur / Escape / Tab / Enter / outside click) | **Blocked**: no `setStringArrayValue([])`, no rerun, no URL write. Field stays visually empty with the error (`This field is required.`, red chrome, error icon + tooltip, visually-hidden `role="alert"`, `aria-invalid`). WM value / `st.session_state[key]` keep the last accepted value. A rerun from another widget must not snap the field back to the stored value. |
| Empty blur **inside** a form (no Enter-submit) | No error. Empty value stages into the form (`skipRequired`), like `validate`. |
| Form submit (button or Enter with `enter_to_submit=True`) with the field empty | Submit aborted (no rerun, no `clear_on_submit`). Every failing field shows its error (validators don't short-circuit). |
| Non-empty commit | Range check (min/max) as today, then commit. Commit follows `on_change` (`"rerun"`, callable, or `"ignore"` → `triggerRerun: false`). |

Additional requirements:

- **`(required)` marker**: append via shared `WidgetLabel required` (only when `label_visibility="visible"`).
  Hidden/collapsed labels rely on `aria-required="true"`.
- **`aria-required="true"`** on the field wrapper (`stDateTimeInputField`) and on the segment group
  (`ReorderedSegments` already supports `required`).
- **Hide the explicit empty-commit control**: the clear X (`stDateTimeInputClearButton`) is not rendered when
  `required=True`. Keyboard emptying (Backspace on every segment) stays allowed (typed widget).
- **`required` does not change defaults**: `value="now"` still starts at now; `value=None` + `required=True`
  is the empty-required field.
- **Non-empty default + full keyboard clear** reverts locally to the committed value (today's non-clearable
  behavior), no error, no write — even when required.
- **Leftover chrome clears** when `required` flips `True → False` on a keyed widget (no remount), or when
  `st.session_state[key]` fills the field; it must not resurrect when `required` flips back on.
- **Programmatic `st.session_state[key] = None`** is allowed; the error appears only on the next user
  commit/submit.
- **`on_change="ignore"` composition** (spec "Relationship to on_change='ignore'"; diverges from the spec's
  "datetime has no ignore" note because #17267 shipped it): `required` runs first; a blocked empty value must
  not replace an unflushed ignore value (WM keeps it, flushed on the next rerun); a passing commit follows
  `on_change`. Inside a form, ignore is a no-op as today.
- **`bind="query-params"`**: a blocked empty commit must not write an empty value into the URL. Query-param
  `clearable` keeps following the default (`element.default.length === 0`), not requiredness.
- **Widget identity**: `required` hashed into the unkeyed ID; **not** added to `key_as_main_identity`
  (which stays `{"format", "step"}`).
- **Client-side only**; docstring note says it can be bypassed. `disabled=True` does not raise.
- **Metrics**: nothing to add. `gather_metrics("datetime_input")` records every passed kwarg
  (`lib/streamlit/runtime/metrics_util.py:503-509`), so `required=True` usage is tracked automatically.
  None of the sibling PRs touched metrics.
- **AppTest**: no change. None of the siblings added a `required` field to their AppTest nodes, and
  `Element.__getattr__` falls through to the proto (`lib/streamlit/testing/v1/element_tree.py:445`), so
  `at.datetime_input[0].required` already works. Optional: one assertion in the Python tests (see §6).

---

## 2. Existing patterns to mirror (with references)

### 2.1 Backend (`lib/streamlit/elements/widgets/time_widgets.py`)

`st.date_input` (#17165):

- Overloads + main signature get `required: bool = False` after `disabled` (e.g. `time_widgets.py:1689`,
  `:1711`, `:1735`, `:1757`), and `_date_input` takes it too (`:2076`).
- Docstring block (`time_widgets.py:1899-1920`):

  ```text
  required : bool
      An optional boolean that requires a non-empty value if set to
      ``True``. The default is ``False``. If this is ``True``, empty
      values cannot be submitted.

      Outside a form, clearing the field does not rerun the app, and
      the last committed value is kept. Inside a form, submission is
      blocked until the field has a value. The widget still returns
      its default value until the user provides input.

      ``required=True`` does not change the widget's default. A date
      input still starts at today unless you pass ``value=None``. ...

      .. note::
         This check runs in the user's browser and can be bypassed.
         If requiredness is security-relevant, you must also check the
         value on the server (in your app code) after it is submitted.
  ```

- Identity (`time_widgets.py:2124-2141`):

  ```python
  element_id = compute_and_register_element_id(
      "date_input",
      user_key=key,
      # When a key is set, only format stays in the widget identity, so a
      # format change resets the widget. min_value and max_value can
      # change without remounting. `required` is hashed only for unkeyed
      # widgets: toggling it cannot make a stored value incompatible, so
      # it is omitted from keyed identity.
      key_as_main_identity={"format"},
      ...,
      required=required,
  )
  ```

- Proto: `date_input_proto.required = required` (`time_widgets.py:2176`).

Current datetime code to change:

- Overloads `time_widgets.py:1181-1201` (`value: None`) and `:1203-1223`; main `:1225-1245`.
- Docstring `disabled` entry `:1374-1376`, `label_visibility` follows at `:1378`.
- Call into `_datetime_input` `:1474-1493`; `_datetime_input` signature `:1495-1515`.
- ID computation `:1549-1565` (`key_as_main_identity={"format", "step"}` with a comment at `:1552-1554`).
- Proto assignments `:1596-1621` (next to `disabled` at `:1607` / `ignore_rerun` at `:1620-1621`).

### 2.2 Proto

`proto/streamlit/proto/DateTimeInput.proto:36-43` ends with `bool ignore_rerun = 16; // Next: 17`.
Mirror `DateInput.proto:43-45`:

```proto
  // If true, empty values cannot be committed (client-side).
  bool required = 17;
  // Next: 18
```

### 2.3 Frontend shared pieces (already exist; reuse as-is)

- `frontend/lib/src/components/widgets/BaseWidget/requiredField.ts:22` `REQUIRED_FIELD_MESSAGE` and
  `:34-42` `requiredFieldError(required, hasRequiredError, isEmpty)`.
- `WidgetLabel` `required` prop (`BaseWidget/WidgetLabel.tsx:38-41`, marker at `:83-91`,
  test id `stWidgetLabelRequired`).
- `ReorderedSegments` `required` prop → `aria-required` on the segment group
  (`DateInput/ReorderedSegments.tsx:68-86`). DateTimeInput already renders
  `<ReorderedSegments format={format} includeTime />` (`SingleDateTimeInput.tsx:939`); just pass `required`.
- `WidgetStateManager.addFormSubmitValidator/removeFormSubmitValidator` (`WidgetStateManager.ts:398-413`);
  `submitForm` runs every validator, then aborts (`:436-443`) — before `clear_on_submit` or any rerun.

### 2.4 `DateInput.tsx` (post-#17165) — the parent-side pattern

State/refs (`DateInput.tsx:82-90`):

```ts
const [error, setError] = useState<string | null>(null)
const [dirty, setDirty] = useState(false)
const [hasRequiredError, setHasRequiredError] = useState(false)
const [formResetKey, setFormResetKey] = useState(0)
const formSubmitValidatorRef = useRef<() => boolean>(() => true)
const lastWrittenIsoRef = useRef<string[] | undefined>(undefined)
const pendingIsoRef = useRef<string[]>([])
```

Form clear resets those refs (`:96-104`). Lazy init during render (`:138-141`). Clear-control split (`:163-168`):

```ts
// Hide the clear X when required. Keyboard emptying still notifies the
// parent when the default is empty (`allowEmptyCommit`); non-empty defaults
// revert locally.
const defaultEmpty = element.default.length === 0
const allowEmptyCommit = defaultEmpty && !disabled
const clearable = allowEmptyCommit && !element.required
```

Single commit funnel, required first, then range, sync WM write in a form (`:196-284`):

```ts
const commitIsoValue = useCallback(({ isoValues, fromUser, skipRequired = false }) => {
  const isEmpty = isRequiredEmptyDateValue(isoValues, element.isRange)
  if (element.required && isEmpty && !skipRequired) {
    setHasRequiredError(true); setDirty(true); setError(null)
    return false
  }
  ... range validation → setError(...) / return false ...
  setHasRequiredError(false); setError(null)
  lastWrittenIsoRef.current = written; pendingIsoRef.current = written
  setValueWithSource({ value: written, fromUser })
  if (inForm) updateWidgetMgrState(element, widgetMgr, { value: written, fromUser }, fragmentId)
  setDirty(...)
  return true
}, [...])
```

Change handlers pass `skipRequired: inForm` (`:287-296`). `handleEdit` (`:324-328`) records pending and clears
the flag; `handleClose` (`:335-346`) restores pending to last written. Incoming `setValue` is authoritative
(`:348-368`). Derived error (`:370-378`):

```ts
const requiredError = requiredFieldError(
  element.required,
  hasRequiredError,
  isRequiredEmptyDateValue(pendingIsoRef.current, element.isRange)
)
if (hasRequiredError && requiredError === null) {
  setHasRequiredError(false)
}
const displayedError = requiredError ?? error
```

Validator assigned during render (`:380-414`) and registered once per in-form widget (`:416-427`):

```ts
useEffect(() => {
  if (!inForm) return undefined
  const validator = (): boolean => formSubmitValidatorRef.current()
  widgetMgr.addFormSubmitValidator(element.formId, element.id, validator)
  return () => { widgetMgr.removeFormSubmitValidator(element.formId, element.id) }
}, [element.formId, element.id, inForm, widgetMgr])
```

`WidgetLabel ... required={element.required}` (`:477`); children get `clearable`, `allowEmptyCommit`,
`required`, `onEdit`, `error={displayedError}`, `formCommit={inForm ? handleSingleChange : undefined}`
(`:509-531`).

### 2.5 `SingleDateInput.tsx` (post-#17165) — the child-side pattern

- `aria-required={required ? true : undefined}` on `StyledDateInputWrapper` (`SingleDateInput.tsx:789`).
- `validationBehavior="aria"` on the `DateField` with a comment (`:806-810`).
- `<ReorderedSegments format={format} required={required} />` (`:818`).
- `hasEditedRef` so a full clear after an edit still notifies the parent even when pending equals the empty
  committed value (diff of `7ac5f83ca5`, `shouldNotifySinglePending`).
- Full clear with `allowEmptyCommit=false` reverts locally (`field.cleared && !allowEmptyCommit`).

### 2.6 `on_change="ignore"` composition (all three siblings, same mechanism)

Ignore is implemented only in `updateWidgetMgrState` (`triggerRerun: false`):
`DateTimeInput/dateTimeInputUtils.ts:357-367`, `DateInput.tsx:571-579`, `NumberInput/utils.ts:236`,
`TextInput.tsx:893`. A blocked required commit returns before `setValueWithSource`/`updateWidgetMgrState`,
so the unflushed ignore value stays in WM. Each sibling has the test
`"keeps the last accepted ignore pending value when a required empty commit is blocked"`
(e.g. `NumberInput.test.tsx:2551-2582`). No extra code is needed; only the test.

### 2.7 How DateTimeInput differs from DateInput (why not a straight copy)

- **Value type**: `string | null` (single only; `is_range` is always `False` in the backend,
  `time_widgets.py:1612`). Empty = `null`. Don't reuse `isRequiredEmptyDateValue` (array/range semantics).
  Use `iso === null` inline. No new util needed.
- **Value identity is stable**: `useBasicWidgetState` returns the primitive string
  (`useBasicWidgetState.ts:125-127`), and `currentValue = useMemo(() => isoToCalendarDateTime(value), [value])`
  (`DateTimeInput.tsx:121`). Consequences:
  - A sibling rerun never changes `currentValue`'s identity, so the child's `prevValue !== value` sync
    (`SingleDateTimeInput.tsx:211-221`) does **not** snap an emptied field back. DateInput's
    `suppressCommittedSync`/`dirty` machinery is **not needed**.
  - A same-value programmatic `setValue` after a blocked commit does **not** reach the child either, so the
    field would stay empty. This needs an explicit resync signal (see §4 step 5).
- **Single commit funnel in the child**: `commitOrRevert` (`SingleDateTimeInput.tsx:324-398`) reads the
  rendered segments (`getSegmentState`) and handles partial entry, date+popover-time completion, range
  revert, and dedupe (`lastCommittedRef`). Today it calls **both** `onChangeRef.current(pending)` and
  `formCommitRef.current?.(pending)` (`:393-394`). `handleClear` (`:595-601`) and `handlePaste` (`:634-652`)
  do the same.
- **Enter commits and can submit the form**: `handleFieldKeyDown` Enter → `commitOrRevert({popoverStaysOpen:
  true})` then `if (valid && !error) formSubmit?.()` (`:694-706`). The submit validator therefore runs in the
  **same event** as the commit, so it must read refs, not render-captured state.
- **Popover TimeField** (`:1037-1069`) can hold a time before a date exists (`pendingTime`). It is a display
  buffer and is discarded on dismissal (`:349-353`).
- **React Aria DateField events**: per existing comments and tests, the DateField does not emit `onChange`
  for partial entry or for clearing a single segment of a complete value (`displayValue` keeps the old value;
  see test `"still reverts when one segment of an existing value is cleared"`,
  `DateTimeInput.test.tsx:2558-2599`). A full clear does reach `handleFieldChange(null)` (DateInput relies on
  this). The DOM (`getSegmentState`) stays the source of truth at commit time. Verify this early in Vitest.

---

## 3. Files to create / modify

Backend / proto:

- `proto/streamlit/proto/DateTimeInput.proto` — `bool required = 17;`, `// Next: 18`. Then `make protobuf`.
- `lib/streamlit/elements/widgets/time_widgets.py` — overloads, main signature, docstring, `_datetime_input`
  signature, ID kwargs + comment, proto field.

Frontend:

- `frontend/lib/src/components/widgets/DateTimeInput/DateTimeInput.tsx` — required state, commit funnel,
  validator, label marker, clear-control split, resync on incoming `setValue`.
- `frontend/lib/src/components/widgets/DateTimeInput/SingleDateTimeInput.tsx` — new props (`allowEmptyCommit`,
  `required`, `onEdit`), drop `formCommit`, `hasEditedRef`, `aria-required`, `validationBehavior="aria"`,
  `ReorderedSegments required`, single commit call per path. Optionally rename `formResetKey` → `resetKey`.
- No changes expected to `dateTimeInputUtils.ts` (ignore handling already lives in `updateWidgetMgrState`).
- No changes to `BaseWidget/*`, `ReorderedSegments.tsx`, `DateInput/*`.

Tests:

- `lib/tests/streamlit/elements/datetime_input_test.py` — proto marshal, identity, defaults, composition.
- `lib/tests/streamlit/typing/datetime_input_types.py` — `required` assertions.
- `frontend/lib/src/components/widgets/DateTimeInput/DateTimeInput.test.tsx` — new `describe("required")`.
- `e2e_playwright/st_datetime_input.py` — required widgets (form, standalone, hidden label).
- `e2e_playwright/st_datetime_input_test.py` — scenario test + snapshot test; `NUM_DATETIME_INPUTS` 21 → 24.
- Optional: move `_clear_date_segments` from `e2e_playwright/st_date_input_test.py:1188-1198` into
  `e2e_playwright/shared/app_utils.py` (for example `clear_date_segments(field: Locator)` using
  `field.page`) and reuse it in both test files. Otherwise copy it locally.
- Snapshots (12 new PNGs, generated by CI, then pulled with `make update-snapshots`):
  `e2e_playwright/__snapshots__/linux/st_datetime_input_test/st_datetime_input-required_marker[{light,dark}_theme-{chromium,firefox,webkit}].png`
  and `st_datetime_input-required_error[...]`.

Docs / embedded skill:

- `lib/streamlit/.agents/skills/developing-with-streamlit/references/session-state.md:85` — add
  `st.datetime_input` to the `required` list: `` `required` (`st.text_input`, `st.number_input`, `st.date_input`, `st.datetime_input`) ``.
- `lib/streamlit/.agents/skills/developing-with-streamlit/references/performance.md:334` — currently
  `` `st.date_input` and `st.datetime_input`: `min_value` and `max_value`. `st.datetime_input` also takes `step`. ``
  #17165 missed this line for date_input. Update it to
  `` `st.date_input` and `st.datetime_input`: `min_value`, `max_value`, and `required`. `st.datetime_input` also takes `step`. ``

---

## 4. Ordered implementation steps

### Step 0 — Environment

- Run `make frontend-init` (or `make init`) before Vitest/tsc/lint. Run `make protobuf` after the proto edit.

### Step 1 — Proto

Add the field as in §2.2. Run `make protobuf`.

### Step 2 — Backend (`time_widgets.py`)

1. Add `required: bool = False,` after `disabled: bool = False,` in both overloads (`:1196`, `:1218`), the
   main signature (`:1240`) and `_datetime_input` (`:1509`).
2. Docstring: insert after the `disabled` entry (`:1374-1376`):

   ```text
   required : bool
       An optional boolean that requires a non-empty value if set to
       ``True``. The default is ``False``. If this is ``True``, empty
       values cannot be submitted.

       Outside a form, clearing the field does not rerun the app, and
       the last committed value is kept. Inside a form, submission is
       blocked until the field has a value. The widget still returns
       its default value until the user provides input.

       ``required=True`` does not change the widget's default. A
       datetime input still starts at the current date and time unless
       you pass ``value=None``. Use ``value=None`` together with
       ``required=True`` for an empty required field.

       .. note::
          This check runs in the user's browser and can be bypassed.
          If requiredness is security-relevant, you must also check the
          value on the server (in your app code) after it is submitted.
   ```

   Per the spec's docs checklist, do not mention `on_change="ignore"` composition here.
3. Forward `required=required` in the `self._datetime_input(...)` call (`:1475-1493`).
4. ID computation (`:1549-1565`): add `required=required` and extend the comment:

   ```python
   # When a key is set, format and step stay in the widget identity,
   # so a format change resets the widget and a new step invalidates
   # the current selection. `required` is hashed only for unkeyed
   # widgets: toggling it cannot make a stored value incompatible, so
   # it is omitted from keyed identity.
   key_as_main_identity={"format", "step"},
   ```

5. Proto: `date_time_input_proto.required = required` next to `disabled` (`:1607`).

### Step 3 — Python unit + typing tests

See §6.1/§6.2. Run `uv run pytest lib/tests/streamlit/elements/datetime_input_test.py` and `make python-types`.

### Step 4 — `SingleDateTimeInput.tsx` (child)

1. **Props** (`:104-129`):
   - Add `allowEmptyCommit: boolean` (JSDoc: "When true, a full keyboard clear commits empty instead of
     reverting. True for empty defaults that are not disabled, including required fields.").
   - Add `required: boolean`.
   - Add `onEdit: (iso: string | null) => void` (JSDoc: "Reports the value the field now shows, before it
     is committed").
   - **Remove `formCommit`**. The parent's commit funnel performs the synchronous in-form WM write, so the
     child calls exactly one handler per commit (see decision D4). Keep `clearable` (it now means
     "render the clear X").
   - Update `formResetKey` JSDoc if it is reused for the setValue resync (step 5). Better: rename it to
     `resetKey` in both files and update the comments at `:223-250`, `:414-430`, `:920-926`, `:1047-1051`.
2. **`hasEditedRef`** (`useRef(false)`): set to `true` in `handleFieldChange` (any value, including `null`),
   `handleCalendarChange`, `applyStepSnap` (when it snaps), and `handlePopoverTimeChange` **only when it
   merges into an existing date** (a popover-only time with no date is not a value; see D2). Reset to
   `false` after a notify in `commitOrRevert`, in the revert branches, in `handleClear`, in `handlePaste`,
   in the reset-key branch (`:229-250`) and in the `prevValue !== value` branch (`:211-221`).
3. **`onEdit` calls**: after each `setDisplayValue(x)` in `handleFieldChange`, `handleCalendarChange`,
   `applyStepSnap`, and the merge branch of `handlePopoverTimeChange`, call
   `onEdit(x ? calendarDateTimeToIso(x) : null)` (import `calendarDateTimeToIso`). Add `onEdit` to the
   dependency arrays.
4. **`commitOrRevert`** (`:324-398`):
   - Replace `(isFullyCleared && !clearable)` (`:361`) with `(isFullyCleared && !allowEmptyCommit)`.
     Clearing a non-empty default still reverts, even when required.
   - Revert branches: also reset `hasEditedRef.current = false`.
   - Replace `if (dateTimesEqual(pending, value)) return true` (`:377`) with:

     ```ts
     // A required field that was edited and then fully cleared must still
     // notify the parent, even though empty equals the empty committed value,
     // so the parent can block the commit and paint the required error.
     // Optional fields skip the notify: nothing changed, and a same-value
     // write would schedule a rerun.
     const clearedAfterEdit =
       required && isFullyCleared && hasEditedRef.current
     if (dateTimesEqual(pending, value) && !clearedAfterEdit) return true
     ```

   - Keep the `lastCommittedRef` dedupe as is. It also dedupes a blocked commit's second pass (outside
     click on pointerdown, then blur).
   - Replace `onChangeRef.current(pending); formCommitRef.current?.(pending)` (`:393-394`) with
     `hasEditedRef.current = false; onChangeRef.current(pending)`.
   - Add `allowEmptyCommit` and `required` to the deps; drop `clearable`.
5. **`handleClear`** (`:595-601`) and **`handlePaste`** (`:634-652`): drop the `formCommitRef.current?.(...)`
   calls (parent does the sync write) and reset `hasEditedRef`. Remove `formCommitRef` (`:286-287`).
6. **JSX**:
   - `StyledDateInputWrapper` (`:904-915`): add `aria-required={required ? true : undefined}`.
   - `DateField` (`:919-938`): add `validationBehavior="aria"` with the DateInput comment
     (`SingleDateInput.tsx:806-810`).
   - `<ReorderedSegments format={format} includeTime required={required} />` (`:939`).
   - The clear button condition (`:958`) keeps using `clearable` (now `allowEmptyCommit && !required`).
   - Do **not** add `aria-required` to the popover TimeField. It is a helper control inside the dialog,
     not the field (D7). It keeps `isInvalid={!!error}` / `aria-describedby`, so it reflects the required
     error like it does the range error today.

### Step 5 — `DateTimeInput.tsx` (parent)

Replace the commit plumbing with a DateInput-style funnel adapted to `string | null`.

```tsx
const [error, setError] = useState<string | null>(null)
const [hasRequiredError, setHasRequiredError] = useState(false)
const [resetKey, setResetKey] = useState(0) // was formResetKey
const formSubmitValidatorRef = useRef<() => boolean>(() => true)
/** Last value accepted by a commit, session_state, or form clear. */
const lastWrittenIsoRef = useRef<string | null | undefined>(undefined)
/** The value the field currently shows (edits, commits, blocked attempts). */
const pendingIsoRef = useRef<string | null>(null)
```

1. **Form clear** (`:79-82`): mirror `DateInput.tsx:96-104`. Set both refs to
   `getDefaultStateFromProto(element)` and call `setHasRequiredError(false)`, `resetError()`,
   `setResetKey(k => k + 1)`. Deps: `[element, resetError]`.
2. **Lazy ref init** after `useBasicWidgetState` (like `DateInput.tsx:138-141`):

   ```ts
   if (lastWrittenIsoRef.current === undefined) {
     lastWrittenIsoRef.current = value
     pendingIsoRef.current = value
   }
   ```

3. **Clear-control split** (replace `:123`):

   ```ts
   // Hide the clear X when required. Keyboard emptying still commits (and is
   // blocked by `required`) when the default is empty; non-empty defaults
   // revert locally.
   const allowEmptyCommit = element.default.length === 0 && !disabled
   const clearable = allowEmptyCommit && !element.required
   ```

   Leave `queryParamBinding.clearable` (`:88`) as is and add the DateInput comment
   `// Query-param emptiness follows the default, not requiredness.`
4. **Commit funnel** (replace `handleChange` `:142-165` and delete `handleFormCommit` `:188-200`):

   ```ts
   /**
    * Writes a value after required-then-range checks. Returns false without
    * writing when either check fails. `skipRequired` stages an empty in-form
    * value so the submit validator can still paint the required error.
    */
   const commitIsoValue = useCallback(
     ({ iso, fromUser, skipRequired = false }: {
       iso: string | null; fromUser: boolean; skipRequired?: boolean
     }): boolean => {
       if (element.required && iso === null && !skipRequired) {
         // The attempted value is what the field shows, even when the
         // DateField did not report the clear through onEdit.
         pendingIsoRef.current = null
         setHasRequiredError(true)
         setError(null)
         return false
       }
       if (iso !== null) {
         const dt = isoToCalendarDateTime(iso)
         if (!dt) return false
         const errorType = validateDateTime(dt, minDateTime, maxDateTime)
         if (errorType) {
           setError(buildErrorMessage(errorType))
           return false
         }
       }
       setHasRequiredError(false)
       setError(null)
       lastWrittenIsoRef.current = iso
       pendingIsoRef.current = iso
       setValueWithSource({ value: iso, fromUser })
       // Inside a form, write synchronously so a submit in the same event
       // (Enter-to-submit, or blur before the submit click) sees the value.
       // Form widget writes do not schedule a rerun.
       if (inForm) {
         updateWidgetMgrState(element, widgetMgr, { value: iso, fromUser }, fragmentId)
       }
       return true
     },
     [buildErrorMessage, element, fragmentId, inForm, maxDateTime, minDateTime, setValueWithSource, widgetMgr]
   )

   const handleChange = useCallback(
     (dt: CalendarDateTime | null): void => {
       commitIsoValue({
         iso: dt ? calendarDateTimeToIso(dt) : null,
         fromUser: true,
         skipRequired: inForm,
       })
     },
     [commitIsoValue, inForm]
   )
   ```

   Move `const inForm = ...` above these callbacks. The write count per in-form commit stays at **2**
   (sync write plus the `useBasicWidgetClientState` effect write), which the "Dedup guard" tests assert
   (`DateTimeInput.test.tsx:1169-1175`).
5. **Edits, close/revert, and incoming `setValue`**:

   ```ts
   const handleEdit = useCallback((iso: string | null): void => {
     pendingIsoRef.current = iso
     setHasRequiredError(false)
   }, [])

   // Existing handleClose (:179-185), extended like DateInput.tsx:335-346.
   const handleClose = useCallback((shouldClearError?: boolean): void => {
     if (!shouldClearError) return
     pendingIsoRef.current = lastWrittenIsoRef.current ?? null
     setHasRequiredError(false)
     resetError()
   }, [resetError])

   // Incoming setValue (session_state / script) is authoritative, even when it
   // equals the last accepted value: a blocked empty commit leaves the field
   // empty, and the same ISO string keeps `currentValue` identity, so the
   // child would not repaint without a reset.
   const incomingSetValue = element.setValue
   const protoIso = getCurrStateFromProto(element)
   useEffect(() => {
     if (incomingSetValue) {
       const displayDiverged = pendingIsoRef.current !== protoIso
       lastWrittenIsoRef.current = protoIso
       pendingIsoRef.current = protoIso
       setHasRequiredError(false)
       if (displayDiverged && protoIso === value) {
         setResetKey(k => k + 1)
       }
       return
     }
     const lastWritten = lastWrittenIsoRef.current
     if (lastWritten !== undefined && value !== lastWritten) {
       lastWrittenIsoRef.current = value
       pendingIsoRef.current = value
       setHasRequiredError(false)
     }
   }, [incomingSetValue, protoIso, value])
   ```

   Ordering note: `useBasicWidgetState`'s own `setValue` effect (declared earlier, `useBasicWidgetState.ts:366-385`)
   runs first and sets `element.setValue = false`. This effect still sees `incomingSetValue === true` from
   the render closure, as in DateInput. Only bump the reset key when the string is unchanged **and** the
   display diverged. A different string already repaints through `prevValue !== value`, and bumping on every
   `setValue` would remount the field (and move focus) on apps that assign session state every rerun.
6. **Derived error** (like `DateInput.tsx:370-378`):

   ```ts
   const requiredError = requiredFieldError(
     element.required,
     hasRequiredError,
     pendingIsoRef.current === null
   )
   if (hasRequiredError && requiredError === null) {
     setHasRequiredError(false)
   }
   const displayedError = requiredError ?? error
   ```

7. **Form-submit validator** (registered for every in-form datetime input, like `DateInput.tsx:416-427`).
   It reads refs, not `value`/state, because Enter-to-submit runs it in the same event as the commit:

   ```ts
   /** Returns false to abort the form submit, painting the required error. */
   formSubmitValidatorRef.current = () => {
     if (!element.required) return true
     const lastWritten = lastWrittenIsoRef.current ?? null
     // Non-clearable fields revert a full clear locally instead of committing it.
     const pending =
       pendingIsoRef.current === null && !allowEmptyCommit
         ? lastWritten
         : pendingIsoRef.current
     if (pending !== lastWritten) {
       // An edit that never went through blur/Enter (e.g. a programmatic submit).
       return commitIsoValue({ iso: pending, fromUser: true })
     }
     if (pending === null) {
       pendingIsoRef.current = null
       setHasRequiredError(true)
       return false
     }
     return true
   }
   ```

   Returning `true` right away for non-required fields keeps today's submit behavior unchanged for them
   (they had no validator before). Registering for all in-form inputs keeps keyed `required` toggles working
   without re-registering.
8. **JSX**: `WidgetLabel ... required={element.required}`; pass `clearable`, `allowEmptyCommit`,
   `required={element.required}`, `onEdit={handleEdit}`, `error={displayedError}`, `resetKey`; drop
   `formCommit`. Keep `formSubmit={allowEnterToSubmit ? handleFormSubmit : undefined}`.

### Step 6 — Frontend tests, then e2e, then docs

See §6.3–§6.4. Run `cd frontend && yarn test lib/src/components/widgets/DateTimeInput`, then `make frontend-types`,
`make frontend-lint`, `make frontend-knip`, then `make frontend-fast` + `make run-e2e-test st_datetime_input_test.py`.
Finish with `make check`.

---

## 5. Key decisions and trade-offs

- **D1. Empty vs. incomplete.** Only `None` is "empty" for `required`. A partially filled datetime (date
  without time, time without date, or one cleared segment of an existing value) is **incomplete**: today's
  `commitOrRevert` never commits it. It reverts to the committed value (or leaves the inline draft on screen,
  `"keeps an inline time that is still on screen after dismissal"`), calls `onClose(true)`, and shows **no
  required error**. This matches DateInput single mode, where partial segments revert without the error.
  Inside a form, an incomplete-only field still fails submit, because the validator gates on the committed
  value (`null`). The existing "date typed inline plus time given in the popover" completion
  (`completeFromVisibleParts`) is a non-empty commit and passes `required`.
- **D2. Popover TimeField.** It does not change commit gating. A time set in the popover with no date is a
  display buffer (`pendingTime`). Dismissal discards it, it never sets `hasEditedRef`, and it shows no
  required error outside a form. With a date present, a popover time edit is a normal edit (`onEdit` +
  `hasEditedRef`). The required error also marks the popover TimeField invalid, as the range error already does.
- **D3. "Cleared after edit" notify is gated on `required`.** DateInput notifies for every empty-default field
  (`allowEmptyCommit`). `WidgetStateManager.setStringArrayValue` does not dedupe (`WidgetStateManager.ts:704-715`),
  so doing that for optional datetimes would add a same-value rerun. Gating on `required` keeps optional
  behavior byte-for-byte unchanged.
- **D4. Single commit call per path.** Drop the child's `formCommit` prop. The parent's `commitIsoValue`
  does `setValueWithSource` plus the sync in-form write. That keeps the existing 2-writes-per-in-form-commit
  contract and avoids running the required/range check twice. DateInput keeps a `formCommit` prop because
  its children commit from several places. DateTimeInput already funnels everything through `commitOrRevert`.
  If reviewers prefer parity, `formCommit={inForm ? handleChange : undefined}` with
  `(formCommitRef.current ?? onChangeRef.current)(pending)` is equivalent.
- **D5. No `dirty` / `suppressCommittedSync`.** DateInput needs them because its value is a `string[]` whose
  identity changes on every rerun. DateTimeInput's value is a string, so a sibling rerun cannot snap the
  display back. "Unflushed edit" is `pendingIsoRef.current !== lastWrittenIsoRef.current`. Lock this in with
  the "does not snap back on rerender" test.
- **D6. Same-value programmatic `setValue` resync** uses the existing reset-key remount (form-clear path).
  It resets `displayValue`, `pendingTime` and the commit dedupe, remounts both React Aria fields (clearing
  any partial segment text), and restores focus if the field had it. Recommended: rename
  `formResetKey` → `resetKey` and update its comments, since it is no longer form-only.
- **D7. ARIA.** `aria-required` goes on the wrapper and the inline segment group, the same as DateInput.
  It does not go on the popover TimeField. Add `validationBehavior="aria"` on the inline DateField so React
  Aria native validation never marks the field invalid by itself. The required state is not passed to
  React Aria's `isRequired`, which would mark an empty field invalid on first render.
- **D8. Enter-to-submit guard.** `if (valid && !error) formSubmit?.()` uses the combined displayed error.
  While the required error is showing on an empty field, Enter does nothing (the error is already visible).
  Edge case: a required error is showing and the user completes the value only from parts (inline date plus
  popover time, which fires no `onEdit`). The first Enter then commits and clears the error but skips
  `formSubmit`, so a second Enter submits. This is acceptable. To fix it, the parent could pass the range
  error separately for this guard.
- **D9. `handleClose` clears `hasRequiredError`** on revert, for parity with DateInput. Submit gating is
  unaffected: the next submit repaints it. Alternative: rely only on the `requiredFieldError` emptiness gate.
- **D10. Out of scope (pre-existing).** If one segment of a committed value is cleared and the field then
  reverts, the cleared segment can stay on screen, because `displayValue === value` and React Aria keeps the
  partial text. DateInput fixed this with `fieldGeneration` in #17165. Don't fold that into this PR unless a
  new required test needs it.
- **D11. No AppTest or metrics changes** (see §1).

---

## 6. Test strategy

### 6.1 Python unit tests — `lib/tests/streamlit/elements/datetime_input_test.py`

Mirror `date_input_test.py:59-128` inside `DateTimeInputTest` (it's a `DeltaGeneratorTestCase`, so use
`@parameterized.expand` and `proto = self.get_delta_from_queue().new_element.date_time_input`):

- `test_just_label` (`:50-71`): add `assert not proto.required`.
- `test_required_sets_proto_field(required)`, parameterized `True`/`False`.
- `test_required_is_in_unkeyed_widget_id`: patch `streamlit.elements.lib.utils._register_element_id`,
  two unkeyed calls that differ only in `required` produce different IDs.
- `test_required_not_in_keyed_widget_id`: same with `key="datetime_input_key"` produces equal IDs.
- `test_required_does_not_change_now_default`: `st.datetime_input("the label", required=True)` gives
  `len(proto.default) == 1` and `proto.required`.
- `test_required_with_none_value_stays_empty`: `value=None, required=True` gives `not proto.default`
  and `proto.required`.
- `test_stable_id_with_key` (`:213-242`): pass `required=True` on the second call with the comment
  `# Not on the format/step allowlist; must not change keyed identity.`
- Composition (in `DateTimeInputOnChangeModeTest`): `on_change="ignore", required=True` sets both
  `ignore_rerun` and `required`.
- Optional AppTest check: `at.datetime_input[0].required is True` (proto fall-through).

### 6.2 Typing tests — `lib/tests/streamlit/typing/datetime_input_types.py`

Append (mirrors `date_input_types.py:191-214`):

```python
    # Test required parameter (keyword-only). Return types do not narrow.
    assert_type(datetime_input("foo", required=True), datetime)
    assert_type(datetime_input("foo", required=False), datetime)
    assert_type(datetime_input("foo", value=None, required=True), datetime | None)
    assert_type(
        datetime_input("foo", value=None, required=True, on_change="ignore"),
        datetime | None,
    )
    assert_type(
        datetime_input(
            "foo",
            datetime(2025, 11, 19, 16, 45),
            key="required_datetime",
            help="Pick a datetime",
            on_change=on_change_callback,
            format="YYYY/MM/DD",
            step=timedelta(minutes=30),
            disabled=False,
            required=True,
            label_visibility="visible",
            width=240,
            persist_state="page",
        ),
        datetime,
    )
```

### 6.3 Frontend Vitest — `DateTimeInput/DateTimeInput.test.tsx`

Add a top-level `describe("required", ...)` after `describe("on_change='ignore' mode")` (`:3141`). Helpers:
`getRequiredEmptyProps(elementProps)` = `getProps({ default: [], required: true, min: "2025-11-01T00:00",
max: "2025-11-30T23:59", ...elementProps })`; a local `createFormWidgetMgr()` (copy from
`DateInput.test.tsx:62-74`, then assign `props.widgetMgr = widgetMgr` because this file's `getProps` has a
different signature); `typeDateTime(user, field, "2025","11","19","10","15")` via spinbuttons; and
`clearAllSegments(user, field)` using the existing `clearSegment` (`:40-49`). Render with an
`<button data-testid="outside">` sibling to dismiss, as in `"Time given before a date"` (`:2241-2262`).

Mirrors of #17165's single-mode tests (`DateInput.test.tsx` `describe("required")` at `:4694`):

1. does not show a required error on initial render (no `alert`, no `stDateTimeInputError`, no `[aria-invalid]`).
2. sets aria-required only when required is true (wrapper `stDateTimeInputField` plus the segment `role="group"`).
3. shows the required marker when the label is visible (`stWidgetLabelRequired` has text `(required)`).
4. `it.each` hidden / collapsed: omits the marker, keeps `aria-required`.
5. blocks empty blur commits outside a form: type → commit; clear all → blur. Assert no `[]` write, error +
   alert text `This field is required.` (and not `Error:`), `[aria-invalid]` present, WM value unchanged,
   no extra rerun.
6. does not show a required error on unedited empty blur.
7. reverts to default when clearing a non-empty default, even when required (segments show `2025/11/19 16:45`,
   no alert, no `[]` write).
8. does not render a clear button when required (empty default, value set via `setValue`), and still shows
   it when `required=false`.
9. does not show a required error on empty blur inside a form (the `[]` stage write happens, no alert).
10. registers a form validator for required (`submitForm` gives no rerun, alert shown).
11. runs all form validators so every required field can show an error (two required datetime inputs →
    2 alerts, 2 `stDateTimeInputError`).
12. does not clear widget values when a required form submit fails (`setFormSubmitBehaviors("form", true)`,
    type then clear, `submitForm`: no rerun, alert shown, form not cleared).
13. deregisters the form submit validator on unmount.
14. required takes precedence over min/max copy when empty.
15. shows range copy for an out-of-range datetime when required (no required copy).
16. clears leftover required chrome when required is turned off and does not resurrect it.
17. clears a leftover required error after a programmatic refill (`setValue: true, value: [...]` repaints segments).
18. applies a programmatic setValue after a blocked empty required commit (different value).
19. **applies a same-value programmatic setValue after a blocked empty required commit** (exercises D6, the
    reset-key bump; segments repaint to the stored value).
20. applies an empty programmatic setValue after an in-progress edit (`setValue: true, value: []`, segments
    become placeholders).
21. still blocks required submit when session_state emptied a non-empty default.
22. does not show a leftover required error after a programmatic fill-then-clear.
23. keeps the last accepted ignore pending value when a required empty commit is blocked (`ignoreRerun: true`;
    first commit asserted with `expect.objectContaining({ triggerRerun: false })`; then clear + blur gives no
    `[]` write, `widgetMgr.getStringArrayValue` keeps the value, alert shown, `sendRerunBackMsg` not called).
24. does not write empty on a blocked empty commit when `queryParamKey` is set.
25. does not snap an emptied required field back to the last accepted value on rerender
    (`rerender` with `DateTimeInputProto.create({...props.element})`; the segments stay placeholders).

DateTimeInput-specific additions:

26. blocks an empty **Enter** commit outside a form (error painted, no `[]` write).
27. does not show an error on Enter in an untouched empty required field outside a form.
28. shows a required error when a typed-but-uncommitted value is cleared before leaving (`value=None`,
    `hasEditedRef` path, outside a form).
29. Enter-to-submit in a form with an empty required field: `vi.spyOn(widgetMgr, "allowFormEnterToSubmit")
    .mockReturnValue(true)`. `allowFormEnterToSubmit` needs a registered submit button
    (`WidgetStateManager.ts:1036-1050`), so mock it the same way the existing Enter tests do (`:938`). Keep
    the **real** `submitForm` so the validators run. Result: `submitForm` is called, there is no rerun, and
    the alert is shown.
30. Enter-to-submit after typing a valid value in a required form field submits once (rerun sent, no alert).
31. treats a date without a time as incomplete: `value=None`, type only the date, dismiss. No commit, no
    required error (D1).
32. a popover-only time without a date does not commit and does not show a required error on dismissal.
    A later form submit (in-form variant) shows the error (D2).
33. completes a date typed inline plus a popover time when required. It commits and shows no error.
34. pasting a full datetime after a blocked commit clears the required error and commits.
35. a successful submit with `clear_on_submit` leaves the field empty with no required error.

Regression guard: run the whole existing file. In particular the "Dedup guard" tests (`:1123-1446`, exact
write counts), "Blur commit behavior" (`:794-929`), "Form submit on Enter" (`:931-1121`), and the
`on_change='ignore'` block must still pass unchanged after the `formCommit` removal.

### 6.4 E2E — `e2e_playwright/st_datetime_input.py` / `_test.py`

App additions (append at the end, after the ignore section, mirroring `st_date_input.py` lines added in
#17165):

```python
st.markdown("Required datetime inputs:")

with st.form("required_datetime_input_form", clear_on_submit=True):
    st.datetime_input(
        "Required datetime",
        value=None,
        key="required_datetime",
        required=True,
    )
    required_form_submitted = st.form_submit_button(
        "Submit required datetime input form"
    )

st.write("required form submitted:", required_form_submitted)
st.write("required datetime:", st.session_state.get("required_datetime"))

required_standalone = st.datetime_input(
    "Required standalone datetime",
    value=None,
    key="required_standalone_datetime",
    required=True,
)
st.write("required standalone datetime:", required_standalone)

st.datetime_input(
    "Required hidden datetime",
    value=None,
    key="required_hidden_datetime",
    required=True,
    label_visibility="hidden",
)
```

Bump `NUM_DATETIME_INPUTS = 21` → `24` (`st_datetime_input_test.py:39`). The existing `Runs:` counter
(`st_datetime_input.py:191-194`) is reused.

Tests (mirror `st_date_input_test.py` `test_date_input_required_*`):

- `test_datetime_input_required_blocks_empty_commits_and_form_submits(app)`:
  1. Initial: `required form submitted: False`, `Runs: 1`, no `stDateTimeInputError`,
     `stDateTimeInputField` has `aria-required="true"`, `stWidgetLabelRequired` visible.
  2. Click submit. The error is visible, the alert says `This field is required.`, and the page still shows
     `Runs: 1` and not `Runs: 2`.
  3. `type_date(form_field, "2025", "12", "24", "12", "00")` (Escape stages it), then submit and
     `wait_for_app_run`. Expect `required form submitted: True`,
     `required datetime: 2025-12-24 12:00:00`, `Runs: 2`, no error.
  4. Standalone: `type_date(...)` and `wait_for_app_run`. Expect the value, `Runs: 3`, and
     `stDateTimeInputClearButton` count 0.
  5. Clear all 5 segments (Backspace ×4 per spinbutton, then Escape). The error and alert are visible,
     the value is unchanged, and the page shows `Runs: 3` and not `Runs: 4`.
  6. Type a new value. Expect `Runs: 4` and the error gone.
  7. Hidden widget: `aria-required="true"`, `stWidgetLabelRequired` count 0.
- `test_datetime_input_required_marker_and_error_rendering(themed_app, assert_snapshot)`:
  snapshot `get_element_by_key(themed_app, "required_standalone_datetime")` as
  `st_datetime_input-required_marker`; type, `wait_for_app_run`, clear, and assert the error is visible;
  snapshot as `st_datetime_input-required_error`.
- Optional: move `_clear_date_segments` (`st_date_input_test.py:1188-1198`) into `shared/app_utils.py` and use
  it in both files.
- Snapshots don't exist locally. Missing-snapshot failures are expected until CI generates them; then pull
  them with `make update-snapshots`.

### 6.5 Final checks

`make protobuf`, `make python-lint`, `make python-types`, `uv run pytest lib/tests/streamlit/elements/datetime_input_test.py`,
`make frontend-types`, `make frontend-lint`, `make frontend-knip`,
`cd frontend && yarn test lib/src/components/widgets/DateTimeInput`, `make frontend-fast`,
`make run-e2e-test st_datetime_input_test.py`, then `make check`.

---

## 7. Open questions / risks

1. **React Aria clear events (verify first).** The plan assumes a full keyboard clear fires
   `handleFieldChange(null)` and a single-segment clear fires nothing (§2.7). Both `onEdit` and
   `commitIsoValue` setting `pendingIsoRef` on blocked attempts make the required logic robust either way.
   Still, write tests 5/28 first to confirm.
2. **`formCommit` removal (D4)** changes an internal prop contract. The existing write-count tests are the
   safety net. If any fail, fall back to the DateInput-shaped `formCommit` with a single call per path.
3. **Reset-key bump on same-value `setValue` (D6)** remounts both React Aria fields. Check that focus
   restore and the popover state behave when the field is focused (rare: a script writes session state
   while the user is in the field).
4. **D8 Enter guard edge case** (one extra Enter needed in a narrow flow). This is acceptable unless a reviewer objects.
5. **Spec divergence.** The spec says datetime has no `on_change="ignore"`. That shipped (#17267), so the
   composition tests (§6.3 #23, Python composition test) are required. The docstring still does not discuss
   composition, per the spec's docs checklist.
6. **D3 deviates slightly from DateInput** (notify gated on `required` rather than `allowEmptyCommit`).
   This is intentional, to avoid a same-value rerun for optional fields. Call it out in the PR description.
