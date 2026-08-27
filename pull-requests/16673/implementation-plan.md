# Implementation plan: `st.multiselect(select_all=...)`

Source of truth: `specs/2026-05-22-multiselect-select-all/product-spec.md`.

## 1. Feature requirements

Add a keyword-only parameter:

```python
st.multiselect(..., *, select_all: bool | int = 1000)
```

| Value | Behavior |
|---|---|
| `True` | Always show bulk action, still requiring **2+ selectable** options |
| `False` or `0` | Never show |
| Integer `> 0` | Show iff selectable count is `>= 2` **and** `<= select_all` |
| Negative int | Raise: `"When using an int, \`select_all\` must be a non-negative integer."` |

**Selectable count** = unselected option entries from `options`, narrowed by search when a query is active. Custom chips from `accept_new_options=True` must not affect the count. `max_selections` must not change the count; hide the bulk row when `len(selected) >= max_selections`.

Default `1000` replaces today's hardcoded frontend gate. Comparison becomes `<=` against selectable count, not `len(options) < 1000`.

Check `isinstance(value, bool)` **before** `isinstance(value, int)` so `True` is not threshold `1`.

## 2. Proto design

Single `optional int32 select_all = 18` with sentinel:

| Python | Proto |
|---|---|
| `True` | `-1` (always) |
| `False` or `0` | `0` (never) |
| `N > 0` (including default `1000`) | `N` |
| unset (legacy messages) | frontend uses `1000` |

`optional` is required so `0` (never) ≠ unset (default 1000).

## 3. Files to modify

- `proto/streamlit/proto/MultiSelect.proto`
- `lib/streamlit/elements/widgets/multiselect.py`
- `frontend/lib/src/hooks/useMultiselectFiltering.ts`
- `frontend/lib/src/components/widgets/Multiselect/Multiselect.tsx`
- `lib/tests/streamlit/elements/multiselect_test.py`
- `lib/tests/streamlit/typing/multiselect_types.py`
- `frontend/lib/src/components/widgets/Multiselect/Multiselect.test.tsx`
- Create `frontend/lib/src/hooks/useMultiselectFiltering.test.ts`
- Create `e2e_playwright/st_multiselect_select_all.py` + `st_multiselect_select_all_test.py`
- `lib/streamlit/.agents/skills/developing-with-streamlit/references/selection-widgets.md`

## 4. Implementation steps

1. Proto field 18, `make protobuf`
2. Backend validation/encode helper, public signature, docstring, proto write, element-id kwargs
3. Python unit + typing tests
4. Frontend hook: `selectAll ?? 1000`, gate on `filteredOptions.length`
5. Frontend tests (rewrite 1000-gate cases)
6. E2E dedicated app
7. Skills brief note
8. `make check`

## 5. Key decisions

- Reuse `filteredOptions.length` as selectable count
- Widget identity: include in unkeyed ID hash, exclude from `key_as_main_identity`
- Extract `shouldShowBulkAction` for unit tests
- Dedicated e2e files so 1000-option widgets do not slow the main snapshot suite
- Exceptions: follow navigation/`spec` wording; prefer shared exception types (`StreamlitValueError` / `StreamlitInvalidParameterTypeError`) if they fit, else `StreamlitAPIException`

## 6. Test strategy

See product spec edge cases plus:
- Default proto `select_all == 1000`
- `True` → `-1`, `False`/`0` → `0`
- Negative and invalid types raise
- Identity with/without key
- Frontend: 1000 selectable shows (behavior change); 1001 hides; search-narrowed large lists show "Select X matches"; custom chips ignored
- E2E: `select_all=False` Enter picks first match; `select_all=True` on 1001 options shows Select all; threshold + search
