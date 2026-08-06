# QA Report: Specialized `type` values for `st.text_input`

## Summary
- **Date:** 2026-08-06
- **Branch:** `feature/text-input-types`
- **Feature:** `st.text_input(type=...)` extended with `"email"`, `"url"`, `"phone"`, `"search"`
- **Total checks:** 49 Playwright scenario checks + 32 e2e + 71 Python unit + 62 frontend unit
- **Passed:** all
- **Failed:** 0 (product); 0 (tests, after correcting 4 over-strict scratch assertions — see below)
- **Blocked:** 0

## Overall status

**PASS.** Every documented behavior in the product spec and the 10 requested QA scenarios was
verified against a live debug server and by the existing automated suites. No product bugs or
spec deviations were found.

## Evidence at a glance

| Suite | Result |
|-------|--------|
| Playwright QA driver (`qa_test.py`, scratch app) | 49/49 PASS |
| e2e `st_text_input_test.py` (`make run-e2e-test`) | 32/32 PASS (incl. light+dark snapshots for the new types) |
| Python unit `text_input_test.py` | 71/71 PASS |
| Frontend unit `TextInput.test.tsx` | 62/62 PASS |
| Backend/frontend debug logs | No errors/exceptions during rendering |

## Test results (requested scenarios 1-10)

| # | Scenario | Result | Evidence |
|---|----------|--------|----------|
| 1 | Native `type` + default icon/placeholder/autocomplete for email/url/phone/search | PASS | F1-F4; `render_email.png`, `render_phone.png`. `email`→`type=email`+mail icon+`you@example.com`+`autocomplete=email`; `url`→`type=url`+link icon+`https://example.com`+`autocomplete=url`; `phone`→`type=tel`+call icon+`+1 234 567 8900`+`autocomplete=tel`; `search`→`type=search`+search icon+`Search`+`autocomplete=off`+`enterkeyhint=search` |
| 2 | Explicit `icon`/`placeholder`/`validate`/`autocomplete` override the type default | PASS | O1; `override.png` (briefcase icon + `name@company.com` + `autocomplete=off`, native `type=email` kept) |
| 3 | Opt-outs (`icon=""`, `placeholder=""`, `validate=""`, `autocomplete=""`) | PASS | P1 (no icon, no exception), P2 (empty placeholder), P3 (`validate=""` → `abc` commits, no error), P4 (`autocomplete=""` overrides `email` default) |
| 4 | Email validation: invalid blocked w/ single tooltip (no native bubble); valid commits & clears; empty never errors | PASS | V1-V4; `email_invalid.png` (single error icon + tooltip "Enter a valid email address.", value stays `''`). `a@b` rejected (dotted domain required), `a@b.co` commits, empty never errors |
| 5 | URL validation: valid `https://example.com` commits; invalid `example.com` blocked | PASS | V5-V6 |
| 6 | Phone/search: no default validation (any value commits) | PASS | V7 (`abc123!!`), V8 (`anything goes`) |
| 7 | `type="password"` unchanged: masked, show/hide toggle, no icon, `autocomplete=new-password` | PASS | PW1-PW4; `password_masked.png`, `password_shown.png` (toggle flips input `password`↔`text`) |
| 8 | Unknown type raises clear `StreamlitAPIException` listing valid types | PASS | E1; `error_unknown_type.png` ("'not_a_type' is not a valid text_input type. Valid types are 'default', 'password', 'email', 'url', 'phone', 'search'.") |
| 9 | `bind="query-params"` works for search + another non-password; rejected for password | PASS | Q1 (`?search_qp=laptops`), Q2 (`?email_qp=hello%40x`), E2 `error_password_qp.png` ("Password values must not appear in URLs.") |
| 10 | Email in a form: submit blocked on invalid, succeeds after correction | PASS | FM1; `form_email_invalid.png` |

## Spotlight: single error treatment / native-constraint suppression (spec-critical)

The spec requires the frontend to suppress the browser's native constraint-validation styling so
only the `validate` tooltip shows. Verified directly via DOM inspection:

- **Errored email** (`type=email`, invalid value, default validation): exactly **one**
  `stTextInputErrorIcon`; the red border comes solely from Streamlit's `StyledInputRoot`
  `$hasError` (error color `#BD4043`). The single `data-invalid="true"` present sits on the
  `<input>` and merely mirrors Streamlit's own `aria-invalid="true"` (both driven by the regex
  error) — it is the *same* single treatment, not a second one.
- **Definitive suppression proof** (`email_validate_off`: native `type=email` holding the
  natively-`:invalid` value `abc` but with `validate=""`): the browser reports
  `input.matches(":invalid") === true`, yet Streamlit shows **`data-invalid` count = 0**,
  **`aria-invalid` = null**, **error-icon count = 0**, and only the normal focus border. React
  Aria's native validation is fully suppressed (`validationBehavior="aria"` works as designed).

## Issues found

None. No product bugs or spec deviations.

### Note on the 4 initially-red scratch assertions (all test-script artifacts, not bugs)

The first `qa_test.py` pass reported 4 reds; investigation showed all were over-strict
assertions in the scratch script, corrected to green on re-run (49/49):

1. **`default` placeholder** — an unset placeholder renders as an empty `placeholder=""`
   attribute (the exact pre-feature baseline), not an absent attribute. Correct/unchanged.
2. **`placeholder=""` opt-out** — renders `placeholder=""` (no hint text). Correct "off" behavior.
3. **`autocomplete=""` opt-out** — renders `autocomplete=""` (empty), which correctly overrides
   the type default `email`. Correct.
4. **`data-invalid` on errored email** — see spotlight above; it mirrors Streamlit's own
   `aria-invalid`, not a second native error. Suppression confirmed via `email_validate_off`.

## Recommendations / minor observations (non-blocking, informational)

- **`autocomplete=""` semantics:** the opt-out encodes as an *empty* `autocomplete=""` attribute
  rather than the HTML `autocomplete="off"` token. Browsers don't always treat an empty string as
  a hard "off", so the docstring's phrase "turn autocomplete off" is slightly stronger than what
  an empty attribute guarantees. This is **pre-existing** `autocomplete` behavior (not introduced
  by this feature) and consistent with the spec's `""`=off encoding, so it's informational only.
  If ever tightened, mapping `autocomplete=""` → `"off"` would match the documented intent more
  literally (out of scope here).

## Notes

- No PR exists yet for this branch; no agent-wiki PR docs were available. The in-repo spec and
  `work-tmp/text-input-types-implementation-plan.md` were used as the source of truth.
- Frontend was rebuilt (`make frontend-fast`) before the e2e run so the `validationBehavior="aria"`
  and enum→DOM-type changes were exercised end-to-end.
- Artifacts in `work-tmp/qa-text-input-types/`: `test-plan.md`, `test_app.py`, `qa_test.py`,
  `inspect_dom.py`, `qa-report.md`, and screenshots (`render_email.png`, `render_phone.png`,
  `override.png`, `email_invalid.png`, `password_masked.png`, `password_shown.png`,
  `form_email_invalid.png`, `error_unknown_type.png`, `error_password_qp.png`, `final_state.png`).
