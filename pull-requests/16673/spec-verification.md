# Spec verification: `st.multiselect(select_all=...)`

Source: `specs/2026-05-22-multiselect-select-all/product-spec.md`

## Requirements coverage

| Requirement | Status |
|---|---|
| Keyword-only `select_all: bool \| int = 1000` | Met |
| `True` always shows (2+ selectable min) | Met (`-1` proto sentinel) |
| `False` / `0` never show | Met |
| Integer `> 0` shows iff selectable count `>= 2` and `<=` threshold | Met |
| Negative ints raise with navigation-style `StreamlitAPIException` | Met |
| `isinstance(bool)` before `int` | Met |
| Threshold uses unselected option entries, search-narrowed | Met (`filteredOptions.length`) |
| Custom chips do not change the count | Met (unit + e2e) |
| `max_selections` does not change selectable count; hide when max reached | Met |
| Default 1000 replaces hardcoded frontend gate | Met |
| Comparison is `<=` not `<` | Met (1000 selectable shows) |
| Metrics via `gather_metrics` | Met (existing decorator) |
| Docs / typing / unit / e2e / agent skill | Met |

## Intentional implementation details (not product divergences)

- Proto encodes `True` as `-1`, `False`/`0` as `0`, unset as frontend default 1000.
- E2E Enter coverage uses ArrowDown then Enter so RAC focuses the first option (same as existing bulk-action tests).
- Large-list (1000/1001) cases are covered in frontend unit tests, not e2e, to keep the snapshot suite fast.

No user-facing spec divergences.
