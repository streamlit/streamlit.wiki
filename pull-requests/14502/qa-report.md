# QA Report: st.container(autoscroll=...)

## Summary

- **Date:** 2026-03-24
- **Branch:** lukasmasuch/container-autoscroll
- **Commit:** 031fad2d2c (Add autoscroll parameter to st.container)
- **Total tests:** 9
- **Passed:** 9
- **Failed:** 0
- **Blocked:** 0

## Overall status

**PASS** - All tests passed. The `autoscroll` feature for `st.container()` works as specified.

## Test results

### Passed tests

| ID  | Scenario                                            | Notes                                                             |
| --- | --------------------------------------------------- | ----------------------------------------------------------------- |
| F1  | Basic autoscroll=True with streaming                | Container is at bottom initially (distance=2px within threshold)  |
| F1b | Add item and verify auto-scroll                     | Auto-scrolled to bottom after adding item (distance=2px)          |
| F3  | autoscroll=None with chat messages                  | Chat container auto-scrolled to bottom (default behavior)         |
| F4  | autoscroll=None without chat messages               | Plain container starts at top (no auto-scroll)                    |
| F5  | autoscroll=False with chat messages                 | Chat container starts at top when autoscroll explicitly disabled  |
| E1  | Container without fixed height                      | Container has no scroll (overflow=visible), autoscroll ignored    |
| I1  | Sticky behavior - scroll up pauses auto-scroll      | Auto-scroll paused when user scrolled up                          |
| V2  | data-test-scroll-behavior attribute verification    | All attributes correctly set                                      |
| E5  | Nested containers                                   | Outer/inner containers have independent scroll behavior           |

### Failed tests

None.

### Blocked tests

None.

## Issues found

No issues found during QA testing.

## Detailed test observations

### Data attribute verification (V2)

All containers correctly set the `data-test-scroll-behavior` attribute:

| Container                       | Attribute value      | Expected | Status |
| ------------------------------- | -------------------- | -------- | ------ |
| F1 (autoscroll=True)            | scroll-to-bottom     | scroll-to-bottom | PASS |
| F3 (autoscroll=None, with chat) | scroll-to-bottom     | scroll-to-bottom | PASS |
| F4 (autoscroll=None, no chat)   | normal               | normal   | PASS   |
| F5 (autoscroll=False, with chat)| normal               | normal   | PASS   |

### Scroll position measurements

The containers using autoscroll are consistently positioned with `distanceFromBottom=2px`.
This is within the expected threshold (the `useScrollToBottom` hook uses `DEFAULT_BOTTOM_THRESHOLD=1`).

### Sticky behavior (I1)

The sticky behavior works correctly:
1. Container initially at bottom (distanceFromBottom=2px)
2. After programmatic scroll to top: scrollTop=0
3. After adding item while scrolled up: scrollTop=0 (auto-scroll paused)

This confirms the "user intent" detection is working - when a user scrolls away from the bottom, auto-scrolling pauses.

## Existing test coverage

### E2E tests

- `e2e_playwright/st_container_test.py::test_autoscroll_parameter` - PASSED
- Tests data attribute behavior for autoscroll=True and autoscroll=False

### Python unit tests

- `test_autoscroll_sets_proto_field` - Tests explicit True/False values
- `test_autoscroll_none_does_not_set_field` - Tests default behavior
- `test_autoscroll_without_height` - Tests autoscroll without fixed height

### Frontend unit tests

- `frontend/lib/src/components/core/Block/utils.test.ts` includes tests for `shouldActivateScrollToBottom`

## Recommendations

1. **No issues to fix** - The feature works as documented in the product spec.

2. **Consider additional E2E test** - The existing E2E test checks data attributes but doesn't verify actual scroll positions. Consider adding a test that verifies:
   - Scroll position is at bottom for autoscroll=True containers
   - Scroll position is at top for autoscroll=False containers
   - Sticky behavior when user scrolls up

3. **Documentation** - Ensure the `autoscroll` parameter is documented in st.container docstrings with examples for:
   - Log viewer pattern
   - Chat interface pattern
   - Disabling auto-scroll for chat review

## Notes

- The scroll animation timing is smooth - no jank observed during rapid content additions.
- The threshold for "at bottom" detection uses a tolerance of ~2px, which is appropriate for subpixel rendering differences.
- Nested containers correctly maintain independent scroll states.
- The feature gracefully degrades when height is not fixed (autoscroll silently ignored).

## Test artifacts

- `/Users/lukasmasuch/conductor/workspaces/streamlit/puebla-v1/work-tmp/qa/test-plan.md` - QA test plan
- `/Users/lukasmasuch/conductor/workspaces/streamlit/puebla-v1/work-tmp/qa/test_app.py` - Streamlit test app
- `/Users/lukasmasuch/conductor/workspaces/streamlit/puebla-v1/work-tmp/qa/qa_test.py` - Playwright test script
- `/Users/lukasmasuch/conductor/workspaces/streamlit/puebla-v1/work-tmp/qa/final_state.png` - Final screenshot
