# Implementation plan: `required` on `st.number_input`

Do **not** implement in this document's research pass. This is Wave 1 of
`specs/2026-08-18-required-widgets/product-spec.md`, mirroring the merged
`st.text_input` work in
[PR #16956](https://github.com/streamlit/streamlit/pull/16956).

Related: [#7165](https://github.com/streamlit/streamlit/issues/7165) (do **not**
close). Spec issue [#16555](https://github.com/streamlit/streamlit/issues/16555)
is already merged. There is no dedicated `number_input` issue. Do **not**
assign issues.

Canonical pattern: `st.text_input(..., required=...)`. Copy that API, proto
shape, identity split, client-side gating, form-submit validators, label
marker, error copy, leftover-chrome rules, tests, and docstring structure —
then adapt emptiness, range validation, clear/Escape, and identity hashing to
how `number_input` already works.

---

## 1. Summary of feature requirements

Add keyword-only `required: bool = False` to `st.number_input`.

`required=True` means the **committed** value must be non-empty. Empty for
`number_input` is **`None`**. There is no `str.strip()`. **`0` is a valid
non-empty value** — every emptiness check must use `is null` / `??`, never
truthiness (`if (!value)`, `valueArg || default`, etc.).

This is **client-side only** (same as `validate` on `text_input`). It is not a
security boundary. AppTest and a tampered client can still send `None`.

### API

```python
st.number_input(..., *, required: bool = False)
```

- Keyword-only, default `False`.
- `required=True` does **not** change defaults. `st.number_input()` still
  starts at `min` (or `0` / `0.0`). An empty required field is:

  ```python
  st.number_input("Amount", value=None, required=True)
  ```

- Return types do **not** narrow: `value=None, required=True` stays
  `int | None` / `float | None`.
- Do **not** raise if `required=True` outside a form.
- Do **not** raise if `disabled=True`.
- Do **not** disable `st.form_submit_button`.

### Emptiness vs default fallback (critical)

Today `NumberInput.commitValue` does:

```ts
const newValue = valueArg ?? elementDefault ?? null
```

Empty UI + a numeric default **snaps back to the default** (see
`formats null value after clearing` vs
`reverts to default when committing null with default value` in
`NumberInput.test.tsx`). Empty UI + `default` unset (`value=None`) commits
`null`.

**Keep that fallback.** Required-empty is: the value that would actually be
committed is `null` **after** `valueArg ?? elementDefault ?? null`.

So `required=True` without `value=None` is label + `aria-required` (and
hides nothing, because the clear X already only exists for `value=None`).
Keyboard-emptying a min-default field still restores the default on blur.
Required gating only fires when the widget can commit `None`.

### Core behavior (spec table, number_input rows)

| Moment | Empty + `required=True` | Result |
| --- | --- | --- |
| Initial render (`value=None`) | Yes | No error. Return `None`. |
| Unedited empty blur / Enter outside a form (`dirty === false`) | Yes | No error. Looking at the field is not a failed commit. `handleBlur` already no-ops when `!dirty`. |
| User tries to commit empty **outside** a form after an edit (blur / Enter / would-be clear) | Yes | Error. **No rerun.** Last accepted value kept in `WidgetStateManager` / session_state. Field stays empty with error. Keep `dirty === true` so a sibling-widget rerun does not snap the field back. |
| In-form empty blur / Enter **without** submit | Yes | **No required error yet.** Stage `null` into form pending (skip required check). Existing **range** validation on blur stays (see decisions). Gating is at submit. When `enter_to_submit=True`, Enter is form submit, not this row. |
| Form submit with any required field empty | Yes | Abort (no rerun, no `clear_on_submit`). Every failing field shows `This field is required.` Run **all** form validators (no short-circuit). |
| User commits a non-empty value (`0` included) | No | Then run range validation. Commit / submit only if in range. |
| Empty live debounce | N/A | `number_input` has **no `live`**. Skip. |

Error copy: exactly **`This field is required.`** (including the period).
Reuse the existing invalid-field chrome (red field, error icon, tooltip,
visually hidden `role="alert"` + `aria-describedby` + `aria-invalid`).

### Visible required marker

`WidgetLabel` already has `required?: boolean` and renders muted `(required)`
via `StyledRequiredMarker` (`data-testid="stWidgetLabelRequired"`). Pass
`required={element.required}`. Hidden / collapsed labels omit the marker;
keep `aria-required` on the input.

### Hide explicit empty-commit controls

When `required=True`, hide:

- The None-default clear X (`stNumberInputClearButton`)
- Escape-to-clear (already gated on `clearable`)

Keyboard emptying (backspace / select-all + delete) stays. `+/-` from empty
already commits `currentNumericValue ?? min` / `?? max` — that is filling,
not emptying; leave it.

### Compose with range validation

One pipeline, **required first**, then range:

| Current UI value | `required` | Range | Commit / form submit |
| --- | --- | --- | --- |
| `null` / empty | `False` | n/a | Allowed (today: commit `None` or snap to default) |
| `null` / empty | `True` | n/a | **Blocked.** `This field is required.` Range does not run. |
| Number out of `[min, max]` | any | fail | **Blocked.** Existing range message. |
| `0` or any in-range number | any | pass | Allowed |

`None` is required-empty. A number out of range is range-invalid. They cannot
both apply to the same committed value.

### Compose with `on_change="ignore"`

A blocked empty commit must **not** call `setIntValue` / `setDoubleValue` with
`null`, so it must not replace an unflushed ignore pending value (type `5`,
then clear, keep `5` in widgetMgr).

### `bind="query-params"`

Outside a form, a blocked empty commit must not write `None` into the URL
(do not call `setIntValue`/`setDoubleValue`). Inside a form, staging before
submit-time gating has the same caveat as `validate` on `text_input`.

Do **not** change `queryParamBinding.clearable: isNullOrUndefined(element.default)`.
That flag is inbound URL seeding (`?key=` → `None` for `value=None` widgets).
A required empty-start field must still be seedable from an empty param.

Backend `register_widget(..., clearable=(value is None))` stays as-is.

### Metrics

`@gather_metrics("number_input")` already records kwargs in
`_get_command_telemetry` (`lib/streamlit/runtime/metrics_util.py`). Passing
`required=True` as a keyword is tracked automatically. No extra metrics hook.
PR 16956 did not add a special case for `text_input`.

### Docs / agent skill

- Docstring: copy `st.text_input`'s `required` block, adapted for `None`
  (not whitespace), no `validate`, and an explicit note that defaults do not
  change (`value=None` is how you get an empty required field).
- Bundled skill `lib/streamlit/.agents/skills/developing-with-streamlit/references/session-state.md`:
  extend the client-side constraints sentence that currently says
  `` `max_chars` / `validate` / `required` (`st.text_input`) `` to mention
  `number_input` `required` as well.

---

## 2. Relevant existing patterns

### Architecture (read before coding)

- `.claude/skills/understanding-streamlit-architecture/SKILL.md`
- `.claude/skills/understanding-streamlit-architecture/references/element-identity.md`
  (`compute_and_register_element_id`, `key_as_main_identity`)
- `wiki/new-feature-guide.md` (protobuf → backend → unit tests → frontend →
  Vitest → e2e → `make autofix` → `make check` → bundled skills)
- Form submit: `WidgetStateManager.addFormSubmitValidator` /
  `submitForm` in `frontend/lib/src/WidgetStateManager.ts`
  (`submitForm` runs **every** validator, then aborts if any returned
  `false`; does not run `clearOnSubmit` on abort)

### `st.text_input` required (canonical — PR 16956)

| Piece | Where |
| --- | --- |
| Keyword-only param, docstring, proto marshal | `TextWidgetsMixin.text_input` / `_text_input` in `lib/streamlit/elements/widgets/text_widgets.py` (`required` after `disabled`, before `label_visibility`) |
| Identity | `compute_and_register_element_id(..., key_as_main_identity={"max_chars", "validate"}, required=required)` with comment that `required` is hashed unkeyed but **not** on the allowlist |
| Proto field | `proto/streamlit/proto/TextInput.proto` field 20: `bool required = 20;` |
| Emptiness + copy | `frontend/lib/src/components/widgets/TextInput/validation.ts`: `REQUIRED_FIELD_MESSAGE`, `isRequiredEmptyText` (whitespace) |
| UI gating | `TextInput.tsx`: `hasRequiredError`, `validateBeforeCommit` (required first), `tryCommitOutsideForm` (skip if `!dirty`), in-form blur/Enter skip validation, `addFormSubmitValidator` when `inForm && (required \|\| hasValidationConfig)`, hide search X when `element.required`, `WidgetLabel required={element.required}`, `aria-required` on the input |
| Leftover chrome | Derive `requiredError = element.required && hasRequiredError && isRequiredEmptyText(uiValue)`. Clear stored flag when `required` turns off or UI is no longer empty (keyed identity does not remount). |
| Python tests | `lib/tests/streamlit/elements/text_input_test.py`: `test_required_sets_proto_field`, `test_required_is_in_unkeyed_widget_id`, `test_required_not_in_keyed_widget_id`; `test_just_label` asserts `not c.required` |
| Typing | `lib/tests/streamlit/typing/text_input_types.py` section "Test required parameter (keyword-only)" — `required=True` does **not** narrow `value=None` off of `str \| None` |
| Vitest | `TextInput.test.tsx` `describe("required")` plus ignore-compose and search-clear-hidden tests |
| E2E | `e2e_playwright/st_text_input.py` (bottom: form + standalone + search + rerun counter); `st_text_input_test.py`: `test_text_input_required_blocks_empty_commits_and_form_submits`, `test_text_input_required_marker_and_error_rendering` |
| Label | `frontend/lib/src/components/widgets/BaseWidget/WidgetLabel.tsx` — already shipped; tests in `WidgetLabel.test.tsx` |

`WidgetStateManager.submitForm` (lines ~422–486): map all
`submitValidators`, if any `false` return `false` **before** copying form
state, sending the rerun, or emitting `formCleared`.

### `st.number_input` current (what we extend)

| Piece | Where |
| --- | --- |
| 9 overloads + impl + `_number_input` | `lib/streamlit/elements/widgets/number_input.py` |
| Identity today | `compute_and_register_element_id(..., key_as_main_identity=True, ...)` — **no `required` yet** |
| Proto | `proto/streamlit/proto/NumberInput.proto` — next field **27** (`ignore_rerun = 26`) |
| Frontend | `frontend/lib/src/components/widgets/NumberInput/NumberInput.tsx` |
| State writes | `NumberInput/utils.ts` `updateWidgetMgrState` → `setIntValue` / `setDoubleValue` (`triggerRerun: false` when `ignoreRerun`) |
| Range UI | `getRangeValidationMessage` + `validationError` state; `commitValue` returns `false` on range fail **before** `setDirty(false)` / `setValueWithSource` (keep-dirty already exists for range) |
| Clear / Escape | `clearable = isNullOrUndefined(element.default) && !disabled`; Escape and X both call `handleClear` → `commitValue({ value: null })` |
| Forms | Enter: if dirty, `commitValue` then `submitForm` if commit succeeded **and** `!validationError`. **Does not** call `addFormSubmitValidator`. Clicking `st.form_submit_button` therefore does **not** currently re-run range (or anything else) against the live UI. |
| Query params | `queryParamBinding = { paramKey, valueType: "double_value", clearable: isNullOrUndefined(element.default) }` |
| Python tests | `lib/tests/streamlit/elements/number_input_test.py` (`test_just_label`, `test_none_value`, `test_stable_id_with_key`, bind / ignore proto tests) |
| Typing | `lib/tests/streamlit/typing/number_input_types.py` |
| Vitest | `NumberInput.test.tsx` — form Enter, range chrome, clear/Escape, ignore, query params |
| E2E | `e2e_playwright/st_number_input.py` + `st_number_input_test.py` (`NUMBER_INPUT_COUNT = 25`) |

### Form-submit validators (must use this pipeline)

`TextInput` is currently the **only** widget that registers
`addFormSubmitValidator` (plus unit tests on `WidgetStateManager`).
`NumberInput` only gates **Enter** on `commitValue` / `validationError`.

Required **must** register a form validator so:

1. Clicking the submit button (not just Enter) is gated.
2. Every required field can show an error (`submitForm` already runs all
   validators without short-circuit).

Pattern to copy from `TextInput.tsx`:

- `formSubmitValidatorRef.current = () => { ... }` so the registered
  function is never stale.
- `useEffect` to `addFormSubmitValidator(formId, element.id, validator)` and
  cleanup `removeFormSubmitValidator`.
- Validator: run required-then-range on the **current UI** value
  (`formattedValue` / `currentNumericValue`), paint errors, return `false` on
  failure. On success, if dirty, synchronously write widget state (NumberInput
  already has this write inside `commitValue` for the first-Enter-submits-
  fresh-value bug — keep it).

### Identity hashing (`key_as_main_identity=True`)

`compute_and_register_element_id` (`lib/streamlit/elements/lib/utils.py`):

- `key_as_main_identity=True` + user `key`: **ignore all command kwargs**
  (only `user_key` + `active_script_hash`).
- `key_as_main_identity=True` + **no** key: hash **all** kwargs.
- `key_as_main_identity=set[str]` + user `key`: hash **only** names in the
  set (this is why `text_input` uses `{"max_chars", "validate"}` — those
  **can** make a stored value illegal even with a key).

`text_input` passes `required=required` as a kwarg **and** omits it from the
set. Unkeyed: hashed. Keyed: not hashed.

**`number_input` should keep `key_as_main_identity=True`.** Do **not** convert
it to a set. Adding `required=required` to the existing kwargs is enough:

- Unkeyed: `required` enters the hash (two unkeyed widgets that differ only
  by `required` remount), matching the spec.
- Keyed: all kwargs already ignored, so `required` is **not** on keyed
  identity. Flipping `required` on a keyed widget keeps the stored value
  (`None` is still valid in session state; required only gates later empty
  commits).

Do **not** put `required` in a new allowlist. `min_value` / `max_value` can
invalidate a stored number, but `number_input` already handles that by
resetting out-of-range values in Python (`NumberInputSerde` + the
`value_needs_reset` block) without remounting. Changing that is out of scope.

Always pass `required=required` even when `False`. Identity-affecting kwargs
must not be omitted when the feature is off (element-identity skill).

### `REQUIRED_FIELD_MESSAGE` sharing

PR 16956 put the constant in `TextInput/validation.ts` and did **not** extract
a shared module.

Recommendation — **smallest consistent approach:**

- **Do not** import from `TextInput/validation.ts` (`NumberInput` should not
  depend on `TextInput`; `isRequiredEmptyText` is whitespace-specific and
  wrong here).
- **Do not** create a shared `required.ts` in this PR. Wave 1 will land per
  widget; extracting after the third copy is cheaper than a one-constant
  module now.
- Define a local constant in `NumberInput.tsx` (or a 5-line
  `NumberInput/validation.ts` **only if** you also want a named
  `isRequiredEmptyNumber` helper — not required; `value === null` is enough):

  ```ts
  const REQUIRED_FIELD_MESSAGE = "This field is required."
  ```

  Vitest should assert the exact string, same as
  `validation.test.ts` / `TextInput.test.tsx`.

Range tooltip/alert today prefixes `Error: ${validationError}`. Required must
**not** add that prefix. Spec + `text_input`: the accessible text is exactly
`This field is required.` Drive required chrome from that string; leave range
prefix as-is.

---

## 3. Files to create or modify

No new public modules. Generated protobuf files are produced by `make protobuf`
(do not hand-edit).

### Protobuf

| File | Change |
| --- | --- |
| `proto/streamlit/proto/NumberInput.proto` | Add `bool required = 27;` with comment: empty (`None`) values cannot be committed (client-side). Update `// Next: 27` → `// Next: 28`. |
| `lib/streamlit/proto/NumberInput_pb2.py` (generated) | `make protobuf` |
| Frontend `@streamlit/protobuf` NumberInput types (generated) | `make protobuf` |

`Element.proto` already has `number_input`; no new `oneof` arm.

### Backend

| File | Change |
| --- | --- |
| `lib/streamlit/elements/widgets/number_input.py` | All **9** `@overload`s, the implementation `number_input`, and `_number_input`: add `required: bool = False` after `disabled` (keyword-only, same slot as `text_input`). Docstring. Pass through. `compute_and_register_element_id(..., required=required)`. `number_input_proto.required = required`. |

Do **not** change `NumberInputSerde`, `register_widget`, or Python range
reset logic. Required is not enforced on the server.

### Python tests

| File | Change |
| --- | --- |
| `lib/tests/streamlit/elements/number_input_test.py` | Proto + identity tests (mirror `text_input_test.py`). Assert default `not c.required` on `test_just_label`. Optionally flip `required` inside `test_stable_id_with_key`. |
| `lib/tests/streamlit/typing/number_input_types.py` | Keyword-only `required` assertions; **no** narrowing. |

No AppTest / `element_tree.py` changes: client-side only; AppTest can still
set `None`. `lib/tests/streamlit/element_mocks.py` already calls
`st.number_input("Enter a number")` — no change.

### Frontend

| File | Change |
| --- | --- |
| `frontend/lib/src/components/widgets/NumberInput/NumberInput.tsx` | Required gating, form validator, label, `aria-required`, hide clear/Escape, leftover chrome, compose with range. |
| `frontend/lib/src/components/widgets/NumberInput/NumberInput.test.tsx` | New `describe("required")` plus ignore-compose, clear-hidden, query-param blocked-empty. |
| `frontend/lib/src/components/widgets/NumberInput/utils.ts` | No change expected (`updateWidgetMgrState` already no-ops writes we simply do not call). |
| `WidgetLabel.tsx` / `WidgetStateManager.ts` | **Reuse as-is.** |

### E2E

| File | Change |
| --- | --- |
| `e2e_playwright/st_number_input.py` | Add a required block (form + standalone + `0` + hidden label + rerun counter), similar to the bottom of `st_text_input.py`. Update any mental count; `st_number_input_test.py` uses `NUMBER_INPUT_COUNT = 25`. |
| `e2e_playwright/st_number_input_test.py` | Aggregated required scenario + snapshot. Bump `NUMBER_INPUT_COUNT`. |

### Bundled agent skill

| File | Change |
| --- | --- |
| `lib/streamlit/.agents/skills/developing-with-streamlit/references/session-state.md` | Mention `number_input` `required` next to `text_input` in the client-side constraints paragraph. |

No new `SKILL.md` routing entry (same `session-state.md` page).

---

## 4. Implementation steps (order)

Follow `wiki/new-feature-guide.md`.

### Step 0 — Do not start from a behavior change to defaults

Keep `value="min"` → `min` / `0`. Empty required is always `value=None`.

### Step 1 — Protobuf

In `NumberInput.proto`, after `ignore_rerun = 26`:

```proto
  // If true, empty (None) values cannot be committed (client-side).
  bool required = 27;
  // Next: 28
```

Run from repo root:

```bash
make protobuf
```

Confirm Python `NumberInput.required` and TS `NumberInput.required` exist.

### Step 2 — Backend API, identity, proto marshal

**Every overload** (9 total, lines 110–340) plus the real `number_input` and
`_number_input`: insert after `disabled: bool = False`:

```python
required: bool = False,
```

Call chain: `number_input` → `_number_input(..., required=required, ...)`.

`compute_and_register_element_id` (today ~665–680):

```python
element_id = compute_and_register_element_id(
    "number_input",
    user_key=key,
    # Keep True: a user key still ignores all command kwargs (including
    # required). Passing required here hashes it only for unkeyed widgets.
    # Toggling required cannot make a stored value incompatible.
    key_as_main_identity=True,
    dg=self.dg,
    label=label,
    min_value=min_value,
    max_value=max_value,
    value=value,
    step=step,
    format=format,
    help=help,
    placeholder=None if placeholder is None else str(placeholder),
    icon=icon,
    width=width,
    required=required,
)
```

After `number_input_proto.disabled = disabled`:

```python
number_input_proto.required = required
```

**Docstring** (`required` parameter): copy from
`text_widgets.py` lines 501–517, adapted:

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
    number input still starts at ``min_value`` (or ``0``) unless
    you pass ``value=None``. Use ``value=None`` together with
    ``required=True`` for an empty required field.

    .. note::
       This check runs in the user's browser and can be bypassed.
       If requiredness is security-relevant, you must also check the
       value on the server (in your app code) after it is submitted.
```

Do **not** mention whitespace, `validate`, or `live`. Do **not** document
`on_change="ignore"` composition in the docstring (spec checklist: not
that). A short "empty fails required; a number outside min/max fails range"
sentence is optional; keep it only if it stays as short as text_input's
"When used with `validate`..." sentence.

No new examples block required unless you want a tiny `value=None,
required=True` snippet; `text_input` documented the param without a dedicated
Examples subsection.

`@gather_metrics("number_input")` already wraps the public method — no extra
work.

### Step 3 — Python unit tests + typing

Add to `number_input_test.py` (mirror `text_input_test.py` 59–102):

1. `test_just_label`: `assert not c.required`
2. `test_required_sets_proto_field` (`@parameterized.expand([(True,), (False,)])`)
3. `test_required_is_in_unkeyed_widget_id` — patch
   `streamlit.elements.lib.utils._register_element_id`; `required=False` vs
   `True` without a key → IDs differ
4. `test_required_not_in_keyed_widget_id` — same key, toggle `required` →
   IDs equal. Docstring: unlike a set-allowlist widget, `number_input` uses
   `key_as_main_identity=True`, so **no** command kwarg (including
   `required`) is in the keyed ID.

Optional: in `test_stable_id_with_key`, also change `required` between the
two renders (redundant with (4) but cheap).

Typing (`number_input_types.py`), after bind / on_change, add:

```python
assert_type(number_input("foo", required=True), float)
assert_type(number_input("foo", required=False), float)
assert_type(number_input("foo", value=None, required=True), float | None)
assert_type(number_input("foo", min_value=1, value=None, required=True), int | None)
assert_type(number_input("foo", value=0, required=True), int)
```

Include `required=True` in the existing combined-kwargs `assert_type` that
returns `int`. Do **not** add an overload that drops `None` when
`required=True`.

Positional `required` must fail (already keyword-only if placed after `*` /
with the other kw-only params). No extra invalid-call test unless the
overloads accidentally accept it positionally — they should not.

Run:

```bash
uv run pytest lib/tests/streamlit/elements/number_input_test.py -k required
make python-types   # includes typing/number_input_types.py
```

### Step 4 — Frontend `NumberInput.tsx`

Keep `commitValue` as the single write path. Add a required check **before**
range, using the **resolved** commit value so `0` and default-snapback stay
correct.

#### 4.1 Label + a11y + clearable

```tsx
<WidgetLabel
  ...
  required={element.required}
>
```

On `StyledInputElement`:

```tsx
aria-required={element.required ? true : undefined}
```

Drive `TextField` `isInvalid` and `aria-describedby` from **displayed** error
(required or range), not only `validationError`.

```tsx
const clearable =
  isNullOrUndefined(element.default) && !disabled && !element.required
```

Escape already uses `clearable`. Do not add a separate Escape special case.

`queryParamBinding.clearable` stays `isNullOrUndefined(element.default)`.

#### 4.2 Leftover required chrome (keyed `required` can flip without remount)

Copy `TextInput`'s split flag + derived display (comments included):

```tsx
const [hasRequiredError, setHasRequiredError] = useState(false)

const isRequiredEmpty = (valueArg: number | null): boolean =>
  (valueArg ?? elementDefault ?? null) === null

const requiredError =
  element.required && hasRequiredError && isRequiredEmpty(currentNumericValue)
    ? REQUIRED_FIELD_MESSAGE
    : null

if (hasRequiredError && (!element.required || !isRequiredEmpty(currentNumericValue))) {
  setHasRequiredError(false)
}

const displayedError = requiredError ?? validationError
```

Use `displayedError` for red chrome, tooltip, `role="alert"`, `aria-invalid`.
Required alert text: `REQUIRED_FIELD_MESSAGE` (no `Error:` prefix). Range:
keep `Error: ${validationError}`.

`handleChange` already `setValidationError(null)` on keystroke — also
`setHasRequiredError(false)` so mid-edit empty UI does not keep painting
until the next failed commit (typed widgets allow empty UI while editing).

#### 4.3 `commitValue` / in-form skip

Extend `commitValue` with an option, analogous to
`validateBeforeCommit(..., { showRequiredError })` + in-form skip:

```ts
commitValue({ value, fromUser, skipRequired?: boolean }): boolean
```

Order inside `commitValue`:

1. `resolved = valueArg ?? elementDefault ?? null`
2. If `element.required && resolved === null && !skipRequired`:
   `setHasRequiredError(true)`; do **not** `setDirty(false)`; do **not**
   `setValueWithSource`; return `false`.
3. Existing range check on `valueArg` when `notNullOrUndefined(valueArg)`
   (range does not apply to `null`). On fail: keep dirty, return `false`.
4. Existing success path: clear both errors, write state, `setDirty(false)`.

Callers:

| Caller | `skipRequired` |
| --- | --- |
| `handleBlur` when `inForm` | `true` (spec: stage without required check) |
| in-form Enter when **not** submitting the form (`!allowFormEnterToSubmit`) | `true` |
| `handleBlur` / Enter **outside** form | `false` |
| `handleClear` / Escape | `false` (button hidden when required, but keep the guard) |
| `+/-` / arrows | `false` (these commit a number, never `null`) |
| Form submit validator | use the same required-then-range logic with `skipRequired=false` (always paint) |

Unedited empty outside form: `handleBlur` already returns if `!dirty` — no
error. Preserve that; do **not** run required on a non-dirty blur.

#### 4.4 Form submit validator (required)

Register whenever `inForm && element.required` at **minimum**.
**Recommended:** register whenever `inForm`, and have the validator run
**required first, then range**. Reasons:

- `text_input` registers for `required` **or** `validate`. Range is
  number_input's analog of `validate`.
- Clicking submit (not only Enter) must gate required.
- A required field that is filled but out of range must fail submit on
  **click**, not only Enter.
- `submitForm` already runs all validators so two required number inputs
  both show errors.

This slightly expands range gating from "Enter only" to "submit button too".
Treat that as intentional composition, not a drive-by. If a reviewer wants
narrower scope: still register when `element.required`, and **still run
range inside that validator**.

Implementation sketch (mirror `TextInput`):

```tsx
const formSubmitValidatorRef = useRef<() => boolean>(() => true)
formSubmitValidatorRef.current = () => {
  // Use currentNumericValue / formattedValue via refs to avoid stale closures.
  const ok = commitValue({
    value: currentNumericValue,
    fromUser: true,
    skipRequired: false,
  })
  return ok
}

useEffect(() => {
  if (!inForm || !element.required) {
    // If adopting "always in form": `if (!inForm) return`
    return undefined
  }
  const validator = (): boolean => formSubmitValidatorRef.current()
  widgetMgr.addFormSubmitValidator(elementFormId, element.id, validator)
  return () => {
    widgetMgr.removeFormSubmitValidator(elementFormId, element.id)
  }
}, [element.id, element.required, elementFormId, inForm, widgetMgr])
```

**Enter-in-form path:** keep today's `commitValue` then `submitForm`. For
empty required `value=None`: in-form `commitValue` with `skipRequired: true`
stages `null` and returns `true`; `submitForm` then runs validators, fails
required, aborts, paints error, no rerun, no `clear_on_submit`.

Do **not** disable the submit button.

Keep the existing synchronous `updateWidgetMgrState` inside `commitValue`
when `inForm` (first-Enter-submits-fresh-value fix). Validator failure must
not apply form pending to the server (`submitForm` already returns before
`copyFrom`).

Use refs for `currentNumericValue` / `dirty` if the validator is invoked
from a click without a NumberInput re-render — `TextInput` uses
`uiValueRef` / `dirtyRef` for this. Add the same ref pattern if the
validator cannot close over latest state safely. (`formSubmitValidatorRef`
reassigned each render is the TextInput solution; NumberInput can do that
and read `currentNumericValue` from the render that last assigned the ref.)

#### 4.5 Keep dirty / ignore / query params

On blocked empty outside a form:

- Leave `dirty === true` (already true from typing).
- Do not `setValueWithSource`.
- Existing `useEffect` that syncs `formattedValue` from backend `value`
  already no-ops when `dirty` — that is the snap-back guard. Same mechanism
  already used for range.

Do **not** add `shouldApplyIncomingValue` (that is live-echo on text_input).

`on_change="ignore"`: because we do not write `null`,
`widgetMgr.getIntValue` / `getDoubleValue` still hold the last accepted
pending value.

#### 4.6 `0` and `null`

- `formattedValue` of `"0"` is not empty.
- `currentNumericValue` of `0` is not empty (`??` / `=== null` only).
- Proto `optional double default`: unset → frontend `null`/`undefined`;
  `0` is a real default. `isNullOrUndefined(0)` is false → not clearable.
  Required-empty uses the same distinction.

### Step 5 — Vitest

Add `describe("required")` in `NumberInput.test.tsx`. Use
`getClearableProps`-style helpers with `default: null` and `required: true`
for empty-start cases. `getIntProps()` defaults `default: 10` — those are
the "required does not change min default" cases.

Concrete cases (map to spec rows): see §6.

Run from `frontend/`:

```bash
yarn test lib/src/components/widgets/NumberInput/NumberInput.test.tsx
```

### Step 6 — E2E

Append to `e2e_playwright/st_number_input.py` (mirror
`st_text_input.py` "Required text inputs:"):

- `required_rerun_counter` in session_state (prove no rerun on blocked
  empty / failed submit)
- `st.form(..., clear_on_submit=True)` with **two** required
  `value=None` number inputs (all validators run) + submit button
- Standalone `value=None, required=True` (blur empty after edit)
- Standalone that commits `0` (`required=True`, user enters `0`) — `0` is
  valid
- `label_visibility="hidden", required=True, value=None` — marker omitted,
  `aria-required` present
- Optional: `required=True` **without** `value=None` (starts at min; used
  only to snapshot the marker on a non-empty field, or skip if the empty
  standalone already shows the marker)

Bump `NUMBER_INPUT_COUNT` in `st_number_input_test.py` by the number of new
`st.number_input` calls (today 25). Existing tests that snapshot "first N
widgets" or use labels will keep working if new widgets are **appended**.

Add:

- `test_number_input_required_blocks_empty_commits_and_form_submits` —
  one aggregated scenario (form fail both → fill one → still fail → fill
  both including `0` → submit succeeds and `clear_on_submit` runs; outside
  form: type, keyboard-clear, blur, error, markdown value unchanged, rerun
  counter unchanged; no clear button; hidden label has `aria-required` and
  no `stWidgetLabelRequired`)
- `test_number_input_required_marker_and_error_rendering` — snapshots
  `st_number_input-required_marker` and `st_number_input-required_error`
  (match `st_text_input-required_*`)

Helpers: `get_element_by_key`, `get_number_input`, `expect_markdown` /
`expect_prefixed_markdown`, `wait_for_app_run`. Prefer
`get_by_role("alert")` and `aria-required` over new testids. NumberInput
error icon is `stTooltipErrorHoverTarget` today (not
`stTextInputErrorIcon`); use that plus `role="alert"`.

Do **not** add a live-debounce e2e. Optional short range+required: empty
shows required copy; typing `999` with max=10 shows the range message
instead.

Run:

```bash
make run-e2e-test e2e_playwright/st_number_input_test.py
```

Ignore snapshot mismatches locally; they are updated manually.

### Step 7 — Agent skill

In `session-state.md` § "Widget input constraints are mostly client-side",
change the list fragment from:

```text
`max_chars` / `validate` / `required` (`st.text_input`)
```

to something like:

```text
`max_chars` / `validate` / `required` (`st.text_input`), `required` (`st.number_input`)
```

Keep the paragraph otherwise intact (client-side ≠ security boundary). Do
not add a new section; `required` is already in that list for text_input.

### Step 8 — Autofix and check

```bash
make autofix
make check
```

Targeted extras while iterating:

```bash
uv run pytest lib/tests/streamlit/elements/number_input_test.py
cd frontend && yarn test lib/src/components/widgets/NumberInput/NumberInput.test.tsx
make python-types
```

---

## 5. Key decisions and trade-offs

### Default still min; required only matters with `value=None`

**Decision:** Do not start empty when `required=True` unless `value=None`.
Required-empty is resolved `null` after `valueArg ?? elementDefault ?? null`.

**Trade-off:** `st.number_input("x", required=True)` is a labeled, aria-required
field that still commits `0`/`min` if the user deletes and blurs. That matches
the spec's "does not change defaults" and the product example of empty
required as `value=None`. The alternative (treat any empty UI as required-empty
even with a default) would replace today's snap-back-to-default with an error
and would make `required=True` change commit behavior for the common
`st.number_input()` call. Reject that.

### Hide clear X and Escape

**Decision:** `clearable && !element.required`. Keyboard empty stays.

**Trade-off:** Users can still empty a `value=None` field with backspace; we
then block the commit. That is the typed-widget rule. Hiding the X removes the
control whose only job is committing `None`.

### Required first, then range

**Decision:** Same function, required emptiness then `getRangeValidationMessage`.

**Trade-off:** None vs out-of-range never share a message. Must use `??` so
`0` never looks empty.

### Identity: keep `key_as_main_identity=True`

**Decision:** Pass `required=required`; do not switch to a set.

**Trade-off:** `text_input` uses a set because `max_chars` / `validate` must
stay in the keyed ID. `number_input` has no such allowlist today. Converting
to `key_as_main_identity=set()` (empty set) would be equivalent for `required`
but would be a noisier diff and might look like we intended to start hashing
`min`/`max` on keyed widgets. Keep `True`.

### Share `REQUIRED_FIELD_MESSAGE`?

**Decision:** Copy the one-line constant into NumberInput. Do not import from
TextInput. Do not extract a shared module in this PR.

**Trade-off:** Duplication of a frozen user-facing string. Importing would
couple widgets; a shared module pays off only once several Wave 1 widgets
land.

### Form validator registration

**Decision (recommended):** Register a form submit validator while `inForm`,
running required then range, using the live UI value. At minimum register when
`element.required`.

**Trade-off:** Clicking submit with an out-of-range value, which today can
submit the **last valid** pending value while the UI is red, would start
failing. That is more correct and matches `text_input` `validate`. Call it
out in the PR. Narrow alternative: register only when `required` is true, but
still run range inside that validator so required + out-of-range click-submit
is blocked.

**Do not** skip range on in-form blur just to match text_input `validate`
timing. Range-on-form-blur is existing NumberInput UX; the spec only asks to
skip **required** on in-form blur. Split `skipRequired` rather than skipping
the whole `commitValue` check.

### `0` is valid

**Decision:** Emptiness is `=== null` after `??`. Never coerce `0` to empty.

### No `live`, no `validate` regex

Skip live-debounce / `showRequiredError: false` mid-keystroke paths. Skip
whitespace. Skip regex composition tests except the range analog.

### Client-side only / AppTest

No server check, no AppTest API change, no raise outside forms, no disabled
raise, no submit-button disable.

### Query param `clearable` vs UI `clearable`

**Decision:** UI clearable adds `&& !element.required`. Binding `clearable`
stays "has no default". Blocked commits simply do not write.

### Error chrome prefix

**Decision:** Required accessible text is exactly `This field is required.`
Range keeps `Error: …`. Slight visual inconsistency in the same widget;
spec wins.

### Keep-dirty vs programmatic `setValue`

**Decision:** Same as today's range path and non-live `text_input`:
`useEffect` / `useUpdateUiValue` skip when `dirty`. Leftover-chrome
programmatic-fill tests use the **form** path (initial empty submit → dirty
false → `setValue` rerender), copied from `TextInput.test.tsx`.

---

## 6. Test strategy (spec rows → tests)

### Python unit (`number_input_test.py`)

| Test name | Spec / API row |
| --- | --- |
| `test_just_label` `assert not c.required` | default `False` |
| `test_required_sets_proto_field` | proto marshal True/False |
| `test_required_is_in_unkeyed_widget_id` | unkeyed identity includes `required` |
| `test_required_not_in_keyed_widget_id` | keyed identity excludes `required` |
| existing `test_none_value` / `test_min_value_zero_sets_default_value` | defaults unchanged; `0` still a default |

No Python test can assert client commit gating.

### Typing (`number_input_types.py`)

| Assertion | Spec row |
| --- | --- |
| `required=True` still `float` / `int` when value is not `None` | no default change; no narrowing |
| `value=None, required=True` → `int \| None` / `float \| None` | return types do not narrow |
| `value=0, required=True` → `int` | `0` is a value |

### Vitest (`NumberInput.test.tsx` `describe("required")`)

Use `userEvent`; spy `setIntValue` / `setDoubleValue` / `sendRerunBackMsg` /
`submitForm`. Positive + negative assertions.

| Test name (proposed) | Spec row |
| --- | --- |
| `does not show a required error on initial render` | initial empty, no error (`default: null, required: true`) |
| `sets aria-required only when required is true` | a11y |
| `shows the required marker when the label is visible` | `(required)` via `stWidgetLabelRequired` |
| `omits the required marker when the label is hidden` (and collapsed) | hidden/collapsed; still `aria-required` |
| `blocks empty commits outside a form` | dirty empty blur; no `setIntValue(..., null)`; alert exact copy; `aria-invalid`; field display `""` |
| `does not show a required error on unedited empty blur` | `dirty === false` |
| `blocks empty blur after touching a field whose last accepted value is empty` | type then clear then blur from empty default |
| `blocks empty Enter commits outside a form` | Enter analog |
| `treats 0 as a non-empty value` | type `0`, blur, **does** commit `0`, no required alert |
| `reverts to default when committing empty if default is set, even when required` | `required=True`, `default: 10`, clear, Enter → display `10`, no required error (defaults unchanged) |
| `does not render clear button when required` (with and without formId) | hide X; still show X when `required=false` and `default: null` and value present |
| `Escape does not clear when required` | hide Escape-to-clear |
| `keyboard emptying still allowed and then blocked on commit` | backspace, then blur → error, no write |
| `does not show a required error on empty blur inside a form` | in-form skip; **does** `setIntValue`/`setDoubleValue` with `null` (stage); no alert until submit |
| `registers a form validator for required` | `submitForm` on empty required → no rerun, alert shown |
| `runs all form validators so every required field can show an error` | two NumberInputs, one `submitForm`, two alerts |
| `does not clear widget values when a required form submit fails` | `setFormSubmitBehaviors(form, true)`; submit fails; field not reset |
| `deregisters the form submit validator on unmount` | copy TextInput |
| `required takes precedence over range when empty` | `required=True`, empty, min/max set → required copy, not range copy |
| `shows range copy for an out-of-range number when required` | type `99` with max `10` → range message, not required |
| `clears a leftover required error when required is turned off` | rerender `required: false` |
| `does not resurrect a leftover required error when required is turned back on` | off then on without a new failed commit |
| `clears a leftover required error after a programmatic refill` | form submit error, then `setValue: true, value: 3` |
| `does not show a leftover required error after a programmatic fill-then-clear` | copy TextInput |
| `keeps the last accepted ignore pending value when a required empty commit is blocked` | `ignoreRerun: true`; type `5` Enter; clear blur; `getIntValue` still `5`; no rerun |
| `does not write null on a blocked empty commit when queryParamKey is set` | spy `setIntValue`; not called with `null` |
| existing range / form Enter tests | no regressions; Enter still blocked on range |

Skip: live debounce, whitespace, search X, `validate` regex.

### E2E (`st_number_input_test.py`)

| Test | Spec rows |
| --- | --- |
| `test_number_input_required_blocks_empty_commits_and_form_submits` | initial no error; form submit abort both fields; fill one still abort; fill both (include `0`) submit + `clear_on_submit`; outside-form blocked empty blur keeps markdown value + rerun counter; no clear button; hidden label `aria-required` without marker |
| `test_number_input_required_marker_and_error_rendering` | visual chrome |

Existing clearable e2e on "number input 11 (`value=None`)" must keep working
(`required=False`).

---

## 7. How `number_input` differs from `text_input`

| Topic | `text_input` (PR 16956) | `number_input` (this work) |
| --- | --- | --- |
| Empty | `None` **or** whitespace (`strip() == ""`) | **`None` only.** No strip. |
| `0` / `"0"` | `"0"` is non-empty text | **`0` is a valid number**; never treat as empty |
| `live` | Debounce; block empty without painting while focused | **No `live`.** Skip those rows. |
| `validate` regex | Required first, then regex | **No regex.** Required first, then **range** |
| Defaults | Default `""` (empty string) | Default **`min` / `0`**. Required does not change that. Empty required needs `value=None`. |
| Empty commit with a default | Committing `""` is empty | Committing empty **snaps back to numeric default** if `HasField("default")`. Keep it. |
| Clear control | Search-type X | None-default **X + Escape** |
| `+/-` / arrows | n/a | Commit a number from empty (`?? min` / `?? max`); leave as fill path |
| `key_as_main_identity` | `{"max_chars", "validate"}` so those stay in keyed ID; `required` passed but not in the set | **`True` today.** Keep it. Just pass `required=required`. |
| Form validator today | Already registered for `validate` | **Not registered.** Must add for required (and range on submit click — see decisions) |
| In-form blur | Skips **all** `validate`/`required` | Skip **required** only; **keep** range-on-blur |
| Error testid | `stTextInputErrorIcon` | Existing `stTooltipErrorHoverTarget` + `role="alert"` |
| Query param `clearable` | always `true` (empty string is valid) | `isNullOrUndefined(element.default)` — do not tie to `required` |
| Overloads | 2 | **9** — every one needs `required` after `*` |

---

## 8. Out of scope

- Other Wave 1 widgets (`text_area`, date/time/datetime, `selectbox`)
- Custom required message, server-side enforcement, native HTML `required`
- Raising / warning on `disabled=True` + empty + required inside a form
- Auto-selecting a default when `required=True` and `value=None`
- Changing `key_as_main_identity` for `min`/`max`/`step`
- Closing or assigning [#7165](https://github.com/streamlit/streamlit/issues/7165)
- Extracting a shared frontend `required` module
- AppTest simulation of client gating
- Changelog (release process, not this widget PR unless the team asks)

---

## 9. Suggested PR shape (when implementing)

- Title: something like `Add required parameter to st.number_input`
- Labels: follow `creating-pull-requests` skill when opening
- Description: Wave 1 of the required-widgets spec; mirrors `st.text_input`
  (#16956); empty is `None`; `0` is valid; `required=True` does not change
  the min default (`value=None` for empty required); related #7165 (do not
  close)
- Test plan: the commands in Step 8 plus the e2e file

Implementation order reminder: **protobuf → backend → Python tests/typing →
frontend → Vitest → e2e → skill → `make autofix` / `make check`.**
