# QA Report: st.pagination on_change="ignore"

## Summary

- **Date:** 2026-10-09
- **Branch:** `lukasmasuch/hklr0`
- **Commit range:** none (`git log origin/develop..HEAD` is empty; the feature is uncommitted)
- **Pull request:** none
- **Total tests:** 45
- **Passed:** 45
- **Failed:** 0
- **Blocked:** 0

## Overall status

PASS

The feature passed QA. No product bugs found.

Browser checks ran against `make debug work-tmp/qa-hklr0/test_app.py` at `http://localhost:3003` (session `work-tmp/debug/20261009-233512-test_app.py-28541`).

## Test results

### Passed tests

| ID | Scenario | Notes |
|----|----------|-------|
| F1-initial, F1 | Default `on_change` (omit the argument) | Starts on page 1. Next reruns once, Python/session/content move to page 2, and other widgets stay put. |
| F2 | `on_change="rerun"` | Clicking page 4 reruns once and Python shows 4. |
| F3 | `on_change=None` | Next reruns once and Python shows 2. |
| F4, F4b | Callable `on_change` | Callback runs, reads the new page from session state, and receives `args`. Previous reruns again and increments the callback count. |
| F19, F19b, F19-ignore, I1 | Already selected page | Clicking the current page does not rerun, does not run the callback, and does not change a bound URL. |
| F5, F5-initial, F20 | Ignore page button | Page 3 becomes current immediately. Run count stays 1. Python, session state, and the derived item stay on page 1 (`Alpha`). Screenshot: `v1_ignore_ui_ahead.png`. |
| F6 | Ignore next | UI moves to page 4. Python stays on 1. |
| F7 | Ignore previous | UI moves back to page 3. Python stays on 1. |
| F8 | Apply after ignore | One rerun. Python, session state, and content become page 3 / `Charlie`. |
| E12 | Ignore again after Apply | UI jumps to page 5 while Python stays on 3 until the next Apply, which then shows page 5 / `Echo`. |
| F9, F9b | Bound URL before a real commit | Default page is omitted. Clicking the selected page does not add `bound_page`. |
| F10, F11 | Bound URL on commit | Page, next, and previous update the URL immediately while Python stays on the previous page. Screenshot: `v_bind_url_ahead.png`. |
| F12 | Return to the default page | `bound_page` is removed from the URL. Python stays on 1. |
| E2 | `default=3` plus bind | Default is omitted. Leaving it writes `bound_default=1` without a rerun. Reload restores Python and the UI to page 1. |
| F13 | Reload after an ignore commit, before Apply | URL `bound_page=4` restores Python, session state, content (`Delta`), and the active button. |
| F14 | Shared URL | Opening `?case=bind&bound_page=4` starts on page 4. The other widget's default stays omitted. |
| E1 | Unbound ignore, then reload | Page 4 is shown only in the UI. Reload returns Python and the UI to page 1. No query param is written. |
| F15, V2 | Ignore inside `st.form` | Two Next clicks show page 3 locally. No rerun. Python content stays `Alpha`. Screenshot: `v2_form_before_submit.png`. |
| F17, F17b | `on_change="rerun"` inside `st.form` | Also waits for submit. Submit delivers the pending page in one rerun. |
| F16 | Submit the ignore form | Runs go from 1 to 2. Python, session state, and content become page 3 / `Charlie`. |
| E8, E8b | Ignore plus `bind="query-params"` inside a form | URL becomes `form_bound=4` on the click, before submit. Python stays on 1 until submit, then shows 4. Reload keeps page 4. |
| F18, E13, V3 | Invalid string `on_change` | Caught and uncaught paths raise `StreamlitValueError` at widget creation. Message: `Invalid on_change value. Supported values: 'rerun', 'ignore', a callback function.` Screenshot: `v3_invalid_uncaught.png`. |
| E9 | Non-string `on_change` (`123`) | Raises `StreamlitValueError` mentioning `on_change`. |
| E10 | Callable inside `st.form` | Still rejected by the form callback policy. |
| E3, E3b | Disabled arrows | Previous is disabled on page 1. Next is disabled on the last page after an ignore jump to page 20, and Python does not follow that jump until a rerun. |
| E4 | Ellipsis | Clicking the ellipsis does not commit or change the URL. |
| E5, E6 | Keyboard | Enter on the selected page does not commit. Enter on Next commits page 2 to the UI and URL without a rerun; derived content stays on page 1. |
| E7 | Two ignore widgets, one Apply | Both buffered pages arrive on that single rerun. The earlier keyboard commit is delivered on the same run. |
| E11, E11b | Ignore inside `st.fragment` | A page click does not rerun the fragment. Apply delivers page 3 on one full rerun. |
| E14 | Narrow viewport (390×844) | Next selects page 2 immediately. Python stays on 1 and the item stays `Alpha`. Screenshot: `v_mobile_ignore.png`. |

### Failed tests

None.

### Blocked tests

None.

## Issues found

None.

## Recommendations

No product change is required from this pass.

## Notes

- Sources used: `specs/2026-04-14-on-change-modes/product-spec.md`, `work-tmp/pagination-on-change-ignore-implementation-plan.md`, and the `on_change` / `bind` docstring in `lib/streamlit/elements/widgets/pagination.py`. There is no agent-wiki PR folder.
- The only backend traceback is the expected uncaught `StreamlitValueError` for `on_change="nope"`. It was raised twice because the suite ran twice; the second run is the recorded result.
- An earlier `F17b` failure was a harness mistake: the script clicked Next again on a form that still held page 2 from before the other form submitted. Submitting that pending page passed on the rerun. `fail_F17b.png` from that attempt was removed.
- The debug frontend logged `Cannot send rerun backMessage when disconnected from server` while new pages were still opening the websocket. Each page then connected, and no pagination scenario failed. This showed up on initial connect, including before any pagination click, and is not treated as a bug in this feature.
- Official `e2e_playwright/st_pagination_test.py` was not re-run in this pass. Coverage here is the dedicated QA app.
