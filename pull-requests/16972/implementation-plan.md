# AppTest P1.1 implementation plan

- **Queue ID:** P1.1
- **Wave:** 1 (fidelity)
- **Finding:** F5
- **Neighbor:** `ElementTree.get_widget_states` / `Button._value` as the form-submit trigger (same pattern as frontend `WidgetStateManager.submitForm`)

## Root cause

Every `.run()` serializes **all** widgets via `ElementTree.get_widget_states`. Form fields therefore commit on any rerun, including a test that only called `set_value` on a form input. Production batches those `BackMsg`s until `st.form_submit_button`.

## Smallest production change

Naive omit-from-proto does **not** work: each `AppTest.run()` starts a new `ScriptRunner`, which treats missing widget ids as a page-change cull and drops committed form state.

Instead, still serialize form widgets (so they are not culled), but ignore staged `set_value` / `click` until that form's submit button is triggered (`Button` with a nonempty `form_id` and `_value is True`). After `clear_on_submit`, remember the form id and serialize proto defaults on the next submit.

Do **not** invent `Form.submit()`. Testers still click the existing submit button.

## Files to change

- `lib/streamlit/testing/v1/element_tree.py` — filter `get_widget_states`; helpers for form id / submitted forms / `clear_on_submit` defaults
- `lib/streamlit/testing/v1/app_test.py` — persist cleared-form ids; skip registering form `file_uploader` files unless that form is submitting
- `lib/tests/streamlit/testing/element_tree_test.py` — regressions (Ada probe, submit-then-see-Ada, `clear_on_submit=True`, outside widgets, two forms)

## Implementation steps

1. Failing regressions first in `element_tree_test.py`.
2. `get_widget_states`: two-pass — collect submitted `form_id`s from clicked form submit buttons, then always serialize form widgets. For unsubmitted forms, swap staged `_value` to a committed sentinel for that serialize only.
3. `clear_on_submit`: after a submit of such a form, remember the form id on `AppTest`. The **next** submit of that form, widgets without a pending `set_value` serialize `proto.default` (frontend pending-clear, not a second rerun).
4. `_register_uploaded_files`: do not register files for form uploaders unless that form is submitting this run.

## What this ID must not include

- `at.form` / `at.form_submit_button` collections (P2.2)
- `Form.submit()`
- Semantic queries, snapshot, click APIs on charts/dialogs
- Docs skill refresh (P4.1)

## Est. LOC

~250 (implementation + tests). No split needed.

## Verification

```bash
uv run pytest lib/tests/streamlit/testing/
make check
```
