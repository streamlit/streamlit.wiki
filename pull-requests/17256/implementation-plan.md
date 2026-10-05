# AppTest P2.3 implementation plan

- **Queue ID:** P2.3 (Wave 2 — inspectable coverage)
- **Finding:** C3 — `expander` / `tabs` / `columns` / `status` / `chat_message` return raw lists
- **Neighbor to copy:** `Block.container` / `Block.form` (`BlockList` keyed lookup)

## Root cause

Those layout collections call `Block.get()`, which returns a plain list. `at.expander("details")` therefore raises `TypeError: 'list' object is not callable`. `at.container("filters")` and `at.form("name-form")` already work because they return `BlockList`.

## Smallest production change

1. Make `BlockList` generic (`BlockList[Expander]`, …) so index and key lookup keep the typed node (same idea as `ElementList`).
2. `Block.expander` / `tabs` / `columns` / `status` / `chat_message` return `BlockList` of descendants (`e is not self`), matching `form` / `container`.
3. `AppTest` properties and docstrings forward those collections.
4. `Block.get()` special-cases the public and proto names so they match the attributes (`columns`/`column`, `tabs`/`tab`, …).

Lookup stays **by user key**, not label. Label/text filters are Wave 5. Columns, tabs, status, and chat messages usually have no user key; they still become callable so a missing key raises `KeyError` instead of `TypeError`, and keyed expanders work.

Do **not** add click/open APIs.

## Files

- `lib/streamlit/testing/v1/element_tree.py` — generic `BlockList`, layout properties, `get()` branches
- `lib/streamlit/testing/v1/app_test.py` — public properties and docs
- `lib/tests/streamlit/testing/element_tree_test.py` — regressions
- `lib/streamlit/.agents/skills/developing-with-streamlit/references/testing.md` — keyed expander example next to container

## Tests first

1. All five collections are `BlockList`; index access still works.
2. Keyed expander: `at.expander("details")`, nested `container.expander`, self-exclusion, `get("expander")` matches.
3. Missing keys raise `KeyError` (not `TypeError`).
4. `get("columns")` / `get("column")` and `get("tabs")` / `get("tab")` match the attributes.

## Out of scope

- P2.4 inspectable `progress` / `html` / `help`
- P2.5 `link_button` / `page_link`
- P4.1 full testing.md refresh
- Wave 5 `get_by_label` / label= filters
- Inventing open/click APIs for expanders, tabs, or dialogs

## Est. LOC

~120 production + ~80 tests. No split.

## Verify

```bash
uv run pytest lib/tests/streamlit/testing/element_tree_test.py lib/tests/streamlit/testing/
uv run pytest lib/tests/streamlit/elements/datetime_input_test.py
make check
```
