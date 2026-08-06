# QA Report: st.columns wrap

## Summary
- **Date:** 2026-08-06
- **Branch:** lukasmasuch/bissau
- **Total tests:** 11
- **Passed:** 11
- **Failed:** 0
- **Blocked:** 0

## Overall status
**PASS**

No issues found. All documented `st.columns(..., wrap=...)` behaviors verified against the product spec and implementation plan.

## Test results

### Passed tests
| ID | Scenario | Notes |
|----|----------|-------|
| F1 | Default columns stack at ≤640 | col0.y=303.2, col1.y=376.8 (stacked) |
| F2 | wrap=False keeps single row at ≤640 | Tops aligned; `data-test-wrap=false` |
| F3 | wrap=False local scroll, no page expand | scrollWidth=808 > clientWidth=608; page does not expand |
| F4 | Relative widths with wrap=False at desktop | wide=329.4 > medium=214.6 > narrow=128.0 (`[3,1,2]`) |
| F5 | wrap=True stacks like default | Stacked; `data-test-wrap=true` |
| F6 | Nested columns not obviously broken | Outer stacks; inner wrap=False stays one row |
| F7 | Equal columns side-by-side at desktop | widths=[224, 224, 224] |
| E1 | wrap=False no overflow when columns fit | 2 cols at 1000px: no horizontal overflow |
| E2 | data-test-wrap attributes correct | default=true, false=false, true=true |
| I1 | Horizontal scroll reveals last columns | scrollLeft 0→200; last column fully visible |
| I2 | Focus input in last wrap=False column | Focus works; native scrollport scrolled to 200 |

### Failed tests
None.

### Blocked tests
None.

## Additional verification (not in numbered plan)

| Check | Result |
|-------|--------|
| `wrap=False` column `min-width` at 640px | `128px` (= `8rem`) on all 6 columns |
| Default stacking media-query min-width at 640px | `calc(100% - 24px)` (unchanged stacking mechanism) |
| Backend log errors during QA | None material |
| Frontend console errors during QA | Only transient `Cannot send rerun backMessage when disconnected` on Playwright connect/disconnect |

## Issues found

None.

## Recommendations
- Feature is ready from a QA perspective for the columns-only slice.
- Nested case (F6): at 640px with outer stacked, the inner 4-column `wrap=False` row fit without overflow (`4 × 8rem` ≈ 512px inside a full-width outer column). Overflow still correctly appears when columns cannot fit (F3 with 6 columns). No bug—just note that nested overflow depends on available width.

## Artifacts
- Test plan: `work-tmp/qa-bissau/test-plan.md`
- Test app: `work-tmp/qa-bissau/test_app.py`
- Playwright script: `work-tmp/qa-bissau/qa_test.py`
- Results JSON: `work-tmp/qa-bissau/results.json`
- Screenshots: `work-tmp/qa-bissau/screenshots/`
- Debug session: `work-tmp/debug/20260806-092956-test_app.py-41129/`
- App URL used: `http://localhost:3002`

## Notes
- No PR exists yet for this branch; agent-wiki PR docs were not available.
- Scope limited to `st.columns` wrap only, as requested.
- Source docs: product spec § st.columns, implementation plan, spec verification, API docstring in `layouts.py`.
