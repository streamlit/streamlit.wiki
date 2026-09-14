# Implementation plan: Android Chrome `st.file_uploader` timeout (#11419)

Do **not** implement this yet. This document is the implementation plan only.

GitHub issue: https://github.com/streamlit/streamlit/issues/11419
Prior mitigation: https://github.com/streamlit/streamlit/pull/13132 (Streamlit 1.52)

---

## 1. Summary of the bug and confirmed current behavior

### Symptom

On Android Chrome, opening `st.file_uploader`, waiting ~15–60s in the system file picker, then selecting a file fails. The app shows **Connecting** and the file never uploads. Fast picks and desktop browsers work.

### Confirmed still present on current code

Verified by reading the current frontend (not guessed):

1. **Disconnected URL requests still reject immediately** in `App.requestFileURLs` (`frontend/app/src/App.tsx`). If `!isServerConnected() || !sessionInfo.isSet`, it calls `uploadClient.onFileURLsResponse({ errorMsg: "Connection lost. Please wait..." })`. The comment still says queue-and-retry was rejected because reconnect remounts `FileUploader` and invalidates the promise callback.

2. **No Page Visibility handling** anywhere under `frontend/` (no `visibilitychange`, `document.hidden`, `document.visibilityState`, `freeze`/`resume`).

3. **`FileUploader` in-flight state is instance-local.** `files` is `useState`. `createInitialFiles` restores only *already uploaded* files from `widgetMgr.getFileUploaderStateValue`. The original `File` object is not stored on `UploadFileInfo` in the uploader path (ChatInput already stores it for retry).

4. **Connecting timeout is still 15s / 60s Android** via module-load `isAndroidDevice()` in `frontend/connection/src/constants.ts`. `WEBSOCKET_TIMEOUT_MS` is used only in `WebsocketConnection.setConnectionTimeout` for the CONNECTING handshake.

5. **Widgets are disabled while reconnecting.** `App.tsx` sets `widgetsDisabled={inputsDisabled || connectionState !== ConnectionState.CONNECTED}`, so `FileUploader`/`Dropzone` become `disabled` as soon as the socket drops.

### End-to-end failure sequence

```
User taps Upload
  → Android Chrome opens system file picker
  → tab is backgrounded (often frozen / throttled)
  → Chrome closes the WebSocket (onclose)

WebsocketConnection FSM:
  CONNECTED → CONNECTION_CLOSED → PINGING_SERVER → CONNECTING
  CONNECTING starts wsConnectionTimeout = WEBSOCKET_TIMEOUT_MS
  Handshake cannot finish while the tab is frozen
  Timer fires → CONNECTION_TIMED_OUT → back to PINGING_SERVER
  UI: "Connecting"

User returns and selects a file
  → input.change / react-dropzone onDrop
  → FileUploader.dropHandler
  → FileUploadClient.fetchFileURLs          // promise stored in pendingFileURLsRequests
  → App.requestFileURLs                     // REJECTS (not connected)
  → FileUploader catch: error chips
  File never POSTed
```

Upload **requires a live WebSocket only for URL issuance**:

`dropHandler` → `FileUploadClient.fetchFileURLs` → `App.requestFileURLs` sends `BackMsg.fileUrlsRequest` → server `_handle_file_urls_request` → `ForwardMsg.fileUrlsResponse` → axios POST to `uploadUrl`.

The byte upload itself is HTTP (`endpoints.uploadFileUploaderFile`). Widget-state commit after upload (`setFileUploaderStateValue`) also needs the WebSocket (rerun BackMsg).

### Why PR #13132 only mitigated

PR history (commits on #13132):

1. First approach **queued** `fileUrlsRequest`s and flushed on CONNECTED (Copilot reviewed that version).
2. Final commit **"Try new approach"** abandoned the queue. Merged code:
   - Android connecting timeout 15s → 60s
   - Immediate reject + user-visible error when disconnected

Author comment in the PR and in current `App.tsx`:

> We can't queue and retry because reconnection triggers a script rerun, which remounts the FileUploader component and invalidates the promise callback.

That judgment is real but **incomplete as a reason to never queue**. Queueing is unsafe *only if* the widget's `.then()` and local `File[]` die on remount and nothing else owns them. A complete fix must queue **and** keep `File` objects + a live consumer across remount.

Copilot's queue-review notes still apply if we restore queueing: flush only when send conditions are met; do not re-queue duplicates if `sessionInfo.isSet` is still false; clear on `DISCONNECTED_FOREVER`.

Related: #12905 (same Android failure, closed as duplicate). #13627 is a different multi-select issue. `camera_input` / `chat_input` / `audio_input` share `fetchFileURLs` and can hit the same URL-request race. ChatInput also uses a system file picker.

### Other current behaviors that affect the fix

- **Quiet reconnect often does not rerun.** `handleConnectionStateChanged` requests a rerun only if `!sessionInfo.last`, the last run was interrupted, a rerun was already requested, or fragments/auto-reruns are in play. A simple `st.file_uploader` demo usually does **not** remount on reconnect. Remount **does** happen for fragment apps, interrupted runs, and host-requested reconnect. The fix must work in both cases.
- **Reconnect backoff (PR #15770)** waits 250ms–4s after close before pinging, which widens the `onChange` vs CONNECTED race when the user returns.
- **Server WS ping** is 30s interval / 30s timeout (`DEFAULT_WEBSOCKET_PING_*`). A frozen tab can be dropped by the server around ~60s even if the client timeout has not fired.
- **`server.disconnectedSessionTTL`** default is **120s**. Picker sessions longer than that get a **new** `AppSession`. URL generation uses `self.id` on the server (`app_session.py`), not the client-supplied `session_id`, so flushing after the new websocket is attached still associates uploads with the live session. The frontend must not flush with a dead client-only session id in a way that skips `handleInitialization` if we later start checking `sessionInfo.current.isConnected` (today `requestFileURLs` checks `isSet`, not `current.isConnected`).
- **`FileUploadClient` lives on `App`** and survives widget remount. `pendingFileURLsRequests` already holds resolvers until `onFileURLsResponse`. `BackendOperationClient.cleanup()` **rejects** pending ops on disconnect — file-URL requests must **not** copy that pattern.

---

## 2. Relevant existing patterns

| Pattern | Where | How this fix uses it |
|---|---|---|
| `FileUploadClient.pendingFileURLsRequests` | `frontend/lib/src/FileUploadClient.ts` | Keep the `fetchFileURLs` promise pending while disconnected; do not reject in `requestFileURLs`. |
| Immediate reject / fail-fast when disconnected | `App.requestFileURLs`, `BackendOperationClient` send path | Replace reject with queue for file URLs only. Do not reject file-URL promises in `handleConnectionStateChanged`. |
| `WidgetStateManager.elementStates` | `frontend/lib/src/WidgetStateManager.ts`, `useWidgetManagerElementState` | Persist in-flight `File[]` across remount (same pattern as Plotly figure, expander open, tab label). In-memory `Map`; `File` objects do not need serialization. |
| `UploadFileInfo.file?: File` | `frontend/lib/src/components/shared/UploadedFile/UploadFileInfo.ts` | ChatInput already stores `File` for retry. FileUploader should do the same for pending/uploading. |
| `uploadFiles()` helper | `frontend/lib/src/util/uploadFiles.ts` | AudioInput path: `fetchFileURLs` → POST → `setFileUploaderStateValue` on `widgetMgr` (App-lifetime). Good model for "completion does not depend on a mounted widget". FileUploader UX (progress, replace, directories) is richer, so do not wholesale-switch FileUploader to this helper. |
| Websocket FSM + raw timers | `frontend/connection/src/WebsocketConnection.tsx` | Add visibility gating next to `setConnectionTimeout` / `schedulePingServer`. Existing eslint exceptions for `no-restricted-properties` on raw timers. |
| E2E disconnect helper | `window.streamlitDebug.disconnectWebsocket()`, `expect_connection_status(..., DISCONNECT_WEBSOCKET_ACTION)` | `e2e_playwright/websocket_reconnects_test.py` already disconnects and asserts uploaded files **survive** reconnect. New test: **select** a file **while** disconnected. |
| Widget identity | `ElementNodeRenderer` `key={fileUploaderProto.id}` | Stable id preserves the instance when the parent list is stable; remount still happens when ancestors/tree reset. |
| Form pending uploads | `FileUploadClient.formsWithPendingRequests` | If chips move to "uploading" before URLs return, form submit-blocking still works once `uploadFile` is called. Optionally count URL-wait as pending too for forms. |

Do **not** change public Python API, proto `FileURLsRequest` shape (explicitly stability-noted in `Common.proto`), or `WEBSOCKET_STREAM_PATH`.

---

## 3. Chosen approach

Three frontend layers. All three are required; any one alone is insufficient.

```
Layer A  WebsocketConnection: visibility-aware reconnect
         (prevent handshake timeout while the picker is open)

Layer B  App + FileUploadClient: queue fileUrlsRequest while disconnected
         (win the race when input.change fires before CONNECTED)
         Shared by file_uploader, chat_input, camera_input, audio_input

Layer C  Persist in-flight File objects outside the widget instance
         (make Layer B safe across reconnect remount — the #13132 objection)
         FileUploader + ChatInput (system file picker). Camera/audio are in-tab capture.
```

**Visibility is not enough:** `visibilitychange` and `input.change` race on return; reconnect still takes ping + backoff + handshake. The request must be queueable.

**Queue is not enough:** #13132 was right that a remounted `FileUploader` drops `.then()` and `files` state. Persist `File[]` in `elementStates` and re-join the in-flight `FileUploadClient` promise on mount.

**Keep the 60s Android timeout** as a fallback for browsers that mis-report visibility. Do not treat a larger timeout as the fix. Apply visibility gating on **all** platforms (iOS file picker can background too).

No Python API, proto, or backend URL-manager changes.

---

## 4. Files to create or modify

### Modify

| File | Why |
|---|---|
| `frontend/connection/src/WebsocketConnection.tsx` | Visibility listener; defer ping/CONNECTING and pause connecting timeout while hidden; resume on visible. Remove listener on permanent disconnect. |
| `frontend/connection/src/WebsocketConnection.test.tsx` | Visibility / timeout / resume unit tests. There are currently **no** tests for `CONNECTION_TIMED_OUT` / `WEBSOCKET_TIMEOUT_MS`. |
| `frontend/connection/src/constants.ts` | Optional: export a `getWebsocketTimeoutMs()` (or keep constant). Document that visibility pause is the primary fix; Android 60s remains a fallback. No need to export `isAndroidDevice` unless tests require it. |
| `frontend/app/src/App.tsx` | Queue in `requestFileURLs`; `processPendingFileURLRequests` on CONNECTED and after `handleInitialization`; reject/clear on `DISCONNECTED_FOREVER` only. |
| `frontend/app/src/App.test.tsx` | Replace "rejects when disconnected" with queue + flush tests; cover sessionInfo-not-yet-set; cover DISCONNECTED_FOREVER. |
| `frontend/lib/src/FileUploadClient.ts` | Track in-flight URL promises **per widget id** so a remounted widget can join the same promise. Do not reject these on generic disconnect. |
| `frontend/lib/src/FileUploadClient.test.ts` | Join-existing-promise, pending map cleanup on resolve/reject. |
| `frontend/lib/src/components/widgets/FileUploader/FileUploader.tsx` | Persist pending `File[]` in `elementStates`; store `File` on `UploadFileInfo`; show uploading chips immediately; resume on mount; pass widget id into `fetchFileURLs`. |
| `frontend/lib/src/components/widgets/FileUploader/FileUploader.test.tsx` | Pending persist, remount resume, delayed `fetchFileURLs` (queued) then upload. |
| `frontend/lib/src/components/widgets/ChatInput/fileUpload/createDropHandler.ts` and/or `ChatInput.tsx` | Same persist/resume for chat file attachments (system picker). |
| `frontend/lib/src/components/widgets/ChatInput/ChatInput.test.tsx` (and/or `createDropHandler.test.ts`) | Remount / delayed URL tests as needed. |
| `frontend/lib/src/components/widgets/FileUploader/FileDropzone.tsx` | Only if Layer B e2e shows `onDrop` never fires while `widgetsDisabled`: keep the hidden `<input type="file">` enabled so a picker opened while connected can still deliver `change` after disable. Prefer proving this with a test before changing UI disable behavior. |

### Create

| File | Why |
|---|---|
| `frontend/lib/src/components/widgets/FileUploader/pendingUploads.ts` (optional small helper) | Shared `PENDING_FILES_STATE_KEY`, persist/restore helpers used by FileUploader and ChatInput. Skip a new file if a 10-line inline helper is enough. |
| `e2e_playwright/st_file_uploader_disconnect_upload_test.py` **or** a new test in `e2e_playwright/websocket_reconnects_test.py` | Playwright: open chooser → disconnect WS → set files → assert upload after reconnect. Reuse `websocket_reconnects.py` (already has `st.file_uploader`). |

### Do not modify (unless a test proves it is required)

- Python `st.file_uploader` / `file_uploader.py`
- `proto/streamlit/proto/Common.proto` (`FileURLsRequest` stability note)
- `lib/streamlit/runtime/app_session.py` `_handle_file_urls_request` (already uses live `self.id`)
- CameraInput / AudioInput **unless** shared `fetchFileURLs` queue is insufficient (in-tab capture; they get Layer B for free)
- Raising `WEBSOCKET_TIMEOUT_MS` further or adding more UA special cases

---

## 5. Implementation steps (in order)

### Step 0 — Guardrails

- No public Python API changes.
- Do not reject `fetchFileURLs` on transient disconnect.
- Do not call `FileUploadClient` / pending URL cleanup from `handleConnectionStateChanged` the way `backendOperationClient.cleanup()` works.
- Do not add a new FSM state if existing states can wait (`PINGING_SERVER` with deferred ping is enough).

### Step 1 — Layer A: visibility-aware reconnect (`WebsocketConnection`)

Listen to `visibilitychange` (and `freeze`/`resume` when present) on `document` in the constructor; unregister in `DISCONNECTED_FOREVER` / `closeConnection` as appropriate.

While `document.visibilityState !== "visible"` (or on `freeze`):

1. **Do not start a new health probe.** If `schedulePingServer` would run, set a `pingDeferredWhileHidden` flag instead.
2. **Do not let `wsConnectionTimeout` fire.** If already CONNECTING, `clearTimeout` the connecting timer and remember it was paused.
3. Do **not** invent a new FSM state. Stay in `PINGING_SERVER` or `CONNECTING`.

On visible / `resume`:

1. If `PINGING_SERVER` and ping was deferred, call `pingServer()` immediately (skip leftover hidden backoff, or keep one short delay — prefer immediate to shrink the picker-return race).
2. If `CONNECTING` and the timeout was paused, start a **fresh** `WEBSOCKET_TIMEOUT_MS` window (visible-time only, not wall-clock including picker time).

Notes:

- `WEBSOCKET_TIMEOUT_MS` is computed at module load from `navigator.userAgent`. Leave that; visibility pause makes the Android 60s mostly redundant but still a backstop.
- Do not disconnect a healthy CONNECTED socket just because the tab hid. Only pause **reconnect** work after Chrome already closed it.
- Heartbeat-ack reconnect in `ConnectionManager` can still fire if the host configured it; out of scope unless tests show it competing with the picker. Do not start a new reconnect storm while hidden if easy to gate.

### Step 2 — Layer B: queue `fileUrlsRequest` (`App` + existing `FileUploadClient` promises)

Replace the reject branch in `App.requestFileURLs`:

```text
if (isConnected && isSessionInfoSet):
    send BackMsg.fileUrlsRequest
else:
    append { requestId, files } to pendingFileURLRequests
    log warn (keep)
    do NOT call onFileURLsResponse with errorMsg
```

`FileUploadClient.fetchFileURLs` already creates a resolver and stores it in `pendingFileURLsRequests`. Leaving it pending is the whole point.

`processPendingFileURLRequests`:

- Call when `handleConnectionStateChanged` enters `CONNECTED`.
- Also call at the end of `handleInitialization` ( Copilot on #13132: CONNECTED can precede `sessionInfo` on first connect; pending file picks are rare there but the same flush must not re-queue).
- **Send condition** (match today's successful send, not `sessionInfo.current.isConnected`): `isServerConnected() && sessionInfo.isSet`. After a quiet reconnect, `current.isConnected` stays false until the next `NewSession`, which may never come. Flushing only when `current.isConnected` would stall forever on the common file-uploader path.
- Snapshot the queue, clear it, then `requestFileURLs` each item (re-queues if still not ready — so the `sessionInfo.isSet` guard in the processor is required to avoid infinite growth).
- On `DISCONNECTED_FOREVER`, reject each queued request via `onFileURLsResponse({ errorMsg })` and clear the array (Copilot memory-growth note).

Do **not** wait for `NewSession` to flush when the session was restored: server `get_upload_urls(self.id, ...)` uses the websocket's `AppSession`.

Optional cap: if a request sits queued longer than `server.disconnectedSessionTTL` (120s) it is already a lost session; rejecting with the existing connection-lost message is acceptable. Not required for v1 if `DISCONNECTED_FOREVER` is the only hard reject.

### Step 3 — Layer C: persist `File` objects and resume after remount

**3a. `FileUploadClient`: join in-flight URL requests per widget**

Extend `fetchFileURLs(files, widgetId?: string)` (or an options object to avoid a confusing positional API):

- If `widgetId` is set and that widget already has an in-flight promise for **this same File batch**, return it (remount joins; dropHandler and mount effect share one promise).
- Keying: widget id + a generation/request id stored in `elementStates` with the files, **or** an array of `{ files, promise }` per widget so multiple concurrent batches (multi-file add) do not collapse incorrectly.
- `finally`: drop the entry when the promise settles.
- Keep the existing no-`widgetId` path for CameraInput / AudioInput / `uploadFiles()`.

**3b. `FileUploader`**

On drop, **before** `fetchFileURLs`:

1. `widgetMgr.setElementState(element.id, "pendingUploadFiles", acceptedFiles)` (and a generation if needed).
2. Add `UploadFileInfo` chips immediately with `file: File`, status `uploading` (progress 0), so the user sees work during reconnect instead of a blank dropzone.
3. Call `fetchFileURLs(acceptedFiles, element.id)`.
4. On resolve: POST via existing `uploadClient.uploadFile` (do not add a second chip).
5. On settle: `deleteElementState(element.id, "pendingUploadFiles")`.

`createInitialFiles` / mount:

1. Restore uploaded files from widget state (existing).
2. If `elementStates.pendingUploadFiles` is non-empty, show uploading chips and call `fetchFileURLs` with the widget id (joins in-flight promise if Layer B already started it).
3. Use a per-instance "this mount already owns the drop callback" ref so a **live** instance that just dropped does not double-start. Resume **only** when pending files exist and this instance did not originate the drop.

Unmount gap: URLs resolve after unmount and before remount → old `.then()` must no-op (`mountedRef`); new mount awaits the **same already-resolved** promise and continues POST. That is why join-by-widget-id is required.

If POST completes while unmounted: prefer completing widget state through `widgetMgr.setFileUploaderStateValue` (as `uploadFiles()` does) **or** relying on the remounted instance's `.then()` after join. The join approach is enough if the promise is not discarded.

**3c. ChatInput**

Same persist/resume for `createDropHandler` / `ChatInput` file state. ChatInput already puts `File` on error `UploadFileInfo` for manual retry; automatic resume should not require the user to tap retry after Android picker disconnect.

**3d. CameraInput / AudioInput**

No FileUploader-style persist in v1. They use in-tab `getUserMedia` / MediaRecorder. They still benefit from Layer B. AudioInput's `uploadFiles()` already writes `widgetMgr` if the promise survives.

### Step 4 — File input vs `widgetsDisabled` (verify, then maybe patch)

`widgetsDisabled` is true whenever `connectionState !== CONNECTED`. react-dropzone `disabled` sets the input `disabled`. #13132's reject path implies Android `onDrop` **does** run while disconnected, so this may already be fine.

During implementation: the Playwright test in Step 5 must use the real dropzone/file-chooser path. If `onDrop` never runs, change `FileDropzone` so the hidden file input stays enabled (button/overlay can still look disabled). Do not globally stop disabling widgets during Connecting.

### Step 5 — Tests (see §7)

Unit tests first (Layers A–C), then Playwright disconnect-while-chooser-open.

### Step 6 — Manual check (optional, not blocking)

If an Android device is available: picker open > 60s, then select. Not required to land the PR; the Playwright + unit suite is the merge bar.

---

## 6. Key decisions and trade-offs

### Where to persist `File` objects

**Decision: `WidgetStateManager.elementStates` keyed by widget `element.id`, plus in-flight promises on `FileUploadClient`.**

| Place | Pros | Cons |
|---|---|---|
| `elementStates` | Existing remount pattern; cleaned up with inactive widgets; in-memory `File` is fine | Cleared if the widget disappears from the tree for a run |
| `FileUploadClient` | Survives remount; already holds URL promises | Not widget-lifecycle aware; must key by widget id |
| Module global / `window` | Simple | Breaks tests, SSR, multiple apps |
| IndexedDB | Survives reload | Useless: `File` from picker is already in memory; reload kills the picker result |

Use **both** `elementStates` (the `File[]` + UI resume) and `FileUploadClient` (the pending URL promise). `FileUploadClient` alone cannot restore chips; `elementStates` alone cannot join a promise created by the previous instance.

Do **not** put `File` blobs into proto widget state / `session_state`.

### Script rerun remount

Reconnect **may or may not** rerun. Fragment apps and interrupted runs remount. `createInitialFiles` on remount would wipe in-flight files without Layer C.

Do **not** suppress reconnect reruns to "save" the uploader. That would break fragment re-init and interrupted-run recovery.

Do **not** rely on the old instance's `setFiles` after unmount.

`FileUploader` is `memo` + `key={fileUploaderProto.id}`. Treat remount as possible, not guaranteed.

### Visibility vs timeout pause vs queue

| Mechanism | What it solves | What it misses |
|---|---|---|
| Pause CONNECTING timeout / defer ping while hidden | Handshake does not fail 15s/60s into a long picker | Return race: `change` fires before CONNECTED; backoff still exists |
| Queue URL requests | `change` while disconnected still uploads after CONNECTED | Remount drops `.then()` and `File[]` (#13132) |
| Persist Files + join promise | Remount-safe queue | Does not keep the socket alive during the picker |

All three. Visibility is **not** Android-only.

Do **not** freeze the FSM in CONNECTED while hidden if Chrome already closed the socket.

### Flush timing vs `sessionInfo.current.isConnected`

Flush when `isServerConnected() && sessionInfo.isSet`, matching the current send predicate. After `sessionInfo.disconnect()`, `isSet` is still true and `current.sessionId` is the restored id. Waiting for `current.isConnected` (set only in `handleInitialization` on `NewSession`) would fail quiet reconnect.

### Showing UI during the wait

Today accepted files are not chipped until URLs return (`uploadFile` adds them) or fetch fails. A queued request would look like a no-op. **Add uploading chips immediately** (and persist `File`). Slight behavior change on desktop too (spinner appears before URL RPC); that is correct.

### Forms

If chips are `uploading` before `uploadClient.uploadFile`, form pending-request counting may lag until POST starts. Acceptable. Optionally increment form pending at drop; keep existing increment/decrement pairing correct.

---

## 7. Test strategy

No Python widget-behavior tests are required (no API / proto / server URL logic change). Optional: none.

### Frontend unit tests

**`WebsocketConnection.test.tsx`**

- Hidden tab: entering CONNECTING does not fire `CONNECTION_TIMED_OUT` even if fake timers advance past `WEBSOCKET_TIMEOUT_MS`.
- Becoming visible: paused CONNECTING starts a timeout; fake timers then fire `CONNECTION_TIMED_OUT` if still connecting.
- Hidden `PINGING_SERVER`: `pingServer` / health fetch is not started until visible.
- Visible resume from deferred ping: ping runs.
- Listener removed after `disconnect()` so tests do not leak.

Mock `document.visibilityState` / `hidden` with configurable getters and `dispatchEvent(new Event("visibilitychange"))`. Use fake timers already common in this file.

**`App.test.tsx` (`describe("App.requestFileURLs")`)**

- Connected + session set: still sends `fileUrlsRequest` BackMsg (existing test).
- Disconnected: **does not** send; **does not** call `onFileURLsResponse` with error; after mock CONNECTED + `sessionInfo.setCurrent`, sends the queued BackMsg.
- CONNECTED but `sessionInfo` not set: stays queued; `handleInitialization` / set session then flush.
- `DISCONNECTED_FOREVER`: queued request gets `onFileURLsResponse` error and queue is empty.
- Remove/replace the current test `rejects with error when server is disconnected`.

**`FileUploadClient.test.ts`**

- Second `fetchFileURLs` with the same widget id returns the same promise until settle.
- After resolve/reject, a new call creates a new request.
- Existing resolve/reject/`requestFileURLs` tests still pass.

**`FileUploader.test.tsx`**

- Existing: URL fetch failure still shows error chips; in-flight spinner still exists.
- New: `fetchFileURLs` hangs → uploading chip appears **before** URLs resolve.
- New: remount with `widgetMgr.setElementState(id, "pendingUploadFiles", [file])` and a hanging/joined `fetchFileURLs` → still shows chip; when URLs resolve, `uploadFile` is called.
- New: store `File` on `UploadFileInfo` so remount has a real blob.

**ChatInput** (lighter): delayed `fetchFileURLs` then upload; pending files survive remount if ChatInput persist is implemented.

### E2E (Playwright)

Add to `e2e_playwright/websocket_reconnects_test.py` (app already has `st.file_uploader`) **or** a dedicated test module that reuses that script:

```text
1. wait_for_app_run
2. with expect_file_chooser: click stFileUploaderDropzone
3. expect_connection_status(..., window.streamlitDebug.disconnectWebsocket())
4. file_chooser.set_files([...])
5. wait until CONNECTED (stStatusWidget detached, same as existing tests)
6. expect stFileChipName + st.text contents of the file
7. wait_for_app_run
```

That is the closest no-phone simulation of "picker open → socket dies → user confirms file".

Optional second E2E: `page.evaluate` to stub `document.hidden` / `visibilityState` and dispatch `visibilitychange` around disconnect, to exercise Layer A in a real browser. CDP `Page.setWebLifecycleState` is Chrome-only; keep it `pytest.mark.skip_browser` if used. Layer A is primarily unit-tested.

Do **not** add a long real-time 60s sleep. Fake timers in unit tests; disconnect helper in E2E.

Existing `test_retain_uploaded_files_when_websocket_connection_drops_and_reconnects` must keep passing (already-uploaded file, not in-flight pick).

### What Playwright cannot prove

- Android Chrome actually closing the socket when the **real** system picker is open.
- Frozen-tab timer behavior vs jsdom fake timers.

Call that out in the PR; 1.52 was manually verified on Android. If a device is available, picker > 60s is the gold-standard check.

---

## 8. How to simulate the Android picker disconnect without a phone

| Layer | Simulation |
|---|---|
| Connecting timeout while "backgrounded" | Unit: fake `visibilityState = "hidden"`, advance timers past 15s/60s, assert no `CONNECTION_TIMED_OUT`; then visible and assert timeout can fire. |
| URL request while disconnected | Unit: `App.requestFileURLs` with mock disconnected `ConnectionManager`; then flip to CONNECTED and assert `sendMessage`. |
| Widget remount during in-flight URL wait | Unit: render FileUploader, start upload with deferred `fetchFileURLs`, unmount, remount with same `widgetMgr`/`uploadClient`, resolve URLs, assert POST. |
| Full UI race | Playwright: file chooser open → `streamlitDebug.disconnectWebsocket()` → `set_files` → wait for reconnect → assert chip + script output. |
| Visibility in a real browser | Optional Playwright `page.evaluate` to override `document.hidden` + `visibilitychange`. Does not freeze the process or close the socket by itself; combine with debug disconnect. |

Do not use `page.set_input_files` on a connected widget as the only E2E (that is the already-passing happy path). The new test must disconnect **between** chooser open and `set_files`.

---

## 9. Risks / what not to do

**Do not**

- Land queue-and-retry **without** Layer C. That is exactly what #13132 reverted.
- Reject file-URL promises in `handleConnectionStateChanged` (unlike `BackendOperationClient.cleanup()`).
- Flush only when `sessionInfo.current.isConnected` (quiet reconnect never sets it).
- Raise `WEBSOCKET_TIMEOUT_MS` again (120s, 5 min, …) as the product fix.
- Gate visibility handling on `isAndroidDevice()` only.
- Add a new FSM state without a strong need (`WAITING_FOR_VISIBILITY` etc.).
- Change `st.file_uploader` Python signature, proto `FileURLsRequest`, or upload URL format.
- Persist `File` into proto / session state / disk.
- Re-upload from both old and new instances (double POST). Use mounted ref + join-by-widget-id.
- Block form submit forever if a queued request is never flushed (reject on `DISCONNECTED_FOREVER`; consider a long-stop timeout).
- Disable reconnect entirely while hidden if the tab is visible in a desktop background window that still runs JS — use `document.visibilityState`, not `hasFocus`.
- Assume `widgetsDisabled` prevents `onDrop`; verify with the new E2E before changing dropzone disable behavior.
- Scope the PR to FileUploader only for Layer B — `fetchFileURLs` is shared; queue in `App.requestFileURLs` once.

**Watch**

- `pendingFileURLRequests` growth if flush conditions are wrong (Copilot #13132).
- `elementStates` leak: delete pending key when upload settles; `removeInactive` after a run where the widget is gone.
- Session TTL 120s: user in picker longer than TTL gets a new session; upload should still succeed on the new session after reconnect + flush; script may rerun and look like a refresh. Acceptable; do not try to keep the old `AppSession` alive from the client.
- Strict Mode double mount in tests: join-by-widget-id must be idempotent.

---

## 10. Suggested PR breakdown (optional)

Single PR is fine (all three layers are one user-visible fix). If splitting:

1. Layer A + tests (safe, independently useful for any mobile backgrounding).
2. Layers B+C + App/FileUploader/ChatInput tests + Playwright.

Do not merge B without C.

---

## 11. Definition of done

- Android-style sequence (chooser open → WS down → file chosen → reconnect) uploads in Playwright without the user picking twice.
- Disconnected `fetchFileURLs` stays pending and flushes on CONNECTED in `App` unit tests.
- Hidden-tab connecting timeout does not fire in `WebsocketConnection` unit tests.
- FileUploader remount during a pending URL request still POSTs the original `File`.
- Existing file-uploader, chat-input upload, and websocket-reconnect e2e tests pass.
- No Python API or proto changes.
- 60s Android timeout may remain as fallback; it is not the fix.
