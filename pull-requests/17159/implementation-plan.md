# Implementation plan: `on_change="ignore"` for `st.time_input`

Widget: `st.time_input`
Bind: **YES** (`bind="query-params"`)

This plan adds `on_change="ignore"` to `st.time_input` only. `st.date_input` in the same Python module already supports ignore. **Do not** implement `st.datetime_input` (same file, still callback-only). Do not extract a new shared `on_change` helper. Do not change `InputInstructions` copy. Do not update `lib/streamlit/.agents/skills/developing-with-streamlit/` in this PR.

Inspiration: `st.number_input` (#16649) for frontend test strength; `st.date_input` (# landed in the same `time_widgets.py`) for Python API / docstring / bind-ignore paragraph.

---

## Behavior (do not relitigate)

| `on_change` | Rerun | Callback |
| --- | --- | --- |
| `"rerun"` (new default) | Yes | No |
| `None` | Yes | No (legacy alias) |
| `"ignore"` | No | No |
| callable | Yes | Yes |

Frontend UI updates immediately. Python sees the previous value until another interaction reruns. Bound query params update at **commit** time. Invalid modes raise `StreamlitValueError` at widget creation.

`"ignore"` must not change *when* a commit happens — only whether that commit schedules a rerun.

---

## Bind

**YES.** `st.time_input` already supports `bind="query-params"`. The ignore-mode widget in e2e must use `bind="query-params"` so URL assertions can run.

`WidgetStateManager` already syncs bound query params when `fromUser` is true, even if `triggerRerun: false`. Do not add extra bind plumbing.

---

## Commit paths (when values are written today)

**Single write site:** `frontend/lib/src/components/widgets/TimeInput/TimeInput.tsx` → `updateWidgetMgrState` → `widgetMgr.setStringValue`.

`useBasicWidgetState`'s `setValueWithSource` eventually calls `updateWidgetMgrState`. Form paths also call `updateWidgetMgrState` synchronously in the same handlers. Spreading `triggerRerun: false` in that one function covers every user commit.

### Paths that commit (must suppress rerun when `ignoreRerun`)

1. **Typed digits + blur** — `handleBlur`. After typing, leaving the field (relatedTarget outside the wrapper) calls `setValueWithSource`. Inside a form, also writes `updateWidgetMgrState` synchronously.
2. **Enter** — `handleKeyCapture` when `e.key === "Enter"` and `displayValue !== value`. Commits then optionally submits the form.
3. **Arrow Up/Down stepper** — `handleKeyCapture` sets `commitImmediatelyRef.current = true`; `handleChange` then commits immediately (custom step snap or react-aria ±1 when the handler returns without intercepting).
4. **Valid paste** — `handlePaste` sets `commitImmediatelyRef` then `handleChange` (full `HH:MM` / `HH:MM:SS` / bare digits, or in-range partial paste into the focused segment).
5. **Clear button** — `handleClear`, only if the widget is clearable (`element.default` is null) and the current value is not already null.
6. **12h AM/PM arrows** — dayPeriod `spinbutton` Arrow Up/Down. Same as stepper: `handleKeyCapture` sets `commitImmediatelyRef`, react-aria's `onChange` runs `handleChange`, which commits immediately. No separate write site.

There is **no dropdown/calendar**.

### Paths that do **not** commit (must stay that way)

- Keystrokes while typing a segment (`handleChange` dirty path; no `setStringValue`).
- Invalid / out-of-range paste (error UI only).
- Remount / proto seed (`fromUser: false` via `useBasicWidgetState`).

---

## Files to change

### Proto

- `proto/streamlit/proto/TimeInput.proto`
  - Last field today is `optional string format = 12`. Proto currently has **no** `// Next:` comment.
  - Add field **13**:

    ```protobuf
    // Set by on_change="ignore": do not schedule a rerun; buffer the value until
    // the next rerun. Bound widgets still update the URL when the value is
    // committed. Inside a form, this flag has no effect because the form batches
    // values until submit.
    bool ignore_rerun = 13;
    // Next: 14
    ```

  - Copy the comment from `DateInput.proto` / `NumberInput.proto`.
  - Then `make protobuf` (regenerates Python and frontend stubs; commit whatever that command changes).

**Do not** add `ignore_rerun` to `DateTimeInput.proto`.

### Python API (time_input only)

- `lib/streamlit/elements/widgets/time_widgets.py`
  - `OnChangeMode` and `validate_on_change_mode` are already imported.
  - **Do not** overwrite `on_change` with the return value of `validate_on_change_mode`. Today `_time_input` does:

    ```python
    on_change = validate_on_change_mode(
        on_change,
        supported_modes=(),
    )
    ```

    That **rejects** `"ignore"`. Change to the date_input pattern:

    ```python
    on_change_callback = validate_on_change_mode(
        on_change,
        supported_modes=("rerun", "ignore"),
    )
    check_widget_policies(..., on_change_callback, ...)
    register_widget(..., on_change_handler=on_change_callback, ...)
    if isinstance(on_change, str) and on_change == "ignore":
        time_input_proto.ignore_rerun = True
    ```

  - Default `on_change` to `"rerun"` on **every** time_input overload, the public implementation, and `_time_input`:

    `on_change: WidgetCallback | OnChangeMode | None = "rerun"`

    Sites today (all still `WidgetCallback | None = None`):
    - overload `value: TimeValue = "now"` → `time` (~line 732)
    - overload `value: None = None` → `time | None` (~line 753)
    - `time_input` implementation (~line 774)
    - `_time_input` (~line 1015)

  - **Do not** pass `ignore_rerun` into `compute_and_register_element_id`. Toggling `"rerun"` / `"ignore"` must not remount the widget.

  - **Do not** change `datetime_input` / `_datetime_input` (still `supported_modes=()`). **Do not** change `date_input` / `_date_input` (already done).

### Docstring (`time_input` only)

Match `st.number_input` / `st.date_input`.

- `on_change` header: `callable, "rerun", "ignore", or None`
- `"rerun"` (default): commit paths = **Enter, blur, arrow keys, pasting a valid time, or clearing**.
- `"ignore"`: no rerun; UI still updates; Python waits for the next rerun; ignored commits are lost on refresh unless `bind="query-params"`; no effect inside `st.form`.
- callable: rerun + callback.
- `None`: legacy alias of `"rerun"`; exists for backwards compatibility and shouldn't be used.

**Bind ignore paragraph** (append to the existing `bind` parameter, matching date_input / number_input): when `on_change="ignore"`, the URL updates as soon as the value is committed (Enter, blur, arrow keys, pasting a valid time, or clearing); **typing a segment alone does not update the URL**. Python receives the new value on the next rerun.

### Frontend

- `frontend/lib/src/components/widgets/TimeInput/TimeInput.tsx`
  - Only change `updateWidgetMgrState`. Spread `triggerRerun: false` **only** when `element.ignoreRerun` is set so the default payload stays unchanged:

    ```ts
    widgetMgr.setStringValue(element.id, vws.value, {
      formId: element.formId,
      fragmentId,
      fromUser: vws.fromUser,
      // on_change="ignore" buffers the value without scheduling a rerun.
      // WidgetStateManager ignores triggerRerun inside forms (the form owns
      // commit timing).
      ...(element.ignoreRerun ? { triggerRerun: false } : {}),
    })
    ```

  - Copy the comment from `DateInput.tsx` `updateWidgetMgrState`.
  - Do not add new commit sites. Do not commit on each keystroke. Do not change `InputInstructions`.

**Do not** change `DateInput.tsx` or `DateTimeInput.tsx`.

### Tests

- `lib/tests/streamlit/elements/time_input_test.py` — add `TimeInputOnChangeModeTest`
- `lib/tests/streamlit/typing/time_input_types.py` — `assert_type` for modes + `value=None` overload
- `frontend/lib/src/components/widgets/TimeInput/TimeInput.test.tsx` — ignore-rerun suite + `getProps` signature
- `e2e_playwright/st_time_input.py` — run counter, ignore widget with bind, apply button
- `e2e_playwright/st_time_input_test.py` — `NUM_TIME_INPUTS` 21 → 22; one aggregated `test_time_input_on_change_ignore`

Optional if needed for type-without-commit: `e2e_playwright/shared/app_utils.py` `type_time` currently **always blurs**. Prefer **inlining** `press_sequentially` without blur in the new test (do not require a helper change). Adding `commit: bool = True` to `type_time` (matching `type_date`) is allowed only if it keeps the test readable; it is not an `on_change` helper.

### Out of scope (do not touch)

- `lib/streamlit/.agents/skills/developing-with-streamlit/` (other widgets remain)
- `InputInstructions` copy
- `st.datetime_input` Python, proto, frontend, tests
- `st.date_input` (already done)
- New shared `on_change` helper

---

## Implementation steps

1. **Proto** — add `ignore_rerun = 13` and `// Next: 14`. Run `make protobuf`.
2. **Python** — overloads + implementation + `_time_input` defaults; `on_change_callback` pattern; proto flag; docstring + bind paragraph.
3. **Frontend** — spread in `updateWidgetMgrState` only.
4. **Python unit + typing tests**.
5. **Frontend unit tests** — `getProps` alignment, then ignore suite.
6. **E2E** — extend existing script/test; bump count; one aggregated test.
7. **Validate** — targeted pytest / vitest, then `make check`. E2E via `make run-e2e-test st_time_input_test.py`. Ignore snapshot mismatches.

---

## Test matrix

### Python unit (`TimeInputOnChangeModeTest` in `lib/tests/streamlit/elements/time_input_test.py`)

Copy `NumberInputOnChangeModeTest` / `DateInputOnChangeModeTest`. Add `from typing import Any` if missing. Class sits after existing `TimeInputTest` / bind tests.

- proto flag for `"ignore"` / `"rerun"` / `None` / callable
  - parameterized: `("ignore", True)`, `("rerun", False)`, `(None, False)`, `(lambda: None, False)`
  - `st.time_input("the label", on_change=on_change)`
  - `c = self.get_delta_from_queue().new_element.time_input`
  - `assert c.ignore_rerun is expected_ignore_rerun`
- invalid string raises `StreamlitValueError` naming `'rerun'`, `'ignore'`, and callback
  - `on_change="invalid"`
  - message contains `"on_change"`, `"'rerun'"`, `"'ignore'"`, `"a callback function"`
- non-string non-callable raises
  - `on_change=[]` with `# type: ignore[arg-type]`
- `"ignore"` allowed inside a form
  - `@patch("streamlit.runtime.Runtime.exists", MagicMock(return_value=True))`
  - `with st.form("form"): st.time_input("the label", on_change="ignore")`
  - `get_delta_from_queue(1).new_element.time_input.ignore_rerun is True`

### Typing (`lib/tests/streamlit/typing/time_input_types.py`)

Inside the existing `TYPE_CHECKING` block (not pytest). Follow `date_input_types.py` / `number_input_types.py`.

- `assert_type` for `None`, `"rerun"`, `"ignore"`, callable
- overload with `value=None`

```python
assert_type(time_input("label", on_change=None), time)
assert_type(time_input("label", on_change="rerun"), time)
assert_type(time_input("label", on_change="ignore"), time)
assert_type(time_input("label", on_change=lambda: None), time)  # already present
assert_type(time_input("label", value=None, on_change="ignore"), time | None)
```

### Frontend (`TimeInput.test.tsx`)

**Prefer the `st.number_input` suite:** real `WidgetStateManager`, flush `scheduleFlush` macrotask (`setTimeout(0)`) before asserting `sendRerunBackMsg` was not called; cover each distinct commit path; default still reruns; in-form ignore still batches.

**Align `getProps` with `DateInput`** so tests can pass `{ widgetMgr }`:

```ts
const getProps = (
  elementProps: Partial<TimeInputProto> = {},
  widgetProps: Partial<Props> = {}
): Props => ({
  element: TimeInputProto.create({
    id: "123",
    label: "Label",
    default: "12:45",
    step: 900,
    ...elementProps,
  }),
  disabled: false,
  widgetMgr: new WidgetStateManager({
    sendRerunBackMsg: vi.fn(),
    formsDataChanged: vi.fn(),
  }),
  ...widgetProps,
})
```

**Existing `getProps({}, true)` for disabled must be updated** to `getProps({}, { disabled: true })` (currently the only second-arg call, ~line 135).

Add `flushScheduledRerun` (copy from `NumberInput.test.tsx` / `DateInput.test.tsx`):

```ts
async function flushScheduledRerun(): Promise<void> {
  await act(async () => {
    await new Promise(resolve => {
      setTimeout(resolve, 0)
    })
  })
}
```

Spy `setStringValue`. Assert last call includes `triggerRerun: false` when ignore is on, and **omits** `triggerRerun` when ignore is off.

| Case | How | Assert |
| --- | --- | --- |
| Enter after typing with ignore → no rerun | `getProps({ ignoreRerun: true }, { widgetMgr })`; type minute then `{Enter}` (existing Enter test ~611) | `setStringValue` last call has `triggerRerun: false`; after `flushScheduledRerun`, `sendRerunBackMsg` not called |
| ignoreRerun false → still reruns | `ignoreRerun: false`; same Enter path | options **do not** include `triggerRerun`; after flush, `sendRerunBackMsg` **was** called |
| form + ignore → no rerun, form pending | `ignoreRerun: true`, `formId: "testForm"`; `formsDataChanged` captures `formsWithPendingChanges` | `triggerRerun: false`; no rerun; `pendingFormIds` equals `new Set(["testForm"])` |
| keystroke without blur/Enter → no `setStringValue` | `ignoreRerun: true`; type digits only | `setStringValue` not called after mockClear |
| Arrow Up (stepper) | `ignoreRerun: true`; click minute; `{ArrowUp}` (existing stepper tests) | commit with `triggerRerun: false`; no rerun |
| Clear (default null) | `default: undefined` / null so clearable; `ignoreRerun: true`; click `stTimeInputClearButton` / "Clear time" | `setStringValue(..., null, { ..., triggerRerun: false })`; no rerun |
| Valid paste | `ignoreRerun: true`; click hour; `user.paste("14:30")` | commit `"14:30"` with `triggerRerun: false`; no rerun |
| Optional: blur after typed edit | type then `user.tab()` / click body (existing blur test ~644) | same as Enter: `triggerRerun: false`; no rerun |
| Optional: AM/PM Arrow on 12h | `format: "12h"`; ArrowUp on `[data-type="dayPeriod"]` | immediate commit, `triggerRerun: false`; no rerun |

Mount/`fromUser: false` writes must still omit `triggerRerun` and may still not send a user rerun.

### E2E aggregated (`test_time_input_on_change_ignore`)

Extend `e2e_playwright/st_time_input.py` and `st_time_input_test.py`. Do **not** add a new script.

**App script additions:**

- Script-run counter (`st.session_state.runs`) if not already present (it is not):

  ```python
  if "runs" not in st.session_state:
      st.session_state.runs = 0
  st.session_state.runs += 1
  st.write("Runs:", st.session_state.runs)
  ```

- Ignore widget with bind. **Do NOT use `format="12h"`** on this widget (keep 24h default).

  ```python
  ignore_time = st.time_input(
      "Ignore change time input",
      value=time(8, 45),
      key="ignore_time",
      on_change="ignore",
      bind="query-params",
  )
  st.write("Ignore time value:", ignore_time)

  if st.button("Apply ignore time", key="apply_ignore_time"):
      st.write("Applied ignore time value:", ignore_time)
  ```

- `NUM_TIME_INPUTS` currently **21 → 22**. Update both `to_have_count(NUM_TIME_INPUTS)` sites (rendering snapshot test and custom-theme test ~line 352). The apply button is not a time input.

**One aggregated test** (follow `test_number_input_on_change_ignore` + `test_date_input_on_change_ignore`). Use `get_time_input`, `paste_into`, `expect_prefixed_markdown`, `wait_for_app_run`, `wait_for_app_loaded`, `build_app_url` / `app.url` regex — **never hardcode localhost**.

`wait_for_app_run` after **non-rerunning** actions is intentional (gives a spurious rerun a chance to land).

| Step | Assert |
| --- | --- |
| Script-run counter | `Runs: 1` visible; Python shows default (`08:45:00`); default omitted from URL (`not_to_have_url` `ignore_time=`) |
| Type without commit | `press_sequentially` on hour/minute **without** blur (`type_time` always blurs — do not use it here); no URL change; Python still old; `Runs: 1` |
| Enter/blur commit | Enter (or blur) commits; URL updates (`ignore_time=` encoded time); **no** rerun (`Runs: 1`, `Runs: 2` not visible); Python still old |
| Apply button delivers buffered value | click Apply; `wait_for_app_run`; `Runs: 2`; Python + "Applied …" show committed time |
| Type-then-click Apply | type new time without waiting for ignore-rerun, click Apply (blur commits then button reruns); Python shows new value |
| Arrow Up on minute: immediate, no rerun, URL updates | click minute spinbutton, `press("ArrowUp")`; with default step 900, 08:45 → 09:00 (same math as existing `test_arrow_keys_respect_step`); `Runs` unchanged; Python still previous; URL updates |
| Valid paste: immediate, no rerun | `paste_into` hour segment with e.g. `"14:30"`; `Runs` unchanged; Python still previous; URL updates |
| Reload restores bound value | `app.reload()`; `wait_for_app_loaded`; Python and UI match last committed bound value |

Ignore snapshot mismatches. Run with `make run-e2e-test st_time_input_test.py`.

---

## Validation commands

```bash
make protobuf
uv run pytest lib/tests/streamlit/elements/time_input_test.py -k TimeInputOnChangeModeTest
# typing via make python-types (or the typing subset used in check)
yarn test lib/src/components/widgets/TimeInput/TimeInput.test.tsx   # from frontend/
make check
make run-e2e-test st_time_input_test.py
```

---

## PR notes (for later; do not open until implemented)

- Labels: `change:feature`, `impact:users`
- Title (≤63 chars): `[feature] Add \`on_change="ignore"\` mode to st.time_input`
- Do **not** `Closes #5827` or `#14787`
- Body: follow number_input / text_input inspiration PRs; mention commit paths; related spec `specs/2026-04-14-on-change-modes`, #14787, #5827
