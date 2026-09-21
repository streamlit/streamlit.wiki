# Implementation plan: `on_change="ignore"` for `st.date_input`

**Scope:** this PR adds `on_change="ignore"` to `st.date_input` only. Do not implement.

**Issues:** related [#5827](https://github.com/streamlit/streamlit/issues/5827) (do **not** close; already assigned to lukasmasuch). Spec [#14787](https://github.com/streamlit/streamlit/issues/14787).

**Spec:** `specs/2026-04-14-on-change-modes/product-spec.md`.

---

## 1. Feature requirements (scoped to `st.date_input`)

From the spec, for this widget only:

| `on_change` | Rerun | Callback | Behavior |
|---|---|---|---|
| `"rerun"` (new default) | Yes | No | Current behavior: commit schedules a rerun |
| `None` | Yes | No | Alias for `"rerun"` (backwards compatible) |
| `"ignore"` | No | No | UI updates; value buffered in `WidgetStateManager`; Python sees the old value until something else reruns |
| callable | Yes | Yes | Unchanged |

Additional spec rules that apply:

- Frontend visual state updates immediately.
- If `bind="query-params"`, the URL updates **on commit** even when ignore is set (same as widgets inside a form). Python still does not receive the value until the next rerun. Reload/share uses the updated URL.
- Unbound ignore commits live only in browser memory; a refresh before the next rerun drops them.
- Inside `st.form`, ignore has **no effect**: the form already batches until submit.
- Trigger widgets are out of scope. `st.date_input` is stateful, so it is in scope.

`st.date_input` already has `on_change` (callback only). Today `_date_input` calls `validate_on_change_mode(..., supported_modes=())`, so `on_change="ignore"` raises `StreamlitAPIException` (`unsupported-on-change-mode`). This PR turns on `("rerun", "ignore")`.

**Default change is type-only:** changing the signature default from `None` to `"rerun"` does not change runtime. `validate_on_change_mode(None)` and `validate_on_change_mode("rerun")` both return `None`; `ignore_rerun` stays protobuf-default `false` unless the string is `"ignore"`.

---

## 2. Existing patterns to copy

Ignore is already shipped for slider, select_slider, selectbox, multiselect, radio, checkbox/toggle, text_input, number_input, and text_area. Copy that stack. Closest analogs:

- **Python + proto + docstring:** checkbox (`lib/streamlit/elements/widgets/checkbox.py`) and radio (`radio.py`).
- **Commit-on-close / typing:** text_area and number_input (date_input buffers segment edits until popover close, like those widgets buffer keystrokes until blur/Enter).
- **Frontend `set*Value` spread:** every shipped widget uses the same `updateWidgetMgrState` snippet.

### 2.1 Python (checkbox / radio / text_area)

```python
on_change: WidgetCallback | OnChangeMode | None = "rerun"

on_change_callback = validate_on_change_mode(
    on_change,
    supported_modes=("rerun", "ignore"),
)

check_widget_policies(self.dg, key, on_change_callback, ...)

if isinstance(on_change, str) and on_change == "ignore":
    proto.ignore_rerun = True

register_widget(..., on_change_handler=on_change_callback, ...)
```

**Critical:** keep the original `on_change` argument. `validate_on_change_mode` returns the **callback** (`None` for `"rerun"` / `"ignore"` / `None`). Date input currently **overwrites** the parameter:

```python
# time_widgets.py _date_input today — do not keep this
on_change = validate_on_change_mode(
    on_change,
    supported_modes=(),
)
```

Rename to `on_change_callback` like radio (`_radio` around the `validate_on_change_mode` call) and checkbox (`_checkbox`). Then `isinstance(on_change, str) and on_change == "ignore"` still sees `"ignore"`.

Import `OnChangeMode` from `streamlit.runtime.state` (already exported). `time_widgets.py` currently imports `validate_on_change_mode` but not `OnChangeMode`.

### 2.2 Proto comment (match `TextArea.proto` / `Checkbox.proto` word-for-word)

```protobuf
  // Set by on_change="ignore": do not schedule a rerun; buffer the value until
  // the next rerun. Bound widgets still update the URL when the value is
  // committed. Inside a form, this flag has no effect because the form batches
  // values until submit.
  bool ignore_rerun = 15;
  // Next: 16
```

`DateInput.proto` last field is `query_param_key = 14`. Next unused number is **15**.

### 2.3 Frontend (checkbox `updateWidgetMgrState`)

```ts
widgetMgr.setBoolValue(element.id, vws.value, {
  formId: element.formId,
  fragmentId,
  fromUser: vws.fromUser,
  // on_change="ignore" buffers the value without scheduling a rerun.
  // WidgetStateManager ignores triggerRerun inside forms (the form owns
  // commit timing).
  ...(element.ignoreRerun ? { triggerRerun: false } : {}),
})
```

Date input's equivalent is `widgetMgr.setStringArrayValue` in `DateInput.tsx` `updateWidgetMgrState`. Spread the same options there. **Do not** add `triggerRerun` at other call sites: `handleSingleChange`, `handleRangeChange`, `handleFormCommit`, `handleRangeFormCommit`, calendar click, clear, and paste all already go through this helper (or through `setValueWithSource` → this helper).

`WidgetStateManager` already implements ignore:

- `shouldTriggerRerun` = `update.triggerRerun ?? update.fromUser`
- `onWidgetValueChanged`: forms → pending-changes only; else flush only if `shouldTriggerRerun`
- `maybeSyncValueToUrl` still runs for `fromUser: true` even when `triggerRerun: false`

No `WidgetStateManager.ts` changes.

### 2.4 Docstring (mirror checkbox + bind paragraph from number_input / text_area)

`on_change` heading:

```
on_change : callable, "rerun", "ignore", or None
```

Body: copy checkbox/radio structure; use **date_input commit language** in the `"rerun"` bullet (like number_input lists Enter/blur/+/-):

- `"rerun"` (default): rerun when the user **commits** a new value (selecting a date in the calendar, closing the popover after typing a complete date, pasting a date, or clearing the value).
- `"ignore"`: no rerun on commit; UI still updates; value available on the next rerun; ignored commits are held in the browser and lost on refresh unless `bind="query-params"`; inside `st.form` this has no effect.
- callable: rerun + callback before the rest of the app.
- `None`: same as `"rerun"`; backwards compatibility; shouldn't be used.

`bind` extra paragraph (after the existing ISO / range URL paragraph), matching text_area / number_input:

```
When ``on_change="ignore"``, the URL is updated as soon as the
value is committed (selecting a date in the calendar, closing
the popover after typing a complete date, pasting a date, or
clearing the value); typing in the field alone does not update
it. As with widgets inside a form, the URL can show a value
that Python hasn't received yet. Python receives the new value
on the next rerun, so a page load or share uses the updated
URL value.
```

---

## 3. Date-input-specific notes

`st.date_input` is not a click-toggle like checkbox. Commits are centralized, but **when** they fire differs by interaction:

| Interaction | Commits to WSM? | Where |
|---|---|---|
| Calendar cell click (single) | Immediately; popover closes | `SingleDateInput.handleCalendarChange` → `onChange` → `handleSingleChange` → `setValueWithSource` |
| Segment typing | **No** until popover close (Escape / click outside / blur-out) | Local `displayValue`; `onValidate` only |
| Popover close with a complete date | Yes | close-detection → `onChange` |
| Popover close empty, **single** non-clearable | Revert display; **no** WSM write | existing behavior |
| Popover close empty, **range** | Yes, `[]` | range close-empty |
| Clear button | Immediately, `[]` | `handleClear` → `onChange(null)` |
| Paste of a full date | Immediately | `handlePaste` → `onChange` |
| Form submit race | Sync WSM write | `handleFormCommit` / `handleRangeFormCommit` → `updateWidgetMgrState` directly |

All of those WSM writes already go through `updateWidgetMgrState`. **Keep it that way.** One spread of `triggerRerun: false` covers calendar, typing-then-close, clear, paste, range, empty, and form.

### Single vs range vs empty (`value=None`)

- **Single date:** wire value is `string[]` of length 1, ISO `YYYY-MM-DD`. Python returns `date`.
- **Range:** `is_range=true`; wire value length 0–2; URL uses **repeated** query params (`urlFormat: "repeated"` already in `DateInput.tsx`). Python returns a tuple. Incomplete range: first calendar click of a new selection may not write; the complete range write still uses `updateWidgetMgrState`.
- **Empty (`value=None`):** proto `default` is `[]`; `clearable=(parsed_values.value is None)`. Ignore + clear commits `[]`; Python returns `None`; bound URL uses empty `?key=` (already documented on `date_input`).

Do **not** special-case ignore per mode. Proto field is one bool.

### Query-param binding

Dates on the URL are ISO `YYYY-MM-DD` (existing `bind` docstring). Ignore does not change format. WidgetStateManager updates the URL on `fromUser` commits regardless of `triggerRerun`. E2E should assert URL update **on commit**, not while typing (`type_date(..., commit=False)`).

### Forms

`handleFormCommit` already calls `updateWidgetMgrState`. After the spread, `triggerRerun: false` is forwarded, but WSM ignores it inside a form (pending-changes set only). Python unit test: `on_change="ignore"` inside `st.form` does not raise and still sets `ignore_rerun=True` on the proto (copy checkbox/radio).

### Commit-on-close vs typing

E2E and vitest must not treat keystrokes as commits. `type_date` in `e2e_playwright/shared/app_utils.py` documents this: segment edits buffer until Escape (default `commit=True`). Pass `commit=False` to assert no URL update / no WSM write. Calendar click is the immediate-commit path (like number_input steppers).

---

## 4. Files to modify

No new files.

| Layer | File | Change |
|---|---|---|
| Proto | `proto/streamlit/proto/DateInput.proto` | `bool ignore_rerun = 15;` + comment + `// Next: 16` |
| Generated (gitignored) | `lib/streamlit/proto/DateInput_pb2.py`, `DateInput_pb2.pyi`, `frontend/protobuf/proto.js`, `proto.d.ts` | Produced by `make protobuf`; not committed (see `.gitignore`) |
| Backend | `lib/streamlit/elements/widgets/time_widgets.py` | **`date_input` / `_date_input` only** — 3 overloads + implementation + docstring. Do not touch `time_input` / `datetime_input` |
| Python tests | `lib/tests/streamlit/elements/date_input_test.py` | New `DateInputOnChangeModeTest` |
| Typing tests | `lib/tests/streamlit/typing/date_input_types.py` | `"rerun"` / `"ignore"` on single, `None`, and range overloads |
| Frontend | `frontend/lib/src/components/widgets/DateInput/DateInput.tsx` | Spread `triggerRerun: false` in `updateWidgetMgrState` |
| Vitest | `frontend/lib/src/components/widgets/DateInput/DateInput.test.tsx` | New `describe("on_change='ignore' mode")` |
| E2E app | `e2e_playwright/st_date_input.py` | Ignore widget + run counter + Apply button |
| E2E test | `e2e_playwright/st_date_input_test.py` | `test_date_input_on_change_ignore`; bump `NUM_DATE_INPUTS` |

**Do not modify:** `SingleDateInput.tsx`, `RangeDateInput.tsx`, `dateInputUtils.ts`, `WidgetStateManager.ts`, `Element.proto`, `lib/streamlit/runtime/state/common.py`, agent skills (already describe ignore generically), `time_input` / `datetime_input` in the same mixin file.

---

## 5. Implementation steps (order)

Follow `wiki/new-feature-guide.md`.

### Step 1 — Protobuf

Edit `proto/streamlit/proto/DateInput.proto`. After `query_param_key = 14`, add the `ignore_rerun` field and comment from §2.2. Field number **15**. Add `// Next: 16`.

Do not register anything in `Element.proto` (`date_input` already exists).

### Step 2 — `make protobuf`

```bash
make protobuf
```

Regenerates Python `*_pb2.py` / `*_pb2.pyi` and frontend `proto.js` / `proto.d.ts` (all gitignored). After this, `DateInputProto` in TS has `ignoreRerun?: boolean` (protobuf3 bool default false).

### Step 3 — Backend (`time_widgets.py`)

1. Add `OnChangeMode` to the `streamlit.runtime.state` import.
2. Update **all three** `@overload` signatures of `date_input` plus the `@gather_metrics("date_input")` implementation plus `_date_input`:

   `on_change: WidgetCallback | OnChangeMode | None = "rerun"`

3. Replace the `on_change : callable` docstring block and add the `bind` ignore paragraph (wording in §2.4).
4. In `_date_input`:
   - `on_change_callback = validate_on_change_mode(on_change, supported_modes=("rerun", "ignore"))`
   - Pass `on_change_callback` to `check_widget_policies` and `register_widget(..., on_change_handler=on_change_callback)`
   - After `query_param_key` assignment, before `DateInputSerde`:

     ```python
     if isinstance(on_change, str) and on_change == "ignore":
         date_input_proto.ignore_rerun = True
     ```

Leave `time_input` and `datetime_input` at `supported_modes=()`. They remain follow-ups.

### Step 4 — Python unit tests

Add `DateInputOnChangeModeTest` at the end of `date_input_test.py` (after `DateInputBindQueryParamsTest`), copied from `RadioOnChangeModeTest` / `TextAreaOnChangeModeTest` / `CheckboxOnChangeModeTest`.

`date_input_test.py` already imports `StreamlitValueError`, `parameterized`, `patch`, `MagicMock`. Add `from typing import Any` if using the radio-style parameterized `on_change: Any`.

Run:

```bash
uv run pytest lib/tests/streamlit/elements/date_input_test.py
```

Typing tests (mypy/ty, not pytest): add `on_change="rerun"` / `"ignore"` assertions in `date_input_types.py` for single `date`, `value=None` → `date | None`, and range → `DateWidgetRangeReturn`. Mirror `text_area_types.py` lines that assert `"ignore"` on both str and `value=None`.

### Step 5 — Frontend

In `DateInput.tsx` `updateWidgetMgrState`, change the `setStringArrayValue` options from:

```ts
widgetMgr.setStringArrayValue(element.id, vws.value, {
  formId: element.formId,
  fragmentId,
  fromUser: vws.fromUser,
})
```

to the checkbox spread (same comments). Invalid-date guard stays: if `!isValid`, still skip the write entirely.

`handleFormCommit` / `handleRangeFormCommit` already call this helper — no extra edits.

### Step 6 — Vitest

Add `describe("on_change='ignore' mode")` at the end of `DateInput.test.tsx`, copied from `Checkbox.test.tsx` / `Radio.test.tsx` / `TextArea.test.tsx`. Reuse existing helpers: `getProps`, `getSingleDateSegments`, `getRangeDateSegments`, `typeIntoSegment`, `openCalendarAndGetGrid` (or click year → `stDateInputCalendar`).

Run:

```bash
cd frontend && yarn test lib/src/components/widgets/DateInput/DateInput.test.tsx
```

### Step 7 — E2E

Append to `st_date_input.py` (end of file, like number_input/checkbox):

```python
if "runs" not in st.session_state:
    st.session_state.runs = 0
st.session_state.runs += 1
st.write("Runs:", st.session_state.runs)

ignore_date = st.date_input(
    "Ignore change date input",
    value=date(2025, 1, 15),
    key="ignore_date",
    on_change="ignore",
    bind="query-params",
)
st.write("Ignore date value:", ignore_date)

if st.button("Apply ignore date", key="apply_ignore_date"):
    st.write("Applied ignore date value:", ignore_date)
```

Bump `NUM_DATE_INPUTS` in `st_date_input_test.py` from **29 → 30** (`test_date_input_rendering` counts `stDateInput`).

Add `test_date_input_on_change_ignore` using helpers already imported there: `get_date_input`, `type_date`, `wait_for_app_run`, `wait_for_app_loaded`, `expect_prefixed_markdown`. Calendar: `app.get_by_test_id("stDateInputCalendar").get_by_label(...)` (same as `test_handles_date_selection`).

Run:

```bash
make run-e2e-test e2e_playwright/st_date_input_test.py
```

### Step 8 — Autofix and verify

```bash
make autofix
make check
```

---

## 6. Key decisions and trade-offs

- **One widget per PR.** Spec lists many widgets; the team ships them separately. Already shipped: slider, select_slider, selectbox, multiselect, radio, checkbox/toggle, text_input, number_input, text_area. This PR is **only** `st.date_input`. `time_input` and `datetime_input` live in the same Python file — easy to over-edit; do not.
- **Do not close #5827.** That issue tracks ignore for *all* stateful widgets. This PR is one slice. Link as related. Spec issue is #14787. #5827 is already assigned to lukasmasuch.
- **Default `None` → `"rerun"` is type-only.** Runtime of omitted `on_change` is unchanged. Update every public overload so typestubs stay honest.
- **Single `updateWidgetMgrState` spread, not per-handler.** Date input has more commit paths than checkbox. Putting `triggerRerun` only in the helper avoids missing calendar / clear / paste / formCommit. Do not thread `triggerRerun` through `SingleDateInput` / `RangeDateInput`.
- **E2E covers one bound single-date widget**, matching checkbox/radio/number_input (one ignore widget + Apply + reload). Range and empty are covered in Python proto tests (same field) and vitest (range write + clear). Adding extra E2E widgets would bump snapshot counts and duplicate the WSM path.
- **No agent-skill / architecture-doc edits.** `lib/streamlit/.agents/skills/developing-with-streamlit/references/performance.md` already documents `on_change="ignore"` generically. Architecture skill already mentions ignore. Per-widget API docs come from the Python docstring.

---

## 7. Test strategy

### 7.1 Python unit (`date_input_test.py`)

Copy `RadioOnChangeModeTest` (`lib/tests/streamlit/elements/radio_test.py`) almost verbatim. Widget call: `st.date_input("the label", on_change=...)`. Proto accessor: `self.get_delta_from_queue().new_element.date_input`.

Concrete cases:

1. **`test_on_change_mode_sets_ignore_rerun_proto_field`** — `@parameterized.expand` with `("ignore", "ignore", True)`, `("rerun", "rerun", False)`, `("none", None, False)`, `("callback", lambda: None, False)`. Assert `c.ignore_rerun is expected_ignore_rerun`.
2. **`test_on_change_invalid_mode_raises_exception`** — `on_change="invalid"` raises `StreamlitValueError`; message contains `on_change`, `'rerun'`, `'ignore'`, `a callback function`.
3. **`test_on_change_non_string_value_raises_exception`** — `on_change=[]`  `# type: ignore[arg-type]` raises `StreamlitValueError`.
4. **`test_on_change_ignore_allowed_inside_form`** — `@patch("streamlit.runtime.Runtime.exists", MagicMock(return_value=True))`; `with st.form("form"): st.date_input(..., on_change="ignore")`; `self.get_delta_from_queue(1).new_element.date_input.ignore_rerun is True` (index 1 because the form is also queued — same as checkbox/radio/text_area).

Optional but cheap: one extra parameterized row is unnecessary for range vs single; `ignore_rerun` does not depend on `is_range`. Existing ID-stability tests that pass `on_change=lambda: None` stay valid.

### 7.2 Typing (`date_input_types.py`)

Add next to the existing callback assertions:

```python
assert_type(date_input("foo", date(2024, 1, 1), on_change="rerun"), date)
assert_type(date_input("foo", date(2024, 1, 1), on_change="ignore"), date)
assert_type(date_input("foo", value=None, on_change="ignore"), date | None)
assert_type(
    date_input("foo", (date(2024, 1, 1), date(2024, 1, 31)), on_change="ignore"),
    DateWidgetRangeReturn,
)
```

Also `on_change=None` if not already present (checkbox has it; date_input currently only tests a callback).

### 7.3 Frontend unit (`DateInput.test.tsx`)

Copy the checkbox/radio/text_area ignore describe block. Shared setup:

```ts
async function flushScheduledRerun(): Promise<void> {
  await act(async () => {
    await new Promise(resolve => {
      setTimeout(resolve, 0)
    })
  })
}
```

Use a real `WidgetStateManager` with `sendRerunBackMsg: vi.fn()` (not only a spy on `setStringArrayValue`) so we can assert no rerun was scheduled.

Concrete cases (date-input flavors of the shipped tests):

1. **`passes triggerRerun: false when ignoreRerun is true`** — `getProps({ ignoreRerun: true }, { widgetMgr })`. Commit via segment type + `user.click(document.body)` (existing "segment editing" test). Last `setStringArrayValue` options include `fromUser: true, triggerRerun: false`. After `flushScheduledRerun()`, `sendRerunBackMsg` not called.
2. **`does not pass triggerRerun when ignoreRerun is false`** — same commit; options **omit** `triggerRerun`; `sendRerunBackMsg` **is** called.
3. **`does not change form batching when ignoreRerun is true`** — `formId: "testForm"`, capture `formsWithPendingChanges` like checkbox. Commit a date. Assert `triggerRerun: false` still forwarded, no `sendRerunBackMsg`, `pendingFormIds === Set(["testForm"])`.
4. **`does not commit on keystroke outside a form when ignoreRerun is true`** — type into year/month/day, **do not** close popover; `setStringArrayValue` not called after `mockClear`. (Existing behavior; ignore must not introduce live commits.)
5. **`passes triggerRerun: false when a calendar date is clicked`** — `openCalendarAndGetGrid` / click `getByRole("button", { name: /January 25, 1970/ })` (existing "calendar selection writes … exactly once"). Options include `triggerRerun: false`; no rerun. This is the date-input analog of number_input's stepper test.
6. **`passes triggerRerun: false when clear is clicked`** — `getProps({ ignoreRerun: true, default: [] })` so `clearable`; click `stDateInputClearButton`; `setStringArrayValue(..., [], { ..., triggerRerun: false })`. Analog of selectbox/number_input/multiselect clear tests. Covers empty/`value=None`.
7. **`passes triggerRerun: false for range commits`** — `isRange: true`, type start+end (or second calendar click from the existing range test), close popover; `setStringArrayValue` with a two-element ISO array and `triggerRerun: false`. Analog of slider's select_slider `setStringArrayValue` ignore test.

Do not add a dedicated paste ignore test unless 1–7 miss `updateWidgetMgrState`; paste already uses `onChange` → the same helper.

### 7.4 E2E (`st_date_input.py` + `st_date_input_test.py`)

Copy structure from `test_checkbox_on_change_ignore` / `test_radio_on_change_ignore` / `test_number_input_on_change_ignore` / `test_text_area_on_change_ignore`.

Helpers already used by date_input tests:

| Helper | Module | Use |
|---|---|---|
| `get_date_input(app, label)` | `e2e_playwright.shared.app_utils` | Locate by label |
| `type_date(field, *parts, commit=True)` | same | Type YYYY/MM/DD segments; Escape to commit |
| `wait_for_app_run` / `wait_for_app_loaded` | `e2e_playwright.conftest` | Catch delayed reruns; reload |
| `expect_prefixed_markdown` | `app_utils` | Python return value |
| `stDateInputCalendar` + `get_by_label` | Playwright | Calendar click (`test_handles_date_selection`) |
| `stDateInputField` | test id | `get_date_input(...).get_by_test_id("stDateInputField")` |

Suggested `test_date_input_on_change_ignore` flow:

1. `Runs: 1` visible; `Ignore date value:` is `2025-01-15`; URL has **no** `ignore_date=` (default omitted, same as bound_date tests).
2. `type_date(..., "2025", "02", "01", commit=False)` — field shows new digits; wait; URL still has no param; `Runs: 1`; Python markdown still `2025-01-15`. (text_area/number_input "fill without committing".)
3. Commit: `type_date` with `commit=True` (Escape) or `keyboard.press("Escape")` after step 2. `wait_for_app_run`. Assert `Runs: 1` and not `Runs: 2`; markdown still old value; URL matches `[?&]ignore_date=2025-02-01`.
4. Click `Apply ignore date`; `wait_for_app_run`. `Runs: 2`; markdown `Ignore date value: 2025-02-01` and `Applied ignore date value: 2025-02-01`.
5. **Calendar path (date-specific):** open the ignore field, click a different in-range day in `stDateInputCalendar` (pattern from `test_handles_date_selection`). `wait_for_app_run`. Still `Runs: 2`; URL updated to that ISO date; Python markdown still `2025-02-01` until Apply.
6. Optional type-then-click Apply (text_area/number_input): `commit=False` then click Apply so close-commit + rerun land together.
7. `app.reload()`; `wait_for_app_loaded`; bound value persists from URL (checkbox/radio/text_area).

Python `st.write` of a `date` renders ISO (`Value 1: 1970-01-01` in existing tests). Match that in markdown assertions.

---

## 8. Explicit non-goals / follow-ups

**This PR does not include:**

- `st.time_input` — same mixin file; keep `supported_modes=()`
- `st.datetime_input` — same
- `st.file_uploader`
- `st.color_picker`
- `st.camera_input` / `st.audio_input`
- `st.data_editor`
- `st.feedback`

Note those as follow-up PRs in the GitHub PR body. Do not close #5827 until the remaining widgets ship.

**Also out of scope:**

- Changing commit-on-close vs calendar-immediate behavior
- Query-param ISO format or range repeated-param encoding
- `WidgetStateManager` ignore machinery
- Docs site beyond the Python docstring (API docs generate from it)
- Bundled agent skills (generic ignore docs already exist)

---

## 9. PR notes

- Title along the lines of: `Add on_change="ignore" to st.date_input`
- Body: related #5827 (do not close), spec #14787
- Test plan: pytest `date_input_test.py`, typing `date_input_types.py`, vitest `DateInput.test.tsx`, e2e `st_date_input_test.py` (at least the new ignore test + the `NUM_DATE_INPUTS` snapshot count)
