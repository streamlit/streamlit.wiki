# Implementation plan: `on_change="ignore"` for `st.pills`

Implement `on_change="ignore"` on **`st.pills` only**. Do not implement any other widget in this change.

Closest sibling to copy: `st.radio` (click-commit, docstring, frontend spread, e2e shape). Wire type is a string array, like multiselect. Python unit-test class shape: `NumberInputOnChangeModeTest` in `lib/tests/streamlit/elements/number_input_test.py` (lines 942–986) and `RadioOnChangeModeTest` in `lib/tests/streamlit/elements/radio_test.py` (lines 796–840).

## 1. Summary

- Widget: `ButtonGroupMixin.pills` in `lib/streamlit/elements/widgets/button_group.py`. The public method delegates to `_internal_button_group` (style `"pills"`) and then `_button_group`.
- Bind: **yes**. `bind="query-params"` requires `key`. The frontend already registers `valueType: "string_array_value"`, `clearable: true`, `urlFormat: "repeated"` (`ButtonGroup.tsx` lines 176–183). Multi-select uses repeated query params.
- Shared proto `ButtonGroup.proto` and shared frontend `ButtonGroup.tsx` change because pills uses them. `st.segmented_control` shares both. Its **Python public API stays untouched**: signatures, defaults, docstrings, and tests. Do not accept `"rerun"` or `"ignore"` on `st.segmented_control`.
- Gate both `supported_modes=("rerun", "ignore")` and `proto.ignore_rerun = True` on `style == "pills"` inside the shared `_button_group` helper.
- New public default for pills `on_change` is `"rerun"`. `None` stays a legacy alias of `"rerun"`.
- `"ignore"` does not change **when** a value is committed. It only stops that commit from scheduling a rerun. Do not add commit sites. Do not commit on keystrokes.

Behavior:

| `on_change` | Rerun | Callback | `ignore_rerun` |
| --- | --- | --- | --- |
| `"rerun"` (new default) | Yes | No | False |
| `None` (legacy alias of `"rerun"`) | Yes | No | False |
| `"ignore"` | No | No | True |
| callable | Yes | Yes | False |

Selection: single returns `V | None`; multi returns `list[V]`. `required=True` is single-select only. Clicking the already selected option when `required=True` is a no-op (no widget write).

## 2. Files to change

Edit these source files:

1. `proto/streamlit/proto/ButtonGroup.proto`
2. `lib/streamlit/elements/widgets/button_group.py` — pills overloads, pills implementation signature, pills docstring, and the pills gate inside `_button_group`. Widen helper annotations only as described in section 4. Do not change helper defaults.
3. `frontend/lib/src/components/widgets/ButtonGroup/ButtonGroup.tsx` — `syncWithWidgetManager` only
4. `lib/tests/streamlit/elements/button_group_test.py`
5. `lib/tests/streamlit/typing/pills_types.py` — file exists; do not create a new typing file
6. `frontend/lib/src/components/widgets/ButtonGroup/ButtonGroup.test.tsx`
7. `e2e_playwright/st_pills.py` — append at the bottom
8. `e2e_playwright/st_pills_test.py` — one new test; do not add a new script

Then run `make protobuf` (section 8). That regenerates gitignored files only:

- `lib/streamlit/proto/ButtonGroup_pb2.py`
- `lib/streamlit/proto/ButtonGroup_pb2.pyi`
- `frontend/protobuf/proto.js`
- `frontend/protobuf/proto.d.ts`

Do not hand-edit those generated files. They are gitignored and are not part of the commit.

Do not edit `st.segmented_control` overloads, implementation signature, docstring, or its existing tests. Do not edit `lib/streamlit/.agents/skills/developing-with-streamlit/`. Do not change `InputInstructions` copy.

## 3. Proto change

File: `proto/streamlit/proto/ButtonGroup.proto`.

Current end of `message ButtonGroup` (field 17 is `wrap`; 7 and 9 are reserved):

```protobuf
  optional bool wrap = 17;

  reserved 7, 9;
  // next id: 18
```

Next free id is **18**. Insert this field after `wrap` and before `reserved`. Copy the comment from `Radio.proto` lines 38–42 / `NumberInput.proto` lines 52–56 verbatim. Update the next-id comment. Keep this file's lowercase `// next id:` style:

```protobuf
  optional bool wrap = 17;

  // Set by on_change="ignore": do not schedule a rerun; buffer the value until
  // the next rerun. Bound widgets still update the URL when the value is
  // committed. Inside a form, this flag has no effect because the form batches
  // values until submit.
  bool ignore_rerun = 18;

  reserved 7, 9;
  // next id: 19
```

Proto3 default is `false`. `st.segmented_control` never sets the field, so its messages stay `ignore_rerun == false`.

Run `make protobuf` immediately after this edit, before Python or frontend tests that read the field.

## 4. Python API change

File: `lib/streamlit/elements/widgets/button_group.py`.

### Imports

`validate_on_change_mode` is already imported from `streamlit.runtime.state` (lines 64–70). Add `OnChangeMode` to that same runtime import. `OnChangeMode` is `Literal["rerun", "ignore"]` in `lib/streamlit/runtime/state/common.py`.

`WidgetCallback` stays in the `TYPE_CHECKING` import (lines 76–79). Do not move it. `from __future__ import annotations` is already present, so the annotation below is valid.

### Public signatures — pills only

Change `on_change: WidgetCallback | None = None` to `on_change: WidgetCallback | OnChangeMode | None = "rerun"` on **all six** `def pills`, including the implementation:

| Overload | Line | Return |
| --- | --- | --- |
| 1. `required=True` with `default: V` | 336 | `V` |
| 2. `required=True` without default | 359 | `V \| None` |
| 3. single, `required=False` or non-literal bool | 382 | `V \| None` |
| 4. multi, sequence default | 414 | `list[V]` |
| 5. multi, scalar default or `None` | 437 | `list[V]` |
| implementation | 459 | `list[V] \| V \| None` |

Leave every `def segmented_control` as `on_change: WidgetCallback | None = None` (lines 734, 757, 780, 812, 835, 858) and leave its docstring (`on_change : callable` around line 972).

### Helper signatures — defaults stay `None`

Do **not** change the defaults on `_internal_button_group` (line 1145) or `_button_group` (line 1320). `st.segmented_control` still passes its own `on_change`, which defaults to `None`. If those helpers defaulted to `"rerun"`, omitted `on_change` on segmented_control would raise, because `supported_modes=()` rejects `"rerun"`.

Widen only the annotations so pills can forward mode strings:

```python
on_change: WidgetCallback | OnChangeMode | None = None,
```

on both `_internal_button_group` and `_button_group`. Do not change any other helper parameter.

`pills` already forwards `on_change=on_change` into `_internal_button_group` (line 720) with `style="pills"`. Leave that call as it is. After the signature change, an omitted pills `on_change` arrives at the helper as `"rerun"`, not `None`.

### Validation and proto flag — inside `_button_group`

Today (lines 1358–1362 and 1370, 1415–1417) the helper overwrites `on_change` with the validator result and passes that same value to `check_widget_policies` and `register_widget`:

```python
on_change = validate_on_change_mode(
    on_change,
    supported_modes=(),
)
# ...
check_widget_policies(self.dg, key, on_change, default_value=_default)
# ...
widget_state = register_widget(
    proto.id,
    on_change_handler=on_change,
    ...
)
```

Replace that with a narrowed callback, and gate modes and the proto flag on pills. Do not extract a shared helper. Copy the per-widget shape from `radio.py` `_radio` (lines 498–506 and 582–583, 593–595).

```python
on_change_callback = validate_on_change_mode(
    on_change,
    supported_modes=("rerun", "ignore") if style == "pills" else (),
)
```

Keep using `on_change_callback` (not the original `on_change`) here:

```python
check_widget_policies(self.dg, key, on_change_callback, default_value=_default)
```

```python
widget_state = register_widget(
    proto.id,
    on_change_handler=on_change_callback,
    ...
)
```

`validate_on_change_mode` (`common.py` lines 303–346) returns `None` for `None`, `"rerun"`, and `"ignore"`, and returns the callable unchanged. Passing that narrowed value is what makes `"ignore"` legal inside `st.form`. `check_callback_rules` raises `StreamlitInvalidFormCallbackError` when `runtime.exists()`, the widget is in a form, and `on_change is not None`. The string `"ignore"` is not `None`, so passing the mode string would reject a legal form. A real callable inside a form still raises, which is existing policy.

Set the proto flag **after** `_build_proto(...)` returns (around line 1397) and **before** `register_widget`, next to the existing `query_param_key` assignment (lines 1412–1413). Do not add a parameter to `_build_proto`.

```python
if style == "pills" and isinstance(on_change, str) and on_change == "ignore":
    proto.ignore_rerun = True
```

Use the original `on_change` for this check. If you assign the validator result back onto `on_change`, the string is gone and the flag never gets set.

`supported_modes=()` for every non-pills style (segmented_control, and `_internal_button_group`'s default style `"segmented_control"`) keeps today's rejection:

- `"rerun"` and `"ignore"` raise `StreamlitAPIException` with `` `on_change="{mode}"` is not supported on this widget `` and `error_id="unsupported-on-change-mode"`.
- Any other non-callable non-`None` value raises `StreamlitValueError` whose valid values are only `"a callback function"`.

For pills, `supported_modes=("rerun", "ignore")`:

- `"invalid"` raises `StreamlitValueError` whose message contains `on_change`, `'rerun'`, `'ignore'`, and `a callback function`.
- A non-string non-callable such as `[]` raises `StreamlitValueError` naming `on_change`.

### Identity

Do **not** pass `ignore_rerun` or `on_change` into `compute_and_register_element_id` (lines 1383–1395). Toggling `"rerun"` / `"ignore"` / `None` / a callable must not remount the widget. `key_as_main_identity={"click_mode"}` already drops unknown kwargs when a user key is set; the unkeyed id still hashes every kwarg passed into that call, so adding the flag there would change unkeyed ids.

### Docstring — pills implementation only

Replace the pills `on_change` parameter docs (lines 574–576). Match `st.radio` (lines 300–322) / `st.number_input` (lines 465–488). List every literal. Name pills commit paths in the `"rerun"` and `"ignore"` bullets. Keep `None` as a legacy alias. Do not edit the segmented_control docstring.

```text
        on_change : callable, "rerun", "ignore", or None
            How the pills widget should respond to value changes. This controls
            whether or not Streamlit reruns the app when the user interacts
            with the pills. ``on_change`` can be one of the following:

            - ``"rerun"`` (default): Streamlit will rerun the app when the
              user commits a new value (selecting an option, replacing the
              selection, deselecting an option unless ``required=True`` in
              single-select mode, adding or removing an option in
              multi-select mode, or activating the same selection change
              from the keyboard).

            - ``"ignore"``: Streamlit will not rerun the app when the user
              commits a new value. The pills still update in the UI.
              The new value is available on the next rerun triggered by
              something else, such as another widget interaction. Ignored
              commits are held in the browser and are lost if the page is
              refreshed before that rerun, unless ``bind="query-params"``
              is set (see ``bind``). Inside ``st.form``, this has no
              effect: the form already defers all commits until submit.

            - A ``callable``: Streamlit will rerun the app and execute the
              ``callable`` as a callback function before the rest of the app.

            - ``None``: This is the same as ``on_change="rerun"``. This value
              exists for backwards compatibility and shouldn't be used.
```

Pills has `bind`. Add this paragraph at the end of the pills `bind` section, after the multi-select repeated-params sentences (lines 636–640) and before `persist_state`. This is the radio/number_input ignore-mode URL paragraph, with pills commit paths instead of radio's arrow keys:

```text
            When ``on_change="ignore"``, the URL is updated as soon as the
            value is committed (selecting an option, replacing the
            selection, deselecting an option unless ``required=True`` in
            single-select mode, adding or removing an option in
            multi-select mode, or activating the same selection change
            from the keyboard). As with widgets inside a form, the URL can
            show a value that Python hasn't received yet. Python receives
            the new value on the next rerun, so a page load or share uses
            the updated URL value.
```

Do not add that paragraph to segmented_control.

## 5. Frontend change

File: `frontend/lib/src/components/widgets/ButtonGroup/ButtonGroup.tsx`.

One edit, in `syncWithWidgetManager` (lines 158–169). This is the only user-commit writer. `useBasicWidgetState` calls it. `handleSelectionChange` (lines 297–315) is the only user entry, via `setValueWithSource({ value: newSelection, fromUser: true })`.

Spread the flag the way `Radio.tsx` `updateWidgetMgrState` does (lines 136–144). Do **not** always pass `triggerRerun: false`. Omitting the key keeps the default payload (`triggerRerun` defaults to `fromUser` inside `WidgetStateManager`). Existing ButtonGroup tests assert that exact options object.

```tsx
function syncWithWidgetManager(
  element: ButtonGroupProto,
  widgetMgr: WidgetStateManager,
  valueWithSource: ValueWithSource<ButtonGroupValue>,
  fragmentId: string | undefined
): void {
  widgetMgr.setStringArrayValue(element.id, valueWithSource.value, {
    formId: element.formId,
    fragmentId,
    fromUser: valueWithSource.fromUser,
    // on_change="ignore" buffers the value without scheduling a rerun.
    // WidgetStateManager ignores triggerRerun inside forms (the form owns
    // commit timing).
    ...(element.ignoreRerun ? { triggerRerun: false } : {}),
  })
}
```

The short comment is the radio comment. Do not change `InputInstructions` or any other copy.

The component is shared. Segmented control never receives `ignoreRerun: true` from Python (proto3 default false), so the spread is empty for it and existing segmented-control payloads stay the same. Do not add a `style === PILLS` check around the spread. Do not add a second `setStringArrayValue` call.

`WidgetStateManager` already ignores `triggerRerun` when `formId` is set and still syncs bound query params when `fromUser` is true. Inside a form, still pass the flag; the form still batches.

## 6. Commit paths

All user commits go through `syncWithWidgetManager` → `setStringArrayValue`. `"ignore"` only adds `triggerRerun: false` on those existing writes.

| Path | What the user does | Writer | Ignore behavior |
| --- | --- | --- | --- |
| 1. Single select / replace | Click an unselected option | `handleSelectionChange` → `setValueWithSource(..., fromUser: true)` → `syncWithWidgetManager` | Commit `["option"]`. No rerun. |
| 2. Single deselect | Click the selected option when `required` is false | Same. Early-return at lines 308–314 does not apply, because the selection set changed. | Commit `[]`. No rerun. |
| 3. Multi add | Click an unselected option in `MULTI_SELECT` | Same | Commit the grown string array. No rerun. |
| 4. Multi remove | Click a selected option in `MULTI_SELECT` | Same | Commit the shrunk string array. No rerun. |
| 5. Keyboard | React Aria `onSelectionChange` on the same `handleSelectionChange`. No separate writer. | Same function as 1–4 | Same commit, no rerun. A click test of each path covers this writer. Do not add a second keyboard writer. |
| 6. Inside a form | Same click / keyboard write | Same `setStringArrayValue`, with `formId` set and `triggerRerun: false` | `WidgetStateManager` ignores `triggerRerun` when `formId` is set. No rerun. Form stays pending and submits later. |

Do **not** change these non-commit or non-user paths. The spread may attach `triggerRerun: false` to them when `ignoreRerun` is set; `fromUser: false` already does not schedule a rerun, so behavior stays the same:

- Mount: `useBasicWidgetState` calls `syncWithWidgetManager` with `fromUser: false` (existing test "sets widget value on mount", `ButtonGroup.test.tsx` lines 164–175).
- Backend `setValue`: proto `rawValues` / `set_value` applied by the widget state hook, not a new writer.
- Stale `format_func` reset: the effect at lines 264–276 calls `setValueWithSource` with `fromUser: false`.
- `required=True` click on the already selected option: `disallowEmptySelection` (line 373) plus the set-equality return at lines 308–314. No `setStringArrayValue` from the user. Do not start writing in that case.

## 7. Test matrix

### Python — `lib/tests/streamlit/elements/button_group_test.py`

Add `class PillsOnChangeModeTest(DeltaGeneratorTestCase)`. Copy `NumberInputOnChangeModeTest` (`number_input_test.py` lines 942–986). Call `st.pills` directly. Do **not** use `get_command_matrix` (lines 525–566): it also runs `st.segmented_control` and `_internal_button_group`, which must keep rejecting modes.

`StreamlitAPIException` and `StreamlitValueError` are already imported. `parameterized` and `pytest` are already imported. The form test needs the same runtime patch as radio/number_input (`@patch("streamlit.runtime.Runtime.exists", MagicMock(return_value=True))`); `patch` and `MagicMock` are already imported.

Assertions:

1. **Proto flag.** Parameterize `("ignore", "ignore", True)`, `("rerun", "rerun", False)`, `("none", None, False)`, `("callback", lambda: None, False)`. Call `st.pills("the label", ["a", "b"], on_change=on_change)`. Read `self.get_delta_from_queue().new_element.button_group` and assert `ignore_rerun is expected_ignore_rerun`.
2. **Invalid string.** `st.pills(..., on_change="invalid")` raises `StreamlitValueError`. Message contains `on_change`, `'rerun'`, `'ignore'`, and `a callback function`.
3. **Non-string non-callable.** `st.pills(..., on_change=[])` raises `StreamlitValueError` and the message contains `on_change`. Use `# type: ignore[arg-type]` like number_input.
4. **Form.** Inside `with st.form("form"):`, `st.pills(..., on_change="ignore")` does not raise. The widget delta is `self.get_delta_from_queue(1)` (index 1, because the form block is delta 0 — same as radio line 839). Assert `ignore_rerun is True`.
5. **Segmented control regression.** `st.segmented_control("the label", ["a", "b"], on_change="ignore")` and the same call with `on_change="rerun"` each raise `StreamlitAPIException` matching ``on_change="ignore"`` / ``on_change="rerun"`` and `is not supported on this widget`. They must not start succeeding. Do not assert `StreamlitValueError` for these two strings: with `supported_modes=()` they are known modes the widget rejects, which is `StreamlitAPIException`, not `StreamlitValueError`.
6. **Identity.** Unkeyed pills that differ only by mode still share an element id. Follow `test_button_group_wrap_excluded_from_id` (lines 1184–1193):

   ```python
   st.pills("same label", ["a", "b"], on_change="rerun")
   with pytest.raises(StreamlitDuplicateElementId):
       st.pills("same label", ["a", "b"], on_change="ignore")
   ```

   `StreamlitDuplicateElementId` is already imported. This fails if `ignore_rerun` or `on_change` is added to `compute_and_register_element_id`.

Leave `ButtonGroupCommandTests.test_on_change_is_registered` (lines 952–970) as it is. It calls `st.pills(..., on_change=lambda x: x)` and asserts `metadata.callback is not None`. That must still pass.

### Typing — `lib/tests/streamlit/typing/pills_types.py`

File exists. Add asserts inside the existing `if TYPE_CHECKING:` block. Do not create a new file. Do not add `def test_*` functions. These are mypy/ty asserts, not pytest.

`on_change` does not change the return type. The existing overloads still narrow it. Assert `None`, `"rerun"`, `"ignore"`, and a callable for both selection modes, plus the `required=True` narrowing:

```python
# Check on_change parameter modes
assert_type(pills("foo", options, on_change=None), int | None)
assert_type(pills("foo", options, on_change="rerun"), int | None)
assert_type(pills("foo", options, on_change="ignore"), int | None)
assert_type(pills("foo", options, on_change=lambda: None), int | None)
assert_type(
    pills("foo", options, selection_mode="single", on_change="ignore"),
    int | None,
)
assert_type(
    pills("foo", options, selection_mode="multi", on_change=None),
    list[int],
)
assert_type(
    pills("foo", options, selection_mode="multi", on_change="rerun"),
    list[int],
)
assert_type(
    pills("foo", options, selection_mode="multi", on_change="ignore"),
    list[int],
)
assert_type(
    pills("foo", options, selection_mode="multi", on_change=lambda: None),
    list[int],
)
assert_type(
    pills("foo", options, default=1, required=True, on_change="ignore"),
    int,
)
assert_type(
    pills("foo", options, required=True, on_change="ignore"),
    int | None,
)
```

`options` is already `list[int]` in that file. Mirror `radio_types.py` lines 58–63. Do not add segmented_control mode asserts.

### Frontend — `frontend/lib/src/components/widgets/ButtonGroup/ButtonGroup.test.tsx`

`getProps` (lines 88–111) already builds a real `WidgetStateManager`. New tests must follow `Radio.test.tsx` lines 293–392, not a mock manager: construct `WidgetStateManager` with a local `sendRerunBackMsg` spy and pass it as the second argument to `getProps`, then `vi.spyOn(widgetMgr, "setStringArrayValue")`.

Copy this flush helper verbatim from `Radio.test.tsx` lines 298–305. `scheduleFlush` sends the rerun on `setTimeout(0)`. Assert `sendRerunBackMsg` only after the flush.

```tsx
async function flushScheduledRerun(): Promise<void> {
  await act(async () => {
    await new Promise(resolve => {
      setTimeout(resolve, 0)
    })
  })
}
```

`act` is already imported in `ButtonGroup.test.tsx`.

Add `describe("on_change='ignore' mode", ...)`. Every new case sets `style: ButtonGroupProto.Style.PILLS`. `getProps` defaults to `SEGMENTED_CONTROL`; forgetting `Style.PILLS` tests the sibling renderer. Use plain text options, as the required tests do (lines 649–653):

```tsx
const simpleOptions = [
  ButtonGroupProto.Option.create({ content: "apple" }),
  ButtonGroupProto.Option.create({ content: "banana" }),
  ButtonGroupProto.Option.create({ content: "cherry" }),
]
```

`mockClear()` both the `setStringArrayValue` spy and `sendRerunBackMsg` **after** `render`, before the click. Mount writes `fromUser: false` and, when `ignoreRerun` is true, also includes `triggerRerun: false`. Clearing first makes the assertion the user commit.

Click with `userEvent` and `getButtonGroupButtons()` (lines 56–59). Single-select buttons are `role="radio"`; multi-select buttons are `role="checkbox"`. Querying `<button>` avoids that split and matches this file.

Cover each distinct commit path:

1. **Single select.** `clickMode: SINGLE_SELECT`, `default: []`, `ignoreRerun: true`, `style: PILLS`. Click the first option. Last `setStringArrayValue` call is `(id, ["apple"], { formId, fragmentId: undefined, fromUser: true, triggerRerun: false })`. After flush, `sendRerunBackMsg` was not called.
2. **Single deselect to `[]`.** `default: [0]`, `required: false`, `ignoreRerun: true`, `style: PILLS`. Click the selected option. Last call value is `[]` with `fromUser: true` and `triggerRerun: false`. After flush, no rerun.
3. **Multi add.** `clickMode: MULTI_SELECT`, `default: [0]`, `ignoreRerun: true`, `style: PILLS`. Click the second option. Last call value contains both selected labels (existing multi test around lines 237–287 keeps prior selection and appends the clicked option), with `triggerRerun: false`. After flush, no rerun.
4. **Multi remove.** `clickMode: MULTI_SELECT`, `default: [0, 1]`, `ignoreRerun: true`, `style: PILLS`. Click one selected option. Last call value is the remaining label only, with `triggerRerun: false`. After flush, no rerun.
5. **Default path.** `ignoreRerun: false` (and one case that omits `ignoreRerun`, so the proto default is false). Click an unselected option. The options object is exactly `{ formId, fragmentId: undefined, fromUser: true }` and does **not** have a `triggerRerun` key. After flush, `sendRerunBackMsg` **was** called. This locks the "do not always pass `triggerRerun: false`" rule. Existing click tests (lines 188–235 and 655–676) already assert that object without the key; they must keep passing.
6. **In-form ignore still batches.** Copy the radio form test (lines 358–392): `formsDataChanged` records `newData.formsWithPendingChanges`, `formId: "testForm"`, `ignoreRerun: true`, `style: PILLS`. After the click, `setStringArrayValue` was called with `formId: "testForm"`, `fromUser: true`, and `triggerRerun: false`. After flush, `sendRerunBackMsg` was not called **and** `pendingFormIds` equals `new Set(["testForm"])`. Do not stop at "the flag was forwarded."
7. **`required=True` click on the selected option does not write.** `clickMode: SINGLE_SELECT`, `required: true`, `default: [0]`, `ignoreRerun: true`, `style: PILLS`. After render, `setStringArrayValue` was called once with `["apple"]` and `fromUser: false`. Click that selected button. Call count stays 1. This matches the existing required test at lines 679–706, plus `Style.PILLS` and `ignoreRerun: true`.

Keyboard uses the same `onSelectionChange`, so do not add a separate keyboard writer test.

### E2E — extend the existing pills app

Do not add a new script. Append one block at the **end** of `e2e_playwright/st_pills.py` (after the wrap section, which ends at line 468 with `st.text(f"pills_wrap_preserve: {_wrap_val}")`).

**Run counter already exists.** Lines 171–174:

```python
if "runs" not in st.session_state:
    st.session_state.runs = 0
st.session_state.runs += 1
st.write("Runs:", st.session_state.runs)
```

Do not add a second counter or a second increment. `test_pills_work_with_fragments` (line 200) expects `Runs: 1` after a fragment interaction. A duplicate increment would make the first script run show `Runs: 2` and fail that test. The new test reuses `Runs:`.

There is no `to_have_count` assertion in `st_pills_test.py`. Snapshots are per widget via keys. Appending at the bottom keeps existing snapshots valid. If a snapshot mismatch appears, ignore it. If you discover an element-count assertion while editing, update that count; there is not one today.

Append this app block. Labels, keys, and option text must not collide with widgets already in the file (`bound_pills`, `alpha` is free; `Red`/`Green`/`Blue` are used elsewhere, so the ignore multi widget needs its own key and the test must scope clicks with `get_element_by_key`):

```python
# --- on_change="ignore" pills ---
# Reuses the script-run counter above ("Runs:").

ignore_single = st.pills(
    "Ignore change pills",
    ["alpha", "beta", "gamma"],
    key="ignore_pills",
    on_change="ignore",
    bind="query-params",
)
st.text(f"ignore_pills: {ignore_single}")

ignore_multi = st.pills(
    "Ignore change multi pills",
    ["Red", "Green", "Blue"],
    selection_mode="multi",
    key="ignore_pills_multi",
    on_change="ignore",
    bind="query-params",
)
st.text(f"ignore_pills_multi: {ignore_multi}")

if st.button("Apply ignore pills", key="apply_ignore_pills"):
    st.text(f"Applied ignore pills: {ignore_single}")
    st.text(f"Applied ignore multi pills: {ignore_multi}")
```

Use `st.text` like the other pills value lines so `expect_text` sees a stable string (`None`, `beta`, `[]`, `['Red', 'Green']`). Do not hardcode localhost URLs. Assert URLs with `expect(app).to_have_url(re.compile(...))`, the same style as `test_pills_query_param_updates_url_single` / `_multi`.

Add **one** test, `test_pills_on_change_ignore`, in `st_pills_test.py`. Model it on `test_radio_on_change_ignore` (`st_radio_test.py` lines 504–541). Use the existing `get_pill_button` helper (lines 44–52) and `get_element_by_key`. `wait_for_app_run` after a non-rerunning action is intentional: it gives a spurious rerun time to land (`initial_wait` 210ms, then it returns once the app is still `notRunning`). It does not require a new run. Do not use `click_button` / `select_radio_option` for the pill clicks; those helpers wait as if a rerun were the success path. Click the pill, then call `wait_for_app_run`.

`get_pill_button` returns the `<button>`. Single-select pills are `role="radio"` and multi-select pills are `role="checkbox"`, so `to_be_checked()` / `not_to_be_checked()` works for the visual selection while Python is still stale.

Scenario, in order, on one page load:

1. Initial: `Runs: 1` is visible (`exact=True`, so it does not match a later `Runs: 10`). `expect_text` `ignore_pills: None` and `ignore_pills_multi: []`. URL does not contain `ignore_pills=` or `ignore_pills_multi=` (empty selection equals the default, so the param is omitted).
2. **Single select.** Click `beta` on `ignore_pills`. `wait_for_app_run`. `Runs: 1` still visible and `Runs: 2` not visible. `beta` is checked. Python still `ignore_pills: None`. URL matches `[?&]ignore_pills=beta`.
3. **Single deselect (toggle off).** Click `beta` again. `wait_for_app_run`. `Runs: 1` still. `beta` is not checked. Python still `ignore_pills: None`. URL does not contain `ignore_pills=`.
4. Reselect `beta` so the buffered value is non-empty. `wait_for_app_run`. `Runs: 1`. Python still `None`. URL has `ignore_pills=beta` again.
5. **Multi add.** On `ignore_pills_multi`, click `Red`, `wait_for_app_run`, then click `Green`, `wait_for_app_run`. `Runs: 1` throughout. Python still `ignore_pills_multi: []`. URL contains repeated params. Prefer two substring checks (`ignore_pills_multi=Red` and `ignore_pills_multi=Green`) so param order cannot flake. Both pills are checked.
6. **Multi remove.** Click `Green` again. `wait_for_app_run`. `Runs: 1`. Python still `[]`. URL contains `ignore_pills_multi=Red` and does not contain `ignore_pills_multi=Green`. `Green` is not checked.
7. Click `Green` again so the buffered list is `Red` and `Green`. `wait_for_app_run`. `Runs: 1`. Python still `[]`.
8. **Button delivers both buffered values.** Click `Apply ignore pills` (`get_by_role("button", name="Apply ignore pills", exact=True)`), then `wait_for_app_run`. `Runs: 2` is visible. `ignore_pills: beta` is visible. `ignore_pills_multi: ['Red', 'Green']` is visible (click order; if the serde sorts, assert the list the app actually prints, but both labels must be in that text). `Applied ignore pills: beta` and `Applied ignore multi pills: ['Red', 'Green']` are visible.
9. **Reload restores the bound values.** `app.reload()`, then `wait_for_app_loaded`. `beta` is checked. `Red` and `Green` are checked. `expect_text` `ignore_pills: beta` and the multi list containing Red and Green. Do not construct a localhost URL for the reload.

## 8. Commands to run after implementation

Run from the repo root, in this order. Do not start them while writing this plan.

```bash
make protobuf
```

```bash
uv run pytest lib/tests/streamlit/elements/button_group_test.py::PillsOnChangeModeTest lib/tests/streamlit/elements/button_group_test.py::ButtonGroupCommandTests::test_on_change_is_registered
```

```bash
uv run mypy lib/streamlit/elements/widgets/button_group.py lib/tests/streamlit/typing/pills_types.py
uv run ty check
```

`ty check` is whole-project on purpose: the Makefile notes that ty's include/exclude config is ignored for single files, and ty is fast.

From `frontend/`:

```bash
yarn test lib/src/components/widgets/ButtonGroup/ButtonGroup.test.tsx
```

Frontend logic changed, so rebuild before e2e:

```bash
make frontend-fast
make run-e2e-test st_pills_test.py
```

Ignore snapshot mismatches. Do not run `uv run pytest` against `e2e_playwright/` directly.

## 9. Out of scope

- `st.segmented_control` public signatures, defaults, docstrings, and tests. Do not accept `"rerun"` or `"ignore"` on it. The regression test in section 7 is there so the shared helper cannot accidentally enable it.
- Any other widget (`st.feedback` included). Feedback does not call `_button_group`.
- A new shared `on_change` helper. Copy the per-widget block inside `_button_group`.
- `InputInstructions` copy.
- `lib/streamlit/.agents/skills/developing-with-streamlit/`.
- Passing `ignore_rerun` or `on_change` into `compute_and_register_element_id`.
- New commit sites, or committing on keystrokes. Pills already commits on selection change only.
- Changing **when** a commit happens. `"ignore"` only changes whether that commit schedules a rerun.
- A new e2e script, a new typing file, or a second `st.session_state.runs` counter.
- Hand-editing generated `*_pb2.py` / `proto.js` files.
- Frontend `style === PILLS` gating around the `triggerRerun` spread.
- Always passing `triggerRerun: false` (that changes the default payload).

## 10. Risks

- **Overwriting `on_change`.** `validate_on_change_mode` returns `None` for mode strings. Assigning that return value back to `on_change` drops `"ignore"`, so `proto.ignore_rerun` stays false and the frontend never suppresses the rerun. Keep the original argument for the proto check and pass `on_change_callback` to `check_widget_policies` and `register_widget`.
- **Form policy.** Passing the string `"ignore"` into `check_widget_policies` makes `on_change is not None` and raises `StreamlitInvalidFormCallbackError` whenever the runtime exists. The form unit test patches `Runtime.exists` for this reason.
- **Helper default.** Changing `_button_group` / `_internal_button_group` defaults from `None` to `"rerun"` makes omitted `st.segmented_control(..., )` raise `StreamlitAPIException`. Leave those defaults as `None`.
- **`get_command_matrix`.** A pills-only mode test written with that helper also executes segmented_control and fails, or worse, tempts someone to enable modes for every command in the matrix.
- **Shared frontend.** `syncWithWidgetManager` serves segmented_control too. The conditional spread is a no-op when `ignoreRerun` is false, which is every segmented_control message. Always passing `triggerRerun: false` would break existing exact payload assertions (lines 198–233, 655–676). An explicit `ignoreRerun: true` on a segmented_control proto would suppress reruns even though Python rejects the mode; the Python `style == "pills"` gate is the API boundary. Do not "fix" that by special-casing style in the spread.
- **Element id.** Unkeyed ids hash every kwarg of `compute_and_register_element_id`. Adding `ignore_rerun` there remounts the widget when the app switches between `"rerun"` and `"ignore"`, and the duplicate-id test in section 7 fails.
- **Duplicate run counter.** Adding another `st.session_state.runs += 1` breaks `test_pills_work_with_fragments` (`Runs: 1`).
- **Multi URL order.** Repeated query params may not be in click order. Assert each `ignore_pills_multi=<value>` substring instead of one concatenated query string.
- **Multi list repr.** `st.text(f"...: {ignore_multi}")` prints Python's list repr. Assert the labels that actually appear if selection order differs from click order; both selected labels must be present after the apply button and after reload.
- **`wait_for_app_run` on a non-rerun** is the radio pattern and should return while the app stays `notRunning`. It is not a timeout waiting for a new run. Skipping it lets a late rerun slip past the `Runs: 1` assertion.
- **Mount write under ignore.** With `ignoreRerun` true, the mount `setStringArrayValue` also includes `triggerRerun: false` because the spread is not gated on `fromUser`. Tests that do not `mockClear()` after render will see that key on the first call and mis-read it as the user commit. `fromUser: false` still does not schedule a rerun.
