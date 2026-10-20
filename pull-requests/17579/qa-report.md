# QA Report: chat_input audio waveform after layout changes (#17528)

## Summary
- **Date:** 2026-10-20
- **Branch:** `fix/chat-input-audio-waveform` (uncommitted working tree)
- **Total tests:** 40 scripted scenarios (20 per theme, light + dark). In addition: 24 cross-build idle pixel comparisons, 10 cross-build recording-geometry comparisons, and a before/after check on a baseline build.
- **Passed:** 40 / 40 (all cross-build comparisons identical)
- **Failed:** 0
- **Blocked:** 0
- **Regressions found:** none

## Overall status
**PASS.** The fix resolves every variant of #17528 that was tested and leaves idle layouts pixel-identical to `develop`. Everything in "Issues found" is pre-existing or an observation, not a blocker.

## How it was tested
- `make debug work-tmp/qa-chat-input-audio-waveform/test_app.py` (App URL `http://localhost:3002`, session `work-tmp/debug/20261020-094211-test_app.py-95538/`).
- Playwright Chromium with `--use-fake-ui-for-media-stream --use-fake-device-for-media-stream` and microphone permission granted. Each scenario ran in a light context and a dark context (`color_scheme`). Streamlit follows the system theme.
- **Animation check:** the fake device is mostly silent, so the live waveform is a flat dashed line. The main suite wraps `getUserMedia`: it still calls the real one first, so permissions are exercised, then returns an amplitude-modulated tone. "Animates" then means all of the following:
  - exactly one WaveSurfer shadow host sits inside the visible `stChatInputWaveform` node;
  - the canvases are visible and painted;
  - the canvas content changes across 5 samples taken over 2s.

  A separate test (F0) runs the raw fake-device stream with no wrapper.
- **Baseline for "same as before":** a copy of `frontend/` with `ChatInput.tsx` / `styled-components.ts` restored from `HEAD`, served by a second Vite on :3050 against the same backend. The diff is frontend-only. The copy has been deleted.
- **In-page check:** the hidden waveform node was moved to its pre-fix DOM position (compact: between the clusters; toolbar layout: removed). Bounding boxes and element pixels were then compared with the node in its new position.

## Test results

### Passed tests
| ID | Scenario | Notes (both themes) |
|----|----------|---------------------|
| F1 | Compact: record -> cancel -> record -> approve | Animates both times, cancel produces no submission, approve submits a ~65KB wav |
| F2 | Issue path: Shift+Enter -> record x3 (adding a line between cycles) -> clear -> record -> approve | Animates every time; text preserved after each cancel; exactly 1 connected host; recording row 58px |
| F3 | Stacked (long single line, 500px container) -> record -> cancel | Animates; recording row geometry identical to the pre-fix DOM order (in-page and cross-build); stacked text restored |
| F4 | Multiline `st.session_state` prefill -> first record after load | Animates on the first click (baseline: 0 painted pixels) |
| F5 | `height=200` record -> cancel -> record -> approve | Recording starts and animates; no error tooltip; approve submits audio; idle height restored after cancel |
| F6 | `height="stretch"` in `st.container(height=300)` | Same as F5 |
| F7 | `accept_file="multiple"` + audio, 2 files attached while expanded -> record | File button gone during recording, chips stay, button back after cancel; approve submits `files=2` + audio + text |
| F8a | Permission denied (`getUserMedia` -> `NotAllowedError: Permission denied`) in compact, expanded, h200, stretch, bottom | Tooltip "Microphone access denied" each time, and after a second click; no recording UI; no unhandled rejection |
| F8b | Real browser denial (CDP `Browser.setPermission` = denied, new-headless Chromium) in h200, stretch, expanded, compact | "Microphone access denied" |
| F9 | `st.bottom` (compact + expanded), columns (plain + files), sidebar (expanded) | Animates in all; approve submits; geometry ok. "Inside a container" is covered by F1-F7 |
| F10 | `accept_audio=False` compact and `height=200` | No mic button; idle compact/toolbar layouts unchanged; text submit works |
| F11 | Live theme switch (`prefers-color-scheme`) while expanded -> record; also h200; switch back -> record | WaveSurfer re-initializes into the live node and animates |
| F0 | Raw fake-device stream (no synthetic audio) in compact, expanded, h200, stretch | Dashed silent waveform painted in the live node; approve submits audio |
| E1 | 5 rapid record/cancel cycles alternating expanded and compact | Still animates; 1 host in the chat input |
| E2 | Approve with multiline text, then record again right after the rerun | Works; text `'a\nb'` is submitted with the audio |
| E3 | Generic start failure (`NotFoundError`) on h200 and compact | "Recording failed"; typing clears the error |
| E3b | WaveSurfer chunk fails to load (`page.route` abort) | Click shows "Recording failed" (start rejects "Record backend not initialized"); the rejection is caught |
| E4 | Denial message variants | Observation, see Issue 2 |
| V4 | 400px viewport: expanded compact, h200, bottom | Animates; waveform fits between the left edge and the buttons |
| I1 | Keyboard: Tab to mic + Space/Enter in compact, Enter/Space in expanded toolbar, Enter on h200 | All start recording and animate (with a realistic 300ms pause after cancel; see Issue 1) |
| V1 | Idle layouts in-page (pre-fix DOM swap) | Boxes + pixels identical for compact, stacked, expanded, prefilled, h200, stretch, files, bottom, columns, sidebar, no-audio |
| V1x | Idle layouts cross-build (baseline vs fix) | 12 states x 2 themes pixel-identical: compact, stacked, expanded, prefilled, h200, stretch, files expanded, col2 files, sidebar, bottom, no-audio, no-audio h200 |
| V2x | Recording geometry cross-build | Identical for compact, stacked, bottom, column, sidebar (both themes) |
| I4 | Console | No `pageerror` / `unhandledrejection` in any test. Happy paths log nothing new. Error paths only log the expected `LOG.error` lines ("Permission denied...", "Failed to start recording: ..."). Backend log has no errors |

### Before/after confirmation (baseline :3050 vs fix :3002, same app)
| Case | Baseline (pre-fix) | Fix |
|------|--------------------|-----|
| Prefilled multiline, first record | recording, 0 painted px, 0 hosts in input | 6544 painted px, 1 host |
| Shift+Enter expanded, record | 0 painted px, 0 hosts | 7280 painted px, 1 host |
| `height=200` mic click | no recording UI, no error, unhandled `Record backend not initialized` | recording, painted |
| `height="stretch"` mic click | same as above | recording, painted |

### Failed tests
None.

### Blocked tests
None. Not covered: Firefox/WebKit (Chromium only; the implementer's Firefox run of the new E2E test passed), a real hardware microphone, theme change *during* an active recording, `@st.fragment`/`st.dialog` hosts.

## Issues found

### Issue 1: Restarting a recording within ~50ms of cancelling produces a dead recording (pre-existing, not a regression)
- **Severity:** Low (practically unreachable at human speed; pre-existing)
- **Test ID:** I1 (found while testing the keyboard; I1 now uses a 300ms pause)
- **Description:** If the mic is activated again almost immediately after Cancel, the new recording shows a blank waveform (0 painted pixels for the whole 2s window). Approving it fails with "Recording failed", nothing is submitted, and the console logs `Recording error: Error: Not currently recording` and `Invalid or empty blob provided`.
- **Reproduced on baseline and fix:**

  | Build | Trigger | Blank recordings |
  |-------|---------|------------------|
  | fix | keyboard (focus + Enter), 3 runs | 3/8, 3/8, 4/8 |
  | baseline | keyboard (focus + Enter), 2 runs | 4/8, 4/8 (a third run gave 0/8) |
  | fix | Space | 4/8 |
  | fix | raw mouse click, 0ms gap | 3/6 |
  | fix | raw mouse click, gap of 50ms or more | 0/6 |
  | fix | 600ms pause before the restart | 0/8 |

  The blanks alternate (every other restart), which fits a stream-reuse race.
- **Likely cause (hypothesis, not verified in code):**
  1. `cancelRecording()` calls `MediaRecorder.stop()`.
  2. If `startRecording()` runs before the old recorder's async `stop` / `record-end` fires, the wavesurfer record plugin reuses `this.stream`.
  3. The late `record-end` then runs the mic-stream `onEnd` → `stopMic()`, which stops the new recording's tracks. The backend's `record-end` handler also sets `isRecording = false`.

  None of this code is touched by the fix.
- **Steps to reproduce:** `work-tmp/qa-chat-input-audio-waveform/debug/dbg_kbd_repeat.py` (`MODE=enter`, optional `APPROVE_ON_BLANK=1`), or `debug/dbg_mouse_race.py`:
  1. Record in a compact chat input.
  2. Click Cancel.
  3. Within ~50ms, focus the mic and press Enter.
- **Expected:** a normal recording.
- **Actual:** a blank waveform, and approve gives "Recording failed".
- **Screenshot:** `debug/blank_before_approve_3002.png` (fix), `debug/blank_before_approve_3050.png` (baseline)

### Issue 2: Denial messages other than "Permission denied" show "Recording failed" (pre-existing)
- **Severity:** Low (pre-existing; the fix keeps whatever message the controller set)
- **Test ID:** E4
- **Description:** The wavesurfer record plugin rewraps `getUserMedia` errors as `"Error accessing the microphone: " + message` and drops `name`. `isPermissionDeniedError` therefore only matches the substring "permission denied".
  - `NotAllowedError: Permission denied` → "Microphone access denied" (correct)
  - `NotAllowedError: Permission dismissed` (Chrome prompt closed) → "Recording failed"
  - `NotAllowedError: The request is not allowed by the user agent...` (Firefox/Safari wording) → "Recording failed"
- **Steps to reproduce:** mock `getUserMedia` to reject with one of the messages above, then click the mic.
- **Expected:** "Microphone access denied" for any `NotAllowedError`.
- **Actual:** "Recording failed" for the two variants above.

### Issue 3 (observation): WaveSurfer is now created at mount for configured-height and initially expanded inputs, including `accept_audio=False`
- **Severity:** Low (performance; consistent with the existing compact behavior)
- **Test ID:** F10, compare script
- **Description:** WaveSurfer instances per chat input at load:
  - Baseline: 1 for every compact input (including `accept_audio=False`), 0 for prefilled, h200, stretch and no-audio h200.
  - Fix: 1 for all 13 inputs.

  So `st.chat_input(height=200)` without audio now also lazy-loads the wavesurfer chunk and creates an instance. If the chunk fails to load, every audio-enabled input shows the error icon at mount; this already happened for compact inputs. The plan mentions the configured-height case but not `accept_audio=False`.

### Issue 4 (observation): Recording layout with a configured height
- **Severity:** Observation (expected per the task; not a regression, since recording never worked with a configured height)
- **Test ID:** F5, F6
- **Description:**
  - `height=200`: the input collapses from 240px to a 58px recording row, so content below shifts up ~182px while recording and back afterwards.
  - `height="stretch"`: the input keeps its 268px height, the recording row sits at the top with empty space below, and the action buttons move from bottom-right (idle) to top-right (recording).

  Both look clean and are consistent with how an auto-expanded input collapses. Acceptable as is.
- **Screenshot:** `screenshots/light_F5_recording.png`, `screenshots/light_F6_recording_in_box.png`, `sheet_configured_height.png`

### Issue 5 (observation): Keyboard focus after start/cancel (pre-existing)
- **Severity:** Low (a11y; identical on baseline)
- **Test ID:** I1, before/after script
- **Description:**
  - **Starting a recording:** from the toolbar layout (expanded or configured height), focus moves to `BODY`. In compact it lands on the approve button, because React reuses the mic `<button>` node.
  - **After Cancel:** focus is `BODY` in every layout. `handleRecordingCancel` focuses the textarea while it is still unmounted. The caret in the remounted textarea is at position 0.
  - Configured-height inputs, which can now record, inherit this behavior.

### Note: pre-existing load-time console error
`Cannot send rerun backMessage when disconnected from server.` is logged once per page load. It appears on the baseline too and is unrelated to this change.

## Recommendations
- Ship the fix. No changes are required for #17528.
- Optional follow-ups, each out of scope for this PR:
  - Guard the cancel/restart race (Issue 1). For example, wait for the previous recorder's `record-end` before starting, or always acquire a fresh stream on start.
  - Make `isPermissionDeniedError` robust to the rewrapped error (Issue 2). For example, match "not allowed" / "dismissed", or check `error.cause` if the plugin is changed to keep it.
  - Skip WaveSurfer init when `acceptAudio` is false (Issue 3). This saves a chunk load and an instance per text-only chat input.
  - Restore keyboard focus after start/cancel (Issue 5). For example, focus the textarea in a layout effect after it remounts, or move focus to the cancel button when recording starts from the toolbar layout.
- Mention the new configured-height recording layout in the PR description (Issue 4), as the plan already suggests.

## Notes
- Chromium's fake audio device is silent most of the time. Animation was verified with an injected tone; the raw device path is covered separately (F0).
- A true browser denial in headless Playwright needs `channel="chromium"` (new headless) without `--use-fake-ui-for-media-stream`. The fake-UI flag overrides a denied permission, and old headless returns `NotSupportedError`.
- The implementer's runs, re-read here:
  - `work-tmp/e2e-full-chromium-2.log`: 57 passed, 1 skipped.
  - `work-tmp/e2e-new-firefox.log`: the new test passed.
  - `work-tmp/make-check.log`: 81 ChatInput unit tests passed.
- Debug servers started for this QA (`make debug` on :3002/:8502 and the baseline Vite on :3050) were stopped. No source files were modified and nothing was committed.

## Screenshots

**Before/after** (baseline build vs fix: recording after Shift+Enter expansion, and mic click with `height=200`):

![Before/after](sheet_before_after.png)

**Configured height** (`height=200` and `height="stretch"`: idle, recording, raw fake-device recording, permission denied):

![Configured height](sheet_configured_height.png)

**Layouts** (compact, expanded, stacked, multiline prefill, files attached: idle and recording, light and dark):

![Layouts](sheet_layouts.png)

## Artifacts (all under `work-tmp/qa-chat-input-audio-waveform/`)
Only the test plan ([qa-test-plan.md](qa-test-plan.md)) and the three contact sheets above are shared in this wiki folder. The remaining files below stay local.
- `test-plan.md`, `test_app.py`, `qa_test.py`, `qa_results.json`, `qa_run.log`
- `cross_build_compare.py`, `cross_build/cross_build_report.json`, `before_after_evidence.py`
- Contact sheets: `sheet_layouts.png`, `sheet_configured_height.png`, `sheet_hosts.png`, `sheet_cross_build_fix_idle.png`, `sheet_before_after.png`
- Per-test screenshots: `screenshots/` (`<theme>_<test>_<state>.png`), cross-build idle shots: `cross_build/`
- Investigation scripts: `debug/` (`dbg_kbd_repeat.py`, `dbg_mouse_race.py`, `dbg_compare_load.py`, ...)
