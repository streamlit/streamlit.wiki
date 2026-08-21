# QA Report: `st.text_input` `on_change="ignore"`

## Summary

- **Date:** 2026-08-21
- **Branch:** `feature/text-input-on-change-ignore`
- **App URL:** `http://localhost:3004`
- **Debug session:** `work-tmp/debug/20260821-195309-test_app.py-95569`
- **Artifacts:** `work-tmp/qa-text-input-on-change-ignore/`
- **Total tests:** 19
- **Passed:** 19
- **Failed:** 0
- **Blocked:** 0

## Overall status

**PASS**

`st.text_input(..., on_change="ignore")` matches the product spec and implementation plan for this widget. Commits (Enter / blur / search-clear) update the frontend (and, when bound, the URL) without scheduling a script rerun. Python sees the previous value until the next rerun. Default / `"rerun"` / `None` / callable still rerun. Invalid mode strings raise a clear `StreamlitValueError`. Ignore mode inside a form does not crash.

## Source documentation

- Spec: `specs/2026-04-14-on-change-modes/product-spec.md`
- Implementation plan: `work-tmp/text-input-on-change-ignore-implementation-plan.md`
- Spec divergences: `work-tmp/text-input-on-change-ignore-spec-divergences.md`
- Agent-wiki: none (no PR yet)
- API docstring: `lib/streamlit/elements/widgets/text_widgets.py`
- Related tests: `e2e_playwright/st_text_input.py`, `e2e_playwright/st_text_input_test.py`, `TextInput.test.tsx`, `lib/tests/streamlit/elements/text_input_test.py`

## Test results

### Passed tests

| ID | Scenario | Notes |
|----|----------|-------|
| V1 | Default rendering | All sections render; defaults visible; no exception on load. Screenshot: `v1_default_rendering.png` |
| F8 | Uncommitted keystrokes do not update URL | After `fill("world")` without Enter/blur, URL still lacks `qa_bound_ignore=world`; rerun counter stays 1 |
| F1 | Type + Enter does not rerun; UI new; Python old; URL updated | Counter stays 1; input `world`; Python still `hello`; URL has `qa_bound_ignore=world` |
| V2 | After ignore Enter, UI/Python mismatch is visible | Screenshot: `v2_after_ignore_enter.png` |
| E2a | Unbound ignore Enter buffers without rerun | Input `unbound-world`; Python still `start`; counter stays 1 |
| F3 | Reload restores bound ignore value from URL | After reload, input and Python both `world`. Screenshot: `f3_after_reload.png` |
| E2 | Unbound ignore value is lost on reload | Unbound input resets to `start` after reload |
| F2 | Click Apply then shows the new value | After Enter `applied` then Apply: Python and applied markdown show `applied`; counter increments. Screenshot: `f2_after_apply.png` |
| E4 | Blur commits without rerun | `fill` + `blur`: input `blur-world`; Python still `hello`; URL updates; counter stays 1 |
| I1 | Type then Apply without explicit Enter | Clicking Apply blur-commits then reruns; Python receives `apply-no-enter`. Screenshot: `i1_apply_without_enter.png` |
| E3 | Search-clear in ignore mode does not rerun | Clear empties the input; Python still `search-hello`; counter stays 1. Screenshot: `e3_search_clear.png` |
| F4 | Default `on_change` still reruns | Enter increments counter and Python markdown updates |
| F4b | `on_change="rerun"` still reruns | Same as default |
| E1 | `on_change=None` still reruns | Legacy alias for `"rerun"` |
| F5 | Callable `on_change` still reruns and runs callback | Counter +1; callback count 0→1; Python shows new value. Screenshot: `f5_callable.png` |
| F7 | Ignore mode inside a form does not crash | Form and input render with no exception. Screenshot: `f7_form_loaded.png` |
| I2 | Form keystrokes then submit deliver the value | Submit shows `form-new` in Python and submitted markdown. Screenshot: `i2_form_submit.png` |
| F6 | Invalid `on_change` string raises a clear error | `StreamlitValueError`: Invalid `on_change` value. Supported values: `'rerun'`, `'ignore'`, a callback function |
| V3 | Invalid `on_change` exception is visible | Screenshot: `v3_invalid_on_change.png` |

### Failed tests

None.

### Blocked tests

None.

## Focus-area coverage

1. **Typing + Enter does not increment rerun counter; UI shows new text; Python markdown still shows old value** — PASS (F1, V2)
2. **Clicking Apply then shows the new value** — PASS (F2)
3. **`bind="query-params"` updates URL on Enter without rerun; reload restores bound value** — PASS (F1, F3)
4. **Default / `"rerun"` still reruns** — PASS (F4, F4b)
5. **Callable `on_change` still reruns and runs callback** — PASS (F5)
6. **Invalid `on_change` string raises a clear error** — PASS (F6, V3)
7. **Ignore mode inside a form does not crash** — PASS (F7, I2)
8. **Uncommitted keystrokes (no Enter/blur) do not update URL** — PASS (F8)

## Issues found

None in the feature under test.

Backend logs show the expected `StreamlitValueError` when the invalid-mode checkbox is checked. Frontend logs include repeated `Cannot send rerun backMessage when disconnected from server` during Playwright `page.goto` / session teardown in `make debug`. That is an existing debug/vite disconnect message, not specific to ignore mode, and it did not affect widget behavior.

## Recommendations

- No product changes required for this `st.text_input` rollout.
- Keep unique widget labels/keys in e2e (the existing `"Ignore change text input"` label is fine). Playwright `has_text` is case-insensitive, so labels like `"Bound ignore input"` and `"Unbound ignore input"` collide if used with `filter(has_text=...)`.
- Website docs remain out of scope, matching the implementation plan.

## Notes

- Spec phrase "URL updates immediately" is implemented at **commit** time (Enter / blur / search-clear), not per keystroke outside a form. That matches `work-tmp/text-input-on-change-ignore-spec-divergences.md` and was verified by F8 vs F1/E4.
- Unbound ignored values live in browser memory only and are lost on reload (E2). Bound values survive via the URL (F3).
- Clicking Apply while the input is dirty blur-commits first, then the button rerun delivers the buffered value (I1). That matches the implementation plan.
- QA test plan: `work-tmp/qa-text-input-on-change-ignore/test-plan.md`
- QA app: `work-tmp/qa-text-input-on-change-ignore/test_app.py`
- QA runner: `work-tmp/qa-text-input-on-change-ignore/qa_test.py`
