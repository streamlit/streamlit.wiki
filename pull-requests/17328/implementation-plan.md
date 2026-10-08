# Implementation plan: `on_change="ignore"` for `st.audio_input`

Widget: `st.audio_input` only. Do not implement any other widget.

`"ignore"` must not change **when** a value is written. It only changes whether that existing write schedules a rerun (`triggerRerun: false`). Do not add commit sites. Do not commit on record start.

Sibling to copy: `st.camera_input` (same file-uploader state, no `bind`). Do not extract a shared helper. Do not change `InputInstructions` (audio does not render it). Do not update `lib/streamlit/.agents/skills/developing-with-streamlit/` — `st.data_editor` is still unimplemented.

## 1. Widget

`st.audio_input` (`AudioInputMixin.audio_input` / `_audio_input` in `lib/streamlit/elements/widgets/audio_input.py`).

One public method, no overloads. The public method is keyword-only after `label` (`*` on the next line). Keep that. Change the `on_change` annotation and default on **both** `audio_input` (~line 99) and `_audio_input` (~line 274).

## 2. Commit paths

A commit is a call to `widgetMgr.setFileUploaderStateValue`. Ignore does not move or add these calls.

### Path A — recording upload finishes

`stopRecording` in `frontend/lib/src/components/widgets/AudioInput/AudioInput.tsx` (~467) calls `controller.approve(blob)` → `onApprove` is `transcodeAndUploadFile` (~122) → `uploadFiles` (~176) → `widgetMgr.setFileUploaderStateValue` in `frontend/lib/src/util/uploadFiles.ts` (~99).

`AudioInput.tsx` is the only production caller of `uploadFiles`. The write is inside the helper, not in the component.

That write runs whenever `fetchFileURLs` succeeds, including partial or total `uploadFile` failure (`successfulUploads` may be empty). Thread `triggerRerun` into this one existing call so those writes pick it up too. `AudioInput` then sets an error if `failedUploads.length > 0`, but the widget value was already written.

`fetchFileURLs` throwing returns before the write (`uploadFiles.ts` ~59–66). Leave that early return. Do not add a write there.

### Path B — clear

`handleClear` (~285) writes `{}` via `setFileUploaderStateValue` (~313) only when `updateWidgetManager` is true.

Both of these pass `updateWidgetManager: true` and share that one call:

- Toolbar Clear: `handleDeleteClick` (~500) → `handleClear({ updateWidgetManager: true, deleteFile: true })`. The Clear button renders only after a successful upload stored `deleteFileUrl`.
- Form clear: effect (~406) after submit → `handleClear({ updateWidgetManager: true, deleteFile: false })`.

Camera has a separate `onFormCleared` that omits `triggerRerun`. Audio cannot split toolbar clear from form clear without a new function. Keep one `handleClear` write and put the same spread on it. Forms ignore `triggerRerun` (`WidgetStateManager.onWidgetValueChanged` batches on a real `formId`), so the flag on form clear is safe.

### Not commits (leave them)

- Record start: `startRecording` (~454) calls `handleClear({ updateWidgetManager: false, deleteFile: true })` when replacing a recording. The `false` flag must stay. Do not write widget state when recording starts.
- Error reset: `handleClearWithError` (~491) uses `updateWidgetManager: false`.
- Cancel (`onCancel`), playback, download, permission denied (`onPermissionDenied`).
- Blob URL failure in `transcodeAndUploadFile` returns before `uploadFiles` (~150–156). It may call `setFormsWithUploadsInProgress`. Do not change that.
- `fetchFileURLs` failure (above).
- There is no mount-time `setFileUploaderStateValue`. Do not add one (camera has a mount write; audio must not gain one).
- Do not change `setFormsWithUploadsInProgress` or `useWidgetManagerElementState` (`deleteFileUrl`, `recordingUrl`, `recordingTime`).

## 3. Bind

No. `st.audio_input` has no `bind` parameter and does not sync query params. No URL assertions. No bind paragraph in the docstring.

## 4. Files to change

Edit only these:

| File | Change |
| --- | --- |
| `proto/streamlit/proto/AudioInput.proto` | `ignore_rerun = 8` and `// Next: 9` |
| `lib/streamlit/elements/widgets/audio_input.py` | Type, default, validation split, proto flag, docstring |
| `frontend/lib/src/util/uploadFiles.ts` | Optional `triggerRerun` forwarded only when `false` |
| `frontend/lib/src/components/widgets/AudioInput/AudioInput.tsx` | Spread on the `uploadFiles` call and on the `handleClear` write |
| `lib/tests/streamlit/elements/audio_input_test.py` | `AudioInputOnChangeModeTest` |
| `lib/tests/streamlit/typing/audio_input_types.py` | `assert_type` for `"rerun"` and `"ignore"` |
| `frontend/lib/src/util/uploadFiles.test.ts` | Payload shape for the new option |
| `frontend/lib/src/components/widgets/AudioInput/AudioInput.test.tsx` | Real `WidgetStateManager` for upload and clear |
| `e2e_playwright/st_audio_input.py` | Ignore widget, run display, apply button |
| `e2e_playwright/st_audio_input_test.py` | One scenario; `NUM_AUDIO_INPUTS` 13 → 14 |

Then run `make protobuf`. Do not hand-edit generated files. `lib/streamlit/proto/*_pb2.py` / `*_pb2.pyi` and `frontend/protobuf/proto.js` / `proto.d.ts` are gitignored and regenerated. The frontend field is camelCase `element.ignoreRerun`.

Do not edit `InputInstructions`, other widgets, or `lib/streamlit/.agents/skills/developing-with-streamlit/`.

## 5. Proto

`proto/streamlit/proto/AudioInput.proto`. Highest field today is `optional int32 sample_rate = 7`. There is no `// Next` line. Add field 8 and `// Next: 9`.

Use the **camera** comment, not the skill's canonical comment. The skill text adds "Bound widgets still update the URL when the value is committed." Audio has no bind, and `CameraInput.proto` (~30–34) already drops that sentence. Copy this:

```protobuf
  // Set by on_change="ignore": do not schedule a rerun; buffer the value until
  // the next rerun. Inside a form, this flag has no effect because the form
  // batches values until submit.
  bool ignore_rerun = 8;
  // Next: 9
```

Place it after `sample_rate = 7`.

Do **not** pass `ignore_rerun` or `on_change` into `compute_and_register_element_id`. That call (~298) already hashes `label`, `help`, `width`, and `sample_rate` only. Toggling `"rerun"` / `"ignore"` must not remount the widget. Leave the identity kwargs unchanged.

`make protobuf` after the proto edit, before frontend typecheck.

## 6. Python API

File: `lib/streamlit/elements/widgets/audio_input.py`.

Import `OnChangeMode` from `streamlit.runtime.state` next to the existing `WidgetCallback`, `register_widget`, and `validate_on_change_mode` imports. `validate_on_change_mode` is already imported.

On both `audio_input` and `_audio_input`:

```python
on_change: WidgetCallback | OnChangeMode | None = "rerun",
```

Today the default is `None`. `"rerun"` and `None` both normalize to "no callback, `ignore_rerun` unset", so existing callers that omit `on_change` keep the same behavior. Call sites in tests that pass `on_change=lambda: None` stay valid.

### Validation split

Today (~284) the code rebinds the parameter:

```python
on_change = validate_on_change_mode(
    on_change,
    supported_modes=(),
)
```

`supported_modes=()` rejects the known strings `"rerun"` and `"ignore"` with `StreamlitAPIException` (`unsupported-on-change-mode`), not `StreamlitValueError`. It also replaces `on_change` with the callback (`None` for mode strings), so a later `isinstance(on_change, str)` would never see `"ignore"`.

Replace that with the camera split. Keep the original argument for the proto flag. Pass the **callback** into policies and `register_widget`, never the mode string. Passing `"ignore"` into `check_widget_policies` would reject it inside `st.form`.

```python
on_change_callback = validate_on_change_mode(
    on_change,
    supported_modes=("rerun", "ignore"),
)

check_widget_policies(
    self.dg,
    key,
    on_change_callback,
    default_value=None,
    writes_allowed=False,
)
```

`register_widget` (~330): `on_change_handler=on_change_callback`.

After the proto object is filled (after the help assignment, before `create_layout_config`):

```python
if isinstance(on_change, str) and on_change == "ignore":
    audio_input_proto.ignore_rerun = True
```

Set the flag only for the string `"ignore"`. Do not set it for `"rerun"`, `None`, or a callable. Proto3 bool default is false, so those cases leave `ignore_rerun` false without an explicit assignment. Do not pass the flag into `compute_and_register_element_id`.

### Docstring

Replace only the current `on_change` block (~167–169):

```
on_change : callable
    An optional callback invoked when this audio input's value
    changes.
```

Paste this. It lists every literal. `"rerun"` is the default. `None` is the legacy alias. A callable still reruns and runs. Commit paths are named: after a recording upload completes, or a recording is cleared. The WAV is still uploaded immediately; only the rerun is deferred. No bind paragraph.

```
        on_change : callable, "rerun", "ignore", or None
            How the audio input should respond to value changes. This controls
            whether or not Streamlit reruns the app when the user interacts
            with the audio input. ``on_change`` can be one of the following:

            - ``"rerun"`` (default): Streamlit will rerun the app when the
              user commits a new value (after a recording upload completes
              or a recording is cleared).

            - ``"ignore"``: Streamlit will not rerun the app when the user
              commits a new value. The audio input still updates in the UI.
              The new value is available on the next rerun triggered by
              something else, such as another widget interaction. The WAV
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

Leave `args`, `kwargs`, examples, and the rest of the docstring unchanged.

## 7. Frontend

### `uploadFiles.ts`

Add an optional argument `triggerRerun?: boolean` to the destructured params and the param type. Do not default it to `true` or `false`.

The `setFileUploaderStateValue` options (~112) stay the default object unless the caller asked to suppress the rerun. Spread `triggerRerun: false` only when the argument is `false`, so the key is omitted otherwise:

```ts
widgetMgr.setFileUploaderStateValue(
  widgetInfo.id,
  new FileUploaderStateProto({ /* unchanged */ }),
  {
    formId: widgetInfo.formId,
    fragmentId,
    fromUser: true,
    ...(triggerRerun === false ? { triggerRerun: false } : {}),
  }
)
```

Default payload, key absent: `{ formId, fragmentId, fromUser: true }`. `fragmentId` may be `undefined`; that is already how the object is built today. Do not add `triggerRerun: true`.

`WidgetStateManager` already treats an omitted `triggerRerun` as `fromUser` (`shouldTriggerRerun`). `fromUser: true` therefore still schedules a rerun outside a form.

### `AudioInput.tsx` upload call (~176)

Pass the flag through the existing `uploadFiles({...})` object. Do not call `setFileUploaderStateValue` from the component for uploads.

```ts
const { successfulUploads, failedUploads } = await uploadFiles({
  files: [file],
  uploadClient,
  widgetMgr,
  widgetInfo: { id: widgetId, formId: widgetFormId },
  fragmentId,
  signal: abortController.signal,
  ...(element.ignoreRerun ? { triggerRerun: false } : {}),
})
```

`transcodeAndUploadFile`'s `useCallback` deps (~221) do not include `element` today. Add `element.ignoreRerun` to that dependency list.

### `AudioInput.tsx` clear write (~313)

Same spread on the existing options object. This covers toolbar Clear and form clear.

```ts
widgetMgr.setFileUploaderStateValue(element.id, {}, {
  formId: element.formId,
  fragmentId,
  fromUser: true,
  ...(element.ignoreRerun ? { triggerRerun: false } : {}),
})
```

`handleClear` already lists `element` in its deps. The spread applies only inside `if (updateWidgetManager)`. Record start and error reset stay `updateWidgetManager: false` and must not gain a write.

Do not add a mount effect. Do not change `setFormsWithUploadsInProgress` or element state.

## 8. Test matrix

### Python — `lib/tests/streamlit/elements/audio_input_test.py`

Copy `CameraInputOnChangeModeTest` from `lib/tests/streamlit/elements/camera_input_test.py` (~298–342) as `AudioInputOnChangeModeTest(DeltaGeneratorTestCase)`. Call `st.audio_input`. The file already uses `DeltaGeneratorTestCase` and `parameterized`; match that class instead of converting to pytest functions.

`test_on_change_mode_sets_ignore_rerun_proto_field` — `@parameterized.expand` rows:

| name | `on_change` | `ignore_rerun` |
| --- | --- | --- |
| `"ignore"` | `"ignore"` | `True` |
| `"rerun"` | `"rerun"` | `False` |
| `"none"` | `None` | `False` |
| `"callback"` | `lambda: None` | `False` |

`c = self.get_delta_from_queue().new_element.audio_input`, then `assert c.ignore_rerun is expected_ignore_rerun`.

`test_on_change_invalid_mode_raises_exception` — `st.audio_input("the label", on_change="invalid")` raises `StreamlitValueError`. Message contains `"on_change"`, `"'rerun'"`, `"'ignore'"`, and `"a callback function"`.

`test_on_change_non_string_value_raises_exception` — `on_change=[]` (`# type: ignore[arg-type]`) raises `StreamlitValueError` and the message contains `"on_change"`.

`test_on_change_ignore_allowed_inside_form` — `@patch("streamlit.runtime.Runtime.exists", MagicMock(return_value=True))`. Inside `with st.form("form"):` call `st.audio_input("the label", on_change="ignore")`. Does not raise. `self.get_delta_from_queue(1).new_element.audio_input` (index 0 is the form) has `ignore_rerun is True`.

Do not add `on_change` or `ignore_rerun` to the element-id test. `test_stable_id_with_key` already passes a callable and must keep passing.

### Typing — `lib/tests/streamlit/typing/audio_input_types.py`

Not a pytest file. Return type stays `UploadedFile | None`. No overloads.

`None` is already asserted (~121) and a callable is already asserted (~110). Add, next to those, still inside `if TYPE_CHECKING`:

```python
assert_type(audio_input("Record audio", on_change="rerun"), UploadedFile | None)
assert_type(audio_input("Record audio", on_change="ignore"), UploadedFile | None)
```

### Frontend — real `WidgetStateManager`, both commit paths

`AudioInput.test.tsx` mocks `~lib/util/uploadFiles` at module scope, so a successful `onApprove` never reaches `setFileUploaderStateValue` unless the mock delegates to the real helper. The existing test `"updates widget state with upload info"` only checks that `uploadFiles` was called. That is not enough for ignore mode.

`AudioInput.test.tsx` does **not** use fake timers. Do not copy `CameraInput.test.tsx`'s `vi.runAllTimersAsync` flush (that suite uses fake timers). `scheduleFlush` is `setTimeout(..., 0)` in `WidgetStateManager.ts` (~1212).

Add `describe("on_change='ignore' mode")` and, inside it:

```ts
const { uploadFiles: realUploadFiles } = await vi.importActual<
  typeof import("~lib/util/uploadFiles")
>("~lib/util/uploadFiles")

uploadFilesMock.mockImplementation(args => realUploadFiles(args))
```

Stub the upload client the real helper uses:

- `fetchFileURLs` resolves to `[{ fileId: "file-1", uploadUrl: "upload-url", deleteUrl: "delete-url" }]`
- `uploadFile` resolves

Mock `URL.createObjectURL` to a blob URL (failure returns before `uploadFiles`). Reuse the waveform-controller mock so the upload commit is `latestEvents.onApprove(new Blob(["wav"], { type: "audio/wav" }))`. Do not click Record. Record start must not write widget state.

```ts
function createWidgetMgrWithRerunSpy(): {
  widgetMgr: WidgetStateManager
  sendRerunBackMsg: ReturnType<typeof vi.fn>
} {
  const sendRerunBackMsg = vi.fn()
  const widgetMgr = new WidgetStateManager({
    sendRerunBackMsg,
    formsDataChanged: vi.fn(),
  })
  return { widgetMgr, sendRerunBackMsg }
}

async function flushScheduledRerun(): Promise<void> {
  await act(async () => {
    await new Promise(resolve => {
      setTimeout(resolve, 0)
    })
  })
}
```

Spy `setFileUploaderStateValue` for the options object, then flush and assert `sendRerunBackMsg`.

1. `does not schedule a rerun when an upload completes with on_change ignore`
   - `ignoreRerun: true`
   - `onApprove` the wav blob
   - last `setFileUploaderStateValue` options are `{ formId: "", fragmentId: undefined, fromUser: true, triggerRerun: false }`
   - after flush, `sendRerunBackMsg` was not called
   - `widgetMgr.getFileUploaderStateValue` holds the uploaded file (buffered, not dropped)

2. `schedules a rerun when an upload completes without ignoreRerun`
   - `ignoreRerun: false` (proto default; the spread is falsy, same as omitting the field)
   - options equal `{ formId: "", fragmentId: undefined, fromUser: true }` and do **not** have a `triggerRerun` key
   - after flush, `sendRerunBackMsg` was called

3. `does not schedule a rerun when a recording is cleared with on_change ignore`
   - `ignoreRerun: true`
   - complete an upload first so `deleteFileUrl` is set (real `uploadFiles` returns `deleteUrl: "delete-url"`)
   - `findByRole("button", { name: "Clear recording" })` — that button renders only after `deleteFileUrl` is set. Download's existing test finds the toolbar button without hover; do the same. If the role query misses it, hover the `stAudioInput` container first.
   - `mockClear` the spy and `sendRerunBackMsg` so the upload write is not the assertion
   - click Clear recording
   - last call is `(element.id, {}, { formId: "", fragmentId: undefined, fromUser: true, triggerRerun: false })`
   - after flush, `sendRerunBackMsg` was not called

4. `still batches an in-form ignore upload instead of rerunning`
   - `formId: "testForm"`, `ignoreRerun: true`
   - `formsDataChanged` records `newData.formsWithPendingChanges` (same shape as camera's in-form test)
   - `onApprove`
   - options include `formId: "testForm"` and `triggerRerun: false` — forwarding the flag is not the pass condition
   - after flush, `sendRerunBackMsg` was not called
   - `pendingFormIds` equals `new Set(["testForm"])`

Do not add a record-start test that expects a widget write. Do not add a separate form-clear commit: it is the same `handleClear` write as toolbar clear.

### Frontend — `uploadFiles.test.ts`

The helper tests use the existing mock `widgetMgr`. They lock the payload. The component tests above lock rerun behavior.

`omits triggerRerun when the caller does not pass it` — success path (`fetchFileURLs` + `uploadFile` resolve). Third argument of `setFileUploaderStateValue` is `{ formId: "", fragmentId: undefined, fromUser: true }` and has no `triggerRerun` property.

`passes triggerRerun false only when the caller sets it` — same success path plus `triggerRerun: false`. Third argument is `{ formId: "", fragmentId: undefined, fromUser: true, triggerRerun: false }`.

On the existing `"records failed uploads when fetchFileURLs throws"` test, add `expect(widgetMgr.setFileUploaderStateValue).not.toHaveBeenCalled()` so the new option cannot move the write above the early return.

### E2E — extend the existing app and test

Do not add a new script. Files: `e2e_playwright/st_audio_input.py` and `e2e_playwright/st_audio_input_test.py`.

`track_runs()` already writes `Runs:` (~131–136, called at ~176). Reuse it. Do not add a second counter.

`NUM_AUDIO_INPUTS` is `13` (~42) and is asserted once, in `test_audio_input_widget_rendering` (~205). The dynamic toggle renders exactly one audio input. One new always-mounted widget makes the count **14**. Update the constant only. Do not add a snapshot of the new widget. Ignore unrelated snapshot mismatches.

Put the widget at **module level**, after the dynamic-props block at the bottom of `st_audio_input.py`. Do **not** put it inside `test_fragment` (~74–81). `test_fragment_isolation` records `"Audio Input in Fragment"` and expects `Runs` to stay 1; an ignore widget inside that fragment would not prove a full-app rerun was suppressed. Do not put it inside the toggle `if`/`else` (it must always be mounted).

```python
ignore_audio = st.audio_input(
    "Ignore change audio input",
    key="ignore_audio",
    on_change="ignore",
)
st.write("Ignore audio value:", ignore_audio is not None)

if st.button("Apply ignore audio", key="apply_ignore_audio"):
    st.write("Applied ignore audio value:", ignore_audio is not None)
```

One test: `test_audio_input_on_change_ignore`.

Marker, matching the other recording tests (not camera's `only_browser("chromium")`):

```python
@pytest.mark.skip_browser("webkit")  # Webkit CI audio permission issue
```

Call `grant_microphone_permissions(app)`. Use `record_and_stop(app, "Ignore change audio input")` and `get_audio_input_by_label`. No URL assertions. Never hardcode `localhost`. Use `wait_for_app_run` from `e2e_playwright.conftest`.

Upload-complete signal: the **Clear recording** button, after hover, as in `verify_recording_exists`. That button renders only once `deleteFileUrl` is set, which is after `uploadFiles` returns. The waveform and `blob:` audio `src` are set **before** upload (`setRecordingUrl` runs first). Do not treat those as completion. Camera waits on snapshot opacity because "Clear photo" appears before upload; do not copy that wait.

Sequence (one browser load):

1. `Runs: 1` is visible with `exact=True`. `expect_prefixed_markdown(app, "Ignore audio value:", "False")`.
2. `record_and_stop`. Hover the ignore widget. Expect the button named `Clear recording` (exact) to be visible.
3. `wait_for_app_run(app)` — the commit does not rerun; this wait gives a spurious rerun time to land.
4. `Runs: 1` still visible (`exact=True`). `Runs: 2` is not visible. Ignore audio value is still `False` (Python still shows the previous value).
5. Click the button named `Apply ignore audio` (`exact=True`). `wait_for_app_run`.
6. `Runs: 2` is visible. `Ignore audio value: True` and `Applied ignore audio value: True` are visible (`exact=True`).
7. Hover, click `Clear recording`. That clear is the extra commit. `wait_for_app_run`.
8. `Runs: 2` still visible. `Runs: 3` is not visible. `Ignore audio value: True` is still visible (buffered clear, previous Python value).
9. Click `Apply ignore audio` again. `wait_for_app_run`.
10. `Ignore audio value: False` and `Applied ignore audio value: False` are visible (`exact=True`).

## 9. Commands

From the repo root. Do not run the full Python, frontend, or e2e suites.

```bash
make protobuf

uv run pytest lib/tests/streamlit/elements/audio_input_test.py::AudioInputOnChangeModeTest

uv run mypy lib/streamlit/elements/widgets/audio_input.py lib/tests/streamlit/typing/audio_input_types.py
uv run ty check lib/streamlit/elements/widgets/audio_input.py lib/tests/streamlit/typing/audio_input_types.py
```

Frontend unit tests, from `frontend/` (this repo's vitest cwd):

```bash
yarn test lib/src/util/uploadFiles.test.ts lib/src/components/widgets/AudioInput/AudioInput.test.tsx
```

Frontend changed, so build before e2e. Then the new scenario, the count assertion, and fragment isolation (the new widget must not change that test):

```bash
make frontend-fast
make run-e2e-test e2e_playwright/st_audio_input_test.py::test_audio_input_on_change_ignore
make run-e2e-test e2e_playwright/st_audio_input_test.py::test_audio_input_widget_rendering
make run-e2e-test e2e_playwright/st_audio_input_test.py::test_fragment_isolation
```

`make frontend-types` if the generated `ignoreRerun` field fails to typecheck in `AudioInput.tsx`. Ignore e2e snapshot mismatches that are not the `NUM_AUDIO_INPUTS` count.

## 10. Out of scope

- Any widget other than `st.audio_input`, including `st.data_editor` and `st.feedback`.
- `lib/streamlit/.agents/skills/developing-with-streamlit/` (`session-state.md`, `performance.md`). This is not the last spec widget.
- `InputInstructions` copy or usage.
- A shared `on_change` helper.
- New commit sites, including a write on record start, a mount-time file-uploader write, or a separate form-clear function.
- `bind` / query-param URL behavior and URL assertions.
- Passing `ignore_rerun` into `compute_and_register_element_id`.
