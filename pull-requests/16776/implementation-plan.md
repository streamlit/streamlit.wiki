# Implementation plan: `on_change="ignore"` for `st.select_slider`

**Scope:** Python API + tests + e2e only. Do **not** implement yet; this file is the spec for the implementation subagent.

**Widget:** `st.select_slider` (second item in the on-change modes rollout, after `st.slider`).

**Do not change:** `lib/streamlit/elements/widgets/slider.py`, `proto/streamlit/proto/Slider.proto`, generated protobuf, `frontend/lib/src/components/widgets/Slider/Slider.tsx`. Do **not** run `make protobuf`.

---

## 1. Goal

Add `on_change="ignore"` to `st.select_slider` so commits update the widget (and any bound query param) without scheduling a rerun. Python receives the value on the next rerun (for example a button click). Match the landed `st.slider` / `st.number_input` pattern.

This widget shares `Slider.proto` and `Slider.tsx` with `st.slider`. Those already landed:

- Proto field: `bool ignore_rerun = 20` on `Slider` (`proto/streamlit/proto/Slider.proto`).
- Frontend: `updateWidgetMgrState` already spreads `triggerRerun: false` when `element.ignoreRerun` is set, then calls `widgetMgr.setStringArrayValue` for `SELECT_SLIDER` and `setDoubleArrayValue` for numeric sliders.

This run only wires the Python API to set `slider_proto.ignore_rerun` and covers it with tests.

---

## 2. Behavior (do not relitigate)

| `on_change` | Rerun | Callback |
| --- | --- | --- |
| `"rerun"` (new default) | Yes | No |
| `None` | Yes | No (legacy alias) |
| `"ignore"` | No | No |
| callable | Yes | Yes |

Frontend UI updates immediately. Python shows the previous value until something else reruns. Bound query params update at **commit** time. Invalid modes raise `StreamlitValueError` at widget creation.

`"ignore"` does **not** change *when* a commit happens — only whether that commit schedules a rerun. Drag-in-progress stays UI-only.

---

## 3. Commit paths (one user-commit path)

`st.select_slider` uses the shared React Aria slider. There is **one** user-commit path:

```
React Aria onChangeEnd
  → handleFinalChange
  → setValueWithSource({ value, fromUser: true })
  → updateWidgetMgrState
  → widgetMgr.setStringArrayValue(...)   # SELECT_SLIDER only
```

Triggers that fire `onChangeEnd` (all already exist; do not add new commit sites):

1. **Releasing a drag** (pointer up)
2. **Clicking the track**
3. **Arrow keys** (`ArrowLeft` / `ArrowRight`)

**Not a commit:** drag-in-progress uses `handleChange` → `setUiValue` only. Must stay that way. Do not write `WidgetStateManager` on `onChange`.

Keyboard: React Aria fires `onChange` and `onChangeEnd` in the same event, so ArrowRight is an immediate commit (no uncommitted typing state like `st.number_input`).

E2E should drive the commit with **ArrowRight** (same as `st_slider_test.py`). Do not add fill / stepper / blur coverage — those are number-input-only.

---

## 4. Bind: yes

`bind="query-params"` is already supported on `st.select_slider`.

- Bound URL stores **formatted option strings** (not indices).
- Range sliders use **repeated** params (e.g. `?color=red&color=blue`).
- Default values are omitted from the URL.
- With `on_change="ignore"`, a commit still updates the URL immediately; Python receives the value on the next rerun.
- The e2e ignore scenario **must** include URL assertions (seed from default → commit updates URL → reload restores bound value).
- Never hardcode `localhost` URLs; use Playwright `to_have_url` + regex on the current page URL.

---

## 5. Files to change

| File | What to do |
| --- | --- |
| `lib/streamlit/elements/widgets/select_slider.py` | Types, default `"rerun"`, validate, narrow callback, set `ignore_rerun`, docstring |
| `lib/tests/streamlit/elements/select_slider_test.py` | Add `SelectSliderOnChangeModeTest` (copy `NumberInputOnChangeModeTest`, including form test) |
| `lib/tests/streamlit/typing/select_slider_types.py` | `assert_type` for `None` / `"rerun"` / `"ignore"` / callable + range overload |
| `e2e_playwright/st_select_slider.py` | Ignore widget + apply button with `bind="query-params"`; reuse existing `runs` counter |
| `e2e_playwright/st_select_slider_test.py` | One aggregated ignore scenario; bump `NUM_SELECT_SLIDERS` 20 → 21 |
| `frontend/lib/src/components/widgets/Slider/Slider.test.tsx` | **Recommended:** one `SELECT_SLIDER` `setStringArrayValue` ignore case. Do not rewrite existing numeric ignore tests. |

## 6. Files NOT to change

- `lib/streamlit/elements/widgets/slider.py`
- `proto/streamlit/proto/Slider.proto` and generated protobuf (Python + frontend)
- `frontend/lib/src/components/widgets/Slider/Slider.tsx`
- `lib/streamlit/.agents/skills/developing-with-streamlit/` (not the last spec widget)
- `InputInstructions` copy
- Do **not** extract a shared `on_change` helper; copy the per-widget block
- Do **not** pass `on_change` into `compute_and_register_element_id` (toggling `"rerun"` / `"ignore"` must not remount)
- Do **not** add a new e2e script; extend the existing files
- Do **not** run `make protobuf`

---

## 7. Closest copy sources

| Piece | Copy from |
| --- | --- |
| Validation, proto flag, bind paragraph | `lib/streamlit/elements/widgets/slider.py` (`_slider` around the `validate_on_change_mode` / `ignore_rerun` block, and the `bind` docstring paragraph) |
| Docstring strength (literals, commit-path bullets, form no-effect sentence) | `lib/streamlit/elements/widgets/number_input.py` `on_change` parameter |
| Python unit tests | `lib/tests/streamlit/elements/number_input_test.py` → `NumberInputOnChangeModeTest` (includes form test; `SliderOnChangeModeTest` omits it — do not copy that omission) |
| Typing tests | `lib/tests/streamlit/typing/slider_types.py` (on_change block) + `number_input_types.py` |
| E2E interaction | `e2e_playwright/st_slider.py` / `st_slider_test.py` (`test_slider_on_change_ignore`) |
| E2E assertion strength | `e2e_playwright/st_number_input.py` / `st_number_input_test.py` (`test_number_input_on_change_ignore`) — skip fill / stepper / blur |
| Frontend insurance test | Existing `"on_change='ignore' mode"` describe in `Slider.test.tsx`, but spy `setStringArrayValue` with `type: SELECT_SLIDER` |

Inspiration PRs: [#16649](https://github.com/streamlit/streamlit/pull/16649) (`st.number_input`), [#16605](https://github.com/streamlit/streamlit/pull/16605) (`st.text_input`). `st.slider` is already on this branch and is the sibling widget.

---

## 8. Python API (`select_slider.py`)

### 8.1 Imports

In the existing `streamlit.runtime.state` import, add `OnChangeMode` and `validate_on_change_mode`:

```python
from streamlit.runtime.state import (
    BindOption,
    OnChangeMode,
    PersistStateOption,
    WidgetArgs,
    WidgetCallback,
    WidgetKwargs,
    register_widget,
    validate_on_change_mode,
)
```

`WidgetCallback` is already imported.

### 8.2 Signatures (4 places)

`on_change` is currently `WidgetCallback | None = None`. Change **every** overload (2), the public implementation, and `_select_slider` to:

```python
on_change: WidgetCallback | OnChangeMode | None = "rerun"
```

Locations today:

1. Range overload (`value: tuple[T, T] | list[T]` → `tuple[T, T]`) — ~line 170
2. Single-value overload (`value: T | None = None` → `T`) — ~line 190
3. Public `select_slider` implementation — ~line 210
4. `_select_slider` — ~line 442

Pass `on_change` through unchanged from the public method into `_select_slider` (already done).

### 8.3 Validation + narrowing in `_select_slider`

Immediately after `key = to_key(key)`, before `check_widget_policies`:

```python
validate_on_change_mode(on_change)

on_change_callback: WidgetCallback | None = (
    on_change if callable(on_change) else None
)

check_widget_policies(
    self.dg,
    key,
    on_change_callback,  # narrowed callback, NOT the mode string
    default_value=value,
)
```

Passing the narrowed callback keeps `"ignore"` allowed inside `st.form` (`check_widget_policies` rejects callbacks in forms, not mode strings).

`register_widget` must use the narrowed callback:

```python
widget_state = register_widget(
    slider_proto.id,
    on_change_handler=on_change_callback,
    ...
)
```

### 8.4 Proto flag

After the existing bind block (`if bind and key: slider_proto.query_param_key = str(key)`), before serde / `register_widget` (same order as `_slider`):

```python
if isinstance(on_change, str) and on_change == "ignore":
    slider_proto.ignore_rerun = True
```

Do **not** include `on_change` in `compute_and_register_element_id(...)`. The current call already omits it; leave the kwargs as they are.

Empty `options` still raise `StreamlitMissingRequiredParameterError` before proto construction; validation of `on_change` still happens first (same as other widgets). That is fine.

### 8.5 Docstring

Replace the current one-liner:

```
on_change : callable
    An optional callback invoked when this select_slider's value changes.
```

Match `number_input` strength, name this widget’s commit paths, keep `None` as a legacy alias, include the form no-effect sentence, and add the slider-style bind paragraph.

**`on_change` parameter** (insert in `Parameters`, replacing the current `on_change` / `args` / `kwargs` block’s `on_change` part):

```
on_change : callable, "rerun", "ignore", or None
    How the select slider should respond to value changes. This controls
    whether or not Streamlit reruns the app when the user interacts
    with the select slider. ``on_change`` can be one of the following:

    - ``"rerun"`` (default): Streamlit will rerun the app when the
      user commits a new value (releasing a drag, clicking the
      track, or using the arrow keys).

    - ``"ignore"``: Streamlit will not rerun the app when the user
      commits a new value. The select slider still updates in the UI.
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

**`bind` paragraph** (append to the existing `bind` parameter, copying `slider.py`):

```
When ``on_change="ignore"``, select slider interactions still update
the URL immediately, the same as widgets inside a form. Python
receives the new value on the next rerun. A page load or share
uses the updated URL value.
```

Do not mention fill / stepper / blur. List every literal (`callable`, `"rerun"`, `"ignore"`, `None`).

---

## 9. Python unit tests (`select_slider_test.py`)

Append a new class at the end of the file (after the serde tests). Copy `NumberInputOnChangeModeTest` from `lib/tests/streamlit/elements/number_input_test.py` (~lines 865–909). Adapt:

- Call `st.select_slider("the label", options=["a", "b", "c"], on_change=...)` — `options` is required.
- Proto accessor is `.new_element.slider` (shared Slider proto), **not** `.number_input`.
- Form test uses `self.get_delta_from_queue(1).new_element.slider` (form block is index 0, widget is index 1). Same pattern as existing `test_inside_form` in this file.

Imports already present: `Any`, `MagicMock`, `patch`, `parameterized`, `pytest`, `st`, `DeltaGeneratorTestCase`. `StreamlitValueError` is imported from `streamlit.errors`; number_input asserts `st.errors.StreamlitValueError` — use that same form.

```python
class SelectSliderOnChangeModeTest(DeltaGeneratorTestCase):
    """Test on_change mode functionality (rerun, ignore, callable)."""

    @parameterized.expand(
        [
            ("ignore", "ignore", True),
            ("rerun", "rerun", False),
            ("none", None, False),
            ("callback", lambda: None, False),
        ]
    )
    def test_on_change_mode_sets_ignore_rerun_proto_field(
        self, _name: str, on_change: Any, expected_ignore_rerun: bool
    ):
        """Test that on_change modes correctly set the ignore_rerun proto field."""
        st.select_slider("the label", options=["a", "b", "c"], on_change=on_change)

        c = self.get_delta_from_queue().new_element.slider
        assert c.ignore_rerun is expected_ignore_rerun

    def test_on_change_invalid_mode_raises_exception(self):
        """Test that invalid on_change mode raises StreamlitValueError."""
        with pytest.raises(st.errors.StreamlitValueError) as exc_info:
            st.select_slider(
                "the label", options=["a", "b", "c"], on_change="invalid"
            )

        assert "on_change" in str(exc_info.value)
        assert "'rerun'" in str(exc_info.value)
        assert "'ignore'" in str(exc_info.value)
        assert "a callback function" in str(exc_info.value)

    def test_on_change_non_string_value_raises_exception(self):
        """Test that a non-string, non-callable on_change raises StreamlitValueError."""
        with pytest.raises(st.errors.StreamlitValueError) as exc_info:
            st.select_slider(
                "the label", options=["a", "b", "c"], on_change=[]
            )  # type: ignore[arg-type]

        assert "on_change" in str(exc_info.value)

    @patch("streamlit.runtime.Runtime.exists", MagicMock(return_value=True))
    def test_on_change_ignore_allowed_inside_form(self):
        """Test that on_change='ignore' inside a form does not raise."""
        with st.form("form"):
            st.select_slider(
                "the label", options=["a", "b", "c"], on_change="ignore"
            )

        c = self.get_delta_from_queue(1).new_element.slider
        assert c.ignore_rerun is True
```

Do not add identity / element-id tests for toggling `"rerun"` vs `"ignore"`. Do not rewrite existing select_slider tests.

---

## 10. Typing tests (`select_slider_types.py`)

Add an `on_change` modes block (copy `slider_types.py` ~387–393 and `number_input_types.py` ~92–99). Place it after the existing bind checks and before `def on_select_slider_change`.

`select_slider` requires `options`. Cover both overloads (single and range):

```python
# Check on_change parameter modes
assert_type(select_slider("foo", [1, 2, 3], on_change=None), int)
assert_type(select_slider("foo", [1, 2, 3], on_change="rerun"), int)
assert_type(select_slider("foo", [1, 2, 3], on_change="ignore"), int)
assert_type(select_slider("foo", [1, 2, 3], on_change=lambda: None), int)
assert_type(
    select_slider("foo", [1, 2, 3], value=(1, 3), on_change="ignore"),
    tuple[int, int],
)
```

Keep the existing callable in the “Common parameters combined” block.

These are **not** pytest tests. `make python-types` / `make check` cover them.

---

## 11. Frontend unit test (recommended insurance)

**Do not change `Slider.tsx`.** The SELECT_SLIDER commit already goes through `updateWidgetMgrState`, which spreads `triggerRerun: false` when `element.ignoreRerun`.

Add **one** test to the existing `describe("on_change='ignore' mode")` block at the bottom of `frontend/lib/src/components/widgets/Slider/Slider.test.tsx`. Do **not** rewrite the three numeric `setDoubleArrayValue` tests.

Copy the existing SELECT_SLIDER change test’s element shape (`default: [1]` → `"orange"`, ArrowRight → `"yellow"`) plus `ignoreRerun: true`:

```tsx
it("passes triggerRerun: false for SELECT_SLIDER via setStringArrayValue", async () => {
  const props = getProps({
    ignoreRerun: true,
    default: [1],
    min: 0,
    max: 6,
    format: "%s",
    type: SliderProto.Type.SELECT_SLIDER,
    options: [
      "red",
      "orange",
      "yellow",
      "green",
      "blue",
      "indigo",
      "violet",
    ],
  })
  vi.spyOn(props.widgetMgr, "setStringArrayValue")

  render(<Slider {...props} />)

  const slider = screen.getByRole("slider")
  await triggerChangeEvent(slider, "ArrowRight")

  expect(props.widgetMgr.setStringArrayValue).toHaveBeenCalledWith(
    props.element.id,
    ["yellow"],
    {
      formId: props.element.formId,
      fragmentId: undefined,
      fromUser: true,
      triggerRerun: false,
    }
  )
})
```

`triggerChangeEvent` is already defined in this file. Do not add sendRerunBackMsg / form-pending coverage here; numeric slider tests already exist for that shared helper.

---

## 12. E2E

Extend the existing scripts. Do **not** add `st_select_slider_on_change_ignore.py`.

### 12.1 App script (`e2e_playwright/st_select_slider.py`)

`st.session_state.runs` already exists (~lines 152–155). Reuse it. Do not add a second counter.

Append at the **end of the file** (after the bound formatted slider), matching `st_slider.py`:

```python
# --- on_change="ignore" select slider ---
ignore_select_slider = st.select_slider(
    "Ignore change select slider",
    options=["red", "orange", "yellow", "green", "blue", "indigo", "violet"],
    value="red",
    key="ignore_select_slider",
    on_change="ignore",
    bind="query-params",
)
st.write("Ignore select slider value:", ignore_select_slider)

if st.button("Apply ignore select slider", key="apply_ignore_select_slider"):
    st.write("Applied ignore select slider value:", ignore_select_slider)
```

Why these options:

- Default `"red"` is omitted from the URL (bound default).
- One `ArrowRight` → `"orange"` (URL param appears).
- Four more `ArrowRight` → `"indigo"` (accumulates without rerun).
- Bound URL uses the option string as-is (no `format_func`).

The apply button is **not** a slider; it does not affect `NUM_SELECT_SLIDERS`.

### 12.2 Test file (`e2e_playwright/st_select_slider_test.py`)

1. Bump `NUM_SELECT_SLIDERS = 20` → `21` (only used in `test_select_slider_rendering`).
2. Add **one** aggregated scenario. Copy structure from `test_slider_on_change_ignore` (`st_slider_test.py` ~695–738) and assertion strength from `test_number_input_on_change_ignore` (runs exact match, Python stale, URL, apply, reload). Skip fill / stepper / blur.

Imports already include `re`, `expect`, `wait_for_app_loaded`, `wait_for_app_run`, `get_element_by_key`, `expect_prefixed_markdown`.

```python
def test_select_slider_on_change_ignore(app: Page):
    """Test that on_change='ignore' suppresses rerun and sends value on next rerun."""
    expect(app.get_by_text("Runs: 1", exact=True)).to_be_visible()
    expect_prefixed_markdown(app, "Ignore select slider value:", "red")
    # Default is omitted from the URL.
    expect(app).not_to_have_url(re.compile(r"[?&]ignore_select_slider="))

    slider = get_element_by_key(app, "ignore_select_slider")
    slider_role = slider.get_by_role("slider")

    # Commit with ArrowRight — should NOT rerun, SHOULD update the URL.
    slider_role.press("ArrowRight")

    # Intentional: give a spurious rerun a chance to land before asserting.
    wait_for_app_run(app)

    expect(app.get_by_text("Runs: 1", exact=True)).to_be_visible()
    expect(app.get_by_text("Runs: 2", exact=True)).not_to_be_visible()
    expect_prefixed_markdown(app, "Ignore select slider value:", "red")
    expect(app).to_have_url(re.compile(r"[?&]ignore_select_slider=orange"))

    # Extra ArrowRight commits accumulate without a rerun.
    for _ in range(4):
        slider_role.press("ArrowRight")

    expect(slider).to_contain_text("indigo")
    expect_prefixed_markdown(app, "Ignore select slider value:", "red")
    expect(app).to_have_url(re.compile(r"[?&]ignore_select_slider=indigo"))
    expect(app.get_by_text("Runs: 1", exact=True)).to_be_visible()

    # Button delivers the buffered value.
    app.get_by_role("button", name="Apply ignore select slider", exact=True).click()
    wait_for_app_run(app)

    expect(app.get_by_text("Ignore select slider value: indigo", exact=True)).to_be_visible()
    expect(
        app.get_by_text("Applied ignore select slider value: indigo", exact=True)
    ).to_be_visible()

    # Bound ignore-mode values persist across reload via the URL.
    app.reload()
    wait_for_app_loaded(app)
    expect(get_element_by_key(app, "ignore_select_slider")).to_contain_text("indigo")
    expect_prefixed_markdown(app, "Ignore select slider value:", "indigo")
```

Rules:

- `wait_for_app_run` after the non-rerunning ArrowRight is **intentional**.
- Never hardcode `localhost` URLs.
- Ignore snapshot mismatches later (new widget may shift snapshots; do not chase them in this run).
- Do not change `test_no_rerun_on_drag` (covers drag-in-progress on the callable widget `select_slider8`).
- ArrowRight **is** the commit, so there is no number-input-style “fill then assert URL unchanged” step. “URL updates on commit, not before” is covered by: no param at default → param appears after ArrowRight.

---

## 13. Test matrix (must all pass)

| Layer | Case | Expected |
| --- | --- | --- |
| Python proto flag | `on_change="ignore"` | `new_element.slider.ignore_rerun is True` |
| Python proto flag | `on_change="rerun"` | `ignore_rerun is False` |
| Python proto flag | `on_change=None` | `ignore_rerun is False` |
| Python proto flag | `on_change=callable` | `ignore_rerun is False` |
| Python invalid string | `on_change="invalid"` | `StreamlitValueError`; message names `on_change`, `'rerun'`, `'ignore'`, and `a callback function` |
| Python non-string non-callable | `on_change=[]` | `StreamlitValueError` naming `on_change` (not `TypeError`) |
| Python form | `on_change="ignore"` inside `st.form` | Does not raise; proto `ignore_rerun is True` |
| Typing | `on_change=None` | `assert_type` → `int` (single-value overload) |
| Typing | `on_change="rerun"` | `assert_type` → `int` |
| Typing | `on_change="ignore"` | `assert_type` → `int` |
| Typing | `on_change=callable` | `assert_type` → `int` |
| Typing | range overload + `"ignore"` | `assert_type` → `tuple[int, int]` |
| Frontend (if adding) | SELECT_SLIDER + `ignoreRerun: true` + ArrowRight | `setStringArrayValue(..., { fromUser: true, triggerRerun: false })` |
| E2E | ArrowRight on ignore widget | `Runs: 1` unchanged; `Runs: 2` not visible |
| E2E | Python stale | Markdown still `"red"` after ArrowRight / extra arrows |
| E2E | URL updated on commit | After first ArrowRight: URL has `ignore_select_slider=orange`; not present before (default omitted) |
| E2E | Apply button delivers | After click: Python and “Applied …” show `indigo` |
| E2E | Extra arrows no rerun | Four more ArrowRight → UI `indigo`, runs still 1, URL `indigo` |
| E2E | Reload restores bound value | After reload: UI + Python `indigo` |
| E2E count | `NUM_SELECT_SLIDERS` | 20 → 21 |

---

## 14. Implementation order

1. `select_slider.py` — imports, 4 signatures, validate/narrow, proto flag, docstring.
2. `select_slider_test.py` — `SelectSliderOnChangeModeTest`.
3. `select_slider_types.py` — on_change `assert_type`s.
4. `Slider.test.tsx` — one SELECT_SLIDER ignore case.
5. `st_select_slider.py` — ignore widget + apply button.
6. `st_select_slider_test.py` — bump count + aggregated scenario.
7. Run tests (below). Fix failures. Do not chase e2e snapshot mismatches.

---

## 15. How to test

From repo root:

```bash
# Python unit tests for this widget
uv run pytest lib/tests/streamlit/elements/select_slider_test.py -k SelectSliderOnChangeModeTest

# Typing (not pytest)
make python-types

# Frontend insurance test (from frontend/)
cd frontend && yarn test lib/src/components/widgets/Slider/Slider.test.tsx -t "SELECT_SLIDER via setStringArrayValue"

# E2E (policy: make, not pytest on e2e_playwright/)
make run-e2e-test st_select_slider_test.py
# or targeted:
# PYTEST_ADDOPTS='-k test_select_slider_on_change_ignore' make run-e2e-test st_select_slider_test.py

# Full changed-file checks before finishing
make check
```

Frontend was not changed in production code, so `make frontend-fast` is not required unless the optional test file is the only TS change (`make check` still typechecks/lints it).

Ignore snapshot mismatches.

---

## 16. Out of scope / pitfalls

- **Shared frontend/proto already done.** If ignore e2e fails with a rerun, first confirm Python sets `ignore_rerun` — do not “fix” `Slider.tsx` unless you have evidence it is broken for SELECT_SLIDER (it already shares `updateWidgetMgrState`).
- **Do not pass the mode string into `check_widget_policies` / `register_widget`.** That would reject `"ignore"` inside forms.
- **Do not pass `on_change` into `compute_and_register_element_id`.**
- **Do not change the default at call sites** that pass a callable (`Label 8`, dynamic slider). Those stay callables and still rerun.
- Changing the default from `None` to `"rerun"` is runtime-equivalent (`None` remains a legacy alias). Proto `ignore_rerun` stays false unless the user passes `"ignore"`.
- Drag-in-progress must remain `setUiValue` only. Existing `test_no_rerun_on_drag` must keep passing.
- This is **not** the last spec widget; do not update `developing-with-streamlit`.
- PR (later, not this step): title `[feature] Add \`on_change="ignore"\` mode to st.select_slider` (≤63 chars); labels `change:feature`, `impact:users`; do **not** `Closes #5827` or `#14787`.
