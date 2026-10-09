# QA Test Plan: st.pagination on_change="ignore"

## Feature summary

`st.pagination` accepts `on_change="rerun"` (new default), `"ignore"`, `None` (alias of rerun), or a callback. `"ignore"` updates the page buttons immediately and buffers the page in the browser without a script rerun. Python, session state, and content derived from the return value stay on the previous page until something else reruns. With `bind="query-params"`, the URL updates when the user commits a page, the default page is omitted, and a reload restores the bound page. Inside `st.form`, ignore does not bypass form batching.

## Source documentation

- Spec: `specs/2026-04-14-on-change-modes/product-spec.md`
- Agent-wiki docs: none (no pull request for `lukasmasuch/hklr0`)
- Implementation plan: `work-tmp/pagination-on-change-ignore-implementation-plan.md`
- API docstrings: `lib/streamlit/elements/widgets/pagination.py` (`on_change`, `bind`)
- Related tests: `e2e_playwright/st_pagination_test.py`, `lib/tests/streamlit/elements/pagination_test.py`, `frontend/lib/src/components/widgets/Pagination/Pagination.test.tsx`
- Working tree: uncommitted diff only (`git log origin/develop..HEAD` is empty)

## Test scenarios

### Functional tests

| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| F1 | Omit `on_change` (default `"rerun"`) and click next | One rerun; Python page and derived content update immediately | High |
| F2 | `on_change="rerun"` and click a page button | One rerun; Python shows the clicked page | High |
| F3 | `on_change=None` and click next | Same as rerun: one rerun and the new page | High |
| F4 | Callable `on_change` | One rerun; callback runs and can read the new page from session state | High |
| F5 | `on_change="ignore"` click a different page | Buttons show the new page immediately; run count, Python, session state, and derived content stay on the previous page | High |
| F6 | Ignore: click next | Same as F5; UI moves forward one page; Python stays | High |
| F7 | Ignore: click previous | Same as F5; UI moves back one page; Python stays | High |
| F8 | Ignore: click Apply after buffering | One rerun; Python, session state, and derived content show the buffered page | High |
| F9 | `bind="query-params"` before a real commit | Default page is omitted from the URL; clicking the already selected page does not add it | High |
| F10 | Bind: commit a non-default page | URL gains the page immediately; Python still shows the previous page | High |
| F11 | Bind: next and previous | URL tracks the UI page on each commit; Python stays unchanged until a later rerun | High |
| F12 | Bind: return to the default page | Query param is removed; Python is unchanged if it was already the default | High |
| F13 | Reload after a bound ignore commit | UI and Python restore the page from the URL | High |
| F14 | Open a shared URL that already has the bound page | Widget and Python start on that page | High |
| F15 | Ignore pagination inside `st.form` | Clicks update the form UI only; no rerun; Python content stays on the previous page | High |
| F16 | Submit the ignore form | Exactly one rerun; Python receives the page chosen in the form | High |
| F17 | `on_change="rerun"` inside `st.form` | Also waits for submit (ignore adds no extra rerun behavior) | High |
| F18 | `on_change="not-a-mode"` | `StreamlitValueError` at widget creation; message names `on_change`, `'rerun'`, `'ignore'`, and a callback | High |
| F19 | Click the page that is already selected | No commit, no rerun, no URL change | High |
| F20 | Content rendered from the return value | Stays on the previous page while the buttons show the ignored page; updates on the next rerun | High |

### Edge cases

| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| E1 | Unbound ignore, then reload before any rerun | Buffered page is lost; UI and Python return to the default | High |
| E2 | Bound widget whose `default` is not 1 | Default is omitted until the user leaves it; reload before Apply restores the URL page | High |
| E3 | Previous on page 1 and next on the last page | Both controls are disabled and do not commit | Medium |
| E4 | Click the ellipsis | No commit and no URL change | Medium |
| E5 | Enter on next while ignore is set | Same as a click: UI and URL update, Python does not | Medium |
| E6 | Enter on the already selected page | No commit | Medium |
| E7 | Two ignore paginations, then one Apply button | Both buffered pages arrive on that single rerun | Medium |
| E8 | Ignore + `bind="query-params"` inside a form | URL updates on the click, before submit; Python updates only on submit | High |
| E9 | Non-string `on_change` (`123`) | Raises at widget creation | Medium |
| E10 | Callable `on_change` inside `st.form` | Still rejected (form callback policy) | Medium |
| E11 | Ignore pagination inside `st.fragment` | Fragment does not rerun on a page click; Apply delivers the page | Medium |
| E12 | Another ignore click after Apply | Python stays on the applied page until the next rerun | Medium |
| E13 | Uncaught invalid `on_change` | App shows the exception instead of the widget | Medium |
| E14 | Ignore click at a narrow viewport | Next still updates the UI without a rerun | Medium |

### Visual/UI tests

| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| V1 | Ignore page click | Active page button changes while the derived item label does not | High |
| V2 | Form before submit | Form page button changes while the submitted value text does not | Medium |
| V3 | Uncaught invalid mode | Exception panel is visible | Medium |

### Interaction tests

| ID | Scenario | Expected behavior | Priority |
|----|----------|-------------------|----------|
| I1 | Click current page, then a new page, then next, then previous | Only real page changes commit; selected-page clicks do not | High |
| I2 | Apply button after a sequence of ignore clicks | Python matches the last committed UI page | High |
| I3 | Form submit button | One rerun and the form's local page | High |
