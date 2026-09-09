# Implementation plan: `on_change="ignore"` for `st.multiselect`

Phase 2 research for spec `specs/2026-04-14-on-change-modes`. **This PR implements only `st.multiselect`.** Do not implement remaining widgets (radio, checkbox, toggle, text_area, date_input, etc.). Do not close GitHub issue [#5827](https://github.com/streamlit/streamlit/issues/5827).

Primary template: `st.selectbox` (#16862). Copy that pattern unless a multiselect-specific detail below says otherwise.

---

## 1. Feature requirements (scoped to `st.multiselect`)

From `specs/2026-04-14-on-change-modes/product-spec.md`:

Extend `st.multiselect`'s `on_change` from a callback-or-`None` to a mode union:

```python
on_change: WidgetCallback | Literal["rerun", "ignore"] | None = "rerun"
```

| Value | Triggers rerun | Executes callback | Behavior |
| --- | --- | --- | --- |
| `"rerun"` (documented default) | Yes | No | Current behavior: commit → rerun |
| `None` | Yes | No | Backwards-compat alias for `"rerun"`; do not use in new docs/examples |
| `"ignore"` | No | No | UI updates; value buffered in frontend `WidgetStateManager` until the next rerun; no callback |
| callable | Yes | Yes | Rerun + callback (current callback behavior) |

**`"ignore"` behavior:**

1. User **commits** a new selection (see commit list below). Filtering/typing alone is not a commit.
2. Frontend UI updates immediately (chips, dropdown selection).
3. Value is stored in frontend widget state only. No `BackMsg` rerun is scheduled.
4. Python still sees the previous value until something else reruns the script (button, another widget, `st.rerun()`, etc.).
5. On that next rerun, the buffered value is sent and becomes the return value / `st.session_state[key]`.
6. If `bind="query-params"`, the URL updates **immediately on commit**, the same as widgets inside a form. Python still does not receive the value until the next rerun. Reload/share uses the updated URL.
7. Unbound ignored values live in browser memory only and are lost on refresh. Bound values survive via the URL.
8. `"ignore"` is allowed inside `st.form`. The form already batches until submit; `ignore_rerun` is a no-op for timing. Do not raise. Still set the proto flag (`ignore_rerun=True`) like selectbox.

**Multiselect commits** (these must honor `on_change="ignore"`):

- Selecting an option (click)
- Confirming with Enter (first visible row, hovered row, or RAC-focused row)
- Select all / Select X matches
- Removing a chip (X button, Delete/Backspace on a focused tag, Backspace on empty filter input removing the last tag)
- Clearing all
- Adding a new option when `accept_new_options=True`

**Not a commit:** typing or filtering in the combobox. Do not write widget state, do not update the URL, do not rerun.

**Out of scope for this PR:**

- Trigger widgets (`st.button`, `st.chat_input`, `st.form_submit_button`, `st.menu_button`)
- Any other stateful widget in the spec's Affected Widgets list
- Closing #5827 (remaining widgets still need the same treatment)
- Changing documented default **runtime** behavior except the type/signature default `"rerun"` (same as slider, text_input, number_input, select_slider, selectbox). `None` remains a rerun alias.

---

## 2. Relevant existing patterns

### Architecture (already built; do not reimplement)

- Script is rerun-driven. `on_change="ignore"` is the existing exception: frontend buffers, no `BackMsg` until another interaction. See `.claude/skills/understanding-streamlit-architecture/SKILL.md` (glossary + execution model).
- Widget registration: `register_widget(...)` in `lib/streamlit/runtime/state/` stores deserializer/serializer, callback, and `value_type`. Multiselect already uses `value_type="string_array_value"`. See `references/backend.md` (SessionState / `register_widget`).
- Frontend `WidgetStateManager` (`frontend/lib/src/WidgetStateManager.ts`):
  - `Source.triggerRerun` defaults to `fromUser` via `shouldTriggerRerun`.
  - `onWidgetValueChanged`: forms batch; otherwise `triggerRerun: false` skips `scheduleFlush`.
  - `maybeSyncValueToUrl` runs on **user** changes even when `triggerRerun` is false (and even inside forms). Covered by `WidgetStateManager.test.ts` (`URL sync is independent of triggerRerun`).
  - `setStringArrayValue` already calls both `onWidgetValueChanged` and `maybeSyncValueToUrl`. Passing `triggerRerun: false` is sufficient for ignore + URL sync.
- Array URL encoding: multiselect registers `queryParamBinding` with `valueType: "string_array_value"`, `clearable: true`, `urlFormat: "repeated"`. URL looks like `?tags=Red&tags=Blue`. `convertToUrlValue` for `string_array_value` returns the string array (empty strings filtered). Existing e2e around `e2e_playwright/st_multiselect_test.py` ~850–1047 (`test_multiselect_query_param_*`).

Shared Python plumbing (do not modify):

- `OnChangeMode: TypeAlias = Literal["rerun", "ignore"]` in `lib/streamlit/runtime/state/common.py`
- `validate_on_change_mode(on_change)` in the same file — accepts `None`, callable, `"rerun"`, `"ignore"`; raises `StreamlitValueError` otherwise (including non-string non-callables such as `[]`)
- Re-exported from `lib/streamlit/runtime/state/__init__.py`

### Selectbox template (copy this)

**Backend** `lib/streamlit/elements/widgets/selectbox.py`:

- Type: `on_change: WidgetCallback | OnChangeMode | None = "rerun"` on overloads, public method, and `_selectbox`.
- Imports `OnChangeMode`, `validate_on_change_mode` from `streamlit.runtime.state` (runtime, not `TYPE_CHECKING`).
- Early in `_selectbox`:
  1. `validate_on_change_mode(on_change)`
  2. `on_change_callback: WidgetCallback | None = on_change if callable(on_change) else None`
  3. Pass **`on_change_callback`** (not the mode string) to `check_widget_policies` and `register_widget(..., on_change_handler=on_change_callback)`
  4. `if isinstance(on_change, str) and on_change == "ignore": selectbox_proto.ignore_rerun = True`
- Why extract the callback: `check_callback_rules` treats any non-`None` `on_change` as a form-forbidden callback. Passing `"ignore"` (truthy) would raise `StreamlitInvalidFormCallbackError` inside `st.form`. `register_widget` must only receive a callable or `None`.
- Docstring: full `on_change : callable, "rerun", "ignore", or None` block; bind section has a dedicated `When on_change="ignore"` paragraph. Copy tone; adapt commit verbs to multiselect.

**Proto** `proto/streamlit/proto/Selectbox.proto`:

```
  // Set by on_change="ignore": do not schedule a rerun; buffer the value until
  // the next rerun. Bound widgets still update the URL when the value is
  // committed. Inside a form, this flag has no effect because the form batches
  // values until submit.
  bool ignore_rerun = 16;
```

**Python tests** `lib/tests/streamlit/elements/selectbox_test.py` → `SelectboxOnChangeModeTest`:

- parameterized proto field: `"ignore"` → `True`; `"rerun"` / `None` / callable → `False`
- invalid string `"invalid"` raises `StreamlitValueError` mentioning `on_change`, `'rerun'`, `'ignore'`, `a callback function`
- non-string non-callable (`[]`) raises `StreamlitValueError`
- `"ignore"` inside `st.form` does not raise; proto still has `ignore_rerun is True` (`get_delta_from_queue(1)` because the form block is delta 0)

**Typing** `lib/tests/streamlit/typing/selectbox_types.py`: `assert_type` for `None`, `"rerun"`, `"ignore"`, `lambda: None`.

**Frontend** `frontend/lib/src/components/widgets/Selectbox/Selectbox.tsx` — single sink:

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

Omit `triggerRerun` when `ignoreRerun` is false so default `fromUser` delivery is unchanged.

**Vitest** `Selectbox.test.tsx` `describe("on_change='ignore' mode")`:

- `flushScheduledRerun()` (`act` + `setTimeout(0)`) before asserting `sendRerunBackMsg`
- pass `triggerRerun: false` when `ignoreRerun` is true; `sendRerunBackMsg` not called
- do **not** pass `triggerRerun` when `ignoreRerun` is false; `sendRerunBackMsg` called
- form: still batches (`pendingFormIds` has the form id); still forwards `triggerRerun: false`; no rerun
- keystroke/filter does not call the setter
- extra commit paths: clear click; Enter with `acceptNewOptions`

Selectbox vitest does **not** assert URL `replaceState` at the widget layer; URL+ignore is covered by E2E + `WidgetStateManager.test.ts`. For multiselect, add E2E URL assertions (repeated params) and a widget-level URL test if cheap; do not re-test `WidgetStateManager`.

**E2E** `e2e_playwright/st_selectbox.py` / `st_selectbox_test.py` `test_selectbox_on_change_ignore`:

- session `runs` counter + `st.write("Runs:", ...)`
- widget with `on_change="ignore"`, `key=...`, `bind="query-params"`
- Apply button to force the next rerun
- filter does not commit (Python + URL unchanged, runs stay 1)
- option commit: UI new, Python old, URL updated, runs still 1
- Apply: runs 2, Python sees new value
- reload: bound value persists from URL

### NumberInput difference (do not copy the extra abstraction)

`frontend/lib/src/components/widgets/NumberInput/utils.ts` `updateWidgetMgrState` uses the same `...(element.ignoreRerun ? { triggerRerun: false } : {})` spread, then switches `setIntValue` vs `setDoubleValue`. Multiselect has **one** setter (`setStringArrayValue`). **Inline the spread in `Multiselect.tsx`'s `updateWidgetMgrState`**, like Selectbox. Do not add a new utils helper.

### Multiselect current state (gap)

- `lib/streamlit/elements/widgets/multiselect.py`: `on_change: WidgetCallback | None = None` on overloads, `multiselect`, and `_multiselect`. Passes `on_change` straight into `check_widget_policies` / `register_widget`. No `validate_on_change_mode`. No proto flag. Docstring is still `on_change : callable`.
- `proto/streamlit/proto/MultiSelect.proto`: `// Next: 19` — **add `bool ignore_rerun = 19`**, then `// Next: 20`. Copy the selectbox comment verbatim.
- `frontend/lib/src/components/widgets/Multiselect/Multiselect.tsx` `updateWidgetMgrState` calls `widgetMgr.setStringArrayValue` with `{ formId, fragmentId, fromUser }` only.
- Typing file already exists: `lib/tests/streamlit/typing/multiselect_types.py` (add `on_change` mode assertions; do not create a new file).
- E2E: `e2e_playwright/st_multiselect.py` / `st_multiselect_test.py`. `MULTISELECT_COUNT = 38` — increment by 1 when adding the ignore widget. Helpers: `get_multiselect` in `e2e_playwright/shared/app_utils.py`; `select_for_multiselect` / `remove_from_multiselect` in `st_multiselect_test.py`. Prefer those helpers over inventing new ones. `select_for_multiselect` already `wait_for_app_run`s; the ignore test should still extra-settle like selectbox to catch a delayed rerun.

### Skills

`lib/streamlit/.agents/skills/AGENTS.md`: niche params should **not** get a dedicated section. `on_change="ignore"` is already documented generically in `references/performance.md` (`Skip reruns on individual widgets`). **Do not** add a dedicated section to `references/selection-widgets.md`. Mention only if it fits naturally (it does not). No skill file changes.

Architecture skill already mentions ignore-mode widgets; no update for adding a proto field to one existing widget.

---

## 3. Files to create or modify

### Modify — proto

| File | Change |
| --- | --- |
| `proto/streamlit/proto/MultiSelect.proto` | Add `bool ignore_rerun = 19` with the selectbox comment. Update `// Next: 19` → `// Next: 20`. Field 7 stays reserved. |

No `Element.proto` change (MultiSelect is already in the `oneof`).

Then **`make protobuf`** (generates Python `MultiSelect_pb2` and TS `ignoreRerun` on `MultiSelect`).

### Modify — backend

| File | Change |
| --- | --- |
| `lib/streamlit/elements/widgets/multiselect.py` | Types, docstring, validate/extract callback, set `proto.ignore_rerun`, pass callback into policies/register. |

### Modify — Python tests

| File | Change |
| --- | --- |
| `lib/tests/streamlit/elements/multiselect_test.py` | Add `MultiselectOnChangeModeTest` (copy `SelectboxOnChangeModeTest`; call `st.multiselect`). `StreamlitValueError` is already imported. |
| `lib/tests/streamlit/typing/multiselect_types.py` | Add `assert_type` cases for `on_change` modes (file exists). |

### Modify — frontend

| File | Change |
| --- | --- |
| `frontend/lib/src/components/widgets/Multiselect/Multiselect.tsx` | Spread `triggerRerun: false` in `updateWidgetMgrState` when `element.ignoreRerun`. |

### Modify — frontend tests

| File | Change |
| --- | --- |
| `frontend/lib/src/components/widgets/Multiselect/Multiselect.test.tsx` | New `describe("on_change='ignore' mode")` mirroring Selectbox, plus multiselect-specific commit paths (chip remove, select-all). |

### Modify — E2E

| File | Change |
| --- | --- |
| `e2e_playwright/st_multiselect.py` | Run counter, ignore widget + bind, Apply button. |
| `e2e_playwright/st_multiselect_test.py` | `test_multiselect_on_change_ignore`; bump `MULTISELECT_COUNT` 38 → 39. |

### Do not create

- `multiselect_types.py` (exists)
- New frontend utils helper
- Changes to `WidgetStateManager.ts`, `useBasicWidgetState.ts`, `validate_on_change_mode`, other widgets, `selection-widgets.md`

### Do not modify (plumbing already sufficient)

- `frontend/lib/src/WidgetStateManager.ts` / `.test.ts`
- `lib/streamlit/runtime/state/common.py`
- `frontend/lib/src/components/core/Block/ElementNodeRenderer.tsx`
- `e2e_playwright/shared/app_utils.py` (`get_multiselect` is enough)
- Bundled agent skills under `lib/streamlit/.agents/skills/`

---

## 4. Implementation steps (in order)

### Step 1 — Proto

In `proto/streamlit/proto/MultiSelect.proto`, after `optional int32 select_all = 18;`:

```
  // Set by on_change="ignore": do not schedule a rerun; buffer the value until
  // the next rerun. Bound widgets still update the URL when the value is
  // committed. Inside a form, this flag has no effect because the form batches
  // values until submit.
  bool ignore_rerun = 19;
  // Next: 20
```

Remove the old `// Next: 19`.

### Step 2 — `make protobuf`

Run `make protobuf` so Python `ignore_rerun` and TS `ignoreRerun` exist before backend/frontend compile.

### Step 3 — Backend (`multiselect.py`)

Mirror `selectbox.py` / `_selectbox`.

**Imports** (runtime, matching selectbox; drop the `TYPE_CHECKING` import of `WidgetCallback` / `WidgetArgs` / `WidgetKwargs` if they move to the runtime import):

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

**Signatures** (all 3 overloads, `multiselect`, `_multiselect`):

```python
on_change: WidgetCallback | OnChangeMode | None = "rerun",
```

**Docstring — `on_change`:** copy selectbox's block; replace "selectbox" with "multiselect"; list multiselect commits:

- `"rerun"` (default): rerun when the user **commits** a new value (selecting or removing options, select-all / select matches, clearing, adding a new option when `accept_new_options=True`). Filtering or typing alone does not commit.
- `"ignore"`: no rerun on commit; UI still updates; value available on the next rerun triggered by something else; ignored commits held in the browser and lost on refresh unless `bind="query-params"`; inside `st.form` this has no effect because the form already defers commits until submit.
- callable: rerun + callback before the rest of the app.
- `None`: same as `"rerun"`; backwards compatibility; shouldn't be used.

**Docstring — `bind`:** keep existing repeated-param / empty / invalid / `max_selections` / `accept_new_options` wording. Add selectbox's ignore paragraph, adapted:

> When `on_change="ignore"`, the URL is updated as soon as the value is committed (selecting or removing options, select-all, clearing, or adding a new option); typing or filtering alone does not update it. As with widgets inside a form, the URL can show a value that Python hasn't received yet. Python receives the new value on the next rerun, so a page load or share uses the updated URL value.

**`_multiselect` body** immediately after `key = to_key(key)`:

```python
validate_on_change_mode(on_change)

on_change_callback: WidgetCallback | None = (
    on_change if callable(on_change) else None
)

check_widget_policies(
    self.dg,
    key,
    on_change_callback,  # NOT on_change
    default_value=default,
)
```

After query-param key assignment (`proto.query_param_key`), before serde:

```python
if isinstance(on_change, str) and on_change == "ignore":
    proto.ignore_rerun = True
```

`register_widget(..., on_change_handler=on_change_callback, ...)`.

Do not put `on_change` / ignore into `compute_and_register_element_id` (selectbox does not; changing the mode must not reset identity).

### Step 4 — Python unit tests

Add at the end of `lib/tests/streamlit/elements/multiselect_test.py`:

```python
class MultiselectOnChangeModeTest(DeltaGeneratorTestCase):
    """Test on_change mode functionality (rerun, ignore, callable)."""
```

Cases (copy selectbox; widget is `st.multiselect("the label", ("a", "b"), on_change=...)`; proto via `self.get_delta_from_queue().new_element.multiselect`):

1. `test_on_change_mode_sets_ignore_rerun_proto_field` — parameterized `("ignore", True)`, `("rerun", False)`, `("none", None, False)`, `("callback", lambda: None, False)`.
2. `test_on_change_invalid_mode_raises_exception` — `"invalid"`.
3. `test_on_change_non_string_value_raises_exception` — `[]` with `# type: ignore[arg-type]`.
4. `test_on_change_ignore_allowed_inside_form` — `@patch("streamlit.runtime.Runtime.exists", MagicMock(return_value=True))`; `with st.form("form"):`; `get_delta_from_queue(1)`.

Run: `uv run pytest lib/tests/streamlit/elements/multiselect_test.py`

### Step 5 — Typing tests

In `lib/tests/streamlit/typing/multiselect_types.py`, next to bind/wrap/select_all checks:

```python
# Check on_change parameter modes
assert_type(multiselect("foo", [1, 2, 3], on_change=None), list[int])
assert_type(multiselect("foo", [1, 2, 3], on_change="rerun"), list[int])
assert_type(multiselect("foo", [1, 2, 3], on_change="ignore"), list[int])
assert_type(multiselect("foo", [1, 2, 3], on_change=lambda: None), list[int])
assert_type(
    multiselect("foo", [1, 2, 3], accept_new_options=True, on_change="ignore"),
    list[int | str],
)
```

Keep `on_multiselect_change` in the combined-kwargs example (callable still valid).

### Step 6 — Frontend

In `Multiselect.tsx`, `updateWidgetMgrState` (the **only** `widgetMgr` write in this file):

```ts
const updateWidgetMgrState = (
  element: MultiSelectProto,
  widgetMgr: WidgetStateManager,
  valueWithSource: ValueWithSource<MultiselectValue>,
  fragmentId: string | undefined
): void => {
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

Do not pass `triggerRerun: true` when ignore is off — omit the key.

`useBasicWidgetState` always routes `setValueWithSource` through this helper. One spread covers every commit path (audit in §5).

### Step 7 — Vitest

Add `describe("on_change='ignore' mode")` in `Multiselect.test.tsx` (new top-level describe, like Selectbox, with `convertRemToPx` mock in `beforeEach` if not inherited — the main suite mocks it; this describe should too).

Reuse `getProps({ ignoreRerun: true, default: [] }, { widgetMgr })`. Spy `setStringArrayValue`. Construct `WidgetStateManager` with `sendRerunBackMsg` / `formsDataChanged` like Selectbox.

Include `flushScheduledRerun()` helper (copy from Selectbox.test.tsx).

Concrete cases: see §6.

Run: `cd frontend && yarn test lib/src/components/widgets/Multiselect/Multiselect.test.tsx`

### Step 8 — E2E

**`e2e_playwright/st_multiselect.py`** — append after wrap section (or immediately before wrap if snapshots get crowded; selectbox placed ignore near the end, before a sidebar regression). Recommended: end of file, after wrap widgets, so existing snapshots are unaffected:

```python
# --- on_change="ignore" multiselect ---
# Run counter so test_multiselect_on_change_ignore can detect an unexpected rerun.
if "runs" not in st.session_state:
    st.session_state.runs = 0
st.session_state.runs += 1
st.write("Runs:", st.session_state.runs)

ignore_multi = st.multiselect(
    "Ignore change multiselect",
    ["alpha", "beta", "gamma"],
    key="ignore_multi",
    on_change="ignore",
    bind="query-params",
)
st.write("Ignore multiselect value:", ignore_multi)

if st.button("Apply ignore multiselect", key="apply_ignore_multiselect"):
    st.write("Applied ignore multiselect value:", ignore_multi)
```

Empty default (multiselect default) so initial URL omits `ignore_multi` (value equals default `[]`).

**`e2e_playwright/st_multiselect_test.py`:**

- `MULTISELECT_COUNT = 39`
- `test_multiselect_on_change_ignore` modeled on `test_selectbox_on_change_ignore`:
  - `Runs: 1`; Python value empty (`[]`)
  - URL has no `ignore_multi=`
  - Type a filter (`get_multiselect(...).locator("input")` fill `"be"`) — no commit, runs still 1, Python still `[]`, URL unchanged
  - Escape to close dropdown (`_close_dropdown` or Escape + dropdown not visible)
  - `select_for_multiselect(app, "Ignore change multiselect", "beta", True)` then extra `wait_for_app_run`
  - runs still 1; chip/UI shows beta; Python still `[]`; URL matches `[?&]ignore_multi=beta`
  - click Apply; `wait_for_app_run`; `Runs: 2`; Python/applied text show `beta` / `['beta']` (assert the exact `st.write` rendering; use `expect_prefixed_markdown` or `get_by_text` like selectbox)
  - `app.reload()` + `wait_for_app_loaded`; UI + Python still beta (bound persist)

Do not add extra e2e widgets for select-all / accept_new_options; vitest covers those commit paths. One e2e test like selectbox.

Run: `make run-e2e-test e2e_playwright/st_multiselect_test.py` (or the project’s equivalent targeted Playwright invocation).

### Step 9 — Autofix

`make autofix`, then `make check` if required by the implementing-feature skill.

---

## 5. Key decisions and trade-offs

### Single `triggerRerun: false` is sufficient (commit-path audit)

Production `widgetMgr` writes in `Multiselect.tsx`: **only** `updateWidgetMgrState` → `setStringArrayValue`. No other `widgetMgr.set*` calls.

All commits go through `setValueWithSource` → `useBasicWidgetState` → `updateWidgetMgrState`:

| User action | Handler | Commits via |
| --- | --- | --- |
| Option click (RAC `onChange`) | `handleChange` normal toggle | `setValueWithSource` |
| Select all / Select X matches | `handleChange` bulk-action branch | `setValueWithSource` |
| Add new option (`CREATABLE_ID`) | `handleChange` creatable branch | `setValueWithSource` |
| Enter with no RAC focusedKey (hovered or first row) | `handleInputKeyDownCapture` → `handleChange([targetId])` | `setValueWithSource` |
| Chip X click | `handleTagGroupRemove` | `setValueWithSource` |
| Delete/Backspace on focused tag | `handleTagKeyDown` → `handleTagGroupRemove` | `setValueWithSource` |
| Backspace on empty filter (remove last tag) | `handleInputKeyDownCapture` | `setValueWithSource` |
| Clear all | `handleClearAll` | `setValueWithSource` |

**Non-commit (must stay that way):**

- `handleInputChange` / filter typing — local `inputValue` only
- `handleOpenChange` / Escape — clear filter, no widget write
- Ctrl/Cmd+A, arrow navigation, open button, container click to focus

Tests that call `widgetMgr.setStringArrayValue` directly are **test-only** (session_state simulation), not production paths.

**Decision:** do not thread `triggerRerun` into each handler. One spread in `updateWidgetMgrState`.

### Do not extract a NumberInput-style helper

NumberInput needs a shared helper because INT vs FLOAT pick different setters. Multiselect has one setter. Keep the Selectbox inline spread.

### Pass callback, not mode string, into policies/register

Same as selectbox. `"ignore"` inside a form must not look like a callback. `"rerun"` must not be registered as `on_change_handler`.

### Proto default false / only set True on ignore

Protobuf `bool` defaults to false. Match selectbox: only assign `proto.ignore_rerun = True` for `"ignore"`. Do not explicitly set False.

### Type default `"rerun"`, runtime `None` still reruns

Signature default changes `None` → `"rerun"` like other shipped widgets. `validate_on_change_mode` accepts `None`. Proto `ignore_rerun` stays false. No user-visible runtime break for callers who omit `on_change` or pass `None`.

### E2E uses bind + Apply, not a second ignore widget

Same as selectbox: one bound ignore widget proves (a) no rerun, (b) URL updates on commit, (c) Apply delivers the buffer, (d) reload restores from URL. Repeated array encoding is the only extra assertion (`ignore_multi=beta`, not a scalar-only format).

### Forms: flag on proto, timing unchanged

Frontend `WidgetStateManager` ignores `triggerRerun` inside forms (`onWidgetValueChanged` takes the form branch first). Still set proto + still pass `triggerRerun: false` so the widget does not special-case forms. Vitest asserts pending form ids still update.

### Skills / docs beyond the docstring

No `selection-widgets.md` section. Docstring is the API contract for this PR (product spec: update affected widget docstrings). Public docs site is generated from docstrings.

### Do not close #5827

This is widget N of many. PR description should reference the spec and issue but **must not** use `Closes #5827`.

---

## 6. Test strategy

### Python unit tests (`MultiselectOnChangeModeTest`)

| Case | Expect |
| --- | --- |
| `on_change="ignore"` | `c.ignore_rerun is True` |
| `"rerun"`, `None`, `lambda: None` | `c.ignore_rerun is False` |
| `on_change="invalid"` | `StreamlitValueError`; message contains `on_change`, `'rerun'`, `'ignore'`, `a callback function` |
| `on_change=[]` | `StreamlitValueError`; message contains `on_change` |
| `on_change="ignore"` inside `st.form` | no raise; `ignore_rerun is True` |

Existing callback / stable-id tests that pass `on_change=lambda: None` stay valid.

### Typing tests

`assert_type` for `None` / `"rerun"` / `"ignore"` / callable, including `accept_new_options=True` still returning `list[int \| str]`.

### Frontend vitest (`on_change='ignore' mode`)

Mirror Selectbox; use `setStringArrayValue` instead of `setStringValue`. Use `default: []` when the test needs a clean selection (default `[0]` already selects `"a"`).

| Case | Interaction | Expect |
| --- | --- | --- |
| pass `triggerRerun: false` when `ignoreRerun` is true | Open + click option `"b"` (existing “select multiple options” pattern: type/filter + click option, or Open + click role option) | Last `setStringArrayValue` includes `triggerRerun: false`; after `flushScheduledRerun`, `sendRerunBackMsg` **not** called |
| do **not** pass `triggerRerun` when `ignoreRerun` is false | Same click | Source object is `{ formId, fragmentId, fromUser: true }` only; `sendRerunBackMsg` **called** |
| form batching unchanged | `formId: "testForm"`, `ignoreRerun: true` | setter still gets `triggerRerun: false`; no rerun; `formsWithPendingChanges` contains `"testForm"` |
| do not commit on keystroke | type `"b"` into combobox, do not click/Enter | `setStringArrayValue` **not** called after mount-clear (filter only). Match existing test “selects typed filter text with Ctrl+A…” which already asserts no setter on type |
| clear all | `ignoreRerun: true`, select then click `Clear all` | last call `[]` with `triggerRerun: false`; no rerun |
| chip remove | default `[0]` (`"a"`), click `Remove a` | last call `[]` (or remaining tags) with `triggerRerun: false`; no rerun |
| select-all / Enter first row | `default: []`, Open + Enter (existing “commits the first visible row on Enter”) | `["a","b","c"]` with `triggerRerun: false`; no rerun |
| accept_new_options Enter | `acceptNewOptions: true`, `selectAll: 0` so Enter creates the typed value (see existing “selects the first match…” / type unique string + Enter), or click `Add: …` | new string in array, `triggerRerun: false`; no rerun |
| query-param URL update | `queryParamKey: "ignore_multi"`, `ignoreRerun: true`, `default: []`, pick `"b"` | `sendRerunBackMsg` not called; `fromUser: true` so URL sync runs. Prefer asserting `window.history.replaceState` or the resulting search string contains `ignore_multi=b`. If jsdom history is awkward, E2E is the source of truth — do not expand `WidgetStateManager` tests. |

Mount still calls `setStringArrayValue` with `fromUser: false` (no `triggerRerun`). Tests must `mockClear()` after render like Selectbox.

Existing tests that assert the 3-field source object remain correct when `ignoreRerun` is unset/false.

### E2E (`test_multiselect_on_change_ignore`)

| Step | Expect |
| --- | --- |
| Load | `Runs: 1`; ignore value empty; no `ignore_multi=` in URL |
| Filter `"be"` without selecting | Input shows `be`; runs 1; Python empty; URL unchanged |
| Escape | Dropdown closed |
| Select `"beta"` | UI chip `beta`; runs 1 (not 2); Python still empty; URL `[?&]ignore_multi=beta` (repeated format; single value is one param) |
| Click Apply | `Runs: 2`; Python / Applied markdown include `beta` |
| Reload | Input/chips + Python still `beta` (bound persist) |

Helpers: `get_multiselect`, `select_for_multiselect`, `wait_for_app_run`, `wait_for_app_loaded`. Do not change `get_multiselect`.

Optional (only if cheap, not required for parity): second selection `gamma` → `ignore_multi=beta&ignore_multi=gamma` still without a rerun. Selectbox only commits one option; **one option is enough**.

### What not to test here

- `WidgetStateManager` `triggerRerun` matrix (already tested)
- Other widgets
- AppTest framework changes
- Snapshot of the new ignore widget (not visually interesting; selectbox did not snapshot ignore)

---

## 7. What NOT to do

- **Do not close #5827.** Issue stays open until every affected widget ships. Do not use `Closes #5827` / `Fixes #5827` in the PR.
- **Do not change other widgets** (radio, checkbox, toggle, text_area, date_input, time_input, file_uploader, color_picker, camera_input, audio_input, data_editor, feedback, slider, text_input, number_input, select_slider, selectbox).
- **Do not change documented default runtime behavior** except the type/signature default `"rerun"` (callers who omit `on_change` still rerun; `None` still reruns).
- **Do not** pass the mode string into `check_widget_policies` or `register_widget`.
- **Do not** schedule a rerun on filter/keystroke.
- **Do not** skip URL updates when `bind="query-params"` and ignore (WSM already does this if `fromUser: true`).
- **Do not** special-case forms in the widget (no “if formId, skip triggerRerun”). WSM owns that.
- **Do not** add `on_change` to element-id identity (`compute_and_register_element_id`).
- **Do not** add a dedicated `selection-widgets.md` section or new skill page.
- **Do not** invent a shared frontend helper; inline like Selectbox.
- **Do not** modify `WidgetStateManager.ts`, `OnChangeMode`, or `validate_on_change_mode`.
- **Do not** add `ignore_rerun` to `Element.proto`.
- **Do not** increment `MULTISELECT_COUNT` by more than the number of new `st.multiselect` calls (one).
- **Do not** implement remaining spec widgets “while we’re here.”

---

## Implementation checklist (Phase 3)

1. Proto field `ignore_rerun = 19` + comment; Next 20
2. `make protobuf`
3. `multiselect.py` types, docstring, validate, callback extract, proto flag, register
4. `MultiselectOnChangeModeTest` + typing assertions
5. `Multiselect.tsx` `updateWidgetMgrState` spread
6. Vitest ignore describe
7. E2E script + `test_multiselect_on_change_ignore` + count 39
8. `make autofix`
