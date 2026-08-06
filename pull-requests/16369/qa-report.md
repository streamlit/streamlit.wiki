# QA Report: wrap for st.pills and st.segmented_control

## Summary
- **Date:** 2026-08-06
- **Branch:** `lukasmasuch/quito-v3`
- **Total tests:** 23
- **Passed:** 23
- **Failed:** 0
- **Blocked:** 0

## Overall status
**PASS** (after fixing one blocking bug found during QA)

## Test results

### Passed tests
| ID | Scenario | Notes |
|----|----------|-------|
| F1 | pills wrap=False single-row scroll | nowrap + local overflow; no page scroll |
| F2 | pills wrap=True multi-row | taller than wrap=False (176 vs 32) |
| F3 | pills wrap=None vertical wraps | same multi-row height as wrap=True |
| F4 | pills wrap=None in horizontal container | nowrap + local scroll |
| F5 | pills wrap=False stretch scrolls | overflow when options don't fit |
| F6 | segmented wrap=False scroll | nowrap + local overflow |
| F7 | segmented wrap=None in horizontal container | nowrap + local scroll |
| F8 | pills selection with wrap=False | click updates return value |
| F9 | segmented selection with wrap=False | click updates return value |
| E1 | pills selected option into view | Lifetime scrolled into viewport |
| E2 | segmented selected option into view | Lifetime scrolled into viewport |
| E3 | toggling wrap preserves selection | Beta retained after Enable wrap |
| E4 | auto in columns | wraps (column is vertical FlexContext) — matches product spec |
| E5 | wrap=True inside horizontal container | still wraps despite horizontal parent |
| E6 | wrap=False few options | single row, no overflow |
| E7 | multi-select pills wrap=False | toolbar role; selection works |
| V1 | pills wrap=False visual | `f1_pills_wrap_false.png` |
| V2 | segmented wrap=False visual | `f6_sc_wrap_false.png` |
| V3 | option labels single-line | whiteSpace nowrap retained |
| V4 | widget label outside scrollport | label not inside option group |
| I1 | horizontal scroll | scrollLeft 0 → 731 |
| I2 | click after scroll | Lifetime selectable |
| I3 | keyboard focus into view | ArrowRight keeps focus in scrollport |

### Failed tests
None (after fix).

### Blocked tests
None.

## Issues found

### Issue 1: wrap=False crushed option labels instead of scrolling (FIXED)
- **Severity:** High (blocking)
- **Test IDs:** F1, F4, F5, I1 (initially failed)
- **Description:** With `wrap=False`, the option group correctly set `flex-wrap: nowrap` and `overflow-x: auto`, but option buttons still had default `flex-shrink: 1`. Flex crushed pills into ~30px widths with ellipsis, so `scrollWidth === clientWidth` and no horizontal scroll appeared. Segmented control barely overflowed only because wider padding hit a floor sooner.
- **Steps to reproduce (pre-fix):**
  1. `st.pills(..., wrap=False, width=280)` with ~8–12 period labels
  2. Observe truncated/garbled labels squeezed into one row with no scrollbar
- **Expected:** Options keep natural content width; group scrolls horizontally
- **Actual (pre-fix):** Options shrink/ellipsis; no overflow scroll
- **Screenshot (pre-fix):** `f1_failure.png` — crushed circular pills
- **Screenshot (post-fix):** `f1_pills_wrap_false.png` — full labels, clipped by scrollport
- **Fix applied:**
  - Pass `$wrap` into `StyledPillsToggleButton` / `StyledSegmentedControlToggleButton`
  - When `!$wrap`: `flex: 0 0 auto` (or `1 0 fit-content` for stretch) + `minWidth: fit-content`
  - Segmented: drop `maxWidth: 100%` when not wrapping so options keep natural width
  - Files: `styled-components.ts`, `ButtonGroup.tsx`
  - Regression unit test: `does not shrink option buttons when wrap is false`

### Clarification: auto wrap inside columns
- Implementation plan claimed columns auto-resolve to `False`.
- Product spec says a control in a **vertical column** (nested under horizontal columns) still defaults to wrapping.
- Measured behavior matches the **product spec** (FlexContext on each column is vertical). E4 asserts wrap, not nowrap.

## Recommendations
1. Keep the shrink-prevention styles when `wrap=False` (shipped in this QA pass).
2. Consider tightening e2e assertions to check option button widths / `min-width: fit-content`, not only `scrollWidth > clientWidth` (long labels can overflow even while partially crushed).
3. Correct the implementation-plan note about columns auto-default to match the product spec.

## Notes
- Artifacts: `work-tmp/qa-quito-v3/` (`test-plan.md`, `test_app.py`, `qa_test.py`, screenshots, `qa_results.json`)
- Debug session: `work-tmp/debug/20260806-111619-test_app.py-73677/`
- No PR yet for this branch; agent-wiki PR docs not present
- Scope limited to pills + segmented_control only
