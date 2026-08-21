# Implementation plan: `on_change="ignore"` for `st.text_input`

Copy the merged `st.slider` pattern from PR [#14828](https://github.com/streamlit/streamlit/pull/14828) onto `st.text_input` only. Do not implement this for `st.text_area` or any other widget.

Shared plumbing already exists from the slider work. This change is a per-widget rollout: Python API + proto flag + one frontend commit-site.

---

## 1. Feature requirements (from spec)

Source: `specs/2026-04-14-on-change-modes/product-spec.md`.

### API

```python
on_change: WidgetCallback | Literal["rerun", "ignore"] | None = "rerun"
```

Shared types already live in `lib/streamlit/runtime/state/common.py` and are re-exported from `streamlit.runtime.state`:

- `OnChangeMode = Literal["rerun", "ignore"]`
- `validate_on_change_mode()`

| Value | Triggers rerun | Runs callback | Notes |
| --- | --- | --- | --- |
| `"rerun"` (new default) | Yes | No | Current behavior |
| `None` | Yes | No | Alias for `"rerun"` (backwards compatible) |
| `"ignore"` | No | No | Buffer value in the frontend |
| callable | Yes | Yes | Unchanged |

Runtime is not breaking: today's default is `None`, which already means "rerun". The default string changes to `"rerun"` for clarity, matching slider.

### Behavior when `on_change="ignore"`

1. User commits a text-input change (Enter, blur, or search-clear — **not** each keystroke outside a form).
2. Frontend visual state updates immediately.
3. Widget value is written into `WidgetStateManager` with `triggerRerun: false` (buffered; no `BackMsg` flush).
4. No script rerun. Python still sees the previous value via the return value / `st.session_state`.
5. The next rerun (button, other widget, `st.rerun()`, fragment timer, etc.) includes the buffered value in `ClientState.widget_states`. Python then sees the new value.
6. If `bind="query-params"`, the URL updates when the value is committed to `WidgetStateManager` (`fromUser: true`), even though there is no rerun — same as widgets inside a form. A reload or share uses the URL value. Unbound ignored values live in browser memory only and are lost on refresh.

### Out of scope

- `st.text_area` and every other widget (even though they share `text_widgets.py`).
- Changing text-input **commit timing** (still Enter / blur / search-clear outside forms; still keystroke-staging inside forms).
- `WidgetStateManager` / `OnChangeMode` / `validate_on_change_mode()` — already shipped with slider.
- AppTest coverage of no-rerun behavior (AppTest has no frontend; it always `.run()`s).
- Website docs beyond the public docstring.

---

## 2. Relevant existing patterns

### Architecture (widget value path)

User interaction → React widget → `WidgetStateManager.set*Value()` → optional `BackMsg` (`ClientState.widget_states`) → backend `SessionState` → script rerun.

`WidgetStateManager.onWidgetValueChanged()` already implements ignore-mode delivery:

- Inside a form (`isValidFormId`): batch into pending form state; **ignore** `triggerRerun`. The form owns commit timing.
- Outside a form: schedule a flush (rerun) only if `shouldTriggerRerun(update)` is true (`triggerRerun ?? fromUser`).
- `maybeSyncValueToUrl()` runs on `fromUser: true` **independently** of `triggerRerun`, including inside forms. That is why `bind="query-params"` updates the URL immediately for ignored changes.

No `WidgetStateManager.ts` changes are needed.

### Slider template (copy this)

Backend (`lib/streamlit/elements/widgets/slider.py`):

1. Type `on_change` as `WidgetCallback | OnChangeMode | None = "rerun"` on every overload, the public method, and `_slider`.
2. Call `validate_on_change_mode(on_change)` immediately after `to_key(key)`.
3. Split the callback **before** `check_widget_policies`:

   ```python
   on_change_callback: WidgetCallback | None = (
       on_change if callable(on_change) else None
   )
   check_widget_policies(self.dg, key, on_change_callback, ...)
   ```

   This is required. `check_callback_rules` treats any non-`None` `on_change` as a form-illegal callback. Passing the string `"ignore"` or `"rerun"` into a form would raise `StreamlitInvalidFormCallbackError`. After conversion, `"ignore"` / `"rerun"` / `None` become `None` and are legal in forms.

4. Pass `on_change_handler=on_change_callback` to `register_widget` (never the mode string).
5. Set the proto flag only for the ignore string:

   ```python
   if isinstance(on_change, str) and on_change == "ignore":
       slider_proto.ignore_rerun = True
   ```

6. Do **not** fold `on_change` into `compute_and_register_element_id`. Switching modes must not reset widget identity.

Proto (`proto/streamlit/proto/Slider.proto` field 20):

```protobuf
// Set by on_change="ignore": do not schedule a rerun; buffer the value until
// the next rerun. Bound widgets still update the URL immediately. Ignored
// inside a form, where the form owns commit timing.
bool ignore_rerun = 20;
```

Frontend (`Slider.tsx` `updateWidgetMgrState`):

```ts
const update: WidgetUpdate = {
  formId: element.formId,
  fragmentId,
  fromUser: vws.fromUser,
  // on_change="ignore" buffers the value without scheduling a rerun.
  // WidgetStateManager ignores triggerRerun inside forms (the form owns
  // commit timing).
  ...(element.ignoreRerun ? { triggerRerun: false } : {}),
}
```

When `ignoreRerun` is false, **omit** `triggerRerun` so it defaults to `fromUser`. Do not pass `triggerRerun: true`.

### Current `st.text_input` (what differs)

| Topic | Slider | Text input |
| --- | --- | --- |
| Module | `slider.py` | `text_widgets.py` (`text_input` / `_text_input` only) |
| Proto | `Slider.proto` | `TextInput.proto` (next field id **18**) |
| Frontend commit | Drag / keyboard on the thumb | Enter, blur, search-clear; in-form keystrokes via `useOnInputChange` |
| WSM setter | `setDoubleArrayValue` | `setStringValue` |
| Extra gates | min/max/step | `max_chars`, client `validate` regex, `type` (incl. password bind ban) |
| Forms | Form batches slider moves | `useOnInputChange` already stages every keystroke into WSM without rerun (`#7101`) |
| Query params | Bound on each committed move | Bound on each WSM write (`fromUser: true`); password cannot bind |
| Identity whitelist | `{min_value, max_value, step}` | `{max_chars, validate}` |
| Default `on_change` | `"rerun"` | `None` (change to `"rerun"`) |

Text-input commit path today (`frontend/lib/src/components/widgets/TextInput/TextInput.tsx`):

- **Outside a form:** typing only updates `uiValue` + `dirty`. `setStringValue` runs on successful `tryCommitOutsideForm()` (Enter / blur) or `handleClear()` (search ×). Invalid `validate` values do not commit.
- **Inside a form:** `useOnInputChange` calls `setValueWithSource` on every allowed keystroke. Blur/Enter without submit still stages. Form submit uses a registered validator; `triggerRerun` is ignored anyway.
- **Clicking another widget (e.g. Apply):** the input blurs first, so a dirty outside-form value is committed before the click's rerun. Ignored commits therefore still ride along with the button rerun even if the user never pressed Enter.

All of those user-driven writes go through module-level `updateWidgetMgrState` → `widgetMgr.setStringValue(...)`, except the form-submit validator, which calls `setStringValue` directly (form-only; leave it alone).

`useOnInputChange` must **not** start committing on every keystroke outside forms for ignore mode. That would change commit semantics and send mid-typing values on the next rerun.

---

## 3. Files to create or modify

No new source files. Do not commit generated protobufs (gitignored: `lib/streamlit/proto/*_pb2.py*`, `frontend/protobuf/proto.js`, `frontend/protobuf/proto.d.ts`).

### Modify — backend

| File | Change |
| --- | --- |
| `lib/streamlit/elements/widgets/text_widgets.py` | `text_input` only: types, default, validation, callback split, `ignore_rerun` proto, docstring. Leave `text_area` untouched. |

### Modify — proto

| File | Change |
| --- | --- |
| `proto/streamlit/proto/TextInput.proto` | Add `bool ignore_rerun = 18;` with the slider comment. Add `// Next: 19`. |

Then run `make protobuf` so local generated bindings expose `ignore_rerun` / `ignoreRerun`.

### Modify — frontend

| File | Change |
| --- | --- |
| `frontend/lib/src/components/widgets/TextInput/TextInput.tsx` | In `updateWidgetMgrState`, spread `{ triggerRerun: false }` when `element.ignoreRerun`. |

Do **not** modify:

- `frontend/lib/src/WidgetStateManager.ts` (already handles `triggerRerun`)
- `frontend/lib/src/hooks/useOnInputChange.ts` (keep commit-on-Enter/blur)
- `frontend/lib/src/hooks/useBasicWidgetState.ts`
- `ElementNodeRenderer` (TextInput is already wired)

### Modify — tests

| File | Change |
| --- | --- |
| `lib/tests/streamlit/elements/text_input_test.py` | Add `TextInputOnChangeModeTest` mirroring `SliderOnChangeModeTest`. |
| `lib/tests/streamlit/typing/text_input_types.py` | Assert `on_change="rerun"` / `"ignore"` for `str` and `str \| None` returns. |
| `frontend/lib/src/components/widgets/TextInput/TextInput.test.tsx` | Add `describe("on_change='ignore' mode", ...)` mirroring slider. |
| `e2e_playwright/st_text_input.py` | Add ignore-mode input + Apply button + `bind="query-params"`. |
| `e2e_playwright/st_text_input_test.py` | Add `test_text_input_on_change_ignore`; bump `TEXT_INPUT_ELEMENTS` (currently 33 → 34). |

### Do not touch (already done / other widgets)

- `lib/streamlit/runtime/state/common.py`
- `lib/streamlit/runtime/state/__init__.py`
- `lib/streamlit/elements/widgets/slider.py`
- `st.text_area` overloads / `_text_area` / `TextArea.proto`
- `lib/streamlit/testing/v1/*` (AppTest)

---

## 4. Implementation steps (in order)

### Step 1 — Proto

In `proto/streamlit/proto/TextInput.proto`, after `validate_message` (field 17):

```protobuf
  // Set by on_change="ignore": do not schedule a rerun; buffer the value until
  // the next rerun. Bound widgets still update the URL immediately. Ignored
  // inside a form, where the form owns commit timing.
  bool ignore_rerun = 18;
  // Next: 19
```

Run from repo root:

```bash
make protobuf
```

Confirm Python `TextInput.ignore_rerun` and TS `TextInputProto.ignoreRerun` exist locally.

### Step 2 — Backend API (`text_widgets.py`)

Imports: add `OnChangeMode` and `validate_on_change_mode` to the existing `streamlit.runtime.state` import.

On **both** `@overload`s, the public `text_input` implementation, and `_text_input`:

```python
on_change: WidgetCallback | OnChangeMode | None = "rerun",
```

In `_text_input`, immediately after `key = to_key(key)` (and after the existing `type` validation is also fine — match slider by validating mode early):

```python
validate_on_change_mode(on_change)

on_change_callback: WidgetCallback | None = (
    on_change if callable(on_change) else None
)

check_widget_policies(
    self.dg,
    key,
    on_change_callback,  # not the raw on_change
    default_value=None if value == "" else value,
)
```

After query-param binding is applied, before `register_widget`:

```python
if isinstance(on_change, str) and on_change == "ignore":
    text_input_proto.ignore_rerun = True
```

`isinstance(..., str)` avoids ambiguous-truth errors from array-like values; `validate_on_change_mode` already uses the same guard.

Pass `on_change_handler=on_change_callback` into `register_widget`.

Do not add `on_change` to `compute_and_register_element_id` kwargs.

### Step 3 — Docstring

Replace the current `on_change : callable` blurb with the slider wording, adapted to "text input" / "user changes the text". Include the four bullets: `"rerun"`, `"ignore"`, callable, `None`.

In the `bind` section, add the slider paragraph:

> When ``on_change="ignore"``, text input interactions still update the URL immediately, the same as widgets inside a form. Python receives the new value on the next rerun. A page load or share uses the updated URL value.

Keep the existing password-bind prohibition. "Interactions" here means **commits** (Enter / blur / search-clear), not each keystroke outside a form — see §5.

Do not add a new Examples block; slider did not.

### Step 4 — Frontend (`TextInput.tsx`)

Change only `updateWidgetMgrState`:

```ts
function updateWidgetMgrState(
  element: TextInputProto,
  widgetMgr: WidgetStateManager,
  vws: ValueWithSource<string | null>,
  fragmentId: string | undefined
): void {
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

This single site covers:

- Enter / blur commits (`tryCommitOutsideForm` → `commitWidgetValue` → `setValueWithSource`)
- Search clear (`handleClear` → `setValueWithSource`)
- In-form keystroke staging (`useOnInputChange` → `setValueWithSource`)
- Form-clear reset (`useBasicWidgetState` → `updateWidgetMgrState`)

Leave `formSubmitValidatorRef` as-is. It calls `setStringValue` directly inside a form, where `triggerRerun` is ignored.

### Step 5 — Tests (see §6)

Implement Python unit tests, typing tests, frontend unit tests, and one e2e scenario matching slider.

### Step 6 — Validate

```bash
uv run pytest lib/tests/streamlit/elements/text_input_test.py
# typing tests are mypy-only; covered by make python-types / make check
cd frontend && yarn test lib/src/components/widgets/TextInput/TextInput.test.tsx
make protobuf   # if proto changed since last generate
make frontend-fast   # required before e2e if frontend changed
make run-e2e-test st_text_input_test.py
# or: make run-e2e-test e2e_playwright/st_text_input_test.py::test_text_input_on_change_ignore
make check
```

Do not run `uv run pytest` against `e2e_playwright/` (blocked); use `make run-e2e-test`.

---

## 5. Key decisions and trade-offs

### Keep commit-on-Enter/blur (do not copy form keystroke staging)

Slider commits on every value change. Text input already delays commits outside forms so typing does not rerun the app (`#7101` / `useOnInputChange`).

`on_change="ignore"` only suppresses the **rerun after a commit**. It must not start writing to WSM on every keystroke outside a form.

| Event | Default (`"rerun"`) | `"ignore"` |
| --- | --- | --- |
| Keystroke outside form | UI only (`dirty`) | Same |
| Enter / blur (valid) | WSM + rerun | WSM, `triggerRerun: false`, no rerun |
| Enter / blur (invalid `validate`) | No WSM write, error UI | Same |
| Search clear | WSM + rerun | WSM, no rerun |
| Keystroke inside form | WSM, no rerun | Same (`triggerRerun: false` is ignored) |
| Apply / other widget click | Blur commits, then that widget reruns | Blur buffers, then the other widget's rerun delivers the value |

**Rejected alternative:** also stage keystrokes to WSM whenever `ignoreRerun` (or whenever bound), so the URL tracks each character like a form. That would (1) diverge from slider's "don't change interaction→commit mapping", (2) send incomplete strings on the next rerun even without Enter/blur, (3) fight `max_chars` / `validate` UX. Button clicks already blur-commit, so the common "type then Apply" flow still works.

Spec phrase "URL updates immediately (same as widgets inside a form)" means: URL sync is **not gated on rerun**, matching `maybeSyncValueToUrl`. For text input, "immediately" is **at commit time**, which is already when default-mode text input updates the URL.

### Forms

`"ignore"` inside a form is allowed and effectively a no-op for delivery: the form already buffers until submit. After the callback split, it must not raise `StreamlitInvalidFormCallbackError`. Still set `ignore_rerun` on the proto and still pass `triggerRerun: false` (slider's frontend test asserts this even inside a form).

### `bind="query-params"`

No extra code. URL sync is already independent of `triggerRerun`. Password + bind remains forbidden. Do not bind the e2e ignore widget as `type="password"`.

Empty string is a valid, clearable text-input value (`clearable=True` already). Clearing an ignored bound input should drop the query param, same as today's search-clear test.

### Validation, `max_chars`, types, fragments

- `validate`: keep the existing commit gate. Invalid values are not buffered and do not hit the URL.
- `max_chars`: still enforced in `useOnInputChange` before `dirty`/UI update.
- `type` / `icon` / `autocomplete`: unrelated; ignore mode is orthogonal.
- Fragments: `fragmentId` is already threaded. `triggerRerun: false` skips `scheduleFlush(fragmentId)`. The next fragment or full rerun still sends **all** widget states, including the buffer. No extra fragment code. Slider did not add an ignore+fragment e2e; don't require one.

### Identity and defaults

- Do not put `on_change` / `ignore_rerun` in the element ID. Mode changes must not reset the value.
- Proto default `false` means `"rerun"` / `None` / callable send no flag. Only `"ignore"` sets it.
- Default parameter `"rerun"` is a signature/docs change only.

### `text_area`

Same file, same commit model, **out of scope**. Do not change overloads, `_text_area`, or `TextArea.proto`.

---

## 6. Test strategy (mirror slider, plus text-input commit paths)

### Python unit tests — `lib/tests/streamlit/elements/text_input_test.py`

Add a class matching `SliderOnChangeModeTest` (existing file is `DeltaGeneratorTestCase` + `parameterized.expand`; follow that, not new pytest-style functions):

```python
class TextInputOnChangeModeTest(DeltaGeneratorTestCase):
    """Test on_change mode functionality (rerun, ignore, callable)."""

    @parameterized.expand(
        [
            ("ignore", "ignore", True),
            ("rerun", "rerun", False),
            ("none", None, False),
            ("callback", lambda: None, False),
        ]
    )
    def test_on_change_mode_sets_ignore_rerun_proto_field(...):
        st.text_input("the label", on_change=on_change)
        c = self.get_delta_from_queue().new_element.text_input
        assert c.ignore_rerun is expected_ignore_rerun

    def test_on_change_invalid_mode_raises_exception(self):
        # StreamlitValueError; message contains on_change, 'rerun', 'ignore', callback

    def test_on_change_unhashable_value_raises_exception(self):
        # on_change=[] must raise StreamlitValueError, not TypeError
```

Optional but high-value (text-input/form-specific; slider omitted this):

- `on_change="ignore"` inside `st.form` does not raise `StreamlitInvalidFormCallbackError`.
- Omit `on_change` entirely → `ignore_rerun is False`.

Do **not** add AppTest no-rerun tests. AppTest `.input(...).run()` always reruns. Slider only uses AppTest for callable `on_change` (`test_slider_on_change_callback_is_invoked`); text_input already covers callbacks in e2e (`test_calls_callback_on_change`).

### Typing tests — `lib/tests/streamlit/typing/text_input_types.py`

Inside `if TYPE_CHECKING:`, next to the existing callback assertions:

```python
assert_type(text_input("Enter text", on_change="rerun"), str)
assert_type(text_input("Enter text", on_change="ignore"), str)
assert_type(text_input("Enter text", value=None, on_change="ignore"), str | None)
```

Keep existing `on_change=None` and callable cases.

### Frontend unit tests — `TextInput.test.tsx`

Add `describe("on_change='ignore' mode", ...)` modeled on `Slider.test.tsx` (~lines 732–797). Interact via the **text-input** commit path (type + Tab/blur or `{Enter}`), not slider arrows.

Minimum (slider parity):

1. `ignoreRerun: true` → last `setStringValue` includes `triggerRerun: false` (and `fromUser: true`).
2. `ignoreRerun: false` → `setStringValue` source object has **no** `triggerRerun` key.
3. `ignoreRerun: true` + `formId: "testForm"` → still forwards `triggerRerun: false` (WSM ignores it; assert the widget still passes it).

Recommended extras (text-input-specific; cheap):

4. Typing without Enter/blur does **not** call `setStringValue` again when `ignoreRerun: true` (same as default — anti-regression that ignore mode did not start per-keystroke commits).
5. Search clear with `ignoreRerun: true` + `type: SEARCH` passes `triggerRerun: false`.
6. Invalid `validateRegex` + `ignoreRerun: true` still blocks blur commit (no extra `setStringValue`).

`getProps({ ignoreRerun: true })` already merges into `TextInputProto.create(...)`.

Spy `setStringValue` after render and `mockClear()` if mount-time `fromUser: false` registration confuses call counts (existing tests already do this).

### E2E — `st_text_input.py` / `st_text_input_test.py`

Append to the app (after the setValue one-shot block), mirroring `st_slider.py` lines 390–403:

```python
ignore_text = st.text_input(
    "Ignore change text input",
    value="hello",
    key="ignore_text",
    on_change="ignore",
    bind="query-params",
)
st.write("Ignore text value:", ignore_text)

if st.button("Apply ignore text", key="apply_ignore_text"):
    st.write("Applied ignore text value:", ignore_text)
```

Use a unique label/key so locators stay stable. Reuse the existing page-level `Rerun counter:` (`st.session_state.rerun_counter`) instead of adding a second run counter.

Bump `TEXT_INPUT_ELEMENTS` from 33 to 34. Snapshot tests target widgets by label, so appending one input should not invalidate existing screenshots.

`test_text_input_on_change_ignore` should follow `test_slider_on_change_ignore`:

1. `expect` `Rerun counter: 1` and `Ignore text value: hello`.
2. Fill a new value (e.g. `world`) and **press Enter** (commit without relying on a later blur). Mix `fill` here; the suite already uses `type` elsewhere.
3. `wait_for_app_run(app)` so a buggy rerun would be observed.
4. Still `Rerun counter: 1`; `Rerun counter: 2` is not visible.
5. Input shows `world`; markdown still `Ignore text value: hello`.
6. URL matches `[?&]ignore_text=world`.
7. Click `Apply ignore text`; `wait_for_app_run`.
8. Markdown shows `Ignore text value: world` and `Applied ignore text value: world`.
9. `app.reload()` + `wait_for_app_loaded`; bound value survives (`world` in input and markdown).

Optional extra assertion in the same test (not a second e2e): before Enter, after `fill` only, URL still has `ignore_text=hello` (or the default param omitted if equal to default — here default is `hello`, so the param may be absent until the committed value differs). After Enter, URL updates **without** the rerun counter changing.

Do not add a dedicated form or fragment e2e for ignore; slider did not, and forms already have extensive text-input coverage.

### What not to test

- Exhaustive matrices of `type` × ignore, `max_chars` × ignore, icon/autocomplete.
- AppTest simulating ignore (no frontend buffer).
- `WidgetStateManager.test.ts` (already covers `triggerRerun`).

---

## 7. Implementation checklist

- [ ] `TextInput.proto`: `ignore_rerun = 18`; `make protobuf`
- [ ] `text_widgets.py`: types/default, `validate_on_change_mode`, callback split, proto flag, docstring (`text_input` only)
- [ ] `TextInput.tsx`: `triggerRerun: false` when `ignoreRerun`
- [ ] Python `TextInputOnChangeModeTest`
- [ ] Typing tests for `"rerun"` / `"ignore"`
- [ ] Frontend ignore-mode `setStringValue` tests
- [ ] E2E app widget + `test_text_input_on_change_ignore` + `TEXT_INPUT_ELEMENTS = 34`
- [ ] Targeted pytest / vitest / `make run-e2e-test` / `make check`
- [ ] No `text_area`, no `WidgetStateManager`, no generated proto commits
