## Selectbox and multiselect filter mode plan

### Scope
- Add `filter_mode` to `st.selectbox` and `st.multiselect`.
- Supported values: `"fuzzy"`, `"contains"`, `"prefix"`, and `None`.
- Default remains `"fuzzy"`.

### Backend
- Add `filter_mode` overloads, implementation args, docstrings, and validation in:
  - `lib/streamlit/elements/widgets/selectbox.py`
  - `lib/streamlit/elements/widgets/multiselect.py`
- Raise `StreamlitAPIException` when:
  - `filter_mode` is not one of the supported values.
  - `filter_mode is None` and `accept_new_options=True`.
- Include `filter_mode` in element identity reset behavior because it changes client interaction.
- Send the new value over protobuf, using an enum-like string field.

### Protobuf
- Add `optional string filter_mode` to:
  - `proto/streamlit/proto/Selectbox.proto`
  - `proto/streamlit/proto/MultiSelect.proto`
- Run `make protobuf` to regenerate Python and TypeScript outputs.

### Frontend
- Replace the single fuzzy-only helper with a shared filter helper that supports:
  - fuzzy scoring
  - case-insensitive substring match
  - case-insensitive prefix match
  - disabled filtering
- Thread `filterMode` through:
  - `frontend/lib/src/hooks/useSelectCommon.ts`
  - `frontend/lib/src/components/shared/Dropdown/Selectbox.tsx`
  - `frontend/lib/src/components/widgets/Selectbox/Selectbox.tsx`
  - `frontend/lib/src/components/widgets/Multiselect/Multiselect.tsx`
- For `filter_mode=None`:
  - keep dropdown opening and selection behavior
  - make the input read-only everywhere
  - keep mobile keyboard suppressed
  - return unfiltered options from `filterOptions`
- Preserve multiselect-specific behavior:
  - selected options stay excluded from the list
  - `Select all` / `Select X matches` still reflect the currently filtered set

### Tests
- Python unit tests:
  - proto serialization of `filter_mode`
  - invalid `filter_mode`
  - `filter_mode=None` incompatibility with `accept_new_options`
  - stable key reset behavior
- Typing tests:
  - add representative calls using each widget with `filter_mode`
- Frontend unit tests:
  - filter helper behavior for fuzzy, contains, prefix, and none
  - selectbox and multiselect readonly behavior for `filter_mode=None`
  - selectbox and multiselect filtering behavior for contains/prefix
- E2E:
  - add focused examples to `st_selectbox.py` and `st_multiselect.py`
  - cover contains/prefix ordering and no-filter typing behavior

### Verification
- Re-read the spec after implementation and compare behavior against:
  - matching rules
  - sort order
  - empty input behavior
  - `accept_new_options` interaction
