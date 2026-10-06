# P2.4 implementation plan

- Queue ID: P2.4
- Wave: 2 (inspectable coverage)
- Finding: C8 (`progress` / `html` / `help_info` parse as `UnknownElement`)

## Root cause

`parse_tree_from_messages` has no branch for proto types `progress`, `html`, or `help_info`, so they become `UnknownElement`. `AppTest` therefore has no `at.progress`, `at.html`, or `at.help`. `get("help")` only works because `_GET_TYPE_ALIASES` maps the public name to node type `help_info`.

`UnknownElement.value` reads the proto `value` field first. For `st.help` on a function or class that field is `module.qualname(signature)`, which can be thousands of characters. The short fields are `name` and `doc_string`.

## Smallest production change

Read-only `Element` subclasses, copied from `Image` / `Json` / `Space`. No widget state and no `set_value` / `click` (the `Element` base already raises `AppTestError` for those names).

- `Progress.value` is the proto int (0–100). `st.progress(0.25)` stays `25`. `text` is the optional message.
- `Html.value` is `body`.
- Node type for help is `help`, not `help_info`. `get("help_info")` still matches via the alias, reversed from today's `"help" -> "help_info"`.
- `Help.value` is `name` when the object type is a class or callable (`class`, `function`, `method`, `builtin_function_or_method`, `classmethod`, `staticmethod`) and `name` is set. Otherwise it stays the proto value (`"'Hello'"`, module name `streamlit`). `name` and `doc_string` are always available. The raw signature stays on the proto.

## Neighbor

`Image` for an inspectable display element, `Json` for `.value` from a body field, `Space` for a read-only node whose `set_value` raises `AppTestError`.

## Files

- `lib/streamlit/testing/v1/element_tree.py` — classes, parse dispatch, `Block` collections, `get()` alias
- `lib/streamlit/testing/v1/app_test.py` — public collections and the `get()` docstring
- `lib/tests/streamlit/testing/element_tree_test.py` — regression
- `lib/tests/streamlit/testing/proto_variant_parse_test.py` — map node type `help` back to proto oneof `help_info`

## Regression first

`test_progress_html_and_help` fails today: `at.progress` / `at.html` / `at.help` are missing, and `st.help(add).value` is the signature string rather than `add`.

## Out of scope

- P2.5 `link_button` / `page_link`
- Wave 3 interaction (`pagination`, uploads, chat files, data editor)
- `click` / `select` / `set_value` on these elements
- Wave 5 semantic queries, `snapshot()`, capability registry

## Size

About 200 lines. No split.

## Verification

```bash
uv run pytest lib/tests/streamlit/testing/element_tree_test.py lib/tests/streamlit/testing/proto_variant_parse_test.py lib/tests/streamlit/testing/app_test_test.py
uv run pytest lib/tests/streamlit/testing/
make check
```
