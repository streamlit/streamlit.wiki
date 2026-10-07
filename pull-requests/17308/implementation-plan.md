# P2.5 — Inspectable `link_button` / `page_link`

- **Queue ID:** P2.5
- **Wave:** 2 (coverage)
- **Finding:** C8

## Root cause

`st.link_button` and `st.page_link` parse as `UnknownElement`. `AppTest` has no `link_button` or `page_link` collection. Inspection already survives `.run()`: `.value` falls through to the proto `label`, and a keyed `link_button` exposes `.key` from its element id.

`UnknownElement.value` prefers session state when the proto has an id. A `link_button` with `on_click="rerun"` registers a trigger widget, so `.value` can be `False` instead of the label. The typed wrapper keeps `.value` as the label in every mode so the collection matches `page_link` and the queue text.

## Smallest production change

Add read-only `LinkButton` and `PageLink` elements (same shape as `Progress` / `Html`). Dispatch those proto types in `parse_tree_from_messages`. Expose `Block.link_button`, `Block.page_link`, and the matching `AppTest` properties.

- `.value` is `proto.label` (inferred page title when `st.page_link` omits `label`).
- `.key` on `LinkButton` uses `user_key_from_element_id` (same as `Dataframe`). `PageLink` has no id, so `.key` is `None`.
- `url`, `page`, `help`, `icon`, `disabled`, `external`, and `query_string` stay available through proto attribute lookup.
- `set_value()` and `click()` stay the base `Element` `AppTestError`. No navigation and no trigger-widget click.

## Neighbor

`Progress` / `Html` for the class, parse arm, and `ElementList` property. Key extraction from `Dataframe`.

## Files

- `lib/streamlit/testing/v1/element_tree.py`
- `lib/streamlit/testing/v1/app_test.py`
- `lib/tests/streamlit/testing/element_tree_test.py`

## Regression first

`test_link_button_and_page_link` in `element_tree_test.py`:

- `at.link_button` / `at.page_link` lengths, types, labels, url/page, key lookup, sidebar, and a nested container.
- `on_click="rerun"` still reports the label, not the trigger bool.
- `st.page_link(page)` without `label` reports the page title.
- `set_value` and `click` raise `AppTestError`.

## Out of scope

- `click()` / `select()` that switches pages or opens URLs (`switch_page` remains the navigation API).
- Trigger-widget interaction for `on_click="rerun"` (Wave 3-style behavior).
- P3.6 leftovers (`balloons`, `snow`, `audio`, `video`, …).
- Wave 5 queries, snapshots, and the capability registry.
- A separate property for the button style. `Element.type` stays the node type (`"link_button"`), which already shadows the proto `type` field on `UnknownElement`.

## Size

About 200 lines. No split.

## Verification

```bash
uv run pytest lib/tests/streamlit/testing/element_tree_test.py::test_link_button_and_page_link
uv run pytest lib/tests/streamlit/testing/
make check
```
