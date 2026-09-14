# Wave 1 item 1: `required` for `st.text_input`

Implementation plan only. Do **not** implement `required` for `st.text_area`, `st.number_input`, `st.date_input`, `st.selectbox`, or any other widget in this PR. Do land the shared pieces later widgets reuse: proto field, Python keyword, `WidgetLabel` marker, `REQUIRED_FIELD_MESSAGE` / `isRequiredEmptyText`, and the `validateBeforeCommit` order.

Sources: `work-tmp/required-widgets-spec/product-spec.md`, `work-tmp/required-widgets-spec/tech-spec.md`, `wiki/new-feature-guide.md`.

---

## 1. Feature requirements (text_input only)

`st.text_input(..., *, required: bool = False)` is a **client-side emptiness gate** on the same commit / form-submit path that `validate` already uses.

`required` is emptiness. `validate` is content. They compose: empty values fail `required` and skip `validate`; non-empty values skip `required` and run `validate`.

| Moment | Empty + `required=True` | Result |
| --- | --- | --- |
| Initial render | Yes (default empty) | No error. Return value is the empty default. Scripts still use `if name:`. Return types do **not** narrow. |
| Commit empty **outside** a form (blur / Enter / live pause / search-X) | Yes | Error UI. **No rerun.** Last **accepted** value is kept (including an unflushed `on_change="ignore"` pending value). |
| Blur / Enter empty **inside** a form | Yes | No error yet. Value stages into form pending (same as `validate`). |
| Form submit with any required field empty | Yes | Submit aborted (no rerun, no `clear_on_submit`). Every failing field shows its error. Do **not** disable the submit button. |
| Commit non-empty after strip | No | Normal commit / submit, then `validate` if configured. |

**Required-empty** (text): `value == null || value.trim() === ""` (whitespace-only counts as empty).

**Validate-skip** (unchanged): `value == null || value === ""` only. When `required=False`, `"   "` still runs the regex.

Error copy: `This field is required`. Reuse existing invalid-field chrome (red field, error icon, tooltip, visually hidden `role="alert"`).

Label: append muted, caption-sized `(required)` when `required=True` **and** `label_visibility="visible"`. Hidden/collapsed labels omit the marker; `aria-required="true"` stays on the control.

`type="search"`: **hide** the clear X when `required=True` (same as the None-default X on number/date/time). The X exists to commit empty; showing it then failing required is a trap. Search is not a trigger widget. Keyboard emptying (select-all + delete / backspace) stays. If `handleClear` still runs, do not commit `""` — treat it like a blocked empty commit.

`on_change="ignore"`: `required` / `validate` run **before** the rerun policy. A blocked empty commit is not a value change: no callable, no empty pending value, last accepted pending value kept.

Legal everywhere (forms, fragments, dialogs, standalone). Do not raise if used outside a form. Do not skip when `disabled=True` (document the form-trap footgun). Client-side only; AppTest / tampered clients can still send empty. Do not hash `required` into the widget ID (same as `disabled`).

Out of scope for this PR: custom required message, server-side enforcement, other widgets, native HTML `required`.

---

## 2. Relevant existing patterns

### Proto / identity

- `proto/streamlit/proto/TextInput.proto`: last used field is `live_debounce_ms = 19`; comment says `// Next: 20`. Add `bool required = 20`.
- `disabled = 12` and `ignore_rerun = 18` are the pattern: proto flags that are **not** passed into `compute_and_register_element_id`.
- `lib/streamlit/elements/lib/utils.py` `compute_and_register_element_id`: docstring already says `disabled` must not be hashed. `text_input` currently hashes `label, value, max_chars, type, help, autocomplete, placeholder, icon, width, live, validate` (regex only). With a user key, only `{"max_chars", "validate"}` are whitelisted (`key_as_main_identity`). **Do not pass `required`.**
- Pills already set `proto.required` without hashing it (`lib/streamlit/elements/widgets/button_group.py` `_button_group` / `_build_proto`). Copy that plumbing, not pills' selection semantics.

### Python API / metrics

- `lib/streamlit/elements/widgets/text_widgets.py`:
  - Public `text_input` has two overloads (default `str` vs `value=None` → `str | None`) plus `@gather_metrics("text_input")` implementation and `_text_input`.
  - Keyword-only params live after `*,`: `placeholder`, `disabled`, `label_visibility`, `icon`, `validate`, `live`, `width`, `bind`, `persist_state`. Add `required: bool = False` there on **all four** signatures (both overloads, public impl, `_text_input`).
  - `_parse_text_input_validate` / `effective_validate` / `text_input_proto.validate_regex` is the proto-set pattern. For required: `text_input_proto.required = required` (always; proto3 default is `False`).
  - `validate` docstring (client-side, empty bypass, form vs outside, security note) is the docstring pattern. Pills `required` docstring (`button_group.py` ~529–536) is the parameter-name pattern — **adapt** it to emptiness, not “cannot deselect”.
- Metrics: `@gather_metrics("text_input")` + `metrics_util._get_command_telemetry` already records every kwarg (`k`/`t`). Passing `required=True` is enough — same as `validate` / `disabled`. No extra tracking helper. Existing sample: `lib/tests/streamlit/runtime/metrics_util_test.py` (`disabled=True` on `st.text_input`).

### Frontend commit / form-submit path

`frontend/lib/src/components/widgets/TextInput/TextInput.tsx` already owns the pipeline this feature extends:

| Piece | Current behavior | Change |
| --- | --- | --- |
| `validateBeforeCommit` | Empty `null`/`""` always returns `true` and clears user error; then `configError`; then regex | Insert required-empty check **first** |
| `tryCommitOutsideForm` | If dirty and `validateBeforeCommit` fails, return `false` without `commitWidgetValue` (dirty stays true) | Unchanged — required failures ride this |
| `handleBlur` in-form | If dirty, `commitWidgetValue()` with **no** regex check | Unchanged — required also waits until submit |
| `handleBlur` / Enter / live outside form | `tryCommitOutsideForm` | Unchanged call sites |
| `handleClear` (search X) | Always `commitWidgetValue("")` because empty bypasses validate | Branch on `element.required` |
| Form-submit effect | Registers iff `inForm && hasValidationConfig` | Register iff `inForm && (element.required \|\| hasValidationConfig)` |
| `formSubmitValidatorRef` | `validateBeforeCommit(uiValue)` then flush dirty via `widgetMgr.setStringValue` | Same callback; now also covers required-only widgets. Keep `dirty` true on failure so `useUpdateUiValue` does not overwrite the value being corrected |
| `displayedError` | Only if `hasValidationConfig` (`configError ?? userError`) | Also show required message when the required check failed |
| `aria-invalid` / `aria-describedby` / hidden `role="alert"` | Follow `displayedError` | Unchanged once `displayedError` includes required |
| `updateWidgetMgrState` | `triggerRerun: false` when `element.ignoreRerun` | Unchanged — blocked commits never call this |

`WidgetStateManager.submitForm` (`frontend/lib/src/WidgetStateManager.ts`):

- `addFormSubmitValidator(formId, widgetId, validator)` stores per-widget callbacks on `FormState.submitValidators`.
- `submitForm` runs **every** validator (no short-circuit), then aborts if any returned `false` — **before** copying `form.widgetStates`, sending the rerun, or emitting `formCleared` (`clear_on_submit`).
- `removeFormSubmitValidator` on unmount (do not resurrect a phantom form via `getOrCreateFormState`).

`useOnInputChange` writes form pending on every in-form keystroke (no required check). That is intentional: “local field only” means no **backend** commit.

`useUpdateUiValue`: if `dirty` is false, it copies `value` into `uiValue`. Failed outside-form required commits **must leave `dirty === true`**, or the empty UI snaps back / the last accepted value is lost from the field (the widget-mgr value must stay as last accepted).

`on_change="ignore"`: `commitWidgetValue` → `setStringValue(..., { triggerRerun: false })`. A failed `validateBeforeCommit` never reaches that, so ignore cannot take an empty pending value.

### Validation helpers

`frontend/lib/src/components/widgets/TextInput/validation.ts`:

- `passesTextInputValidation` already skips only `null` / `""` (not whitespace). **Do not fold trim into this.**
- Add `REQUIRED_FIELD_MESSAGE` and `isRequiredEmptyText` here (tech spec: “next to `validation.ts` or a tiny sibling”). Prefer **this file** so `st.text_area` can import later without a second helper.

### WidgetLabel

`frontend/lib/src/components/widgets/BaseWidget/WidgetLabel.tsx`:

- Props: `label`, `children` (help icon), `disabled`, `labelVisibility`, `htmlFor`.
- Visual label text is already in `<span aria-hidden="true">` (accessible name lives on the control).
- `labelVisibility` uses `LabelVisibilityOptions` (`frontend/lib/src/util/utils.ts`): `Visible` / `Hidden` / `Collapsed`. Hidden keeps layout (`visibility: hidden`); collapsed is `display: none`.
- Styling: `StyledWidgetLabel` uses `theme.fontSizes.sm` / `theme.colors.bodyText`. Caption-sized muted marker: `theme.fontSizes.twoSm` (`0.75rem`) and `theme.colors.fadedText60` (secondary text). Add a `StyledRequiredMarker` in `BaseWidget/styled-components.ts`.

### Tests already in place to extend

- Python: `lib/tests/streamlit/elements/text_input_test.py` (`test_just_disabled`, `test_stable_id_with_key` which already toggles `disabled` with a key, `test_validate_*`, `test_whitelisted_stable_key_kwargs`).
- Typing: `lib/tests/streamlit/typing/text_input_types.py` (keyword-only params; return type from `value`, not from `required`).
- Frontend: `TextInput.test.tsx` (search clear, empty bypass, form submit block, clear-on-submit, ignore `triggerRerun`, live empty commit); `validation.test.ts`; `WidgetLabel.test.tsx`; `WidgetStateManager.test.ts` `submitForm` + validators.
- E2E: `e2e_playwright/st_text_input.py` + `st_text_input_test.py`. `TEXT_INPUT_ELEMENTS = 42` — bump when adding widgets. Prefer `get_element_by_key` / `get_text_input`. `get_text_input` uses `filter(has_text=label)` (substring), so `(required)` suffix will not break existing locators. Existing validate form test is the template for required form gating.

### Architecture (commit → rerun)

User gesture → `validateBeforeCommit` → (if true) `commitWidgetValue` → `useBasicWidgetState` / `widgetMgr.setStringValue` → `onWidgetValueChanged` → `BackMsg` `ClientState.widget_states` → backend `SessionState` → script rerun. Forms defer the last step until `submitForm` after validators pass. `required` is a **commit gate**; it does not change protobuf value types or backend deserialize.

### Embedded skills

`lib/streamlit/.agents/skills/AGENTS.md`: keep the public `st` API overview concise; do **not** call out specific parameters. Theming and Markdown are unchanged. **Do not update** `references/api-reference.md`, `theme.md`, or `markdown.md`. Do not add a new skill page.

(`references/session-state.md` already documents that widget constraints are client-side; leaving it unchanged is consistent with “no unnecessary params” in the API overview. AppTest can still `set_value("")` — no `lib/streamlit/testing/` changes.)

---

## 3. Files to create or modify

### Proto

| File | Change |
| --- | --- |
| `proto/streamlit/proto/TextInput.proto` | `bool required = 20;` + `// Next: 21`. Comment: emptiness gate; not part of widget identity. |
| Generated (via `make protobuf`, commit them) | `lib/streamlit/proto/TextInput_pb2.py`, `TextInput_pb2.pyi`, `frontend/protobuf/proto.js`, `frontend/protobuf/proto.d.ts` |

### Backend

| File | Change |
| --- | --- |
| `lib/streamlit/elements/widgets/text_widgets.py` | Keyword-only `required: bool = False` on both overloads, public `text_input`, and `_text_input`. Forward through the public wrapper. Set `text_input_proto.required = required`. **Omit** from `compute_and_register_element_id`. Numpydoc (emptiness, forms vs outside, compose with `validate`, first-run empty, client-side note, disabled footgun). Search-type blurb: X stays, does not commit empty. |

### Frontend — shared

| File | Change |
| --- | --- |
| `frontend/lib/src/components/widgets/BaseWidget/WidgetLabel.tsx` | `required?: boolean`. When `required && (labelVisibility === Visible \|\| labelVisibility == null)`, append muted caption `(required)` with `aria-hidden` (inside the existing hidden label span or a sibling span). Do **not** append in Python markdown. |
| `frontend/lib/src/components/widgets/BaseWidget/styled-components.ts` | `StyledRequiredMarker`: `fontSize: theme.fontSizes.twoSm`, `color: theme.colors.fadedText60`, `marginLeft: theme.spacing.xs`. |
| `frontend/lib/src/components/widgets/BaseWidget/WidgetLabel.test.tsx` | Marker shown / omitted / `aria-hidden`; hidden & collapsed omit it; `required={false}` omits it. |
| `frontend/lib/src/components/widgets/TextInput/validation.ts` | `REQUIRED_FIELD_MESSAGE = "This field is required"`; `isRequiredEmptyText(value: string \| null): boolean`. |
| `frontend/lib/src/components/widgets/TextInput/validation.test.ts` | `null` / `""` / `"   "` / `"\\n"` empty; `"a"` / `" a "` not empty. Constant string. |

### Frontend — TextInput

| File | Change |
| --- | --- |
| `frontend/lib/src/components/widgets/TextInput/TextInput.tsx` | See §4. |
| `frontend/lib/src/components/widgets/TextInput/TextInput.test.tsx` | See §6. |

### Tests / docs

| File | Change |
| --- | --- |
| `lib/tests/streamlit/elements/text_input_test.py` | Proto default false; `required=True` sets field; **not** in widget ID (keyed + unkeyed). |
| `lib/tests/streamlit/typing/text_input_types.py` | `required=True` / `False` / omitted; return type still from `value`. Include in the “all params” `assert_type` blocks. |
| `e2e_playwright/st_text_input.py` | Required widgets (form of two, outside-form, email+required). Bump count. |
| `e2e_playwright/st_text_input_test.py` | `TEXT_INPUT_ELEMENTS`; new scenarios; snapshot of marker + error. |

No new files required. No `useFormSubmitValidator` / `useRequiredCommit` / mixin.

---

## 4. Implementation steps (order)

Follow `wiki/new-feature-guide.md`.

### Step 1 — Proto

In `TextInput.proto` after `live_debounce_ms`:

```protobuf
  // If true, empty / whitespace-only values cannot be committed (client-side).
  // Not part of widget identity (same as disabled).
  bool required = 20;
  // Next: 21
```

Run `make protobuf` from repo root. Commit generated Python + TS protobuf outputs.

### Step 2 — Python API

1. Add `required: bool = False` to both `@overload`s, `text_input`, and `_text_input` (keyword-only, next to `disabled`).
2. Pass `required=required` from `text_input` into `_text_input`.
3. After `text_input_proto.disabled = disabled`, set `text_input_proto.required = required`.
4. Do **not** add `required=` to `compute_and_register_element_id(...)`.
5. Docstring `required : bool` — copy pills structure, adapt:

   - First line: whether a non-empty value is required. Default ``False``.
   - Empty and whitespace-only cannot be committed.
   - Outside a form: clear + blur/Enter does not rerun; field shows ``This field is required``; last accepted value is kept.
   - Inside a form: submit is blocked until non-empty; ``clear_on_submit`` does not run on failure. Submit button stays enabled.
   - First run still returns the empty default; callers still write ``if name:``.
   - Composes with ``validate``: empty fails required and skips validate; non-empty skips required and runs validate. ``type="email"`` / ``"url"`` without ``required`` still allow empty.
   - ``type="search"`` keeps the clear button; it does not commit empty when ``required=True``.
   - ``on_change="ignore"``: blocked empty is not a pending value.
   - ``.. note::`` client-side / bypass (mirror `validate`). Mention disabled empty required can trap a form.

6. Metrics: no extra code. Optional one-liner in `metrics_util_test.py` with `required=True` mirroring `disabled=True` — not required if kwargs recording is already covered.

### Step 3 — Shared frontend helpers

**`validation.ts`:**

```ts
export const REQUIRED_FIELD_MESSAGE = "This field is required"

export function isRequiredEmptyText(value: string | null): boolean {
  return value === null || value.trim() === ""
}
```

Keep `passesTextInputValidation` skip as `null` / `""` only.

**`WidgetLabel`:** optional `required?: boolean`. Render `(required)` only when `required` is true **and** label visibility is visible (treat `undefined` as visible). `aria-hidden` on the marker (duplicate of `aria-required` on the control). Place after the markdown label, before `children` (help icon). `data-testid="stWidgetLabelRequired"` for tests.

Do not pass `required` from other widgets yet.

### Step 4 — `validateBeforeCommit` and error UI

In `TextInput.tsx`:

1. Read `element.required`.
2. Add `hasRequiredError` state (boolean, like `hasUserError`). Do **not** store the message string.
3. Rewrite `validateBeforeCommit(valueToValidate)`:

   1. If `element.required && isRequiredEmptyText(valueToValidate)`: `setHasRequiredError(true)`, `setHasUserError(false)`, return `false`.
   2. If `valueToValidate === null || valueToValidate === ""`: `setHasRequiredError(false)`, `setHasUserError(false)`, return `true` (today’s validate-skip).
   3. Else existing path: `configError` → `isUserValueInvalid` / regex. Clear `hasRequiredError` on this branch.

4. `displayedError`:

   ```ts
   const requiredError = hasRequiredError ? REQUIRED_FIELD_MESSAGE : null
   const validateDisplayed = hasValidationConfig
     ? (configError ?? userError)
     : null
   const displayedError = requiredError ?? validateDisplayed
   ```

   Required error wins while empty; once the user types non-empty, required clears and validate/config can show.

5. `handleAcceptedChange`: also `setHasRequiredError(false)` while typing (same as today’s `setHasUserError(false)`).
6. `onFormCleared`: also `setHasRequiredError(false)`.
7. Control a11y: `aria-required={element.required ? true : undefined}` on `StyledInputElement`. Do **not** set native `required` / React Aria `isRequired` (`validationBehavior="aria"` stays; no second native invalid state).
8. `<WidgetLabel required={element.required} ...>`.
9. Form-submit effect:

   ```ts
   if (!inForm || !(element.required || hasValidationConfig)) return
   ```

   Include `element.required` in the dependency array. Validator body stays `formSubmitValidatorRef` → `validateBeforeCommit` then dirty flush. Failed submit must not `setDirty(false)` (already true for Enter-to-submit).

### Step 5 — Search clear

Replace `handleClear` (~535–542):

- Always: `cancelLiveCommit()`, `setUiValueAndRef("")`, keep showing the X only when `uiValue` is non-empty (`showClearButton` unchanged).
- If `element.required && inForm`: clear both error flags; `commitWidgetValue("")` (stage form pending, **no** error until submit) — same as backspace + `useOnInputChange`.
- If `element.required && !inForm`: `setHasRequiredError(true)`, `setHasUserError(false)`, `setDirtyAndRef(true)`, **do not** `commitWidgetValue`. `lastCommittedValueRef` / widget mgr stay on last accepted (covers `ignoreRerun`).
- If `!element.required`: today’s `commitWidgetValue("")`.

`preventFocusLoss` on mousedown stays so blur does not commit the pre-clear value.

### Step 6 — Tests

Python, typing, Vitest, then E2E (`make run-e2e-test e2e_playwright/st_text_input_test.py`). `make autofix` then `make check`.

---

## 5. Key decisions and trade-offs

| Decision | Choice | Why |
| --- | --- | --- |
| Shared vs widget-local | Share only `WidgetLabel.required` and `REQUIRED_FIELD_MESSAGE` / `isRequiredEmptyText`. Keep commit in TextInput. | Tech spec: no `useRequiredCommit`, no mixin, no generic `isEmpty(widgetType)`. |
| Helpers live in `validation.ts` | Not a sibling file | One import for text_area later; trim-vs-validate-skip is easy to get wrong if inlined. |
| Required error as boolean + constant | Not a stored message string | Matches `hasUserError` + proto `validateMessage` (message can change without remount). Required copy is fixed. |
| Register form validator when `required \|\| hasValidationConfig` | Not only when regex is set | A required field with no `validate` must still block submit (never-touched empty). |
| In-form blur still skips the check | Same as `validate` | Spec: errors at submit so all invalid fields can show; `useOnInputChange` already stages pending. |
| Search X kept when required | Do not hide | Typed-widget empty-while-editing; hiding would mix with selectbox “no choice”. |
| In-form required X still writes form pending `""` | Do not skip `WidgetStateManager` | Spec: “no backend commit,” not “no form-pending write.” Skipping would leave the previous staged string and could submit the old value if validation were wrong. |
| Outside-form required X does not write widget mgr | Keep last accepted | Spec + ignore: clearing must not replace pending `"world"` with `""`. `dirty` stays true so `useUpdateUiValue` does not restore the displayed empty field from mgr **until** a successful commit; after a later remount/rerun, mgr still has `"world"` (Python never saw `""`). |
| Do not hash `required` | Same as `disabled` | Toggling required must not reset state. |
| Return type stays `str` / `str \| None` from `value` | No `Literal[True]` overload | First run can still be empty (product spec). Pills narrow only because selection + default guarantees a value. |
| No native HTML `required` | Streamlit error chrome + `aria-required` | Forms are not native submits; `validate` already rejected constraint validation. |
| No Python deserialize check | Client-side MVP | Same contract as `validate`. Document bypass. |
| No embedded skill API/theme/markdown edits | Concise public API overview; no theme/markdown change | Per skill AGENTS.md + research scope. |
| Disabled + required still gates | No skip | Match `validate`; document form-trap footgun. |
| `displayedError` prefers required over validate while empty | Required-first pipeline | Whitespace-only + both flags → `This field is required`, not the regex message. |

**Live + required:** live already goes through `tryCommitOutsideForm` → `validateBeforeCommit`. Empty/whitespace live pauses are blocked automatically. No live-specific protocol.

**Query params:** blocked outside-form empty must not call `setStringValue`, so the URL is not updated. In-form keystroke/URL staging before submit is the same caveat as `validate`.

---

## 6. Test strategy

### Frontend unit — `validation.test.ts`

- `isRequiredEmptyText`: `null`, `""`, `"   "`, `"\\t\\n"` → true; `"a"`, `" a "`, `"0"` → false.
- `passesTextInputValidation` still passes `null`/`""` and still **fails** `"   "` against `^[a-z]+$` (regression: do not fold trim into validate-skip).

### Frontend unit — `WidgetLabel.test.tsx`

- `required` + visible: `(required)` in the document, `aria-hidden`, caption/muted styles if asserted.
- `required` + `Hidden` / `Collapsed`: no marker.
- `required={false}` / omitted: no marker.
- Help icon still not inside `aria-hidden` (existing contract).

### Frontend unit — `TextInput.test.tsx`

Copy existing validate/form/ignore tests. Use `getProps({ required: true, ... })`.

| Case | Assert |
| --- | --- |
| Empty commit blocked outside form | Type then clear then blur/Enter: no extra `setStringValue("")`; error icon; `aria-invalid`; `role="alert"` text `This field is required`; `aria-required="true"` |
| Empty commit allowed when `required=False` | Existing “allows empty strings to bypass validation” still passes; no required alert |
| Validate still skipped for `""`/`null` when `required=False` | Clear + blur with `validateRegex` commits `""`, no error |
| Whitespace-only + `required=False` + validate | `"   "` + `^[a-z]+$` → validate error, **not** required message; no commit |
| Whitespace-only + `required=True` | `"   "` → required message, no validate message, no commit |
| Required vs validate error | Empty → required copy; `"123"` + `^[a-z]+$` → validate copy, not required |
| Form submit runs all validators | Two required (or required+invalid) inputs; `submitForm` false; **both** errors; `sendRerunBackMsg` not called |
| `clear_on_submit` not invoked on failure | `setFormSubmitBehaviors(formId, true)`; failed submit; values not reset to default (mirror `clears validation errors when a clear-on-submit form resets` inverse) |
| Search clear does not commit when required | SEARCH + `required`; type; click X; value `""` in the input; `setStringValue` **not** called with `""`; error shown outside form |
| Search clear still commits when `required=False` | Existing clear test unchanged |
| In-form search clear | Stages pending, **no** error until `submitForm` |
| `on_change="ignore"` + `required=True` | `ignoreRerun: true`; type `"world"` + Enter (`setStringValue` with `triggerRerun: false`); then clear/X or backspace+blur; last mgr value still `"world"`; error on local UI; `sendRerunBackMsg` not called with empty |
| Form validator registered for required without validate | Empty required-only in a form; `submitForm` blocked |
| Deregister on unmount | Same as validate unmount test, with `required: true` and no regex |
| Initial render | No error icon on empty required |
| `aria-required` | Present iff `required` |
| `(required)` marker | Visible for required + default label; absent when `labelVisibility` hidden |
| Live empty + required | Optional: `renderLive({ required: true, default: "hello" })`; clear; advance timer; no commit of `""` |

Keep existing tests for in-form blur skipping validation, invalid regex still allowing empty **when `required=False`**.

### Python — `text_input_test.py`

- `st.text_input("label")` → `c.required is False`.
- `required=True` / `False` → proto field matches (`test_just_disabled` pattern).
- **Not in widget ID:**
  - Keyed: extend `test_stable_id_with_key` (already changes `disabled`) **or** a dedicated test: same key, `required=False` then `True` → `id1 == id2`.
  - Unkeyed: two calls differing only by `required` → same `id` (must omit it from `compute_and_register_element_id`).
- Do **not** add `required` to `test_whitelisted_stable_key_kwargs` (whitelist stays `max_chars`, `validate`).
- Label proto stays `"the label"` (no Python `(required)` suffix).

### Public typing — `text_input_types.py`

```python
assert_type(text_input("Enter text", required=True), str)
assert_type(text_input("Enter text", required=False), str)
assert_type(text_input("Enter text", value=None, required=True), str | None)
```

Add `required=True` to the combined-parameter `assert_type` blocks. No invalid-call tests (bool is always valid).

### E2E — extend `st_text_input.py` / `st_text_input_test.py`

Add widgets; increment `TEXT_INPUT_ELEMENTS` from 42. Prefer keys. Mix `fill` / `type`. One targeted negative per scenario. Snapshot height &lt; 640px.

Suggested app widgets:

```python
with st.form("required_text_input_form", clear_on_submit=True):
    st.text_input("Name", key="required_name", required=True)
    st.text_input("Email", key="required_email", type="email", required=True)
    required_form_submitted = st.form_submit_button("Submit required text input form")
st.write("required form submitted:", required_form_submitted)
st.write("required name:", st.session_state.get("required_name", ""))
# rerun counter already exists (validation_rerun_counter or a dedicated one)

required_sql = st.text_input("SQL", key="required_sql", required=True)
st.write("required sql:", required_sql)

# optional: search + required, ignore + required if not covered enough by unit tests
```

| E2E case | Assert |
| --- | --- |
| Form with two required text_inputs | Submit empty; **both** error icons; both `role="alert"` = `This field is required`; form submitted False; rerun counter unchanged; fields **not** cleared (`clear_on_submit`) |
| Failed form submit a11y | Visually hidden `role="alert"` present (not tooltip-only) |
| Recover | Fill both valid (email `a@b.co`); submit; values written; alerts gone |
| Outside-form empty blur does not rerun | Fill SQL, commit, then clear + blur; `required sql:` stays previous; rerun counter unchanged; error visible |
| Email type + required | Empty blur after touching: required error (not email format). Invalid `"abc"`: email validate message, no rerun. Valid `"a@b.co"`: commits |
| Label marker snapshot | `assert_snapshot` of a required widget (light/dark via `themed_app` if cheap) |
| Search X optional | If a required search widget is added: X visible; click does not rerun / does not empty Python value |

Do not mark these `external_test`. Ignore snapshot mismatches locally; they are updated manually.

### Commands

```text
make protobuf
uv run pytest lib/tests/streamlit/elements/text_input_test.py
make python-types   # includes typing/text_input_types.py
cd frontend && yarn test lib/src/components/widgets/TextInput/validation.test.ts \
  lib/src/components/widgets/TextInput/TextInput.test.tsx \
  lib/src/components/widgets/BaseWidget/WidgetLabel.test.tsx
make run-e2e-test e2e_playwright/st_text_input_test.py
make autofix
make check
```

---

## 7. Explicit non-goals (this branch)

- `st.text_area` / number / date / time / datetime / selectbox / multiselect `required`
- Pills/segmented form-gating follow-up
- Custom required message, server-side required, native `required`
- Changing `passesTextInputValidation` empty definition
- Hashing `required` into element ID
- Disabling `st.form_submit_button` while fields are empty
- AppTest API changes (`TextInput.set_value("")` remains allowed)
- Embedded skill API/theme/markdown pages
