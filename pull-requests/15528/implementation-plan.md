# AppTest image and download_button support

## Summary

Issue https://github.com/streamlit/streamlit/issues/9003 asks for AppTest support for `st.image` and `st.download_button`.

## Existing patterns

- AppTest parses `ForwardMsg.delta.new_element` protos in `lib/streamlit/testing/v1/element_tree.py`.
- Widgets subclass `Widget` and emit `WidgetState` values for reruns.
- `st.button` and `st.download_button` both use `trigger_value`; `download_button` can reuse the button interaction model.
- `st.image` is serialized as the proto field `imgs` (`ImageList`) and is an element, not a widget.

## Files to modify

- `lib/streamlit/testing/v1/element_tree.py`
- `lib/streamlit/testing/v1/app_test.py`
- `lib/tests/streamlit/testing/element_tree_test.py`

## Implementation steps

1. Add `DownloadButton` representation using button trigger semantics.
2. Add `Image` representation for `ImageList` protos and expose URLs through `.value`.
3. Parse `download_button` and `imgs` protos into the new representations.
4. Add `Block` and `AppTest` properties for `download_button` and `image`.
5. Cover both with focused AppTest unit tests.

## Test strategy

- Run focused `lib/tests/streamlit/testing/element_tree_test.py` tests for the new widgets.
- Run formatting/checks for modified Python files.
