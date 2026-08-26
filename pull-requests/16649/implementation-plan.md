# Implementation plan: `on_change="ignore"` for `st.number_input`

Incremental implementation of [specs/2026-04-14-on-change-modes/product-spec.md](../specs/2026-04-14-on-change-modes/product-spec.md), scoped to **`st.number_input` only**.

Follow the existing implementations **exactly**:

- Slider: PR #14828 (`Slider.proto` `ignore_rerun`, `slider.py`, `Slider.tsx`)
- Text input: PR #16605 (`TextInput.proto` `ignore_rerun`, `text_widgets.py`, `TextInput.tsx`)

Number input is a **commit-on-Enter/blur** widget (like text input), plus **immediate-commit steppers** (`+/-` buttons and arrow keys). The backend/proto pattern is identical to both; the frontend change belongs in `updateWidgetMgrState` (the same helper slider/text_input use). Prefer text-input wording for commit/form/query-param docs; add stepper-specific coverage in tests.

Do **not** change `WidgetStateManager`, `validate_on_change_mode`, or `OnChangeMode`. Those already support ignore mode for all widgets.

---

## 1. Feature requirements (number_input scope)

From the product spec, applied only to `st.number_input`:

| `on_change` value | Rerun | Callback | Behavior |
| --- | --- | --- | --- |
| `"rerun"` (new default) | Yes | No | Current behavior: commit triggers a script rerun |
| `None` | Yes | No | Alias for `"rerun"` (backwards compatible) |
| `"ignore"` | No | No | Commit updates UI + frontend widget state; no rerun |
| callable | Yes | Yes | Current callback behavior |

When `on_change="ignore"`:

1. User **commits** a number (Enter, blur, `+/-` buttons, arrow-key stepper, or clear).
2. Frontend UI and `WidgetStateManager` update immediately.
3. **No rerun** is scheduled.
4. If `bind="query-params"`, the URL updates **on commit** (not while typing), same as widgets inside a form.
5. Python still sees the **previous** value until another interaction (e.g. a button) triggers a rerun. That next `BackMsg` includes the buffered number.
6. Unbound ignored commits live in browser memory only and are lost on refresh. Bound values survive via the URL.

**Out of scope:** other widgets (`st.text_area`, `st.selectbox`, etc.), changing the default for widgets that do not yet support modes, docs site, and user-facing agent skills.

**Not a breaking change:** existing `on_change=callback` and omitted `on_change` keep working. Default evolves from `None` to `"rerun"` with `None` remaining an alias, matching slider/text_input.

---

## 2. Architecture (how ignore mode already works)

Rerun pipeline (from `.claude/skills/understanding-streamlit-architecture`):

```
Widget interaction → WidgetStateManager.set*Value → BackMsg (widget states)
  → SessionState update → script rerun → ForwardMsg deltas
```

Ignore mode intercepts **only the rerun schedule**, not value storage:

1. Backend sets proto `ignore_rerun = True` when `on_change == "ignore"`.
2. Frontend passes `triggerRerun: false` into `setIntValue` / `setDoubleValue` (number_input) when `element.ignoreRerun` is true.
3. `WidgetStateManager.shouldTriggerRerun(source)` is `source.triggerRerun ?? source.fromUser`.
4. `onWidgetValueChanged`:
   - **Inside a form:** always batches; `triggerRerun` is ignored (form owns commit timing).
   - **Outside a form:** `triggerRerun: false` stores the value and **does not** `scheduleFlush`.
5. `maybeSyncValueToUrl` keys off `fromUser`, **not** `triggerRerun`, so bound URLs still update on user commits.

`WidgetStateManager.test.ts` already covers buffering, delivery on the next committed rerun, and URL sync with `triggerRerun: false` via `setDoubleValue`. No WSM changes.

---

## 3. Existing patterns to copy

### 3.1 Proto field

`Slider.proto` field 20 / `TextInput.proto` field 18:

```proto
// Set by on_change="ignore": do not schedule a rerun; buffer the value until
// the next rerun. Bound widgets still update the URL when the value is
// committed. Inside a form, this flag has no effect because the form batches
// values until submit.
bool ignore_rerun = 18;
```

`NumberInput.proto` currently ends at `query_param_key = 25` with `reserved 4, 5, 6, 7, 9, 10`. Add `ignore_rerun = 26`. Use **text_input** comment wording (commit widget), not slider's "update the URL immediately".

### 3.2 Shared backend helpers (reuse; do not duplicate)

Defined in `lib/streamlit/runtime/state/common.py`, re-exported from `streamlit.runtime.state`:

```python
OnChangeMode: TypeAlias = Literal["rerun", "ignore"]

def validate_on_change_mode(on_change: WidgetCallback | OnChangeMode | None) -> None:
    """Reject `on_change` values that are neither a callback nor a supported mode.
    `None` is accepted as a legacy alias for `"rerun"`.
    """
```

Invalid values raise `StreamlitValueError("on_change", ["'rerun'", "'ignore'", "a callback function"])`. Membership is guarded with `isinstance(on_change, str)` so unhashable values (e.g. `[]`) do not raise `TypeError`.

### 3.3 Backend widget wiring (slider / text_input)

In `_slider` / `_text_input`:

```python
from streamlit.runtime.state import (
    OnChangeMode,
    WidgetCallback,
    validate_on_change_mode,
    # ...
)

on_change: WidgetCallback | OnChangeMode | None = "rerun"

validate_on_change_mode(on_change)

on_change_callback: WidgetCallback | None = (
    on_change if callable(on_change) else None
)

check_widget_policies(
    self.dg,
    key,
    on_change_callback,  # NOT the raw on_change string
    default_value=...,
)

if isinstance(on_change, str) and on_change == "ignore":
    proto.ignore_rerun = True

register_widget(..., on_change_handler=on_change_callback, ...)
```

**Critical:** `check_callback_rules` raises `StreamlitInvalidFormCallbackError` if `on_change is not None` inside a form. Passing `"ignore"` (a non-None string) would incorrectly raise. Split to `on_change_callback` first. Text-input test `test_on_change_ignore_allowed_inside_form` locks this in.

`on_change` is **not** part of `compute_and_register_element_id`. Changing ignore vs rerun with a stable `key` must not reset widget identity.

### 3.4 Frontend `!element.ignoreRerun` / `triggerRerun: false`

Slider (`Slider.tsx`) and text input (`TextInput.tsx`) set the flag in **`updateWidgetMgrState`**, not at every call site:

```tsx
function updateWidgetMgrState(...): void {
  widgetMgr.setStringValue(element.id, vws.value, {
    formId: element.formId,
    fragmentId,
    fromUser: vws.fromUser,
    // on_change="ignore" buffers the value without scheduling a rerun.
    // WidgetStateManager ignores triggerRerun inside forms (the form owns
    // commit timing).
    ...(element.ignoreRerun ? { triggerRerun: false } : {}),
  })
}
```

When `ignoreRerun` is false, **omit** `triggerRerun` so WSM defaults to `fromUser`. Do not pass `triggerRerun: true`.

Number input already centralizes writes in `frontend/lib/src/components/widgets/NumberInput/utils.ts` → `updateWidgetMgrState`, which currently calls `setIntValue` (INT) or `setDoubleValue` (FLOAT) with `{ formId, fragmentId, fromUser }` only. That is the **single** production change on the frontend.

All commit paths already funnel through it:

| User action | Handler | Commits immediately? |
| --- | --- | --- |
| Typing | `handleChange` | No (dirty local state only) |
| Enter | `handleKeyDown` → `commitValue` | Yes (if dirty) |
| Blur | `handleBlur` → `commitValue` | Yes (if dirty) |
| `+/-` buttons | `increment` / `decrement` → `commitValue` | Yes |
| ArrowUp / ArrowDown | same as stepper | Yes |
| Clear (empty / `value=None`) | `handleClear` → `commitValue` | Yes |
| Form Enter | `commitValue` plus a **synchronous** `updateWidgetMgrState` write | Yes (form-batched) |
| Mount / session_state | `useBasicWidgetState` (`fromUser: false`) | No rerun anyway |

`NumberInput.tsx` itself should not need logic changes.

### 3.5 Docstring wording

Copy text_input's `on_change` bullets, substituting number-input commit events.

**`on_change` parameter** (adapt from `text_widgets.py`):

- Type line: `callable, "rerun", "ignore", or None`
- `"rerun"`: rerun when the user **commits** (Enter, blur, `+/-` buttons, or arrow-key stepper).
- `"ignore"`: no rerun; UI still updates; value available on the next rerun; browser-held unless `bind="query-params"`; **inside `st.form` this has no effect** (form already defers commits).
- callable: rerun + callback before the rest of the app.
- `None`: same as `"rerun"`; backwards compatibility; shouldn't be used.

**`bind` parameter:** add the text_input-style paragraph:

> When `on_change="ignore"`, the URL is updated as soon as the value is committed (Enter, blur, `+/-` buttons, or the arrow-key stepper); typing alone does not update it. As with widgets inside a form, the URL can show a value that Python hasn't received yet. Python receives the new value on the next rerun, so a page load or share uses the updated URL value.

Do **not** invent a dedicated ignore example in `Examples` unless slider/text_input added one (they did not).

### 3.6 Test structure to mirror

**Python unit** (`SliderOnChangeModeTest` / `TextInputOnChangeModeTest`):

- Parameterized proto field: `ignore` → `True`; `rerun` / `None` / callable → `False`
- Invalid string `"invalid"` → `StreamlitValueError` mentioning `on_change`, `'rerun'`, `'ignore'`, `a callback function`
- Unhashable `[]` → `StreamlitValueError` (not `TypeError`)
- Text input extra: `on_change="ignore"` inside `st.form` does not raise; proto still has `ignore_rerun is True`  
  **Include this for number_input** (same form-callback pitfall).

**Typing tests:** `assert_type(..., on_change="ignore")` for default float, int value, and `value=None`.

**Frontend unit** (`describe("on_change='ignore' mode")`):

- `ignoreRerun: true` → last `set*Value` includes `triggerRerun: false`
- `ignoreRerun: false` → `triggerRerun` omitted
- Inside a form, still forwards `triggerRerun: false`
- Text-input extras to copy: no commit on keystroke; `sendRerunBackMsg` not called on commit

**E2E:** widget + apply button + bind + run counter; commit without rerun; URL updates; Python still old value; button delivers value; type-then-click (blur); reload restores bound value.

---

## 4. Files to create or modify

No new files. Modify:

| Layer | File | Change |
| --- | --- | --- |
| Proto | `proto/streamlit/proto/NumberInput.proto` | Add `bool ignore_rerun = 26` + comment; `// Next: 27` |
| Generated | protobuf Python + TS (via `make protobuf`) | Regenerated `ignoreRerun` field |
| Backend | `lib/streamlit/elements/widgets/number_input.py` | Types, validation, split callback, proto flag, docstring |
| Frontend | `frontend/lib/src/components/widgets/NumberInput/utils.ts` | Pass `triggerRerun: false` when `element.ignoreRerun` |
| Python tests | `lib/tests/streamlit/elements/number_input_test.py` | `NumberInputOnChangeModeTest` |
| Typing tests | `lib/tests/streamlit/typing/number_input_types.py` | `on_change` mode `assert_type`s |
| Frontend tests | `frontend/lib/src/components/widgets/NumberInput/NumberInput.test.tsx` | Ignore-mode suite |
| E2E app | `e2e_playwright/st_number_input.py` | Ignore widget, apply button, run counter |
| E2E tests | `e2e_playwright/st_number_input_test.py` | Ignore scenario; bump `NUMBER_INPUT_COUNT` |

**Do not modify:**

- `frontend/lib/src/WidgetStateManager.ts` (already handles `triggerRerun`)
- `lib/streamlit/runtime/state/common.py` (`validate_on_change_mode` / `OnChangeMode`)
- `lib/streamlit/elements/lib/policies.py`
- `NumberInput.tsx` (unless a test helper forces a `getProps` signature change; production JSX should stay as-is)
- `utils.ts` formatting/step helpers
- AppTest (`lib/streamlit/testing/`) — ignore is a frontend delivery concern; AppTest always "reruns"
- User-facing `lib/streamlit/.agents/skills/` (slider/text_input did not document this there)

---

## 5. Implementation steps (in order)

### Step 1 — Proto

In `NumberInput.proto`, after `query_param_key`:

```proto
  // If set, widget value is bound to this query parameter key
  optional string query_param_key = 25;

  // Set by on_change="ignore": do not schedule a rerun; buffer the value until
  // the next rerun. Bound widgets still update the URL when the value is
  // committed. Inside a form, this flag has no effect because the form batches
  // values until submit.
  bool ignore_rerun = 26;
  // Next: 27
```

Run from repo root:

```bash
make protobuf
```

Confirm generated Python (`NumberInput.ignore_rerun`) and TS (`ignoreRerun?: boolean`) exist. Commit generated files with the proto change.

### Step 2 — Backend API, validation, proto flag

`lib/streamlit/elements/widgets/number_input.py`:

1. Import `OnChangeMode` and `validate_on_change_mode` from `streamlit.runtime.state` (already imports `WidgetCallback`, `register_widget`, etc.).

2. Update **all six** signatures (5 overloads + implementation + `_number_input`) from:

   ```python
   on_change: WidgetCallback | None = None
   ```

   to:

   ```python
   on_change: WidgetCallback | OnChangeMode | None = "rerun"
   ```

3. Replace the `on_change : callable` docstring with the text_input-style bullets, listing number_input commit events (Enter, blur, `+/-`, arrow-key stepper). Add the ignore + query-param paragraph to `bind`.

4. At the start of `_number_input`, after `key = to_key(key)`:

   ```python
   validate_on_change_mode(on_change)

   on_change_callback: WidgetCallback | None = (
       on_change if callable(on_change) else None
   )

   check_widget_policies(
       self.dg,
       key,
       on_change_callback,
       default_value=value if value != "min" else None,
   )
   ```

5. After setting `query_param_key` (around the current bind block):

   ```python
   if isinstance(on_change, str) and on_change == "ignore":
       number_input_proto.ignore_rerun = True
   ```

   Use `isinstance(..., str) and ... == "ignore"` (not `on_change == "ignore"` alone) to match slider/text_input and avoid array-like truthiness issues.

6. Pass `on_change_handler=on_change_callback` into `register_widget` (not the raw `on_change`).

Do **not** add `on_change` to `compute_and_register_element_id`.

### Step 3 — Frontend widget-state write

In `frontend/lib/src/components/widgets/NumberInput/utils.ts`, update `updateWidgetMgrState`.

Today:

```ts
widgetMgr.setIntValue(element.id, vws.value, {
  formId: element.formId,
  fragmentId,
  fromUser: vws.fromUser,
})
```

Change both INT and FLOAT branches to:

```ts
widgetMgr.setIntValue(element.id, vws.value, {
  formId: element.formId,
  fragmentId,
  fromUser: vws.fromUser,
  // on_change="ignore" buffers the value without scheduling a rerun.
  // WidgetStateManager ignores triggerRerun inside forms (the form owns
  // commit timing).
  ...(element.ignoreRerun ? { triggerRerun: false } : {}),
})
```

(same spread on `setDoubleValue`).

That covers:

- `commitValue` (Enter, blur, stepper, clear)
- the extra in-form synchronous write in `commitValue`
- mount / `setValue` / form-clear writes from `useBasicWidgetState`

No `NumberInput.tsx` changes.

### Step 4 — Python unit tests

Add `NumberInputOnChangeModeTest` to `lib/tests/streamlit/elements/number_input_test.py`, modeled on `TextInputOnChangeModeTest`.

`StreamlitValueError` is already imported. Use `@parameterized.expand` (file is `DeltaGeneratorTestCase`-based).

Cases:

1. `test_on_change_mode_sets_ignore_rerun_proto_field` — `ignore` / `rerun` / `None` / `lambda: None` → proto `ignore_rerun` True/False.
2. `test_on_change_invalid_mode_raises_exception` — `on_change="invalid"`.
3. `test_on_change_non_string_value_raises_exception` (or `_unhashable_`) — `on_change=[]` with `# type: ignore[arg-type]`.
4. `test_on_change_ignore_allowed_inside_form` — `@patch("streamlit.runtime.Runtime.exists", MagicMock(return_value=True))`, `with st.form("form"): st.number_input(..., on_change="ignore")`, assert proto `ignore_rerun is True`. Queue index: form block is delta 0, widget is typically `get_delta_from_queue(1)` (match text_input).

Existing tests that pass `on_change=lambda: None` stay valid.

### Step 5 — Typing tests

Append to `lib/tests/streamlit/typing/number_input_types.py` (inside `if TYPE_CHECKING:`):

```python
assert_type(number_input("foo", on_change=None), float)
assert_type(number_input("foo", on_change="rerun"), float)
assert_type(number_input("foo", on_change="ignore"), float)
assert_type(number_input("foo", on_change=lambda: None), float)
assert_type(number_input("foo", value=5, on_change="ignore"), int)
assert_type(number_input("foo", min_value=1, on_change="ignore"), int)
assert_type(number_input("foo", value=None, on_change="ignore"), float | None)
```

Keep all assertions inside `TYPE_CHECKING`; do not use `def test_*` or `import streamlit as st`.

### Step 6 — Frontend unit tests

Add `describe("on_change='ignore' mode", ...)` at the end of `NumberInput.test.tsx`.

`getProps` currently does not accept extra `Props`. For the `sendRerunBackMsg` spy (text_input pattern), either:

- extend `getProps` with an optional second argument `Partial<Props>` (preferred; matches TextInput), or
- construct props inline in those tests.

Minimum cases (mirror text_input + number_input-specific steppers):

1. **INT + Enter:** `ignoreRerun: true` → `setIntValue` last call has `fromUser: true`, `triggerRerun: false`; `sendRerunBackMsg` not called. Clear the spy after mount (`fromUser: false` mount write).
2. **INT, ignoreRerun false:** `setIntValue` source object has **no** `triggerRerun` key.
3. **Form:** `ignoreRerun: true`, `formId: "testForm"` → still forwards `triggerRerun: false`.
4. **No keystroke commit:** type `"12"` without Enter/blur → `setIntValue` not called after mount clear.
5. **Step up:** click `stNumberInputStepUp` with `ignoreRerun: true` → `setIntValue`/`setDoubleValue` with `triggerRerun: false`; no rerun message.
6. **FLOAT + blur or Enter:** `getFloatProps({ ignoreRerun: true })` → `setDoubleValue` with `triggerRerun: false`.

Use `toHaveBeenLastCalledWith` (mount writes first). Existing blur tests show the source shape to extend:

```ts
{ formId: props.element.formId, fragmentId: undefined, fromUser: true, triggerRerun: false }
```

Optional but high-signal: clear button (`value` default omitted / `default` unset) commits `null` with `triggerRerun: false`. Not required if stepper + Enter are covered.

### Step 7 — E2E

**App** (`e2e_playwright/st_number_input.py`): number_input currently has no run counter. Add one plus an ignore widget **at the end** (avoids disturbing existing snapshots). Follow text_input (commit + bind) more than slider.

```python
if "runs" not in st.session_state:
    st.session_state.runs = 0
st.session_state.runs += 1
st.write("Runs:", st.session_state.runs)

ignore_number = st.number_input(
    "Ignore change number input",
    min_value=0,
    max_value=100,
    value=25,
    step=1,
    key="ignore_number",
    on_change="ignore",
    bind="query-params",
)
st.write("Ignore number value:", ignore_number)

if st.button("Apply ignore number", key="apply_ignore_number"):
    st.write("Applied ignore number value:", ignore_number)
```

Use an **int** widget (`step=1`, int `value`) so Python markdown is `25` not `25.0`, matching slider's exact-text asserts. Unique key `ignore_number` so existing bound-widget URL tests (`bound_int`, `bound_float`, `bound_minmax`) stay isolated.

**Tests** (`st_number_input_test.py`):

1. Bump `NUMBER_INPUT_COUNT` from **24 → 25**.
2. Add `test_number_input_on_change_ignore` mirroring `test_text_input_on_change_ignore`, plus a stepper commit:

   - Expect `Runs: 1` and `Ignore number value: 25`.
   - **Type without commit:** fill `"30"`; URL must **not** contain `ignore_number`; run count stays 1.
   - **Enter:** still `Runs: 1` (and not `Runs: 2`); input shows `30`; markdown still `25`; URL matches `[?&]ignore_number=30`.
   - Call `wait_for_app_run` after Enter as a "spurious rerun" sink (text_input pattern). **Do not** use `fill_number_input` — it always waits for a real rerun.
   - **Apply button:** markdown becomes `Ignore number value: 30` and `Applied ignore number value: 30`.
   - **Type-then-click:** fill `"40"`, click Apply (blur commits, then button reruns) → Python shows `40`.
   - **Stepper without rerun (number_input-specific):** click `stNumberInputStepUp` on the ignore widget; run count must not bump; URL updates; Python still stale until Apply.
   - **Reload:** bound value `40` (or last committed) restored from URL.

Keep this as **one aggregated test** (e2e is expensive). Prefer label/key locators: `get_number_input(app, "Ignore change number input")`, `get_element_by_key(app, "ignore_number")`.

If adding `Runs:` markdown at the end collides with any `get_by_text` (unlikely; existing tests use prefixed markdown), use `exact=True` like text_input's `Rerun counter`.

### Step 8 — Checks

From repo root, after protobuf + code:

```bash
uv run pytest lib/tests/streamlit/elements/number_input_test.py
# typing tests are mypy, not pytest:
make python-types
# or the targeted mypy path used in CI for lib/tests/streamlit/typing

# frontend
# from frontend/: yarn test lib/src/components/widgets/NumberInput/NumberInput.test.tsx

make check
```

E2E (after `make frontend-fast` if frontend changed):

```bash
make run-e2e-test e2e_playwright/st_number_input_test.py::test_number_input_on_change_ignore
```

Do not run the full Playwright file unless needed; snapshot tests should be unaffected if the new widget is appended.

---

## 6. Key decisions and trade-offs

### Int vs float (two WSM setters)

Number input is the first ignore-mode widget that writes **either** `intValue` or `doubleValue` depending on `element.dataType`. Slider uses `double_array_value`; text input uses `string_value`.

**Decision:** put the same `triggerRerun` spread on **both** `setIntValue` and `setDoubleValue` in `updateWidgetMgrState`. Do not add a third code path.

**Tests:** at least one INT (`setIntValue`) and one FLOAT (`setDoubleValue`) frontend unit test.

**Note:** backend `register_widget(..., value_type="double_value")` even for ints is **existing** behavior. Do not "fix" it in this PR.

Query-param binding already uses `valueType: "double_value"` for both; ignore mode does not change that. URL sync still runs because `fromUser: true`.

### Stepper `+/-` and arrow keys

Unlike text input, steppers **commit immediately** (no dirty-then-Enter). That is closer to slider.

**Decision:** no special-case. They already call `commitValue` → `updateWidgetMgrState`. Ignore mode automatically applies.

**Tests:** frontend step-up unit test + one E2E stepper click asserting no rerun / URL update.

Arrow keys share `increment`/`decrement`; covering the button is enough.

### Empty / `None` values

When `value=None`, clear commits `null` (`handleClear` → `commitValue({ value: null })`). Ignore mode buffers `null` the same as a number. `clearable` is already `value is None` on the backend.

Invalid/out-of-range input **never** calls `setValueWithSource` (`commitValue` returns `false`). Ignore vs rerun is irrelevant; keep current validation tests.

**Decision:** no extra backend serde changes. Optional frontend unit test for clear + `triggerRerun: false`; E2E can skip clear if Enter/stepper/blur are covered.

### Forms

WSM already ignores `triggerRerun` inside forms. Frontend still **forwards** `triggerRerun: false` (slider/text_input tests assert this). The in-form synchronous `updateWidgetMgrState` in `commitValue` will pick up the spread automatically.

Backend must pass only the callable (or `None`) to `check_widget_policies` so `"ignore"` inside a form does not raise.

Docstring: "Inside `st.form`, this has no effect" (text_input, not slider).

No new E2E form+ignore test (form already batches; text_input did not add one). Existing `test_number_input_in_form_submits_typed_value_on_single_enter` remains the form regression.

### Query-param bind

`maybeSyncValueToUrl` uses `fromUser`, so bound ignore widgets update the URL on every **user commit**, including steppers, without a rerun. Typing does not update the URL until commit.

**Decision:** bind the E2E ignore widget (`bind="query-params"`) like slider/text_input, and assert URL on Enter and stepper. Do not add a second unbound ignore widget (lost-on-refresh is spec text, expensive to e2e, not covered for slider/text_input).

Use a unique key so existing `bound_int` / `bound_float` / `bound_minmax` URL tests stay isolated.

### Default `None` → `"rerun"`

Match slider/text_input and the spec. Runtime: `None` still means rerun (`validate_on_change_mode` accepts it; proto flag stays false). Type-only evolution.

### Fragments

`fragmentId` is already threaded. `triggerRerun: false` skips `scheduleFlush`, so ignore also suppresses fragment reruns. Next rerun (full or fragment from another widget) includes the buffered value. Slider/text_input did not add fragment e2e for ignore; skip it.

### AppTest / session_state

No AppTest changes. AppTest injects widget state and reruns the script; it does not emulate frontend `triggerRerun`.

### Element identity

Do not hash `on_change` into the element ID. Users can flip ignore vs rerun with a stable `key` without resetting the value.

### Single frontend chokepoint vs per-handler flags

**Decision:** only `updateWidgetMgrState`. Adding `triggerRerun` in `commitValue` or each handler would miss form-sync writes and mount updates, and would diverge from slider/text_input.

---

## 7. Test strategy

### Python unit (`number_input_test.py`)

Mirror `TextInputOnChangeModeTest`:

| Test | Asserts |
| --- | --- |
| Parameterized modes | proto `ignore_rerun` True only for `"ignore"` |
| Invalid string | `StreamlitValueError` |
| Unhashable `[]` | `StreamlitValueError` (not `TypeError`) |
| `"ignore"` inside form | no `StreamlitInvalidFormCallbackError`; proto flag True |

No new serde tests. Callbacks still register only when `callable(on_change)`.

### Typing (`number_input_types.py`)

`on_change` of `None` / `"rerun"` / `"ignore"` / lambda; int and `None` value overloads still narrow.

### Frontend unit (`NumberInput.test.tsx`)

Mirror text_input ignore suite + INT/FLOAT + stepper:

| Test | Why |
| --- | --- |
| INT Enter + `triggerRerun: false` + no `sendRerunBackMsg` | Primary commit path |
| `ignoreRerun: false` omits `triggerRerun` | Default must not change |
| Form still forwards `triggerRerun: false` | Matches slider/text_input; WSM ignores it |
| No `set*Value` on keystroke | Commit-on-blur/Enter invariant |
| Step up + `triggerRerun: false` | Number-input-specific immediate commit |
| FLOAT `setDoubleValue` + `triggerRerun: false` | Second WSM setter |

Existing tests that assert `{ fromUser: true }` without `triggerRerun` stay valid (`ignoreRerun` defaults false in proto).

### E2E (`st_number_input.py` / `_test.py`)

One aggregated `test_number_input_on_change_ignore`:

1. No rerun on Enter commit; URL updates; Python stale.
2. Apply button delivers buffered value.
3. Type-then-click (blur then button).
4. Stepper commit without rerun (number_input-specific).
5. Reload restores bound URL value.

Update `NUMBER_INPUT_COUNT` to 25. Do not add a snapshot of the ignore widget unless visual change appears (none expected).

### What not to test

- WSM `triggerRerun` internals (already in `WidgetStateManager.test.ts`).
- AppTest ignore (wrong layer).
- Unbound lost-on-refresh.
- Fragment-scoped ignore.
- Form + ignore E2E (form already defers).
- Invalid-range + ignore (validation never writes).

### Suggested local commands

```bash
make protobuf
uv run pytest lib/tests/streamlit/elements/number_input_test.py -k on_change
make python-types
# frontend:
# yarn test lib/src/components/widgets/NumberInput/NumberInput.test.tsx
make check
make run-e2e-test e2e_playwright/st_number_input_test.py::test_number_input_on_change_ignore
```

---

## 8. Implementation checklist

1. Add `ignore_rerun = 26` to `NumberInput.proto`; `make protobuf`.
2. Backend: `OnChangeMode` types, default `"rerun"`, `validate_on_change_mode`, split callback, proto flag, docstring.
3. Frontend: `triggerRerun` spread in `utils.ts` `updateWidgetMgrState` for INT and FLOAT.
4. Python unit + typing tests.
5. Frontend unit tests (INT, FLOAT, stepper, form, no keystroke).
6. E2E app + aggregated ignore test; bump count.
7. `make check` and targeted e2e.

This should be a small, mechanical port of PR #16605 onto number_input, with extra coverage only where number_input differs: two numeric WSM setters and immediate-commit steppers.
