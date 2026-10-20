# QA Test Plan: chat_input audio waveform after layout changes (#17528)

## Feature summary
Bug fix (frontend only) for `st.chat_input(accept_audio=True)`:
- The recording waveform container (`StyledWaveformContainer` > `StyledChatAudioWave`, testid
  `stChatInputWaveform`) is now always mounted in `StyledInputRow`, outside the compact/toolbar
  layout ternary, and hidden with `display: none` while idle. WaveSurfer binds to it once, so it
  keeps drawing after the textarea expands (Shift+Enter, multiline prefill) and works with a
  configured `height` (200px / "stretch"), where recording previously never started.
- `handleMicClick` catches `controller.start()` rejections, logs them and shows "Recording failed"
  in the mic error tooltip unless a more specific error (e.g. "Microphone access denied") was set.

## Source documentation
- Spec: none (bug fix). Issue: https://github.com/streamlit/streamlit/issues/17528
- Plan: [implementation-plan.md](implementation-plan.md)
- Agent-wiki docs: none (no PR yet; changes are uncommitted)
- API docstrings: `lib/streamlit/elements/widgets/chat.py` (`chat_input`, `ChatInputValue`)
- Related code: `frontend/lib/src/components/widgets/ChatInput/ChatInput.tsx`,
  `styled-components.ts`, `frontend/lib/src/components/audio/core/useWaveformController.ts`
- Related tests: `e2e_playwright/st_chat_input_test.py` (incl. new
  `test_audio_waveform_renders_after_layout_changes`), `ChatInput.test.tsx`
- Earlier repro: `work-tmp/debug/issue_17528_app.py`, `work-tmp/debug/issue_17528_repro.py`

## Method
- Playwright Chromium with `--use-fake-ui-for-media-stream --use-fake-device-for-media-stream`,
  microphone permission granted. Every functional scenario is run in a light and a dark context
  (`color_scheme`, Streamlit follows the system setting by default).
- "Waveform animates": inside the chat input there is exactly one connected WaveSurfer shadow
  host, the `stChatInputWaveform` node is visible with non-zero size, its canvases have painted
  pixels, and the canvas content hash changes between two samples ~700ms apart.
- "Bound to the live node": an init script tracks `attachShadow` hosts; no tracked host of this
  chat input may be detached.
- "Same layout as before": in the same page, move the hidden waveform node to its pre-fix DOM
  position (compact: between left and right clusters; toolbar layout: removed) and compare
  bounding boxes of the row children and an element screenshot pixel-by-pixel, then restore.
  During recording the same swap compares the clusters/waveform/buttons boxes.
- Console: `console.error`/`warning`, `pageerror`, and `unhandledrejection` events are collected
  per scenario, plus `frontend.log` / `backend.log` greps.

## Test scenarios

### Functional tests
| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| F1 | Compact: record -> cancel -> record -> approve | Waveform animates both times, cancel returns to idle with textarea, approve submits an audio file | High |
| F2 | Issue path: Shift+Enter expand -> record (x3, re-expanding each time) -> clear text -> record | Waveform animates every time, no detached WaveSurfer host, text preserved after cancel | High |
| F3 | Stacked layout (long single-line text) -> record -> cancel | Waveform animates, recording layout identical to pre-fix DOM order, stacked text comes back after cancel | High |
| F4 | Multiline `st.session_state[key]` prefill -> record right after load | Waveform animates on first click | High |
| F5 | `height=200`: record -> approve | Recording starts, waveform animates, no error tooltip, approve submits audio | High |
| F6 | `height="stretch"` in `st.container(height=300)`: record -> approve | Same as F5 | High |
| F7 | `accept_file="multiple"` + audio, files attached while expanded -> record -> cancel | File button hidden during recording, file chips remain, file button back after cancel; approve submits files + audio | High |
| F8 | Permission denied (getUserMedia mock + real denial) in compact, expanded and height=200 | Tooltip says "Microphone access denied" (not "Recording failed"), no unhandled rejection | High |
| F9 | Chat input in `st.bottom` (top-level), columns, sidebar, container | Record works and waveform animates in each host | Medium |
| F10 | `accept_audio=False` inputs (compact, height=200) | No mic button, idle layout unchanged, typing/submit works | Medium |
| F11 | Theme switch (light <-> dark) while expanded, then record | Waveform re-initializes in the live node and animates | Medium |

### Edge cases
| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| E1 | Rapid record/cancel cycles across layout flips (5x) | No leaks of detached hosts, still animates | Medium |
| E2 | Start a second recording right after approve (submit rerun) in expanded mode | Works, no errors | Medium |
| E3 | start() generic failure (mock MediaRecorder failure) | "Recording failed" tooltip, error logged, no unhandled rejection | Medium |
| E4 | WaveSurfer instance count for `accept_audio=False` inputs | Observation only (pre-existing behavior for compact) | Low |

### Visual/UI tests
| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| V1 | Idle compact / stacked / expanded / height=200 / stretch: DOM-swap comparison | Bounding boxes and pixels identical to pre-fix DOM | High |
| V2 | Recording layout in compact, stacked, expanded, height=200, stretch, files | Screenshots; waveform between left edge and cancel button, buttons aligned | High |
| V3 | Light and dark themes | Waveform color visible in both | Medium |
| V4 | Narrow viewport (mobile width 400px) recording | Waveform not overflowing | Low |

### Interaction tests
| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| I1 | Keyboard: Tab to mic + Space, compact | Recording starts | High |
| I2 | Keyboard: Tab to mic + Enter, compact | Recording starts | High |
| I3 | Keyboard: Space / Enter on mic in expanded (toolbar) layout | Recording starts, waveform animates; note where focus ends up | High |
| I4 | Console/log check after full run | No unhandled rejections or new errors | High |
