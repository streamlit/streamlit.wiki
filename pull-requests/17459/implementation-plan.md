# AppTest P3.3 — `st.camera_input`

- Queue ID: **P3.3** (Wave 3, finding **C5**)
- Branch: `feature/apptest-p3-3-camera-input`
- Neighbor: `AudioInput` (P3.2). `FileUploader` is the older upload pattern; camera matches audio because both hold one file and reject payloads the browser cannot produce.
- Shared helper: P3.2 did not extract one. Copy `AudioInput` instead of refactoring it in this PR.

## Root cause

`parse_tree_from_messages` has no `camera_input` branch, so `st.camera_input` becomes `UnknownElement`. `.set_value()` raises `AppTestError` (inspectable-only). There is no `at.camera_input`, and captured bytes are never registered with `MemoryUploadedFileManager`.

The widget already deserializes `file_uploader_state_value` through `CameraInputSerde` and `MemoryUploadedFileManager`. The browser stores one JPEG named `*.jpg` with MIME `image/jpeg`. The backend rejects any other extension (`enforce_filename_restriction(..., [".jpg"])`).

## Smallest production change

Add a `CameraInput` widget that mirrors `AudioInput`:

- `.value` is the committed `UploadedFile` or `None` (staged photos stay hidden until `.run()`).
- `.set_value((filename, content, mime_type) | None)`, `.upload()`, and `.clear()`. `.upload()` replaces the staged photo.
- Reject a list (including one item), a non-`.jpg` name, and any MIME other than `image/jpeg` with `AppTestError`. Normalize MIME case to `image/jpeg`.
- `.resolution` is `"480p"`, `"720p"`, `"1080p"`, or `None` when the proto omits `resolution_height`.
- Register the photo in `AppTest._register_uploaded_files` and treat `_files` / `InitialValue` like `AudioInput` and `FileUploader` in `_unset_value_marker`, so forms stay uncommitted until submit and `clear_on_submit` still works.
- Wire `at.camera_input` and `Block.camera_input`. Do not add `.click()`.

## Files

- `lib/streamlit/testing/v1/element_tree.py` — class, parse dispatch, collection, form unset marker
- `lib/streamlit/testing/v1/app_test.py` — collection property and file registration
- `lib/tests/streamlit/testing/element_tree_test.py` — regression tests; move the inspectable-only example off `camera_input` onto `plotly_chart`

No `chat.py`, no `errors.py`, no Playwright, no Wave 5 APIs.

## Regression first

1. Add tests that fail while `camera_input` is still `UnknownElement`: `at.camera_input` missing / `set_value` raises the inspectable-only error.
2. Then implement the wrapper so a JPEG reaches the script, persists across reruns, fires `on_change` once, and stays inside a form until submit.

Cover: default and `resolution="720p"` / omitted resolution, sidebar, `get("camera_input")`, upload replace, MIME case, clear, disabled, invalid name/MIME/list/bytes, form submit and `clear_on_submit`. `click()` still raises `AppTestError`.

## Out of scope

- P3.4 `chat_input` files, P3.5 `data_editor`, P3.6 leftover inspectables
- Semantic queries, `snapshot()`, capability registry
- Cell edits, chart clicks, dialog inner widgets
- Refactoring `AudioInput` / `FileUploader` into a shared helper
- Validating that the bytes are a real JPEG

## Size

About 250–400 lines (class copy plus tests). Under the 800-line split line.

## Verification

```bash
uv run pytest lib/tests/streamlit/testing/element_tree_test.py -k "camera_input or inspectable_elements"
uv run pytest lib/tests/streamlit/testing/
make check
```
