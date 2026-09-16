# Implementation plan: `on_change="ignore"` for `st.text_area`

This plan covers **`st.text_area` only**. Do not implement remaining widgets (`date_input`, `time_input`, `file_uploader`, `color_picker`, `camera_input`, `audio_input`, `data_editor`, `feedback`).

Do not invent new machinery. Copy the shipped `on_change="ignore"` pattern from `st.text_input` (closest sibling) and `st.checkbox` / `st.toggle` (most recent, PR #16960). `st.radio` (PR #16951) is the same pattern with a string-valued `setStringValue` commit, like text_area.

---

## 1. Summary of feature requirements

Product spec: `specs/2026-04-14-on-change-modes/product-spec.md`
GitHub issue: https://github.com/streamlit/streamlit/issues/5827

Extend `st.text_area`'s `on_change` from `WidgetCallback | None = None` to:

```python
on_change: WidgetCallback | OnChangeMode | None = "rerun"
```

where `OnChangeMode` is `Literal["rerun", "ignore"]` (`lib/streamlit/runtime/state/common.py`).

| Value | Triggers rerun | Executes callback | Notes |
| --- | --- | --- | --- |
| `"rerun"` (new documented default) | Yes | No | Same runtime behavior as today's default |
| `None` | Yes | No | Alias for `"rerun"` (backwards compatible) |
| `"ignore"` | No | No | Buffer in frontend until another interaction reruns |
| callable | Yes | Yes | Unchanged |

When `on_change="ignore"`:

1. The textarea UI updates immediately as the user types.
2. On **commit** (blur, Ctrl+Enter, or Cmd+Enter — not live keystrokes), the value is stored in frontend `WidgetStateManager` only.
3. `WidgetStateManager.setStringValue` is called with `triggerRerun: false`, so **no `BackMsg` / script rerun** is scheduled.
4. Python still sees the previous return value / `st.session_state` value until some other widget or button causes a rerun. On that next rerun, the buffered value is sent with the rest of `WidgetStates`.
5. If `bind="query-params"`, the URL updates immediately on commit (same as widgets inside a form). Typing without commit does **not** update the URL. Python still does not receive the value until the next rerun. Reload/share uses the URL value.
6. Inside `st.form`, ignore has no extra effect: forms already batch until submit. `WidgetStateManager.onWidgetValueChanged` ignores `triggerRerun` when `formId` is valid. Still set `ignore_rerun=True` on the proto (tests assert this).
7. Callables still rerun and execute the callback (`validate_on_change_mode` returns the callable; proto `ignore_rerun` stays false).

Unbound ignored commits live in browser memory only. If the session ends or the page is refreshed before a rerun, they are lost unless `bind="query-params"` is set.

### Architecture (why this is a 3-layer change)

From `.claude/skills/understanding-streamlit-architecture/`:

- **Proto** (`TextArea.proto`) is the contract in `ForwardMsg` deltas. The frontend reads `element.ignoreRerun`.
- **Backend** (`text_widgets.py`) validates `on_change`, registers the widget with a **callback or `None`** (never the mode string), and sets `text_area_proto.ignore_rerun`.
- **Frontend** (`TextArea.tsx` → `WidgetStateManager.setStringValue`) already persists `string_value`. The only delivery change is spreading `{ triggerRerun: false }` when `element.ignoreRerun` is true.

`WidgetStateManager` already implements ignore globally (`Source.triggerRerun`, `shouldTriggerRerun`, `onWidgetValueChanged`, `maybeSyncValueToUrl`). No WSM changes.

Relevant WSM signatures (do not change):

```ts
export interface Source {
  fromUser: boolean
  triggerRerun?: boolean  // defaults to fromUser when omitted
}

export interface WidgetUpdate extends Source {
  formId: string | undefined
  fragmentId: string | undefined
}

public setStringValue(
  elementId: string,
  value: string | null,
  update: WidgetUpdate
): void
```

`shouldTriggerRerun(source)` is `source.triggerRerun ?? source.fromUser`. URL sync runs on `fromUser === true` even when `triggerRerun` is false (covered by `WidgetStateManager.test.ts` → `URL sync is independent of triggerRerun`).

---

## 2. Current `st.text_area` state (starting points)

### Backend — `lib/streamlit/elements/widgets/text_widgets.py`

`OnChangeMode` and `validate_on_change_mode` are **already imported** (used by `text_input` in the same mixin). No import changes.

`text_area` currently has **two overloads + implementation + `_text_area` helper** — same structure as `text_input`. The two overloads exist for return type (`str` vs `str | None` based on `value`), **not** for `on_change`. No extra overload is needed.

Current signatures (all four places still use the old type/default):

```python
# @overload 1 (~line 942): value: str = "" -> str
on_change: WidgetCallback | None = None,

# @overload 2 (~line 964): value: SupportsStr | None = None -> str | None
on_change: WidgetCallback | None = None,

# @gather_metrics("text_area") implementation (~line 995)
on_change: WidgetCallback | None = None,

# _text_area helper (~line 1208)
on_change: WidgetCallback | None = None,
```

Current validation **rejects** `"ignore"`:

```python
on_change = validate_on_change_mode(
    on_change,
    supported_modes=(),  # empty → StreamlitAPIException for "ignore"/"rerun"
)
```

Passing `"ignore"` today raises `StreamlitAPIException` (`unsupported-on-change-mode`: "is not supported on this widget"). After this change it must succeed and set the proto field.

Current docstring is still the old one-liner:

```
on_change : callable
    An optional callback invoked when this text_area's value changes.
```

The `bind` docstring has **no** `on_change="ignore"` paragraph yet (text_input / checkbox / radio all have one).

Current `_text_area` overwrites `on_change` with the validated callback:

```python
on_change = validate_on_change_mode(...)
check_widget_policies(self.dg, key, on_change, ...)
register_widget(..., on_change_handler=on_change, ...)
```

That overwrite **must not** continue once ignore is added. `isinstance(on_change, str) and on_change == "ignore"` needs the original argument. Split into `on_change_callback` like text_input/checkbox.

`check_widget_policies` → `check_callback_rules` raises `StreamlitInvalidFormCallbackError` if `on_change is not None` inside a form. Passing the raw string `"ignore"` would raise. Passing the **normalized callback** (`None` for `"ignore"` / `"rerun"` / `None`) is required so ignore is legal inside forms.

### Proto — `proto/streamlit/proto/TextArea.proto`

No `ignore_rerun` field. Last field is `optional string query_param_key = 13`. Field `4` is reserved. **Next field number is 14.**

Generated artifacts currently lack the field (will be updated by `make protobuf`, not by hand):

- `lib/streamlit/proto/TextArea_pb2.py`
- `lib/streamlit/proto/TextArea_pb2.pyi`
- `frontend/protobuf/proto.js`
- `frontend/protobuf/proto.d.ts` (`TextArea` currently ends at `queryParamKey`; no `ignoreRerun`)

`Element.proto` already has `TextArea` in the `oneof`. Do **not** touch it.

### Frontend — `frontend/lib/src/components/widgets/TextArea/TextArea.tsx`

`updateWidgetMgrState` today:

```ts
widgetMgr.setStringValue(element.id, valueWithSource.value, {
  formId: element.formId,
  fragmentId,
  fromUser: valueWithSource.fromUser,
})
```

**Option name is `fromUser`, not `fromUi`.** `ValueWithSource<T>` is `{ value: T } & Source`, and `Source.fromUser` is what TextInput, Checkbox, Radio, and WSM all use. Do **not** rename it. Only add the ignore spread.

Commit paths (no `live` param — unlike text_input):

| Event | What happens |
| --- | --- |
| Keystroke outside a form | `useOnInputChange` sets dirty + `uiValue` only. Does **not** call `setValueWithSource`. |
| Keystroke inside a form | `useOnInputChange` **does** call `setValueWithSource({ value, fromUser: true })` (form-batched; see streamlit/streamlit#7101). |
| Blur while dirty | `onBlur` → `commitWidgetValue()` → `setValueWithSource({ value: uiValue, fromUser: true })` |
| Ctrl+Enter / Cmd+Enter | `useSubmitFormViaEnterKey(..., requireCommandKey=true)` → `commitWidgetValue()` |

Existing tests that document this:

- `sets widget value on blur`
- `sets widget value when ctrl+enter is pressed`
- `sets widget value when ⌘+enter is pressed` (mac describe)
- `does not update widget value on text changes when outside of a form`

### Tests already in place (extend, don't replace)

- Python: `lib/tests/streamlit/elements/text_area_test.py` (no on_change-mode class yet)
- Typing: `lib/tests/streamlit/typing/text_area_types.py` (callback/`None` only; no `"ignore"` / `"rerun"`)
- Vitest: `frontend/lib/src/components/widgets/TextArea/TextArea.test.tsx` (commit + query-param registration; no ignore block)
- E2E: `e2e_playwright/st_text_area.py` + `st_text_area_test.py` (`NUM_TEXT_AREAS = 28`; query-param tests already use `Control+Enter`)

---

## 3. Relevant existing patterns (copy these)

### Closest sibling: `st.text_input`

| Layer | Path | What to copy |
| --- | --- | --- |
| Backend | `lib/streamlit/elements/widgets/text_widgets.py` (`text_input` / `_text_input`) | Type `WidgetCallback \| OnChangeMode \| None = "rerun"` on both overloads + impl + helper. `on_change_callback = validate_on_change_mode(on_change, supported_modes=("rerun", "ignore"))`. Pass **callback** to `check_widget_policies` and `register_widget`. `if isinstance(on_change, str) and on_change == "ignore": text_input_proto.ignore_rerun = True`. Docstring for `on_change` + `bind` ignore paragraph — **adapt commit wording** (text_area has no `live`, no search-clear, no Enter-without-modifier). |
| Proto | `proto/streamlit/proto/TextInput.proto` field 18 | Comment block (use this wording, not a one-liner). |
| Frontend | `frontend/lib/src/components/widgets/TextInput/TextInput.tsx` `updateWidgetMgrState` | Spread `...(element.ignoreRerun ? { triggerRerun: false } : {})` with the existing `fromUser` option. |
| Python tests | `TextInputOnChangeModeTest` in `lib/tests/streamlit/elements/text_input_test.py` | Four tests listed below. |
| Vitest | `describe("on_change='ignore' mode")` in `TextInput.test.tsx` | `triggerRerun: false` / omitted / form / no keystroke commit. **Skip** search-clear, required, live — text_area has none of those. |
| Typing | `lib/tests/streamlit/typing/text_input_types.py` | `assert_type(..., on_change="ignore")` and `"rerun"`. |
| E2E | `e2e_playwright/st_text_input.py` + `test_text_input_on_change_ignore` | Labeled widget + bind + apply button + fill-without-commit + commit-without-rerun + button applies + blur-then-click + reload. |

Exact text_input backend snippet to mirror:

```python
on_change_callback = validate_on_change_mode(
    on_change,
    supported_modes=("rerun", "ignore"),
)
check_widget_policies(self.dg, key, on_change_callback, ...)
# ...
if isinstance(on_change, str) and on_change == "ignore":
    text_input_proto.ignore_rerun = True
widget_state = register_widget(
    ...,
    on_change_handler=on_change_callback,
    ...
)
```

Exact frontend snippet (`TextInput.tsx` ~886–894) — keep `fromUser`:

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

### Most recent: `st.checkbox` / `st.toggle` (PR #16960)

| Layer | Path | What to copy |
| --- | --- | --- |
| Backend | `lib/streamlit/elements/widgets/checkbox.py` `_checkbox` | Same validate / proto / register split. Checkbox has **no overloads**; text_area keeps its existing two. |
| Proto | `proto/streamlit/proto/Checkbox.proto` field 13 | Same comment as TextInput. |
| Frontend | `Checkbox.tsx` `updateWidgetMgrState` | Identical spread; uses `setBoolValue` instead of `setStringValue`. |
| Python tests | `CheckboxOnChangeModeTest` | Same four cases; parameterized over checkbox+toggle. Copy the **text_input/radio single-widget** shape, not the dual parameterization. |
| Vitest | `describe("on_change='ignore' mode")` in `Checkbox.test.tsx` | `flushScheduledRerun` helper + `sendRerunBackMsg` assertions + form pending-ids. |
| E2E | `test_checkbox_on_change_ignore` | Local `Runs:` counter next to the ignore widget (prefer this over text_input's global `Rerun counter`, which already existed for other tests). |

### Also look at: `st.radio` (PR #16951)

Radio is a useful cross-check because it also commits via `setStringValue` + `fromUser`:

```ts
widgetMgr.setStringValue(element.id, vws.value, {
  formId: element.formId,
  fragmentId,
  fromUser: vws.fromUser,
  ...(element.ignoreRerun ? { triggerRerun: false } : {}),
})
```

Python tests: `RadioOnChangeModeTest` (same four methods as text_input).
Vitest: `Radio.test.tsx` ignore block (click option; form pending-ids).
E2E: `test_radio_on_change_ignore`.

### Shared helpers (do not modify)

- `OnChangeMode` / `validate_on_change_mode` — `lib/streamlit/runtime/state/common.py`
- `WidgetStateManager.setStringValue` / `triggerRerun` / URL sync — `frontend/lib/src/WidgetStateManager.ts`
- Form keystroke staging — `frontend/lib/src/hooks/useOnInputChange.ts` (already used by TextArea)

### Python unit tests to copy (names)

From `TextInputOnChangeModeTest` / `RadioOnChangeModeTest` / `CheckboxOnChangeModeTest`:

1. `test_on_change_mode_sets_ignore_rerun_proto_field` — parameterized `("ignore", True)`, `("rerun", False)`, `(None, False)`, `(lambda: None, False)`
2. `test_on_change_invalid_mode_raises_exception` — `on_change="invalid"` → `StreamlitValueError` whose message contains `on_change`, `'rerun'`, `'ignore'`, `a callback function`
3. `test_on_change_non_string_value_raises_exception` — `on_change=[]` → `StreamlitValueError`
4. `test_on_change_ignore_allowed_inside_form` — `@patch("streamlit.runtime.Runtime.exists", MagicMock(return_value=True))`, `with st.form("form"):`, `get_delta_from_queue(1)` (index 1 because the form block is also a delta), `assert c.ignore_rerun is True`

### Frontend vitest names to copy

From TextInput (closest) + Checkbox/Radio (form batching + no-rerun flush):

1. `passes triggerRerun: false when ignoreRerun is true`
2. `does not pass triggerRerun when ignoreRerun is false`
3. `does not change form batching when ignoreRerun is true` (Checkbox/Radio name) **or** `forwards triggerRerun: false inside a form` (TextInput name) — implement **one** form test that types a character (TextArea in a form commits on keystroke) and asserts `triggerRerun: false`, no `sendRerunBackMsg`, and `formsWithPendingChanges` contains the form id
4. `does not commit on keystroke outside a form when ignoreRerun is true`

Optional extra (TextArea-specific, because there are two commit keys): after the blur-based test, also assert Ctrl+Enter with `ignoreRerun: true` passes `triggerRerun: false`. Do **not** copy text_input-only tests (`passes triggerRerun: false when search clear is clicked`, required-empty, live debounce).

Query-param URL update: **do not add a new widget-level vitest**. `WidgetStateManager.test.ts` already covers `syncs the URL for a user change when triggerRerun is false`. TextInput/Checkbox/Radio widget tests do not re-test URL sync. Cover URL in e2e, as those widgets do. TextArea already has bind registration tests; leave them.

### E2E names to copy

- App: labeled `st.text_area(..., on_change="ignore", bind="query-params", key=...)` + apply button + markdown of return value. Copy checkbox/radio local run counter:

  ```python
  if "runs" not in st.session_state:
      st.session_state.runs = 0
  st.session_state.runs += 1
  st.write("Runs:", st.session_state.runs)
  ```

- Test: `test_text_area_on_change_ignore` — copy `test_text_input_on_change_ignore` structure, swapping Enter for **Control+Enter** (existing text_area query-param tests already use this; Meta+Enter is Firefox-flaky — `test_text_area_has_correct_value_on_enter` is `@pytest.mark.skip_browser("firefox")`. Do **not** use Meta+Enter in the ignore test so it can run on all browsers).

---

## 4. Files to create or modify

No new source files. Only the plan lives in gitignored `work-tmp/`.

### Proto (edit by hand)

- `proto/streamlit/proto/TextArea.proto`

### Generated (via `make protobuf` only — do not edit by hand)

- `lib/streamlit/proto/TextArea_pb2.py`
- `lib/streamlit/proto/TextArea_pb2.pyi`
- `frontend/protobuf/proto.js`
- `frontend/protobuf/proto.d.ts`

### Backend

- `lib/streamlit/elements/widgets/text_widgets.py` — `text_area` overloads, implementation, docstring, `_text_area` only. Do not change `text_input`.

### Frontend

- `frontend/lib/src/components/widgets/TextArea/TextArea.tsx` — `updateWidgetMgrState` only.

### Tests

- `lib/tests/streamlit/elements/text_area_test.py` — add `TextAreaOnChangeModeTest`; add `from typing import Any` if copying the text_input parameterization.
- `lib/tests/streamlit/typing/text_area_types.py` — add `"rerun"` / `"ignore"` `assert_type` lines next to the existing callback section.
- `frontend/lib/src/components/widgets/TextArea/TextArea.test.tsx` — add `describe("on_change='ignore' mode")`.
- `e2e_playwright/st_text_area.py` — append ignore widget + run counter + apply button at the **end**.
- `e2e_playwright/st_text_area_test.py` — `NUM_TEXT_AREAS` 28 → **29**; add `test_text_area_on_change_ignore`. `wait_for_app_loaded` / `re` are already imported.

### Internal docs

- `lib/streamlit/.agents/skills/developing-with-streamlit/references/performance.md` — already says "Some input widgets accept `on_change="ignore"`" without enumerating widgets. Per `lib/streamlit/.agents/skills/AGENTS.md` ("document exceptions instead of enumerating supported features"), **do not** add a text_area-specific list.
- `references/session-state.md` — already describes ignore generically.
- `references/api-reference.md` — high-level one-liner for `st.text_area`; do not add parameter details.

**No agent-skill edits required** unless a later review wants a mention. The public docstring is the user-facing contract.

### Do not touch

- `WidgetStateManager.ts` / its tests
- `useOnInputChange.ts`
- `useBasicWidgetState.ts`
- `Element.proto`
- Other widgets
- `lib/tests/streamlit/element_mocks.py` (`("text_area", lambda: st.text_area("Write me"))` stays)

---

## 5. Implementation steps (in order)

Follow `wiki/new-feature-guide.md`: proto → backend → Python tests/typing → frontend → vitest → e2e → autofix.

### Step 1 — Proto

In `proto/streamlit/proto/TextArea.proto`, after `query_param_key = 13`, add the **same comment** used by Checkbox/TextInput/Radio:

```protobuf
  // Set by on_change="ignore": do not schedule a rerun; buffer the value until
  // the next rerun. Bound widgets still update the URL when the value is
  // committed. Inside a form, this flag has no effect because the form batches
  // values until submit.
  bool ignore_rerun = 14;
  // Next: 15
```

Keep `reserved 4;`.

Then:

```bash
make protobuf
```

Confirm generated `ignore_rerun` / `ignoreRerun` on Python + TS TextArea types.

### Step 2 — Backend types, validation, proto flag, docstring

In `text_widgets.py`, update **all four** `on_change` parameters:

```python
on_change: WidgetCallback | OnChangeMode | None = "rerun",
```

Places:

1. `@overload` `text_area` → `str` (~line 951)
2. `@overload` `text_area` → `str | None` (~line 973)
3. `@gather_metrics("text_area")` implementation (~line 995)
4. `_text_area` (~line 1208)

No fifth overload. Checkbox has zero overloads; text_area already has two for `value`/`return`, like text_input.

Replace the docstring `on_change` block (~1087–1088) with the text_input/checkbox structure, adapted for text_area commits. Recommended wording (match sibling style, not live/search):

```
on_change : callable, "rerun", "ignore", or None
    How the text area should respond to value changes. This controls
    whether or not Streamlit reruns the app when the user interacts
    with the text area. ``on_change`` can be one of the following:

    - ``"rerun"`` (default): Streamlit will rerun the app when the
      user commits a new value (blurring the field, or pressing
      Ctrl+Enter / Cmd+Enter).

    - ``"ignore"``: Streamlit will not rerun the app when the user
      commits a new value. The text area still updates in the UI.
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

Add a `bind` paragraph after the existing empty-query-param sentence (~1136–1137), adapted from text_input (drop live / Enter / search-clear):

```
When ``on_change="ignore"``, the URL is updated as soon as the
value is committed (blur, or Ctrl+Enter / Cmd+Enter); typing
alone does not update it. As with widgets inside a form, the URL can
show a value that Python hasn't received yet. Python receives
the new value on the next rerun, so a page load or share uses
the updated URL value.
```

In `_text_area`, replace the overwrite pattern:

```python
# BEFORE (do not keep)
on_change = validate_on_change_mode(
    on_change,
    supported_modes=(),
)
check_widget_policies(self.dg, key, on_change, ...)
register_widget(..., on_change_handler=on_change, ...)

# AFTER (copy text_input)
on_change_callback = validate_on_change_mode(
    on_change,
    supported_modes=("rerun", "ignore"),
)
check_widget_policies(self.dg, key, on_change_callback, ...)
# ... build proto ...
if isinstance(on_change, str) and on_change == "ignore":
    text_area_proto.ignore_rerun = True
register_widget(..., on_change_handler=on_change_callback, ...)
```

Place the `ignore_rerun` assignment next to the `query_param_key` assignment (~1277–1278), matching text_input (~900–904).

Do **not** hash `on_change` into `compute_and_register_element_id` (text_input/checkbox don't). Do not change serde, `value_type="string_value"`, `clearable=True`, or layout.

### Step 3 — Python unit tests

Append `TextAreaOnChangeModeTest(DeltaGeneratorTestCase)` to `lib/tests/streamlit/elements/text_area_test.py`, copying `TextInputOnChangeModeTest` almost verbatim (`st.text_area` / `.text_area` instead of `st.text_input` / `.text_input`).

`StreamlitValueError` is already imported. Add `from typing import Any` if the parameterized callback uses `Any` (text_input/radio do; checkbox uses `object`).

`test_on_change_ignore_allowed_inside_form` must patch `Runtime.exists` so `check_callback_rules` actually runs inside the form; without the patch, ignore would pass even if someone accidentally forwarded the raw string (because `check_callback_rules` no-ops when runtime doesn't exist). Copy this exactly from text_input.

Existing `on_change=lambda: None` uses in `test_stable_id_with_key` stay valid.

### Step 4 — Typing tests

In `lib/tests/streamlit/typing/text_area_types.py`, in the "Test callback parameters" section (~after `assert_type(text_area("Enter text", on_change=None), str)`), add the text_input lines:

```python
assert_type(text_area("Enter text", on_change="rerun"), str)
assert_type(text_area("Enter text", on_change="ignore"), str)
assert_type(text_area("Enter text", value=None, on_change="ignore"), str | None)
```

These files are **not pytest**. `make python-types` runs mypy + ty.

### Step 5 — Frontend

In `TextArea.tsx`, change only `updateWidgetMgrState` (~79–90). Keep `fromUser`. Add the two-line comment + spread from TextInput/Checkbox/Radio:

```ts
const updateWidgetMgrState = (
  element: TextAreaProto,
  widgetMgr: WidgetStateManager,
  valueWithSource: ValueWithSource<TextAreaValue>,
  fragmentId: string | undefined
): void => {
  widgetMgr.setStringValue(element.id, valueWithSource.value, {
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

Do not change `commitWidgetValue`, `useOnInputChange`, `onBlur`, or `useSubmitFormViaEnterKey`. Those already decide *when* to commit; ignore only changes *whether that commit schedules a rerun*.

### Step 6 — Frontend vitest

Add `describe("on_change='ignore' mode")` at the end of `TextArea.test.tsx` (after the existing `TextArea query param binding` describe).

Copy Checkbox/Radio's `flushScheduledRerun` helper (`act` + `setTimeout(0)`) so `sendRerunBackMsg` assertions wait for WSM's macrotask flush.

Suggested cases (adapt interactions to textarea):

1. **`passes triggerRerun: false when ignoreRerun is true`**
   - `getProps({ ignoreRerun: true }, { widgetMgr })` with a real `WidgetStateManager` whose `sendRerunBackMsg` is `vi.fn()`.
   - Type `"testing"`, then **tab** (blur) — matches existing `sets widget value on blur`.
   - Expect `setStringValue` called with `{ formId, fragmentId: undefined, fromUser: true, triggerRerun: false }`.
   - After `flushScheduledRerun`, `sendRerunBackMsg` not called.

2. **`does not pass triggerRerun when ignoreRerun is false`**
   - Same interaction with `ignoreRerun: false`.
   - Options object must **omit** `triggerRerun` (exact object match like existing tests).
   - After flush, `sendRerunBackMsg` **is** called (Checkbox/Radio assert this; TextInput's sibling test does not — prefer Checkbox's stronger assertion).

3. **`does not change form batching when ignoreRerun is true`**
   - `formId: "testForm"`, `ignoreRerun: true`.
   - Type a **single character** (form path in `useOnInputChange` immediately `setValueWithSource`).
   - Expect `setStringValue(..., { formId: "testForm", fragmentId: undefined, fromUser: true, triggerRerun: false })`.
   - No `sendRerunBackMsg`.
   - `formsWithPendingChanges` equals `new Set(["testForm"])`.

4. **`does not commit on keystroke outside a form when ignoreRerun is true`**
   - Type `"hello"` without blur/enter.
   - `setStringValue` not called after `mockClear()` (mount still uses `fromUser: false`; clear the spy after render, same as TextInput).

Optional 5: Ctrl+Enter with `ignoreRerun: true` also passes `triggerRerun: false` (`await user.keyboard("{Control>}{Enter}")`, already used by `sets widget value when ctrl+enter is pressed`). Nice-to-have, not required for parity.

Existing mount/blur/enter tests without `ignoreRerun` must keep passing: proto3 `bool` defaults to false, so `triggerRerun` stays omitted.

### Step 7 — E2E

Append to `e2e_playwright/st_text_area.py` (after the existing query-param widgets, so snapshot selectors by label are unchanged):

```python
# --- on_change="ignore" text area ---
if "runs" not in st.session_state:
    st.session_state.runs = 0
st.session_state.runs += 1
st.write("Runs:", st.session_state.runs)

ignore_area = st.text_area(
    "Ignore change text area",
    value="hello",
    key="ignore_text_area",
    on_change="ignore",
    bind="query-params",
)
st.write("Ignore text area value:", ignore_area)

if st.button("Apply ignore text area", key="apply_ignore_text_area"):
    st.write("Applied ignore text area value:", ignore_area)
```

Use a **unique** session_state key (`runs` is fine if this app file has no other `runs`; checkbox/radio e2e apps are dedicated. This file currently has no `runs` / `rerun_counter`.) Prefer `runs` to match checkbox/radio.

In `st_text_area_test.py`:

- Bump `NUM_TEXT_AREAS` from `28` to `29` (used in `test_text_area_widget_rendering` and `test_text_area_dimensions`).
- Add `test_text_area_on_change_ignore` modeled on `test_text_input_on_change_ignore`:

  1. `Runs: 1` visible; `Ignore text area value:` is `hello`; URL has no `ignore_text_area=`.
  2. `get_text_area(app, "Ignore change text area").locator("textarea").first`.
  3. `fill("world")` **without** commit → field shows `world`, `wait_for_app_run`, URL still has no param, `Runs: 1`, markdown still `hello`.
  4. `press("Control+Enter")` → `wait_for_app_run` → still `Runs: 1`, `Runs: 2` not visible, field still `world`, markdown still `hello`, URL matches `[?&]ignore_text_area=world`.
  5. Click `Apply ignore text area` → `wait_for_app_run` → `Ignore text area value: world` and `Applied ignore text area value: world`.
  6. Type-then-click (blur commit, then button rerun): `fill("blurred")`, click apply → both markdowns show `blurred`.
  7. `app.reload()` + `wait_for_app_loaded` → field and markdown still `blurred` (bound ignore persists via URL).

Do not snapshot the new widget (checkbox/text_input ignore tests don't). Do not use Meta+Enter.

### Step 8 — Autofix / verify

```bash
make autofix
```

---

## 6. Key decisions and trade-offs

### No `live` param

`st.text_input` has `live` (debounce while typing). `st.text_area` does **not**. Commits are blur / Ctrl+Enter / Cmd+Enter only. Do not add `live`. Do not copy live-ignore e2e or vitest from text_input. Docstring must not mention typing pauses.

### `fromUser` vs `fromUi`

Keep `fromUser`. There is no `fromUi` on `Source` / `WidgetUpdate`. TextArea, TextInput, Checkbox, Radio, and WSM all use `fromUser`. The ignore spread is additive:

```ts
fromUser: valueWithSource.fromUser,
...(element.ignoreRerun ? { triggerRerun: false } : {}),
```

### Two existing overloads — no third

text_area already has two overloads for `value: str` → `str` vs `value: SupportsStr | None` → `str | None`, plus the implementation. Checkbox has none. Update the `on_change` type on the existing two + implementation + `_text_area`. Do not add an overload that only differs by `on_change`.

### Split `on_change` vs `on_change_callback`

Required. `_text_area` currently reassigns `on_change = validate_on_change_mode(...)`, which would throw away `"ignore"` before the proto assignment. `check_widget_policies` / `register_widget` must receive the **callable or None**, not the mode string (forms + callback metadata).

### Proto field number 14

Confirmed next number. Do not reuse reserved 4.

### Form behavior: still set the proto flag

WSM ignores `triggerRerun` inside forms, so ignore is a no-op at runtime. Still set `ignore_rerun = True` so the frontend spread is consistent and unit tests can assert the flag inside a form (all shipped widgets do this).

### Vitest: blur vs Ctrl+Enter as the primary commit

Use **blur (tab)** as the primary ignore commit (always works; matches `sets widget value on blur`). Optionally also cover Ctrl+Enter. Do not make Meta+Enter the only ignore path (navigator.platform mocking exists only in a nested describe).

### E2E: Control+Enter, not Meta+Enter

`test_text_area_has_correct_value_on_enter` skips Firefox because Meta+Enter is flaky. Query-param tests already use `Control+Enter` without a skip. Ignore e2e should too.

### `NUM_TEXT_AREAS`

Adding one `st.text_area` at the end of the e2e app increments the count. Snapshot tests select by label, so existing screenshots should not churn. Only the `to_have_count` assertions need the bump. Adding a button/markdown does not change `stTextArea` count.

### Default `"rerun"` vs `None`

Documented default becomes `"rerun"`. Runtime of omitted/`None`/explicit `"rerun"` is identical (`ignore_rerun` false). Not a breaking runtime change; type stubs evolve. Matches every shipped ignore widget.

### Callables

`validate_on_change_mode` returns the callable; proto flag stays false; frontend omits `triggerRerun`; WSM schedules a rerun; backend runs the callback before the script body. No extra frontend work.

### Agent docs

No list of supporting widgets in performance.md. Skip skill edits.

### Out of scope

Other remaining spec widgets; `live` for text_area; renaming `fromUser`; WSM changes; AppTest interaction tests for ignore (existing widgets also rely on proto unit + e2e, not AppTest, for ignore).

---

## 7. Test strategy

### Python unit (`TextAreaOnChangeModeTest`)

| Test | Asserts |
| --- | --- |
| `test_on_change_mode_sets_ignore_rerun_proto_field` | proto `ignore_rerun` True only for `"ignore"` |
| `test_on_change_invalid_mode_raises_exception` | `StreamlitValueError` lists `'rerun'`, `'ignore'`, `a callback function` |
| `test_on_change_non_string_value_raises_exception` | `on_change=[]` raises `StreamlitValueError` |
| `test_on_change_ignore_allowed_inside_form` | no raise; proto flag True |

Existing text_area tests (identity, height, bind, AppTest input) should stay green. Proto3 default means existing proto assertions that don't mention `ignore_rerun` still pass (`False`).

### Typing

`assert_type` with `on_change="ignore"` / `"rerun"` for both `str` and `str | None` return overloads. Run via `make python-types`, not pytest.

### Vitest

Ignore describe covers: delivery override on blur commit, default omission when flag is false, form batching unchanged, keystrokes outside a form still not committing. Existing blur/enter/form-clear/query-param-registration tests remain the regression net for non-ignore behavior.

### E2E

One flow: no rerun on commit, URL updates on commit not on type, button delivers buffered value, blur-then-click, reload restores bound value. Existing blur/enter/query-param tests remain the default-rerun coverage.

### What not to test at widget level

- WSM URL sync with `triggerRerun: false` (already in `WidgetStateManager.test.ts`)
- `validate_on_change_mode` internals (`lib/tests/streamlit/runtime/state/common_test.py`)
- Fragment-scoped ignore (WSM `fragmentId` is already forwarded; existing `can pass fragmentId to setStringValue` test)

---

## 8. Commands to run

```bash
# 1. After proto edit
make protobuf

# 2. Python unit tests
uv run pytest lib/tests/streamlit/elements/text_area_test.py -q

# 3. Typing (mypy + ty; these files are not pytest)
make python-types

# 4. Frontend vitest (from repo frontend/)
cd frontend && yarn test lib/src/components/widgets/TextArea/TextArea.test.tsx

# 5. E2E
make run-e2e-test st_text_area_test.py
# or only the new test:
make run-e2e-test st_text_area_test.py::test_text_area_on_change_ignore

# 6. Format / lint
make autofix
```

Targeted pytest class after implementation:

```bash
uv run pytest lib/tests/streamlit/elements/text_area_test.py::TextAreaOnChangeModeTest -q
```

If e2e count assertions fail first, the usual cause is forgetting `NUM_TEXT_AREAS = 29`.

---

## 9. Implementation checklist

- [ ] `TextArea.proto`: `bool ignore_rerun = 14` + Checkbox/TextInput comment + `// Next: 15`
- [ ] `make protobuf`
- [ ] Both `text_area` overloads + implementation + `_text_area`: `WidgetCallback | OnChangeMode | None = "rerun"`
- [ ] Docstring `on_change` (rerun / ignore / callable / None) with blur / Ctrl+Enter / Cmd+Enter
- [ ] Docstring `bind` ignore paragraph (commit, not typing)
- [ ] `on_change_callback = validate_on_change_mode(..., supported_modes=("rerun", "ignore"))`
- [ ] Pass callback (not mode string) to `check_widget_policies` and `register_widget`
- [ ] `if isinstance(on_change, str) and on_change == "ignore": text_area_proto.ignore_rerun = True`
- [ ] `TextArea.tsx`: keep `fromUser`; add `...(element.ignoreRerun ? { triggerRerun: false } : {})`
- [ ] `TextAreaOnChangeModeTest` (four tests)
- [ ] Typing `assert_type` for `"ignore"` / `"rerun"`
- [ ] Vitest ignore describe (false triggerRerun, omitted when false, form batching, no keystroke commit)
- [ ] E2E widget + `test_text_area_on_change_ignore` + `NUM_TEXT_AREAS = 29`
- [ ] No other widgets, no `live`, no `fromUi` rename, no WSM changes
- [ ] `make autofix` and the commands in §8
