# Implementation plan: `on_change="ignore"` for `st.color_picker`

**Scope:** `st.color_picker` only. Do not implement siblings (`st.camera_input`, `st.audio_input`, `st.data_editor`, `st.feedback`, or any other widget).

**Do not implement in this phase.** This file is the Phase 2 plan. Implementation starts only after this file exists.

**Inspiration:** [#16605](https://github.com/streamlit/streamlit/pull/16605) (`st.text_input`), [#16649](https://github.com/streamlit/streamlit/pull/16649) (`st.number_input`, preferred test strength), [#16908](https://github.com/streamlit/streamlit/pull/16908) (`st.multiselect`). Closest Python API sibling: `checkbox.py` (no overloads). Closest tests: `NumberInputOnChangeModeTest` + `NumberInput.test.tsx`. Closest frontend write: `Selectbox.tsx` / `Checkbox.tsx` (`setStringValue` + `useBasicWidgetState`).

**Branch (when implementing):** `feature/color-picker-on-change-ignore` (see `wiki/pull-requests.md`).

---

## Behavior (do not relitigate)

| `on_change` | Rerun | Callback |
| --- | --- | --- |
| `"rerun"` (new default) | Yes | No |
| `None` | Yes | No (legacy alias) |
| `"ignore"` | No | No |
| callable | Yes | Yes |

- Frontend UI updates immediately.
- Python sees the previous value until another interaction reruns the app.
- Bound query params update at **commit** time (popover close), not while dragging or typing hex.
- Invalid modes raise `StreamlitValueError` at widget creation.
- `"ignore"` must not change **when** a commit happens — only whether that commit schedules a rerun.

---

## Commit paths

Single `WidgetStateManager` write site: `updateWidgetMgrState` in `frontend/lib/src/components/widgets/ColorPicker/ColorPicker.tsx` (`setStringValue` via `useBasicWidgetState`).

**User commit (one path, several gestures):** `handleColorClose` → `setValueWithSource({ value: color, fromUser: true })`, which is `BaseColorPicker`'s `onChange`. This fires **only when the popover closes**, not while dragging or typing hex.

Popover-close gestures (all already implemented in `BaseColorPicker`; do not add more):

- Click the swatch while the popover is open (`handleToggle` when `isOpen`).
- Outside click (`document` `click` listener).
- Escape (`keydown`, then refocus trigger).
- Tab out of the popover (`focusin` after `Tab`).

**Local preview only (no `WidgetStateManager` write):** dragging saturation/hue, typing hex/RGB/HSL (`ChromePicker.onChange` → `onColorChange` → local `setValue` only).

**Non-user writes:** mount (`fromUser: false`), form clear (`formClearBehavior: "resetValueOnly"`).

Do **not** add commit sites. Color picker is **not clearable**.

---

## Bind

**Yes.** `bind="query-params"` already exists (`query_param_key` proto field, `queryParamBinding` in `ColorPicker.tsx`). E2E **must** cover:

- URL updates on commit (popover close), **not** while typing with the popover still open.
- Reload restores the bound value.

`WidgetStateManager` already syncs bound query params when `fromUser` is true, including when `triggerRerun: false`.

---

## Files to change (complete list)

Hand-edit only these:

| File | Change |
| --- | --- |
| `proto/streamlit/proto/ColorPicker.proto` | Add `bool ignore_rerun = 11;` + NumberInput/TextInput comment + `// Next: 12` |
| `lib/streamlit/elements/widgets/color_picker.py` | Types, validation, proto flag, docstring. No overloads. |
| `frontend/lib/src/components/widgets/ColorPicker/ColorPicker.tsx` | Spread `triggerRerun: false` in `updateWidgetMgrState` |
| `lib/tests/streamlit/elements/color_picker_test.py` | Copy `NumberInputOnChangeModeTest` |
| `lib/tests/streamlit/typing/color_picker_types.py` | `assert_type` for `None`, `"rerun"`, `"ignore"`, callable |
| `frontend/lib/src/components/widgets/ColorPicker/ColorPicker.test.tsx` | Real `WidgetStateManager` ignore-mode suite |
| `e2e_playwright/st_color_picker.py` | One ignore widget + apply button; reuse existing Runs counter |
| `e2e_playwright/st_color_picker_test.py` | Bump `NUM_COLOR_PICKERS` 15 → 16; one aggregated ignore scenario |

**Generated (do not hand-edit; produced by `make protobuf`, gitignored):**

- `lib/streamlit/proto/ColorPicker_pb2.py`
- `lib/streamlit/proto/ColorPicker_pb2.pyi`
- `frontend/protobuf/proto.js`
- `frontend/protobuf/proto.d.ts`

---

## Implementation steps (in order)

### 1. Proto

Edit `proto/streamlit/proto/ColorPicker.proto`. Last existing field is `query_param_key = 10`. There is currently **no** `// Next:` comment. Add:

```protobuf
  // If set, widget value is bound to this query parameter key
  optional string query_param_key = 10;

  // Set by on_change="ignore": do not schedule a rerun; buffer the value until
  // the next rerun. Bound widgets still update the URL when the value is
  // committed. Inside a form, this flag has no effect because the form batches
  // values until submit.
  bool ignore_rerun = 11;
  // Next: 12
```

Do **not** pass `ignore_rerun` into `compute_and_register_element_id`. Toggling `"rerun"` / `"ignore"` must not remount the widget.

### 2. `make protobuf`

From repo root:

```bash
make protobuf
```

This regenerates the gitignored Python/JS protobuf stubs so `ColorPickerProto.ignore_rerun` / `element.ignoreRerun` exist.

### 3. Python API

File: `lib/streamlit/elements/widgets/color_picker.py`.

**No overloads.** Follow `checkbox.py` (single public method + private `_color_picker`).

Current state (gotcha):

- Public + private signatures: `on_change: WidgetCallback | None = None`
- Already imports `validate_on_change_mode` but calls it as:

```python
        on_change = validate_on_change_mode(
            on_change,
            supported_modes=(),
        )
```

That **overwrites** `on_change` with the narrowed callback (`None` for mode strings). With `supported_modes=()`, `"ignore"` currently raises `StreamlitAPIException` (`error_id="unsupported-on-change-mode"`), **not** `StreamlitValueError`. After this change, `"ignore"` must be valid.

**Changes:**

1. Import `OnChangeMode` from `streamlit.runtime.state` (same import block that already has `validate_on_change_mode`).
2. Public `color_picker` **and** private `_color_picker`:

   ```python
   on_change: WidgetCallback | OnChangeMode | None = "rerun"
   ```

   Default `None` → `"rerun"`. `None` remains a legacy alias via `validate_on_change_mode`.

3. In `_color_picker`, **stop overwriting** `on_change`. Keep the original for the `ignore_rerun` check; pass the narrowed callback to `check_widget_policies` and `register_widget`:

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
            default_value=value,
        )
```

Passing the narrowed callback (not the mode string) keeps `"ignore"` allowed inside `st.form`.

4. After proto fields are set (next to the existing `query_param_key` assignment is fine), set the flag from the **original** `on_change`:

```python
        if isinstance(on_change, str) and on_change == "ignore":
            color_picker_proto.ignore_rerun = True
```

5. `register_widget(..., on_change_handler=on_change_callback, ...)`.

6. **Do not** add `ignore_rerun` (or `on_change`) to `compute_and_register_element_id(...)`. Current identity kwargs stay `label`, `value`, `help`, `width`.

7. Leave `persist_state` as-is. Leave `clearable=False`.

#### Docstring

Replace the current `on_change : callable` paragraph to match `st.number_input`. Name **popover close** as the commit. Include the bind ignore-mode URL paragraph (color picker **has** `bind`).

**`on_change` bullets** (commit paths named explicitly):

```text
        on_change : callable, "rerun", "ignore", or None
            How the color picker should respond to value changes. This controls
            whether or not Streamlit reruns the app when the user interacts
            with the color picker. ``on_change`` can be one of the following:

            - ``"rerun"`` (default): Streamlit will rerun the app when the
              user commits a new color (when the color picker popover closes:
              click the swatch while open, click outside, press Escape, or
              Tab out of the popover).

            - ``"ignore"``: Streamlit will not rerun the app when the user
              commits a new color. The color picker still updates in the UI.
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

**`bind` ignore-mode URL paragraph** (append after the existing bind paragraphs, matching `number_input`):

```text
            When ``on_change="ignore"``, the URL is updated as soon as the
            value is committed (when the color picker popover closes: click
            the swatch while open, click outside, press Escape, or Tab out
            of the popover); dragging or typing in the open popover does not
            update it. As with widgets inside a form, the URL can show a
            value that Python hasn't received yet. Python receives the new
            value on the next rerun, so a page load or share uses the
            updated URL value.
```

Do not change `InputInstructions` copy. Color picker has none.

### 4. Frontend

**One site only:** `updateWidgetMgrState` in `ColorPicker.tsx`.

Do **not** change `BaseColorPicker.tsx`. Ignore-rerun lives only on the widget wrapper. Do **not** commit on `ChromePicker.onChange`.

Current:

```ts
  widgetMgr.setStringValue(element.id, valueWithSource.value, {
    formId: element.formId,
    fragmentId,
    fromUser: valueWithSource.fromUser,
  })
```

Change to (match `Selectbox.tsx` / `Checkbox.tsx`):

```ts
  widgetMgr.setStringValue(element.id, valueWithSource.value, {
    formId: element.formId,
    fragmentId,
    fromUser: valueWithSource.fromUser,
    // on_change="ignore" buffers the value without scheduling a rerun.
    // WidgetStateManager ignores triggerRerun inside forms (the form owns
    // commit timing).
    ...(element.ignoreRerun ? { triggerRerun: false } : {}),
  })
```

Spread `triggerRerun: false` **only** when `element.ignoreRerun` is set so the default payload stays unchanged.

`useBasicWidgetState` already calls `updateWidgetMgrState` for user commits, mount, and form clear. Mount/form-clear keep `fromUser: false` / existing form behavior. Do not add new write sites.

### 5. Tests

See the test matrix below. Implement Python unit → typing → frontend → e2e, then run the commands in the verification section.

---

## Test matrix

### Python unit — `lib/tests/streamlit/elements/color_picker_test.py`

Copy `NumberInputOnChangeModeTest` from `lib/tests/streamlit/elements/number_input_test.py` (~942–986). Add a new class at the end of the file (after `TestColorPickerSerde` is fine; after `ColorPickerTest` is also fine).

```python
class ColorPickerOnChangeModeTest(DeltaGeneratorTestCase):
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
        st.color_picker("the label", on_change=on_change)

        c = self.get_delta_from_queue().new_element.color_picker
        assert c.ignore_rerun is expected_ignore_rerun

    def test_on_change_invalid_mode_raises_exception(self):
        """Test that invalid on_change mode raises StreamlitValueError."""
        with pytest.raises(st.errors.StreamlitValueError) as exc_info:
            st.color_picker("the label", on_change="invalid")

        assert "on_change" in str(exc_info.value)
        assert "'rerun'" in str(exc_info.value)
        assert "'ignore'" in str(exc_info.value)
        assert "a callback function" in str(exc_info.value)

    def test_on_change_non_string_value_raises_exception(self):
        """Test that a non-string, non-callable on_change raises StreamlitValueError."""
        with pytest.raises(st.errors.StreamlitValueError) as exc_info:
            st.color_picker("the label", on_change=[])  # type: ignore[arg-type]

        assert "on_change" in str(exc_info.value)

    @patch("streamlit.runtime.Runtime.exists", MagicMock(return_value=True))
    def test_on_change_ignore_allowed_inside_form(self):
        """Test that on_change='ignore' inside a form does not raise."""
        with st.form("form"):
            st.color_picker("the label", on_change="ignore")

        c = self.get_delta_from_queue(1).new_element.color_picker
        assert c.ignore_rerun is True
```

Add `Any` to the file's typing imports if not already present (`from typing import Any` or use `object` like some newer tests). `parameterized`, `pytest`, `patch`, `MagicMock` are already imported.

Cover:

- Proto flag for `"ignore"` / `"rerun"` / `None` / callable.
- Invalid string raises `StreamlitValueError` naming `'rerun'`, `'ignore'`, and callback (this is the regression check vs today's `unsupported-on-change-mode` API exception).
- Non-string non-callable raises.
- `"ignore"` allowed inside a form.

Run:

```bash
uv run pytest lib/tests/streamlit/elements/color_picker_test.py
```

### Typing — `lib/tests/streamlit/typing/color_picker_types.py`

Return type stays `str`. No overloads. Add `assert_type` for `"rerun"` and `"ignore"` next to the existing callback / `None` assertions:

```python
    assert_type(color_picker("Pick a color", on_change=None), str)
    assert_type(color_picker("Pick a color", on_change="rerun"), str)
    assert_type(color_picker("Pick a color", on_change="ignore"), str)
    assert_type(color_picker("Pick a color", on_change=my_callback), str)
```

`None` and callable already exist; keep them and add the two literals. Match `checkbox_types.py`.

Checked by `make python-types` (not pytest).

### Frontend — `ColorPicker.test.tsx`

Prefer the `st.number_input` suite strength (`NumberInput.test.tsx` ~2770–2884), adapted to `setStringValue` like `Selectbox.test.tsx`.

Rules:

- Use a **real** `WidgetStateManager` (the file already does in `getProps`).
- Flush the `scheduleFlush` macrotask (`setTimeout(0)`) **before** asserting `sendRerunBackMsg` was not called.
- Cover the **commit path**: hex fill + close (click swatch). Do not add saturation-click tests.
- Assert the **default** path (`ignoreRerun: false`) still reruns and does **not** pass `triggerRerun`.
- Assert **in-form ignore** still batches: no rerun, form pending (`formsWithPendingChanges`), rather than only checking that the flag was forwarded.
- Also: **does not commit while typing / popover still open**.

Add a `describe("on_change='ignore' mode", ...)` block. Reuse the existing hex+close interaction from `"updates its widget value when it's changed"`:

```tsx
describe("on_change='ignore' mode", () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  // Let a scheduled rerun flush before asserting whether one was sent.
  async function flushScheduledRerun(): Promise<void> {
    await act(async () => {
      await new Promise(resolve => {
        setTimeout(resolve, 0)
      })
    })
  }

  async function commitHexViaClose(
    user: ReturnType<typeof userEvent.setup>,
    newColor: string
  ): Promise<void> {
    const colorBlock = screen.getByTestId("stColorPickerBlock")
    await user.click(colorBlock)
    const colorInput = screen.getByRole("textbox")
    await user.tripleClick(colorInput)
    await user.keyboard("{backspace}")
    await user.type(colorInput, newColor)
    await user.click(colorBlock)
  }

  it("passes triggerRerun: false when ignoreRerun is true", async () => {
    const user = userEvent.setup()
    const sendRerunBackMsg = vi.fn()
    const widgetMgr = new WidgetStateManager({
      sendRerunBackMsg,
      formsDataChanged: vi.fn(),
    })
    const props = getProps({ ignoreRerun: true }, { widgetMgr })
    const setStringValueSpy = vi.spyOn(props.widgetMgr, "setStringValue")

    render(<ColorPicker {...props} />)
    setStringValueSpy.mockClear()
    sendRerunBackMsg.mockClear()

    await commitHexViaClose(user, "#e91e63")

    expect(setStringValueSpy).toHaveBeenLastCalledWith(props.element.id, "#e91e63", {
      formId: props.element.formId,
      fragmentId: undefined,
      fromUser: true,
      triggerRerun: false,
    })
    await flushScheduledRerun()
    expect(sendRerunBackMsg).not.toHaveBeenCalled()
  })

  it("does not pass triggerRerun when ignoreRerun is false", async () => {
    // Same interaction; last call must omit triggerRerun; after flush,
    // sendRerunBackMsg must have been called.
  })

  it("does not change form batching when ignoreRerun is true", async () => {
    // getProps({ ignoreRerun: true, formId: "testForm" }, { widgetMgr })
    // After hex+close: triggerRerun: false, sendRerunBackMsg not called,
    // pendingFormIds === new Set(["testForm"])
  })

  it("does not commit while typing with the popover open when ignoreRerun is true", async () => {
    const user = userEvent.setup()
    const props = getProps({ ignoreRerun: true })
    const setStringValueSpy = vi.spyOn(props.widgetMgr, "setStringValue")

    render(<ColorPicker {...props} />)
    setStringValueSpy.mockClear()

    const colorBlock = screen.getByTestId("stColorPickerBlock")
    await user.click(colorBlock)
    const colorInput = screen.getByRole("textbox")
    await user.tripleClick(colorInput)
    await user.keyboard("{backspace}")
    await user.type(colorInput, "#e91e63")

    // Popover still open — ChromePicker.onChange is local preview only.
    expect(setStringValueSpy).not.toHaveBeenCalled()
  })
})
```

Do **not** add tests in `BaseColorPicker.test.tsx`. Extra close gestures (Escape, Tab, outside click) all already funnel through the same `onChange` → `handleColorClose` → single `updateWidgetMgrState` site; hex+close is sufficient.

Run from `frontend/`:

```bash
yarn test lib/src/components/widgets/ColorPicker/ColorPicker.test.tsx
```

### E2E — extend existing scripts (do not add a new script)

Files: `e2e_playwright/st_color_picker.py` and `e2e_playwright/st_color_picker_test.py`.

**`NUM_COLOR_PICKERS` is currently 15. Bump to 16.** Snapshot tests `test_color_picker_widget_display_themed` and `test_color_picker_widget_display_layout` assert `to_have_count(NUM_COLOR_PICKERS)`. Forgetting the bump fails those tests. Individual widget snapshots should not need updates (new picker is at the bottom; ignore snapshot mismatches if they appear).

The app **already has** a Runs counter (`st.session_state.runs` / `st.write("Runs:", ...)`). Reuse it. Do not add a second counter.

**App additions** (append after the existing bound pickers so the new widget is the 16th `st.color_picker`):

```python
# --- on_change="ignore" color picker ---
ignore_color = st.color_picker(
    "Ignore change color picker",
    value="#ff0000",
    key="ignore_color",
    on_change="ignore",
    bind="query-params",
)
st.write("Ignore color value:", ignore_color)

if st.button("Apply ignore color", key="apply_ignore_color"):
    st.write("Applied ignore color value:", ignore_color)
```

That is **one** extra color picker → count 16. The button is not a color picker.

**One aggregated scenario** in `st_color_picker_test.py` (mirror `test_number_input_on_change_ignore` + color-picker hex+close, not saturation click):

```python
def test_color_picker_on_change_ignore(app: Page):
    """Test that on_change='ignore' suppresses rerun, updates bound query
    params on popover close (not while typing), and sends the buffered
    value on the next rerun.
    """
```

Scenario steps:

1. **Initial:** `Runs: 1`. Python markdown `Ignore color value:` is `#ff0000`. URL does **not** contain `ignore_color` (value equals default).
2. **Open + type, popover still open (no commit):** `get_color_picker(app, "Ignore change color picker")` → click `stColorPickerBlock` → fill hex `#00ff00` on `stColorPickerPopover` `input`. Do **not** close. `wait_for_app_run(app)` after this non-rerunning action. Assert `Runs: 1` still, `Runs: 2` not visible, URL still has no `ignore_color`, Python still `#ff0000`. Prefer hex fill, **not** saturation-click coordinates (Firefox-skipped elsewhere for that reason).
3. **Commit = popover close:** click the label `"Ignore change color picker"` or click the swatch again (both are existing close gestures in this file). `wait_for_app_run(app)` again (intentional: gives a spurious rerun a chance to land). Assert:
   - `Runs: 1` still visible; `Runs: 2` not visible.
   - Python still `Ignore color value: #ff0000`.
   - URL **now** has `ignore_color=%2300ff00` (use `expect(app).to_have_url(re.compile(r"[?&]ignore_color=%2300ff00"))`, same encoding as existing bound-color tests).
   - Never hardcode `localhost` URLs. Use `app` / `build_app_url` / `app_base_url` only if navigating; this scenario can stay on the loaded `app` and use `app.reload()` for restore.
4. **Button delivers buffered value:** click `get_by_role("button", name="Apply ignore color", exact=True)`. `wait_for_app_run(app)`. Python shows `Ignore color value: #00ff00` and `Applied ignore color value: #00ff00`.
5. **Reload restores bound value:** `app.reload()`; `wait_for_app_loaded(app)`. UI/Python show `#00ff00`. URL still has the bound param.

Imports already present: `re`, `Page`, `expect`, `wait_for_app_loaded`, `wait_for_app_run`, `expect_prefixed_markdown`, `get_color_picker`. Add nothing else unless a helper is missing.

Do **not** mark this test `@pytest.mark.skip_browser("firefox")`. Hex fill + close works in Firefox; saturation click does not.

Run:

```bash
make run-e2e-test st_color_picker_test.py
```

Ignore snapshot mismatches. Do not use `uv run pytest` on `e2e_playwright/` (policy: use `make run-e2e-test`).

If frontend logic changed, run `make frontend-fast` before e2e (or rely on the e2e target's frontend build).

---

## Verification (after implementation)

From repo root:

```bash
make protobuf   # already done in step 2; rerun if proto tweaked
uv run pytest lib/tests/streamlit/elements/color_picker_test.py
make python-types   # or at least the color_picker typing file via the usual type check
# frontend tests from frontend/:
#   yarn test lib/src/components/widgets/ColorPicker/ColorPicker.test.tsx
make run-e2e-test st_color_picker_test.py
make check
```

PR metadata (Phase 5, not this plan's job): title ``[feature] Add `on_change="ignore"` mode to st.color_picker`` (≤63 chars), labels `change:feature` and `impact:users`. Do **not** `Closes #5827` or `#14787`.

---

## What NOT to do

- Do **not** implement sibling widgets (`camera_input`, `audio_input`, `data_editor`, `feedback`, `text_area`, etc.).
- Do **not** add new commit sites. Do **not** commit on `ChromePicker.onChange` / drag / hex keystroke.
- Do **not** change `BaseColorPicker.tsx` or `BaseColorPicker.test.tsx`.
- Do **not** pass `ignore_rerun` into `compute_and_register_element_id`.
- Do **not** keep overwriting `on_change` with `validate_on_change_mode`'s return value; keep the original for the `ignore_rerun` proto check.
- Do **not** leave `supported_modes=()`. After the change, `"ignore"` must be `StreamlitValueError`-valid for unknown strings, **not** `unsupported-on-change-mode`.
- Do **not** add `@overload`s. Color picker has a single public method.
- Do **not** make color picker clearable. Do **not** change `persist_state`.
- Do **not** extract a new shared `on_change` helper. Copy the per-widget block.
- Do **not** change `InputInstructions` copy.
- Do **not** add a new e2e script. Extend `st_color_picker.py` / `st_color_picker_test.py` only.
- Do **not** forget `NUM_COLOR_PICKERS = 15` → `16`.
- Do **not** use saturation-click coordinates in the ignore e2e (Firefox-skipped).
- Do **not** hardcode `localhost` URLs.
- Do **not** skip `wait_for_app_run` after non-rerunning actions.
- Do **not** update `lib/streamlit/.agents/skills/developing-with-streamlit/` — this is **not** the last remaining spec widget (`camera_input`, `audio_input`, `data_editor`, `feedback` remain).
- Do **not** `Closes #5827` or `#14787` on the PR.

---

## Gotchas (implementer checklist)

- Today's `supported_modes=()` means `"ignore"` raises **unsupported-on-change-mode**, not `StreamlitValueError`. Tests must assert the new valid-mode error text (`'rerun'`, `'ignore'`, callback).
- Default `None` → `"rerun"` on **both** `color_picker` and `_color_picker`.
- Shared `BaseColorPicker` is used for preview + dismiss. Ignore-rerun belongs **only** in `ColorPicker.tsx`.
- `NUM_COLOR_PICKERS = 15` will break snapshot **count** assertions if not bumped.
- Firefox: don't use saturation-click coordinates.
- `persist_state` already exists — leave it.
- Color picker **has** `bind`; the docstring **and** e2e must include the ignore-mode URL paragraph / assertions.
- `handleColorClose` is the only user commit; all popover-close gestures share it. One frontend hex+close test covers the write site.
- Mount still writes `fromUser: false` without `triggerRerun`; mockClear spies after render before asserting user commits.
- Forms: `WidgetStateManager` ignores `triggerRerun` inside forms; still assert pending form batching, not only the flag.
- `make protobuf` is required before Python/frontend compile against `ignore_rerun` / `ignoreRerun`.
