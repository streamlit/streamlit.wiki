# QA Report: `st.text_input(validate=...)` — client-side regex validation

## Summary

- **Date:** 2026-06-25
- **Branch:** `lukasmasuch/havana-v1`
- **Scope tested:** Client-side regex validation only (server-side callable validation is an intentional, documented follow-up and was NOT evaluated as missing functionality).
- **Method:** Live UI testing with Playwright against `make debug e2e_playwright/st_text_input.py` (frontend rebuilt via `make frontend-fast` first), driving demo widgets 19–22.
- **Total scenarios:** 17
- **Passed:** 17
- **Failed:** 0
- **Blocked:** 0

## Overall status

**PASS — ready to merge.** All in-scope client-side validation behaviors from the product spec and implementation plan were verified live, no regressions were found in non-validation text inputs, and no unexpected backend/frontend errors were logged (the only console error is the *expected* invalid-regex developer message).

## Test plan

Full plan in `work-tmp/qa-text-input-validation/test-plan.md`. Demo widgets exercised:

| Widget | Key | Config |
|--------|-----|--------|
| input 19 | `validated_regex_input` | `validate=r"^[a-z]+$"` (generic message) |
| input 20 | `validated_custom_input` | `validate=(r"^[a-z]+$", "Lowercase only")` |
| input 21 | `invalid_validate_regex_input` | `validate="["` (invalid regex) |
| input 22 (form) | `validated_form_input` | `validate=(r"^[0-9]{4}$", "Enter exactly four digits.")` |

Behaviors verified track the spec's "Behavior" section and the implementation plan's "Settled decisions".

## Test results

### Passed tests

| ID | Scenario | Evidence / observed output |
|----|----------|-----------------------------|
| F1 | No validation error on initial render | `validated regex value:` and `validated custom value:` empty; `Validation rerun counter: 1`; no error icon on inputs 19/20 |
| F2 | Invalid value on blur blocks commit | `123` + blur → error icon visible; `validated regex value:` stayed empty; counter stayed `1` (no rerun). Screenshot: `error_state.png` |
| F3 | Invalid value on Enter blocks commit | `99` + Enter → error icon visible; output empty; counter stayed `1` |
| F4 | Valid value commits + reruns | `abc` + Enter → `validated regex value: abc`; counter `2`; error cleared. Screenshot: `valid_state.png` |
| F5 | Custom message tuple tooltip | `123` + blur on input 20 → tooltip shows `Lowercase only`; no commit |
| F6 | Generic string tooltip | `123` + blur on input 19 → tooltip shows `Invalid input.` |
| F7 | Form submit blocked (button click) | `12` + Submit → `validated form value:` empty, `validated form submitted: False`, counter stayed `3`, error shown, tooltip `Enter exactly four digits.`. Screenshot: `form_blocked.png` |
| F8 | Form Enter-to-submit blocked | `99` + Enter in form → no rerun (counter `3`), form value unchanged, error shown |
| F9 | Form submit succeeds once corrected | `1234` + Submit → `validated form value: 1234`, `submitted: True`, single rerun (counter `4`), error cleared. Screenshot: `form_recovered.png` |
| E1 | Empty string bypasses validation | clear input 19 + Enter → accepted, `validated regex value:` empty, no error, rerun occurred (counter `3`) |
| E2 | Typing after error clears error | after blur error, typing a char removed the error icon without committing (counter unchanged) |
| E3 | Invalid regex config error shown immediately | input 21 shows error icon at initial render (no interaction); tooltip `Invalid validate regex: [. Error: ...`; console logged `Invalid validate regex: [. Error: SyntaxError: ... Unterminated character class`. Screenshot: `invalid_regex_error.png` |
| E4 | Invalid regex does not silently skip validation | typing + blur on input 21 keeps the error and triggers no rerun (counter unchanged) |
| R1 | Regression: plain input blur commit | input 1 → `value 1: hello blur`, no error UI |
| R2 | Regression: plain input Enter commit | input 1 → `value 1: hello enter` |
| R3 | Regression: non-validation form Enter submit | input 13 form → committed via Enter |
| R4 | Regression: max_chars enforcement | input 10 → truncated to `12345` |

### Failed tests

None.

### Blocked tests

None.

## Evidence (screenshots)

All screenshots in `work-tmp/qa-text-input-validation/`.

- Error state (blur, input 19): red border + error icon — `error_state.png`
- Recovered/valid state (input 19): normal styling, no icon — `valid_state.png`
- Invalid-regex config error (input 21): error shown immediately at render with developer message — `invalid_regex_error.png`
- Form blocked (input 22): red border + error icon + custom message — `form_blocked.png`
- Form recovered (input 22): committed value, no icon — `form_recovered.png`
- Full page after run — `final_full_page.png`

## Spec / plan conformance notes

- **Client-side only**: confirmed; no backend exceptions raised for any validation flow; invalid values never reach the backend (rerun counter never advanced on blocked commits/submits).
- **`us` regex flags + generic message**: generic string form shows `Invalid input.` (matches `TextColumn`/`LinkColumn` precedent and `INVALID_TEXT_INPUT_MESSAGE`).
- **Custom message**: tuple form shows the supplied plain-text message.
- **Invalid regex**: surfaced visibly and immediately, logged once to the browser console (`getLogger("TextInput")`), and never silently disabled — matches the spec's invalid-regex edge case.
- **Empty bypass**: clearing and committing an empty value is accepted without error.
- **Forms**: validation runs at submit time (button click and Enter-to-submit) via the `WidgetStateManager` per-form validator registry, blocking submission with no rerun and committing with a single rerun once valid — matches the plan's form-submit validator design.
- **Initial render**: validation does not run on initial render for user-value widgets (only config/invalid-regex errors surface immediately, by design).

## Issues found

None (no functional, visual, or regression issues observed in scope).

## Recommendations / observations (non-blocking)

1. **Out-of-scope by design (not bugs):** server-side callable validation, `st.text_area` support, and Markdown in custom messages are all explicitly deferred per the settled decisions. No action needed for this PR.
2. **Demo-app testability gap (minor):** input 21 (`invalid_validate_regex_input`) has no `st.write` of its value, so commit-blocking for the invalid-regex case can only be verified indirectly via the rerun counter. Optional: add a value readout for input 21 to make the no-commit guarantee directly assertable in E2E. This is a test-coverage nicety, not a product defect.
3. **Existing E2E alignment:** the repo's `st_text_input_test.py` already covers blocking/recovery, custom/invalid messages, form blocking, and an error-state snapshot; this live QA independently reproduced all of those plus typing-clears-error and empty-bypass.

## Notes

- Environment: `make debug e2e_playwright/st_text_input.py` on `http://localhost:3003` (frontend prebuilt with `make frontend-fast`).
- Logs reviewed: backend log had no errors/exceptions; frontend log contained only the expected invalid-regex developer error plus pre-existing benign warnings (BaseWeb `defaultProps`, a11y aria-label hints).
- Artifacts: `work-tmp/qa-text-input-validation/{test-plan.md, qa_test.py, results.json, *.png}`.
