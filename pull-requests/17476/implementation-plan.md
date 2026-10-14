# AppTest P3.5 implementation plan

- Queue ID: **P3.5** (`at.data_editor` inspect)
- Wave: 3
- Finding: **C7** — `st.data_editor` is a `dataframe` proto with `editing_mode`; `at.dataframe` includes editors; no AppTest tests distinguish them; no cell-edit API

## Root cause

`st.dataframe` and `st.data_editor` both enqueue `Element.dataframe`. `Dataframe` already exposes `.key` (from `proto.id`) and `.value` (the Arrow table). `editing_mode` is only the proto enum (`READ_ONLY` = 0 for `st.dataframe`; `FIXED` / `DYNAMIC` / `ADD_ONLY` / `DELETE_ONLY` for `st.data_editor`). There is no `at.data_editor` filter, and `get("data_editor")` looks for node type `"data_editor"`, which is never set.

## Smallest production change

Copy the `form_submit_button` filter (a subset of an existing collection, still included in the parent collection).

1. On `Dataframe`, add `.editing_mode` as the public `num_rows` string: `read_only`, `fixed`, `dynamic`, `add`, `delete`. Unknown future enum values fall back to the proto name so parse does not crash.
2. `Block.data_editor` / `AppTest.data_editor`: `ElementList` of `dataframe` nodes whose `editing_mode != "read_only"`.
3. `ElementTree.get("data_editor")` returns that same list. `get("dataframe")` stays every dataframe, including editors.
4. Docstrings: editors remain on `at.dataframe`; cell edits are not an interaction (`set_value` / `click` already raise `AppTestError` via `Element.__getattr__`).

No new widget class, no `set_value`, no session-state edit application, no protobuf change.

## Neighbor

`form_submit_button` (filter over `button`) plus existing `Dataframe` inspection. Do not copy `FileUploader` or `NumberInput`.

## Files

- `lib/streamlit/testing/v1/element_tree.py`
- `lib/streamlit/testing/v1/app_test.py`
- `lib/tests/streamlit/testing/element_tree_test.py`

Not in this PR: `chat.py`, `errors.py`, Playwright, `testing.md` (P4.1), semantic queries, snapshots, cell-edit / selection APIs (P5.x).

## Regression first

In `element_tree_test.py`, before the filter exists:

- `st.dataframe` (plain and `on_select="rerun"`) is absent from `at.data_editor`.
- `st.data_editor` for each `num_rows` (`fixed`, `dynamic`, `add`, `delete`) is present, keeps `.key`, and reports that mode.
- A disabled editor (`disabled=True`, `num_rows="fixed"`) is still included.
- Editors stay in `at.dataframe`.
- `at.get("data_editor")` matches `at.data_editor`.
- A container scopes the collection the way `form_submit_button` does.
- `.set_value(...)` raises `AppTestError` and leaves `.value` unchanged.

## Out of scope

- Cell edits, row add/delete, selection, button-column clicks.
- Removing editors from `at.dataframe`.
- P3.6 inspectable leftovers, P4.1 skill docs, Wave 5 queries/snapshot/registry.

## Size

About 150–250 lines (properties, docstrings, one test module section). No split.

## Verification

```bash
uv run pytest lib/tests/streamlit/testing/element_tree_test.py -k "data_editor or dataframe"
uv run pytest lib/tests/streamlit/testing/
make check
```
