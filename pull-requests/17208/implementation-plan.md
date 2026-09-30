# AppTest P2.1 implementation plan

## Queue

- **ID:** P2.1
- **Wave:** 2 (inspectable coverage)
- **Finding:** C1 — `Space` class exists and is not wired

## Root cause

`parse_tree_from_messages` has no `ty == "space"` branch, so `st.space()` becomes `UnknownElement`. The unused `Space` class never implements `Element.value`. Size is not on the empty `Space` proto; production writes it to `Element.width_config` / `height_config` (same value on both axes).

## Smallest production change

1. Dispatch `ty == "space"` to `Space`, passing the reconstructed layout size from `width_config`.
2. Implement `Space.value` as the original `st.space` `size` (`"small"`, `"stretch"`, `100`, …). Map rem widths via `SIZE_TO_REM_MAPPING`; `"stretch"` and pixel ints are direct. `None` only if the spec is missing.
3. Add `at.space` / `Block.space` as `ElementList[Space]`, matching `Image` / `Metric`.

No interaction methods. `set_value` / `click` already raise `AppTestError` on `Element`.

## Neighbor to copy

`Image` / `Metric` (read-only inspectable element + `ElementList` on `AppTest` and `Block`).

## Files

- `lib/streamlit/testing/v1/element_tree.py` — `Space.value`, parse dispatch, `Block.space`
- `lib/streamlit/testing/v1/app_test.py` — `AppTest.space`
- `lib/tests/streamlit/testing/element_tree_test.py` — regression tests

## Tests first

Failing: `st.space("medium")` is `UnknownElement`; `at.space` is missing.

Then:

- Typed `Space` nodes; default size `"small"`
- Named rem sizes, `"stretch"`, pixel int
- `at.get("space")` matches `at.space`
- Nested `at.container("box").space`
- `repr` does not raise
- `set_value` raises `AppTestError`

## Out of scope

- P2.2 `at.form`, P2.3 callable layout collections, P2.4+ other inspectable wrappers
- Click / set_value as a real interaction
- Wave 5 semantic queries / snapshot / capability registry

## Est. LOC

~80 production + ~50 tests. No split.

## Verification

```bash
uv run pytest lib/tests/streamlit/testing/
uv run pytest lib/tests/streamlit/elements/datetime_input_test.py
make check
```
