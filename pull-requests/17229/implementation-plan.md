# AppTest P2.2 implementation plan

- **Queue ID:** P2.2 (Wave 2 — inspectable coverage)
- **Finding:** C2 — no `at.form` collection; submit buttons are mixed into `at.button`
- **Neighbor to copy:** `Block.container` / `BlockList` (keyed layout blocks); `Block.pills` (filtered `button` subset)

## Root cause

Forms already parse as `Block` with `type=="form"` and expose `form_id` as `.key`. `at.get("form")` works, but there is no `at.form` `BlockList`, so testers cannot do `at.form("name-form")` the way they do `at.container("filters")`. `st.form_submit_button` shares the `button` node type, so it only appears in `at.button`.

## Smallest production change

1. `Block.form` → `BlockList` of descendant `type=="form"` blocks (`e is not self`).
2. `Block.form_submit_button` → `WidgetList[Button]` of `at.button` with nonempty `form_id` (the production `form_submit_button` path; regular `st.button` has `form_id=""`).
3. `AppTest.form` / `AppTest.form_submit_button` forward to the tree (public API + docs, same pattern as `container` / `pills`).
4. `Block.get("form")` and `get("form_submit_button")` return the same filtered collections as the attributes (P1.2 contract).

Do **not** add a `Form` class or `Form.submit()`. Submit stays `form_submit_button.click()` (P1.1). `at.button` still includes form submit buttons.

## Files

- `lib/streamlit/testing/v1/element_tree.py` — `form`, `form_submit_button`, `get()` branches
- `lib/streamlit/testing/v1/app_test.py` — public properties
- `lib/tests/streamlit/testing/element_tree_test.py` — regressions

## Tests first

1. `at.form` is a `BlockList`; keyed lookup; `get("form")` matches; nested `container.form`; missing key → `KeyError`.
2. `at.form_submit_button` excludes regular buttons; `get("form_submit_button")` matches; `.click().run()` still commits form values; `at.button` still contains submit buttons.
3. No forms / only a regular button → both collections empty.

## Out of scope

- P2.3 callable `expander` / `tabs` / `columns` / `status` / `chat_message`
- P2.1 `Space` (already merged)
- P4.1 testing.md
- Inventing `Form.submit()` or chart/dialog click APIs

## Est. LOC

~80 production + ~80 tests. No split.

## Verify

```bash
uv run pytest lib/tests/streamlit/testing/element_tree_test.py lib/tests/streamlit/testing/
make check
```
