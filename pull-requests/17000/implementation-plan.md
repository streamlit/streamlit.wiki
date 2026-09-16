# P1.2 — `at.get()` accepts AppTest attribute names

- **Queue ID:** P1.2
- **Wave:** 1 (fidelity / public `get()` contract)
- **Finding:** F6

## Root cause

`AppTest.get()` documents `element_type` as an AppTest attribute name
(`"button"`, `"chat_input"`). Implementation is
`Block.get()` → `[e for e in self if e.type == element_type]`.

Several public attributes are not the node `type`:

| `at.get(...)` | Node `type` / collection today | `at.<attr>` |
| --- | --- | --- |
| `datetime_input` | `date_time_input` | works |
| `pills` / `segmented_control` | `button_group` (style-filtered) | works |
| `columns` | `column` | works |
| `help` | `help_info` | no `at.help` yet (P2.4) |
| `container` | `container` **or** `flex_container`, minus the `st.columns` row | works |
| `image` | `image` | already matches |
| `date_time_input` / `help_info` / `button_group` / `column` | proto names | must stay working |

Testers following the docstring get empty collections.

## Production change

Resolve aliases in `Block.get()` (AppTest already delegates). Dispatch the
names that are AppTest collections (not type equality) to those properties;
map `help` → `help_info`. Properties already call `get()` with proto names, so
there is no recursion.

- `datetime_input` → `self.datetime_input`
- `pills` / `segmented_control` → filtered `WidgetList`s
- `columns` → `self.columns`
- `container` → `self.container` (flex containers, exclude columns row)
- `help` → type `help_info`
- All other names, including proto names, keep type equality

Neighbor: `Block.datetime_input` / `Block.pills` / `Block.container`.

Do **not** invent `at.help` (P2.4) or callable layout collections (P2.3).

## Files

- `lib/streamlit/testing/v1/element_tree.py` — `Block.get()` aliases
- `lib/streamlit/testing/v1/app_test.py` — docstring: public names and proto names
- `lib/tests/streamlit/testing/element_tree_test.py` — regressions

## Tests (failing first)

One script covering F6:

1. `get("datetime_input")` matches `at.datetime_input`; `get("date_time_input")` still works
2. `get("pills")` / `get("segmented_control")` are style-filtered; `get("button_group")` has both
3. `get("columns")` matches `at.columns`; `get("column")` still works
4. `get("help")` matches `get("help_info")`
5. `get("container")` matches `at.container` (keyed flex container in, columns row out)
6. `get("image")` still finds `st.image`

## Must not include

- P1.3 expander vs status
- P1.4 query params
- P2.x typed collections (`at.help`, `at.form`, callable expanders)
- Wave 5 (`get_by_label`, snapshot)

## Size

Est. well under 200 LOC. No split.

## Verify

```bash
uv run pytest lib/tests/streamlit/testing/
uv run pytest lib/tests/streamlit/elements/datetime_input_test.py
make check
```
