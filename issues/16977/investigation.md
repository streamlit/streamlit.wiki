# gh-16977: Bottom chat input scrolls dashboard on load

## Summary

A bottom-docked `st.chat_input` causes an overflowing, otherwise non-chat page
to scroll to the bottom on initial load. Automated Chromium verification
confirmed the behavior in Streamlit 1.57.0 and 1.63.0 and found that 1.56.0
remains at the top.

## Finding

**Bug confirmed.** At a 1280×720 viewport, Streamlit 1.63.0 and 1.57.0 set the
main area's initial `scrollTop` to 881 and move the dashboard heading outside
the viewport. Streamlit 1.56.0 leaves `scrollTop` at 0 with the heading visible.

## Reproduction

The canonical app renders a title and 30 dashboard rows, then places
`st.chat_input` in `st.bottom`. A Playwright script opens a fresh Chromium
context, waits for the app to settle, captures a screenshot, and checks
`section.stMain`.

- **1.56.0:** `scrollTop=0`, `scrollHeight=1869`, `clientHeight=720`; expected
  behavior.
- **1.57.0:** `scrollTop=881`, `scrollHeight=1601`, `clientHeight=720`; bug
  confirmed.
- **1.63.0:** `scrollTop=881`, `scrollHeight=1601`, `clientHeight=720`; bug
  confirmed on the reported version.

This brackets the regression to 1.57.0. Replacing `st.chat_input` with
`st.text_input` is a workaround, although it does not preserve chat-input
semantics.

## Root cause

Commit `fa67e32019` (`[feature] Expose st.bottom container`, 2026-04-24) made
`AppView` select `ScrollToBottomContainer` whenever the bottom render tree
contains a `chatInput`. The condition does not check whether the main render
tree contains chat messages, so a mixed dashboard/assistant layout is treated
as a chat transcript.

`ScrollToBottomContainer` activates `useScrollToBottom`, whose mount effect
sets stickiness to true specifically to align the first render to the bottom.
The resulting path is:

`AppView.containsChatInput` → `ScrollToBottomContainer` →
`useScrollToBottom` initial stickiness → main-area scroll animation.

Relevant code:

- `frontend/app/src/components/AppView/AppView.tsx:82`
- `frontend/app/src/components/AppView/AppView.tsx:269`
- `frontend/app/src/components/AppView/ScrollToBottomContainer.tsx:31`
- `frontend/lib/src/hooks/useScrollToBottom.ts:71`

A small frontend fix can retain auto-scroll for actual chat transcripts while
leaving non-chat pages at their initial position.

## Classification

- **Type:** Bug; regression introduced in 1.57.0
- **Status:** Confirmed on 1.57.0 and 1.63.0; absent on 1.56.0
- **Areas:** Frontend, layout, `st.chat_input`, `AppView`
- **Priority:** P2 — This is a noticeable but non-blocking regression in the
  specific mixed dashboard/assistant layout, with a partial workaround.
- **Fix complexity:** Small — narrow the app-level auto-scroll activation
  condition and add frontend and end-to-end regression coverage.
