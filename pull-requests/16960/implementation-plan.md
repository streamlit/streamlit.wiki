# Implementation plan: `on_change="ignore"` for `st.checkbox` and `st.toggle`

This PR is one step in the per-widget-family rollout of
[`specs/2026-04-14-on-change-modes/product-spec.md`](../specs/2026-04-14-on-change-modes/product-spec.md)
and GitHub issue [#5827](https://github.com/streamlit/streamlit/issues/5827)
("[Coming soon] Don't rerun on widget interaction", already assigned).

**This PR's scope: `st.checkbox` and `st.toggle` only.** They share one proto
(`Checkbox.proto`), one Python helper (`CheckboxMixin._checkbox` in
`lib/streamlit/elements/widgets/checkbox.py`), and one frontend component
(`frontend/lib/src/components/widgets/Checkbox/`).

Gold-standard pattern: the most recently shipped widget, `st.radio` (#16951).
Copy that pattern; do not invent a checkbox-specific protocol.

---

## 1. Feature requirements (checkbox / toggle)

From the product spec, applied to this family:

| `on_change` value | Triggers rerun | Executes callback | Notes |
| --- | --- | --- | --- |
| `"rerun"` (new default) | Yes | No | Same runtime behavior as today's default |
| `None` | Yes | No | Alias for `"rerun"` (backwards compat; do not document as preferred) |
| `"ignore"` | No | No | UI updates; value buffered in the frontend until the next rerun |
| callable | Yes | Yes | Unchanged |

When `on_change="ignore"`:

1. Clicking the checkbox or toggle updates the **frontend visual state immediately**.
2. `WidgetStateManager.setBoolValue` stores the new `bool_value` in frontend widget state.
3. **No rerun** is scheduled (`triggerRerun: false`).
4. **Python still sees the previous value** (return value and `st.session_state`) until some other interaction triggers a rerun (for example an Apply button). On that next rerun the buffered bool is flushed in `BackMsg.WidgetStates`.
5. If `bind="query-params"`, the **URL updates immediately** on click — the same as widgets inside a form. Python still does not receive the value until the next rerun. Reload / share uses the updated URL.
6. Unbound ignored values live only in browser memory and are lost on refresh. Bound values survive via the URL.
7. Inside `st.form`, `ignore_rerun` has **no effect**: the form already owns commit timing. `"ignore"` must still be **accepted** (not raise).

API type change (spec):

```python
# Current
on_change: WidgetCallback | None = None

# Proposed
on_change: WidgetCallback | OnChangeMode | None = "rerun"
```

`OnChangeMode` is already `Literal["rerun", "ignore"]` in
`lib/streamlit/runtime/state/common.py`.

Today `_checkbox` calls `validate_on_change_mode(on_change, supported_modes=())`,
which **rejects** both `"ignore"` and `"rerun"` with `StreamlitAPIException`
(`unsupported-on-change-mode`). This PR enables both modes.

---

## 2. Relevant existing patterns (copy these)

### Radio (gold standard)

| Layer | File | What to copy |
| --- | --- | --- |
| Proto | `proto/streamlit/proto/Radio.proto` | `bool ignore_rerun` + comment |
| Backend | `lib/streamlit/elements/widgets/radio.py` | `OnChangeMode` type, default `"rerun"`, `validate_on_change_mode(..., supported_modes=("rerun", "ignore"))`, keep original `on_change` vs callback, set proto flag, docstring |
| Frontend | `frontend/lib/src/components/widgets/Radio/Radio.tsx` | `...(element.ignoreRerun ? { triggerRerun: false } : {})` |
| FE tests | `frontend/lib/src/components/widgets/Radio/Radio.test.tsx` | `describe("on_change='ignore' mode")` |
| Python tests | `lib/tests/streamlit/elements/radio_test.py` | `RadioOnChangeModeTest` |
| Typing | `lib/tests/streamlit/typing/radio_types.py` | `on_change="ignore"` / `"rerun"` / `None` / callable |
| E2E | `e2e_playwright/st_radio.py` + `st_radio_test.py` | `test_radio_on_change_ignore` |

Selectbox / slider / number_input / text_input / multiselect / select_slider use the **same** proto flag + `triggerRerun: false` spread. Do not diverge.

### Exact radio snippets to copy

**Proto comment + field** (`Radio.proto`; Checkbox uses field **13**, next **14**):

```protobuf
  // Set by on_change="ignore": do not schedule a rerun; buffer the value until
  // the next rerun. Bound widgets still update the URL when the value is
  // committed. Inside a form, this flag has no effect because the form batches
  // values until submit.
  bool ignore_rerun = 15;
  // Next: 16
```

**Backend validation + proto flag** (`radio.py` `_radio`):

```python
on_change_callback = validate_on_change_mode(
    on_change,
    supported_modes=("rerun", "ignore"),
)

check_widget_policies(
    self.dg,
    key,
    on_change_callback,
    ...
)

if isinstance(on_change, str) and on_change == "ignore":
    radio_proto.ignore_rerun = True

widget_state = register_widget(
    ...,
    on_change_handler=on_change_callback,
    ...
)
```

**Critical pitfall:** today's `_checkbox` overwrites `on_change` with the
validated callback:

```python
on_change = validate_on_change_mode(
    on_change,
    supported_modes=(),
)
```

That **drops** the `"ignore"` string, so the proto flag can never be set.
Follow radio: keep the original `on_change` and use `on_change_callback` for
`check_widget_policies` and `register_widget`.

**Frontend** (`Radio.tsx` `updateWidgetMgrState`):

```typescript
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

Checkbox uses `widgetMgr.setBoolValue` instead of `setStringValue`. Same spread.

**Do not pass `triggerRerun: false` when `ignoreRerun` is false.** Omit the
key so existing tests that assert the exact `setBoolValue` args keep passing.

### WidgetStateManager — no changes expected

`frontend/lib/src/WidgetStateManager.ts` already implements the buffering and
URL-sync behavior. Do **not** change it unless a checkbox-specific gap appears
(none found).

Relevant pieces:

- `Source.triggerRerun?: boolean` — widgets with `on_change="ignore"` pass
  `false` to buffer without rerunning. Ignored inside a form (form owns commit
  timing). Defaults to `fromUser` when omitted (`shouldTriggerRerun`).
- `setBoolValue` (line ~634) writes `boolValue`, then calls
  `onWidgetValueChanged(update)` and `maybeSyncValueToUrl(...)`.
- `onWidgetValueChanged`: if the widget is in a form →
  `syncFormsWithPendingChanges()`; else if `shouldTriggerRerun(update)` →
  `scheduleFlush`. `triggerRerun: false` therefore buffers without
  `sendRerunBackMsg`.
- `maybeSyncValueToUrl`: user changes (`fromUser: true`) update the URL **even
  when `triggerRerun` is false and even inside a form**. Programmatic writes
  do not. That is why bind + ignore updates the URL immediately while Python
  stays stale.

`useBasicWidgetState` does not need changes; it already calls
`updateWidgetMgrState`.

---

## 3. Why checkbox + toggle together

- One proto (`Checkbox` with `StyleType.DEFAULT` vs `TOGGLE`).
- One Python entry point: `checkbox()` and `toggle()` both call `_checkbox`.
- One React component: `Checkbox.tsx` branches on `element.type`.
- Shipping them in separate PRs would duplicate proto/frontend/test work for
  no isolation benefit.
- Do **not** include remaining widgets (text_area, date_input, time_input,
  file_uploader, color_picker, camera_input, audio_input, data_editor,
  feedback, pills, segmented_control).

---

## 4. Key decisions and trade-offs

| Decision | Choice | Why |
| --- | --- | --- |
| Default `"rerun"` vs `None` | Default `"rerun"`; keep `None` as alias | Spec + radio. Runtime-compatible: both mean "rerun, no callback". Type signature evolves; no breaking runtime change. |
| `ignore_rerun` not in element id | Do **not** pass `on_change` / `ignore_rerun` into `compute_and_register_element_id` | `utils.py` already documents that `on_change` must not be part of the id. Checkbox already uses `key_as_main_identity=True` and does not include `on_change` in kwargs. Changing `"rerun"` → `"ignore"` must not remount the widget. |
| Forms | Accept `"ignore"`; flag is a no-op at runtime | Spec + radio. Form path in `onWidgetValueChanged` never consults `triggerRerun`. Python must not raise. |
| bind=query-params | URL updates immediately; Python stale until next rerun | Already implemented in `maybeSyncValueToUrl` (driven by `fromUser`, not `triggerRerun`). Frontend only needs to pass `triggerRerun: false`. |
| Python stale until next rerun | Expected, not a bug | Feature is for batching. Document in both `checkbox` and `toggle` docstrings. |
| Proto field number | `ignore_rerun = 13` | `query_param_key = 11`, `wrap = 12`. Next unused is 13. After the change: `// Next: 14`. |
| Generated protobuf | Commit `make protobuf` output | Wiki + radio PR. Includes Python `*_pb2.py*` and `frontend/protobuf/proto.js` + `proto.d.ts`. |
| WidgetStateManager | No change | `setBoolValue` already honors `triggerRerun` and URL sync. |

---

## 5. Files to create or modify

### Modify

| File | Change |
| --- | --- |
| `proto/streamlit/proto/Checkbox.proto` | Add `bool ignore_rerun = 13` + radio-style comment + `// Next: 14` |
| `lib/streamlit/elements/widgets/checkbox.py` | Types, default, validation, proto flag, docstrings for **both** `checkbox` and `toggle` |
| `frontend/lib/src/components/widgets/Checkbox/Checkbox.tsx` | Pass `triggerRerun: false` when `element.ignoreRerun` in `updateWidgetMgrState` |
| `frontend/lib/src/components/widgets/Checkbox/Checkbox.test.tsx` | Add `on_change='ignore'` describe block (copy radio; use `setBoolValue`) |
| `lib/tests/streamlit/elements/checkbox_test.py` | Add `CheckboxOnChangeModeTest` covering checkbox **and** toggle |
| `lib/tests/streamlit/typing/checkbox_types.py` | `on_change="ignore"` / `"rerun"` / `None` / callable for both APIs |
| `e2e_playwright/st_checkbox.py` | Ignore-mode checkbox + run counter + bind + Apply button |
| `e2e_playwright/st_checkbox_test.py` | `test_checkbox_on_change_ignore`; bump `CHECKBOX_ELEMENTS` (24 → 25) |
| `e2e_playwright/st_toggle.py` | Parallel ignore-mode toggle + run counter + bind + Apply |
| `e2e_playwright/st_toggle_test.py` | `test_toggle_on_change_ignore`; bump `TOGGLE_ELEMENTS` (23 → 24) |

### Generated by `make protobuf` (commit these; do not hand-edit)

| File |
| --- |
| `lib/streamlit/proto/Checkbox_pb2.py` |
| `lib/streamlit/proto/Checkbox_pb2.pyi` |
| `frontend/protobuf/proto.js` |
| `frontend/protobuf/proto.d.ts` |

### Do not modify (unless a gap is found)

- `frontend/lib/src/WidgetStateManager.ts`
- `frontend/lib/src/hooks/useBasicWidgetState.ts`
- `lib/streamlit/runtime/state/common.py` (`OnChangeMode`, `validate_on_change_mode`)
- `lib/streamlit/elements/lib/utils.py` (`compute_and_register_element_id`)
- `proto/streamlit/proto/Element.proto` (Checkbox is already a `oneof` member)
- `frontend/lib/src/components/core/Block/ElementNodeRenderer.tsx`
- `e2e_playwright/shared/app_utils.py` (`click_checkbox`, `click_toggle`, `get_checkbox`, `get_toggle` already work)
- Any other widget family

### Optional / not required

- `lib/streamlit/.agents/skills/developing-with-streamlit/references/performance.md` already documents `on_change="ignore"` with a slider example. No checkbox-specific skill update is required for this rollout PR.
- Architecture skill files already describe ignore-mode widgets generically.

---

## 6. Implementation steps (in order)

Follow `wiki/new-feature-guide.md`.

### Step 1 — Proto

In `proto/streamlit/proto/Checkbox.proto`, after `optional bool wrap = 12;`, add:

```protobuf
  // Set by on_change="ignore": do not schedule a rerun; buffer the value until
  // the next rerun. Bound widgets still update the URL when the value is
  // committed. Inside a form, this flag has no effect because the form batches
  // values until submit.
  bool ignore_rerun = 13;
  // Next: 14
```

### Step 2 — Compile protos

```bash
make protobuf
```

This regenerates Python (`lib/streamlit/proto/Checkbox_pb2.py*`) and frontend
(`frontend/protobuf/proto.js`, `frontend/protobuf/proto.d.ts`). The TS field
name is `ignoreRerun`. **Commit the generated files.**

### Step 3 — Backend (`checkbox.py`)

1. Import `OnChangeMode` from `streamlit.runtime.state` (already imported:
   `BindOption`, `PersistStateOption`, `WidgetCallback`, `validate_on_change_mode`).

2. Change the `on_change` type and default on **all three** methods:
   `checkbox`, `toggle`, and `_checkbox`:

   ```python
   on_change: WidgetCallback | OnChangeMode | None = "rerun",
   ```

3. In `_checkbox`, replace the current validation with radio's pattern:

   ```python
   key = to_key(key)
   on_change_callback = validate_on_change_mode(
       on_change,
       supported_modes=("rerun", "ignore"),
   )

   check_widget_policies(
       self.dg,
       key,
       on_change_callback,
       default_value=None if value is False else value,
   )
   ```

4. After query-param binding is set, before `register_widget`:

   ```python
   if isinstance(on_change, str) and on_change == "ignore":
       checkbox_proto.ignore_rerun = True
   ```

5. Pass `on_change_handler=on_change_callback` to `register_widget` (not the
   original `on_change`).

6. Do **not** add `on_change` to `compute_and_register_element_id` kwargs.

### Step 4 — Docstrings (`checkbox` and `toggle`)

Replace the current one-liner (`on_change : callable` / "An optional callback...")
with radio's `on_change` block, adapted for clicking the control.

Copy this structure from `radio.py` (lines ~300–322). For checkbox:

```text
on_change : callable, "rerun", "ignore", or None
    How the checkbox should respond to value changes. This controls
    whether or not Streamlit reruns the app when the user interacts
    with the checkbox. ``on_change`` can be one of the following:

    - ``"rerun"`` (default): Streamlit will rerun the app when the
      user clicks the checkbox.

    - ``"ignore"``: Streamlit will not rerun the app when the user
      clicks the checkbox. The checkbox still updates in the UI.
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

For `toggle`, the same text with "toggle" / "clicks the toggle".

Also add radio's **bind** paragraph at the end of each `bind` docstring
(checkbox currently has no ignore+bind note). Adapt the commit phrase:

```text
When ``on_change="ignore"``, the URL is updated as soon as the
user clicks the checkbox. As with widgets inside a form, the URL can
show a value that Python hasn't received yet. Python receives
the new value on the next rerun, so a page load or share uses
the updated URL value.
```

(`toggle`: "clicks the toggle".)

Radio's interaction examples (arrow keys, confirming with Enter) do **not**
apply. Checkbox/toggle commit on click (and Space, which the frontend already
treats as the same `onChange`).

### Step 5 — Frontend (`Checkbox.tsx`)

In `updateWidgetMgrState` only:

```typescript
function updateWidgetMgrState(
  element: CheckboxProto,
  widgetMgr: WidgetStateManager,
  vws: ValueWithSource<boolean>,
  fragmentId: string | undefined
): void {
  widgetMgr.setBoolValue(element.id, vws.value, {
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

This covers both DEFAULT checkbox and TOGGLE: they share this function.

### Step 6 — Python unit tests

Add `from typing import Any` to `checkbox_test.py` if needed.

Add a class at the end, modeled on `RadioOnChangeModeTest`. Parameterize over
**both** `st.checkbox` and `st.toggle` so both public APIs set the same proto
field.

```python
class CheckboxOnChangeModeTest(DeltaGeneratorTestCase):
    """Test on_change mode functionality (rerun, ignore, callable)."""

    @parameterized.expand(
        [
            ("checkbox_ignore", st.checkbox, "ignore", True),
            ("checkbox_rerun", st.checkbox, "rerun", False),
            ("checkbox_none", st.checkbox, None, False),
            ("checkbox_callback", st.checkbox, lambda: None, False),
            ("toggle_ignore", st.toggle, "ignore", True),
            ("toggle_rerun", st.toggle, "rerun", False),
            ("toggle_none", st.toggle, None, False),
            ("toggle_callback", st.toggle, lambda: None, False),
        ]
    )
    def test_on_change_mode_sets_ignore_rerun_proto_field(
        self, _name: str, command, on_change: Any, expected_ignore_rerun: bool
    ) -> None:
        command("the label", on_change=on_change)
        c = self.get_delta_from_queue().new_element.checkbox
        assert c.ignore_rerun is expected_ignore_rerun
```

Also (for **both** checkbox and toggle):

- Invalid mode `"invalid"` raises `StreamlitValueError`; message contains
  `on_change`, `'rerun'`, `'ignore'`, and `a callback function`.
- Non-string / non-callable (`on_change=[]`) raises `StreamlitValueError`
  containing `on_change`.
- `on_change="ignore"` inside `st.form` does **not** raise;
  proto `ignore_rerun is True`. Copy radio's form test, including
  `@patch("streamlit.runtime.Runtime.exists", MagicMock(return_value=True))`
  and `get_delta_from_queue(1)` (index 0 is the form block).

Run:

```bash
uv run pytest lib/tests/streamlit/elements/checkbox_test.py
```

### Step 7 — Typing tests

In `lib/tests/streamlit/typing/checkbox_types.py`, next to the existing
`on_change=None` / callable assertions, add:

```python
assert_type(checkbox("Accept terms", on_change="rerun"), bool)
assert_type(checkbox("Accept terms", on_change="ignore"), bool)

assert_type(toggle("Enable feature", on_change="rerun"), bool)
assert_type(toggle("Enable feature", on_change="ignore"), bool)
```

Keep the existing `None` and callable cases. These are mypy/ty `assert_type`
tests, not pytest.

### Step 8 — Frontend unit tests

Append a `describe("on_change='ignore' mode")` block to `Checkbox.test.tsx`,
copied from `Radio.test.tsx` (lines ~293–393), with these substitutions:

- `setStringValue` → `setBoolValue`
- `getProps({ ignoreRerun: true }, { widgetMgr })`
- Click `screen.getByRole("checkbox")` (DEFAULT style is enough; both styles
  share `updateWidgetMgrState`)
- Expected value is `true` (default is `false`)
- Copy `flushScheduledRerun` helper

Three tests, matching radio:

1. **`passes triggerRerun: false when ignoreRerun is true`**
   - Last `setBoolValue` call:
     `{ formId, fragmentId: undefined, fromUser: true, triggerRerun: false }`
   - After `flushScheduledRerun()`, `sendRerunBackMsg` was **not** called.

2. **`does not pass triggerRerun when ignoreRerun is false`**
   - Last `setBoolValue` call **omits** `triggerRerun`:
     `{ formId, fragmentId: undefined, fromUser: true }`
   - After flush, `sendRerunBackMsg` **was** called.

3. **`does not change form batching when ignoreRerun is true`**
   - `formId: "testForm"`, `ignoreRerun: true`
   - `setBoolValue` still includes `triggerRerun: false`
   - `sendRerunBackMsg` not called (form owns commit)
   - `formsWithPendingChanges` equals `new Set(["testForm"])`

Use a real `new WidgetStateManager({ sendRerunBackMsg, formsDataChanged })`
in these tests (not only a spy on the default manager), so
`sendRerunBackMsg` assertions are meaningful. Copy radio's `afterEach`
`vi.restoreAllMocks()`.

Existing `setBoolValue` assertions in this file omit `triggerRerun`; they stay
valid because we only add the key when `ignoreRerun` is true.

Run:

```bash
cd frontend && yarn test lib/src/components/widgets/Checkbox/Checkbox.test.tsx
```

Optional cheap extra: one toggle-style click (`getToggleProps({ ignoreRerun: true })`
+ `getByRole("switch")`) asserting the same `setBoolValue` args. Not required.

### Step 9 — E2E

Prefer adding to the existing apps (radio did this), not new files.

**`e2e_playwright/st_checkbox.py`** — append (mirror `st_radio.py` ~241–258):

```python
# --- on_change="ignore" checkbox ---
# Run counter so test_checkbox_on_change_ignore can detect an unexpected rerun.
if "runs" not in st.session_state:
    st.session_state.runs = 0
st.session_state.runs += 1
st.write("Runs:", st.session_state.runs)

ignore_checkbox = st.checkbox(
    "Ignore change checkbox",
    key="ignore_checkbox",
    on_change="ignore",
    bind="query-params",
)
st.write("Ignore checkbox value:", ignore_checkbox)

if st.button("Apply ignore checkbox", key="apply_ignore_checkbox"):
    st.write("Applied ignore checkbox value:", ignore_checkbox)
```

Default is `False`, so the URL starts without `ignore_checkbox`. Clicking
checks it → URL `ignore_checkbox=true` (lowercase; see existing
`test_checkbox_query_param_updates_url`).

Bump `CHECKBOX_ELEMENTS` in `st_checkbox_test.py` from **24 to 25** (the
Apply control is a button, not `stCheckbox`). Existing snapshots target
labeled widgets and should not need updates.

**`st_checkbox_test.py`** — copy `test_radio_on_change_ignore`:

```python
def test_checkbox_on_change_ignore(app: Page):
    """Test that on_change='ignore' suppresses rerun, updates bound query params
    on click, and sends the buffered value on the next rerun.
    """
    expect(app.get_by_text("Runs: 1", exact=True)).to_be_visible()
    expect_prefixed_markdown(app, "Ignore checkbox value:", "False")
    expect(app).not_to_have_url(re.compile(r"[?&]ignore_checkbox="))

    ignore_checkbox = get_checkbox(app, "Ignore change checkbox")

    click_checkbox(app, "Ignore change checkbox")
    # Catch a delayed rerun that click_checkbox's wait might miss.
    wait_for_app_run(app)

    expect(app.get_by_text("Runs: 1", exact=True)).to_be_visible()
    expect(app.get_by_text("Runs: 2", exact=True)).not_to_be_visible()
    expect(ignore_checkbox.get_by_role("checkbox")).to_be_checked()
    expect_prefixed_markdown(app, "Ignore checkbox value:", "False")
    expect(app).to_have_url(re.compile(r"[?&]ignore_checkbox=true"))

    app.get_by_role("button", name="Apply ignore checkbox", exact=True).click()
    wait_for_app_run(app)

    expect(app.get_by_text("Runs: 2", exact=True)).to_be_visible()
    expect(app.get_by_text("Ignore checkbox value: True", exact=True)).to_be_visible()
    expect(
        app.get_by_text("Applied ignore checkbox value: True", exact=True)
    ).to_be_visible()

    app.reload()
    wait_for_app_loaded(app)
    expect(ignore_checkbox.get_by_role("checkbox")).to_be_checked()
    expect_prefixed_markdown(app, "Ignore checkbox value:", "True")
```

Notes on helpers:

- `click_checkbox` already clicks the label and calls `wait_for_app_run`.
  That is OK for ignore-mode: `wait_for_app_run` succeeds when the script is
  already `notRunning` after `initial_wait` (same as radio's
  `select_radio_option`). The extra `wait_for_app_run` catches a delayed rerun.
- Do not add new helpers.

**Toggle (cheap parallel):** same block in `st_toggle.py` /
`test_toggle_on_change_ignore` in `st_toggle_test.py`, using `click_toggle` /
`get_toggle` / `get_by_role("switch")`. Bump `TOGGLE_ELEMENTS` **23 → 24**.
Frontend is shared, so this is optional insurance that `StyleType.TOGGLE`
works end-to-end; do it because it is a near-copy.

Run:

```bash
make run-e2e-test e2e_playwright/st_checkbox.py
make run-e2e-test e2e_playwright/st_toggle.py
```

### Step 10 — Autofix and verify

```bash
make autofix
make check
```

---

## 7. Test strategy (must match radio)

### Python unit (`checkbox_test.py`)

| Case | checkbox | toggle |
| --- | --- | --- |
| `on_change="ignore"` → `ignore_rerun is True` | yes | yes |
| `"rerun"` / `None` / callable → `ignore_rerun is False` | yes | yes |
| `"invalid"` → `StreamlitValueError` listing rerun / ignore / callback | yes | yes |
| non-string (`[]`) → `StreamlitValueError` | yes | yes |
| `"ignore"` inside form does not raise; proto flag True | yes | yes |

### Typing (`checkbox_types.py`)

`on_change="ignore"` / `"rerun"` / `None` / callable for both `checkbox` and
`toggle`; return type stays `bool`.

### Frontend unit (`Checkbox.test.tsx`)

| Case | Assert |
| --- | --- |
| `ignoreRerun: true` | `setBoolValue(..., { ..., fromUser: true, triggerRerun: false })`; no `sendRerunBackMsg` |
| `ignoreRerun: false` | `triggerRerun` **omitted**; `sendRerunBackMsg` called |
| form + `ignoreRerun: true` | still `triggerRerun: false`; no `sendRerunBackMsg`; pending form ids unchanged (`testForm`) |

### E2E

| Assert | How |
| --- | --- |
| No rerun on click | `Runs: 1` still visible; `Runs: 2` not visible |
| UI updates | checkbox/switch is checked |
| Python value stale | markdown still `False` |
| URL updates immediately | `ignore_checkbox=true` / `ignore_toggle=true` |
| Apply sends buffered value | after button click, Python markdown `True`, `Runs: 2` |
| Reload restores via URL | after reload, control checked and Python `True` |

---

## 8. Out of scope

- `st.text_area`, `st.date_input`, `st.time_input`, `st.file_uploader`,
  `st.color_picker`, `st.camera_input`, `st.audio_input`, `st.data_editor`,
  `st.feedback`, `st.pills`, `st.segmented_control`
- WidgetStateManager / form / query-param infrastructure
- Element identity / `compute_and_register_element_id`
- Docs site beyond widget docstrings (API docs are generated from docstrings)
- Changing `click_checkbox` / `click_toggle` helpers

---

## 9. Architecture notes (from skill files)

End-to-end path for a normal checkbox click:

1. User clicks → `Checkbox.tsx` `handleChange` → `setValueWithSource({ value, fromUser: true })`.
2. `useBasicWidgetState` calls `updateWidgetMgrState` → `widgetMgr.setBoolValue`.
3. `WidgetStateManager.onWidgetValueChanged` schedules a flush → `BackMsg` with
   `WidgetStates.bool_value` → backend `SessionState` → script rerun.
4. Python `st.checkbox()` / `st.toggle()` returns the new bool via
   `register_widget` (`value_type="bool_value"`, `CheckboxSerde`).

With `on_change="ignore"`, step 3 does **not** flush. The bool sits in
frontend widget state (and the URL if bound) until a later flush.

`wiki/new-feature-guide.md` order: proto → `make protobuf` → backend → Python
tests → frontend → vitest → e2e → `make autofix` → `make check`.
