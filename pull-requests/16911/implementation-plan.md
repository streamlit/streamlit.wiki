# P0.5 — Proto-variant parse smoke test

- **Queue ID:** P0.5
- **Wave:** 0 (compatibility)
- **Finding:** C9 (locks F1 / P0.1)

## Root cause

`test_run_tolerates_unimplemented_elements` only runs four commands. A new
`Element.proto` / `Block.proto` oneof can ship without any AppTest parse coverage.
P0.1 already fails-open on unknown *subtypes*; this PR locks that every public
`st.*` oneof still `.run()`s.

No production change. Tests only.

## Neighbor to copy

`test_run_tolerates_unimplemented_elements` in `app_test_test.py`. Keep that test;
add a dedicated file so the case table stays one concern.

## Files

- Create `lib/tests/streamlit/testing/proto_variant_parse_test.py`
- Do **not** change `element_tree.py` / `app_test.py` / `errors.py`

## Plan

1. Table of `(proto oneof names, script body, expected tree types)`.
2. Parametrized AppTest: `from_string` → `.run()` → script succeeded → expected
   `node.type` values present (empty set for transients such as `st.spinner`).
3. Lock test: every `Element` / `Block` oneof is in the table or an explicit
   exclusion with a reason.
4. Exclusions (not emitted into the AppTest tree by a public `st.*`):
   - `favicon` — `st.set_page_config` uses `page_config_changed`
   - `vertical` / `horizontal` — leftover; layouts emit `flex_container`
   - `transparent` — internal fragment outside-container wrapper

## Must not include

Later queue rows: typed wrappers, `get_by_label`, snapshot, click APIs on
charts/dialogs, form-submit batching, `get()` name aliases, expander-vs-status.

## Est. LOC

~300 tests. No split.

## Verification

```bash
uv run pytest lib/tests/streamlit/testing/proto_variant_parse_test.py lib/tests/streamlit/testing/
```
