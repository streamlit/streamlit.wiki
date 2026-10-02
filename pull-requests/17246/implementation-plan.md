# Implementation plan: `on_change="ignore"` for `st.camera_input`

Phase 2 research for spec `specs/2026-04-14-on-change-modes/product-spec.md` (GitHub #5827).
This PR implements **only** `st.camera_input`. Closest analog: `st.file_uploader` (PR #17172). Most recent simple widget: `st.color_picker` (PR #17209).

Do not add `bind` / `query_param_key` / `persist_state`. Camera input does not support them today.

---

## 1. Feature requirements (scoped to `st.camera_input`)

Allow `st.camera_input(..., on_change="ignore")` to suppress the script rerun when the user captures or clears a photo, while still:

1. Updating the webcam UI immediately (preview / Clear photo / Take Photo).
2. **Uploading the JPEG to the server immediately** (same as `st.file_uploader`). Only the *rerun* is deferred.
3. Buffering the widget value (`file_uploader_state_value`) in `WidgetStateManager` until the next rerun triggered by something else (button, other widget, form submit).
4. Making the captured `UploadedFile` available via the return value and `st.session_state[key]` on that next rerun.
5. Losing ignored (unbound) commits on page refresh, because there is no query-param bind.

### Parameter contract (same as file_uploader / color_picker)

| Value | Triggers rerun | Executes callback | Notes |
| --- | --- | --- | --- |
| `"rerun"` (new default) | Yes | No | Replaces implicit `None` default |
| `None` | Yes | No | Alias for `"rerun"` (backwards compat) |
| `"ignore"` | No | No | Buffer frontend widget state; upload still happens |
| callable | Yes | Yes | Existing callback behavior |

`validate_on_change_mode(..., supported_modes=("rerun", "ignore"))` already exists in `lib/streamlit/runtime/state/common.py`. Camera input currently calls it with `supported_modes=()`, which **rejects** `"ignore"` / `"rerun"` with `StreamlitAPIException` (`unsupported-on-change-mode`).

### What this PR does **not** do

- `st.audio_input`, `st.data_editor`, `st.feedback` (later PRs).
- Query-param bind. Camera input has no `query_param_key` proto field and no `bind=` Python parameter. Copy the **FileUploader.proto** comment (no bind sentence), not ColorPicker's.
- Changing upload timing. Capture still `fetchFileURLs` + `uploadFile` immediately; ignore only skips `scheduleFlush`.

---

## 2. Existing patterns in the codebase

### 2.1 Python API (`OnChangeMode` + proto `ignore_rerun`)

`OnChangeMode` is `Literal["rerun", "ignore"]`. Widgets that already ship ignore:

- Type: `on_change: WidgetCallback | OnChangeMode | None = "rerun"`
- Validate: `on_change_callback = validate_on_change_mode(on_change, supported_modes=("rerun", "ignore"))`
- Keep the **original** `on_change` argument so the proto flag can be set from the string:
  ```python
  if isinstance(on_change, str) and on_change == "ignore":
      proto.ignore_rerun = True
  ```
- Pass `on_change_callback` (not the original string) to `check_widget_policies` and `register_widget`.

**File uploader** (`lib/streamlit/elements/widgets/file_uploader.py`):

- Default `"rerun"` on every overload + implementation + `_file_uploader`.
- `supported_modes=("rerun", "ignore")`.
- Sets `file_uploader_proto.ignore_rerun = True` when `on_change == "ignore"`.
- `value_type="file_uploader_state_value"` (same as camera_input).
- Docstring explicitly says the **file is still uploaded immediately; only the rerun is deferred**. Copy this for camera_input (photo instead of file).
- No `bind=` (same as camera_input) → docstring does **not** mention query params.

**Color picker** (`lib/streamlit/elements/widgets/color_picker.py`):

- Same mode plumbing.
- Extra bind/`query_param_key` sentences in the docstring — **do not copy those**.

**Camera input today** (`lib/streamlit/elements/widgets/camera_input.py`):

```python
on_change: WidgetCallback | None = None  # public + _camera_input
on_change = validate_on_change_mode(on_change, supported_modes=())
```

It currently **overwrites** `on_change` with the normalized callback. After this change, keep the original string (file_uploader's `on_change_callback` rename) so `ignore_rerun` can be set.

No `bind`, `query_param_key`, or `persist_state` on camera_input. Do not add them.

### 2.2 Proto field comments

**FileUploader.proto** (copy this comment style — no bind):

```
  // Set by on_change="ignore": do not schedule a rerun; buffer the value until
  // the next rerun. Inside a form, this flag has no effect because the form
  // batches values until submit.
  bool ignore_rerun = 12;
  // Next: 13
```

**ColorPicker.proto** (do **not** copy the bind sentence):

```
  // Set by on_change="ignore": do not schedule a rerun; buffer the value until
  // the next rerun. Bound widgets still update the URL when the value is
  // committed. Inside a form, this flag has no effect because the form batches
  // values until submit.
  bool ignore_rerun = 11;
```

**CameraInput.proto today** — fields 1–7 used, no `Next:` comment:

```
message CameraInput {
  string id = 1;
  string label = 2;
  string help = 3;
  string form_id = 4;
  bool disabled = 5;
  LabelVisibility label_visibility = 6;
  optional int32 resolution_height = 7;
}
```

Add `bool ignore_rerun = 8;` and `// Next: 9`.

### 2.3 Frontend `triggerRerun: false`

`WidgetStateManager.Source.triggerRerun` defaults to `fromUser`. `shouldTriggerRerun` is `source.triggerRerun ?? source.fromUser`. Inside a form, `onWidgetValueChanged` never schedules a flush (`triggerRerun` is ignored; the form owns commit timing).

Widgets pass:

```ts
...(element.ignoreRerun ? { triggerRerun: false } : {}),
```

**only on user-commit `set*Value` calls**, not on mount (`fromUser: false`) and not on form-clear handlers.

**FileUploader.tsx** — three `setFileUploaderStateValue` sites; **only the status-ready effect** gets the spread:

| Site | `fromUser` | `triggerRerun` spread? |
| --- | --- | --- |
| Mount init (value undefined) | `false` | No |
| Status `"ready"` + files changed | `true` | **Yes** |
| `onFormCleared` | `true` | No |

**ColorPicker.tsx** — single helper `updateWidgetMgrState` always spreads the flag (its only `setStringValue` path is user/programmatic commits through `useBasicWidgetState`).

**CameraInput.tsx** already mirrors FileUploader's three sites:

1. **Mount** (~line 548): `fromUser: false` — leave unchanged.
2. **Status-ready effect** (~line 564): `fromUser: true` — **this is the only site to patch**. Capture completion and Clear photo both flow here (`deleteFile` → `setFiles` → status `"ready"` → effect).
3. **`onFormCleared`** (~line 586): `fromUser: true` — leave unchanged (match FileUploader).

Comment to copy onto the status-ready call:

```ts
// on_change="ignore" buffers the value without scheduling a rerun.
// WidgetStateManager ignores triggerRerun inside forms (the form owns
// commit timing).
...(element.ignoreRerun ? { triggerRerun: false } : {}),
```

Capture still uploads immediately via `handleCaptureAsync` → `uploadClient.fetchFileURLs` → `uploadClient.uploadFile`. Ignore must not delay that path.

### 2.4 Frontend unit tests

**FileUploader.test.tsx** (`describe` around the ignore cases) and **ColorPicker.test.tsx** (`describe("on_change='ignore' mode")`) share:

- Local `flushScheduledRerun()` that `act`s a `setTimeout(0)` so WidgetStateManager's macrotask flush would still be observed if a rerun leaked.
- `createWidgetMgrWithRerunSpy()` / inline `sendRerunBackMsg: vi.fn()`.

FileUploader cases:

- `passes triggerRerun: false when ignoreRerun is true` (upload)
- `does not pass triggerRerun when ignoreRerun is false` (and `sendRerunBackMsg` **is** called)
- `passes triggerRerun: false when an uploaded file is deleted`
- `passes triggerRerun: false when a single file is replaced`
- `passes triggerRerun: false when another file is added`
- `does not change form batching when ignoreRerun is true` (pending form id set, no rerun)

ColorPicker cases:

- `passes triggerRerun: false when ignoreRerun is true`
- `does not pass triggerRerun when ignoreRerun is false`
- `does not change form batching when ignoreRerun is true`
- Extra keystroke-not-commit test (N/A for camera: capture is atomic)

Camera analog of FileUploader's upload/delete/replace:

| FileUploader | CameraInput |
| --- | --- |
| upload file | Take Photo (capture + upload) |
| delete chip | Clear photo |
| replace single file | N/A (single snapshot; recapture is capture-after-clear, not a distinct mode) |
| add another file | N/A (never multiple) |
| form batching | form batching (`formId: "testForm"`) |

**CameraInput.test.tsx** already:

- Mocks `react-webcam` (`getScreenshot` returns a data URL).
- Uses **fake timers** globally (`WebcamComponent` debounce + 150ms shutter).
- Capture: `testOverride: WebcamPermission.SUCCESS`, `fetchMocker.mockResponse("")`, click Take Photo, `vi.runAllTimersAsync()`.
- Clear: seed `widgetMgr.setFileUploaderStateValue(...)`, click Clear photo, assert `fromUser: true` empty state.
- Form clear: `setFormSubmitBehaviors` + `submitForm`.

Because this suite uses fake timers, `flushScheduledRerun` **must not** use a real `setTimeout(0)` (it would hang). Use `await vi.runAllTimersAsync()` inside `act`, or `userEvent.setup({ advanceTimers: vi.advanceTimersByTime })` as the existing clear-photo test does.

### 2.5 Python unit tests

**file_uploader_test.py** / **color_picker_test.py** class `*OnChangeModeTest`:

- `test_on_change_mode_sets_ignore_rerun_proto_field` parameterized: `ignore` → `True`; `rerun` / `None` / callable → `False`
- `test_on_change_invalid_mode_raises_exception` (`"invalid"` → `StreamlitValueError` mentioning `'rerun'`, `'ignore'`, `a callback function`)
- `test_on_change_non_string_value_raises_exception` (`on_change=[]`)
- `test_on_change_ignore_allowed_inside_form` (`@patch Runtime.exists`, `st.form`, `get_delta_from_queue(1)`, `ignore_rerun is True`)

Camera has no on_change-mode tests yet.

### 2.6 Typing tests

**file_uploader_types.py** / **color_picker_types.py** add:

```python
assert_type(..., on_change="rerun", ...)
assert_type(..., on_change="ignore", ...)
```

**camera_input_types.py** currently only tests callable / `None`.

### 2.7 E2E tests

Shared app pattern:

```python
if "runs" not in st.session_state:
    st.session_state.runs = 0
st.session_state.runs += 1
st.write("Runs:", st.session_state.runs)
```

**file_uploader** (`e2e_playwright/st_file_uploader.py` + `test_file_uploader_on_change_ignore`):

- Widget with `key="ignore_file"`, `on_change="ignore"`.
- Writes current Python value (`None` / filename).
- `st.button("Apply ignore file")` prints applied value.
- Test: Runs stays 1 after upload; chip shows file; Python still `None`; Apply → Runs 2 and Python sees file; replace file without rerun; delete without rerun; Apply sees `None`.
- Uses `wait_for_app_run` even when no rerun is expected (`notRunning` is already true; this is a short debounce so a stray rerun would still be observed).

**color_picker** additionally asserts query-param URL updates and reload persistence. **Skip those** for camera_input (no bind).

**camera_input E2E today**:

- App: `e2e_playwright/st_camera_input.py` — Label1 (enabled), Label2 disabled, two width variants disabled, 720p enabled, dynamic keyed widget. **No Runs counter. No ignore widget.**
- Tests: `NUM_CAMERA_INPUT_WIDGETS = 6`. Capture tests are `@pytest.mark.only_browser("chromium")` because Chromium is launched with `--use-fake-device-for-media-stream` / `--use-fake-ui-for-media-stream` (`e2e_playwright/conftest.py` `browser_type_launch_args`). WebKit is skipped for most camera tests (CI permission). Capture = wait for Take Photo enabled, click, assert `stImage` or "Clear photo".
- Helpers: `get_camera_input(app, label)`, `get_element_by_key(app, key)`.

No extra webcam mock is needed beyond the existing Chromium fake device.

### 2.8 Docs / agent skills

- Public API docs are the Python docstring (no separate camera_input markdown in this repo).
- `lib/streamlit/.agents/skills/developing-with-streamlit/references/performance.md` already describes `on_change="ignore"` generically ("some input widgets") with a slider example. **No camera-specific list to update.**
- `session-state.md` already lists `st.camera_input` as **not** supporting `bind="query-params"`. Leave that.
- `api-reference.md` one-line summary of `st.camera_input` does not enumerate `on_change`. Leave it.
- Architecture skill (`.claude/skills/understanding-streamlit-architecture/SKILL.md`) already mentions ignore at the widget glossary level. No camera-specific edit.

---

## 3. Files to create or modify

No new source files. Tests grow in existing files.

### Backend / proto

| File | Action |
| --- | --- |
| `proto/streamlit/proto/CameraInput.proto` | Add `ignore_rerun = 8` with FileUploader-style comment; `// Next: 9` |
| `lib/streamlit/proto/CameraInput_pb2.py` | Regenerated by `make protobuf` |
| `lib/streamlit/proto/CameraInput_pb2.pyi` | Regenerated by `make protobuf` |
| `lib/streamlit/elements/widgets/camera_input.py` | Types, default `"rerun"`, `supported_modes`, proto flag, docstring |

### Frontend

| File | Action |
| --- | --- |
| `frontend/protobuf/proto.js` | Regenerated by `make protobuf` |
| `frontend/protobuf/proto.d.ts` | Regenerated (`ignoreRerun` on `CameraInput`) |
| `frontend/lib/src/components/widgets/CameraInput/CameraInput.tsx` | Spread `triggerRerun: false` on the **status-ready** `setFileUploaderStateValue` only |
| `frontend/lib/src/components/widgets/CameraInput/CameraInput.test.tsx` | New ignore-mode describe |

Do **not** change `CameraInputButton.tsx`, `WebcamComponent.tsx`, `styled-components`, or `Element.proto` (camera_input is already registered).

### Python tests

| File | Action |
| --- | --- |
| `lib/tests/streamlit/elements/camera_input_test.py` | Add `CameraInputOnChangeModeTest` |
| `lib/tests/streamlit/typing/camera_input_types.py` | `on_change="rerun"` / `"ignore"` `assert_type`s |

### E2E

| File | Action |
| --- | --- |
| `e2e_playwright/st_camera_input.py` | Runs counter + ignore camera + Apply button |
| `e2e_playwright/st_camera_input_test.py` | Bump `NUM_CAMERA_INPUT_WIDGETS` to 7; add `test_camera_input_on_change_ignore` |

### Docs / skills

None required for this widget (docstring is the API doc). Revisit only if a later pass adds an explicit supported-widget list to `performance.md`.

---

## 4. Implementation steps (in order)

### Step 1 — Proto

In `proto/streamlit/proto/CameraInput.proto`, append after `resolution_height`:

```
  // Set by on_change="ignore": do not schedule a rerun; buffer the value until
  // the next rerun. Inside a form, this flag has no effect because the form
  // batches values until submit.
  bool ignore_rerun = 8;
  // Next: 9
```

Run `make protobuf`. Confirm generated Python/TS pick up `ignore_rerun` / `ignoreRerun`. Do not hand-edit generated files.

### Step 2 — Python API (`camera_input.py`)

1. Import `OnChangeMode` next to existing `validate_on_change_mode`:

   ```python
   from streamlit.runtime.state import (
       OnChangeMode,
       WidgetArgs,
       WidgetCallback,
       WidgetKwargs,
       register_widget,
       validate_on_change_mode,
   )
   ```

2. Change `camera_input` and `_camera_input` signatures:

   ```python
   on_change: WidgetCallback | OnChangeMode | None = "rerun",
   ```

3. Replace current validation with file_uploader's pattern:

   ```python
   on_change_callback = validate_on_change_mode(
       on_change,
       supported_modes=("rerun", "ignore"),
   )
   ```

   Pass `on_change_callback` to `check_widget_policies` and `register_widget(on_change_handler=...)`.

4. After help/resolution proto fields, before `register_widget`:

   ```python
   if isinstance(on_change, str) and on_change == "ignore":
       camera_input_proto.ignore_rerun = True
   ```

5. Replace the `on_change : callable` docstring block with file_uploader wording, adapted to camera (no bind, photo upload immediate). Exact wording:

   ```
   on_change : callable, "rerun", "ignore", or None
       How the camera input should respond to value changes. This controls
       whether or not Streamlit reruns the app when the user interacts
       with the camera input. ``on_change`` can be one of the following:

       - ``"rerun"`` (default): Streamlit will rerun the app when the
         user commits a new value (after a photo capture upload completes
         or a captured photo is cleared).

       - ``"ignore"``: Streamlit will not rerun the app when the user
         commits a new value. The camera input still updates in the UI.
         The new value is available on the next rerun triggered by
         something else, such as another widget interaction. The photo
         itself is still uploaded to the server immediately; only the
         rerun is deferred. Ignored commits are held in the browser and
         are lost if the page is refreshed before that rerun. Inside
         ``st.form``, this has no effect: the form already defers all
         commits until submit.

       - A ``callable``: Streamlit will rerun the app and execute the
         ``callable`` as a callback function before the rest of the app.

       - ``None``: This is the same as ``on_change="rerun"``. This value
         exists for backwards compatibility and shouldn't be used.
   ```

Serde, `_get_upload_files`, `value_type="file_uploader_state_value"`, `writes_allowed=False`, and identity hashing stay as they are.

### Step 3 — Frontend (`CameraInput.tsx`)

Patch **only** the status-ready effect (~lines 572–579):

```ts
widgetMgr.setFileUploaderStateValue(element.id, newWidgetValue, {
  formId: element.formId,
  fragmentId,
  fromUser: true,
  // on_change="ignore" buffers the value without scheduling a rerun.
  // WidgetStateManager ignores triggerRerun inside forms (the form owns
  // commit timing).
  ...(element.ignoreRerun ? { triggerRerun: false } : {}),
})
```

Leave the mount `fromUser: false` call and `onFormCleared` call untouched.

### Step 4 — Frontend tests (`CameraInput.test.tsx`)

Add `describe("on_change='ignore' mode", ...)` after existing form tests. Helpers:

```ts
async function flushScheduledRerun(): Promise<void> {
  await act(async () => {
    await vi.runAllTimersAsync()
  })
}

function createWidgetMgrWithRerunSpy() {
  const sendRerunBackMsg = vi.fn()
  const widgetMgr = new WidgetStateManager({
    sendRerunBackMsg,
    formsDataChanged: vi.fn(),
  })
  return { widgetMgr, sendRerunBackMsg }
}
```

Use `testOverride: WebcamPermission.SUCCESS` and `fetchMocker.mockResponse("")` for capture.

Cases (names to add):

1. **`passes triggerRerun: false when ignoreRerun is true`**
   - `getProps({ ignoreRerun: true }, { widgetMgr, testOverride: SUCCESS })`
   - Clear spies after mount (mount `fromUser: false` must not include `triggerRerun`).
   - Click Take Photo; `runAllTimersAsync` / `waitFor` last `setFileUploaderStateValue` with `{ formId, fragmentId: undefined, fromUser: true, triggerRerun: false }`.
   - `flushScheduledRerun`; `expect(sendRerunBackMsg).not.toHaveBeenCalled()`.
   - UI: "Clear photo" visible.

2. **`does not pass triggerRerun when ignoreRerun is false`**
   - Same capture path with `ignoreRerun: false`.
   - Last call options **omit** `triggerRerun`.
   - After flush, `sendRerunBackMsg` **was** called.

3. **`passes triggerRerun: false when a captured photo is cleared`**
   - Seed uploaded state (same as existing clear test), `ignoreRerun: true`.
   - Click Clear photo (`userEvent.setup({ advanceTimers: vi.advanceTimersByTime })`).
   - Last call: empty proto, `fromUser: true`, `triggerRerun: false`.
   - No `sendRerunBackMsg`.

4. **`does not change form batching when ignoreRerun is true`**
   - Mirror FileUploader: `formsDataChanged` captures `formsWithPendingChanges`; `formId: "testForm"`; `ignoreRerun: true`.
   - Capture photo.
   - Last call includes `formId: "testForm"` and `triggerRerun: false`.
   - No rerun; `pendingFormIds` equals `new Set(["testForm"])`.

Do not add `triggerRerun` assertions on the mount call (still `{ formId, fragmentId, fromUser: false }`).

### Step 5 — Python unit tests (`camera_input_test.py`)

Add at the end of the file (after `CameraInputSerdeTest`):

```python
class CameraInputOnChangeModeTest(DeltaGeneratorTestCase):
    """Test on_change mode functionality (rerun, ignore, callable)."""
```

Copy `FileUploaderOnChangeModeTest` almost verbatim (`st.camera_input` / `.camera_input`):

- `test_on_change_mode_sets_ignore_rerun_proto_field`
- `test_on_change_invalid_mode_raises_exception`
- `test_on_change_non_string_value_raises_exception`
- `test_on_change_ignore_allowed_inside_form` with `@patch("streamlit.runtime.Runtime.exists", MagicMock(return_value=True))` and `get_delta_from_queue(1)`.

Existing tests that pass `on_change=lambda: None` keep working (`"rerun"` default is equivalent to `None` at runtime).

### Step 6 — Typing tests (`camera_input_types.py`)

Next to the existing callback / `None` asserts:

```python
assert_type(camera_input("Take a picture", on_change="rerun"), UploadedFile | None)
assert_type(camera_input("Take a picture", on_change="ignore"), UploadedFile | None)
```

### Step 7 — E2E app + test

**`e2e_playwright/st_camera_input.py`** — append (after the dynamic widget block):

```python
if "runs" not in st.session_state:
    st.session_state.runs = 0
st.session_state.runs += 1
st.write("Runs:", st.session_state.runs)

ignore_camera = st.camera_input(
    "Ignore change camera input",
    key="ignore_camera",
    on_change="ignore",
)
st.write("Ignore camera value:", ignore_camera is not None)

if st.button("Apply ignore camera", key="apply_ignore_camera"):
    st.write("Applied ignore camera value:", ignore_camera is not None)
```

Use `is not None` (bool) rather than the timestamped JPEG filename (`camera-input-<iso>.jpg`), so assertions are stable.

**`e2e_playwright/st_camera_input_test.py`**:

- `NUM_CAMERA_INPUT_WIDGETS = 7` (every count-based test uses this constant).
- Import `wait_for_app_run` if not already imported.
- Add Chromium-only test (fake webcam):

```python
@pytest.mark.only_browser("chromium")
def test_camera_input_on_change_ignore(app: Page):
    """Test that on_change='ignore' suppresses rerun and sends value on next rerun."""
```

Flow (mirror file_uploader, camera capture/clear instead of chooser):

1. `Runs: 1` visible; `Ignore camera value:` is `False`.
2. `get_element_by_key(app, "ignore_camera")` → Take Photo enabled → click.
3. `Clear photo` visible (UI committed). `wait_for_app_run(app)`.
4. Still `Runs: 1`; `Runs: 2` not visible; Python still `False`.
5. Click `Apply ignore camera`. After run: `Runs: 2`; Python `True`; Applied `True`.
6. Click `Clear photo`. Webcam / Take Photo back. `wait_for_app_run`. Still `Runs: 2`; Python still `True`.
7. Apply again: Python `False`; Applied `False`.

Do **not** assert URL / reload (no bind). Do **not** snapshot the ignore widget (live webcam is flaky; existing snapshots only cover disabled/width widgets).

### Step 8 — Verify

- `make protobuf` already run.
- Frontend: CameraInput unit tests (vitest).
- Python: `camera_input_test.py` + typing tests.
- E2E: `st_camera_input_test.py` on Chromium at least for capture/ignore.

---

## 5. Key decisions and trade-offs

### E2E camera capture strategy — use Chromium fake device (do not invent a new mock)

Existing `test_captures_photo` / `test_clear_photo` already prove Take Photo / Clear photo work under `--use-fake-device-for-media-stream`. Reuse that. Mark the ignore test `@pytest.mark.only_browser("chromium")` like those tests. WebKit remains skipped for live-camera cases.

**Rejected:** injecting a file into camera_input as if it were a file_uploader dropzone — the widget has no dropzone; the commit path is webcam screenshot → JPEG `File` → upload client.

**Rejected:** a dedicated AppTest-only fake without Playwright — this feature's user-visible contract is "no rerun + value on next rerun", which needs a real app run counter.

### File upload still happens immediately

Match file_uploader: `on_change="ignore"` defers the **rerun**, not the **HTTP upload**. `handleCaptureAsync` must stay as-is. Python can read the `UploadedFile` on the next rerun because the bytes are already in `UploadedFileManager`.

**Rejected:** delaying `uploadFile` until Apply. That would break `_get_upload_files` (missing file recs → `DeletedFile`) and diverge from the shipped file_uploader contract.

### Only one frontend `setValue` site needs `triggerRerun: false`

Capture and clear both commit through the status-ready effect. Patching mount or `onFormCleared` would diverge from FileUploader and could change form-clear semantics.

### No bind

Camera input is listed next to file_uploader as a media input that does **not** bind to query params. Color picker E2E bind/URL/reload coverage is out of scope. Proto comment must **not** mention bound widgets.

### Adding a 7th camera widget vs a separate e2e app

Append to `st_camera_input.py` (file_uploader/color_picker pattern) and bump `NUM_CAMERA_INPUT_WIDGETS`. A separate script would duplicate webcam launch cost and snapshot setup. One extra enabled webcam is acceptable: the page already has three enabled cameras (Label1, 720p, dynamic).

### Default `"rerun"` vs `None`

Runtime-equivalent (`validate_on_change_mode` maps both to `None` callback). Type/docs change only. Required by the spec and already shipped on the other widgets.

### Fake timers in CameraInput.test.tsx

Do not copy FileUploader's `setTimeout(0)` flush helper verbatim. With `vi.useFakeTimers()`, that promise never resolves unless timers are flushed. Use `vi.runAllTimersAsync()` (also required for the 150ms shutter + webcam debounce before capture commit).

---

## 6. Test strategy

### Python unit (`lib/tests/streamlit/elements/camera_input_test.py`)

New class `CameraInputOnChangeModeTest`:

| Test | Asserts |
| --- | --- |
| `test_on_change_mode_sets_ignore_rerun_proto_field` | `"ignore"` → `ignore_rerun is True`; `"rerun"` / `None` / callable → `False` |
| `test_on_change_invalid_mode_raises_exception` | `"invalid"` → `StreamlitValueError` with `on_change`, `'rerun'`, `'ignore'`, `a callback function` |
| `test_on_change_non_string_value_raises_exception` | `on_change=[]` → `StreamlitValueError` |
| `test_on_change_ignore_allowed_inside_form` | No raise; proto `ignore_rerun is True` |

### Typing (`lib/tests/streamlit/typing/camera_input_types.py`)

- `on_change="rerun"` and `on_change="ignore"` still type as `UploadedFile | None`.

### Frontend unit (`CameraInput.test.tsx`)

| Test | Asserts |
| --- | --- |
| `passes triggerRerun: false when ignoreRerun is true` | Capture commit options include `triggerRerun: false`; no `sendRerunBackMsg`; Clear photo shown |
| `does not pass triggerRerun when ignoreRerun is false` | Capture options omit `triggerRerun`; `sendRerunBackMsg` called |
| `passes triggerRerun: false when a captured photo is cleared` | Empty state, `fromUser: true`, `triggerRerun: false`; no rerun |
| `does not change form batching when ignoreRerun is true` | Form pending set contains `testForm`; `triggerRerun: false` still forwarded; no rerun |

Existing mount / fragmentId / form-clear tests should keep passing (no `triggerRerun` on those paths).

### E2E (`st_camera_input_test.py`)

| Test | Asserts |
| --- | --- |
| Existing count/snapshot tests | `NUM_CAMERA_INPUT_WIDGETS == 7` |
| `test_camera_input_on_change_ignore` (Chromium) | Runs counter, no rerun on capture/clear, value `False` until Apply, then `True`, then clear+Apply → `False` |

`wait_for_app_run` after capture/clear even when no rerun is expected (same as file_uploader: gives a leaked rerun a chance to increment Runs).

---

## 7. Out of scope / non-goals

- `st.audio_input`, `st.data_editor`, `st.feedback`
- `bind="query-params"` / `persist_state` on camera_input
- Delaying the photo HTTP upload
- New E2E snapshot goldens for the ignore webcam
- Hand-editing generated protobuf JS/Python
- Architecture-skill rewrites (already generic)
