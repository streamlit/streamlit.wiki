# QA Test Plan: st.container(autoscroll=...)

## Feature summary

The `autoscroll` parameter for `st.container()` enables automatic scrolling to the bottom when new content is added. This is useful for streaming UIs like chat interfaces or log viewers. The feature leverages the existing `useScrollToBottom` hook in the frontend.

## Source documentation

- **Spec:** `specs/2025-12-03-container-autoscroll/product-spec.md`
- **API docstrings:** `lib/streamlit/elements/layouts.py` (st.container docstring)
- **Related tests:**
  - `e2e_playwright/st_container_test.py` (test_autoscroll_parameter)
  - `lib/tests/streamlit/elements/layouts_test.py`
- **Frontend implementation:**
  - `frontend/lib/src/components/core/Block/utils.ts` (shouldActivateScrollToBottom)
  - `frontend/lib/src/hooks/useScrollToBottom.ts`
- **Protobuf:** `proto/streamlit/proto/Block.proto` (autoscroll field)

## Test scenarios

### Functional tests

| ID  | Scenario                                   | Expected behavior                                                      | Priority |
| --- | ------------------------------------------ | ---------------------------------------------------------------------- | -------- |
| F1  | Basic autoscroll=True with streaming       | Container auto-scrolls to bottom as new content is added               | High     |
| F2  | autoscroll=True visual confirmation        | Scroll position stays at bottom during content additions               | High     |
| F3  | autoscroll=None with chat messages         | Auto-scroll enabled automatically (default behavior)                   | High     |
| F4  | autoscroll=None without chat messages      | No auto-scroll (standard scrolling behavior)                           | High     |
| F5  | autoscroll=False with chat messages        | Auto-scroll explicitly disabled even with chat messages                | High     |
| F6  | Log viewer pattern (streaming content)     | Container shows latest log entries via auto-scroll                     | Medium   |

### Edge cases

| ID  | Scenario                               | Expected behavior                                                | Priority |
| --- | -------------------------------------- | ---------------------------------------------------------------- | -------- |
| E1  | Container without fixed height         | autoscroll has no effect (silently ignored)                      | Medium   |
| E2  | Empty container with autoscroll=True   | Ready to auto-scroll when content is added                       | Medium   |
| E3  | Content smaller than container height  | No scrolling occurs until content exceeds height                 | Low      |
| E4  | Rapid content additions                | Smooth scrolling without jank                                    | Medium   |
| E5  | Nested containers with autoscroll      | Each container manages scroll independently                      | Low      |

### Interaction tests (sticky behavior)

| ID  | Scenario                               | Expected behavior                                                      | Priority |
| --- | -------------------------------------- | ---------------------------------------------------------------------- | -------- |
| I1  | User scrolls up while auto-scrolling   | Auto-scroll pauses (sticky behavior lost)                              | High     |
| I2  | User scrolls back to bottom            | Auto-scroll resumes (sticky behavior restored)                         | High     |
| I3  | Widget interaction in scroll container | Scroll position preserved across widget interactions                   | Medium   |

### Visual/UI tests

| ID  | Scenario                               | Expected behavior                                                | Priority |
| --- | -------------------------------------- | ---------------------------------------------------------------- | -------- |
| V1  | Scroll indicator at bottom             | Last content item visible when autoscroll=True                   | High     |
| V2  | data-test-scroll-behavior attribute    | "scroll-to-bottom" when autoscroll active, "normal" otherwise    | High     |

## Existing E2E test coverage

The existing `e2e_playwright/st_container_test.py::test_autoscroll_parameter` covers:
- autoscroll=True enables scroll-to-bottom (via data attribute check)
- autoscroll=False disables scroll-to-bottom even with chat messages (via data attribute check)

## Gaps to test manually

1. **Actual scrolling behavior** - the E2E tests check data attributes but not whether the scroll position actually changes
2. **Sticky behavior** - user scroll interaction pausing/resuming auto-scroll
3. **Streaming content** - content being added over time with auto-scroll
4. **Fragment reruns** - scroll state preserved across fragment reruns
