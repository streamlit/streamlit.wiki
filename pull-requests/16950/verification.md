# Phase 4 verification: #11419

Issue: https://github.com/streamlit/streamlit/issues/11419

Android Chrome backgrounds the tab in the system file picker, which drops
the WebSocket. Selecting a file on return used to fail because
`requestFileURLs` rejected while disconnected and FileUploader lost in-flight
`File` objects on remount.

## How the three layers map to the issue

| Failure step | Fix |
|---|---|
| Handshake timeout while the picker freezes the tab | Layer A: pause CONNECTING timeout and defer health pings while hidden |
| `input.change` fires before CONNECTED | Layer B: queue `fileUrlsRequest` until CONNECTED + `sessionInfo.isSet` |
| Reconnect remounts FileUploader and drops `.then()` / local `File[]` | Layer C: persist Files in `elementStates`, join in-flight URL promises by widget id |
| Dropzone input disabled during Connecting | Keep hidden `<input type=file>` enabled when only connection-disabled |

## Tests that stand in for a physical Android picker

- Unit: visibility pause, queue+flush, remount resume, immediate uploading chips
- E2E: `test_upload_file_selected_while_websocket_is_disconnected` in
  `websocket_reconnects_test.py` (open chooser → disconnect WS → set files →
  chip + script output). Full `websocket_reconnects_test.py` passed (8 tests).

Manual Android picker >60s was not run (no device). Not blocking.

## Plan divergences kept on purpose

- ChatInput: pass `widgetId` so URL requests can join; no remount File persist.
  Quiet reconnect (the common `st.file_uploader` path) does not remount.
  ChatInput still benefits from Layers A and B.
- CameraInput / AudioInput: Layer B only (in-tab capture).
- No `pendingUploads.ts` helper; key lives on FileUploader.
- Pending `File[]` is cleared when the widget is ready (upload finished or
  failed), not when URL fetch settles, so a remount during HTTP POST still
  has the Files.
