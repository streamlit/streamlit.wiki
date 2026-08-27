# QA Report: `st.multiselect(select_all=...)`

## Summary

- **Date:** 2026-08-27
- **Branch:** quebec-v6 (`lukasmasuch/quebec-v6`)
- **App URL:** http://localhost:3004 (comprehensive QA app); smoke also against http://localhost:3001
- **Total tests:** 35 in the Playwright suite, plus isolated keyboard probes and a 3001 smoke pass
- **Passed:** 32 suite + isolated I1b (two ArrowDown+Enter) + 3001 smoke
- **Failed:** 3 suite (all keyboard Enter-to-select-first-match)
- **Blocked:** 0

## Overall status

**PASS with follow-ups.**

Every product requirement for **bulk-action visibility** (True / False / 0 / integer threshold / default 1000 / `<=` bound / search-narrowed selectable count / custom chips / `max_selections` / exceptions) passed in real Chromium against `make debug`.

The implementation is **ready to finalize for the visibility API**. Before merge, fix or adjust `test_select_all_false_hides_bulk_action_and_enter_picks_first_match`: a single ArrowDown+Enter after typing did **not** select the first match in Chromium, so that new e2e is likely to fail in CI. Frontend unit tests for the same path pass under Vitest/`userEvent`.

## What was tested

Playwright against `work-tmp/qa-quebec-v6/test_app.py` on port 3004, plus smoke of `work-tmp/debug/test_select_all.py` on port 3001.

| Area | Result |
|------|--------|
| `select_all=False` / `0` hide bulk (unfiltered and while searching) | Pass |
| `select_all=True` shows "Select all" (2+ selectable), including 1001 options | Pass |
| Integer threshold `<=` (exact bound shows, above hides) | Pass |
| Search-narrowed "Select X matches" and click-to-apply | Pass |
| Default 1000: small list shows; **exactly 1000 shows**; 1001 hides | Pass |
| Search on 1001 default options → "Select 50 matches" | Pass |
| Custom chips ignored in threshold count | Pass |
| `max_selections` does not shrink the threshold count; hides when max reached; still labeled "Select all" | Pass |
| 2+ minimum (`True` with 1 remaining / all selected / `select_all=1`) | Pass |
| Dynamic show/hide as remaining crosses the threshold | Pass |
| Negative / invalid type → `StreamlitAPIException` | Pass |
| `True` is not treated as threshold `1` (bool checked first) | Pass (8-option True still shows) |
| Click Select all / Select X matches applies the right values | Pass |
| ArrowDown+Enter on visible bulk action | Pass |
| `accept_new_options` Enter creates a custom chip when bulk is hidden | Pass |
| Bare search-then-Enter with `select_all=False` | **Fail vs spec/#16537 wording** |
| One ArrowDown+Enter after search (dedicated e2e pattern) | **Fail in Chromium** |
| Two ArrowDown+Enter after search | Pass in isolation |

## Test results

### Passed tests

| ID | Scenario | Notes |
|----|----------|-------|
| F1 | `select_all=False` never shows bulk | Unfiltered and while searching "ap" |
| F2 | `select_all=True` shows Select all | 8 options |
| F3 | `select_all=0` never shows bulk | Same as False |
| F4 | Integer threshold hides when above | 5 selectable, threshold 3 |
| F5 | Integer threshold shows at exact bound | 3 `<=` 3 |
| F6 | Search-narrowed threshold | "al" → Select 3 matches |
| F7 | Default omitted `select_all` | Small list shows Select all |
| F8 | Click Select all | `['w', 'x', 'y', 'z']` |
| F9 | Click Select X matches | Only `alpha/alpine/alta` |
| F10 | `True` on 1001 options | Select all visible |
| E1 | `select_all=1` | Never shows (2+ minimum) |
| E2 | `select_all=2` with 2 options | Shows |
| E3 | `select_all=-1` | `StreamlitAPIException`: non-negative integer |
| E4 | Single remaining, `True` | Hidden |
| E5 | All selected, `True` | Hidden |
| E6 | max_selections reached | Select all truncated to 2, then hidden |
| E7 | max_selections does not change count | 5 options, max=2, threshold=3 → hidden (count is 5, not 2) |
| E8 | Custom chips ignored | Chip added; still 3 option entries; bulk hidden at threshold 2 |
| E9 | Default, exactly 1000 selectable | **Shows** Select all (`<=`, not old `<`) |
| E10 | Default, 1001 unfiltered | Hidden |
| E11 | Default 1001, search to 50 | Select 50 matches, click selected 50 |
| E12 | `select_all="yes"` | Exception: bool or non-negative int |
| E13 | Remaining drops to threshold | Bulk appeared |
| E14 | Remaining rises above threshold | Bulk hid |
| E15 | Load 1000+ widgets | Rendered |
| V1 | Unfiltered label | First row "Select all" |
| V2 | Filtered label | First row "Select 8 matches" |
| V3 | max_selections label | Still "Select all", not "Select 2" |
| I2 | Enter on focused bulk | Selected all three |
| I3 | Create custom via Enter | `custom_ticker` |
| I4 | Truncation | Covered by E6 |
| I5 | Click first match | apple only, not apricot |
| 3001 smoke | False / True / threshold 3 / max=2 | All matched |

### Failed tests

| ID | Scenario | Issue | Screenshot |
|----|----------|-------|------------|
| I1 | Bare search-then-Enter with `False` | Type "ap" + Enter leaves `[]`. Spec/#16537 describe this path as adding the first match. | `i1_failure.png` |
| I1a | One ArrowDown+Enter (e2e pattern) | Same app, Chromium: still `[]`. Dedicated e2e uses this pattern. | `i1a_failure.png` |
| I1b | Two ArrowDown+Enter (suite) | Failed in the sequential suite (stale filter on the same widget). **Passed in isolation** on a fresh page. | `i1b_failure.png` |

### Blocked tests

None.

## Issues found

### Issue 1: Dedicated Enter e2e will likely fail in Chromium

- **Severity:** High (CI / merge)
- **Test ID:** I1a
- **Description:** `e2e_playwright/st_multiselect_select_all_test.py::test_select_all_false_hides_bulk_action_and_enter_picks_first_match` types a filter, presses **one** ArrowDown, then Enter. In real Chromium that did not select `apple`. The matching frontend unit test (`selects the first match with Enter when selectAll is 0`) passes under Vitest/`userEvent`. Isolated Playwright: **two** ArrowDowns then Enter **does** select `apple` only (not apricot).
- **Steps to reproduce:**
  1. `st.multiselect(..., ["apple", "apricot", "banana"], select_all=False)`
  2. Open, type `ap`, press ArrowDown once, press Enter
- **Expected:** `['apple']` (e2e and unit test)
- **Actual:** `[]` in Chromium Playwright; `['apple']` after a second ArrowDown
- **Recommendation:** Change the e2e to two ArrowDowns (or click the first option), or fix RAC focus so one ArrowDown focuses the first match. Do not rely on the unit test alone.

### Issue 2: Bare search-then-Enter does not add the first match

- **Severity:** Medium (spec / #16537 wording)
- **Test ID:** I1
- **Description:** With `select_all=False`, typing a query and pressing Enter with **no** ArrowDown does nothing. The same is true with `select_all=True` (bare Enter does not bulk-select either). React Aria only commits when an option is focused. Hiding the bulk row therefore fixes "ArrowDown then Enter bulk-selects" (first focused row is a real option, not Select all), but it does **not** implement type-then-Enter without ArrowDown.
- **Steps to reproduce:**
  1. Open a `select_all=False` multiselect
  2. Type `ap`
  3. Press Enter (no ArrowDown)
- **Expected (spec):** First match (`apple`) is selected
- **Actual:** Selection stays `[]`
- **Screenshot:** `i1_failure.png`
- **Note:** This matches current RAC ComboBox behavior more than a regression in the new parameter. If #16537 is in scope for this PR, it is not fully met. If the intended contract is "when an option is focused, Enter activates it; hide bulk so the first focused row is a match", document that and keep the e2e on ArrowDown+Enter.

### Issue 3: Sequential keyboard tests on one widget are order-sensitive

- **Severity:** Low (test-only)
- **Test ID:** I1b
- **Description:** Two ArrowDown+Enter passed on a fresh page and failed later in the suite when I1/I1a had already typed into the same widget. Not a product defect.

## Recommendations

1. **Before merge:** Make the dedicated Playwright Enter test match real Chromium (two ArrowDowns, or click the first option). As written, it is likely red in CI.
2. **Clarify #16537:** Either implement true type-then-Enter (auto-select first match when bulk is hidden) or document that Enter applies only to the focused row, and that `select_all=False` makes that row a real option after ArrowDown.
3. Visibility behavior does not need further product changes for this feature; threshold, default 1000 `<=`, search-narrowing, chips, and `max_selections` all matched the spec.

## Ready to finalize?

**Yes, for the `select_all` visibility API.** All tabulated product rules for showing/hiding "Select all" / "Select X matches" passed, including the exact-1000 boundary and search-narrowed 1001-option lists.

**Not quite merge-clean** until the new Enter e2e is aligned with Chromium (Issue 1). Treat Issue 2 as a product/spec call, not a visibility regression.

## Notes

- Debug session for the QA app: `work-tmp/debug/20260827-194527-test_app.py-17301/` (http://localhost:3004). Backend logs only showed the **expected** E3/E12 `StreamlitAPIException` traces. No unexpected frontend errors after the initial Vite connect.
- Pre-existing debug app on http://localhost:3001 (`False` / `True` / threshold 3 / `max_selections=2`) smoked clean.
- Large-list dropdowns overlay widgets below them (normal popover). Screenshots of 1000-option menus look busy; that is not a functional defect.
- Keyword-only enforcement and proto encoding (`True`→`-1`, `False`/`0`→`0`, default 1000) were not re-tested in the browser; they are covered by Python unit/typing tests.
- Artifacts: `work-tmp/qa-quebec-v6/` (`test-plan.md`, `test_app.py`, `qa_test.py`, `qa-report.md`, `results.json`, PNG screenshots).
