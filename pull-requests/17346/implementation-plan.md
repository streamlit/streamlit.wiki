# AppTest P3.2 — `st.audio_input`

- Queue ID: **P3.2** (Wave 3, finding **C5**)
- Branch: `feature/apptest-p3-2-audio-input`
- Neighbor: `FileUploader` (`element_tree.py`, `_register_uploaded_files` in `app_test.py`)

## Root cause

`parse_tree_from_messages` has no `audio_input` branch, so `st.audio_input` becomes `UnknownElement`. `.value` is `None`, there is no `at.audio_input`, and `set_value` raises the inspectable-only `AppTestError`. The widget already deserializes `file_uploader_state_value` through `AudioInputSerde` and `MemoryUploadedFileManager`; AppTest never registers bytes or emits that state.

## Smallest production change

Add an `AudioInput` widget that stores one recording and reuses the file-uploader registration path.

- `set_value((filename, content, mime_type) | None)`, `upload(...)`, and `clear()`.
- One file only. Filename must end in `.wav` (case-insensitive). MIME must be `audio/wav` (`upload` defaults to that). Anything else raises `AppTestError` before `.run()`.
- `_files` uses the same `InitialValue` / list-of-one / `None` marker as `FileUploader`, so form batching and `clear_on_submit` already work once `_unset_value_marker` treats `AudioInput` like `FileUploader`.
- `_widget_state` writes `file_uploader_state_value` (the serde's wire format).
- `.value` is the committed `UploadedFile` or `None` from session state.
- `at.audio_input` on `Block` and `AppTest`. `parse_tree` dispatches `ty == "audio_input"`.
- `_register_uploaded_files` also walks `audio_input` widgets. Same form-submit / clear-on-submit gating as `file_uploader`. No shared helper extraction (P3.3 can copy this after it merges).

`click()` stays unsupported via `Element.__getattr__` (typed-widget message).

## Files

- `lib/streamlit/testing/v1/element_tree.py` — class, parse dispatch, collection, form unset marker
- `lib/streamlit/testing/v1/app_test.py` — import, `at.audio_input`, register files
- `lib/tests/streamlit/testing/element_tree_test.py` — regression tests; move the inspectable-only example from `audio_input` to `camera_input` (still `UnknownElement`)

No `chat.py`, `errors.py`, protobuf, or Playwright changes.

## Tests (failing first)

1. `set_value` / `upload` of a `.wav` makes the script see `UploadedFile` name, `audio/wav`, and bytes. Key, sidebar, `sample_rate`, session state, and repr.
2. `clear()` and a later `.run()` without re-setting keep the recording.
3. Disabled widget, non-wav name, wrong MIME, and a sequence of files raise `AppTestError`. `click()` raises the typed-widget message.
4. Form upload stays uncommitted until submit; `clear_on_submit` drops it on the next submit.
5. `on_change` fires once when the recording changes.

## Out of scope

- P3.3 `st.camera_input`
- P3.4 `chat_input` files
- P3.5 `data_editor`, P3.6 leftovers
- Wave 5 (`get_by_label`, `snapshot()`, capability registry)
- Click/select APIs, playback, or a real WAV header parser
- `on_change="ignore"` browser buffering (not modeled for `FileUploader` either)

## Size

About 200 lines of widget code and 250 lines of tests. Under 800. No split.

## Verification

```bash
uv run pytest lib/tests/streamlit/testing/element_tree_test.py -k "audio_input or inspectable_elements"
uv run pytest lib/tests/streamlit/testing/
make check
```
