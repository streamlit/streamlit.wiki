# Implementation plan: `st.chat_input(accept_audio=True)` waveform disappears after the textarea expands (#17528)

Branch: `fix/chat-input-audio-waveform` · Issue: https://github.com/streamlit/streamlit/issues/17528 · Label: `change:bugfix`

## 1. Bug summary and reproduction notes

**Symptom:** with `st.chat_input(accept_audio=True)`, the recording waveform renders on the first recording. Once the textarea expands to multiple lines (Shift+Enter), every later recording shows an empty waveform strip. It stays broken until the page is reloaded. Audio is still captured and submitted correctly, and nothing is logged to the console.

**Repro** (Playwright with a fake mic; files in `work-tmp/debug/`: `issue_17528_app.py`, `issue_17528_repro.py`, `issue_17528_hosts.py`, output in `issue_17528_out/`):

| Scenario | Observed (before fix) |
|---|---|
| Plain input | 1st recording: one attached WaveSurfer shadow host inside the chat input, 2 canvases (600x32), painted. After Shift+Enter: that host is detached (`isConnected: false`) and the chat input has 0 mounted hosts. 2nd and 3rd recordings (expanded, then cleared back to compact): 0 canvases in the visible container, empty strip. Audio still submits. |
| Multiline `session_state` prefill | First render uses `""`, so the compact layout mounts and WaveSurfer is created. `setValue` then expands the input, and the host is detached right after load. The first mic click records, but the waveform is empty. |
| `height=200` / `height="stretch"` | Clicking the mic does nothing visible: no recording UI and no error tooltip. Unhandled rejection `Record backend not initialized` (`useWaveformController.ts:331`). So `accept_audio` with any non-content height can never record. |

## 2. Root cause

`frontend/lib/src/components/widgets/ChatInput/ChatInput.tsx`:
- `waveformContainerRef` is created at `:164` and passed to `useWaveformController` at `:828-832`.
- `:1036-1041`: `hasExpandedHeight = hasConfiguredHeight || autoExpand.isExtended`.
- `:1117`: `{hasExpandedHeight && !isRecording ? <StyledToolbarRow>… : <>…</>}`. The waveform container (`:1211-1214`) exists only in the compact (fragment) branch.
  - Compact to expanded unmounts the div. Recording switches back to the fragment branch and mounts a new div, while WaveSurfer stays bound to the detached original.
  - With a configured height, the first render is already the toolbar branch, so `containerRef.current` is `null` at init.
- `:866-883`: `handleMicClick` awaits `controller.start()` without try/catch, and `handleMicClickVoid` drops the rejection, so failures are silent unhandled rejections.

`frontend/lib/src/components/audio/core/useWaveformController.ts`:
- `:187-190`: `initializeWaveSurfer` reads `containerRef.current` once and returns early if it is null.
- `:212`: `WaveSurfer.create({ container })` binds the instance once. `:256` sets `isInitializedRef = true`.
- `:270-284`: the init callback and effect depend on the ref object, theme, sample rate and padding, never on the DOM node.
- `:326-332`: `start()` retries init, and throws `"Record backend not initialized"` if the container is null.

**Why the hook isn't the place to fix it:**
- In wavesurfer.js v8, the record plugin snapshots `wavesurfer.options` (including `container`) when recording starts and restores them on stop. Moving the container with `setOptions` is therefore fragile.
- Re-initializing on container change doesn't fit either: the new div mounts only after `start()` flips state to `"recording"`.

**Fix:** keep one container DOM node mounted at a stable position in the ChatInput tree.

## 3. Relevant existing patterns

- **AudioInput** always renders its container (`StyledWaveSurferDiv`, testid `stAudioInputWaveSurfer`) and only toggles visibility, so it is unaffected. It wraps `controller.start()` in try/catch.
- **The ChatInput waveform is already hidden when idle:** `StyledWaveformContainer` uses `display: isRecording ? "flex" : "none"`. WaveSurfer already gets created in this hidden container in the compact layout.
- **Flex ordering:** `StyledLeftCluster` uses `order: -1` in non-expanded mode.
- **Test IDs** follow `stChatInput<Thing>`. The new one is `stChatInputWaveform`.
- **Recording errors:**
  - The `recordingError` state is set from controller events (`"Microphone access denied"` / `"Recording failed"`) and is shown as an error tooltip on the mic button.
  - `WaveSurferRecordBackend` calls `onPermissionDenied()` / `onError()` and then throws, so the new catch must not overwrite the specific message.

## 4. Files to modify

| File | Change |
|---|---|
| `frontend/lib/src/components/widgets/ChatInput/ChatInput.tsx` | Hoist the waveform container out of the layout ternary, add the testid, and catch `start()` rejections |
| `frontend/lib/src/components/widgets/ChatInput/styled-components.ts` | JSDoc on `StyledWaveformContainer` only |
| `frontend/lib/src/components/widgets/ChatInput/ChatInput.test.tsx` | New regression tests |
| `e2e_playwright/st_chat_input.py` | New `audio_height_200` route |
| `e2e_playwright/st_chat_input_test.py` | Aggregated regression test |

Unchanged: `useWaveformController.ts`, `WaveSurferRecordBackend.ts`, `AudioInput.tsx`.

## 5. Implementation steps

### Step 1: Hoist the waveform container (`ChatInput.tsx`)

Inside `<StyledInputRow>`, render the `StyledWaveformContainer` / `StyledChatAudioWave ref={waveformContainerRef} data-testid="stChatInputWaveform"` right after the `{!isRecording && <StyledTextareaWrapper>…}` block and before the layout ternary. Remove the old copy from the compact fragment.

Why the node survives: `StyledInputRow`'s children are always `[textarea-or-false, WaveformContainer, ternary]`, so React keeps the waveform node at index 1 in every layout.

Why the layout is unchanged:
- **Idle:** the container is `display: none`, so it is not a flex item and adds no gap.
- **Recording:** the textarea is unmounted and the row layout is used. The DOM order is `[Waveform, Left(order -1, empty), Right]`, which renders visually as `Left, Waveform, Right`, the same as today.

### Step 2: JSDoc on `StyledWaveformContainer`

Note that it is always mounted (WaveSurfer binds to its child once) and is `display: none` while idle.

### Step 3: Surface `start()` failures

```tsx
try {
  await controller.start()
} catch (error) {
  LOG.error("Failed to start recording:", error)
  setRecordingError(prevError => prevError ?? "Recording failed")
}
```

The functional updater keeps a more specific message the controller already reported, such as "Microphone access denied".

## 6. Test strategy

### 6a. Frontend unit tests (`ChatInput.test.tsx`)

1. **Same node through compact, expanded and recording:**
   - Use a stateful controller mock where `start()` sets `"recording"` and `cancel()` sets `"idle"`.
   - Render compact, then rerender with `heightConfig: { pixelHeight: 200 }` (same `hasExpandedHeight` branch as an auto-expanded textarea), click mic, then cancel.
   - Assert that `getByTestId("stChatInputWaveform")` is the same node each time and is the node in the `containerRef` passed to the hook, and that it is visible only while recording.
2. **Container present at first render with a configured height** (`it.each` over pixel height and stretch): the `containerRef.current` passed to the hook is the hidden waveform node.
3. **`start()` rejection surfaces an error** (`it.each`):
   - Generic rejection: show "Recording failed".
   - Rejection after `onPermissionDenied`: keep "Microphone access denied".
   - In both cases, no unhandled rejection.

### 6b. E2E

- App: add an `audio_height_200` route (`accept_audio=True, height=200`).
- Test `test_audio_waveform_renders_after_layout_changes` (skipped on webkit like the other audio tests):
  - On `audio_only`: expand with Shift+Enter, record, assert a waveform canvas is visible, then approve.
  - Record again in compact and assert the canvas is still visible, then cancel.
  - On `audio_height_200`: record, assert the canvas is visible and there is no error tooltip, then approve and check the submitted audio.
- No snapshots of the recording state (the animation is non-deterministic).
- Run the full `st_chat_input_test.py` to confirm there are no snapshot diffs in existing layouts.

### 6c. Verification

Rerun `work-tmp/debug/issue_17528_repro.py` (`SCENARIO=all`) against `make debug work-tmp/debug/issue_17528_app.py`. Expected:
- Connected WaveSurfer hosts and painted canvases in every scenario.
- No `Record backend not initialized` errors.

## 7. Phase 4 QA: warranted

This is a user-visible widget interaction. QA should cover:
- Compact, expanded (Shift+Enter), stacked, prefilled multiline, `height=200` and `height="stretch"`.
- Files attached while expanded, and a theme switch while expanded.
- Permission denied, keyboard, and the console.
- Idle layouts identical to `develop`.

## 8. Risks and notes

- **Snapshots:** none expected to change.
- **Configured height, recording layout (newly reachable):** while recording, the input collapses to the standard recording row, the same way an auto-expanded input already collapses. Mention it in the PR.
- **Focus:** starting a recording from the toolbar layout drops focus. This is pre-existing and out of scope.
- **WaveSurfer at mount:** configured-height inputs now create a WaveSurfer instance at mount, which every compact input already does.
- **Webkit:** the audio E2E is skipped there, as it is for the existing audio tests.
