# `commit_edits` — spec verification & divergences

Spec: `specs/2026-08-06-data-editor-commit-edits/product-spec.md`

## Requirement checklist (all met)

| Spec requirement | Status | Where |
|---|---|---|
| `commit_edits: Callable[[pd.DataFrame, pd.DataFrame, DataEditorState], pd.DataFrame] \| None` param | ✅ | `data_editor.py` overloads + impl |
| Callback receives `source_df` (baseline), `edited_df` (edits applied copy), read-only `DataEditorState` | ✅ | commit branch; `edited_df = data_df.copy(deep=True)` |
| `edits` equals `st.session_state[key]` and is not mutated | ✅ | deep copy for `edited_df`; `edits` passed through untouched |
| Return value converted back to original input type | ✅ | `convert_pandas_df_to_data_format(render_df, data_format)` |
| No pending edits → callback not called | ✅ | `should_commit = _has_pending_edits(edits) and widget_changed` |
| Validate result BEFORE clearing edits; success → display + clear | ✅ | `_validate_edited_dataframe_compatibility` then `proto.clear_edits = True` |
| Validation raises → preserve edits, show exception UI, return baseline | ✅ | generic `except` → `handle_uncaught_app_exception`, `render_df = data_df` |
| Callback raises → preserve edits, normal exception UI, return baseline, no auto-retry | ✅ | same `except`; `widget_changed` gate prevents auto-retry |
| `st.rerun()`/`st.stop()` → preserve edits, keep control flow | ✅ | `except ScriptControlException: raise` |
| Disable-in-flight (mirror `st.chat_input(submit_mode="disable")`) | ✅ | `DataFrame.tsx` `SubmittedRunScope`/`isDisabledDuringRun`; proto `commit_edits` |
| `key` required | ✅ | call-time `StreamlitAPIException` (exact spec message) |
| `num_rows` all of fixed/add/delete/dynamic | ✅ | commit branch mode-agnostic |
| `on_change` mutually exclusive | ✅ | call-time exception |
| Forms unsupported | ✅ | call-time exception (guarded by `runtime.exists()`) |
| Fragments supported | ✅ | E2E `test_commit_in_fragment_commits_and_reenables` |
| `pandas.Styler` unsupported | ✅ | call-time exception |
| Async callbacks unsupported | ✅ | `inspect.iscoroutinefunction` check |
| Result must be editing-compatible (columns, index, Arrow field types/nullability, data kinds) | ✅ | `_validate_edited_dataframe_compatibility` |
| While edits pending, `data` stays the baseline (edits never applied to render in commit mode) | ✅ | `render_df = data_df` unless a fresh commit succeeds |
| Metrics: `commit_edits` tracked | ✅ | automatic via `@gather_metrics`; unit test asserts it |

## Implementation notes / decisions

### Widget identity for `commit_edits` (fulfills the spec's `key` requirement)
The spec's `key`-required rationale: *"Without a stable key, a successful commit that
changes the dataframe can replace widget identity and discard the cleared edit state."*

To honor this, `commit_edits` editors use the existing **schema-signature identity** (previously
only used for keyed `num_rows="fixed"`) for **every** `num_rows` mode, and that signature
**excludes the row count and index labels** (`include_row_count=False`, `include_index_values=False`).
A committed result may legitimately change the row count / index labels; a data-based identity
would then churn on the next run and orphan the next edit (observed as a real bug: consecutive
row-count-changing commits dropped the second edit). Schema changes (columns/dtypes/kinds/disabled)
still reset identity, which is correct since edits are positional to the schema. Covered by
`DataEditorStableIdTest.test_commit_edits_editor_id_*` and the E2E dynamic add/delete test.

### `widget_changed` gate (no auto-retry)
`commit_edits` runs only when `_has_pending_edits(edits)` AND
`ctx.session_state.widget_changed(proto.id)` (the same signal `on_change` uses). After a preserved
failure, an *unrelated* rerun re-delivers the same pending edits; the gate prevents re-invoking the
callback, matching the spec's "no automatic retry — user must edit again".

## QA findings & resolutions

**QA verdict: PASS.** Full report: `work-tmp/data-editor-commit-edits-qa-report.md`.

1. **BUG-1 (Medium) — FIXED.** The strict validator compared `str(field.type)`, so Arrow
   `string` vs `large_string` (identical to the editor) were treated as different. Adding a row
   leaves an untouched string column downcast from `large_string` to `string`, so the intuitive
   `return edited_df` callback was falsely rejected with a misleading "column data types" message.
   Fix: added `_canonical_arrow_type` which collapses the large/non-large variants of
   string/binary/list; used it in both `_validate_edited_dataframe_compatibility` and
   `_compute_data_editor_signature` (the signature also hashed `str(field.type)`, so without this
   the add-a-row commit would churn identity on the next run). The validator's error message now
   names the offending column and both types. Covered by new unit tests
   (`CanonicalArrowTypeTest`, `test_accepts_equivalent_string_arrow_variants`,
   `test_signature_treats_string_arrow_variants_as_equal`, `test_changed_dtype_message_names_column`)
   and the E2E disable-in-flight test now returns `edited_df` directly and asserts no exception.

2. **Toolbar "Delete row(s)" — NOT a bug.** QA confirmed the toolbar delete commits correctly in
   commit mode (matches the plain editor and the Delete hotkey); the earlier one-off was
   single-session state carryover during the QA sweep.

## Remaining by-design note

- Adding a row and returning a frame whose new cell is null in a column that is *non-nullable in
  the baseline Arrow schema* still (correctly) raises, per the spec's "must preserve Arrow field
  types/nullability". The common case (a nullable column, or a DB-reload/null-free rebuild as in the
  spec examples) works. The `string`/`large_string` false-positive that made even nullable columns
  fail is resolved by BUG-1.
